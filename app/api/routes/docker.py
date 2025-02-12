from fastapi import APIRouter
from app.service.docker.main import DockerService
router = APIRouter(prefix="/docker", tags=["docker"])

@router.get("/status")
async def list_containers():
    docker_service = DockerService()
    return docker_service.get_all_containers_live_status()