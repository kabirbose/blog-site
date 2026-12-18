import hashlib, hmac, io, os, re, secrets, time
from datetime import date, timedelta
from functools import wraps

import certifi, gridfs, pyotp
from bson import ObjectId
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from markdown_it import MarkdownIt
from markupsafe import Markup
from PIL import Image
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash

load_dotenv()
env = os.environ
app = Flask(__name__)
app.config.update(
    SECRET_KEY=env["SECRET_KEY"],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=env.get("INSECURE_COOKIES") != "1",  # "1" for localhost only
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    MAX_CONTENT_LENGTH=25 * 1024 * 1024,
    TEMPLATES_AUTO_RELOAD=env.get("INSECURE_COOKIES") == "1",
)
if env.get("TRUST_PROXY") == "1":  # behind one reverse proxy (Render, Fly, nginx)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
CSRFProtect(app)
limiter = Limiter(get_remote_address, app=app, default_limits=["600 per minute"],
                  storage_uri=env.get("LIMITER_URI", env["MONGO_URI"]),
                  storage_options={"tlsCAFile": certifi.where()} if "LIMITER_URI" not in env else {})

db = MongoClient(env["MONGO_URI"], tlsCAFile=certifi.where())[env.get("MONGO_DB", "blog")]
files = gridfs.GridFS(db)
db.posts.create_index("slug", unique=True)
db.state.update_one({"_id": "admin"}, {"$setOnInsert": {"version": 0, "totp_step": 0}}, upsert=True)

DEFAULTS = {
    "name": "Kabir Bose",
    "path": "~/kabir-bose",
    "tagline": "",
    "link_label": "github",
    "link_url": "https://github.com/kabirbose",
    "theme": "cloud-light",
    "show_hashes": True,
    "enable_decrypt": True,
    "enable_cursor": True,
}

THEMES = {
    "cloud-light": "Cloud Indigo",
    "sage-light": "Botanical Sage",
    "clay-light": "Warm Clay",
    "lavender-light": "Soft Lavender",
}

def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")

def reading_time(text):
    words = len(re.findall(r"\S+", text or ""))
    return max(1, round(words / 220))

def split_tags(raw):
    if not raw:
        return []
    return [t.strip() for t in re.split(r"[\s,]+", raw.strip()) if t.strip()]

def get_post_images(post_id):
    if not post_id:
        return []
    items = []
    for f in files.find({"metadata.post": post_id}).sort("uploadDate", 1):
        items.append({
            "id": str(f._id),
            "name": f.metadata.get("name", "image"),
            "type": f.metadata.get("type", "image/png"),
            "size": f.length,
        })
    return items

def safe_next_url(fallback):
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith("//"):
        return target
    return fallback

def color(code, lang, _):
    try:
        return highlight(code, get_lexer_by_name(lang), HtmlFormatter(nowrap=True))
    except Exception:
        return ""

md = MarkdownIt("commonmark", {"breaks": True, "html": False, "linkify": True,
                               "highlight": color}).enable(["table", "strikethrough", "linkify"])

def render(post):
    images = {f.metadata["name"]: str(f._id) for f in files.find({"metadata.post": post["_id"]}).sort("uploadDate", 1)}
    def embed(m):
        name = m[1].strip().split("/")[-1]
        return f"![image](/media/{images[name]})" if name in images else f"(missing image: {name})"
    parts = re.split(r"(```.*?```|`[^`\n]*`)", post["body"], flags=re.S)
    for i in range(0, len(parts), 2):  # leave code untouched
        parts[i] = re.sub(r"!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", embed, parts[i])
        parts[i] = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", parts[i])
    return Markup(md.render("".join(parts)))

def is_admin():
    return session.get("v") is not None and session["v"] == db.state.find_one({"_id": "admin"})["version"]

def admin_only(view):
    @wraps(view)
    def guard(*args, **kwargs):
        if not is_admin():
            abort(404)
        return view(*args, **kwargs)
    return guard

@app.context_processor
def site():
    merged = DEFAULTS | (db.settings.find_one({"_id": "site"}) or {})
    if merged.get("theme") not in THEMES:
        merged["theme"] = DEFAULTS["theme"]
    try:
        static_v = int(max(
            os.path.getmtime(os.path.join(app.static_folder, "style.css")),
            os.path.getmtime(os.path.join(app.static_folder, "site.js")),
        ))
    except OSError:
        static_v = 1
    return {"site": merged, "admin": is_admin(), "static_v": static_v, "current_year": date.today().year}

