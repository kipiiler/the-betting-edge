from fastapi import APIRouter
from app.service.cache.redis import RedisService
from app.service.docker.main import DockerService
router = APIRouter(prefix="/docker", tags=["docker"])

@router.get("/status")
async def list_containers():
    docker_service = DockerService()
    return docker_service.get_all_containers_live_status()


@router.post("/port")
async def generate_port():
    docker_service = DockerService()
    redis_service = RedisService(host='redis', port=6379)
    ###############################################################################
    port = docker_service.generate_random_port()

    docker_service.start_game_server(port)

    name = docker_service.get_game_server_container_name(port)

    client_name_1 = f"client_container_{port}_client"
    client_name_2 = f"client_container_{port}_client2"

    docker_service.start_client_container(name, port, "client")
    docker_service.start_client_container(name, port, "client2")

    redis_service.put(port, [name, client_name_1, client_name_2], expire=3600)

    out = docker_service.check_game_container_status(port)
    
    return {"port": port, "status": out.value}

@router.get("/port/{port}")
async def get_port_status(port: int):
    docker_service = DockerService()
    redis_service = RedisService(host='redis', port=6379)
    ###############################################################################
    out = docker_service.check_game_container_status(port)

    if out.value != 'DONE':
        return {"port": port, "status": out.value}

    name_list = redis_service.get(port)
    data = {}
    for container_name in name_list:
        if "client" in container_name:
            username = container_name.split("_")[3]
            score = docker_service.get_client_score(container_name)
            data[username] = score
    redis_service.remove(port)
    docker_service.release_port(port)

    # rough clean up
    for container_name in name_list:
        docker_service.stop_and_remove_container(container_name)

    return {"port": port, "status": out.value, "score": data}