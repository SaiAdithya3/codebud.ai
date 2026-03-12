"""Compatibility shim to run ARQ worker under Python 3.14+.

Python 3.14 removed asyncio.get_event_loop() in threads that have no running loop.
ARQ's run_worker() calls it before creating one. This shim pre-creates the loop.
"""
import asyncio

# Must set before ARQ imports touch the event loop
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from arq import run_worker  # noqa: E402
from worker.main import WorkerSettings  # noqa: E402

run_worker(WorkerSettings)
