"""Run once: writes your secrets to .env"""
import getpass, os, secrets, sys
import pyotp
from werkzeug.security import generate_password_hash

if os.path.exists(".env"):
    sys.exit(".env already exists. Delete it first to reset your login.")
password = getpass.getpass("New admin password (8+ characters): ")
if len(password) < 8 or password != getpass.getpass("Repeat it: "):
    sys.exit("Too short, or the two didn't match.")
uri = input("MongoDB URI [mongodb://localhost:27017]: ").strip() or "mongodb://localhost:27017"
totp = pyotp.random_base32()
with open(os.open(".env", os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
    f.write(f"SECRET_KEY='{secrets.token_hex(32)}'\nADMIN_PASSWORD_HASH='{generate_password_hash(password)}'\n"
            f"TOTP_SECRET='{totp}'\nMONGO_URI='{uri}'\nINSECURE_COOKIES=1\n")
print("Saved .env. Add this key to your authenticator app (time-based):", totp)
