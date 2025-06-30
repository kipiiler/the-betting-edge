# Docker Pool Management System

This document describes the new Docker container pooling system that efficiently manages game server containers for the betting edge application.

## Overview

The system implements a pool-based approach for managing Docker containers:

1. **Docker Pool Manager**: Maintains a pool of idle game server containers
2. **Simulation Workers**: Acquire containers from the pool to run simulations
3. **Queue Management**: Messages are requeued when no containers are available
4. **Automatic Scaling**: The pool automatically scales based on demand

## Architecture

```
User Submit → Queue → Simulation Worker → Docker Pool Manager → Container Pool
                                                                    ↓
Results ← Database Update ← Container Release ← Game Execution ← Acquired Container
```

### Components

#### 1. DockerPoolManager (`app/service/docker/manager.py`)
- **Singleton pattern**: Ensures only one pool manager instance
- **Container pooling**: Maintains a configurable number of idle containers
- **Thread-safe operations**: Uses locks for concurrent access
- **Automatic monitoring**: Background thread maintains pool health
- **Container lifecycle**: Manages acquisition, release, and cleanup

#### 2. Enhanced SimulationWorker (`app/service/rabbitmq/simulation_worker.py`)
- **Container acquisition**: Requests containers from the pool
- **Queue management**: Requeues messages when no containers available
- **Error handling**: Proper cleanup and error reporting
- **Resource management**: Ensures containers are released after use

#### 3. API Endpoints (`app/api/routes/docker.py`)
- **Pool status**: Monitor pool health and statistics
- **Pool scaling**: Adjust pool size dynamically
- **Container monitoring**: View all running containers

## Configuration

### Settings (`app/config/setting.py`)

```python
# Docker Pool Management Settings
DOCKER_POOL_SIZE: int = 5  # Number of idle game server containers to maintain
DOCKER_POOL_MONITOR_INTERVAL: int = 30  # Seconds between pool health checks
DOCKER_CONTAINER_ACQUISITION_TIMEOUT: int = 30  # Seconds to wait for available container
DOCKER_POOL_MAX_RETRIES: int = 3  # Max retries when no containers available
```

## Usage

### Starting the System

The Docker pool manager is automatically initialized when the FastAPI application starts:

```python
# In app/main.py
from app.service.docker.startup import initialize_docker_pool, shutdown_docker_pool

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ... other initialization
    docker_pool = initialize_docker_pool()
    yield
    shutdown_docker_pool()
```

### API Endpoints

#### Get Pool Status
```bash
GET /docker/pool/status
```

Response:
```json
{
  "success": true,
  "data": {
    "pool_size": 3,
    "active_containers": 2,
    "total_containers": 5,
    "target_pool_size": 5,
    "idle_containers": 3,
    "acquired_containers": 2,
    "running_containers": 0
  }
}
```

#### Scale Pool
```bash
POST /docker/pool/scale?target_size=10
```

#### Get All Containers
```bash
GET /docker/containers
```

### Programmatic Usage

```python
from app.service.docker.manager import DockerPoolManager

# Get pool manager instance
pool_manager = DockerPoolManager()

# Acquire a container
port = pool_manager.acquire_container("worker_1")
if port:
    try:
        # Use the container
        print(f"Using container on port {port}")
        # ... run simulation
    finally:
        # Release the container
        pool_manager.release_container(port, "worker_1")

# Get pool status
status = pool_manager.get_pool_status()
print(f"Pool status: {status}")
```

## Workflow

### 1. User Submission
- User submits a simulation request
- Request is added to RabbitMQ queue

### 2. Worker Processing
- Simulation worker picks up the message
- Worker requests container from pool manager
- If no containers available, message is requeued

### 3. Container Acquisition
- Pool manager provides an idle container
- Container is marked as "acquired" and locked
- Worker starts the game on the container

### 4. Simulation Execution
- Game runs with user's bot and AI opponents
- Worker monitors game progress
- Results are collected when game completes

### 5. Container Release
- Worker cleans up the container
- Container is returned to the pool
- Container is marked as "idle" and available for reuse

## Benefits

### 1. Resource Efficiency
- **Pre-warmed containers**: No startup delay for new simulations
- **Container reuse**: Reduces resource overhead
- **Automatic scaling**: Pool adjusts based on demand

### 2. Improved Performance
- **Faster response times**: No container startup delay
- **Better throughput**: More simulations can run concurrently
- **Reduced latency**: Immediate container availability

### 3. Reliability
- **Queue management**: Messages are requeued when resources unavailable
- **Error handling**: Proper cleanup on failures
- **Health monitoring**: Automatic detection and replacement of failed containers

### 4. Scalability
- **Horizontal scaling**: Multiple workers can share the pool
- **Dynamic scaling**: Pool size can be adjusted at runtime
- **Load balancing**: Even distribution of work across containers

## Monitoring and Debugging

### Pool Status Monitoring
```python
# Get detailed pool status
status = pool_manager.get_pool_status()
print(f"Idle containers: {status['idle_containers']}")
print(f"Active containers: {status['active_containers']}")
print(f"Total containers: {status['total_containers']}")
```

### Container Health Checks
The pool manager automatically:
- Monitors container health every 30 seconds
- Removes stale or failed containers
- Maintains the target pool size
- Logs all operations for debugging

### Testing
Run the test script to verify the system:
```bash
python -m app.tests.test_docker_pool
```

## Troubleshooting

### Common Issues

1. **No containers available**
   - Check if Docker daemon is running
   - Verify container images are pulled
   - Check pool configuration settings

2. **Container acquisition timeout**
   - Increase `DOCKER_CONTAINER_ACQUISITION_TIMEOUT`
   - Check for resource constraints
   - Monitor pool size and scaling

3. **Container cleanup failures**
   - Check Docker daemon logs
   - Verify container permissions
   - Monitor disk space

### Logs
The system provides comprehensive logging:
- Pool initialization and shutdown
- Container acquisition and release
- Error conditions and recovery
- Performance metrics

## Future Enhancements

1. **Metrics and Monitoring**
   - Prometheus metrics integration
   - Grafana dashboards
   - Alerting for pool health

2. **Advanced Scaling**
   - CPU/memory-based scaling
   - Predictive scaling based on queue depth
   - Multi-zone container distribution

3. **Container Optimization**
   - Container image optimization
   - Startup time reduction
   - Resource usage optimization

4. **Fault Tolerance**
   - Container health checks
   - Automatic failover
   - Circuit breaker patterns 