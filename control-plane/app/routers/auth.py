"""POST /api/auth/login — login admin, terbitkan token opaque."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import check_admin_login, issue_admin_token
from app.db import get_db
from app.logging_config import log_event
from app.schemas import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    if not check_admin_login(payload.username, payload.password):
        # Jangan log password / token apa pun; hanya username yang gagal.
        log_event(db, "WARNING", "auth",
                  f"login gagal untuk user '{payload.username}'")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = issue_admin_token()
    return LoginResponse(access_token=token, token_type="bearer")
