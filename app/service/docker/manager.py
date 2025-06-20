import time
from threading import Thread
from collections import deque
from typing import Optional

from app.models.game import GameStatus
from app.service.docker.main import DockerService

class GameServerManager:
    def __init__(self, pool_size: int = 3, sim: bool = True):
        self.pool_size = pool_size
        self.sim = sim
        self.pool = deque() 
        self.active_containers = set()
        self.docker_service = DockerService()
        self.running = True

        self._init_pool()
        self.monitor_thread = Thread(target=self._monitor_pool, daemon=True)
        self.monitor_thread.start()

    def _init_pool(self):
        for _ in range(self.pool_size):
            self._start_new_game_server()

    def _start_new_game_server(self):
        port = self.docker_service.generate_random_port()
        success = self.docker_service.start_game_server(port, sim=self.sim)
        if success:
            self.pool.append((port, self.docker_service.get_game_server_container_name(port)))

    def allocate_server(self) -> Optional[int]:
        if not self.pool:
            self._start_new_game_server()

        if self.pool:
            port, container = self.pool.popleft()
            self.active_containers.add(port)
            return port
        return None

    def release_server(self, port: int):
        status = self.docker_service.check_game_container_status(port, sim=self.sim)
        if status == GameStatus.COMPLETED or status == GameStatus.NOT_STARTED:
            self.docker_service.clean_container_internal(self.docker_service.get_game_server_container_name(port))
            self.pool.append((port, self.docker_service.get_game_server_container_name(port)))
            self.active_containers.discard(port)
        else:
            pass

    def _monitor_pool(self):
        while self.running:
            while len(self.pool) < self.pool_size:
                self._start_new_game_server()

            # conduct pruning for unused resources
            if len(self.pool) > self.pool_size + 2:
                port, _ = self.pool.pop()
                self.docker_service.stop_and_remove_container(self.docker_service.get_game_server_container_name(port))
                self.docker_service.release_port(port)

            time.sleep(10)

    def shutdown(self):
        self.running = False
        self.monitor_thread.join()
        for port, _ in self.pool:
            self.docker_service.stop_and_remove_container(self.docker_service.get_game_server_container_name(port))
