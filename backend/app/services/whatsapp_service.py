import re
from urllib.parse import urlencode
from typing import Any, Optional


class WhatsAppService:
    """Prepare user-reviewed WhatsApp click-to-chat requests; never send them."""

    @staticmethod
    def normalize_indian_phone(raw_phone: Optional[str]) -> Optional[str]:
        if not raw_phone:
            return None
        candidates = re.findall(r"\+?\d[\d\s()./-]{7,}\d", raw_phone)
        for candidate in candidates:
            digits = re.sub(r"\D", "", candidate)
            if digits.startswith("0091"):
                digits = digits[2:]
            if len(digits) == 11 and digits.startswith("0"):
                digits = digits[1:]
            if len(digits) == 10 and digits[0] in "6789":
                return "91" + digits
            if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
                return digits
        return None

    @staticmethod
    def _format_message(
        pharmacy: dict[str, Any],
        medicine_name: str,
        strength: Optional[str],
        dosage_form: Optional[str],
        quantity: Optional[str],
    ) -> str:
        medicine = medicine_name.strip()
        if strength and strength.lower() not in medicine.lower():
            medicine = f"{medicine} {strength.strip()}"
        lines = [
            "Namaste,",
            "",
            "I would like to enquire about the availability of:",
            "",
            f"Medicine: {medicine}",
            f"Category: {pharmacy.get('category_label') or pharmacy.get('category')}",
        ]
        if dosage_form:
            lines.append(f"Dosage form: {dosage_form.strip()}")
        if quantity:
            lines.append(f"Quantity: {quantity.strip()}")
        lines.extend([
            "",
            "Please confirm:",
            "1. Current availability.",
            "2. Final price.",
            "3. Whether home delivery is available.",
            "",
            "Thank you.",
        ])
        return "\n".join(lines)

    def prepare_click_to_chat(
        self,
        pharmacy: dict[str, Any],
        medicine_name: str,
        strength: Optional[str] = None,
        dosage_form: Optional[str] = None,
        quantity: Optional[str] = None,
        preferred_category: str = "ALL",
    ) -> dict[str, Any]:
        del preferred_category  # The provider-backed pharmacy category is authoritative.
        phone = self.normalize_indian_phone(pharmacy.get("phone"))
        order_message = self._format_message(pharmacy, medicine_name, strength, dosage_form, quantity)
        if not phone:
            return {
                "whatsapp_url": None,
                "message": "No valid provider-supplied Indian phone number is available. Choose another pharmacy or use directions.",
                "order_message": order_message,
            }
        return {
            "whatsapp_url": f"https://wa.me/{phone}?{urlencode({'text': order_message})}",
            "message": "WhatsApp is ready with a prefilled message. Review it and press Send yourself.",
            "order_message": order_message,
        }
