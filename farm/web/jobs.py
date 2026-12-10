"""Background job runner for the web UI.

A job is one named command (``refresh``, ``ingest``, ``backtest`` ...) running in a thread.
Only one job runs at a time - they all read and write the same DuckDB file and reports/ -
so starting a second one raises :class:`Busy` (the API answers 409 with the running id).

Each job keeps its log lines in memory (and in ``reports/jobs/<id>.log``): everything the
command passes to its ``log`` callback, plus every ``logging`` record from the ``farm``
package while the job runs (CEDA retries, weather failures, ...). The SSE endpoint streams
them.

Cancel sets the job's ``stop`` event. The CEDA ingest watches that event (workers stop like
on Ctrl-C and the cache stays consistent); ``farm refresh`` stops before its next step; any
other command stops at its next log line (the log callback raises :class:`Cancelled`).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

#: fn(args, ctx) -> result dict (JSON-able)
CommandFn = Callable[[dict, "JobContext"], Any]


class Busy(RuntimeError):
    def __init__(self, job: "Job") -> None:
        super().__init__(f"job {job.id} ({job.command}) is running")
        self.job = job


class Cancelled(BaseException):
    """Raised inside a job (from its log callback) after Cancel; BaseException so the
    pipeline's ``except Exception`` handlers do not swallow it."""


@dataclass
class Job:
    id: str
    command: str
    args: dict
    status: str = "queued"          # queued | running | ok | error | cancelled
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    started_at: str | None = None
    finished_at: str | None = None
    seconds: float | None = None
    result: Any = None
    error: str | None = None
    lines: list[str] = field(default_factory=list)
    stop: threading.Event = field(default_factory=threading.Event, repr=False)
    cancel_requested: bool = False

    def summary(self, with_result: bool = True) -> dict:
        d = {k: getattr(self, k) for k in ("id", "command", "args", "status", "created_at", "started_at",
                                            "finished_at", "seconds", "error", "cancel_requested")}
        d["n_lines"] = len(self.lines)
        if with_result:
            d["result"] = self.result
        return d


class JobContext:
    """What a command gets: ``log(msg)`` and the ``stop`` event."""

    def __init__(self, job: Job, sink: Callable[[str], None]) -> None:
        self.job = job
        self.stop = job.stop
        self._sink = sink

    def log(self, msg: str) -> None:
        for line in str(msg).splitlines() or [""]:
            self._sink(line)
        if self.stop.is_set():
            raise Cancelled()

    def emit(self, msg: str) -> None:
        """Log without the cancel check (for code that handles ``stop`` itself)."""
        for line in str(msg).splitlines() or [""]:
            self._sink(line)

    def check(self) -> None:
        if self.stop.is_set():
            raise Cancelled()


class _Capture(logging.Handler):
    def __init__(self, sink: Callable[[str], None]) -> None:
        super().__init__(level=logging.INFO)
        self.sink = sink
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:   # noqa: D401
        try:
            self.sink(self.format(record))
        except Exception:  # noqa: BLE001
            pass


class JobManager:
    def __init__(self, log_dir: Path | None = None, keep: int = 50) -> None:
        self.commands: dict[str, tuple[CommandFn, str]] = {}
        self.jobs: dict[str, Job] = {}
        self.order: list[str] = []
        self.keep = keep
        self.log_dir = log_dir
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._running: Job | None = None

    # ------------------------------------------------------------------ registry
    def register(self, name: str, fn: CommandFn, description: str = "") -> None:
        self.commands[name] = (fn, description)

    # ------------------------------------------------------------------ queries
    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def list(self) -> list[Job]:
        return [self.jobs[i] for i in reversed(self.order)]

    @property
    def running(self) -> Job | None:
        return self._running

    # ------------------------------------------------------------------ control
    def start(self, command: str, args: dict | None = None) -> Job:
        if command not in self.commands:
            raise KeyError(command)
        with self._lock:
            if self._running is not None:
                raise Busy(self._running)
            job = Job(id=uuid.uuid4().hex[:10], command=command, args=dict(args or {}))
            self.jobs[job.id] = job
            self.order.append(job.id)
            self._running = job
            while len(self.order) > self.keep:
                old = self.order.pop(0)
                if self.jobs.get(old) is not job:
                    self.jobs.pop(old, None)
        t = threading.Thread(target=self._run, args=(job,), name=f"job-{job.id}", daemon=True)
        t.start()
        return job

    def cancel(self, job_id: str) -> Job | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        if job.status in ("queued", "running"):
            job.cancel_requested = True
            job.stop.set()
            self._append(job, "Cancel requested: stopping at the next safe point "
                              "(CEDA workers finish their in-flight request; the cache stays consistent).")
        return job

    def wait(self, job_id: str, timeout: float = 30.0) -> Job | None:
        """Block until the job finishes (tests)."""
        end = time.monotonic() + timeout
        job = self.jobs.get(job_id)
        with self._cv:
            while job is not None and job.status in ("queued", "running"):
                left = end - time.monotonic()
                if left <= 0:
                    break
                self._cv.wait(left)
        return job

    def wait_lines(self, job: Job, n_seen: int, timeout: float) -> None:
        """Block until the job has more than ``n_seen`` lines, finishes, or ``timeout``."""
        with self._cv:
            if len(job.lines) > n_seen or job.status not in ("queued", "running"):
                return
            self._cv.wait(timeout)

    # ------------------------------------------------------------------ internals
    def _append(self, job: Job, line: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        with self._cv:
            job.lines.append(f"{stamp} {line}")
            self._cv.notify_all()
        if self.log_dir is not None:
            try:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                with open(self.log_dir / f"{job.id}.log", "a", encoding="utf-8") as fh:
                    fh.write(f"{stamp} {line}\n")
            except OSError:
                pass

    def _run(self, job: Job) -> None:
        fn, _ = self.commands[job.command]
        sink = lambda line: self._append(job, line)   # noqa: E731
        handler = _Capture(sink)
        farm_log = logging.getLogger("farm")
        prev_level = farm_log.level
        farm_log.addHandler(handler)
        if farm_log.level == logging.NOTSET or farm_log.level > logging.INFO:
            farm_log.setLevel(logging.INFO)
        job.status = "running"
        job.started_at = datetime.now().isoformat(timespec="seconds")
        t0 = time.monotonic()
        self._append(job, f"$ {job.command} {json.dumps(job.args, default=str)}")
        try:
            res = fn(job.args, JobContext(job, sink))
            job.result = res
            job.status = "cancelled" if job.stop.is_set() and job.cancel_requested else "ok"
            if isinstance(res, dict) and res.get("ok") is False:
                job.status = "cancelled" if job.cancel_requested else "error"
                job.error = res.get("error") or "; ".join(res.get("warnings", [])[-2:]) or "failed"
        except Cancelled:
            job.status = "cancelled"
            job.error = "cancelled by user"
        except KeyboardInterrupt:
            job.status = "cancelled" if job.cancel_requested else "error"
            job.error = "interrupted"
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            for ln in traceback.format_exc(limit=6).splitlines():
                sink(ln)
        finally:
            farm_log.removeHandler(handler)
            farm_log.setLevel(prev_level)
            job.seconds = round(time.monotonic() - t0, 2)
            job.finished_at = datetime.now().isoformat(timespec="seconds")
            self._append(job, f"== {job.command}: {job.status} in {job.seconds:.1f}s"
                              + (f" - {job.error}" if job.error else ""))
            with self._cv:
                if self._running is job:
                    self._running = None
                self._cv.notify_all()
