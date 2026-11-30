from typing import List, Dict, Any, Optional, Callable
import httpx
from app.core.config import secret_is_configured, settings
from app.schemas.medicine import MedicineDetailResponse

_gemini_runtime_status = "not tested"


def get_gemini_runtime_status() -> str:
    """Return the status of the last Gemini conversation request in this process."""
    return _gemini_runtime_status


def set_gemini_runtime_status(status: str) -> None:
    global _gemini_runtime_status
    _gemini_runtime_status = status


class GeminiAgent:
    """Central Gemini agent with function calling for MedSathi."""
    
    def __init__(self):
        if secret_is_configured(settings.GEMINI_API_KEY):
            self.enabled = True
        else:
            self.enabled = False
            print("Warning: GEMINI_API_KEY not configured. Gemini agent disabled.")
    
    def _create_function_declarations(self) -> List[Dict]:
        """Create function declarations for Gemini function calling."""
        return [
            {
                "name": "identify_medicine",
                "description": "Identify the correct medicine entry in the catalogue based on user query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_name": {
                            "type": "string",
                            "description": "The medicine name (brand or active salt) mentioned by the user"
                        },
                        "strength": {
                            "type": "string",
                            "description": "Medicine strength if specified (e.g., '500 mg', '650 mg')"
                        },
                        "dosage_form": {
                            "type": "string",
                            "description": "Dosage form if specified (e.g., 'Tablet', 'Syrup', 'Injection')"
                        }
                    },
                    "required": ["medicine_name"]
                }
            },
            {
                "name": "search_generic_price",
                "description": "Retrieve generic medicine prices (Jan Aushadhi and Dava India)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_id": {
                            "type": "integer",
                            "description": "The medicine ID from the catalogue"
                        }
                    },
                    "required": ["medicine_id"]
                }
            },
            {
                "name": "search_private_price",
                "description": "Retrieve private branded medicine price",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_id": {
                            "type": "integer",
                            "description": "The medicine ID from the catalogue"
                        }
                    },
                    "required": ["medicine_id"]
                }
            },
            {
                "name": "compare_medicine_prices",
                "description": "Compare generic and private brand prices and calculate savings",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_id": {
                            "type": "integer",
                            "description": "The medicine ID to compare"
                        }
                    },
                    "required": ["medicine_id"]
                }
            },
            {
                "name": "get_medicine_information",
                "description": "Retrieve verified medicine information including indications, usage, warnings",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_name": {
                            "type": "string",
                            "description": "The medicine name to look up information for"
                        }
                    },
                    "required": ["medicine_name"]
                }
            },
            {
                "name": "get_user_location",
                "description": "Return browser-authorized coordinates for this conversation. Never infer or fabricate a location.",
                "parameters": {"type": "object", "properties": {}}
            },
            {
                "name": "find_nearby_pharmacies",
                "description": "Find nearby pharmacies using the authorized user location. Ask for generic or private preference before searching for an order.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "latitude": {"type": "number", "description": "Authorized location latitude; server session is authoritative."},
                        "longitude": {"type": "number", "description": "Authorized location longitude; server session is authoritative."},
                        "pharmacy_type": {"type": "string", "enum": ["GENERIC", "PRIVATE", "ALL"]},
                        "radius_km": {"type": "number", "description": "Search radius from 1 through 10 km; start at 5."}
                    },
                    "required": ["pharmacy_type"]
                }
            },
            {
                "name": "get_pharmacy_details",
                "description": "Retrieve provider-sourced details for a selected Geoapify pharmacy ID.",
                "parameters": {
                    "type": "object",
                    "properties": {"pharmacy_id": {"type": "string"}},
                    "required": ["pharmacy_id"]
                }
            },
            {
                "name": "prepare_whatsapp_order",
                "description": "Prepare, but never send, a WhatsApp click-to-chat order link only after the user explicitly confirms opening it.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pharmacy_id": {"type": "string"},
                        "medicine_name": {"type": "string"},
                        "strength": {"type": "string"},
                        "dosage_form": {"type": "string"},
                        "quantity": {"type": "string", "description": "Include only if the user specified or confirmed it."},
                        "preferred_category": {"type": "string", "enum": ["GENERIC", "PRIVATE"]}
                    },
                    "required": ["pharmacy_id", "medicine_name", "preferred_category"]
                }
            }
        ]

    @staticmethod
    def _rest_schema_types(value):
        """Google's REST API expects enum-valued schema types in uppercase."""
        if isinstance(value, list):
            return [GeminiAgent._rest_schema_types(item) for item in value]
        if isinstance(value, dict):
            return {
                key: item.upper() if key == "type" and isinstance(item, str)
                else GeminiAgent._rest_schema_types(item)
                for key, item in value.items()
            }
        return value
    
    async def process_message(
        self,
        message: str,
        conversation_history: Optional[List[Dict]] = None,
        tools: Optional[Dict[str, Callable]] = None
    ) -> Dict[str, Any]:
        """
        Process user message with Gemini and execute function calls.
        
        Args:
            message: User's message
            conversation_history: Previous conversation messages
            tools: Dictionary of tool name to callable function
        
        Returns:
            Response with text and any function call results
        """
        if not self.enabled:
            raise RuntimeError("Gemini API key is not configured")
        
        system_instruction = """You are MedSathi, a concise voice-first healthcare assistant for India.
Support Hindi, English and Hinglish, matching the user's language. Never diagnose or prescribe.
For a medicine price request, identify it using the catalogue and explain only returned prices.
For an order, ask whether the user wants generic/Jan Aushadhi or private medicine before searching
  if they have not said. If get_user_location reports that permission is missing, clearly ask the user
  to allow browser location or enter an address/PIN code; never claim that you are accessing location
  or searching before coordinates have been explicitly provided.
  Search only the browser-authorized or user-entered coordinates.
Present nearby results by provider-backed name, category, address, and calculated distance; never
invent contact details, opening hours, stock, or travel time. If the user selects a place, retrieve
its details. Prepare a WhatsApp link only after explicit confirmation to open WhatsApp. Never send
a message or place an order. Include quantity only when the user gave or confirmed one."""
        try:
            contents = []
            for item in conversation_history or []:
                role = "model" if item.get("role") in ("assistant", "model") else "user"
                contents.append({"role": role, "parts": [{"text": item.get("content", "")}]})
            contents.append({"role": "user", "parts": [{"text": message}]})
            tool_config = [{"functionDeclarations": self._rest_schema_types(self._create_function_declarations())}] if tools else None
            function_results = []
            for _ in range(5):
                payload = {
                    "systemInstruction": {"parts": [{"text": system_instruction}]},
                    "contents": contents,
                    "generationConfig": {
                        "thinkingConfig": {"thinkingLevel": "minimal"},
                    },
                }
                if tool_config:
                    payload["tools"] = tool_config
                # The FastAPI process can inherit a dead process-level proxy
                # (for example, 127.0.0.1:9) even when Windows is configured
                # for direct access. Gemini connectivity was verified directly,
                # so bypass environment proxies for this provider request only.
                async with httpx.AsyncClient(timeout=40, trust_env=False) as client:
                    response = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent",
                        headers={"x-goog-api-key": settings.GEMINI_API_KEY},
                        json=payload,
                    )
                    response.raise_for_status()
                body = response.json()
                candidates = body.get("candidates", [])
                if not candidates:
                    raise RuntimeError("Gemini returned no response candidates")
                candidate_content = candidates[0].get("content", {})
                parts = candidate_content.get("parts", [])
                calls = [part["functionCall"] for part in parts if "functionCall" in part]
                if not calls:
                    break
                # Keep the model's returned parts intact; Gemini 3 carries
                # thought_signature metadata on function-call parts.
                contents.append(candidate_content)
                function_response_parts = []
                for call in calls:
                    function_name = call.get("name", "")
                    function_args = call.get("args", {})
                    if not tools or function_name not in tools:
                        raise RuntimeError(f"Gemini requested unknown tool: {function_name}")
                    result = await tools[function_name](**function_args)
                    function_results.append({"function": function_name, "args": function_args, "result": result})
                    function_response_parts.append({"functionResponse": {
                        "name": function_name,
                        "response": {"result": result},
                    }})
                contents.append({"role": "user", "parts": function_response_parts})

            final_text = " ".join(part.get("text", "") for part in parts if part.get("text")).strip()
            if not final_text:
                raise RuntimeError("Gemini returned an empty response")
            set_gemini_runtime_status("active")
            return {
                "response": final_text,
                "intent": self._extract_intent(message),
                "function_calls": function_results,
            }
        except httpx.HTTPStatusError:
            set_gemini_runtime_status("degraded")
            raise
        except Exception:
            set_gemini_runtime_status("degraded")
            raise
    
    def _build_conversation_context(
        self,
        message: str,
        history: Optional[List[Dict]] = None
    ) -> List[Dict]:
        """Build conversation context for Gemini."""
        context = []
        if history:
            for msg in history:
                context.append({
                    "role": "model" if msg.get("role") in ("assistant", "model") else "user",
                    "parts": [msg.get("content", "")]
                })
        context.append({"role": "user", "parts": [message]})
        return context
    
    def _extract_intent(self, message: str) -> str:
        """Extract intent from user message."""
        message_lower = message.lower()
        
        if any(word in message_lower for word in ["price", "rate", "cost", "kitna", "rs", "₹"]):
            return "medicine_price_search"
        elif any(word in message_lower for word in ["order", "buy", "purchase", "book", "kharid"]):
            return "medicine_order"
        elif any(word in message_lower for word in ["pharmacy", "store", "nearby", "kahan"]):
            return "pharmacy_search"
        elif any(word in message_lower for word in ["information", "details", "use", "side effect", "kaise"]):
            return "medicine_info"
        else:
            return "general_query"