@app.after_request
def headers(res):
    res.headers.update({
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; img-src 'self'; "
            "style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
            "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Strict-Transport-Security": "max-age=31536000",
    })
    if request.path.startswith(("/admin", "/login")) or session:
        res.headers["Cache-Control"] = "no-store"
    return res

# ---------- public, read only ----------
@app.get("/")
def home():
    posts = list(db.posts.find({"draft": False}).sort("date", -1))
    for p in posts:
        p["digest"] = hashlib.sha256(p["body"].encode()).hexdigest()[:16]
        p["read_time"] = reading_time(p["body"])
        p["tags_list"] = split_tags(p.get("tags", ""))
    draft_count = db.posts.count_documents({"draft": True}) if is_admin() else 0
    return render_template("home.html", posts=posts, draft_count=draft_count)

@app.get("/posts/<slug>")
def post(slug):
    p = db.posts.find_one({"slug": slug})
    if not p or (p["draft"] and not is_admin()):
        abort(404)
    digest = hashlib.sha256(p["body"].encode()).hexdigest()
    p["read_time"] = reading_time(p["body"])
    p["tags_list"] = split_tags(p.get("tags", ""))
    all_pub = list(db.posts.find({"draft": False}, {"slug": 1, "title": 1, "date": 1}).sort("date", -1))
    prev_post = next_post = None
    for idx, item in enumerate(all_pub):
        if item["slug"] == slug:
            if idx > 0:
                next_post = all_pub[idx - 1]
            if idx + 1 < len(all_pub):
                prev_post = all_pub[idx + 1]
            break
    return render_template("post.html", post=p, body=render(p), digest=digest,
                           prev_post=prev_post, next_post=next_post)

@app.get("/media/<file_id>")
def media(file_id):
    if not ObjectId.is_valid(file_id) or not files.exists(ObjectId(file_id)):
        abort(404)
    f = files.get(ObjectId(file_id))
    p = db.posts.find_one({"_id": f.metadata["post"]})
    if not p or (p["draft"] and not is_admin()):
        abort(404)
    return send_file(io.BytesIO(f.read()), mimetype=f.metadata["type"])

@app.get("/font/<any(regular, italic):style>")
def font(style):
    f = files.find_one({"metadata.font": style})
    if not f:
        abort(404)
    return send_file(io.BytesIO(f.read()), mimetype="font/woff2", max_age=3600)

