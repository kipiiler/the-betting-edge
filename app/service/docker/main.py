import io
import random
import threading
from typing import Dict
import docker
import logging

from app.config.setting import settings
from app.models.game import GameStatus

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

        # create game network
        self.create_network(settings.GAME_NETWORK_NAME)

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
        
    def clean_container_internal(self, container_name: str) -> None:
        try:
            container = self.client.containers.get(container_name)
            container.exec_run("python cleanup.py")
            logger.info(f"Container '{container_name}' cleaned up.")
        except docker.errors.NotFound:
            logger.warning(f"Container '{container_name}' not found.")
        except Exception as e:
            logger.error(f"Failed to clean container '{container_name}': {str(e)}")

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
            
            self.connect_container_to_network(settings.GAME_NETWORK_NAME, f"game_server_{port}")

            # Execute the command inside the container
            exec_command = f"python main.py --port={port}"
            container.exec_run(exec_command, detach=True)

            logger.info(f"Game server started on port {port}.")
            return True
        except Exception as e:
            logger.error(f"Failed to start game server: {str(e)}")
            return False
        
    def stop_and_remove_container(self, container_name: str) -> None:
        try:
            container = self.client.containers.get(container_name)
            container.stop()
            container.remove(force=True)
            logger.info(f"Container '{container_name}' stopped and removed.")
        except docker.errors.NotFound:
            logger.warning(f"Container '{container_name}' not found.")
        except Exception as e:
            logger.error(f"Failed to stop and remove container '{container_name}': {str(e)}")

    def start_client_container(self, host: str, server_port: int, id: str) -> bool:

        client_container_name = f"client_container_{server_port}_{id}"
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
            
            self.connect_container_to_network(settings.GAME_NETWORK_NAME, client_container_name)

            # Execute the command inside the container
            exec_command = f"python main.py -H={host} --port={server_port}"
            container.exec_run(exec_command, detach=True)

            logger.info(f"Client container started.")
            return True
        except Exception as e:
            logger.error(f"Failed to start client container: {str(e)}")
            return False
        
    def get_client_score(self, container_name: str) -> int:
        try:
            container = self.client.containers.get(container_name)
            _, output = container.exec_run("python check.py")
            score = int(output.decode().strip())
            return score
        except docker.errors.NotFound:
            logger.warning(f"Container '{container_name}' not found.")
            return 0
        except Exception as e:
            logger.error(f"Failed to get score from container '{container_name}': {str(e)}")
            return 0
        
    def get_game_server_container_name(self, port: int) -> str:
        return f"game_server_{port}"
        
    def check_game_container_status(self, port: int) -> GameStatus:
        game_container_name = f"game_server_{port}"

        try:
            container = self.client.containers.get(game_container_name)
        except docker.errors.NotFound:
            return GameStatus.NON_EXISTENT
        
        _, output = container.exec_run("python check.py")
        if GameStatus.NOT_STARTED.value in output.decode():
            return GameStatus.NOT_STARTED
        elif GameStatus.IN_PROGRESS.value in output.decode():
            return GameStatus.IN_PROGRESS
        elif GameStatus.COMPLETED.value in output.decode():
            return GameStatus.COMPLETED
        else:
            return GameStatus.NON_EXISTENT
    
    def create_network(self, network_name: str) -> None:
        try:
            existing_networks = self.client.networks.list(names=[network_name])
            if existing_networks:
                logger.info(f"Network '{network_name}' already exists.")
                return

            self.client.networks.create(network_name, driver="bridge")
            logger.info(f"Network '{network_name}' created.")
        except docker.errors.APIError as e:
            logger.error(f"Failed to create network '{network_name}': {str(e)}")

    def connect_container_to_network(self, network_name: str, container_name: str) -> None:
        try:
            network = self.client.networks.get(network_name)
            container = self.client.containers.get(container_name)
            network.connect(container)
            logger.info(f"Container '{container.name}' connected to network '{network_name}'.")
        except docker.errors.NotFound:
            logger.error(f"Network '{network_name}' or container not found.")
        except Exception as e:
            logger.error(f"Failed to connect container to network '{network_name}': {str(e)}")

    def remove_network(self, network_name: str) -> None:
        try:
            network = self.client.networks.get(network_name)
            network.remove()
            logger.info(f"Network '{network_name}' removed.")
        except docker.errors.NotFound:
            logger.warning(f"Network '{network_name}' not found.")
        except Exception as e:
            logger.error(f"Failed to remove network '{network_name}': {str(e)}")

    def load_file_into_container(self, container_name: str, tarstream: io.BytesIO) -> None:
        try:
            container = self.client.containers.get(container_name)
            container.put_archive("/app", tarstream)
            logger.info(f"Files loaded into container '{container_name}'.")
        except docker.errors.NotFound:
            logger.warning(f"Container '{container_name}' not found.")
        except Exception as e:
            logger.error(f"Failed to load files into container '{container_name}': {str(e)}")

    def install_python_package(self, container_name: str) -> None:
        try:
            container = self.client.containers.get(container_name)
            container.exec_run("pip install -r requirements.txt")
            logger.info(f"Python packages installed in container '{container_name}'.")
        except docker.errors.NotFound:
            logger.warning(f"Container '{container_name}' not found.")
        except Exception as e:
            logger.error(f"Failed to install packages in container '{container_name}': {str(e)}")