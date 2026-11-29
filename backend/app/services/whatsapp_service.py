from typing import Dict, Any, Optional
import httpx
from app.core.config import settings
from app.schemas.medicine import MedicineDetailResponse


class WhatsAppService:
    """Service for sending WhatsApp order requests."""
    
    def __init__(self):
        self.api_key = settings.WHATSAPP_API_KEY
        self.phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID
        self.enabled = bool(self.api_key and self.phone_number_id)
    
    async def send_order_request(
        self,
        medicine: MedicineDetailResponse,
        pharmacy_id: str,
        quantity: int,
        user_phone: str
    ) -> Dict[str, Any]:
        """
        Send a WhatsApp order request to the pharmacy.
        
        Args:
            medicine: Medicine details
            pharmacy_id: Selected pharmacy ID
            quantity: Quantity to order
            user_phone: User's phone number
        
        Returns:
            Result of the order request
        """
        if not self.enabled:
            # Return click-to-chat link as fallback
            return self._generate_click_to_chat_link(
                medicine, pharmacy_id, quantity, user_phone
            )
        
        try:
            # WhatsApp Business Cloud API
            url = f"https://graph.facebook.com/v17.0/{self.phone_number_id}/messages"
            
            message = self._format_order_message(medicine, pharmacy_id, quantity)
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "messaging_product": "whatsapp",
                "to": user_phone,
                "type": "text",
                "text": {"body": message}
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            
            return {
                "success": True,
                "message": "WhatsApp order request sent successfully",
                "whatsapp_message_id": data.get("messages", [{}])[0].get("id"),
                "note": "Order request sent. Please confirm with the pharmacy directly."
            }
            
        except Exception as e:
            print(f"Error sending WhatsApp message: {e}")
            # Fallback to click-to-chat link
            return self._generate_click_to_chat_link(
                medicine, pharmacy_id, quantity, user_phone
            )
    
    def _format_order_message(
        self,
        medicine: MedicineDetailResponse,
        pharmacy_id: str,
        quantity: int
    ) -> str:
        """Format order message for WhatsApp."""
        return (
            f"📋 *New Medicine Order Request*\n\n"
            f"*Medicine:* {medicine.brand_name}\n"
            f"*Active Salt:* {medicine.active_salt}\n"
            f"*Dosage Form:* {medicine.dosage_form}\n"
            f"*Quantity:* {quantity}\n"
            f"*Reference Price:* ₹{medicine.pricing.private_brand}\n\n"
            f"Please confirm availability and final price."
        )
    
    def _generate_click_to_chat_link(
        self,
        medicine: MedicineDetailResponse,
        pharmacy_id: str,
        quantity: int,
        user_phone: str
    ) -> Dict[str, Any]:
        """
        Generate a click-to-chat WhatsApp link as fallback.
        
        When WhatsApp API is not configured, provide a pre-filled message
        that the user can send manually.
        """
        message = self._format_order_message(medicine, pharmacy_id, quantity)
        encoded_message = message.replace(" ", "%20").replace("\n", "%0A")
        
        # Use a generic pharmacy number or the user's own number for demo
        pharmacy_phone = user_phone  # In production, this would be the pharmacy's number
        
        whatsapp_link = f"https://wa.me/{pharmacy_phone}?text={encoded_message}"
        
        return {
            "success": True,
            "method": "click_to_chat",
            "whatsapp_link": whatsapp_link,
            "message": message,
            "note": (
                "WhatsApp Business API not configured. "
                "Please click the link to send the order request manually."
            )
        }
