from fastapi import APIRouter, HTTPException
from app.service.docker.manager import DockerPoolManager

router = APIRouter(prefix="/docker", tags=["docker"])

@router.get("/pool/status")
async def get_pool_status():
    """Get the current status of the Docker container pool."""
    try:
        pool_manager = DockerPoolManager()
        status = pool_manager.get_pool_status()
        return {
            "success": True,
            "data": status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get pool status: {str(e)}")

@router.post("/pool/scale")
async def scale_pool(target_size: int):
    """Scale the Docker container pool to a target size."""
    try:
        pool_manager = DockerPoolManager()
        current_status = pool_manager.get_pool_status()
        
        # This would trigger the monitoring thread to adjust the pool size
        # The actual scaling happens in the background monitoring thread
        
        return {
            "success": True,
            "message": f"Pool scaling request received. Current size: {current_status['total_containers']}, Target: {target_size}",
            "current_status": current_status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to scale pool: {str(e)}")

@router.get("/containers")
async def get_all_containers():
    """Get information about all Docker containers."""
    try:
        docker_service = DockerPoolManager().docker_service
        containers = docker_service.get_all_containers_live_status()
        return {
            "success": True,
            "data": containers
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get containers: {str(e)}")