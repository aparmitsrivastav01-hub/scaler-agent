from fastapi import APIRouter
from app.api.v1.endpoints import voice, conversation, medicine, location, pharmacy, orders

api_router = APIRouter()

api_router.include_router(voice.router, prefix="/voice", tags=["voice"])
api_router.include_router(conversation.router, prefix="/conversation", tags=["conversation"])
api_router.include_router(conversation.agent_router, prefix="/agent", tags=["agent"])
api_router.include_router(medicine.router, prefix="/medicine", tags=["medicine"])
api_router.include_router(location.router, prefix="/location", tags=["location"])
api_router.include_router(pharmacy.router, prefix="/pharmacy", tags=["pharmacy"])
api_router.include_router(orders.router, prefix="/orders", tags=["orders"])
