import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import api_router
from app.config.setting import settings
from app.service.db.postgres import create_db_and_tables
from app.service.rabbitmq.echo_worker import EchoWorker
from app.service.rabbitmq.simulation_worker import SimulationWorker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code to run on startup
    
    # create tables
    create_db_and_tables()
    
    # create echo worker
    # tasks = []
    # try:
    #     # for i in range(3):
    #     #     echo_worker = EchoWorker(name=f"echo_worker_{i}")
    #     #     tasks.append(asyncio.create_task(echo_worker.consume()))

    #     # for i in range(3):
    #     #     simulation_worker = SimulationWorker(name=f"simulation_worker_{i}")
    #     #     tasks.append(asyncio.create_task(simulation_worker.consume()))
    # # except Exception as e:
    # #     print("FAILED to start echo workers:", e)

    # app.state.tasks = tasks
    print("Starting workers...")

    yield
    # Code to run on shutdown

    # cancel all tasks
    # print("Shutting down workers...")
    # for task in tasks:
    #     task.cancel()
    # await asyncio.gather(*tasks, return_exceptions=True)
    print("Workers shut down.")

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
