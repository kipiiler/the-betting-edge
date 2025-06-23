import asyncio
import base64
import datetime
import io
import uuid

from sqlmodel import Session
from app.config.setting import settings
from app.models.game import GameStatus
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.models.submission import Submission
from app.service.docker.main import DockerService
from app.service.rabbitmq.base_worker import MQBaseWorker
from sqlmodel import select

from concurrent.futures import ThreadPoolExecutor

from app.service.db.postgres import engine
from app.utils.file import check_input_stat, clone_bytes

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
            SimulationMessageType.RUN_USER.value: self._handle_run_user, # points RUN_USER enum val to _handle_run_user function
        }

        handler = handlers.get(message_type)

        if handler:
            await handler(data)
        else:
            print(f"Unknown message type: {message_type}")


    async def _handle_run_user(self, data: dict):
        """
            Handle run_user message type.
            Start simulation run on the listed users
        """
        print(f"Running simulation for job ID: {data['job_id']}")
        job_id = data['job_id']

        try:
            with Session(engine) as session:
                # update job status on DB
                job = session.exec(select(Job).where(Job.id == job_id, Job.username == data['username'])).first()
                print(f"Queried job: {job}")
                if not job:
                    print(f"Job ID {job_id} not found in the database.")
                    return

                job.status = JobStatus.RUNNING
                session.add(job)
                session.commit()
                session.refresh(job)
                print("Added job with updated status, about to commit...")

                # get all submissions based on the user on the table and print it out
                users_list = data['users_list']
                for username in users_list:
                    submission = session.exec(select(Submission).where(Submission.username == username, Submission.final == True)).first()
                    # get their package_file and player_file
                    print(f"User: {username} submission_id: {submission.id} player_file: {submission.player_file} package_file: {submission.package_file}")

                # return the result
                job.status = JobStatus.FINISHED
                job.result_data = 1 # temporary result cause /sim/status return result_data as int
                session.add(job)
                session.commit()
                session.refresh(job)

        except Exception as e:
            print(f"❌ Outer DB error: {e}")
        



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

        tarstream_clone = clone_bytes(tarstream)

        print("Decoded tarstream successfully.")

        job_id = data["job_id"]
        import traceback

        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                print(f"Queried job: {job}")
                if not job:
                    print(f"Job ID {job_id} not found in the database.")
                    return

                job.status = JobStatus.RUNNING
                session.add(job)
                print("Added job with updated status, about to commit...")

                try:
                    session.commit()
                    print("Commit succeeded")
                    session.refresh(job)
                except Exception as e:
                    print(f"❌ Commit failed: {e}")
                    traceback.print_exc()
        except Exception as e:
            print(f"❌ Outer DB error: {e}")
            traceback.print_exc()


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
            
        print(f"Checked input stat successfully: {ok}")

        docker_service.stop_and_remove_container(client_test_container_name)

        # run the simulation

        print("Starting game server...")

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

        user_container.put_archive("/app", tarstream_clone)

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
            futures = [executor.submit(docker_service.stop_and_remove_container, name) for name in containers]
            for future in futures:
                try:
                    future.result()
                except Exception as e:
                    print(f"Error tearing down: {e}")

        docker_service.release_port(port) 
        print(f"Released port {port}")
        print(f"Simulation task {data['job_id']} completed.")



        