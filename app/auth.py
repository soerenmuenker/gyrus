"""Auth helpers: scrypt password hash, signed session cookie, login backoff, settings.

Stdlib only. Hash format: scrypt:n:r:p:salt_hex:hash_hex (no `$`, so docker compose
does not try to interpolate it in .env files).
"""
import hashlib
import hmac
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

SESSION_DAYS = 90
PLACEHOLDERS = {"", "change-me"}


def hash_password(password: str, n: int = 2**14, r: int = 8, p: int = 1) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=_maxmem(n, r))
    return f"scrypt:{n}:{r}:{p}:{salt.hex()}:{h.hex()}"


def _maxmem(n: int, r: int) -> int:
    return 256 * n * r


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split(":")
        if scheme != "scrypt":
            return False
        n, r, p = int(n), int(r), int(p)
        want = bytes.fromhex(expected)
        got = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=n, r=r, p=p,
            maxmem=_maxmem(n, r), dklen=len(want),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, want)


def _sig(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_session(secret: str, now: float | None = None) -> str:
    expiry = int((time.time() if now is None else now) + SESSION_DAYS * 86400)
    return f"{expiry}.{_sig(secret, str(expiry))}"


def check_session(secret: str, cookie: str | None, now: float | None = None) -> bool:
    if not cookie or not secret:
        return False
    expiry, _, sig = cookie.partition(".")
    if not expiry.isdigit() or not hmac.compare_digest(sig, _sig(secret, expiry)):
        return False
    return int(expiry) > (time.time() if now is None else now)


def check_bearer(token: str, header: str | None) -> bool:
    if not token or not header:
        return False
    scheme, _, value = header.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(value.strip(), token)


class LoginLimiter:
    """In-memory backoff per client: after `free` failures, lock 60 s, doubling each failure."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, free: int = 5, base: float = 60):
        self.clock, self.free, self.base = clock, free, base
        self.failures: dict[str, int] = {}
        self.locked_until: dict[str, float] = {}

    def retry_after(self, key: str) -> float:
        return max(0.0, self.locked_until.get(key, 0.0) - self.clock())

    def fail(self, key: str) -> None:
        n = self.failures[key] = self.failures.get(key, 0) + 1
        if n >= self.free:
            self.locked_until[key] = self.clock() + self.base * 2 ** (n - self.free)

    def success(self, key: str) -> None:
        self.failures.pop(key, None)
        self.locked_until.pop(key, None)


@dataclass(frozen=True)
class Settings:
    api_token: str = ""
    password_hash: str = ""
    session_secret: str = ""
    dev_mode: bool = False
    db_path: str = "data/brain.db"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        s = cls(
            api_token=env.get("API_TOKEN", ""),
            password_hash=env.get("APP_PASSWORD_HASH", ""),
            session_secret=env.get("SESSION_SECRET", ""),
            dev_mode=env.get("DEV_MODE", "0") == "1",
            db_path=env.get("DB_PATH", "data/brain.db"),
        )
        s.validate()
        return s

    def validate(self) -> None:
        """Fail closed: refuse to start without real secrets unless DEV_MODE=1."""
        if self.dev_mode:
            return
        missing = [
            name
            for name, val in (
                ("API_TOKEN", self.api_token),
                ("APP_PASSWORD_HASH", self.password_hash),
                ("SESSION_SECRET", self.session_secret),
            )
            if val in PLACEHOLDERS
        ]
        if missing:
            raise RuntimeError(f"Refusing to start: set {', '.join(missing)} (or DEV_MODE=1 locally)")
