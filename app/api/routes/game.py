import datetime
import io
import tarfile
from typing import Tuple
from fastapi import APIRouter, Depends, File, UploadFile, status
from app.middleware.auth import require_user
from app.service.cache.redis import RedisService
from app.service.docker.main import DockerService
from app.models.game import GameStatus

from app.config.setting import settings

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


@router.post("/run")
async def run_test_simulation(
    python_file: UploadFile = File(...), 
    packages_file: UploadFile = File(...),
    # user = Depends(require_user)
):
    if python_file.filename != "player.py":
        return {"error": "Python file must be named player.py"}

    if packages_file.filename != "requirements.txt":
        return {"error": "Packages file must be named requirements.txt"}

    docker_service = DockerService()
    current_time = datetime.datetime.now()
    client_container_name = f"client_test_{current_time.strftime('%Y%m%d%H%M%S')}"

    container = docker_service.client.containers.run(
        image=settings.RUNNER_IMAGE,
        name=client_container_name,
        detach=True,
        tty=True,
    )

    tarstream = create_tar_from_files({
        "player.py": python_file,
        "requirements.txt": packages_file,
    })

    container.put_archive("/app", tarstream)

    ok, err = check_input_stat(docker_service, client_container_name)

    if not ok:
        return {"status_code": status.HTTP_400_BAD_REQUEST, "error": err}

    return {"message": "Files uploaded and simulation started", "container_name": client_container_name, "status_code": status.HTTP_200_OK}



    