# ---------- login ----------
@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute; 20 per hour", methods=["POST"])
def login():
    if request.method == "POST":
        ok = check_password_hash(env["ADMIN_PASSWORD_HASH"], request.form.get("password", ""))
        code, now, totp = request.form.get("code", ""), int(time.time() // 30), pyotp.TOTP(env["TOTP_SECRET"])
        step = next((s for s in (now - 1, now, now + 1)
                     if hmac.compare_digest(totp.at(s * 30).encode(), code.encode())), None)
        # each code works once
        if ok and step and db.state.update_one({"_id": "admin", "totp_step": {"$lt": step}},
                                               {"$set": {"totp_step": step}}).modified_count:
            session.clear()
            session.permanent = True
            session["v"] = db.state.find_one({"_id": "admin"})["version"]
            return redirect(url_for("admin"))
        flash("Wrong password or code.")
    return render_template("login.html")

# ---------- admin ----------
@app.post("/logout")
@admin_only
def logout():
    db.state.update_one({"_id": "admin"}, {"$inc": {"version": 1}})  # kills every session
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin", methods=["GET", "POST"])
@admin_only
def admin():
    if request.method == "POST":
        data = {
            k: request.form.get(k, "").strip()[:300]
            for k in ("name", "path", "tagline", "link_label", "link_url")
        }
        theme = request.form.get("theme", DEFAULTS["theme"])
        data["theme"] = theme if theme in THEMES else DEFAULTS["theme"]
        data["show_hashes"] = "show_hashes" in request.form
        data["enable_decrypt"] = "enable_decrypt" in request.form
        data["enable_cursor"] = "enable_cursor" in request.form
        if data["link_url"] and not data["link_url"].startswith("https://"):
            flash("The top-right link must start with https://", "error")
        else:
            db.settings.update_one({"_id": "site"}, {"$set": data}, upsert=True)
            flash("Site settings saved.", "ok")
        return redirect(url_for("admin") + "#settings")
    posts = list(db.posts.find().sort("date", -1))
    image_counts = {}
    for f in files.find({"metadata.post": {"$exists": True}}):
        pid = f.metadata["post"]
        image_counts[pid] = image_counts.get(pid, 0) + 1
    for p in posts:
        p["digest"] = hashlib.sha256(p["body"].encode()).hexdigest()[:12]
        p["read_time"] = reading_time(p["body"])
        p["image_count"] = image_counts.get(p["_id"], 0)
        p["tags_list"] = split_tags(p.get("tags", ""))
    published = sum(1 for p in posts if not p.get("draft"))
    stats = {
        "total": len(posts),
        "published": published,
        "drafts": len(posts) - published,
        "images": sum(image_counts.values()),
    }
    fonts = {}
    for style in ("regular", "italic"):
        f = files.find_one({"metadata.font": style})
        fonts[style] = {"exists": bool(f), "size_kb": round(f.length / 1024) if f else 0}
    return render_template("admin.html", posts=posts, stats=stats, fonts=fonts, themes=THEMES)

@app.post("/admin/post/<slug>/toggle")
@admin_only
def toggle_post(slug):
    p = db.posts.find_one({"slug": slug})
    if not p:
        abort(404)
    new_draft = not p.get("draft", True)
    db.posts.update_one({"_id": p["_id"]}, {"$set": {"draft": new_draft}})
    label = "moved to drafts" if new_draft else "published"
    flash(f'"{p["title"]}" {label}.', "ok")
    return redirect(safe_next_url(url_for("admin")))

def parse_note(upload):
    """Read an Obsidian .md into form fields."""
    text = upload.read().decode("utf-8-sig").replace("\r\n", "\n")
    out = {"title": os.path.splitext(os.path.basename(upload.filename))[0]}
    front = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if front:
        for line in front[1].splitlines():
            key, _, value = line.partition(":")
            if key.strip() in ("title", "date", "summary", "tags"):
                out[key.strip()] = value.strip()
        text = text[front.end():]
    first, _, rest = text.lstrip().partition("\n")
    if re.fullmatch(r"(#[\w/-]+\s*)+", first):
        out.setdefault("tags", first.strip())
        text = rest
    out["body"] = text.lstrip("\n")
    return out

def save_image(upload, post_id):
    try:
        img = Image.open(upload.stream, formats=["PNG", "JPEG", "WEBP"])
        kind, buf = img.format, io.BytesIO()
        img.save(buf, kind)  # re-encoding drops EXIF and hidden payloads
    except Exception:
        flash(f"Skipped {upload.filename}: not a valid PNG, JPEG or WebP.", "error")
        return False
    name = os.path.basename(upload.filename)
    for old in files.find({"metadata.post": post_id, "metadata.name": name}):
        files.delete(old._id)
    files.put(buf.getvalue(), metadata={"post": post_id, "name": name, "type": f"image/{kind.lower()}"})
    return True

@app.route("/admin/post", methods=["GET", "POST"])
@app.route("/admin/post/<slug>", methods=["GET", "POST"])
@admin_only
def edit(slug=None):
    p = db.posts.find_one({"slug": slug}) if slug else {}
    if p is None:
        abort(404)
    if request.method == "POST":
        input_mode = request.form.get("input_mode", "write")
        if input_mode not in ("write", "upload"):
            input_mode = "write"
        data = {k: request.form.get(k, "").strip() for k in ("title", "summary", "tags", "date")}
        requested_slug = slugify(request.form.get("slug", ""))
        note = request.files.get("note")
        imported_name = None

        if input_mode == "upload":
            if note and note.filename:
                if not note.filename.lower().endswith(".md"):
                    flash("Only .md Markdown files can be uploaded.", "error")
                    return render_template("edit.html", post=p | data | {"slug": slug or ""},
                                           images=get_post_images(p.get("_id")), input_mode="upload")
                try:
                    parsed = parse_note(note)
                except UnicodeDecodeError:
                    flash("That note isn't UTF-8 text.", "error")
                    return render_template("edit.html", post=p | data | {"slug": slug or ""},
                                           images=get_post_images(p.get("_id")), input_mode="upload")
                # Only overwrite metadata if the user left it blank, except body which always replaces
                for k in ("title", "summary", "tags", "date"):
                    if not data[k] and parsed.get(k):
                        data[k] = parsed[k]
                data["body"] = parsed["body"]
                imported_name = os.path.basename(note.filename)
            elif slug:
                # Editing existing post in upload tab without selecting a new file: keep existing body
                data["body"] = p.get("body", "")
            else:
                flash("Choose a .md file to upload, or switch to Write / Paste.", "error")
                return render_template("edit.html", post=data, images=[], input_mode="upload")
        else:
            data["body"] = request.form.get("body", "").replace("\r\n", "\n")

        action = request.form.get("action", "")
        if action == "publish":
            data["draft"] = False
        elif action == "draft":
            data["draft"] = True
        else:
            data["draft"] = "draft" in request.form

        try:
            data["date"] = date.fromisoformat(data["date"]).isoformat()
        except ValueError:
            data["date"] = date.today().isoformat()
        data["title"] = data["title"] or "Untitled"

        target_slug = requested_slug or (slug if slug else (slugify(data["title"]) or secrets.token_hex(4)))
        data["slug"] = target_slug

        try:
            if slug:
                db.posts.update_one({"_id": p["_id"]}, {"$set": data})
                post_id = p["_id"]
            else:
                post_id = db.posts.insert_one(data).inserted_id
        except DuplicateKeyError:
            flash(f'A post with the URL slug "{target_slug}" already exists.', "error")
            return render_template("edit.html", post=p | data | {"slug": slug or ""},
                                   images=get_post_images(p.get("_id")), input_mode=input_mode)

        img_count = 0
        for image in request.files.getlist("images"):
            if image.filename and save_image(image, post_id):
                img_count += 1

        if imported_name:
            msg = f"Imported {imported_name}."
        else:
            msg = "Post saved."
        if img_count:
            msg += f" Added {img_count} image{'s' if img_count != 1 else ''}."
        flash(msg, "ok")
        return redirect(url_for("edit", slug=target_slug))
    return render_template("edit.html", post=p, images=get_post_images(p.get("_id")), input_mode="write")

@app.post("/admin/post/<slug>/image/<file_id>/delete")
@admin_only
def delete_image(slug, file_id):
    p = db.posts.find_one({"slug": slug})
    if not p or not ObjectId.is_valid(file_id):
        abort(404)
    oid = ObjectId(file_id)
    if files.exists(oid):
        f = files.get(oid)
        if f.metadata.get("post") == p["_id"]:
            files.delete(oid)
            flash("Image removed.", "ok")
    return redirect(url_for("edit", slug=slug) + "#media")

@app.post("/admin/delete/<slug>")
@admin_only
def delete(slug):
    p = db.posts.find_one_and_delete({"slug": slug})
    if p:
        for f in files.find({"metadata.post": p["_id"]}):
            files.delete(f._id)
        flash("Post deleted.", "ok")
    return redirect(url_for("admin"))

@app.post("/admin/fonts")
@admin_only
def upload_fonts():
    saved = 0
    for style in ("regular", "italic"):
        upload = request.files.get(style)
        if not upload or not upload.filename:
            continue
        data = upload.read()
        if data[:4] != b"wOF2":
            flash(f"The {style} file isn't a valid .woff2 font.", "error")
            continue
        for old in files.find({"metadata.font": style}):
            files.delete(old._id)
        files.put(data, metadata={"font": style})
        flash(f"Saved {style} font.", "ok")
        saved += 1
    if not saved and not any(request.files.get(s) and request.files[s].filename for s in ("regular", "italic")):
        flash("Select a .woff2 font file to upload.", "error")
    return redirect(url_for("admin") + "#fonts")

@app.post("/admin/fonts/<any(regular, italic):style>/delete")
@admin_only
def delete_font(style):
    deleted = 0
    for old in files.find({"metadata.font": style}):
        files.delete(old._id)
        deleted += 1
    if deleted:
        flash(f"Removed custom {style} font.", "ok")
    return redirect(url_for("admin") + "#fonts")
