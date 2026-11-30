from fastapi import APIRouter, HTTPException

from app.schemas.pharmacy import GeocodeRequest, GeocodeResponse, NearbyPharmacyRequest, NearbyPharmacyResponse
from app.services.pharmacy_service import PharmacyProviderError, PharmacyService

router = APIRouter()


@router.post("/nearby", response_model=NearbyPharmacyResponse)
async def find_nearby_pharmacies(request: NearbyPharmacyRequest):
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


@router.post("/geocode", response_model=GeocodeResponse)
async def geocode_manual_location(request: GeocodeRequest):
    try:
        result = await PharmacyService().geocode_address(request.address.strip())
    except PharmacyProviderError as exc:
        status = 503 if "not configured" in str(exc).lower() else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    if not result:
        raise HTTPException(status_code=404, detail="No matching address found. Try a nearby landmark or PIN code.")
    return result

