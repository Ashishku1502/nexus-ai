import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
import jwt
from .config import get_settings

_ITER = 310_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER)
        return hmac.compare_digest(dk.hex(), digest)
    except ValueError:
        return False


def create_token(user_id: str) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_minutes)
    return jwt.encode({"sub": user_id, "exp": exp}, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])


def create_stream_token(user_id: str, task_id: str, ttl_seconds: int = 60) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    return jwt.encode(
        {"sub": user_id, "task_id": task_id, "scope": "sse", "exp": exp},
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )


def decode_stream_token(token: str, task_id: str) -> dict:
    payload = decode_token(token)
    if payload.get("scope") != "sse" or payload.get("task_id") != task_id:
        raise jwt.InvalidTokenError("Invalid stream token scope or task")
    return payload
