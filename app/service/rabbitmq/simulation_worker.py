import asyncio
import base64
import datetime
import io
import uuid
import json
import aio_pika

from sqlmodel import Session
from app.config.setting import settings
from app.models.game import GameStatus
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.service.docker.main import DockerService
from app.service.docker.manager import DockerPoolManager
from app.service.rabbitmq.base_worker import MQBaseWorker
from sqlmodel import select

from concurrent.futures import ThreadPoolExecutor

from app.service.db.postgres import engine
from app.utils.file import check_input_stat, clone_bytes

class SimulationWorker(MQBaseWorker):
    """
    Simulation worker for handling simulation tasks with Docker container pooling.
    """

    def __init__(self, name):
        super().__init__("simulation_queue", name)
        self.docker_pool_manager = DockerPoolManager()
        self.worker_id = f"sim_worker_{name}"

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
        Handle the run message type with Docker container pooling.
        """
        print(f"Running simulation for job ID: {data['job_id']}")

        # Decode tarstream
        tar_encoded = data["tarstream"]
        tar_bytes = base64.b64decode(tar_encoded)
        tarstream = io.BytesIO(tar_bytes)
        tarstream_clone = clone_bytes(tarstream)

        print("Decoded tarstream successfully.")

        job_id = data["job_id"]
        username = data["username"]
        import traceback

        # Update job status to running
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

        # Try to acquire a container from the pool
        print("Attempting to acquire container from pool...")
        port = self.docker_pool_manager.acquire_container(self.worker_id)
        
        if port is None:
            print("No containers available in pool, requeuing message...")
            await self._requeue_message(data)
            return

        print(f"Successfully acquired container on port {port}")

        # Get container name
        game_server_name = self.docker_pool_manager.docker_service.get_game_server_container_name(port)

        # Start the game on the acquired container
        print("Starting game on acquired container...")
        try:
            exec_command = f"python main.py --port={port} --sim --players={settings.BOT_NUMBER_PER_GAME_SIMULATION + 1}"
            container = self.docker_pool_manager.docker_service._get_container(game_server_name)
            if container:
                container.exec_run(exec_command, detach=True)
                print(f"Game started on container {game_server_name}")
            else:
                raise Exception("Container not found after acquisition")
        except Exception as e:
            print(f"Failed to start game on container: {e}")
            self.docker_pool_manager.release_container(port, self.worker_id)
            await self._update_job_failed(job_id, str(e))
            return

        # Start bot containers
        containers = []
        try:
            for i in range(settings.BOT_NUMBER_PER_GAME_SIMULATION):
                bot_container_name = f"client_container_{port}_{username}_bot{i}"
                containers.append(bot_container_name)
                self.docker_pool_manager.docker_service.start_client_container(
                    game_server_name, port, f"{username}_bot{i}", sim=True
                )
        except Exception as e:
            print(f"Failed to start bot containers: {e}")
            self._cleanup_containers(containers + [game_server_name])
            self.docker_pool_manager.release_container(port, self.worker_id)
            await self._update_job_failed(job_id, str(e))
            return

        # Start user container
        user_bot_container_name = f"client_container_{port}_{username}"
        try:
            user_container = self.docker_pool_manager.docker_service.client.containers.run(
                image=settings.RUNNER_IMAGE,
                detach=True,
                name=user_bot_container_name,
            )

            user_container.put_archive("/app", tarstream_clone)

            self.docker_pool_manager.docker_service.connect_container_to_network(
                settings.GAME_NETWORK_NAME, user_bot_container_name
            )

            # Install packages
            out = self.docker_pool_manager.docker_service.install_python_package(user_bot_container_name)
            if "error" in out.lower():
                raise Exception(f"Package installation failed: {out}")

            # Execute the player bot
            exec_command = f"python main.py -H={game_server_name} --port={port} -s True"
            user_container.exec_run(exec_command, detach=True)

        except Exception as e:
            print(f"Failed to start user container: {e}")
            containers.append(user_bot_container_name)
            self._cleanup_containers(containers + [game_server_name])
            self.docker_pool_manager.release_container(port, self.worker_id)
            await self._update_job_failed(job_id, str(e))
            return

        # Monitor game execution
        start_time = datetime.datetime.now()
        end_time = start_time + datetime.timedelta(seconds=settings.GAME_RUN_TIMEOUT)

        game_completed = False
        error = False

        print("Running simulation...")
        while datetime.datetime.now() < end_time:
            try:
                print("Checking game container status...")
                stat = self.docker_pool_manager.docker_service.check_game_container_status(port, sim=True)
                if stat == GameStatus.COMPLETED:
                    score = self.docker_pool_manager.docker_service.get_client_score(user_bot_container_name)
                    await self._update_job_completed(job_id, score)
                    game_completed = True
                    break
                await asyncio.sleep(1) 
            except Exception as e:
                print(f"Error during game execution: {e}")
                await self._update_job_failed(job_id, str(e))
                error = True
                break
            await asyncio.sleep(1)

        if not game_completed and not error:
            print("Game run timed out.")
            await self._update_job_failed(job_id, "Game run timed out.")

        # Cleanup
        containers.append(user_bot_container_name)
        self._cleanup_containers(containers)
        
        # Release container back to pool
        self.docker_pool_manager.release_container(port, self.worker_id)
        print(f"Released container on port {port} back to pool")
        
        print(f"Simulation task {data['job_id']} completed.")

    async def _requeue_message(self, data: dict):
        """Requeue the message when no containers are available."""
        try:
            # Add a small delay before requeuing to prevent immediate retry
            await asyncio.sleep(5)
            
            # Ensure we have a channel connection
            if not self.channel:
                await self.connect()
            
            # Get the default exchange and publish message back to the queue
            message_body = json.dumps(data)
            assert self.channel is not None  # Type assertion for linter
            exchange = await self.channel.get_exchange("")
            await exchange.publish(
                aio_pika.Message(
                    body=message_body.encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT
                ),
                routing_key=self.queue_name
            )
            print(f"Message for job {data['job_id']} requeued due to no available containers")
        except Exception as e:
            print(f"Failed to requeue message: {e}")
            # If requeuing fails, mark job as failed
            await self._update_job_failed(data['job_id'], "Failed to acquire container and requeue failed")

    async def _update_job_completed(self, job_id: str, result_data):
        """Update job status to completed."""
        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                if job:
                    job.status = JobStatus.FINISHED
                    job.result_data = result_data
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                    print("Job completed successfully.")
        except Exception as e:
            print(f"Failed to update job status to completed: {e}")

    async def _update_job_failed(self, job_id: str, error_message: str):
        """Update job status to failed."""
        try:
            with Session(engine) as session:
                job = session.exec(select(Job).where(Job.id == job_id)).first()
                if job:
                    job.status = JobStatus.FAILED
                    job.error_message = error_message
                    session.add(job)
                    session.commit()
                    session.refresh(job)
                    print(f"Job failed: {error_message}")
        except Exception as e:
            print(f"Failed to update job status to failed: {e}")

    def _cleanup_containers(self, container_names: list):
        """Clean up containers using ThreadPoolExecutor."""
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(self.docker_pool_manager.docker_service.stop_and_remove_container, name) 
                      for name in container_names]
            for future in futures:
                try:
                    future.result()
                except Exception as e:
                    print(f"Error tearing down container: {e}")



        