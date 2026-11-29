from typing import List, Dict, Any, Optional
import httpx
from app.core.config import settings


class PharmacyService:
    """Service for finding nearby pharmacies using Geoapify or Google Maps."""
    
    def __init__(self):
        self.geoapify_api_key = settings.GEOAPIFY_API_KEY
        self.enabled = bool(self.geoapify_api_key)
    
    async def find_nearby_pharmacies(
        self,
        latitude: float,
        longitude: float,
        medicine_name: Optional[str] = None,
        radius: int = 5000  # 5km radius
    ) -> List[Dict[str, Any]]:
        """
        Find nearby pharmacies using Geoapify API.
        
        Args:
            latitude: User's latitude
            longitude: User's longitude
            medicine_name: Optional medicine name to filter pharmacies
            radius: Search radius in meters
        
        Returns:
            List of pharmacies with details
        """
        if not self.enabled:
            return self._get_mock_pharmacies()
        
        try:
            # Geoapify Places API
            url = "https://api.geoapify.com/v2/places"
            params = {
                "categories": "healthcare.pharmacy",
                "filter": f"circle:{longitude},{latitude},{radius}",
                "limit": 10,
                "apiKey": self.geoapify_api_key
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
            
            pharmacies = []
            for feature in data.get("features", []):
                props = feature.get("properties", {})
                pharmacies.append({
                    "id": str(props.get("place_id", "")),
                    "name": props.get("name", "Unknown Pharmacy"),
                    "address": props.get("formatted", ""),
                    "distance": props.get("distance", 0),
                    "latitude": props.get("lat", 0),
                    "longitude": props.get("lon", 0),
                    "phone": props.get("contact", {}).get("phone", ""),
                    "is_generic": "jan aushadhi" in props.get("name", "").lower()
                })
            
            return pharmacies
            
        except Exception as e:
            print(f"Error fetching pharmacies: {e}")
            return self._get_mock_pharmacies()
    
    async def check_stock(
        self,
        pharmacy_id: str,
        medicine_id: int
    ) -> Dict[str, Any]:
        """
        Check medicine availability at a pharmacy.
        
        Note: This requires integration with pharmacy inventory systems.
        For this prototype, we return a placeholder response.
        """
        # TODO: Integrate with actual pharmacy inventory APIs
        return {
            "available": True,
            "stock_level": "in_stock",
            "price": None,  # Would be fetched from pharmacy
            "note": "Stock verification requires pharmacy integration"
        }
    
    def _get_mock_pharmacies(self) -> List[Dict[str, Any]]:
        """Return mock pharmacies when API is not configured."""
        return [
            {
                "id": "mock_1",
                "name": "Jan Aushadhi Kendra (Generic)",
                "address": "Near City Hospital, Main Road",
                "distance": 1200,
                "latitude": 28.6139,
                "longitude": 77.2090,
                "phone": "+91-11-12345678",
                "is_generic": True
            },
            {
                "id": "mock_2",
                "name": "Apollo Pharmacy",
                "address": "Market Complex, Sector 18",
                "distance": 1500,
                "latitude": 28.6140,
                "longitude": 77.2091,
                "phone": "+91-11-87654321",
                "is_generic": False
            },
            {
                "id": "mock_3",
                "name": "Dava India Store",
                "address": "Shopping Mall, Ground Floor",
                "distance": 1800,
                "latitude": 28.6141,
                "longitude": 77.2092,
                "phone": "+91-11-11223344",
                "is_generic": True
            }
        ]
