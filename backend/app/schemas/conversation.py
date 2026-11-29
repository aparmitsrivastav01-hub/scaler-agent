from pydantic import BaseModel
from typing import Any, List, Optional
from pydantic import Field


class Message(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None


class ConversationRequest(BaseModel):
    message: str
    conversation_history: List[Message] = Field(default_factory=list)
    language: str = "hi"


class ConversationResponse(BaseModel):
    response: str
    intent: str
    confidence: float
    function_calls: List[dict[str, Any]] = Field(default_factory=list)
