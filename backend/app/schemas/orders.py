from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.pharmacy import PharmacyResponse, PharmacyType


class PrepareWhatsAppOrderRequest(BaseModel):
    pharmacy_id: str = Field(min_length=1, max_length=2048)
    medicine_name: str = Field(min_length=1, max_length=120)
    strength: Optional[str] = Field(default=None, max_length=60)
    dosage_form: Optional[str] = Field(default=None, max_length=60)
    quantity: Optional[str] = Field(default=None, max_length=40)
    preferred_category: PharmacyType
    confirmed: bool

    @model_validator(mode="after")
    def require_final_confirmation(self):
        if not self.confirmed:
            raise ValueError("Explicit user confirmation is required before preparing WhatsApp")
        if self.preferred_category == PharmacyType.ALL:
            raise ValueError("Choose generic or private before preparing an order")
        return self


class PrepareWhatsAppOrderResponse(BaseModel):
    ready: bool
    pharmacy: PharmacyResponse
    whatsapp_url: Optional[str] = None
    message: str
    order_message: Optional[str] = None
    note: str = "This opens a prefilled WhatsApp chat. Review and press Send yourself."

