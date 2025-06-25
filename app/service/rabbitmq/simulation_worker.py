import asyncio
import base64
import datetime
import io
import json
import uuid
import logging
import traceback
import os

from sqlmodel import Session
from app.config.setting import settings
from app.models.game import GameStatus
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.models.submission import Submission
from app.service.docker.main import DockerService
from app.service.rabbitmq.base_worker import MQBaseWorker
from app.service.db.supabase import SupabaseBucketService
from sqlmodel import select
from dotenv import load_dotenv

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

from app.service.db.postgres import engine
from app.utils.file import check_input_stat, clone_bytes, create_tar_from_files

# Get supabase bucket
load_dotenv()
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET")
bucket_service = SupabaseBucketService(SUPABASE_BUCKET)  # Your Supabase bucket name

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SimulationWorker(MQBaseWorker):
    """
    Simulation worker for handling simulation tasks.
    """

    def __init__(self, name):
        super().__init__("simulation_queue", name)
        self.docker_service = DockerService()

    async def process_message(self, data: dict):
        """
        Process the incoming message.
        This method should be implemented by subclasses.
        """
        logger.info(f"Processing simulation task: {data['job_id']} from {self.name}")

        message_type = data['type']

        logger.info(f"Message type: {message_type}")

        handlers = {
            SimulationMessageType.RUN.value: self._handle_run,
            SimulationMessageType.RUN_USER.value: self._handle_run_user, # points RUN_USER enum val to _handle_run_user function
        }

        handler = handlers.get(message_type)

        if handler:
            await handler(data)
        else:
            logger.error(f"Unknown message type: {message_type}")

    async def _safe_exec_run(self, container, command, timeout_seconds=30):
        """Execute command in container with timeout protection."""
        try:
            logger.info(f"Executing command in container {container.name}: {command}")
            
            # Use asyncio.wait_for to add timeout
            loop = asyncio.get_event_loop()
            future = loop.run_in_executor(None, lambda: container.exec_run(command))
            
            try:
                exit_code, output = await asyncio.wait_for(future, timeout=timeout_seconds)
                output_text = output.decode("utf-8") if output else ""
                logger.info(f"Command completed with exit code {exit_code}: {output_text[:200]}...")
                return exit_code, output_text
            except asyncio.TimeoutError:
                logger.error(f"Command timed out after {timeout_seconds} seconds: {command}")
                return -1, f"Command timed out after {timeout_seconds} seconds"
                
        except Exception as e:
            logger.error(f"Command execution failed: {e}")
            return -1, str(e)

    def _check_container_health(self, container_name: str) -> bool:
        """Check if container is running and healthy."""
        try:
            container = self.docker_service._get_container(container_name)
            if not container:
                logger.error(f"Container {container_name} not found")
                return False
            
            container.reload()  # Refresh container state
            status = container.status
            logger.info(f"Container {container_name} status: {status}")
            
            if status != "running":
                # Get container logs for debugging
                try:
                    logs = container.logs(tail=50).decode("utf-8")
                    logger.error(f"Container {container_name} logs: {logs}")
                except Exception as e:
                    logger.error(f"Failed to get logs for {container_name}: {e}")
                return False
            
            return True
        except Exception as e:
            logger.error(f"Health check failed for {container_name}: {e}")
            return False
        
    async def _handle_run_user(self, data: dict):
        """
            Handle run_user message type.
            Start simulation run on the listed users
        """
        # [TODO Overall] Check all exceptions ??
        # [TODO Overall] Test each part of the code/logic & make sure the code works

        print(f"Running simulation for job ID: {data['job_id']}")
        job_id = data['job_id']
        users_list = data['users_list']

        # Update the job db status to running --------------------------
        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                logger.info(f"Queried job: {job}")
                if not job:
                    logger.error(f"Job ID {job_id} not found in the database.")
                    return

                job.status = JobStatus.RUNNING
                session.add(job)
                logger.info("Added job with updated status, about to commit...")

                try:
                    session.commit()
                    logger.info("Commit succeeded")
                    session.refresh(job)
                except Exception as e:
                    logger.error(f"❌ Commit failed: {e}")
                    traceback.print_exc()
        except Exception as e:
            logger.error(f"❌ Outer DB error: {e}")
            traceback.print_exc()


        # Download final submission files from list of users -----------------------------------
        # [TODO] If file not found stop or cont for other users? (for now the code is set to stop)
        users_file = {} # store users -> tarstream
        try:
            with Session(engine) as session:
                for username in users_list:
                    #  Get file path (Assume that there is only one final submission allowed)
                    python_file_path = session.exec(select(Submission.player_file).
                        where(Submission.username == username, Submission.final == True)).first()
                    packages_file_path = session.exec(select(Submission.package_file).
                        where(Submission.username == username, Submission.final == True)).first()
                    
                    # file path check
                    if not python_file_path or not packages_file_path:
                        raise Exception(f"Missing file path(s) for user {username}")

                    # Download from supabase and store it to the map
                    try:
                        python_file_bytes = bucket_service.download_file(python_file_path)
                        packages_file_bytes = bucket_service.download_file(packages_file_path)
                    except Exception as e:
                        raise Exception(f"Download failed for user {username}: {e}") from e


                    tarstream = create_tar_from_files(
                        {"player.py": python_file_bytes, "requirements.txt": packages_file_bytes}
                    )

                    users_file[username] = tarstream 
        except Exception as e:
            logger.error(f"Downloading file failed for user {username}: {e}")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = f"Downloading file failed for user {username}: {str(e)}"
                session.add(job)
                session.commit()
                session.refresh(job)
            return


        # Test container setup with timeout protection for each user ------------------------------
        for username in users_list:
            current_time = datetime.datetime.now()
            random_number = uuid.uuid4()
            client_test_container_name = f"client_{username}_test_{random_number}_{current_time.strftime('%Y%m%d%H%M%S')}"

            logger.info(f"Creating test container: {client_test_container_name}")
            
            try:
                container = self.docker_service.client.containers.run(
                    image=settings.RUNNER_IMAGE,
                    name=client_test_container_name,
                    detach=True,
                )
                
                # Wait a moment for container to start
                await asyncio.sleep(3)
                
                if not self._check_container_health(client_test_container_name):
                    raise Exception("Test container failed to start properly")

                # Get tarstream from users_file
                tarstream = users_file.get(username)
                container.put_archive("/app", tarstream)

                # Use timeout protection for check_input_stat
                logger.info("Running input validation checks...")
                
                # Check package installation with timeout
                out = self.docker_service.install_python_package(client_test_container_name)
                if "error" in out.lower():
                    raise Exception(f"Package installation failed for user {username}: {out}")
                
                logger.info("Package installation successful")
                
                # Check malform file with timeout
                out = self.docker_service.malform_file_client_check(client_test_container_name)
                if "error" in out.lower():
                    raise Exception(f"File validation failed for user {username}: {out}")
                    
                logger.info("File validation successful")

            except Exception as e:
                logger.error(f"Test container setup failed for user {username}: {e}")
                with Session(engine) as session:
                    job.status = JobStatus.FAILED
                    job.error_message = f"Test container setup failed for user {username}: {str(e)}"
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                return
            finally:
                self.docker_service.stop_and_remove_container(client_test_container_name)
            
        
        # Start game server ------------------------------------------------------------
        logger.info("Starting game server...")
        port = self.docker_service.generate_random_port()
        logger.info(f"Using port: {port}")

        try:
            success = self.docker_service.start_game_server(port, sim=True)
            if not success:
                raise Exception("Failed to start game server")
            
            # Wait for game server to start
            await asyncio.sleep(5)
            
            game_server_name = self.docker_service.get_game_server_container_name(port)
            if not self._check_container_health(game_server_name):
                raise Exception("Game server container is not healthy")
                
        except Exception as e:
            logger.error(f"Game server setup failed: {e}")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = f"Game server setup failed: {str(e)}"
                session.add(job)
                session.commit()
                session.refresh(job)
            return
        
        containers = []
        # Create container for each user -------------------------------------------------------------
        # [TODO] Just for loop all the users to create the container???
        # [TODO] Is this even the right way to do it
        # [TODO] Also if less than 6 users, add bot or no to make it 6 in total? (for now the code doesn't add bot)
        for username in users_list:
            user_bot_container_name = f"client_container_{port}_{username}"
            logger.info(f"Starting user container: {user_bot_container_name}")
            # Store the container name
            containers.append(user_bot_container_name)

            try:
                user_container = self.docker_service.client.containers.run(
                    image=settings.RUNNER_IMAGE,
                    detach=True,
                    name=user_bot_container_name,
                )
                
                await asyncio.sleep(2)
                
                if not self._check_container_health(user_bot_container_name):
                    raise Exception("User container failed to start properly")

                # Get users file
                tarstream_clone = clone_bytes(users_file[username])
                user_container.put_archive("/app", tarstream_clone)

                self.docker_service.connect_container_to_network(
                    settings.GAME_NETWORK_NAME, user_bot_container_name
                )

                # Install packages with timeout protection
                logger.info("Installing Python packages...")
                out = self.docker_service.install_python_package(user_bot_container_name)
                if "error" in out.lower():
                    raise Exception(f"Package installation failed: {out}")
                    
                logger.info("Package installation successful")

                # Execute the player bot
                exec_command = f"python main.py --host={game_server_name} --port={port} -s True"
                logger.info(f"Executing user bot: {exec_command}")
                
                # Use timeout protection for user bot execution
                exit_code, output = await self._safe_exec_run(user_container, exec_command, timeout_seconds=60)
                if exit_code != 0:
                    logger.error(f"User bot execution failed: {output}")

            except Exception as e:
                logger.error(f"User container setup failed: {e}")
                with Session(engine) as session:
                    job.status = JobStatus.FAILED
                    job.error_message = f"User container setup failed: {str(e)}"
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                return

        # Monitor game progress -------------------------------------------------------------
        # [TODO] Double check everything (haven't read the code in detail)
        users_result = {} # store user -> score

        start_time = datetime.datetime.now()
        end_time = start_time + datetime.timedelta(seconds=settings.GAME_RUN_TIMEOUT)
        game_completed = False
        error = False

        logger.info("Running simulation...")
        check_count = 0
        
        while datetime.datetime.now() < end_time:
            try:
                check_count += 1
                logger.info(f"Checking game container status (attempt {check_count})...")
                
                # Check if all containers are still healthy
                if not self._check_container_health(game_server_name):
                    raise Exception("Game server container died")
                    
                stat = self.docker_service.check_game_container_status(port, sim=True)
                logger.info(f"Game status: {stat}")
                
                if stat == GameStatus.COMPLETED:
                    # Get result of all the users
                    for user_bot_container_name in containers:
                        score = self.docker_service.get_client_score(user_bot_container_name)
                        
                        # get the username
                        parts = user_bot_container_name.split('_')
                        username = parts[-1]
                        
                        # Store user's score
                        users_result[username] = score

                    with Session(engine) as session:
                        logger.info("Game completed successfully.")
                        job.status = JobStatus.FINISHED
                        # Store result_data in user -> result mapping format
                        # [TODO] Check if the json result format is as expected
                        job.result_data = json.dumps(users_result)
                        session.add(job)
                        session.commit()
                        session.refresh(job)
                    game_completed = True
                    break
                elif stat == GameStatus.NON_EXISTENT:
                    raise Exception("Game server status check failed")
                    
                await asyncio.sleep(5)  # Check every 5 seconds instead of 1
                
            except Exception as e:
                logger.error(f"Error during game execution: {e}")
                with Session(engine) as session:
                    job.status = JobStatus.FAILED
                    job.error_message = str(e)
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                error = True
                break

        if not game_completed and not error:
            logger.error("Game run timed out.")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = "Game run timed out."
                session.add(job)
                session.commit()
                session.refresh(job)
        
        # Teardown -----------------------------------------------------
        # [TODO] Haven't read the code yet, I need to check if there is anything I should change
        containers.append(game_server_name)
        
        logger.info("Cleaning up containers...")
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(self.docker_service.stop_and_remove_container, name) for name in containers]
            for future in futures:
                try:
                    future.result(timeout=30)  # 30 second timeout for cleanup
                except FutureTimeoutError:
                    logger.error("Container cleanup timed out")
                except Exception as e:
                    logger.error(f"Error tearing down: {e}")

        self.docker_service.release_port(port) 
        logger.info(f"Released port {port}")
        logger.info(f"Simulation task {data['job_id']} completed.")

        



    async def _handle_run(self, data: dict):
        """
        Handle the run message type.
        """
        logger.info(f"Running simulation for job ID: {data['job_id']}")

        # Extract and decode tarstream
        tar_encoded = data["tarstream"]
        tar_bytes = base64.b64decode(tar_encoded)
        tarstream = io.BytesIO(tar_bytes)
        tarstream_clone = clone_bytes(tarstream)

        logger.info("Decoded tarstream successfully.")

        job_id = data["job_id"]

        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                logger.info(f"Queried job: {job}")
                if not job:
                    logger.error(f"Job ID {job_id} not found in the database.")
                    return

                job.status = JobStatus.RUNNING
                session.add(job)
                logger.info("Added job with updated status, about to commit...")

                try:
                    session.commit()
                    logger.info("Commit succeeded")
                    session.refresh(job)
                except Exception as e:
                    logger.error(f"❌ Commit failed: {e}")
                    traceback.print_exc()
        except Exception as e:
            logger.error(f"❌ Outer DB error: {e}")
            traceback.print_exc()

        # Test container setup with timeout protection
        current_time = datetime.datetime.now()
        random_number = uuid.uuid4()
        client_test_container_name = f"client_test_{random_number}_{current_time.strftime('%Y%m%d%H%M%S')}"

        logger.info(f"Creating test container: {client_test_container_name}")
        
        try:
            container = self.docker_service.client.containers.run(
                image=settings.RUNNER_IMAGE,
                name=client_test_container_name,
                detach=True,
            )
            
            # Wait a moment for container to start
            await asyncio.sleep(3)
            
            if not self._check_container_health(client_test_container_name):
                raise Exception("Test container failed to start properly")

            container.put_archive("/app", tarstream)

            # Use timeout protection for check_input_stat
            logger.info("Running input validation checks...")
            
            # Check package installation with timeout
            out = self.docker_service.install_python_package(client_test_container_name)
            if "error" in out.lower():
                raise Exception(f"Package installation failed: {out}")
            
            logger.info("Package installation successful")
            
            # Check malform file with timeout
            out = self.docker_service.malform_file_client_check(client_test_container_name)
            if "error" in out.lower():
                raise Exception(f"File validation failed: {out}")
                
            logger.info("File validation successful")

        except Exception as e:
            logger.error(f"Test container setup failed: {e}")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = f"Test container setup failed: {str(e)}"
                session.add(job)
                session.commit()
                session.refresh(job)
            return
        finally:
            self.docker_service.stop_and_remove_container(client_test_container_name)

        # Start game server
        logger.info("Starting game server...")
        port = self.docker_service.generate_random_port()
        logger.info(f"Using port: {port}")

        try:
            success = self.docker_service.start_game_server(port, sim=True)
            if not success:
                raise Exception("Failed to start game server")
            
            # Wait for game server to start
            await asyncio.sleep(5)
            
            game_server_name = self.docker_service.get_game_server_container_name(port)
            if not self._check_container_health(game_server_name):
                raise Exception("Game server container is not healthy")
                
        except Exception as e:
            logger.error(f"Game server setup failed: {e}")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = f"Game server setup failed: {str(e)}"
                session.add(job)
                session.commit()
                session.refresh(job)
            return

        username = data["username"]
        containers = []

        # Start bot containers
        logger.info("Starting bot containers...")
        for i in range(settings.BOT_NUMBER_PER_GAME_SIMULATION):
            bot_container_name = f"client_container_{port}_{username}_bot{i}"
            containers.append(bot_container_name)
            
            try:
                success = self.docker_service.start_client_container(game_server_name, port, f"{username}_bot{i}", sim=True)
                if not success:
                    logger.error(f"Failed to start bot container {bot_container_name}")
                else:
                    await asyncio.sleep(1)  # Small delay between container starts
                    if not self._check_container_health(bot_container_name):
                        logger.error(f"Bot container {bot_container_name} is not healthy")
            except Exception as e:
                logger.error(f"Error starting bot container {bot_container_name}: {e}")

        # Start user container
        user_bot_container_name = f"client_container_{port}_{username}"
        logger.info(f"Starting user container: {user_bot_container_name}")

        try:
            user_container = self.docker_service.client.containers.run(
                image=settings.RUNNER_IMAGE,
                detach=True,
                name=user_bot_container_name,
            )
            
            await asyncio.sleep(2)
            
            if not self._check_container_health(user_bot_container_name):
                raise Exception("User container failed to start properly")

            user_container.put_archive("/app", tarstream_clone)

            self.docker_service.connect_container_to_network(
                settings.GAME_NETWORK_NAME, user_bot_container_name
            )

            # Install packages with timeout protection
            logger.info("Installing Python packages...")
            out = self.docker_service.install_python_package(user_bot_container_name)
            if "error" in out.lower():
                raise Exception(f"Package installation failed: {out}")
                
            logger.info("Package installation successful")

            # Execute the player bot
            exec_command = f"python main.py --host={game_server_name} --port={port} -s True"
            logger.info(f"Executing user bot: {exec_command}")
            
            # Use timeout protection for user bot execution
            exit_code, output = await self._safe_exec_run(user_container, exec_command, timeout_seconds=60)
            if exit_code != 0:
                logger.error(f"User bot execution failed: {output}")

        except Exception as e:
            logger.error(f"User container setup failed: {e}")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = f"User container setup failed: {str(e)}"
                session.add(job)
                session.commit()
                session.refresh(job)
            return

        # Monitor game progress
        start_time = datetime.datetime.now()
        end_time = start_time + datetime.timedelta(seconds=settings.GAME_RUN_TIMEOUT)
        game_completed = False
        error = False

        logger.info("Running simulation...")
        check_count = 0
        
        while datetime.datetime.now() < end_time:
            try:
                check_count += 1
                logger.info(f"Checking game container status (attempt {check_count})...")
                
                # Check if all containers are still healthy
                if not self._check_container_health(game_server_name):
                    raise Exception("Game server container died")
                    
                stat = self.docker_service.check_game_container_status(port, sim=True)
                logger.info(f"Game status: {stat}")
                
                if stat == GameStatus.COMPLETED:
                    score = self.docker_service.get_client_score(user_bot_container_name)
                    with Session(engine) as session:
                        logger.info("Game completed successfully.")
                        job.status = JobStatus.FINISHED
                        job.result_data = score
                        session.add(job)
                        session.commit()
                        session.refresh(job)
                    game_completed = True
                    break
                elif stat == GameStatus.NON_EXISTENT:
                    raise Exception("Game server status check failed")
                    
                await asyncio.sleep(5)  # Check every 5 seconds instead of 1
                
            except Exception as e:
                logger.error(f"Error during game execution: {e}")
                with Session(engine) as session:
                    job.status = JobStatus.FAILED
                    job.error_message = str(e)
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                error = True
                break

        if not game_completed and not error:
            logger.error("Game run timed out.")
            with Session(engine) as session:
                job.status = JobStatus.FAILED
                job.error_message = "Game run timed out."
                session.add(job)
                session.commit()
                session.refresh(job)

        # Teardown all containers
        containers.append(user_bot_container_name)
        containers.append(game_server_name)
        
        logger.info("Cleaning up containers...")
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(self.docker_service.stop_and_remove_container, name) for name in containers]
            for future in futures:
                try:
                    future.result(timeout=30)  # 30 second timeout for cleanup
                except FutureTimeoutError:
                    logger.error("Container cleanup timed out")
                except Exception as e:
                    logger.error(f"Error tearing down: {e}")

        self.docker_service.release_port(port) 
        logger.info(f"Released port {port}")
        logger.info(f"Simulation task {data['job_id']} completed.")



        