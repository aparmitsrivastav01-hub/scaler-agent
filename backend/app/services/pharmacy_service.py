import math
import re
from typing import Any, Optional

import httpx

from app.core.config import secret_is_configured, settings


class PharmacyProviderError(RuntimeError):
    """A redacted Geoapify configuration or provider error."""


class PharmacyService:
    """Search Geoapify places and return provider-sourced pharmacy details."""

    PLACES_URL = "https://api.geoapify.com/v2/places"
    DETAILS_URL = "https://api.geoapify.com/v2/place-details"
    GEOCODE_URL = "https://api.geoapify.com/v1/geocode/search"
    CATEGORIES = "healthcare.pharmacy,commercial.health_and_beauty.pharmacy"
    SOURCE = "Geoapify / OpenStreetMap"
    GENERIC_TERMS = (
        "jan aushadhi", "janaushadhi", "janaushadhi", "pradhan mantri bhartiya janaushadhi",
        "pmbjk", "generic medicine", "generic medical", "dava india",
    )
    JAN_AUSHADHI_TERMS = (
        "jan aushadhi", "janaushadhi", "pradhan mantri bhartiya janaushadhi", "pmbjk",
    )
    NON_RETAIL_NAME_PATTERN = re.compile(
        r"\bvet\b|veterinar|diagnostic|patholog|laborator|scan\s*(?:centre|center)",
        re.IGNORECASE,
    )

    def __init__(self):
        self.api_key = settings.GEOAPIFY_API_KEY
        self.enabled = secret_is_configured(self.api_key)

    def _require_key(self) -> None:
        if not self.enabled:
            raise PharmacyProviderError("Geoapify API key is not configured")

    @staticmethod
    def _distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        earth_radius = 6_371_000
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        d_phi = math.radians(lat2 - lat1)
        d_lam = math.radians(lon2 - lon1)
        value = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
        return 2 * earth_radius * math.asin(min(1.0, math.sqrt(value)))

    @classmethod
    def _classify(cls, name: str, categories: list[str]) -> tuple[str, str]:
        normalized = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        folded = normalized.replace(" ", "")
        if any(term in normalized or term.replace(" ", "") in folded for term in cls.JAN_AUSHADHI_TERMS):
            return "JAN_AUSHADHI", "Jan Aushadhi Kendra"
        if any(term in normalized for term in cls.GENERIC_TERMS):
            return "GENERIC", "Generic medicine store"
        # A Geoapify pharmacy result with no explicit generic identity stays private.
        return "PRIVATE", "Private medical store"

    @staticmethod
    def _first_string(*values: Any) -> Optional[str]:
        for value in values:
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    @classmethod
    def _normalize_place(
        cls,
        feature: dict[str, Any],
        origin: Optional[tuple[float, float]] = None,
    ) -> Optional[dict[str, Any]]:
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []
        try:
            lat_value = props.get("lat") if props.get("lat") is not None else coordinates[1]
            lon_value = props.get("lon") if props.get("lon") is not None else coordinates[0]
            lat = float(lat_value)
            lon = float(lon_value)
        except (IndexError, TypeError, ValueError):
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None

        name = cls._first_string(props.get("name"), props.get("address_line1"))
        place_id = cls._first_string(props.get("place_id"), feature.get("id"))
        if not name or not place_id:
            return None
        # OSM/Geoapify can contain pharmacy-tagged veterinary and diagnostic services.
        # These are not suitable candidates for human medicine orders.
        if cls.NON_RETAIL_NAME_PATTERN.search(name):
            return None

        contact = props.get("contact") if isinstance(props.get("contact"), dict) else {}
        phone = cls._first_string(contact.get("phone"), props.get("phone"))
        category, category_label = cls._classify(name, props.get("categories") or [])
        distance = cls._distance_meters(*origin, lat, lon) if origin else None
        return {
            "pharmacy_id": place_id,
            "name": name,
            "category": category,
            "category_label": category_label,
            "address": cls._first_string(props.get("formatted"), props.get("address_line2"), props.get("address")),
            "latitude": lat,
            "longitude": lon,
            "distance_meters": round(distance) if distance is not None else None,
            "phone": phone,
            "phone_source": cls.SOURCE if phone else None,
            "website": cls._first_string(contact.get("website"), props.get("website")),
            "opening_hours": cls._first_string(props.get("opening_hours"), props.get("opening_hours_text")),
            "source": cls.SOURCE,
            "provider_categories": props.get("categories") or [],
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={lat},{lon}",
        }

    async def _request(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        self._require_key()
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.get(url, params=params, headers={"x-api-key": self.api_key})
        except httpx.RequestError as exc:
            raise PharmacyProviderError(f"Geoapify network request failed ({type(exc).__name__})") from None
        if not response.is_success:
            try:
                detail = response.json().get("message") or response.json().get("error", {}).get("message")
            except Exception:
                detail = None
            message = str(detail or "Geoapify rejected the request").replace(self.api_key, "[REDACTED]")
            raise PharmacyProviderError(f"Geoapify returned HTTP {response.status_code}: {message[:300]}")
        try:
            return response.json()
        except ValueError:
            raise PharmacyProviderError("Geoapify returned invalid JSON") from None

    async def _fetch_places(self, latitude: float, longitude: float, radius_km: float) -> list[dict[str, Any]]:
        data = await self._request(self.PLACES_URL, {
            "categories": self.CATEGORIES,
            "filter": f"circle:{longitude},{latitude},{radius_km * 1000:g}",
            "bias": f"proximity:{longitude},{latitude}",
            "limit": 100,
            "lang": "en",
        })
        return data.get("features", [])

    async def find_nearby_pharmacies(
        self,
        latitude: float,
        longitude: float,
        pharmacy_type: str = "ALL",
        radius_km: float = 5,
    ) -> dict[str, Any]:
        self._require_key()
        requested_type = pharmacy_type.upper()
        if requested_type not in {"GENERIC", "PRIVATE", "ALL"}:
            raise ValueError("pharmacy_type must be GENERIC, PRIVATE, or ALL")
        origin = (latitude, longitude)

        async def search(radius: float) -> list[dict[str, Any]]:
            features = await self._fetch_places(latitude, longitude, radius)
            normalized: dict[str, dict[str, Any]] = {}
            for feature in features:
                pharmacy = self._normalize_place(feature, origin)
                if not pharmacy:
                    continue
                if requested_type == "GENERIC" and pharmacy["category"] == "PRIVATE":
                    continue
                if requested_type == "PRIVATE" and pharmacy["category"] != "PRIVATE":
                    continue
                normalized[pharmacy["pharmacy_id"]] = pharmacy
            return sorted(normalized.values(), key=lambda item: item["distance_meters"] or 0)

        results = await search(radius_km)
        used_radius = radius_km
        if radius_km < 10 and len(results) < 3:
            expanded = await search(10)
            if len(expanded) > len(results):
                results = expanded
                used_radius = 10
        return {
            "pharmacies": results,
            "count": len(results),
            "search_radius_km": used_radius,
            "expanded_radius": used_radius > radius_km,
            "distance_method": "straight-line distance calculated from returned coordinates",
            "source": self.SOURCE,
        }

    async def get_pharmacy_details(self, pharmacy_id: str) -> Optional[dict[str, Any]]:
        data = await self._request(self.DETAILS_URL, {"id": pharmacy_id, "features": "details"})
        features = data.get("features") or []
        return self._normalize_place(features[0]) if features else None

    async def geocode_address(self, address: str) -> Optional[dict[str, Any]]:
        data = await self._request(self.GEOCODE_URL, {"text": address, "filter": "countrycode:in", "limit": 1, "format": "json"})
        results = data.get("results") or []
        if not results:
            return None
        place = results[0]
        return {
            "latitude": float(place["lat"]),
            "longitude": float(place["lon"]),
            "formatted_address": self._first_string(place.get("formatted"), place.get("address_line1")) or address,
            "source": self.SOURCE,
        }
