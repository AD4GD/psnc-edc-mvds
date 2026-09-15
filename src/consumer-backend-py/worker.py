"""Background pump workers and the app lifespan that owns them.

The HTTP callback only enqueues; these workers run the transfers. Past
PUMP_MAX_CONCURRENCY tasks wait in the queue - queued, not rejected.
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from config import PUMP_MAX_CONCURRENCY
from errors import safe_error
from pump import run_task
from registry import TransferTask

logger = logging.getLogger(__name__)

pump_queue: asyncio.Queue = asyncio.Queue()
pump_workers: list[asyncio.Task] = []


async def _pump_worker() -> None:
    while True:
        task: TransferTask = await pump_queue.get()
        try:
            await run_task(task)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - run_task must never kill a worker
            task.fail("PUMP_ERROR", safe_error(exc))
        finally:
            pump_queue.task_done()


@asynccontextmanager
async def lifespan(_app):
    for _ in range(PUMP_MAX_CONCURRENCY):
        pump_workers.append(asyncio.create_task(_pump_worker()))
    yield
    for worker in pump_workers:
        worker.cancel()
