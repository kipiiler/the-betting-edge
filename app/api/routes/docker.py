from fastapi import APIRouter, HTTPException
from app.service.docker.shared_manager import SharedDockerPoolManager

router = APIRouter(prefix="/docker", tags=["docker"])

@router.get("/pool/status")
async def get_pool_status():
    """Get the current status of the shared Docker container pool."""
    try:
        pool_manager = SharedDockerPoolManager()
        status = pool_manager.get_pool_status()
        return {
            "success": True,
            "data": status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get pool status: {str(e)}")

@router.post("/pool/scale")
async def scale_pool(target_size: int):
    """Scale the shared Docker container pool to a target size."""
    try:
        pool_manager = SharedDockerPoolManager()
        current_status = pool_manager.get_pool_status()
        
        return {
            "success": True,
            "message": f"Pool status retrieved. Current size: {current_status.get('total_containers', 0)}, Target: {target_size}",
            "current_status": current_status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get pool status: {str(e)}")

@router.get("/containers")
async def get_all_containers():
    """Get information about all Docker containers."""
    try:
        pool_manager = SharedDockerPoolManager()
        containers = pool_manager.docker_service.get_all_containers_live_status()
        return {
            "success": True,
            "data": containers,
            "count": len(containers)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get containers: {str(e)}")

@router.get("/pool/detailed")
async def get_detailed_pool_status():
    """Get detailed information about the shared pool including individual container states."""
    try:
        pool_manager = SharedDockerPoolManager()
        
        # Get basic pool status
        pool_status = pool_manager.get_pool_status()
        
        # Get detailed container information
        pool_containers = pool_manager._get_pool_containers()
        active_containers = pool_manager._get_active_containers()
        
        detailed_info = {
            "pool_summary": pool_status,
            "idle_containers": [
                {
                    "port": container.port,
                    "container_name": container.container_name,
                    "state": container.state.value,
                    "created_by": container.created_by
                }
                for container in pool_containers
            ],
            "active_containers": [
                {
                    "port": container.port,
                    "container_name": container.container_name,
                    "state": container.state.value,
                    "acquired_by": container.acquired_by,
                    "acquired_at": container.acquired_at,
                    "created_by": container.created_by
                }
                for container in active_containers
            ]
        }
        
        return {
            "success": True,
            "data": detailed_info
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get detailed pool status: {str(e)}")