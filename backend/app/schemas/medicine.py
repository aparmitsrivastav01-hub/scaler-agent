from pydantic import BaseModel, Field
from typing import Optional


class MedicineBase(BaseModel):
    """Base medicine schema."""
    brand_name: str
    active_salt: str
    dosage_form: str
    private_brand_price: float
    jan_aushadhi_price: float
    dava_india_price: float
    category: str


class MedicineCreate(MedicineBase):
    """Schema for creating a medicine record."""
    id: int


class MedicineResponse(MedicineBase):
    """Schema for medicine response."""
    id: int
    
    class Config:
        from_attributes = True


class MedicineSearchRequest(BaseModel):
    """Schema for medicine search request."""
    q: str = Field(..., description="Search query for medicine name or active salt")
    strength: Optional[str] = Field(None, description="Medicine strength (e.g., '500 mg')")
    dosage_form: Optional[str] = Field(None, description="Dosage form (e.g., 'Tablet', 'Syrup')")


class MedicinePricing(BaseModel):
    """Schema for medicine pricing information."""
    private_brand: float
    jan_aushadhi: float
    dava_india: float


class MedicineDetailResponse(BaseModel):
    """Detailed medicine response with pricing."""
    medicine_id: int
    brand_name: str
    active_salt: str
    dosage_form: str
    pricing: MedicinePricing
    category: str
    
    class Config:
        from_attributes = True


class PriceComparisonRequest(BaseModel):
    """Schema for price comparison request."""
    medicine_ids: list[int] = Field(..., description="List of medicine IDs to compare")


class PriceComparisonResult(BaseModel):
    """Schema for price comparison result."""
    medicine_id: int
    brand_name: str
    active_salt: str
    pricing: MedicinePricing
    lowest_price: float
    lowest_price_source: str
    potential_savings: Optional[float] = None
    savings_note: Optional[str] = None


class IngestionReport(BaseModel):
    """Schema for CSV ingestion report."""
    total_records: int
    successful_imports: int
    failed_imports: int
    duplicate_ids: list[int]
    validation_errors: list[dict]
    timestamp: str
