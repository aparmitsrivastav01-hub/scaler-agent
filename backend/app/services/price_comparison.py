from typing import Optional
from app.schemas.medicine import MedicineDetailResponse, PriceComparisonResult


class PriceComparisonService:
    """Service for comparing medicine prices and calculating savings."""
    
    # Catalogue reference date - prices are from this date
    CATALOGUE_REFERENCE_DATE = "30 October 2026"
    
    def compare_medicine_prices(
        self,
        medicine: MedicineDetailResponse
    ) -> PriceComparisonResult:
        """
        Compare generic and private brand prices for a medicine.
        Calculate savings when comparison basis is equivalent.
        """
        pricing = medicine.pricing
        
        # Find lowest price among all options
        prices = {
            "private_brand": pricing.private_brand,
            "jan_aushadhi": pricing.jan_aushadhi,
            "dava_india": pricing.dava_india
        }
        
        lowest_price = min(prices.values())
        lowest_price_source = min(prices, key=prices.get)
        
        # Calculate potential savings
        # Note: We only calculate savings when we can confirm comparable units
        # Since the CSV doesn't specify pack quantities, we provide a qualified estimate
        potential_savings = None
        savings_note = None
        
        if lowest_price_source != "private_brand" and pricing.private_brand > 0:
            # Calculate savings against private brand
            potential_savings = pricing.private_brand - lowest_price
            savings_note = (
                f"Estimated savings compared to private brand. "
                f"Catalogue reference price, last checked on {self.CATALOGUE_REFERENCE_DATE}. "
                f"Actual savings may vary based on pack size and availability."
            )
        
        return PriceComparisonResult(
            medicine_id=medicine.medicine_id,
            brand_name=medicine.brand_name,
            active_salt=medicine.active_salt,
            pricing=pricing,
            lowest_price=lowest_price,
            lowest_price_source=lowest_price_source,
            potential_savings=potential_savings,
            savings_note=savings_note
        )
    
    def compare_multiple_medicines(
        self,
        medicines: list[MedicineDetailResponse]
    ) -> list[PriceComparisonResult]:
        """Compare prices for multiple medicines."""
        return [self.compare_medicine_prices(med) for med in medicines]
    
    def get_price_summary(
        self,
        medicine: MedicineDetailResponse
    ) -> dict:
        """Get a summary of pricing options for a medicine."""
        return {
            "medicine_id": medicine.medicine_id,
            "brand_name": medicine.brand_name,
            "active_salt": medicine.active_salt,
            "dosage_form": medicine.dosage_form,
            "private_brand_price": medicine.pricing.private_brand,
            "jan_aushadhi_price": medicine.pricing.jan_aushadhi,
            "dava_india_price": medicine.pricing.dava_india,
            "lowest_price": min(
                medicine.pricing.private_brand,
                medicine.pricing.jan_aushadhi,
                medicine.pricing.dava_india
            ),
            "reference_date": self.CATALOGUE_REFERENCE_DATE,
            "note": (
                "These are catalogue reference prices, not live market prices. "
                "Pack sizes and quantities may vary. Verify with pharmacy before purchase."
            )
        }
