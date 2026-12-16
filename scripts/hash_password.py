"""Prompt for a password and print an scrypt hash: scrypt:n:r:p:salt_hex:hash_hex"""
import getpass
import hashlib
import os

N, R, P = 2**14, 8, 1
pw = getpass.getpass("Password: ")
if pw != getpass.getpass("Repeat: "):
    raise SystemExit("Passwords differ")
salt = os.urandom(16)
h = hashlib.scrypt(pw.encode(), salt=salt, n=N, r=R, p=P)
print(f"scrypt:{N}:{R}:{P}:{salt.hex()}:{h.hex()}")
