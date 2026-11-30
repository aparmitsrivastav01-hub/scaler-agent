from fastapi import APIRouter, Depends, HTTPException
import httpx
import re
import math
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.conversation import ConversationRequest, ConversationResponse
from app.core.database import get_db
from app.services.gemini_agent import GeminiAgent
from app.services.gemini_tools import GeminiTools
from app.services.meko_context import MekoContextService
from app.core.config import settings

router = APIRouter()
agent_router = APIRouter()


def _retry_after_seconds(provider_error: dict) -> str | None:
    """Extract a provider-supplied retry delay without inventing one."""
    for detail in provider_error.get("details", []):
        if not isinstance(detail, dict) or "RetryInfo" not in str(detail.get("@type", "")):
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay", "")))
        if match:
            return str(max(1, math.ceil(float(match.group(1)))))
    return None


def _requires_location_before_pharmacy_search(request: ConversationRequest) -> bool:
    user_text = " ".join([
        *(message.content for message in request.conversation_history if message.role == "user"),
        request.message,
    ]).lower()
    has_category = bool(re.search(r"jan\s*aushadhi|janaushadhi|pmbjk|generic|jeneric|private|branded", user_text))
    is_order = bool(re.search(r"\border\b|\bbuy\b|\bpurchase\b|\bkharid\b|\bkhareed\b|mangwana|mangva|\bchahiye\b", user_text))
    direct_search = bool(re.search(r"pharmacy|pharmacies|chemist|medical\s+store|medicine\s+shop|nearby|near\s+me|mere\s+paas|aas\s+paas|dhundh|dhundo|find\s+(?:a\s+)?(?:store|pharmacy)", request.message.lower()))
    return (is_order and has_category) or (direct_search and not is_order)


@router.post("/chat", response_model=ConversationResponse)
async def chat(
    request: ConversationRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Process user message and generate AI response using Gemini with function calling.
    """
    if request.location is None and _requires_location_before_pharmacy_search(request):
        message = (
            "Nearby pharmacy dhoondhne ke liye browser location allow karein ya address/PIN code enter karein. "
            "Aapki location bina permission ke send nahi hogi."
            if request.language in {"hi", "hi-en"}
            else "Allow browser location or enter an address/PIN code to search nearby pharmacies. Your location will not be sent without permission."
        )
        return ConversationResponse(response=message, intent="pharmacy_search", confidence=1.0, function_calls=[])

    # Initialize services
    agent = GeminiAgent()
    tools = GeminiTools(
        db,
        user_location=request.location.model_dump() if request.location else None,
        user_confirmed_order=request.user_confirmed_order,
    )
    meko = MekoContextService()
    
    # Prepare tools dictionary for function calling
    tools_dict = {
        "identify_medicine": tools.identify_medicine,
        "search_generic_price": tools.search_generic_price,
        "search_private_price": tools.search_private_price,
        "compare_medicine_prices": tools.compare_medicine_prices,
        "get_medicine_information": tools.get_medicine_information,
        "get_user_location": tools.get_user_location,
        "find_nearby_pharmacies": tools.find_nearby_pharmacies,
        "get_pharmacy_details": tools.get_pharmacy_details,
        "prepare_whatsapp_order": tools.prepare_whatsapp_order,
    }
    
    # Convert conversation history to format expected by Gemini
    history = [{"role": msg.role, "content": msg.content} for msg in request.conversation_history]
    if request.available_pharmacies:
        verified_options = [
            {
                "pharmacy_id": item.pharmacy_id,
                "name": item.name,
                "category": item.category,
                "address": item.address,
                "distance_meters": item.distance_meters,
                "phone_available": bool(item.phone),
                "source": item.source,
            }
            for item in request.available_pharmacies
        ]
        history.append({
            "role": "assistant",
            "content": f"Provider-backed nearby pharmacy options from this session: {verified_options}",
        })
    
    # Process message with Gemini
    try:
        result = await agent.process_message(
            message=request.message,
            conversation_history=history,
            tools=tools_dict
        )
    except httpx.HTTPStatusError as exc:
        try:
            provider_error = exc.response.json().get("error", {})
            provider_message = provider_error.get("message", "")
        except Exception:
            provider_error = {}
            provider_message = ""
        if exc.response.status_code == 429:
            provider_header = exc.response.headers.get("Retry-After", "").strip()
            retry_after = provider_header if re.fullmatch(r"\d+", provider_header) else None
            retry_after = retry_after or _retry_after_seconds(provider_error)
            headers = {"Retry-After": retry_after} if retry_after else None
            raise HTTPException(
                status_code=429,
                detail=(
                    "MedSathi's AI is temporarily at its Gemini usage limit. Please try again later. "
                    "Medicine catalogue and pharmacy search are still available."
                ),
                headers=headers,
            ) from exc
        detail = f"Gemini API returned HTTP {exc.response.status_code}"
        if provider_message:
            if settings.GEMINI_API_KEY:
                provider_message = provider_message.replace(settings.GEMINI_API_KEY, "[REDACTED]")
            detail = f"{detail}: {provider_message}"
        raise HTTPException(status_code=502, detail=detail) from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Could not connect to the Gemini API") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini request failed ({type(exc).__name__})") from exc
    
    return ConversationResponse(
        response=result["response"],
        intent=result["intent"],
        confidence=0.95,
        function_calls=result["function_calls"],
    )


@agent_router.post("/message", response_model=ConversationResponse)
async def agent_message(
    request: ConversationRequest,
    db: AsyncSession = Depends(get_db),
):
    """Compatibility alias for clients posting messages to /agent/message."""
    return await chat(request, db)
