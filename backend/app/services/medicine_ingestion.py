import csv
import os
from typing import List, Dict, Any
from datetime import datetime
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
        """Ingest validated records into database."""
        successful_imports = 0
        failed_imports = 0
        duplicate_ids = []
        validation_errors = []
        
        # Check for existing IDs to detect duplicates
        existing_ids_result = await session.execute(select(Medicine.id))
        existing_ids = {row[0] for row in existing_ids_result.fetchall()}
        
        for idx, record in enumerate(records):
            is_valid, errors = self.validate_record(record, idx)
            
            if not is_valid:
                failed_imports += 1
                validation_errors.extend(errors)
                continue
            
            medicine_id = int(record['id'])
            
            # Check for duplicate ID
            if medicine_id in existing_ids:
                duplicate_ids.append(medicine_id)
                failed_imports += 1
                validation_errors.append(f"Row {idx + 1}: Duplicate ID {medicine_id}")
                continue
            
            try:
                medicine = Medicine(
                    id=medicine_id,
                    brand_name=record['brand_name'].strip(),
                    active_salt=record['active_salt'].strip(),
                    dosage_form=record['dosage_form'].strip(),
                    private_brand_price=float(record['private_brand_price']),
                    jan_aushadhi_price=float(record['jan_aushadhi_price']),
                    dava_india_price=float(record['dava_india_price']),
                    category=record['category'].strip()
                )
                
                session.add(medicine)
                existing_ids.add(medicine_id)
                successful_imports += 1
                
            except Exception as e:
                failed_imports += 1
                validation_errors.append(f"Row {idx + 1}: Database error - {str(e)}")
        
        await session.commit()
        
        return IngestionReport(
            total_records=len(records),
            successful_imports=successful_imports,
            failed_imports=failed_imports,
            duplicate_ids=duplicate_ids,
            validation_errors=validation_errors,
            timestamp=datetime.utcnow().isoformat()
        )
    
    async def run_ingestion(self, session: AsyncSession) -> IngestionReport:
        """Run complete ingestion process."""
        # Validate CSV structure
        is_valid, errors = self.validate_csv_structure()
        if not is_valid:
            return IngestionReport(
                total_records=0,
                successful_imports=0,
                failed_imports=0,
                duplicate_ids=[],
                validation_errors=[{"error": err} for err in errors],
                timestamp=datetime.utcnow().isoformat()
            )
        
        # Read records
        records = self.read_csv_records()
        
        # Ingest to database
        report = await self.ingest_to_database(session, records)
        
        return report
