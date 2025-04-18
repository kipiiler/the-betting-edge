import asyncio
import datetime
import io
import tarfile
from typing import Tuple
import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile, status
from sqlmodel import Session
from app.middleware.auth import require_user
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.models.user import User
from app.service.cache.redis import RedisService
from app.service.docker.main import DockerService
from app.models.game import GameStatus


from app.service.db.postgres import engine
from app.config.setting import settings
from app.service.rabbitmq.producer import MQProducer

import base64


router = APIRouter(prefix="/sim", tags=["sim"])

def create_tar_from_files(files: dict[str, UploadFile]) -> io.BytesIO:
    tarstream = io.BytesIO()
    with tarfile.open(fileobj=tarstream, mode="w") as tar:
        for arcname, upload_file in files.items():
            file_data = upload_file.file.read()
            tarinfo = tarfile.TarInfo(name=arcname)
            tarinfo.size = len(file_data)
            tar.addfile(tarinfo, io.BytesIO(file_data))
    tarstream.seek(0)
    return tarstream

def teardown_container(docker_service: DockerService, container_name: str):
    container = docker_service.client.containers.get(container_name)
    container.stop()
    container.remove(force=True)

def check_input_stat(docker_service: DockerService, container_name: str) -> Tuple[bool, str | None]:
    out = docker_service.install_python_package(container_name)
    if "error" in out.lower():
        teardown_container(docker_service, container_name)
        return (False, out)
    

    out = docker_service.malform_file_client_check(container_name)
    if "error" in out.lower():
        teardown_container(docker_service, container_name)
        return (False, out)
    return (True, None)

@router.post("/echo")
async def test_echo_worker():
    
    async def task():
        producer = MQProducer()
        await producer.send_message("echo_queue", {"message": "Hello, World!"})
        await producer.close()

    asyncio.create_task(task())
    return {"message": "Message sent to echo worker"}


@router.post("/async_run")
async def async_run_test_simulation (
    python_file: UploadFile = File(...), 
    packages_file: UploadFile = File(...),
    user: User = Depends(require_user)
):
    if python_file.filename != "player.py":
        return {"error": "Python file must be named player.py"}

    if packages_file.filename != "requirements.txt":
        return {"error": "Packages file must be named requirements.txt"}

    job_id = str(uuid.uuid4())
    with Session(engine) as session:
        job = Job(
            id=job_id,
            username=user.username,
            status=JobStatus.PENDING,
        )
        session.add(job)
        session.commit()
        session.refresh(job)

    tarstream = create_tar_from_files({
        "player.py": python_file,
        "requirements.txt": packages_file,
    })

    # tar_bytes = tarstream.getvalue()
    # tar_encoded = base64.b64encode(tar_bytes).decode("utf-8")


    async def encode_and_send(tarstream: io.BytesIO):
        
        tar_bytes = tarstream.getvalue()
        tar_encoded = base64.b64encode(tar_bytes).decode("utf-8")

        producer = MQProducer()
        await producer.send_message("simulation_queue", {
            "job_id": job_id,
            "python_file": python_file.filename,
            "packages_file": packages_file.filename,
            "tarstream": tar_encoded,
            "username": user.username,
            "type": SimulationMessageType.RUN.value,
        })
        await producer.close()

    asyncio.create_task(encode_and_send(tarstream))


    # message_data = {
    #     "job_id": job_id,
    #     "python_file": python_file.filename,
    #     "packages_file": packages_file.filename,
    #     "tarstream": tar_encoded,
    #     "username": user.username,
    #     'type': SimulationMessageType.RUN.value,
    # }

    # producer = MQProducer()
    # await producer.send_message("simulation_queue", message_data)
    # await producer.close()

    return {
        "message": "Files uploaded and simulation started",
        "job_id": job_id,
        "status_code": status.HTTP_200_OK,
        "status": "Pending",
    }




@router.post("/run")
async def run_test_simulation(
    python_file: UploadFile = File(...), 
    packages_file: UploadFile = File(...),
    user: User = Depends(require_user)
):
    if python_file.filename != "player.py":
        return {"error": "Python file must be named player.py"}

    if packages_file.filename != "requirements.txt":
        return {"error": "Packages file must be named requirements.txt"}

    docker_service = DockerService()
    current_time = datetime.datetime.now()
    client_test_container_name = f"client_test_{current_time.strftime('%Y%m%d%H%M%S')}"

    container = docker_service.client.containers.run(
        image=settings.RUNNER_IMAGE,
        name=client_test_container_name,
        detach=True,
    )

    tarstream = create_tar_from_files({
        "player.py": python_file,
        "requirements.txt": packages_file,
    })

    container.put_archive("/app", tarstream)

    ok, err = check_input_stat(docker_service, client_test_container_name)

    if not ok:
        return {"status_code": status.HTTP_400_BAD_REQUEST, "error": err}
    
    teardown_container(docker_service, client_test_container_name)
    
    port = docker_service.generate_random_port()

    game_container_name = f"game_test_{port}"

    docker_service.start_game_server(port, sim=True)

    gamer_server_name = docker_service.get_game_server_container_name(port)

    username = user.username

    containers = []
    for i in range(settings.BOT_NUMBER_PER_GAME_SIMULATION):
        containers.append(f"client_container_{port}_{username}_bot{i}")
        docker_service.start_client_container(gamer_server_name, port, f"{username}_bot{i}", sim=True)

    user_bot_container_name = f"client_container_{port}_{username}"

    user_container = docker_service.client.containers.run(
        image=settings.RUNNER_IMAGE,
        detach=True,
        name=user_bot_container_name,
    )

    user_container.put_archive("/app", tarstream)

    docker_service.connect_container_to_network(
        settings.GAME_NETWORK_NAME, user_bot_container_name
    )

    exec_command = f"python main.py -H={gamer_server_name} --port={port} -s True"

    user_container.exec_run(exec_command, detach=True)

    redis_service = RedisService()
    redis_service.put(port, [gamer_server_name, user_bot_container_name] + containers, expire=3600)

    return {"message": "Files uploaded and simulation started", "container_name": game_container_name, "status_code": status.HTTP_200_OK}