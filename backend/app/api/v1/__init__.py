"""
API v1 router aggregating all endpoints.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import auth, estates, platform, reports, tip_offs

api_router = APIRouter()

for module in (auth, platform, estates, reports, tip_offs):
    api_router.include_router(module.router)
