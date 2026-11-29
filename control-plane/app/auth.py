"""Auth admin (token opaque server-side) dan auth worker.

Admin: POST /api/auth/login memverifikasi kredensial dari env
ORCHESTRATOR_ADMIN_USER / ORCHESTRATOR_ADMIN_PASSWORD, lalu menerbitkan
token opaque via secrets.token_urlsafe(32) yang disimpan in-memory dengan
expiry 24 jam. Restart server membatalkan semua token — login ulang.

Worker: header X-Worker-Token harus sama dengan env WORKER_TOKEN. Bila env
WORKER_TOKEN kosong, semua endpoint worker menolak dengan 503.
"""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import utcnow

TOKEN_TTL = timedelta(hours=24)

# token -> expiry (naive UTC). In-memory saja; restart membatalkan token.
_tokens: dict[str, datetime] = {}

_bearer = HTTPBearer(auto_error=False)


def _admin_credentials():
    import os

    return (
        os.environ.get("ORCHESTRATOR_ADMIN_USER", "admin"),
        os.environ.get("ORCHESTRATOR_ADMIN_PASSWORD", "change-me"),
    )


def issue_admin_token() -> str:
    token = secrets.token_urlsafe(32)
    _tokens[token] = utcnow() + TOKEN_TTL
    return token


def verify_admin_token(token: str) -> bool:
    expiry = _tokens.get(token)
    if expiry is None:
        return False
    if utcnow() > expiry:
        del _tokens[token]
        return False
    return True


def check_admin_login(username: str, password: str) -> bool:
    expected_user, expected_pass = _admin_credentials()
    # secrets.compare_digest: perbandingan constant-time.
    return (
        secrets.compare_digest(username, expected_user)
        and secrets.compare_digest(password, expected_pass)
    )


async def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> str:
    """Dependency admin: header Authorization: Bearer <token>."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    if not verify_admin_token(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return credentials.credentials


async def get_worker_token(request: Request) -> str:
    """Dependency worker: header X-Worker-Token == env WORKER_TOKEN."""
    import os

    expected = os.environ.get("WORKER_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WORKER_TOKEN is not configured on the server; "
            "worker endpoints are unavailable",
        )
    provided = request.headers.get("X-Worker-Token", "")
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid worker token",
        )
    return provided
