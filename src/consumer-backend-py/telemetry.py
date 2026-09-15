"""Structured phase markers consumed by the W0 timing harness."""
import json
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


def log_phase(event: str, transfer_process_id: Optional[str] = None, **fields) -> None:
    """Emit one structured line per transfer phase, for the W0 timing harness.

    The harness reads these from `docker logs`, so the marker has to survive an
    arbitrary log prefix - hence `W0_PHASE ` followed by a single-line JSON body
    rather than structured logging config. Timestamps are wall clock, because
    they get correlated with timestamps taken outside this process.

    Contract: callback_received, provider_fetch_start, provider_first_byte,
    provider_fetch_done, upload_start, upload_done, provider_verify_start,
    provider_verify_done. Adding a phase is fine; renaming one breaks the
    harness.
    """
    record = {"w0": event, "ts": time.time(), "transferProcessId": transfer_process_id}
    record.update(fields)
    logger.info("W0_PHASE %s", json.dumps(record, separators=(",", ":"), default=str))
