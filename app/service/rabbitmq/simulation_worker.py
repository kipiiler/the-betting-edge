import asyncio
import base64
import datetime
import io


import time
from typing import Tuple
import uuid

from sqlmodel import Session
from app.config.setting import settings
from app.models.game import GameStatus
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.service.docker.main import DockerService
from app.service.rabbitmq.base_worker import MQBaseWorker
from sqlmodel import select

from concurrent.futures import ThreadPoolExecutor

from app.service.db.postgres import engine

def extract_file_from_tar(tar_file: io.BytesIO, file_name: str) -> bytes:
    """
    Extract a specific file from a tar archive.
    :param tar_file: A BytesIO object containing the tar archive.
    :param file_name: The name of the file to extract.
    :return: The contents of the extracted file as bytes.
    """
    import tarfile
    with tarfile.open(fileobj=tar_file, mode='r') as tar:
        member = tar.getmember(file_name)
        file_obj = tar.extractfile(member)
        return file_obj.read() if file_obj else None

def teardown_container(docker_service: DockerService, container_name: str):
    try:
        container = docker_service.client.containers.get(container_name)
        container.stop(timeout=2)
        container.remove(force=True)
        print(f"Torn down {container_name}")
    except Exception as e:
        print(f"Failed to teardown {container_name}: {e}")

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

class SimulationWorker(MQBaseWorker):
    """
    Simulation worker for handling simulation tasks.
    """

    def __init__(self, name):
        super().__init__("simulation_queue", name)

    async def process_message(self, data: dict):
        """
        Process the incoming message.
        This method should be implemented by subclasses.
        """
        print(f"Processing simulation task: {data['job_id']} from {self.name}")

        message_type = data['type']

        print(f"Message type: {message_type}")

        handlers = {
            SimulationMessageType.RUN.value: self._handle_run,
        }

        handler = handlers.get(message_type)

        if handler:
            await handler(data)
        else:
            print(f"Unknown message type: {message_type}")



    async def _handle_run(self, data: dict):
        """
        Handle the run message type.
        """
        print(f"Running simulation for job ID: {data['job_id']}")

        # with Session

        # Example of extracting a file from a tar archive
        tar_encoded = data["tarstream"]
        tar_bytes = base64.b64decode(tar_encoded)
        tarstream = io.BytesIO(tar_bytes)

        job_id = data["job_id"]
        with Session(engine) as session:
            # Check if the job ID exists in the database
            job = session.exec(select(Job).where(Job.id == job_id)).first()
            if not job:
                print(f"Job ID {job_id} not found in the database.")
                return
            
            # update to running status
            job.status = JobStatus.RUNNING
            
            session.add(job)
            session.commit()
            session.refresh(job)

        docker_service = DockerService()
        current_time = datetime.datetime.now()
        random_number = uuid.uuid4() # Generate a random number
        client_test_container_name = f"client_test_{random_number}_{current_time.strftime('%Y%m%d%H%M%S')}"

        container = docker_service.client.containers.run(
            image=settings.RUNNER_IMAGE,
            name=client_test_container_name,
            detach=True,
        )

        container.put_archive("/app", tarstream)

        ok, err = check_input_stat(docker_service, client_test_container_name)

        if not ok:
            with Session(engine) as session:
                # update to failed status
                job.status = JobStatus.FAILED
                job.error_message = str(err)
                session.add(job)
                session.commit()
                session.refresh(job)
                return

        teardown_container(docker_service, client_test_container_name)

        # run the simulation

        port = docker_service.generate_random_port()

        docker_service.start_game_server(port, sim=True)

        game_server_name=docker_service.get_game_server_container_name(port)

        username = data["username"]


        containers = []
        for i in range(settings.BOT_NUMBER_PER_GAME_SIMULATION):
            containers.append(f"client_container_{port}_{username}_bot{i}")
            docker_service.start_client_container(game_server_name, port, f"{username}_bot{i}", sim=True)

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

        # install the packages
        out = docker_service.install_python_package(user_bot_container_name)
        if "error" in out.lower():
            with Session(engine) as session:
                # update to failed status
                job.status = JobStatus.FAILED
                job.error_message = str(out)
                session.add(job)
                session.commit()
                session.refresh(job)
                return

        # excute the player bot
        exec_command = f"python main.py -H={game_server_name} --port={port} -s True"
        user_container.exec_run(exec_command, detach=True)

        start_time = datetime.datetime.now()
        end_time = start_time + datetime.timedelta(seconds=settings.GAME_RUN_TIMEOUT)

        game_completed = False
        error = False

        print("Running simulation...")
        while datetime.datetime.now() < end_time:
            try:
                print("Checking game container status...")
                stat = docker_service.check_game_container_status(port, sim=True)
                if stat == GameStatus.COMPLETED:
                    score = docker_service.get_client_score(user_bot_container_name)
                    with Session(engine) as session:
                        # update to completed status
                        print("Game completed successfully.")
                        job.status = JobStatus.FINISHED
                        job.result_data = score
                        session.add(job)
                        session.commit()
                        session.refresh(job)
                    game_completed = True
                    break
                await asyncio.sleep(1) 
            except Exception as e:
                with Session(engine) as session:
                    # update to failed status
                    print(f"Error during game execution: {e}")
                    job.status = JobStatus.FAILED
                    job.error_message = str(e)
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                error = True
                break
            await asyncio.sleep(1) 

        if not game_completed and error:
            with Session(engine) as session:
                # update to timeout status
                print("Game run timed out.")
                job.status = JobStatus.FAILED
                job.error_message = "Game run timed out."
                session.add(job)
                session.commit()
                session.refresh(job)

        # teardown all containers
        containers.append(user_bot_container_name)
        containers.append(game_server_name)
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(teardown_container, docker_service, name) for name in containers]
            for future in futures:
                try:
                    future.result()
                except Exception as e:
                    print(f"Error tearing down: {e}")

        docker_service.release_port(port) 
        print(f"Released port {port}")
        print(f"Simulation task {data['job_id']} completed.")



        