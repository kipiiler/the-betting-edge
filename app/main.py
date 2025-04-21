import asyncio
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import api_router
from app.config.setting import settings
from app.service.db.postgres import create_db_and_tables

from dotenv import load_dotenv


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    print("Database created")

    # supabase 
    load_dotenv()
    SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET")
    SUPABASE_URL = os.getenv("SUPABASE_URL")
    SUPABASE_KEY = os.getenv("SUPABASE_KEY")
    print("Supabase bucket: ", SUPABASE_BUCKET)
    print("Supabase url: ", SUPABASE_URL)
    print("Supabase key: ", SUPABASE_KEY)
    yield

def get_application() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME, 
        version=settings.PROJECT_VERSION,
        description=settings.PROJECT_DESCRIPTION,
        lifespan=lifespan,
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"], #TODO: change this to use the settings.ALLOWED_HOSTS
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix="")
    return app

app = get_application()
