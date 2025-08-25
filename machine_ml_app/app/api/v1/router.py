from fastapi import APIRouter
from app.api.v1.endpoints import data, ml, analytics, railway

api_router = APIRouter()

api_router.include_router(data.router, prefix="/data", tags=["data"])
api_router.include_router(ml.router, prefix="/ml", tags=["machine-learning"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(railway.router, prefix="/railway", tags=["railway-database"])