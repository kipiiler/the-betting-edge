import asyncio
import argparse
from app.service.rabbitmq.echo_worker import EchoWorker

async def main(i: int):
    worker = EchoWorker(name=f"simulation_worker_{i}")
    await worker.consume()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start an echo worker.")
    parser.add_argument("number", type=int, help="The number to identify the worker.")
    args = parser.parse_args()
    asyncio.run(main(args.number))
