import asyncio
import argparse
import time
from app.service.rabbitmq.simulation_worker import SimulationWorker

async def main(i: int):
    worker = SimulationWorker(name=f"simulation_worker_{i}")
    await worker.consume()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start a simulation worker.")
    parser.add_argument("number", type=int, help="The number to identify the worker.")
    args = parser.parse_args()

    # wait a bit for rabbitmq to start
    time.sleep(10)
    asyncio.run(main(args.number))