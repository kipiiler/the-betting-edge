import logging
from app.service.docker.manager import DockerPoolManager
from app.config.setting import settings

logger = logging.getLogger(__name__)

def initialize_docker_pool():
    """Initialize the Docker container pool on application startup."""
    try:
        logger.info("Initializing Docker container pool...")
        pool_manager = DockerPoolManager()
        
        # Get initial status
        status = pool_manager.get_pool_status()
        logger.info(f"Docker pool initialized successfully. Status: {status}")
        
        return pool_manager
    except Exception as e:
        logger.error(f"Failed to initialize Docker pool: {e}")
        raise

def shutdown_docker_pool():
    """Shutdown the Docker container pool on application shutdown."""
    try:
        logger.info("Shutting down Docker container pool...")
        pool_manager = DockerPoolManager()
        pool_manager.shutdown()
        logger.info("Docker pool shutdown complete")
    except Exception as e:
        logger.error(f"Error during Docker pool shutdown: {e}") 