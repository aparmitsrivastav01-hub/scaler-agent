import pytest
from app.services.price_comparison import PriceComparisonService
from app.schemas.medicine import MedicineDetailResponse, MedicinePricing


class TestPriceComparisonService:
    """Tests for price comparison service."""
    
    @pytest.fixture
    def comparison_service(self):
        return PriceComparisonService()
    
    @pytest.fixture
    def sample_medicine(self):
        return MedicineDetailResponse(
            medicine_id=1,
            brand_name="Test Medicine",
            active_salt="Paracetamol 500 mg",
            dosage_form="Tablet",
            pricing=MedicinePricing(
                private_brand=10.0,
                jan_aushadhi=2.5,
                dava_india=4.0
            ),
            category="Analgesics"
        )
    
    def test_compare_medicine_prices(self, comparison_service, sample_medicine):
        """Test price comparison."""
        result = comparison_service.compare_medicine_prices(sample_medicine)
        
        assert result.medicine_id == 1
        assert result.lowest_price == 2.5  # Jan Aushadhi is lowest
        assert result.lowest_price_source == "jan_aushadhi"
        assert result.potential_savings == 7.5  # 10.0 - 2.5
        assert result.savings_note is not None
    
    def test_compare_with_private_as_lowest(self, comparison_service):
        """Test when private brand is lowest."""
        medicine = MedicineDetailResponse(
            medicine_id=2,
            brand_name="Cheap Brand",
            active_salt="Test Salt",
            dosage_form="Tablet",
            pricing=MedicinePricing(
                private_brand=5.0,
                jan_aushadhi=10.0,
                dava_india=8.0
            ),
            category="Test"
        )
        
        result = comparison_service.compare_medicine_prices(medicine)
        
        assert result.lowest_price == 5.0
        assert result.lowest_price_source == "private_brand"
        assert result.potential_savings is None  # No savings if private is lowest
    
    def test_get_price_summary(self, comparison_service, sample_medicine):
        """Test price summary generation."""
        summary = comparison_service.get_price_summary(sample_medicine)
        
        assert summary["medicine_id"] == 1
        assert summary["lowest_price"] == 2.5
        assert "reference_date" in summary
        assert "note" in summary
