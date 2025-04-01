from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "The betting edge"
    PROJECT_VERSION: str = "0.1.0"
    PROJECT_DESCRIPTION: str = "A betting edge API"

    SECRET_KEY: str
    ALGORITHM: str

    DOCKER_SOCKET: str = "/var/run/docker.sock"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

settings = Settings()
