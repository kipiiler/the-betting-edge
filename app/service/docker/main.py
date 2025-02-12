import docker
import logging

logger = logging.getLogger(__name__)


class DockerService:
    def __init__(self):
        self.client = docker.from_env()

    def get_all_containers_live_status(self):
        try:
            containers = self.client.containers.list(all=True)
            return {
                container.name: container.status
                for container in containers
            }
        except Exception as e:
            logger.error(f"Failed to list containers: {str(e)}")
            return {}