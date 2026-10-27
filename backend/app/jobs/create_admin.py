import argparse
import asyncio
import getpass

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select

from app.core.security import passwords
from app.db.session import SessionLocal, engine
from app.models import User


async def create(email: str, name: str, password: str):
    try:
        async with SessionLocal.begin() as db:
            user = await db.scalar(select(User).where(User.email == email.lower()))
            if user:
                raise SystemExit("This account exists. This command only creates new administrators.")
            db.add(User(email=email.lower(), name=name, password_hash=passwords.hash(password), role="admin"))
        print("Administrator created.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create an administrator without exposing registration privileges."
    )
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    email = str(TypeAdapter(EmailStr).validate_python(args.email))
    password = getpass.getpass("Password (10–128 characters): ")
    if not 10 <= len(password) <= 128:
        raise SystemExit("Password must be between 10 and 128 characters.")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    asyncio.run(create(email, args.name, password))
