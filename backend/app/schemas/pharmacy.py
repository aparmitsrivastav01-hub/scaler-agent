from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PharmacyType(str, Enum):
    GENERIC = "GENERIC"
    PRIVATE = "PRIVATE"
    ALL = "ALL"


class LocationCoordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    source: str = Field(pattern="^(browser|manual)$")


class NearbyPharmacyRequest(LocationCoordinates):
    pharmacy_type: PharmacyType = PharmacyType.ALL
    radius_km: float = Field(default=5, gt=0, le=10)


class PharmacyResponse(BaseModel):
    pharmacy_id: str
    name: str
    category: str
    category_label: str
    address: Optional[str] = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    distance_meters: Optional[int] = Field(default=None, ge=0)
    phone: Optional[str] = None
    phone_source: Optional[str] = None
    website: Optional[str] = None
    opening_hours: Optional[str] = None
    source: str
    provider_categories: list[str] = Field(default_factory=list)
    directions_url: str


class NearbyPharmacyResponse(BaseModel):
    pharmacies: list[PharmacyResponse]
    count: int = Field(ge=0)
    search_radius_km: float = Field(gt=0, le=10)
    expanded_radius: bool
    distance_method: str
    source: str


class PharmacySearchRequest(NearbyPharmacyRequest):
    pass


class GeocodeRequest(BaseModel):
    address: str = Field(min_length=3, max_length=200)


class GeocodeResponse(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    formatted_address: str
    source: str

