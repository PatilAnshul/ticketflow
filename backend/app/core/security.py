import hashlib
import secrets
from dataclasses import dataclass
from uuid import UUID

from fastapi import Request
from pwdlib import PasswordHash
from sqlalchemy import func, select

from app.core.errors import AppError
from app.db.session import SessionLocal
from app.models import Session, User

passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash("unused-password-for-timing")
COOKIE_NAME = "ticketflow_session"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Account:
    id: UUID
    email: str
    name: str
    role: str
    csrf_token: str


async def current_user(request: Request) -> Account:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise AppError(401, "unauthenticated", "Sign in to continue.")
    async with SessionLocal() as db:
        result = (
            await db.execute(
                select(User, Session)
                .join(Session, Session.user_id == User.id)
                .where(Session.token_hash == digest(token), Session.expires_at > func.clock_timestamp())
            )
        ).first()
        if not result:
            raise AppError(401, "session_expired", "Your session has expired. Please sign in again.")
        user, session = result
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), session.csrf_token):
                raise AppError(403, "csrf_failed", "Refresh the page and try again.")
        return Account(user.id, user.email, user.name, user.role, session.csrf_token)


async def admin_user(request: Request) -> Account:
    account = await current_user(request)
    if account.role != "admin":
        raise AppError(403, "forbidden", "Administrator access is required.")
    return account
