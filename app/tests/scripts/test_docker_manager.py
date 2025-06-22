#!/usr/bin/env python3
"""
Test script for the Docker Manager Service.
This script demonstrates the container pooling functionality.
"""

import asyncio
import time
import uuid
from app.service.docker.manager import DockerManagerService
from app.service.rabbitmq.simulation_worker_v2 import SimulationWorkerV2


def test_docker_manager():
    """Test the Docker manager service."""
    print("🚀 Testing Docker Manager Service...")
    
    # Initialize the manager
    manager = DockerManagerService()
    
    # Get initial pool status
    status = manager.get_pool_status()
    print(f"📊 Initial pool status:")
    print(f"   Total containers: {status['total_containers']}")
    print(f"   Idle containers: {status['idle_containers']}")
    print(f"   Busy containers: {status['busy_containers']}")
    print(f"   Pool size: {status['pool_size']}")
    
    # Test container acquisition
    print("\n🔍 Testing container acquisition...")
    worker_id = f"test_worker_{uuid.uuid4().hex[:8]}"
    
    # Acquire a container
    container = manager.acquire_container(worker_id)
    if container:
        print(f"✅ Acquired container: {container.container_name} on port {container.port}")
        
        # Check pool status after acquisition
        status = manager.get_pool_status()
        print(f"📊 Pool status after acquisition:")
        print(f"   Idle containers: {status['idle_containers']}")
        print(f"   Busy containers: {status['busy_containers']}")
        
        # Simulate some work
        print("⏳ Simulating work for 3 seconds...")
        time.sleep(3)
        
        # Release the container
        success = manager.release_container(container.container_name, worker_id)
        if success:
            print(f"✅ Released container: {container.container_name}")
        else:
            print(f"❌ Failed to release container: {container.container_name}")
        
        # Check final pool status
        status = manager.get_pool_status()
        print(f"📊 Final pool status:")
        print(f"   Idle containers: {status['idle_containers']}")
        print(f"   Busy containers: {status['busy_containers']}")
    else:
        print("❌ Failed to acquire container")
    
    print("\n✅ Docker Manager test completed!")


async def test_simulation_worker():
    """Test the simulation worker with Docker manager."""
    print("\n🚀 Testing Simulation Worker V2...")
    
    # Create a test worker
    worker = SimulationWorkerV2(name="test_worker")
    
    # Test message processing (without actually running simulation)
    test_data = {
        "job_id": f"test_job_{uuid.uuid4().hex[:8]}",
        "type": "RUN",
        "username": "test_user",
        "tarstream": "dGVzdA==",  # base64 encoded "test"
    }
    
    print(f"📨 Processing test message: {test_data['job_id']}")
    
    # This would normally process the message
    # For testing, we'll just check if the worker can be created
    print("✅ Simulation Worker V2 created successfully!")
    print("   (Message processing would happen in a real scenario)")


def main():
    """Main test function."""
    print("🧪 Starting Docker Manager and Simulation Worker tests...\n")
    
    # Test Docker Manager
    test_docker_manager()
    
    # Test Simulation Worker
    asyncio.run(test_simulation_worker())
    
    print("\n🎉 All tests completed!")


if __name__ == "__main__":
    main() 