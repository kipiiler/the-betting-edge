import asyncio
import argparse
import time
from app.service.rabbitmq.simulation_worker_v2 import SimulationWorkerV2

async def main(i: int):
    worker = SimulationWorkerV2(name=f"simulation_worker_v2_{i}")
    await worker.consume()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start a simulation worker v2.")
    parser.add_argument("number", type=int, help="The number to identify the worker.")
    args = parser.parse_args()

    # wait a bit for rabbitmq to start
    time.sleep(10)
    asyncio.run(main(args.number)) 