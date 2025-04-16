import base64
import io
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

class EchoWorker(MQBaseWorker):
    def __init__(self, name: str):
        """
        Initialize the EchoWorker with the given queue name, worker name, and RabbitMQ URL.
        """
        super().__init__("echo_queue", name)

    async def process_message(self, data: dict):
        """
        Process the incoming message.
        This method should be implemented by subclasses.
        """
        # Here we just echo the message back to the sender
        print(f"Echo message: {data['job_id']} from {self.name}")

        # Example of extracting a file from a tar archive
        tar_encoded = data["tarstream"]
        tar_bytes = base64.b64decode(tar_encoded)
        tarstream = io.BytesIO(tar_bytes)

        file_data = extract_file_from_tar(tarstream, "player.py")

        if file_data:
            print(f"Extracted file data: {file_data[:200].decode()}...")
        else:
            print("File not found in the tar archive")
