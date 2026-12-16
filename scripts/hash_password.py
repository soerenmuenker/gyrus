"""Prompt for a password and print its scrypt hash (run via `make hash-password`)."""
import getpass

from app.auth import hash_password

pw = getpass.getpass("Password: ")
if pw != getpass.getpass("Repeat: "):
    raise SystemExit("Passwords differ")
print(hash_password(pw))
