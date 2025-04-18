from app.service.rabbitmq.base_worker import MQBaseWorker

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
