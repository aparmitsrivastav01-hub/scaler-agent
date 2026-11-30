import re
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Dict, Any, Optional, List
from app.services.medicine_search import MedicineSearchService
from app.services.price_comparison import PriceComparisonService
from app.services.medicine_info import MedicineInfoService
from app.services.pharmacy_service import PharmacyService
from app.services.whatsapp_service import WhatsAppService


class GeminiTools:
    """Tool implementations for Gemini function calling."""
    
    def __init__(self, db: AsyncSession, user_location: Optional[Dict[str, Any]] = None, user_confirmed_order: bool = False):
        self.db = db
        self.user_location = user_location
        self.user_confirmed_order = user_confirmed_order
        self.search_service = MedicineSearchService()
        self.comparison_service = PriceComparisonService()
        self.info_service = MedicineInfoService()
        self.pharmacy_service = PharmacyService()
        self.whatsapp_service = WhatsAppService()
    
    async def identify_medicine(
        self,
        medicine_name: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None
    ) -> Dict[str, Any]:
        """Identify medicine from catalogue."""
        results = await self.search_service.search_medicine_catalogue(
            self.db,
            query=medicine_name,
            strength=strength,
            dosage_form=dosage_form
        )
        
        if not results:
            return {
                "success": False,
                "message": f"No medicine found matching '{medicine_name}'",
                "results": []
            }

        # For a generic ingredient plus a requested strength, prefer a single-active-
        # ingredient catalogue entry over combination products that merely contain it.
        # This makes "paracetamol 500 mg" resolve to the paracetamol product when one
        # exists, while still returning combinations if the catalogue has no single-salt match.
        normalized_name = re.sub(r"\s+", "", medicine_name).lower()
        compact_strength = re.sub(r"\s+", "", strength or "").lower()
        if compact_strength:
            single_salt_matches = [
                result for result in results
                if re.sub(r"\s+", "", result.active_salt).lower().startswith(normalized_name)
                and "+" not in result.active_salt
                and compact_strength in re.sub(r"\s+", "", result.active_salt).lower()
            ]
            if single_salt_matches:
                results = single_salt_matches
        
        # If multiple results, ask for clarification
        if len(results) > 1:
            return {
                "success": True,
                "message": f"Found {len(results)} matches. Please specify strength or dosage form.",
                "results": [r.dict() for r in results[:5]]  # Return top 5
            }
        
        return {
            "success": True,
            "message": "Medicine identified",
            "results": [results[0].dict()]
        }
    
    async def search_generic_price(self, medicine_id: int) -> Dict[str, Any]:
        """Search generic medicine prices."""
        medicine = await self.search_service.get_medicine_by_id(self.db, medicine_id)
        
        if not medicine:
            return {
                "success": False,
                "message": f"Medicine ID {medicine_id} not found"
            }
        
        return {
            "success": True,
            "medicine_id": medicine_id,
            "brand_name": medicine.brand_name,
            "active_salt": medicine.active_salt,
            "jan_aushadhi_price": medicine.pricing.jan_aushadhi,
            "dava_india_price": medicine.pricing.dava_india,
            "dosage_form": medicine.dosage_form,
            "reference_date": "30 October 2026"
        }
    
    async def search_private_price(self, medicine_id: int) -> Dict[str, Any]:
        """Search private brand medicine price."""
        medicine = await self.search_service.get_medicine_by_id(self.db, medicine_id)
        
        if not medicine:
            return {
                "success": False,
                "message": f"Medicine ID {medicine_id} not found"
            }
        
        return {
            "success": True,
            "medicine_id": medicine_id,
            "brand_name": medicine.brand_name,
            "private_brand_price": medicine.pricing.private_brand,
            "dosage_form": medicine.dosage_form,
            "reference_date": "30 October 2026"
        }
    
    async def compare_medicine_prices(self, medicine_id: int) -> Dict[str, Any]:
        """Compare medicine prices and calculate savings."""
        medicine = await self.search_service.get_medicine_by_id(self.db, medicine_id)
        
        if not medicine:
            return {
                "success": False,
                "message": f"Medicine ID {medicine_id} not found"
            }
        
        comparison = self.comparison_service.compare_medicine_prices(medicine)
        
        return {
            "success": True,
            "comparison": comparison.dict()
        }
    
    async def get_medicine_information(self, medicine_name: str) -> Dict[str, Any]:
        """Get verified medicine information."""
        info = await self.info_service.get_medicine_info(medicine_name)
        
        if not info:
            return {
                "success": False,
                "message": f"Could not retrieve verified information for '{medicine_name}'"
            }
        
        return {
            "success": True,
            "medicine_name": medicine_name,
            "information": info
        }
    
    async def get_user_location(self) -> Dict[str, Any]:
        """Report whether the user explicitly authorized location for this session."""
        if not self.user_location:
            return {"success": False, "message": "Location permission is required before pharmacy search."}
        # Coordinates stay in the API server and are sent only to Geoapify; Gemini
        # needs the authorization state, not the user's precise location.
        return {"success": True, "authorized": True}

    async def find_nearby_pharmacies(
        self,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        pharmacy_type: str = "ALL",
        radius_km: float = 5,
    ) -> Dict[str, Any]:
        """Search only around browser-authorized or explicitly entered coordinates."""
        if not self.user_location:
            return {"success": False, "message": "Location permission is required before pharmacy search.", "pharmacies": []}
        # Model-provided coordinates are intentionally ignored; the authorized
        # request coordinates are the only location sent to Geoapify.
        try:
            result = await self.pharmacy_service.find_nearby_pharmacies(
                latitude=self.user_location["latitude"],
                longitude=self.user_location["longitude"],
                pharmacy_type=pharmacy_type,
                radius_km=radius_km,
            )
        except Exception as exc:
            return {"success": False, "message": str(exc), "pharmacies": []}
        return {"success": True, **result}

    async def get_pharmacy_details(self, pharmacy_id: str) -> Dict[str, Any]:
        """Retrieve details for one provider-backed place ID."""
        try:
            pharmacy = await self.pharmacy_service.get_pharmacy_details(pharmacy_id)
        except Exception as exc:
            return {"success": False, "message": str(exc)}
        if not pharmacy:
            return {"success": False, "message": "No provider details were found for that pharmacy."}
        return {"success": True, "pharmacy": pharmacy}

    async def prepare_whatsapp_order(
        self,
        pharmacy_id: str,
        medicine_name: str,
        preferred_category: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None,
        quantity: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Prepare a user-reviewed click-to-chat link after explicit confirmation."""
        if not self.user_confirmed_order:
            return {"success": False, "message": "Ask the user to confirm opening WhatsApp before preparing an order link."}
        details = await self.get_pharmacy_details(pharmacy_id)
        if not details.get("success"):
            return details
        pharmacy = details["pharmacy"]
        expected = preferred_category.upper()
        if expected == "GENERIC" and pharmacy["category"] == "PRIVATE":
            return {"success": False, "message": "This provider result is not identified as a generic pharmacy."}
        if expected == "PRIVATE" and pharmacy["category"] != "PRIVATE":
            return {"success": False, "message": "This provider result is identified as a generic pharmacy."}
        prepared = self.whatsapp_service.prepare_click_to_chat(
            pharmacy, medicine_name, strength, dosage_form, quantity, expected
        )
        return {"success": bool(prepared["whatsapp_url"]), **prepared}
