from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import api_router
from app.config.setting import settings

def get_application() -> FastAPI:
    application = FastAPI(title=settings.PROJECT_NAME, version=settings.PROJECT_VERSION, description=settings.PROJECT_DESCRIPTION)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"], #TODO: change this to use the settings.ALLOWED_HOSTS
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router, prefix="")
    return application

app = get_application()
