from fastapi import APIRouter, HTTPException

from app.schemas.pharmacy import NearbyPharmacyRequest, NearbyPharmacyResponse, PharmacyResponse, PharmacySearchRequest
from app.services.pharmacy_service import PharmacyProviderError, PharmacyService

router = APIRouter()


async def _search(request: NearbyPharmacyRequest) -> NearbyPharmacyResponse:
    try:
        result = await PharmacyService().find_nearby_pharmacies(
            latitude=request.latitude,
            longitude=request.longitude,
            pharmacy_type=request.pharmacy_type.value,
            radius_km=request.radius_km,
        )
    except PharmacyProviderError as exc:
        status = 503 if "not configured" in str(exc).lower() else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return NearbyPharmacyResponse(**result)


@router.post("/search", response_model=NearbyPharmacyResponse)
async def search_pharmacies(request: PharmacySearchRequest):
    return await _search(request)


@router.get("/{pharmacy_id}", response_model=PharmacyResponse)
async def get_pharmacy_details(pharmacy_id: str):
    try:
        pharmacy = await PharmacyService().get_pharmacy_details(pharmacy_id)
    except PharmacyProviderError as exc:
        status = 503 if "not configured" in str(exc).lower() else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    if not pharmacy:
        raise HTTPException(status_code=404, detail="Pharmacy details were not found by the provider")
    return pharmacy

