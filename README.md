# Blog

## Run locally (needs MongoDB, local or a free Atlas cluster)
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python make_admin.py
    flask --app app run
Open http://localhost:5000/login. There is no public link to it.

## Add your first post
Admin > New post. Choose `Testing AI Reconnaissance.md`, select all its screenshots, Save.
Check it with "View post", untick Draft, Save again (no need to re-select files).

## Deploy (Render, Fly.io or any Python host)
- Start command: `gunicorn app:app`
- Environment variables: SECRET_KEY, ADMIN_PASSWORD_HASH, TOTP_SECRET, MONGO_URI, TRUST_PROXY=1
- Do NOT set INSECURE_COOKIES in production. HTTPS is required.
- Atlas: use a database user with readWrite on the `blog` database only, and restrict network access to your host's IPs.
