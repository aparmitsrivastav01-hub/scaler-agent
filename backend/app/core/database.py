import logging
import os
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import BACKEND_ROOT, settings
from app.models import Base
from app.models.medicine import Medicine
from app.services.medicine_ingestion import MedicineIngestionService

logger = logging.getLogger(__name__)
CATALOGUE_CSV = BACKEND_ROOT / "data" / "MedEasy_catalogue_500_complete.csv"

# Create async engine
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True
)

# Create async session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)


async def get_db() -> AsyncSession:
    """Dependency for getting async database sessions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db():
    """Create the schema and load/verify the bundled 508-row catalogue."""
    database_url = make_url(settings.DATABASE_URL)
    if database_url.drivername.startswith("sqlite"):
        configured_path = database_url.database
        if configured_path and configured_path != ":memory:":
            database_path = Path(configured_path).resolve()
            parent = database_path.parent
            if not parent.is_dir() or not os.access(parent, os.W_OK):
                raise RuntimeError(f"SQLite database directory is missing or not writable: {parent}")
        else:
            database_path = None

        if os.getenv("RENDER") and database_path is not None:
            persistent_root = Path("/var/data")
            try:
                on_persistent_disk = database_path.is_relative_to(persistent_root)
            except ValueError:
                on_persistent_disk = False
            if not on_persistent_disk:
                logger.warning(
                    "Render SQLite path %s is ephemeral. The medicine catalogue will be rebuilt from CSV "
                    "on startup; user or conversation state is not persistent.",
                    database_path,
                )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    ingestion = MedicineIngestionService(str(CATALOGUE_CSV))
    async with AsyncSessionLocal() as session:
        report = await ingestion.run_ingestion(session)
        count = await session.scalar(select(func.count()).select_from(Medicine))
        if (
            report.total_records != settings.CATALOGUE_EXPECTED_RECORDS
            or report.successful_imports != settings.CATALOGUE_EXPECTED_RECORDS
            or report.failed_imports
            or report.duplicate_ids
            or count != settings.CATALOGUE_EXPECTED_RECORDS
        ):
            raise RuntimeError(
                "Medicine catalogue startup validation failed "
                f"(source={report.total_records}, imported={report.successful_imports}, "
                f"failed={report.failed_imports}, database={count}, "
                f"duplicate_ids={len(report.duplicate_ids)})."
            )
        logger.info("Medicine catalogue ready: %d records; duplicate IDs: 0", count)
