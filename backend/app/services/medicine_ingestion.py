import csv
import os
from typing import List, Dict, Any
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.medicine import Medicine
from app.schemas.medicine import IngestionReport


class MedicineIngestionService:
    """Service for ingesting MedEasy CSV catalogue into database."""
    
    REQUIRED_COLUMNS = [
        "id", "brand_name", "active_salt", "dosage_form",
        "private_brand_price", "jan_aushadhi_price", "dava_india_price", "category"
    ]
    EXPECTED_RECORD_COUNT = 508
    
    def __init__(self, csv_path: str):
        self.csv_path = csv_path
        
    def validate_csv_structure(self) -> tuple[bool, List[str]]:
        """Validate CSV has required columns."""
        if not os.path.exists(self.csv_path):
            return False, [f"CSV file not found: {self.csv_path}"]
        
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            columns = reader.fieldnames
            
            if columns is None:
                return False, ["CSV file is empty or has no headers"]
            
            missing_columns = [col for col in self.REQUIRED_COLUMNS if col not in columns]
            if missing_columns:
                return False, [f"Missing required columns: {', '.join(missing_columns)}"]
        
        return True, []
    
    def read_csv_records(self) -> List[Dict[str, Any]]:
        """Read and parse CSV records."""
        records = []
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                records.append(row)
        return records
    
    def validate_record(self, record: Dict[str, Any], index: int) -> tuple[bool, List[str]]:
        """Validate a single medicine record."""
        errors = []
        
        # Check required fields are present
        for col in self.REQUIRED_COLUMNS:
            if col not in record or not record[col]:
                errors.append(f"Row {index + 1}: Missing or empty field '{col}'")
        
        # Validate ID is numeric
        try:
            int(record.get('id', 0))
        except (ValueError, TypeError):
            errors.append(f"Row {index + 1}: Invalid ID format")
        
        # Validate price fields are numeric
        price_fields = ['private_brand_price', 'jan_aushadhi_price', 'dava_india_price']
        for field in price_fields:
            try:
                float(record.get(field, 0))
            except (ValueError, TypeError):
                errors.append(f"Row {index + 1}: Invalid {field} format")
        
        return len(errors) == 0, errors
    
    async def ingest_to_database(
        self, 
        session: AsyncSession,
        records: List[Dict[str, Any]]
    ) -> IngestionReport:
        """Upsert the bundled catalogue so repeated application startup is safe."""
        successful_imports = 0
        failed_imports = 0
        duplicate_ids = []
        validation_errors = []
        source_ids = set()
        existing_result = await session.execute(select(Medicine))
        existing_by_id = {medicine.id: medicine for medicine in existing_result.scalars().all()}
        price_fields = ("private_brand_price", "jan_aushadhi_price", "dava_india_price")
        text_fields = ("brand_name", "active_salt", "dosage_form", "category")
        
        for idx, record in enumerate(records):
            is_valid, errors = self.validate_record(record, idx)
            
            if not is_valid:
                failed_imports += 1
                validation_errors.extend(errors)
                continue
            
            medicine_id = int(record['id'])
            if medicine_id in source_ids:
                duplicate_ids.append(medicine_id)
                failed_imports += 1
                validation_errors.append(f"Row {idx + 1}: Duplicate catalogue ID {medicine_id}")
                continue
            source_ids.add(medicine_id)

            values = {
                "brand_name": record["brand_name"].strip(),
                "active_salt": record["active_salt"].strip(),
                "dosage_form": record["dosage_form"].strip(),
                "private_brand_price": float(record["private_brand_price"]),
                "jan_aushadhi_price": float(record["jan_aushadhi_price"]),
                "dava_india_price": float(record["dava_india_price"]),
                "category": record["category"].strip(),
            }
            medicine = existing_by_id.get(medicine_id)
            if medicine is None:
                medicine = Medicine(id=medicine_id, **values)
                session.add(medicine)
                existing_by_id[medicine_id] = medicine
            else:
                for field in (*text_fields, *price_fields):
                    if getattr(medicine, field) != values[field]:
                        setattr(medicine, field, values[field])
            successful_imports += 1

        unexpected_ids = set(existing_by_id) - source_ids
        if unexpected_ids:
            failed_imports += len(unexpected_ids)
            validation_errors.append(
                f"Database contains {len(unexpected_ids)} IDs not present in the bundled catalogue"
            )
        
        await session.commit()
        
        return IngestionReport(
            total_records=len(records),
            successful_imports=successful_imports,
            failed_imports=failed_imports,
            duplicate_ids=duplicate_ids,
            validation_errors=validation_errors,
            timestamp=datetime.now(timezone.utc).isoformat()
        )
    
    async def run_ingestion(self, session: AsyncSession) -> IngestionReport:
        """Validate and idempotently reconcile the database with the supplied CSV."""
        # Validate CSV structure
        is_valid, errors = self.validate_csv_structure()
        if not is_valid:
            return IngestionReport(
                total_records=0,
                successful_imports=0,
                failed_imports=0,
                duplicate_ids=[],
                validation_errors=errors,
                timestamp=datetime.now(timezone.utc).isoformat()
            )
        
        # Read records
        records = self.read_csv_records()
        if len(records) != self.EXPECTED_RECORD_COUNT:
            return IngestionReport(
                total_records=len(records),
                successful_imports=0,
                failed_imports=1,
                duplicate_ids=[],
                validation_errors=[
                    f"Expected {self.EXPECTED_RECORD_COUNT} catalogue rows, found {len(records)}"
                ],
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        
        # Ingest to database
        report = await self.ingest_to_database(session, records)
        
        return report
