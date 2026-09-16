"""Structured phase markers consumed by the timing harness."""
import json
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


def log_phase(event: str, transfer_process_id: Optional[str] = None, **fields) -> None:
    """One line per transfer phase, read out of `docker logs` by the timing harness.

    The marker plus single-line JSON is what survives an arbitrary log prefix;
    timestamps are wall clock, to correlate with clocks outside this process.
    Adding a phase is safe, renaming one breaks the harness.
    """
    record = {"w0": event, "ts": time.time(), "transferProcessId": transfer_process_id}
    record.update(fields)
    logger.info("W0_PHASE %s", json.dumps(record, separators=(",", ":"), default=str))
