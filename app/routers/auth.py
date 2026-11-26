"""POST /auth/login and GET /auth/me."""
from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.errors import AppError
from app.models import User
from app.schemas import TokenResponse, UserRead
from app.security import DUMMY_HASH, create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Form fields: `username` (the email) and `password`. Returns a JWT access token."""
    user = db.scalar(select(User).where(User.email == form.username.strip().lower()))
    if user is None:
        verify_password(form.password, DUMMY_HASH)  # same cost as a real check
        ok = False
    else:
        ok = verify_password(form.password, user.password_hash)
    if not ok:
        # Same message for "unknown email" and "wrong password" on purpose.
        raise AppError(401, "invalid_credentials", "Incorrect email or password.",
                       headers={"WWW-Authenticate": "Bearer"})
    token = create_access_token(str(user.user_id), user.role)
    return TokenResponse(
        access_token=token,
        expires_in=get_settings().access_token_expire_minutes * 60,
        user=UserRead.model_validate(user),
    )


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user
