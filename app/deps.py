"""Authentication and role-based authorization dependencies."""
import uuid

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import Role
from app.errors import AppError
from app.models import User
from app.security import decode_access_token

# auto_error=False so that *we* produce the error body (same format as every other error).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
_BEARER = {"WWW-Authenticate": "Bearer"}


def get_current_user(token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    if not token:
        raise AppError(401, "not_authenticated", "Authentication required: send a Bearer token.", headers=_BEARER)
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise AppError(401, "token_expired", "The token has expired. Log in again.", headers=_BEARER)
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise AppError(401, "invalid_token", "The token is not valid.", headers=_BEARER)
    user = db.get(User, user_id)
    if user is None:
        raise AppError(401, "invalid_token", "The token is not valid.", headers=_BEARER)
    return user


def require_roles(*allowed: Role):
    """Dependency factory: only users whose role is in `allowed` get through (else 403)."""
    allowed_values = {r.value for r in allowed}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_values:
            raise AppError(
                403,
                "forbidden",
                "Your role is not allowed to perform this action.",
                details={"your_role": user.role, "allowed_roles": sorted(allowed_values)},
            )
        return user

    return checker
