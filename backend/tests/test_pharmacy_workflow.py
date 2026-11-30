import asyncio
import httpx
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.orders import PrepareWhatsAppOrderRequest
from app.schemas.pharmacy import LocationCoordinates, NearbyPharmacyRequest
from app.api.v1.endpoints import location as location_endpoint
from app.api.v1.endpoints import conversation as conversation_endpoint
from app.schemas.conversation import ConversationRequest
from app.services.gemini_agent import GeminiAgent
from app.services.gemini_tools import GeminiTools
from app.services.pharmacy_service import PharmacyProviderError, PharmacyService
from app.services.whatsapp_service import WhatsAppService


def feature(place_id, name, latitude, longitude, phone=None):
    props = {
        "place_id": place_id,
        "name": name,
        "lat": latitude,
        "lon": longitude,
        "formatted": f"{place_id} address",
        "categories": ["healthcare.pharmacy"],
    }
    if phone:
        props["contact"] = {"phone": phone}
    return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [longitude, latitude]}}


def test_pharmacy_classification_requires_name_evidence():
    assert PharmacyService._classify("Jan Aushadhi Kendra, Sector 4", [])[0] == "JAN_AUSHADHI"
    assert PharmacyService._classify("Generic Medicine Store", [])[0] == "GENERIC"
    assert PharmacyService._classify("City Care Pharmacy", [])[0] == "PRIVATE"


def test_pharmacy_search_excludes_obvious_veterinary_and_diagnostic_services():
    assert PharmacyService._normalize_place(feature("vet", "Nathan's Vet Pharma Centre", 12, 77)) is None
    assert PharmacyService._normalize_place(feature("lab", "ElbitDiagnostics", 12, 77)) is None
    assert PharmacyService._normalize_place(feature("store", "Green Apple Pharmacy", 12, 77)) is not None


def test_location_consent_source_is_required_and_coordinates_are_validated():
    request = LocationCoordinates(latitude=12.9, longitude=77.6, source="browser")
    assert request.source == "browser"
    with pytest.raises(ValidationError):
        LocationCoordinates(latitude=95, longitude=77.6, source="browser")
    with pytest.raises(ValidationError):
        LocationCoordinates(latitude=12.9, longitude=77.6, source="unknown")


def test_location_nearby_endpoint_passes_coordinates_to_provider_service(monkeypatch):
    captured = {}

    class FakePharmacyService:
        async def find_nearby_pharmacies(self, **kwargs):
            captured.update(kwargs)
            return {
                "pharmacies": [], "count": 0, "search_radius_km": 5,
                "expanded_radius": False, "distance_method": "unit test", "source": "unit test",
            }

    monkeypatch.setattr(location_endpoint, "PharmacyService", FakePharmacyService)
    request = NearbyPharmacyRequest(latitude=12.9, longitude=77.6, source="browser", pharmacy_type="GENERIC")
    result = asyncio.run(location_endpoint.find_nearby_pharmacies(request))
    assert result.count == 0
    assert captured["latitude"] == 12.9
    assert captured["longitude"] == 77.6
    assert captured["pharmacy_type"] == "GENERIC"


def test_conversation_requires_location_before_direct_pharmacy_search():
    request = ConversationRequest(message="Find a pharmacy near me", language="en")
    response = asyncio.run(conversation_endpoint.chat(request, db=None))
    assert response.intent == "pharmacy_search"
    assert "Allow browser location" in response.response
    assert response.function_calls == []


def test_gemini_quota_error_is_friendly_429_with_provider_retry_guidance(monkeypatch):
    from app.schemas.conversation import ConversationRequest

    provider_response = httpx.Response(
        429,
        json={"error": {"message": "quota exceeded", "details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "2.2s"}
        ]}},
        request=httpx.Request("POST", "https://example.test/generateContent"),
    )

    class QuotaAgent:
        def __init__(self):
            pass

        async def process_message(self, **_kwargs):
            raise httpx.HTTPStatusError("quota", request=provider_response.request, response=provider_response)

    monkeypatch.setattr(conversation_endpoint, "GeminiAgent", QuotaAgent)
    request = ConversationRequest(message="Hello", language="en")
    with pytest.raises(HTTPException) as error:
        asyncio.run(conversation_endpoint.chat(request, db=None))

    assert error.value.status_code == 429
    assert "Gemini usage limit" in error.value.detail
    assert error.value.headers == {"Retry-After": "3"}


