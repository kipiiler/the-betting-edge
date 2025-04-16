import base64
import datetime
import io

from sqlalchemy import Engine, Tuple
from sqlmodel import Session
from app.config.setting import Settings
from app.models.job import Job, JobStatus
from app.models.rabbit_message import SimulationMessageType
from app.service.docker.main import DockerService
from app.service.rabbitmq.base_worker import MQBaseWorker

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

        handlers = {
            SimulationMessageType.Run.value: self._handle_run,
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
        with Session(Engine) as session:
            # Check if the job ID exists in the database
            job = session.exec(Job.select().where(Job.job_id == job_id)).first()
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
        client_test_container_name = f"client_test_{current_time.strftime('%Y%m%d%H%M%S')}"

        container = docker_service.client.containers.run(
            image=Settings.RUNNER_IMAGE,
            name=client_test_container_name,
            detach=True,
        )

        container.put_archive("/app", tarstream)

        ok, err = check_input_stat(docker_service, client_test_container_name)

        if not ok:
            with Session(Engine) as session:
                # update to failed status
                job.status = JobStatus.FAILED
                job.error_message = str(err)
                session.add(job)
                session.commit()
                session.refresh(job)

        teardown_container(docker_service, client_test_container_name)

        