from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
import bcrypt as _bcrypt
from pydantic import BaseModel

from backend.app.core.config import settings

router = APIRouter()

_bearer = HTTPBearer(auto_error=False)


def _verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


# ── Demo users — pre-hashed passwords (bcrypt 2b cost 12) ────────────────────
# Credentials: admin/admin123 · analyst/analyst123 · auditor/auditor123
_USERS: dict = {
    "admin": {
        "password_hash": "$2b$12$yoLTQEF7AQckptMWtZoOGOwmkWEvHMOlrpVJHU8SVd6n0J/d0NFPG",
        "name":  "Admin User",
        "role":  "admin",
        "email": "admin@tax360.ke",
    },
    "analyst": {
        "password_hash": "$2b$12$1.JkaH.Elvto7fdznnsPZudXpTI19b8gDeIsTPJsLWsU7HKBLjJgy",
        "name":  "Compliance Officer",
        "role":  "compliance_officer",
        "email": "compliance@tax360.ke",
    },
    "auditor": {
        "password_hash": "$2b$12$UXr0cYjpMaYR3gJM1IPBTemHirasNa4jPi4pwU6IX8r2foowQ5tvW",
        "name":  "Tax Auditor",
        "role":  "auditor",
        "email": "auditor@tax360.ke",
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str


def _make_token(username: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": username, "role": role, "exp": expire},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def _decode_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        username: str = payload.get("sub", "")
        if not username or username not in _USERS:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        return username, payload.get("role", "readonly"), payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalid or expired",
        )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/login")
def login(req: LoginRequest):
    user = _USERS.get(req.username)
    if not user or not _verify_password(req.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = _make_token(req.username, user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username":  req.username,
            "name":      user["name"],
            "role":      user["role"],
            "email":     user["email"],
        },
    }


@router.get("/me")
def me(auth=Depends(_decode_token)):
    username, role, _ = auth
    u = _USERS[username]
    return {
        "username": username,
        "name":     u["name"],
        "role":     role,
        "email":    u["email"],
    }


@router.post("/logout")
def logout():
    return {"message": "Logged out"}


@router.post("/refresh")
def refresh(auth=Depends(_decode_token)):
    username, role, _ = auth
    return {
        "access_token": _make_token(username, role),
        "token_type":   "bearer",
    }
