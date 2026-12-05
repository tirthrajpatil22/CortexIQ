"""
CortexIQ Authentication API

Supports:
- Admin login through configured ADMIN_USERNAME / ADMIN_PASSWORD
- Student / Faculty registration
- Student / Faculty login
- JWT token generation
- Duplicate username protection
- Password hashing
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User, UserRole


router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Request models
# ─────────────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(default="student")


# ─────────────────────────────────────────────────────────────────────────────
# Login
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/login")
async def login(
    req: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    username = req.username.strip()

    # ── Admin login ──────────────────────────────────────────────────────────
    if (
        username == settings.ADMIN_USERNAME
        and req.password == settings.ADMIN_PASSWORD
    ):
        token = create_access_token(
            {
                "sub": settings.ADMIN_USERNAME,
                "username": settings.ADMIN_USERNAME,
                "role": "admin",
            }
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": "admin",
                "username": settings.ADMIN_USERNAME,
                "role": "admin",
            },
        }

    # ── Registered user login ────────────────────────────────────────────────
    result = await db.execute(
        select(User).where(User.username == username)
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated",
        )

    if not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token = create_access_token(
        {
            "sub": user.id,
            "username": user.username,
            "role": user.role.value if hasattr(user.role, "value") else str(user.role),
        }
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "role": user.role.value if hasattr(user.role, "value") else str(user.role),
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# Registration
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/register")
async def register(
    req: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    username = req.username.strip()

    if not username:
        raise HTTPException(
            status_code=400,
            detail="Username cannot be empty",
        )

    # Never allow somebody to register the admin account.
    if username.lower() == settings.ADMIN_USERNAME.lower():
        raise HTTPException(
            status_code=400,
            detail="This username is reserved",
        )

    # Validate role.
    requested_role = req.role.strip().lower()

    if requested_role not in {"student", "faculty"}:
        raise HTTPException(
            status_code=400,
            detail="Role must be student or faculty",
        )

    # Check duplicate username.
    result = await db.execute(
        select(User).where(User.username == username)
    )
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Username already exists",
        )

    # Map role string to SQLAlchemy enum.
    role = (
        UserRole.STUDENT
        if requested_role == "student"
        else UserRole.FACULTY
    )

    user = User(
        id=str(uuid.uuid4()),
        username=username,
        hashed_password=hash_password(req.password),
        role=role,
        is_active=True,
    )

    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Automatically log the user in after registration.
    token = create_access_token(
        {
            "sub": user.id,
            "username": user.username,
            "role": requested_role,
        }
    )

    return {
        "message": "Account created successfully",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "role": requested_role,
        },
    }