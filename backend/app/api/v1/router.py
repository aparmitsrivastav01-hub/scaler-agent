from fastapi import APIRouter
from app.api.v1.endpoints import voice, conversation, medicine

api_router = APIRouter()

api_router.include_router(voice.router, prefix="/voice", tags=["voice"])
api_router.include_router(conversation.router, prefix="/conversation", tags=["conversation"])
api_router.include_router(medicine.router, prefix="/medicine", tags=["medicine"])
