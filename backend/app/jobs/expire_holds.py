import argparse
import asyncio
import logging

from sqlalchemy import delete, func

from app.db.session import SessionLocal, engine
from app.models import Session
from app.services.reservations import expire_holds


async def run(once: bool):
    try:
        while True:
            async with SessionLocal() as db:
                count = await expire_holds(db)
                async with db.begin():
                    await db.execute(delete(Session).where(Session.expires_at <= func.clock_timestamp()))
            if count:
                logging.info("Expired %s reservations", count)
            if once:
                return
            await asyncio.sleep(30)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Release expired holds and remove expired login sessions.")
    parser.add_argument("--once", action="store_true")
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(parser.parse_args().once))
