import hashlib
import hmac
import os
import secrets
import time
from threading import BoundedSemaphore

import jwt
from app.database import db, one
from app.redis import limit
from fastapi import Header, HTTPException

SECRET = os.environ["JWT_SECRET"]
if len(SECRET) < 32:
    raise ValueError("Set JWT_SECRET to at least 32 characters")


def check(test, message="Access denied", code=403):
    if not test:
        raise HTTPException(code, message)


password_slots = BoundedSemaphore(2)


def hashed(password, salt=None):
    salt = salt or secrets.token_hex(16)
    with password_slots:
        return (
            salt
            + "."
            + hashlib.scrypt(
                password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1, maxmem=64 * 1024**2
            ).hex()
        )


def verify(password, encoded):
    return "." in encoded and hmac.compare_digest(encoded, hashed(password, encoded.split(".")[0]))


def token(id):
    return jwt.encode(dict(sub=str(id), exp=int(time.time()) + 86400), SECRET, algorithm="HS256")


def identify(raw):
    try:
        uid = int(
            jwt.decode(raw, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})["sub"]
        )
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Please sign in again")
    with db.begin() as c:
        user = one(c, "select id,name,email,role,sample from users where id=%s and active", uid)
        check(user, "Account unavailable", 401)
        return user


def auth(authorization: str = Header(default="")):
    u = identify(authorization.removeprefix("Bearer "))
    check(limit(str(u["id"]), 600) != 0, "Too many requests", 429)
    return u
