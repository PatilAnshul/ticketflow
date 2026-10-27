import asyncio
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import Account, DUMMY_HASH, digest, passwords
from app.models import Session, User
from app.schemas.auth import LoginIn, RegisterIn


async def authenticate(db: AsyncSession, data: LoginIn | RegisterIn) -> tuple[Account, str]:
    email = str(data.email).lower()
    hashed = await asyncio.to_thread(passwords.hash, data.password) if isinstance(data, RegisterIn) else None
    async with db.begin():
        user = await db.scalar(select(User).where(User.email == email))
        if isinstance(data, RegisterIn):
            if user:
                raise AppError(409, "email_taken", "That email address is already registered.")
            user = User(email=email, name=data.name.strip(), password_hash=hashed)
            db.add(user)
            await db.flush()
        else:
            valid = await asyncio.to_thread(
                passwords.verify, data.password, user.password_hash if user else DUMMY_HASH
            )
            if not user or not valid:
                raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        now = await db.scalar(select(func.clock_timestamp()))
        db.add(
            Session(
                user_id=user.id,
                token_hash=digest(token),
                csrf_token=csrf,
                expires_at=now + timedelta(hours=get_settings().session_hours),
            )
        )
        return Account(user.id, user.email, user.name, user.role, csrf), token


async def logout(db: AsyncSession, token: str):
    async with db.begin():
        await db.execute(delete(Session).where(Session.token_hash == digest(token)))


async def update_profile(db: AsyncSession, account: Account, name: str):
    async with db.begin():
        user = await db.get(User, account.id)
        user.name = name.strip()
        return Account(user.id, user.email, user.name, user.role, account.csrf_token)
