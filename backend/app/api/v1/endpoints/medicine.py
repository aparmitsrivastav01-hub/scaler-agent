from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.core.database import get_db
from app.schemas.medicine import (
    MedicineSearchRequest,
    MedicineDetailResponse,
    PriceComparisonRequest,
    PriceComparisonResult,
    IngestionReport
)
from app.services.medicine_search import MedicineSearchService
from app.services.medicine_ingestion import MedicineIngestionService
from app.services.price_comparison import PriceComparisonService
from pathlib import Path

router = APIRouter()


@router.post("/search", response_model=List[MedicineDetailResponse])
async def search_medicines(
    request: MedicineSearchRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Search medicines by brand name or active salt.
    Supports Hindi, English, and Hinglish queries.
    """
    search_service = MedicineSearchService()
    results = await search_service.search_medicine_catalogue(
        db,
        query=request.q,
        strength=request.strength,
        dosage_form=request.dosage_form
    )
    
    if not results:
        raise HTTPException(status_code=404, detail="No medicines found matching the query")
    
    return results


@router.get("/{medicine_id}", response_model=MedicineDetailResponse)
async def get_medicine(
    medicine_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get medicine details by ID."""
    search_service = MedicineSearchService()
    result = await search_service.get_medicine_by_id(db, medicine_id)
    
    if not result:
        raise HTTPException(status_code=404, detail=f"Medicine with ID {medicine_id} not found")
    
    return result


@router.post("/compare", response_model=List[PriceComparisonResult])
async def compare_medicines(
    request: PriceComparisonRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Compare prices of multiple medicines.
    Returns lowest price and potential savings.
    """
    search_service = MedicineSearchService()
    comparison_service = PriceComparisonService()
    
    results = []
    for medicine_id in request.medicine_ids:
        medicine = await search_service.get_medicine_by_id(db, medicine_id)
        if medicine:
            comparison = comparison_service.compare_medicine_prices(medicine)
            results.append(comparison)
    
    if not results:
        raise HTTPException(status_code=404, detail="No valid medicines found for comparison")
    
    return results


@router.post("/ingest", response_model=IngestionReport)
async def ingest_medicines(db: AsyncSession = Depends(get_db)):
    """
    Ingest MedEasy catalogue CSV into database.
    This endpoint should be called once to populate the database.
    """
    csv_path = Path(__file__).resolve().parents[4] / "data" / "MedEasy_catalogue_500_complete.csv"
    
    ingestion_service = MedicineIngestionService(csv_path)
    report = await ingestion_service.run_ingestion(db)
    
    return report
