from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "The betting edge"
    PROJECT_VERSION: str = "0.1.0"
    PROJECT_DESCRIPTION: str = "A betting edge API"
    DOCKER_SOCKET: str = "/var/run/docker.sock"

    GAME_ENGINE_IMAGE: str = "kipiiler75/huskyholdem-gengine:latest"
    RUNNER_IMAGE: str = "kipiiler75/huskyholdem-runner:latest"

    GAME_ENGINE_PORT_START: int = 5000
    GAME_ENGINE_PORT_END: int = 7000

    GAME_NETWORK_NAME: str = "husky_game_network"

    BOT_NUMBER_PER_GAME_SIMULATION: int = 5

    RABBITMQ_URL    : str = "amqp://guest:guest@rabbit-mq:5672/"
    WORKER_RETRY_COUNT: int = 3
    WORKER_RETRY_DELAY: int = 5  # seconds

    GAME_RUN_TIMEOUT: int = 180  # seconds

    MAX_JOB_RUNNING_PER_USER: int = 2

    # Docker Manager Service Configuration
    CONTAINER_POOL_SIZE: int = 5
    CONTAINER_TIMEOUT: int = 300  # 5 minutes

settings = Settings()