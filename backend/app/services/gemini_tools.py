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
    
    def __init__(self, db: AsyncSession):
        self.db = db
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
    
    async def find_nearby_pharmacies(
        self,
        latitude: float,
        longitude: float,
        medicine_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Find nearby pharmacies."""
        pharmacies = await self.pharmacy_service.find_nearby_pharmacies(
            latitude=latitude,
            longitude=longitude,
            medicine_name=medicine_name
        )
        
        return {
            "success": True,
            "pharmacies": pharmacies,
            "count": len(pharmacies)
        }
    
    async def check_pharmacy_stock(
        self,
        pharmacy_id: str,
        medicine_id: int
    ) -> Dict[str, Any]:
        """Check medicine availability at pharmacy."""
        availability = await self.pharmacy_service.check_stock(pharmacy_id, medicine_id)
        
        return {
            "success": True,
            "pharmacy_id": pharmacy_id,
            "medicine_id": medicine_id,
            "availability": availability
        }
    
    async def create_whatsapp_order(
        self,
        medicine_id: int,
        pharmacy_id: str,
        quantity: int,
        user_phone: str
    ) -> Dict[str, Any]:
        """Create WhatsApp order request."""
        medicine = await self.search_service.get_medicine_by_id(self.db, medicine_id)
        
        if not medicine:
            return {
                "success": False,
                "message": f"Medicine ID {medicine_id} not found"
            }
        
        result = await self.whatsapp_service.send_order_request(
            medicine=medicine,
            pharmacy_id=pharmacy_id,
            quantity=quantity,
            user_phone=user_phone
        )
        
        return result
