from sqlalchemy import Column, Integer, String, Float, Index
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Medicine(Base):
    """Medicine catalogue model for MedEasy database."""
    
    __tablename__ = "medicines"
    
    id = Column(Integer, primary_key=True, index=True)
    brand_name = Column(String, nullable=False, index=True)
    active_salt = Column(String, nullable=False, index=True)
    dosage_form = Column(String, nullable=False)
    private_brand_price = Column(Float, nullable=False)
    jan_aushadhi_price = Column(Float, nullable=False)
    dava_india_price = Column(Float, nullable=False)
    category = Column(String, nullable=False, index=True)
    
    # Create indexes for efficient searching
    __table_args__ = (
        Index('ix_brand_name_lower', 'brand_name'),
        Index('ix_active_salt_lower', 'active_salt'),
    )
    
    def to_dict(self):
        """Convert medicine model to dictionary."""
        return {
            "id": self.id,
            "brand_name": self.brand_name,
            "active_salt": self.active_salt,
            "dosage_form": self.dosage_form,
            "private_brand_price": self.private_brand_price,
            "jan_aushadhi_price": self.jan_aushadhi_price,
            "dava_india_price": self.dava_india_price,
            "category": self.category
        }
