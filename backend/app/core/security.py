"""Authentication, JWT tokens, password hashing, and RBAC dependencies."""

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Callable

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redis_client import get_cache_client
from app.database.session import get_db

ALGORITHM = "HS256"
security_scheme = HTTPBearer(auto_error=False)


class UserRole(str, Enum):
    ADMIN = "admin"
    FINANCE_MANAGER = "finance_manager"
    FINANCE_ANALYST = "finance_analyst"
    VIEWER = "viewer"


ROLE_HIERARCHY: dict[UserRole, int] = {
    UserRole.VIEWER: 1,
    UserRole.FINANCE_ANALYST: 2,
    UserRole.FINANCE_MANAGER: 3,
    UserRole.ADMIN: 4,
}


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str, email: str, role: str, expires_delta: timedelta | None = None) -> str:
    """Issue a signed JWT access token."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    cache = get_cache_client()
    if cache.get(f"revoked_token:{token}"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out.",
        )
    return payload


def revoke_token(token: str) -> None:
    """Mark a JWT token as revoked until its natural expiration."""
    settings = get_settings()
    cache = get_cache_client()
    cache.set(f"revoked_token:{token}", "1", ttl_seconds=settings.access_token_expire_minutes * 60)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
    db: Session = Depends(get_db),
):
    """Resolve the currently authenticated User from Bearer JWT."""
    from app.database.models.user import User

    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload.")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found.")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable:
    """FastAPI dependency enforcing role membership."""

    def dependency(current_user=Depends(get_current_user)):
        try:
            user_role = UserRole(current_user.role)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unrecognized user role.") from exc

        if user_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user_role.value}' is not authorized for this action.",
            )
        return current_user

    return dependency


def check_rate_limit(request: Request) -> None:
    """Lightweight sliding-window rate limiter backed by Redis or memory."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    bucket_key = f"ratelimit:{client_ip}:{int(datetime.now(timezone.utc).timestamp() // 60)}"
    cache = get_cache_client()
    count = cache.incr(bucket_key, ttl_seconds=65)
    if count > settings.rate_limit_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
        )
