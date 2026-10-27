from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import COOKIE_NAME, Account, current_user
from app.db.session import get_db
from app.schemas.auth import AccountOut, LoginIn, ProfileIn, RegisterIn
from app.services import auth

router = APIRouter(prefix="/auth", tags=["Accounts"])
DB = Annotated[AsyncSession, Depends(get_db)]
Customer = Annotated[Account, Depends(current_user)]


def session_cookie(response: Response, token: str):
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/",
    )


@router.post("/register", response_model=AccountOut, status_code=201)
async def register(data: RegisterIn, response: Response, db: DB):
    account, token = await auth.authenticate(db, data)
    session_cookie(response, token)
    return account


@router.post("/login", response_model=AccountOut)
async def login(data: LoginIn, response: Response, db: DB):
    account, token = await auth.authenticate(db, data)
    session_cookie(response, token)
    return account


@router.get("/me", response_model=AccountOut)
async def me(account: Customer):
    return account


@router.patch("/me", response_model=AccountOut)
async def profile(data: ProfileIn, account: Customer, db: DB):
    return await auth.update_profile(db, account, data.name)


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, account: Customer, db: DB):
    await auth.logout(db, request.cookies[COOKIE_NAME])
    response.delete_cookie(COOKIE_NAME, path="/")
