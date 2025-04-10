from fastapi import APIRouter
from app.service.docker.main import DockerService
router = APIRouter(prefix="/docker", tags=["docker"])

@router.get("/status")
async def list_containers():
    docker_service = DockerService()
    return docker_service.get_all_containers_live_status()


@router.post("/port")
async def generate_port():
    docker_service = DockerService()
    port = docker_service.generate_random_port()

    docker_service.start_game_server(port)

    name = docker_service.get_game_server_container_name(port)

    docker_service.start_client_container(name, port, "client")
    docker_service.start_client_container(name, port, "client2")

    out = docker_service.check_game_container_status(port)
    
    return {"port": port, "status": out.value}

@router.get("/port/{port}")
async def get_port_status(port: int):
    docker_service = DockerService()
    out = docker_service.check_game_container_status(port)
    return {"port": port, "status": out.value}