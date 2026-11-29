import re
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, func
from app.models.medicine import Medicine
from app.schemas.medicine import MedicineDetailResponse, MedicinePricing


class MedicineSearchService:
    """Service for searching and matching medicines in the catalogue."""
    
    # Common dosage forms
    DOSAGE_FORMS = [
        'tablet', 'tab', 'capsule', 'cap', 'syrup', 'injection', 'inj',
        'gel', 'ointment', 'cream', 'drop', 'drops', 'spray', 'suspension'
    ]
    
    # Hindi transliteration mappings for common medicines
    HINGLISH_MAPPINGS = {
        'paracetamol': ['paracetamol', 'dolo', 'crocin', 'calpol'],
        'ibuprofen': ['ibuprofen', 'brufen', 'advil'],
        'amoxicillin': ['amoxicillin', 'amox', 'mox'],
        'diclofenac': ['diclofenac', 'voveran', 'zerodol'],
        'metformin': ['metformin', 'glycomet'],
        'omeprazole': ['omeprazole', 'omez'],
        'atorvastatin': ['atorvastatin', 'atorva'],
        'azithromycin': ['azithromycin', 'azee'],
    }
    
    @staticmethod
    def normalize_medicine_name(name: str) -> str:
        """Normalize medicine name for searching."""
        if not name:
            return ""
        
        # Convert to lowercase
        normalized = name.lower().strip()
        
        # Remove extra spaces
        normalized = re.sub(r'\s+', ' ', normalized)
        
        # Remove special characters except common ones
        normalized = re.sub(r'[^\w\s\-\+\(\)\.\/]', '', normalized)
        
        return normalized
    
    @staticmethod
    def extract_strength(text: str) -> Optional[str]:
        """Extract strength from medicine name or description."""
        if not text:
            return None
        
        # Match patterns like "500 mg", "100mg", "250 MG"
        patterns = [
            r'(\d+)\s*mg',
            r'(\d+)\s*mcg',
            r'(\d+)\s*g',
            r'(\d+)\s*%w/w',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(0)
        
        return None
    
    @staticmethod
    def extract_dosage_form(text: str) -> Optional[str]:
        """Extract dosage form from medicine name or description."""
        if not text:
            return None
        
        text_lower = text.lower()
        
        for form in MedicineSearchService.DOSAGE_FORMS:
            if form in text_lower:
                # Return the canonical form
                if form in ['tab']:
                    return 'Tablet'
                elif form in ['cap']:
                    return 'Capsule'
                elif form in ['inj']:
                    return 'Injection'
                elif form == 'drop':
                    return 'Drops'
                else:
                    return form.capitalize()
        
        return None
    
    @staticmethod
    def expand_hinglish_search(query: str) -> List[str]:
        """Expand Hinglish query to include possible brand names."""
        normalized = query.lower().strip()
        expanded = [normalized]
        
        # Check if query matches any Hinglish mapping
        for key, alternatives in MedicineSearchService.HINGLISH_MAPPINGS.items():
            if key in normalized or any(alt in normalized for alt in alternatives):
                expanded.extend(alternatives)
                break
        
        return list(set(expanded))
    
    async def search_by_brand_name(
        self,
        session: AsyncSession,
        brand_name: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None
    ) -> List[Medicine]:
        """Search medicines by brand name."""
        normalized_name = self.normalize_medicine_name(brand_name)
        
        query = select(Medicine).where(
            Medicine.brand_name.ilike(f"%{normalized_name}%")
        )
        
        if strength:
            compact_strength = re.sub(r"\s+", "", strength).lower()
            query = query.where(
                func.lower(func.replace(Medicine.active_salt, " ", "")).ilike(f"%{compact_strength}%")
            )
        
        if dosage_form:
            query = query.where(Medicine.dosage_form.ilike(f"%{dosage_form}%"))
        
        result = await session.execute(query)
        return result.scalars().all()
    
    async def search_by_active_salt(
        self,
        session: AsyncSession,
        active_salt: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None
    ) -> List[Medicine]:
        """Search medicines by active salt/ingredient."""
        normalized_salt = self.normalize_medicine_name(active_salt)
        
        query = select(Medicine).where(
            Medicine.active_salt.ilike(f"%{normalized_salt}%")
        )
        
        if strength:
            compact_strength = re.sub(r"\s+", "", strength).lower()
            query = query.where(
                func.lower(func.replace(Medicine.active_salt, " ", "")).ilike(f"%{compact_strength}%")
            )
        
        if dosage_form:
            query = query.where(Medicine.dosage_form.ilike(f"%{dosage_form}%"))
        
        result = await session.execute(query)
        return result.scalars().all()
    
    async def search_medicine_catalogue(
        self,
        session: AsyncSession,
        query: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None
    ) -> List[MedicineDetailResponse]:
        """
        Search medicine catalogue using brand name and active salt.
        Supports Hindi, English, and Hinglish queries.
        """
        # Extract strength and dosage form from query if not provided
        if not strength:
            strength = self.extract_strength(query)
        if not dosage_form:
            dosage_form = self.extract_dosage_form(query)
        
        # Expand query for Hinglish support
        expanded_queries = self.expand_hinglish_search(query)
        
        all_results = []
        seen_ids = set()
        
        # Search across all expanded queries
        for search_term in expanded_queries:
            # Search by brand name
            brand_results = await self.search_by_brand_name(
                session, search_term, strength, dosage_form
            )
            
            # Search by active salt
            salt_results = await self.search_by_active_salt(
                session, search_term, strength, dosage_form
            )
            
            # Combine results without duplicates
            for medicine in brand_results + salt_results:
                if medicine.id not in seen_ids:
                    seen_ids.add(medicine.id)
                    all_results.append(self._medicine_to_detail_response(medicine))
        
        return all_results
    
    async def get_medicine_by_id(
        self,
        session: AsyncSession,
        medicine_id: int
    ) -> Optional[MedicineDetailResponse]:
        """Get medicine by ID."""
        result = await session.execute(
            select(Medicine).where(Medicine.id == medicine_id)
        )
        medicine = result.scalar_one_or_none()
        
        if medicine:
            return self._medicine_to_detail_response(medicine)
        return None
    
    def _medicine_to_detail_response(self, medicine: Medicine) -> MedicineDetailResponse:
        """Convert Medicine model to MedicineDetailResponse."""
        return MedicineDetailResponse(
            medicine_id=medicine.id,
            brand_name=medicine.brand_name,
            active_salt=medicine.active_salt,
            dosage_form=medicine.dosage_form,
            pricing=MedicinePricing(
                private_brand=medicine.private_brand_price,
                jan_aushadhi=medicine.jan_aushadhi_price,
                dava_india=medicine.dava_india_price
            ),
            category=medicine.category
        )
