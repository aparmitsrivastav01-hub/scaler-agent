from fastapi import APIRouter, HTTPException

from app.schemas.orders import PrepareWhatsAppOrderRequest, PrepareWhatsAppOrderResponse
from app.services.pharmacy_service import PharmacyProviderError, PharmacyService
from app.services.whatsapp_service import WhatsAppService

router = APIRouter()


@router.post("/prepare-whatsapp", response_model=PrepareWhatsAppOrderResponse)
async def prepare_whatsapp_order(request: PrepareWhatsAppOrderRequest):
    pharmacy_service = PharmacyService()
    try:
        pharmacy = await pharmacy_service.get_pharmacy_details(request.pharmacy_id)
    except PharmacyProviderError as exc:
        status = 503 if "not configured" in str(exc).lower() else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    if not pharmacy:
        raise HTTPException(status_code=404, detail="The selected pharmacy could not be verified by the provider")

    expected = request.preferred_category.value
    actual = pharmacy["category"]
    if expected == "GENERIC" and actual == "PRIVATE":
        return PrepareWhatsAppOrderResponse(
            ready=False,
            pharmacy=pharmacy,
            message="The provider does not identify this pharmacy as a generic medicine store. Choose another pharmacy or use directions.",
        )
    if expected == "PRIVATE" and actual != "PRIVATE":
        return PrepareWhatsAppOrderResponse(
            ready=False,
            pharmacy=pharmacy,
            message="The provider identifies this pharmacy as a generic medicine store. Choose another pharmacy or use directions.",
        )

    result = WhatsAppService().prepare_click_to_chat(
        pharmacy=pharmacy,
        medicine_name=request.medicine_name,
        strength=request.strength,
        dosage_form=request.dosage_form,
        quantity=request.quantity,
        preferred_category=expected,
    )
    return PrepareWhatsAppOrderResponse(ready=bool(result["whatsapp_url"]), pharmacy=pharmacy, **result)

