import pytest
from app.services.medicine_search import MedicineSearchService


class TestMedicineSearchService:
    """Tests for medicine search service."""
    
    @pytest.fixture
    def search_service(self):
        return MedicineSearchService()
    
    def test_normalize_medicine_name(self, search_service):
        """Test medicine name normalization."""
        assert search_service.normalize_medicine_name("Paracetamol 500 mg") == "paracetamol 500 mg"
        assert search_service.normalize_medicine_name("  PARACETAMOL  ") == "paracetamol"
        assert search_service.normalize_medicine_name("Ibuprofen-200mg") == "ibuprofen-200mg"
    
    def test_extract_strength(self, search_service):
        """Test strength extraction."""
        assert search_service.extract_strength("Paracetamol 500 mg") == "500 mg"
        assert search_service.extract_strength("Ibuprofen 200mg") == "200mg"
        assert search_service.extract_strength("Aspirin 100 mg") == "100 mg"
        assert search_service.extract_strength("No strength") is None
    
    def test_extract_dosage_form(self, search_service):
        """Test dosage form extraction."""
        assert search_service.extract_dosage_form("Paracetamol 500 mg Tablet") == "Tablet"
        assert search_service.extract_dosage_form("Amoxicillin Syrup") == "Syrup"
        assert search_service.extract_dosage_form("Diclofenac Injection") == "Injection"
        assert search_service.extract_dosage_form("No form") is None
    
    def test_expand_hinglish_search(self, search_service):
        """Test Hinglish query expansion."""
        results = search_service.expand_hinglish_search("paracetamol")
        assert "paracetamol" in results
        
        results = search_service.expand_hinglish_search("dolo")
        assert "dolo" in results
        # Should include brand name alternatives
        assert len(results) > 1