def test_geoapify_results_are_deduplicated_sorted_and_expand_radius():
    service = PharmacyService()
    service.enabled = True
    five_km = [
        feature("far", "Private Pharmacy", 0.03, 0),
        feature("near", "Jan Aushadhi Kendra", 0.01, 0),
        feature("near", "Jan Aushadhi Kendra duplicate", 0.01, 0),
    ]
    ten_km = five_km + [feature("middle", "Community Chemist", 0.02, 0)]

    async def fake_fetch(latitude, longitude, radius):
        return five_km if radius == 5 else ten_km

    service._fetch_places = fake_fetch
    result = asyncio.run(service.find_nearby_pharmacies(0, 0, "ALL", 5))
    assert result["expanded_radius"] is True
    assert result["search_radius_km"] == 10
    assert [item["pharmacy_id"] for item in result["pharmacies"]] == ["near", "middle", "far"]
    assert result["pharmacies"][0]["category"] == "JAN_AUSHADHI"
    assert result["pharmacies"][0]["directions_url"].startswith("https://www.google.com/maps/dir/?api=1&destination=")


def test_generic_filter_excludes_unidentified_private_pharmacies():
    service = PharmacyService()
    service.enabled = True

    async def fake_fetch(latitude, longitude, radius):
        return [
            feature("jan", "Pradhan Mantri Bhartiya Janaushadhi Kendra", 12.1, 77.1),
            feature("private", "City Care Pharmacy", 12.2, 77.2),
        ]

    service._fetch_places = fake_fetch
    results = asyncio.run(service.find_nearby_pharmacies(12, 77, "GENERIC", 10))["pharmacies"]
    assert [item["pharmacy_id"] for item in results] == ["jan"]


def test_browser_location_tool_ignores_model_coordinates():
    tools = GeminiTools(None, user_location={"latitude": 12.9, "longitude": 77.6, "source": "browser"})
    seen = {}

    async def fake_search(**kwargs):
        seen.update(kwargs)
        return {"pharmacies": [], "count": 0, "search_radius_km": kwargs["radius_km"], "expanded_radius": False, "distance_method": "test", "source": "unit test"}

    tools.pharmacy_service.find_nearby_pharmacies = fake_search
    result = asyncio.run(tools.find_nearby_pharmacies(latitude=0, longitude=0, pharmacy_type="GENERIC", radius_km=5))
    assert result["success"] is True
    assert seen["latitude"] == 12.9
    assert seen["longitude"] == 77.6


def test_gemini_declares_pharmacy_workflow_tools():
    names = {item["name"] for item in GeminiAgent()._create_function_declarations()}
    assert {"get_user_location", "find_nearby_pharmacies", "get_pharmacy_details", "prepare_whatsapp_order"} <= names


def test_whatsapp_phone_normalization_and_message_encoding():
    pharmacy = {"phone": "+91 (98765) 43210", "category_label": "Jan Aushadhi Kendra"}
    prepared = WhatsAppService().prepare_click_to_chat(pharmacy, "Paracetamol", "500 mg", "Tablet", None)
    parsed = urlparse(prepared["whatsapp_url"])
    assert parsed.netloc == "wa.me"
    assert parsed.path == "/919876543210"
    message = parse_qs(parsed.query)["text"][0]
    assert "Medicine: Paracetamol 500 mg" in message
    assert "Quantity:" not in message
    assert "Jan Aushadhi Kendra" in message


def test_invalid_or_missing_phone_never_gets_whatsapp_link():
    service = WhatsAppService()
    result = service.prepare_click_to_chat({"phone": "12345"}, "Paracetamol")
    assert result["whatsapp_url"] is None
    assert "No valid provider-supplied" in result["message"]
    assert service.normalize_indian_phone(None) is None


def test_quantity_is_only_included_when_provided():
    prepared = WhatsAppService().prepare_click_to_chat(
        {"phone": "09876543210", "category_label": "Private medical store"},
        "Paracetamol", "500 mg", quantity="1 strip",
    )
    assert "Quantity: 1 strip" in prepared["order_message"]


def test_whatsapp_prepare_requires_final_confirmation():
    with pytest.raises(ValidationError):
        PrepareWhatsAppOrderRequest(
            pharmacy_id="geo-id",
            medicine_name="Paracetamol",
            preferred_category="GENERIC",
            confirmed=False,
        )


def test_missing_geoapify_key_fails_without_mock_pharmacies():
    service = PharmacyService()
    service.enabled = False
    with pytest.raises(PharmacyProviderError, match="not configured"):
        asyncio.run(service.find_nearby_pharmacies(0, 0))

