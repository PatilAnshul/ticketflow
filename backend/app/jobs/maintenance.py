import argparse
import asyncio
import logging

from sqlalchemy import delete, func

from app.db.session import SessionLocal, engine
from app.models import Session
from app.services.generator import expire_events, generator_tick
from app.services.reservations import expire_holds
from app.services.removals import purge_cancelled_bookings

logger = logging.getLogger("ticketflow.maintenance")


async def run(once=False):
    try:
        while True:
            try:
                async with SessionLocal() as db:
                    holds = await expire_holds(db)
                    await purge_cancelled_bookings(db)
                    events = await expire_events(db)
                    generated = await generator_tick(db)
                    async with db.begin():
                        await db.execute(delete(Session).where(Session.expires_at <= func.clock_timestamp()))
                if holds or events or generated:
                    logger.info(
                        "Expired holds=%s events=%s; generated=%s",
                        holds,
                        events,
                        generated["event_id"] if generated else None,
                    )
            except Exception:
                logger.exception("Maintenance pass failed")
                if once:
                    raise
            if once:
                return
            await asyncio.sleep(10)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Expire holds/listings and run the local event generator.")
    parser.add_argument("--once", action="store_true")
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(parser.parse_args().once))
