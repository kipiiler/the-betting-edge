# 🧪 Docker Pool Management Testing Guide

This guide shows you how to test the new Docker pool management system in various ways.

## 🚀 Quick Start Testing

### 1. **Automated Test Suite**
```bash
# Run the comprehensive automated tests
python -m app.tests.test_docker_pool
```

### 2. **Manual Test Script**
```bash
# Run the manual test script (requires app to be running)
python test_manual_pool.py
```

### 3. **API Endpoint Testing**
```bash
# Check pool status
curl -X GET "http://localhost:8002/docker/pool/status" | jq

# Get all containers
curl -X GET "http://localhost:8002/docker/containers" | jq

# Scale pool
curl -X POST "http://localhost:8002/docker/pool/scale?target_size=8" | jq
```

## 🔍 **What to Look For**

### ✅ **Successful Test Indicators**

1. **Pool Initialization**
   - Pool size matches `DOCKER_POOL_SIZE` (default: 5)
   - All containers show as "idle"
   - No active containers initially

2. **Container Acquisition**
   - Pool size decreases when containers are acquired
   - Active containers count increases
   - No timeout errors

3. **Container Release**
   - Pool size increases when containers are released
   - Active containers count decreases
   - Containers return to "idle" state

4. **Concurrent Operations**
   - Multiple workers can acquire containers simultaneously
   - No resource conflicts
   - All containers are properly released

### ❌ **Failure Indicators**

1. **Container Acquisition Failures**
   - Timeout errors
   - Pool size doesn't decrease
   - Docker daemon issues

2. **Container Release Failures**
   - Containers not returning to pool
   - Active containers count not decreasing
   - Cleanup errors

3. **Resource Leaks**
   - Growing number of containers over time
   - Port conflicts
   - Memory/CPU usage spikes

## 🛠️ **Testing Scenarios**

### **Scenario 1: Basic Pool Functionality**
```bash
# 1. Start the application
docker-compose up -d

# 2. Check initial pool status
curl -X GET "http://localhost:8002/docker/pool/status"

# 3. Run automated tests
python -m app.tests.test_docker_pool

# Expected: All tests pass, pool maintains target size
```

### **Scenario 2: High Load Testing**
```bash
# 1. Run concurrent test
python test_manual_pool.py

# 2. Monitor pool during test
watch -n 1 'curl -s "http://localhost:8002/docker/pool/status" | jq'

# 3. Check Docker containers
docker ps | grep game_server

# Expected: Pool handles concurrent requests, containers are reused
```

### **Scenario 3: Pool Scaling**
```bash
# 1. Scale pool up
curl -X POST "http://localhost:8002/docker/pool/scale?target_size=10"

# 2. Wait for scaling
sleep 35

# 3. Check new pool size
curl -X GET "http://localhost:8002/docker/pool/status"

# Expected: Pool size increases to target
```

### **Scenario 4: Error Recovery**
```bash
# 1. Stop some containers manually
docker stop game_server_5744

# 2. Wait for monitoring cycle
sleep 35

# 3. Check if pool recovers
curl -X GET "http://localhost:8002/docker/pool/status"

# Expected: Pool detects missing containers and replaces them
```

## 📊 **Monitoring Commands**

### **Real-time Pool Status**
```bash
# Watch pool status in real-time
watch -n 2 'curl -s "http://localhost:8002/docker/pool/status" | jq ".data"'
```

### **Docker Container Monitoring**
```bash
# Monitor all game server containers
watch -n 2 'docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep game_server'

# Check container logs
docker logs game_server_5744
```

### **System Resource Monitoring**
```bash
# Monitor Docker resource usage
docker stats --no-stream

# Check disk space
df -h
```

## 🔧 **Troubleshooting**

### **Common Issues and Solutions**

#### **1. Pool Not Initializing**
```bash
# Check Docker daemon
docker info

# Check application logs
docker-compose logs server

# Verify images are pulled
docker images | grep huskyholdem
```

#### **2. Container Acquisition Timeouts**
```bash
# Check pool configuration
grep DOCKER_POOL_SIZE app/config/setting.py

# Increase timeout temporarily
export DOCKER_CONTAINER_ACQUISITION_TIMEOUT=60

# Check resource constraints
docker system df
```

#### **3. Container Cleanup Failures**
```bash
# Check for stuck containers
docker ps -a | grep game_server

# Force remove containers
docker rm -f $(docker ps -aq --filter "name=game_server")

# Check Docker daemon logs
journalctl -u docker.service -f
```

#### **4. Port Conflicts**
```bash
# Check port usage
netstat -tulpn | grep :5000

# Check port range configuration
grep GAME_ENGINE_PORT app/config/setting.py
```

## 📈 **Performance Testing**

### **Load Testing Script**
```python
import time
import threading
import requests
from concurrent.futures import ThreadPoolExecutor

def load_test_worker(worker_id):
    """Simulate a worker under load."""
    try:
        # Simulate container acquisition
        response = requests.get("http://localhost:8002/docker/pool/status")
        if response.status_code == 200:
            print(f"Worker {worker_id}: Pool status OK")
        time.sleep(1)
    except Exception as e:
        print(f"Worker {worker_id}: Error - {e}")

# Run load test
with ThreadPoolExecutor(max_workers=20) as executor:
    futures = [executor.submit(load_test_worker, i) for i in range(20)]
    for future in futures:
        future.result()
```

### **Benchmarking**
```bash
# Test API response times
time curl -X GET "http://localhost:8002/docker/pool/status"

# Test concurrent requests
ab -n 100 -c 10 http://localhost:8002/docker/pool/status
```

## 🎯 **Test Checklist**

- [ ] Pool initializes with correct size
- [ ] Containers can be acquired successfully
- [ ] Containers are released back to pool
- [ ] Concurrent operations work correctly
- [ ] Pool maintains target size under load
- [ ] Failed containers are replaced automatically
- [ ] API endpoints respond correctly
- [ ] No resource leaks occur
- [ ] Error handling works properly
- [ ] Monitoring provides accurate status

## 📝 **Test Results Template**

```markdown
## Test Results - [Date]

### Environment
- Docker version: [version]
- Pool size: [size]
- Test duration: [duration]

### Test Results
- [ ] Automated tests: PASS/FAIL
- [ ] Manual tests: PASS/FAIL
- [ ] API tests: PASS/FAIL
- [ ] Load tests: PASS/FAIL

### Issues Found
- [List any issues]

### Performance Metrics
- Average response time: [time]
- Max concurrent containers: [number]
- Resource usage: [metrics]

### Recommendations
- [Any recommendations]
```

## 🚨 **Emergency Procedures**

### **Reset Pool**
```bash
# Stop all containers
docker stop $(docker ps -q --filter "name=game_server")

# Remove all containers
docker rm $(docker ps -aq --filter "name=game_server")

# Restart application
docker-compose restart server
```

### **Clean Slate**
```bash
# Complete reset
docker-compose down
docker system prune -f
docker-compose up -d
```

---

**Happy Testing! 🎉**

For more information, see the [Docker Pool README](DOCKER_POOL_README.md). 