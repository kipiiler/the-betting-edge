from fastapi import APIRouter, Depends, HTTPException

from app.api.routes.utils import router as utils_router
from app.api.routes.docker import router as docker_router

api_router = APIRouter()
api_router.include_router(utils_router)
api_router.include_router(docker_router)