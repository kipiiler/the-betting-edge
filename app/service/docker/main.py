import random
import threading
from typing import Dict
import docker
import logging

from app.config.setting import settings

logger = logging.getLogger(__name__)

class DockerService:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(DockerService, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self.client = docker.from_env()
        self._initialized = True
        self.use_ports = set()
        self._port_lock = threading.Lock()

        
        # pull game engine image
        self._pull_image(settings.GAME_ENGINE_IMAGE, force=False)
        # pull client image
        self._pull_image(settings.RUNNER_IMAGE, force=False)

    def get_all_containers_live_status(self) -> Dict[str, str]:
        try:
            containers = self.client.containers.list(all=True)
            return {
                container.name: container.status
                for container in containers
            }
        except Exception as e:
            logger.error(f"Failed to list containers: {str(e)}")
            return {}
        
    def generate_random_port(self) -> int:
        with self._port_lock:
            while True:
                port = random.randint(settings.GAME_ENGINE_PORT_START, settings.GAME_ENGINE_PORT_END)
                if port not in self.use_ports:
                    self.use_ports.add(port)
                    return port

    def release_port(self, port: int) -> None:
        with self._port_lock:
            if port in self.use_ports:
                self.use_ports.remove(port)
            else:
                return
        
    def _pull_image(self, image_name: str, force: bool = False) -> None:
        if force:
            logger.info(f"Pulling image '{image_name}'...")
            self.client.images.pull(image_name)
            return

        try:
            self.client.images.get(image_name)
            logger.info(f"Image '{image_name}' already exists.")
        except docker.errors.ImageNotFound:
            logger.info(f"Image '{image_name}' not found. Pulling the image...")
            self.client.images.pull(image_name)
        except Exception as e:
            logger.error(f"Failed to pull image '{image_name}': {str(e)}")


    def _start_container(self, image: str, ports: Dict[str, int], name: str, environment: Dict[str, int]) -> None:
        try:
            container = self.client.containers.run(
                image,
                detach=True,
                ports=ports,
                name=name,
                environment=environment,
            )
            logger.info(f"Container '{name}' started successfully.")
            return container
        except Exception as e:
            logger.error(f"Failed to start container '{name}': {str(e)}")
            return None

    def start_game_server(self, port: int) -> bool:
        try:
            container = self._start_container(
                settings.GAME_ENGINE_IMAGE,
                ports={f"{port}/tcp": port},
                name=f"game_server_{port}",
                environment={
                    "PORT": str(port),
                    "DOCKER_HOST": settings.DOCKER_SOCKET,
                },
            )

            if container is None:
                logger.error(f"Failed to start game server on port {port}.")
                return False
            
            # Execute the command inside the container
            exec_command = f"python main.py --port={port}"
            container.exec_run(exec_command, detach=True)

            logger.info(f"Game server started on port {port}.")
            return True
        except Exception as e:
            logger.error(f"Failed to start game server: {str(e)}")
            return False
        
    def start_client_container(self, server_port: int, id: str) -> bool:
        try:
            container = self._start_container(
                settings.RUNNER_IMAGE,
                ports={},
                name=f"client_container_{server_port}_{id}",
                environment={
                    "DOCKER_HOST": settings.DOCKER_SOCKET,
                },
            )

            if container is None:
                logger.error(f"Failed to start client container.")
                return False

            # Execute the command inside the container
            exec_command = f"python main.py --port={server_port}"
            container.exec_run(exec_command, detach=True)

            logger.info(f"Client container started.")
            return True
        except Exception as e:
            logger.error(f"Failed to start client container: {str(e)}")
            return False