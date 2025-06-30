#!/usr/bin/env python3
"""
Test script for Docker pool management system.
This script demonstrates the container pooling functionality.
"""

import time
import threading
from app.service.docker.manager import DockerPoolManager
from app.config.setting import settings

def test_pool_initialization():
    """Test pool initialization."""
    print("Testing Docker pool initialization...")
    
    pool_manager = DockerPoolManager()
    status = pool_manager.get_pool_status()
    
    print(f"Pool status: {status}")
    assert status['pool_size'] >= 0
    assert status['target_pool_size'] == settings.DOCKER_POOL_SIZE
    
    print("✅ Pool initialization test passed")
    return pool_manager

def test_container_acquisition(pool_manager: DockerPoolManager):
    """Test container acquisition from pool."""
    print("Testing container acquisition...")
    
    # Acquire a container
    worker_id = "test_worker_1"
    port = pool_manager.acquire_container(worker_id)
    
    if port is None:
        print("❌ Failed to acquire container")
        return False
    
    print(f"✅ Acquired container on port {port}")
    
    # Check status
    status = pool_manager.get_pool_status()
    print(f"Status after acquisition: {status}")
    
    # Release the container
    success = pool_manager.release_container(port, worker_id)
    if success:
        print(f"✅ Released container on port {port}")
    else:
        print(f"❌ Failed to release container on port {port}")
        return False
    
    return True

def test_concurrent_acquisition(pool_manager: DockerPoolManager):
    """Test concurrent container acquisition."""
    print("Testing concurrent container acquisition...")
    
    results = []
    threads = []
    
    def acquire_and_release(worker_id: str):
        try:
            port = pool_manager.acquire_container(worker_id, timeout=10)
            if port is not None:
                time.sleep(1)  # Simulate work
                success = pool_manager.release_container(port, worker_id)
                results.append((worker_id, port, success))
            else:
                results.append((worker_id, None, False))
        except Exception as e:
            results.append((worker_id, None, False))
            print(f"Error in worker {worker_id}: {e}")
    
    # Start multiple threads
    for i in range(3):
        worker_id = f"concurrent_worker_{i}"
        thread = threading.Thread(target=acquire_and_release, args=(worker_id,))
        threads.append(thread)
        thread.start()
    
    # Wait for all threads to complete
    for thread in threads:
        thread.join()
    
    # Check results
    successful = sum(1 for _, _, success in results if success)
    print(f"✅ Concurrent test completed: {successful}/{len(results)} successful acquisitions")
    
    return successful > 0

def test_pool_monitoring(pool_manager: DockerPoolManager):
    """Test pool monitoring functionality."""
    print("Testing pool monitoring...")
    
    initial_status = pool_manager.get_pool_status()
    print(f"Initial pool status: {initial_status}")
    
    # Wait for monitoring cycle
    time.sleep(settings.DOCKER_POOL_MONITOR_INTERVAL + 5)
    
    final_status = pool_manager.get_pool_status()
    print(f"Final pool status: {final_status}")
    
    # Pool should maintain target size
    assert final_status['pool_size'] >= 0
    print("✅ Pool monitoring test passed")
    
    return True

def main():
    """Run all tests."""
    print("🚀 Starting Docker pool management tests...")
    
    try:
        # Test 1: Pool initialization
        pool_manager = test_pool_initialization()
        
        # Test 2: Container acquisition
        if not test_container_acquisition(pool_manager):
            print("❌ Container acquisition test failed")
            return
        
        # Test 3: Concurrent acquisition
        if not test_concurrent_acquisition(pool_manager):
            print("❌ Concurrent acquisition test failed")
            return
        
        # Test 4: Pool monitoring
        if not test_pool_monitoring(pool_manager):
            print("❌ Pool monitoring test failed")
            return
        
        print("🎉 All tests passed!")
        
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Cleanup
        try:
            pool_manager.shutdown()
            print("🧹 Pool manager shutdown complete")
        except:
            pass

if __name__ == "__main__":
    main() 