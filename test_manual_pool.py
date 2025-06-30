#!/usr/bin/env python3
"""
Manual test script for Docker pool management.
This script demonstrates real container acquisition and usage.
"""

import time
import requests
import json
from app.service.docker.manager import DockerPoolManager

def test_api_endpoints():
    """Test the API endpoints."""
    print("🔍 Testing API endpoints...")
    
    # Test pool status
    try:
        response = requests.get("http://localhost:8002/docker/pool/status")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Pool status: {json.dumps(data, indent=2)}")
        else:
            print(f"❌ Failed to get pool status: {response.status_code}")
    except Exception as e:
        print(f"❌ API test failed: {e}")

def test_container_acquisition():
    """Test manual container acquisition and release."""
    print("\n🔧 Testing manual container acquisition...")
    
    pool_manager = DockerPoolManager()
    
    # Get initial status
    initial_status = pool_manager.get_pool_status()
    print(f"Initial pool size: {initial_status['pool_size']}")
    
    # Acquire multiple containers
    acquired_ports = []
    worker_ids = ["test_worker_1", "test_worker_2", "test_worker_3"]
    
    for worker_id in worker_ids:
        print(f"Acquiring container for {worker_id}...")
        port = pool_manager.acquire_container(worker_id, timeout=10)
        if port:
            acquired_ports.append((worker_id, port))
            print(f"✅ Acquired container on port {port} for {worker_id}")
        else:
            print(f"❌ Failed to acquire container for {worker_id}")
    
    # Check status after acquisition
    mid_status = pool_manager.get_pool_status()
    print(f"Pool size after acquisition: {mid_status['pool_size']}")
    print(f"Active containers: {mid_status['active_containers']}")
    
    # Simulate some work
    print("⏳ Simulating work for 5 seconds...")
    time.sleep(5)
    
    # Release containers
    for worker_id, port in acquired_ports:
        print(f"Releasing container on port {port} for {worker_id}...")
        success = pool_manager.release_container(port, worker_id)
        if success:
            print(f"✅ Released container on port {port}")
        else:
            print(f"❌ Failed to release container on port {port}")
    
    # Check final status
    final_status = pool_manager.get_pool_status()
    print(f"Final pool size: {final_status['pool_size']}")
    print(f"Active containers: {final_status['active_containers']}")
    
    return len(acquired_ports) > 0

def test_concurrent_workers():
    """Test that multiple workers can use the pool."""
    print("\n🔄 Testing concurrent worker simulation...")
    
    import threading
    
    results = []
    
    def worker_simulation(worker_id: str):
        """Simulate a worker using the pool."""
        try:
            pool_manager = DockerPoolManager()
            
            # Acquire container
            port = pool_manager.acquire_container(worker_id, timeout=10)
            if port:
                print(f"  {worker_id}: Acquired port {port}")
                
                # Simulate work
                time.sleep(2)
                
                # Release container
                success = pool_manager.release_container(port, worker_id)
                if success:
                    print(f"  {worker_id}: Released port {port}")
                    results.append(True)
                else:
                    print(f"  {worker_id}: Failed to release port {port}")
                    results.append(False)
            else:
                print(f"  {worker_id}: Failed to acquire container")
                results.append(False)
        except Exception as e:
            print(f"  {worker_id}: Error - {e}")
            results.append(False)
    
    # Start multiple worker threads
    threads = []
    for i in range(5):
        worker_id = f"concurrent_worker_{i}"
        thread = threading.Thread(target=worker_simulation, args=(worker_id,))
        threads.append(thread)
        thread.start()
    
    # Wait for all threads to complete
    for thread in threads:
        thread.join()
    
    successful = sum(results)
    print(f"✅ Concurrent test completed: {successful}/{len(results)} successful")
    
    return successful > 0

def test_pool_scaling():
    """Test pool scaling functionality."""
    print("\n📈 Testing pool scaling...")
    
    try:
        # Try to scale the pool
        response = requests.post("http://localhost:8002/docker/pool/scale?target_size=8")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Pool scaling response: {json.dumps(data, indent=2)}")
        else:
            print(f"❌ Failed to scale pool: {response.status_code}")
    except Exception as e:
        print(f"❌ Pool scaling test failed: {e}")

def main():
    """Run all manual tests."""
    print("🚀 Starting manual Docker pool tests...")
    print("=" * 50)
    
    # Test 1: API endpoints
    test_api_endpoints()
    
    # Test 2: Container acquisition
    if test_container_acquisition():
        print("✅ Container acquisition test passed")
    else:
        print("❌ Container acquisition test failed")
    
    # Test 3: Concurrent workers
    if test_concurrent_workers():
        print("✅ Concurrent workers test passed")
    else:
        print("❌ Concurrent workers test failed")
    
    # Test 4: Pool scaling
    test_pool_scaling()
    
    print("\n" + "=" * 50)
    print("🎉 Manual tests completed!")
    print("\n💡 Tips:")
    print("- Check the API endpoints at http://localhost:8002/docker/pool/status")
    print("- Monitor Docker containers with: docker ps")
    print("- Check logs with: docker-compose logs -f")

if __name__ == "__main__":
    main() 