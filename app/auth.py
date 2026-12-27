"""Password hashing (bcrypt) and expiring login tokens (JWT)."""
import time

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config, db

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode()[:72], hashed.encode())


def make_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": int(time.time()) + 12 * 3600}
    return jwt.encode(payload, config.SECRET_KEY, algorithm="HS256")


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    if cred is None:
        raise HTTPException(401, "Please log in.")
    try:
        user_id = int(jwt.decode(cred.credentials, config.SECRET_KEY, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Session expired. Please log in again.")
    with db.connect() as con:
        row = con.execute("SELECT id, email FROM users WHERE id=?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(401, "Account not found.")
    return {"id": row["id"], "email": row["email"],
            "is_admin": bool(config.ADMIN_EMAIL) and row["email"] == config.ADMIN_EMAIL}
