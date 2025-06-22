# Docker Manager Service

## Overview

The Docker Manager Service implements a container pooling system for game simulations. Instead of creating containers on-demand, it maintains a pool of pre-spawned idle containers that can be quickly acquired and released by simulation workers.

## Architecture

```
User Submit → Queue → Simulation Worker → Docker Manager → Acquire Container → Run Game → Update DB → Release Container
```

### Key Components

1. **DockerManagerService** (`app/service/docker/manager.py`)
   - Manages a pool of pre-spawned Docker containers
   - Provides container acquisition and release functionality
   - Monitors container health and replenishes the pool
   - Implements timeout handling for busy containers

2. **SimulationWorkerV2** (`app/service/rabbitmq/simulation_worker_v2.py`)
   - Enhanced simulation worker that uses the Docker manager
   - Acquires containers from the pool instead of creating them
   - Requeues messages if no containers are available
   - Properly releases containers back to the pool

3. **API Endpoints** (`app/api/routes/docker.py`)
   - `/docker/pool/status` - Get pool status
   - `/docker/pool/refresh` - Force pool refresh
   - `/docker/pool/shutdown` - Shutdown manager

## Configuration

Add these settings to `app/config/setting.py`:

```python
# Docker Manager Service Configuration
CONTAINER_POOL_SIZE: int = 10
CONTAINER_TIMEOUT: int = 300  # 5 minutes
```

## How It Works

### 1. Pool Initialization
- On startup, the Docker Manager creates `CONTAINER_POOL_SIZE` containers
- Containers are created with the game engine image but don't run games yet
- All containers are connected to the game network
- Initial status: `IDLE`

### 2. Container Acquisition
- Simulation workers request containers via `acquire_container(worker_id)`
- Manager finds an idle container and marks it as `BUSY`
- Returns container info (name, port, etc.)
- If no containers available, returns `None`

### 3. Game Execution
- Worker uses the acquired container to run the game
- Container status remains `BUSY` during execution
- Game server starts in the acquired container
- Bot and user containers connect to the game server

### 4. Container Release
- After game completion, worker calls `release_container(container_name, worker_id)`
- Manager cleans up the container (stops processes, runs cleanup)
- Container status reset to `IDLE`
- Container available for next request

### 5. Health Monitoring
- Background thread checks container health every 30 seconds
- Replaces failed or stopped containers
- Handles timeout for busy containers (>5 minutes)
- Replenishes pool if less than 50% containers are idle

## Benefits

1. **Faster Response Times**: No container creation overhead
2. **Better Resource Management**: Prevents container explosion
3. **Improved Reliability**: Health monitoring and automatic recovery
4. **Scalability**: Easy to adjust pool size based on load
5. **Queue Management**: Automatic requeuing when no containers available

## Usage

### Starting the System

1. **Start the Docker Manager** (automatically initialized when first accessed)
2. **Start Simulation Workers V2**:
   ```bash
   python -m app.service.rabbitmq.start_simulation_worker_v2 0
   python -m app.service.rabbitmq.start_simulation_worker_v2 1
   ```

### API Usage

```bash
# Check pool status
curl http://localhost:8002/docker/pool/status

# Force pool refresh
curl -X POST http://localhost:8002/docker/pool/refresh

# Shutdown manager (maintenance only)
curl -X POST http://localhost:8002/docker/pool/shutdown
```

### Programmatic Usage

```python
from app.service.docker.manager import DockerManagerService

# Initialize manager
manager = DockerManagerService()

# Get pool status
status = manager.get_pool_status()
print(f"Idle containers: {status['idle_containers']}")

# Acquire container
container = manager.acquire_container("worker_1")
if container:
    print(f"Acquired: {container.container_name}")
    
    # ... run simulation ...
    
    # Release container
    manager.release_container(container.container_name, "worker_1")
```

## Monitoring

### Pool Status Response
```json
{
  "total_containers": 10,
  "idle_containers": 8,
  "busy_containers": 2,
  "starting_containers": 0,
  "error_containers": 0,
  "pool_size": 10,
  "containers": [
    {
      "name": "pool_game_server_5001",
      "port": 5001,
      "status": "idle",
      "acquired_by": null,
      "acquired_at": null
    }
  ]
}
```

### Log Messages
- `Container {name} acquired by worker {worker_id}`
- `Container {name} released back to pool`
- `No idle containers available for worker {worker_id}`
- `Container {name} timed out, releasing`

## Error Handling

1. **No Available Containers**: Message is requeued for later processing
2. **Container Failures**: Automatically detected and replaced
3. **Timeout Handling**: Busy containers are automatically released after timeout
4. **Network Issues**: Health check detects and handles connectivity problems

## Migration from Old System

The new system is backward compatible. To migrate:

1. Deploy the new code
2. Start SimulationWorkerV2 instances alongside existing workers
3. Monitor pool status via API
4. Gradually replace old workers with new ones
5. Remove old worker instances when confident

## Testing

Run the test script to verify functionality:

```bash
python app/tests/scripts/test_docker_manager.py
```

This will test:
- Pool initialization
- Container acquisition/release
- Status monitoring
- Worker creation

## Troubleshooting

### Common Issues

1. **Pool not initializing**: Check Docker daemon and image availability
2. **Containers not acquiring**: Verify pool size and check for stuck containers
3. **Health check failures**: Review container logs and network connectivity
4. **Timeout issues**: Adjust `CONTAINER_TIMEOUT` setting

### Debug Commands

```bash
# Check all containers
docker ps -a

# Check container logs
docker logs pool_game_server_5001

# Check network
docker network ls
docker network inspect husky_game_network
```

## Performance Considerations

1. **Pool Size**: Start with 10 containers, adjust based on load
2. **Timeout**: 5 minutes is usually sufficient for game simulations
3. **Health Check Interval**: 30 seconds provides good balance
4. **Memory Usage**: Each container uses ~100-200MB when idle

## Future Enhancements

1. **Dynamic Pool Sizing**: Auto-scale based on queue length
2. **Container Metrics**: CPU/memory usage monitoring
3. **Load Balancing**: Distribute load across multiple Docker hosts
4. **Container Warmup**: Pre-load common dependencies 