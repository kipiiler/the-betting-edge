from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from typing import Dict, List

from app.service.docker.manager import DockerManagerService

router = APIRouter(prefix="/docker", tags=["Docker Management"])


class ContainerInfo(BaseModel):
    """Container information in the pool."""
    name: str = Field(description="Container name")
    port: int = Field(description="Container port")
    status: str = Field(description="Container status")
    acquired_by: str | None = Field(default=None, description="Worker that acquired the container")
    acquired_at: float | None = Field(default=None, description="Timestamp when container was acquired")


class PoolStatusResponse(BaseModel):
    """Response for pool status endpoint."""
    total_containers: int = Field(description="Total number of containers in pool")
    idle_containers: int = Field(description="Number of idle containers")
    busy_containers: int = Field(description="Number of busy containers")
    starting_containers: int = Field(description="Number of starting containers")
    error_containers: int = Field(description="Number of containers in error state")
    pool_size: int = Field(description="Configured pool size")
    containers: List[ContainerInfo] = Field(description="List of all containers in the pool")


@router.get(
    "/pool/status",
    summary="Get Docker container pool status",
    response_model=PoolStatusResponse,
    status_code=status.HTTP_200_OK,
)
async def get_pool_status():
    """
    Get the current status of the Docker container pool.
    Shows how many containers are idle, busy, starting, or in error state.
    """
    docker_manager = DockerManagerService()
    status_data = docker_manager.get_pool_status()
    return PoolStatusResponse(**status_data)


@router.post(
    "/pool/refresh",
    summary="Refresh the container pool",
    status_code=status.HTTP_200_OK,
)
async def refresh_pool():
    """
    Force a refresh of the container pool.
    This will check container health and replenish the pool if needed.
    """
    docker_manager = DockerManagerService()
    docker_manager._check_pool_health()
    return {"message": "Pool refresh completed"}


@router.post(
    "/pool/shutdown",
    summary="Shutdown the Docker manager",
    status_code=status.HTTP_200_OK,
)
async def shutdown_manager():
    """
    Shutdown the Docker manager and clean up all containers.
    This should only be used for maintenance or system shutdown.
    """
    docker_manager = DockerManagerService()
    docker_manager.shutdown()
    return {"message": "Docker manager shutdown completed"}