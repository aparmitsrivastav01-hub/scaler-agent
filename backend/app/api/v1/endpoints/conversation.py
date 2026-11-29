from fastapi import APIRouter, Depends, HTTPException
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.conversation import ConversationRequest, ConversationResponse
from app.core.database import get_db
from app.services.gemini_agent import GeminiAgent
from app.services.gemini_tools import GeminiTools
from app.services.meko_context import MekoContextService
from app.core.config import settings

router = APIRouter()


@router.post("/chat", response_model=ConversationResponse)
async def chat(
    request: ConversationRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Process user message and generate AI response using Gemini with function calling.
    """
    # Initialize services
    agent = GeminiAgent()
    tools = GeminiTools(db)
    meko = MekoContextService()
    
    # Prepare tools dictionary for function calling
    tools_dict = {
        "identify_medicine": tools.identify_medicine,
        "search_generic_price": tools.search_generic_price,
        "search_private_price": tools.search_private_price,
        "compare_medicine_prices": tools.compare_medicine_prices,
        "get_medicine_information": tools.get_medicine_information,
        "find_nearby_pharmacies": tools.find_nearby_pharmacies,
        "check_pharmacy_stock": tools.check_pharmacy_stock,
        "create_whatsapp_order": tools.create_whatsapp_order
    }
    
    # Convert conversation history to format expected by Gemini
    history = [{"role": msg.role, "content": msg.content} for msg in request.conversation_history]
    
    # Process message with Gemini
    try:
        result = await agent.process_message(
            message=request.message,
            conversation_history=history,
            tools=tools_dict
        )
    except httpx.HTTPStatusError as exc:
        try:
            provider_message = exc.response.json().get("error", {}).get("message", "")
        except Exception:
            provider_message = ""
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
