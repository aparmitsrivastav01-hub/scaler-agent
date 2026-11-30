import asyncio
import csv
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base
from app.models.medicine import Medicine
from app.services.medicine_ingestion import MedicineIngestionService


def test_bundled_catalogue_ingestion_is_idempotent_and_preserves_prices():
    async def run():
        catalogue_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "MedEasy_catalogue_500_complete.csv"
        )
        service = MedicineIngestionService(str(catalogue_path))
        with catalogue_path.open(encoding="utf-8-sig", newline="") as csv_file:
            first_source_record = next(csv.DictReader(csv_file))

        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as session:
            first = await service.run_ingestion(session)
        async with sessions() as session:
            second = await service.run_ingestion(session)
            row_count = await session.scalar(select(func.count()).select_from(Medicine))
            first_record = await session.get(Medicine, int(first_source_record["id"]))

        assert first.total_records == second.total_records == 508
        assert first.successful_imports == second.successful_imports == 508
        assert first.failed_imports == second.failed_imports == 0
        assert first.duplicate_ids == second.duplicate_ids == []
        assert row_count == 508
        assert first_record.private_brand_price == float(first_source_record["private_brand_price"])
        assert first_record.jan_aushadhi_price == float(first_source_record["jan_aushadhi_price"])
        assert first_record.dava_india_price == float(first_source_record["dava_india_price"])
        await engine.dispose()

    asyncio.run(run())
