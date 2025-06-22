import asyncio
import logging
import threading
import time
from typing import Optional, Dict, List
from dataclasses import dataclass
from enum import Enum

from app.service.docker.main import DockerService
from app.config.setting import settings

logger = logging.getLogger(__name__)


class ContainerStatus(Enum):
    """Status of a container in the pool."""
    IDLE = "idle"
    BUSY = "busy"
    STARTING = "starting"
    ERROR = "error"


@dataclass
class PooledContainer:
    """Represents a container in the pool."""
    container_name: str
    port: int
    status: ContainerStatus
    acquired_at: Optional[float] = None
    acquired_by: Optional[str] = None


class DockerManagerService:
    """
    Manages a pool of pre-spawned Docker containers for game simulations.
    Provides container acquisition and release functionality.
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(DockerManagerService, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        
        self.docker_service = DockerService()
        self._initialized = True
        
        # Container pool management
        self.container_pool: Dict[str, PooledContainer] = {}
        self.pool_lock = threading.Lock()
        
        # Configuration
        self.pool_size = getattr(settings, 'CONTAINER_POOL_SIZE', 10)
        self.container_timeout = getattr(settings, 'CONTAINER_TIMEOUT', 300)  # 5 minutes
        
        # Health check thread
        self.health_check_thread = None
        self.shutdown_event = threading.Event()
        
        # Initialize the pool
        self._initialize_pool()
        
        # Start health check thread
        self._start_health_check()

    def _initialize_pool(self) -> None:
        """Initialize the container pool with pre-spawned containers."""
        logger.info(f"Initializing container pool with {self.pool_size} containers...")
        
        for i in range(self.pool_size):
            try:
                port = self.docker_service.generate_random_port()
                container_name = f"pool_game_server_{port}"
                
                # Create idle container
                container = self.docker_service.client.containers.run(
                    settings.GAME_ENGINE_IMAGE,
                    detach=True,
                    ports={f"{port}/tcp": port},
                    name=container_name,
                    environment={
                        "PORT": str(port),
                        "DOCKER_HOST": settings.DOCKER_SOCKET,
                    },
                )
                
                # Connect to network
                self.docker_service.connect_container_to_network(
                    settings.GAME_NETWORK_NAME, container_name
                )
                
                # Add to pool
                with self.pool_lock:
                    self.container_pool[container_name] = PooledContainer(
                        container_name=container_name,
                        port=port,
                        status=ContainerStatus.IDLE
                    )
                
                logger.info(f"Added container {container_name} to pool")
                
            except Exception as e:
                logger.error(f"Failed to initialize container {i}: {str(e)}")
                # Release port if container creation failed
                if 'port' in locals():
                    self.docker_service.release_port(port)

    def _start_health_check(self) -> None:
        """Start the health check thread for monitoring container status."""
        def health_check_loop():
            while not self.shutdown_event.is_set():
                try:
                    self._check_pool_health()
                    time.sleep(30)  # Check every 30 seconds
                except Exception as e:
                    logger.error(f"Health check error: {str(e)}")
                    time.sleep(60)  # Wait longer on error
        
        self.health_check_thread = threading.Thread(target=health_check_loop, daemon=True)
        self.health_check_thread.start()
        logger.info("Health check thread started")

    def _check_pool_health(self) -> None:
        """Check the health of containers in the pool and replace failed ones."""
        with self.pool_lock:
            containers_to_remove = []
            
            for container_name, pooled_container in self.container_pool.items():
                try:
                    container = self.docker_service._get_container(container_name)
                    
                    if not container:
                        logger.warning(f"Container {container_name} not found, marking for removal")
                        containers_to_remove.append(container_name)
                        continue
                    
                    # Check if container is still running
                    container.reload()
                    if container.status != "running":
                        logger.warning(f"Container {container_name} is not running (status: {container.status})")
                        containers_to_remove.append(container_name)
                        continue
                    
                    # Check for timeout on busy containers
                    if (pooled_container.status == ContainerStatus.BUSY and 
                        pooled_container.acquired_at and 
                        time.time() - pooled_container.acquired_at > self.container_timeout):
                        logger.warning(f"Container {container_name} timed out, releasing")
                        self._release_container_internal(container_name)
                        
                except Exception as e:
                    logger.error(f"Error checking container {container_name}: {str(e)}")
                    containers_to_remove.append(container_name)
            
            # Remove failed containers
            for container_name in containers_to_remove:
                self._remove_container_from_pool(container_name)
            
            # Replenish pool if needed
            idle_count = sum(1 for c in self.container_pool.values() if c.status == ContainerStatus.IDLE)
            if idle_count < self.pool_size // 2:  # Replenish if less than half are idle
                self._replenish_pool()

    def _remove_container_from_pool(self, container_name: str) -> None:
        """Remove a container from the pool and clean it up."""
        pooled_container = self.container_pool.get(container_name)
        if pooled_container:
            # Release port
            self.docker_service.release_port(pooled_container.port)
            
            # Remove container
            self.docker_service.stop_and_remove_container(container_name)
            
            # Remove from pool
            del self.container_pool[container_name]
            logger.info(f"Removed container {container_name} from pool")

    def _replenish_pool(self) -> None:
        """Add new containers to replenish the pool."""
        current_size = len(self.container_pool)
        needed = self.pool_size - current_size
        
        logger.info(f"Replenishing pool: adding {needed} containers")
        
        for i in range(needed):
            try:
                port = self.docker_service.generate_random_port()
                container_name = f"pool_game_server_{port}"
                
                # Create new container
                container = self.docker_service.client.containers.run(
                    settings.GAME_ENGINE_IMAGE,
                    detach=True,
                    ports={f"{port}/tcp": port},
                    name=container_name,
                    environment={
                        "PORT": str(port),
                        "DOCKER_HOST": settings.DOCKER_SOCKET,
                    },
                )
                
                # Connect to network
                self.docker_service.connect_container_to_network(
                    settings.GAME_NETWORK_NAME, container_name
                )
                
                # Add to pool
                self.container_pool[container_name] = PooledContainer(
                    container_name=container_name,
                    port=port,
                    status=ContainerStatus.IDLE
                )
                
                logger.info(f"Added replacement container {container_name} to pool")
                
            except Exception as e:
                logger.error(f"Failed to replenish container {i}: {str(e)}")
                if 'port' in locals():
                    self.docker_service.release_port(port)

    def acquire_container(self, worker_id: str) -> Optional[PooledContainer]:
        """
        Acquire an idle container from the pool.
        
        Args:
            worker_id: Identifier of the worker requesting the container
            
        Returns:
            PooledContainer if available, None otherwise
        """
        with self.pool_lock:
            # Find an idle container
            for container_name, pooled_container in self.container_pool.items():
                if pooled_container.status == ContainerStatus.IDLE:
                    # Mark as busy
                    pooled_container.status = ContainerStatus.BUSY
                    pooled_container.acquired_at = time.time()
                    pooled_container.acquired_by = worker_id
                    
                    logger.info(f"Container {container_name} acquired by worker {worker_id}")
                    return pooled_container
            
            logger.warning(f"No idle containers available for worker {worker_id}")
            return None

    def release_container(self, container_name: str, worker_id: str) -> bool:
        """
        Release a container back to the pool.
        
        Args:
            container_name: Name of the container to release
            worker_id: ID of the worker releasing the container
            
        Returns:
            True if successfully released, False otherwise
        """
        return self._release_container_internal(container_name, worker_id)

    def _release_container_internal(self, container_name: str, worker_id: Optional[str] = None) -> bool:
        """Internal method to release a container."""
        with self.pool_lock:
            pooled_container = self.container_pool.get(container_name)
            if not pooled_container:
                logger.warning(f"Container {container_name} not found in pool")
                return False
            
            # Verify ownership if worker_id provided
            if worker_id and pooled_container.acquired_by != worker_id:
                logger.warning(f"Worker {worker_id} cannot release container {container_name} (owned by {pooled_container.acquired_by})")
                return False
            
            # Reset container state
            pooled_container.status = ContainerStatus.IDLE
            pooled_container.acquired_at = None
            pooled_container.acquired_by = None
            
            # Clean up the container
            try:
                container = self.docker_service._get_container(container_name)
                if container:
                    # Stop any running processes and clean up
                    container.exec_run("pkill -f 'python main.py'", detach=True)
                    time.sleep(1)  # Give time for processes to stop
                    
                    # Run cleanup if available
                    self.docker_service.clean_container_internal(container_name)
                    
            except Exception as e:
                logger.error(f"Error cleaning up container {container_name}: {str(e)}")
            
            logger.info(f"Container {container_name} released back to pool")
            return True

    def get_pool_status(self) -> Dict:
        """Get the current status of the container pool."""
        with self.pool_lock:
            status = {
                "total_containers": len(self.container_pool),
                "idle_containers": sum(1 for c in self.container_pool.values() if c.status == ContainerStatus.IDLE),
                "busy_containers": sum(1 for c in self.container_pool.values() if c.status == ContainerStatus.BUSY),
                "starting_containers": sum(1 for c in self.container_pool.values() if c.status == ContainerStatus.STARTING),
                "error_containers": sum(1 for c in self.container_pool.values() if c.status == ContainerStatus.ERROR),
                "pool_size": self.pool_size,
                "containers": [
                    {
                        "name": c.container_name,
                        "port": c.port,
                        "status": c.status.value,
                        "acquired_by": c.acquired_by,
                        "acquired_at": c.acquired_at
                    }
                    for c in self.container_pool.values()
                ]
            }
            return status

    def shutdown(self) -> None:
        """Shutdown the manager and clean up all containers."""
        logger.info("Shutting down Docker manager...")
        
        # Stop health check thread
        self.shutdown_event.set()
        if self.health_check_thread:
            self.health_check_thread.join(timeout=5)
        
        # Clean up all containers
        with self.pool_lock:
            for container_name in list(self.container_pool.keys()):
                self._remove_container_from_pool(container_name)
        
        logger.info("Docker manager shutdown complete")
