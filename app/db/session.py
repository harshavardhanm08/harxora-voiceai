from datetime import timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.models import Base, Message, Participant, Room, TurnEvent, utcnow

settings = get_settings()
engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session():
    async with SessionLocal() as session:
        yield session


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Add columns introduced after a database file was created, so an
        # older local database keeps working instead of erroring out.
        for table in Base.metadata.sorted_tables:
            rows = await conn.execute(text(f"PRAGMA table_info({table.name})"))
            existing = {row[1] for row in rows}
            if not existing:
                continue
            for column in table.columns:
                if column.name not in existing:
                    col_type = column.type.compile(dialect=conn.dialect)
                    await conn.execute(
                        text(
                            f"ALTER TABLE {table.name} "
                            f"ADD COLUMN {column.name} {col_type}"
                        )
                    )


async def purge_expired(retention_days: int | None = None) -> int:
    """Delete rooms (and their data) older than the retention window."""
    days = retention_days if retention_days is not None else settings.retention_days
    cutoff = utcnow() - timedelta(days=days)
    async with SessionLocal() as session:
        result = await session.execute(
            select(Room.id).where(Room.created_at < cutoff)
        )
        room_ids = [row[0] for row in result]
        for room_id in room_ids:
            await session.execute(delete(Message).where(Message.room_id == room_id))
            await session.execute(
                delete(TurnEvent).where(TurnEvent.room_id == room_id)
            )
            await session.execute(
                delete(Participant).where(Participant.room_id == room_id)
            )
            await session.execute(delete(Room).where(Room.id == room_id))
        await session.commit()
    return len(room_ids)
