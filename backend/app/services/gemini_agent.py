from typing import List, Dict, Any, Optional, Callable
import httpx
from app.core.config import secret_is_configured, settings
from app.schemas.medicine import MedicineDetailResponse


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
                "name": "find_nearby_pharmacies",
                "description": "Find nearby pharmacies using user location",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "latitude": {
                            "type": "number",
                            "description": "User's latitude"
                        },
                        "longitude": {
                            "type": "number",
                            "description": "User's longitude"
                        },
                        "medicine_name": {
                            "type": "string",
                            "description": "Medicine to search for"
                        }
                    },
                    "required": ["latitude", "longitude"]
                }
            },
            {
                "name": "check_pharmacy_stock",
                "description": "Check medicine availability at a specific pharmacy",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pharmacy_id": {
                            "type": "string",
                            "description": "Pharmacy identifier"
                        },
                        "medicine_id": {
                            "type": "integer",
                            "description": "Medicine ID to check"
                        }
                    },
                    "required": ["pharmacy_id", "medicine_id"]
                }
            },
            {
                "name": "create_whatsapp_order",
                "description": "Send a WhatsApp order request after user confirmation",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "medicine_id": {
                            "type": "integer",
                            "description": "Medicine ID to order"
                        },
                        "pharmacy_id": {
                            "type": "string",
                            "description": "Selected pharmacy ID"
                        },
                        "quantity": {
                            "type": "integer",
                            "description": "Quantity to order"
                        },
                        "user_phone": {
                            "type": "string",
                            "description": "User's phone number for WhatsApp"
                        }
                    },
                    "required": ["medicine_id", "pharmacy_id", "quantity", "user_phone"]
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
For a medicine price request, first identify it using the medicine catalogue tool. Ask for
strength or dosage form when the catalogue has ambiguous matches. Once identified, call
compare_medicine_prices and explain only the returned catalogue prices as reference prices.
Use prior conversation to resolve follow-up answers such as a medicine strength. Never invent
catalogue entries, prices, availability, or tool results. Ask before any order is placed."""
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
                }
                if tool_config:
                    payload["tools"] = tool_config
                async with httpx.AsyncClient(timeout=40) as client:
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
            return {
                "response": final_text,
                "intent": self._extract_intent(message),
                "function_calls": function_results,
            }
        except Exception:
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
