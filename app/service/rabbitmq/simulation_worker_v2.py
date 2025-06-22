import asyncio
import base64
import datetime
import io
import uuid
import logging
from typing import Optional

from sqlmodel import Session
from app.config.setting import settings
from app.models.game import GameStatus
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.service.docker.manager import DockerManagerService
from app.service.rabbitmq.base_worker import MQBaseWorker
from sqlmodel import select

from concurrent.futures import ThreadPoolExecutor

from app.service.db.postgres import engine
from app.utils.file import check_input_stat, clone_bytes

logger = logging.getLogger(__name__)


class SimulationWorkerV2(MQBaseWorker):
    """
    Enhanced simulation worker that uses the Docker manager service for container pooling.
    """

    def __init__(self, name):
        super().__init__("simulation_queue", name)
        self.docker_manager = DockerManagerService()
        self.worker_id = f"{name}_{uuid.uuid4().hex[:8]}"

    async def process_message(self, data: dict):
        """
        Process the incoming message.
        """
        logger.info(f"Processing simulation task: {data['job_id']} from {self.name}")

        message_type = data['type']

        logger.info(f"Message type: {message_type}")

        handlers = {
            SimulationMessageType.RUN.value: self._handle_run,
        }

        handler = handlers.get(message_type)

        if handler:
            await handler(data)
        else:
            logger.error(f"Unknown message type: {message_type}")

    async def _handle_run(self, data: dict):
        """
        Handle the run message type using container pooling.
        """
        logger.info(f"Running simulation for job ID: {data['job_id']}")

        # Decode tarstream
        tar_encoded = data["tarstream"]
        tar_bytes = base64.b64decode(tar_encoded)
        tarstream = io.BytesIO(tar_bytes)
        tarstream_clone = clone_bytes(tarstream)

        job_id = data["job_id"]
        username = data["username"]

        # Update job status to running
        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                if not job:
                    logger.error(f"Job ID {job_id} not found in the database.")
                    return

                job.status = JobStatus.RUNNING
                session.add(job)
                session.commit()
                session.refresh(job)
                logger.info(f"Job {job_id} status updated to RUNNING")
        except Exception as e:
            logger.error(f"Failed to update job status: {e}")
            return

        # Try to acquire a container from the pool
        pooled_container = self.docker_manager.acquire_container(self.worker_id)
        if not pooled_container:
            logger.warning(f"No containers available for job {job_id}, requeuing...")
            # Requeue the message for later processing
            await self._requeue_message(data)
            return

        logger.info(f"Acquired container {pooled_container.container_name} for job {job_id}")

        try:
            # Validate input files
            validation_result = await self._validate_input_files(pooled_container, tarstream, job_id)
            if not validation_result:
                return

            # Run the simulation
            simulation_result = await self._run_simulation(
                pooled_container, tarstream_clone, username, job_id
            )
            if not simulation_result:
                return

            logger.info(f"Simulation completed successfully for job {job_id}")

        except Exception as e:
            logger.error(f"Error during simulation for job {job_id}: {e}")
            await self._update_job_status(job_id, JobStatus.FAILED, error_message=str(e))
        finally:
            # Always release the container back to the pool
            self.docker_manager.release_container(pooled_container.container_name, self.worker_id)
            logger.info(f"Released container {pooled_container.container_name} back to pool")

    async def _validate_input_files(self, pooled_container, tarstream, job_id: str) -> bool:
        """Validate input files in a temporary container."""
        temp_container_name = f"validation_{job_id}_{uuid.uuid4().hex[:8]}"
        
        try:
            container = self.docker_manager.docker_service.client.containers.run(
                image=settings.RUNNER_IMAGE,
                name=temp_container_name,
                detach=True,
            )
            container.put_archive("/app", tarstream)

            # Check input files
            ok, err = check_input_stat(self.docker_manager.docker_service, temp_container_name)

            if not ok:
                await self._update_job_status(job_id, JobStatus.FAILED, error_message=str(err))
                return False

            logger.info(f"Input validation successful for job {job_id}")
            return True

        except Exception as e:
            logger.error(f"Input validation failed for job {job_id}: {e}")
            await self._update_job_status(job_id, JobStatus.FAILED, error_message=str(e))
            return False
        finally:
            # Clean up validation container
            self.docker_manager.docker_service.stop_and_remove_container(temp_container_name)

    async def _run_simulation(self, pooled_container, tarstream_clone, username: str, job_id: str) -> bool:
        """Run the actual simulation using the acquired container."""
        container_name = pooled_container.container_name
        port = pooled_container.port

        try:
            # Start the game server in the acquired container
            container = self.docker_manager.docker_service._get_container(container_name)
            if not container:
                raise Exception(f"Container {container_name} not found")

            # Start the game server
            exec_command = f"python main.py --port={port} --sim --players={settings.BOT_NUMBER_PER_GAME_SIMULATION + 1}"
            container.exec_run(exec_command, detach=True)
            logger.info(f"Game server started in container {container_name}")

            # Start bot containers
            bot_containers = []
            for i in range(settings.BOT_NUMBER_PER_GAME_SIMULATION):
                bot_container_name = f"client_container_{port}_{username}_bot{i}"
                bot_containers.append(bot_container_name)
                
                self.docker_manager.docker_service.start_client_container(
                    container_name, port, f"{username}_bot{i}", sim=True
                )

            # Start user container
            user_container_name = f"client_container_{port}_{username}"
            user_container = self.docker_manager.docker_service.client.containers.run(
                image=settings.RUNNER_IMAGE,
                detach=True,
                name=user_container_name,
            )

            # Load user files
            user_container.put_archive("/app", tarstream_clone)
            self.docker_manager.docker_service.connect_container_to_network(
                settings.GAME_NETWORK_NAME, user_container_name
            )

            # Install packages
            install_result = self.docker_manager.docker_service.install_python_package(user_container_name)
            if "error" in install_result.lower():
                raise Exception(f"Package installation failed: {install_result}")

            # Start user bot
            exec_command = f"python main.py -H={container_name} --port={port} -s True"
            user_container.exec_run(exec_command, detach=True)

            # Wait for game completion
            game_result = await self._wait_for_game_completion(port, user_container_name, job_id)
            
            # Clean up bot containers
            for bot_container_name in bot_containers:
                self.docker_manager.docker_service.stop_and_remove_container(bot_container_name)

            # Clean up user container
            self.docker_manager.docker_service.stop_and_remove_container(user_container_name)

            return game_result

        except Exception as e:
            logger.error(f"Simulation execution failed for job {job_id}: {e}")
            await self._update_job_status(job_id, JobStatus.FAILED, error_message=str(e))
            return False

    async def _wait_for_game_completion(self, port: int, user_container_name: str, job_id: str) -> bool:
        """Wait for the game to complete and get results."""
        start_time = datetime.datetime.now()
        end_time = start_time + datetime.timedelta(seconds=settings.GAME_RUN_TIMEOUT)

        logger.info(f"Waiting for game completion for job {job_id}")

        while datetime.datetime.now() < end_time:
            try:
                stat = self.docker_manager.docker_service.check_game_container_status(port, sim=True)
                
                if stat == GameStatus.COMPLETED:
                    # Get score
                    score = self.docker_manager.docker_service.get_client_score(user_container_name)
                    await self._update_job_status(job_id, JobStatus.FINISHED, result_data=str(score))
                    logger.info(f"Game completed successfully for job {job_id} with score {score}")
                    return True
                elif stat == GameStatus.NON_EXISTENT:
                    raise Exception("Game container not found")
                
                await asyncio.sleep(1)

            except Exception as e:
                logger.error(f"Error during game execution for job {job_id}: {e}")
                await self._update_job_status(job_id, JobStatus.FAILED, error_message=str(e))
                return False

        # Timeout
        logger.warning(f"Game timeout for job {job_id}")
        await self._update_job_status(job_id, JobStatus.FAILED, error_message="Game run timed out.")
        return False

    async def _update_job_status(self, job_id: str, status: JobStatus, error_message: Optional[str] = None, result_data: Optional[str] = None):
        """Update job status in the database."""
        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                if job:
                    job.status = status
                    if error_message:
                        job.error_message = error_message
                    if result_data is not None:
                        job.result_data = result_data
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                    logger.info(f"Job {job_id} status updated to {status.value}")
        except Exception as e:
            logger.error(f"Failed to update job {job_id} status: {e}")

    async def _requeue_message(self, data: dict):
        """Requeue a message for later processing."""
        try:
            from app.service.rabbitmq.producer import MQProducer
            producer = MQProducer()
            await producer.send_message("simulation_queue", data)
            await producer.close()
            logger.info(f"Message requeued for job {data['job_id']}")
        except Exception as e:
            logger.error(f"Failed to requeue message for job {data['job_id']}: {e}") 