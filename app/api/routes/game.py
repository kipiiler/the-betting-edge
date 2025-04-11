import io
import tarfile
from fastapi import APIRouter, Depends, File, UploadFile
from app.middleware.auth import require_user
from app.service.cache.redis import RedisService
from app.service.docker.main import DockerService
from app.models.game import GameStatus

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
    port = docker_service.generate_random_port()
    docker_service.start_game_server(port)

    container_name = docker_service.get_game_server_container_name(port)
    container = docker_service.client.containers.get(container_name)

    tarstream = create_tar_from_files({
        "player.py": python_file,
        "requirements.txt": packages_file,
    })

    container.put_archive("/app", tarstream)

    return {"message": "Files uploaded and simulation started", "port": port}



    