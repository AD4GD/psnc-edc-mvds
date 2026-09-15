"""In-memory registry of pump jobs.

A pure data structure: it knows what a transfer job looks like and how to find
one, never how to run it. Running lives in `pump.run_task`, which keeps the
dependency one-way (pump -> registry) instead of circular.
"""
import asyncio
import datetime
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class TransferTask:
    """One pump job in the in-memory registry.

    Single replica assumed - the in-memory registry dies with the process, so at
    scale this becomes Redis or a table. Keyed (tenant, transferProcessId).
    """

    tenant: str
    transfer_process_id: str
    state: TaskState = TaskState.QUEUED
    bytes_transferred: int = 0
    total_bytes: Optional[int] = None
    object_key: Optional[str] = None
    verification: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    transfer_process: object = None
    proxy_path: str = ""
    proxy_query_params: list = field(default_factory=list)
    requester_folder: str = ""
    _progress_lock: object = field(default_factory=threading.Lock, repr=False)

    def touch(self) -> None:
        self.updated_at = now_iso()

    def fail(self, code: str, message: str) -> None:
        self.state = TaskState.FAILED
        self.error_code = code
        self.error_message = message
        self.object_key = None
        self.touch()

    def add_progress(self, delta: int) -> None:
        """Progress callback for `upload_fileobj`: receives per-read deltas."""
        with self._progress_lock:
            self.bytes_transferred += delta
        self.touch()

    def to_status(self) -> dict:
        error = None
        if self.state == TaskState.FAILED:
            error = {"code": self.error_code, "message": self.error_message}
        return {
            "transferProcessId": self.transfer_process_id,
            "participantId": self.tenant,
            "state": self.state.value,
            "bytesTransferred": self.bytes_transferred,
            "totalBytes": self.total_bytes,
            "objectKey": self.object_key,
            "verification": self.verification,
            "error": error,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }


class TransferRegistry:
    """In-memory registry of pump jobs, keyed `(tenant, transferProcessId)`.

    The tenant dimension exists from day one so multi-tenancy later is not a
    breaking change; today it is the participant folder and dedup runs within it.
    `transferProcessId` is globally unique, so the status route looks it up by id
    alone.
    """

    def __init__(self):
        self._tasks: dict[tuple[str, str], TransferTask] = {}
        self._by_tpid: dict[str, TransferTask] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, tenant: str, transfer_process_id: str):
        async with self._lock:
            key = (tenant, transfer_process_id)
            existing = self._tasks.get(key)
            if existing is not None:
                return existing, False
            task = TransferTask(tenant=tenant, transfer_process_id=transfer_process_id)
            self._tasks[key] = task
            self._by_tpid[transfer_process_id] = task
            return task, True

    async def get_by_transfer_process_id(self, transfer_process_id: str):
        async with self._lock:
            return self._by_tpid.get(transfer_process_id)


registry = TransferRegistry()
