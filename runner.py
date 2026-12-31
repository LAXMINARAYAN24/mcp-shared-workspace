"""One optional child at a time. No client-supplied shell strings, argv or host paths."""
from __future__ import annotations

from dataclasses import dataclass, field
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import sysconfig
import tempfile
import threading
import zipfile

from sandbox import ROOT, RUNTIME_MAX, atomic_save, checked_name, snapshot, verify_runtime

MAX_OUTPUT = 256 * 1024
LOG_LIMIT = 8192
WORKER = Path(__file__).resolve().with_name("wasi_worker.py")


def _stage(root: Path, directory: Path, files: dict[str, bytes]) -> None:
    with (root / "data" / "python-wasi.zip").open("rb") as source:
        raw = verify_runtime(source.read(RUNTIME_MAX + 1))
    with zipfile.ZipFile(io.BytesIO(raw)) as runtime:
        # Only this fixed, digest-verified CPython distribution is ever unpacked.
        runtime.extractall(directory)
    for path, content in files.items():
        dst = directory / "project" / path
        dst.parent.mkdir(exist_ok=True, parents=True)
        dst.write_bytes(content)


def _package(root: Path, digest: str, sources: dict[str, bytes]) -> dict:
    """Package exactly the bytes checked in WASI. Never import them into the host."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(zipfile.ZipInfo("__main__.py"),
                         b"import runpy\nrunpy.run_module('app', run_name='__main__')\n")
        for path in sorted(sources):
            if path != "__main__.py":
                archive.writestr(zipfile.ZipInfo(path), sources[path])
    target = Path("data", "builds", digest + ".pyz")
    atomic_save(root / target, data.getvalue())
    return {"artifact": target.as_posix(), "size_bytes": data.tell()}


@dataclass
class Job:
    kind: str
    digest: str
    process: subprocess.Popen
    id: str = field(default_factory=lambda: secrets.token_hex(12))
    done: threading.Event = field(default_factory=threading.Event)
    output: bytes = b""
    received: int = 0
    status: str = "running"
    reason: str = ""
    artifact: dict = field(default_factory=dict)


class Runner:
    def __init__(self, root: Path = ROOT, compact: bool = False):
        self.root = root
        self.compact = compact
        self.lock = threading.RLock()
        self.jobs: dict[str, Job] = {}
        self.closed = False

    def _prepare(self, kind: str, name: str) -> tuple[str, dict[str, bytes]]:
        if os.getenv("MCP_ENABLE_RUNNER") != "1":
            raise ValueError("Runner disabled. The host must opt in locally. See RUNNER.md.")
        try:
            version = importlib.metadata.version("wasmtime")
        except importlib.metadata.PackageNotFoundError:
            version = None
        if version != "51.0.0":
            raise ValueError("Install requirements-runner.txt in the server environment.")
        try:
            pin = json.loads((self.root / "data" / "runner.json").read_text("utf-8"))
            digest, files = snapshot(self.root, pin["project"])
            if pin["sha256"] != digest:
                raise ValueError("Source changed. Ask the host to inspect and approve the new snapshot.")
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as err:
            raise ValueError("No valid approved snapshot. See RUNNER.md.") from err
        if kind in {"build", "app"} and "app.py" not in files:
            raise ValueError("The approved project requires app.py.")
        if kind == "test" and not any(p.startswith("tests/") for p in files):
            raise ValueError("Expected tests/test_*.py in the approved project.")
        if kind == "command" and f"commands/{checked_name(name)}.py" not in files:
            raise ValueError("Unknown command. Use version, check or an approved command name.")
        return digest, files

    def _view(self, job: Job, tail: int = 40) -> dict:
        text = job.output.decode("utf-8", errors="replace")
        # Hide common credential patterns. Only approve code intended to produce public logs.
        text = re.sub(r"(?i)/mcp/[\w-]{12,}", "/mcp/[hidden]", text)
        text = re.sub(r"(?i)\b(token|password|secret|api[_-]?key|bearer)([=: \t]+)\S+",
                      r"\1\2[hidden]", text)
        text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text.replace("\r\n", "\n"))
        lines = text.splitlines()
        limit = 1200 if self.compact else LOG_LIMIT
        output = "\n".join(lines[-tail:])
        return {
            "job_id": job.id, "kind": job.kind, "status": job.status,
            "snapshot_sha256": job.digest,
            "exit_code": job.process.returncode if job.done.is_set() else None,
            "log": output[-limit:],
            "truncated": job.received > len(job.output) or len(lines) > tail or len(output) > limit,
            **job.artifact,
        }

    def _kill(self, job: Job, reason: str) -> None:
        with self.lock:
            if job.process.poll() is None and not job.reason:
                job.reason = reason
                job.process.kill()

    def _collect(self, job: Job, tmp: tempfile.TemporaryDirectory, files: dict[str, bytes],
                 seconds: int) -> None:
        timer = threading.Timer(seconds, self._kill, args=(job, "timed_out"))
        timer.daemon = True
        timer.start()
        try:
            process = job.process
            assert process.stdout is not None
            while chunk := process.stdout.read(4096):
                with self.lock:
                    job.received += len(chunk)
                    job.output = (job.output + chunk)[-LOG_LIMIT:]
                    if job.received > MAX_OUTPUT:
                        self._kill(job, "output_limit")
                        job.reason = job.reason or "output_limit"
            rc = process.wait()
            status = job.reason or ("succeeded" if rc == 0 else "failed")
            if status == "succeeded" and job.kind == "build":
                job.artifact = _package(self.root, job.digest, files)
        except Exception:
            self._kill(job, "failed")
            job.process.wait()
            status = "runner_error"
        finally:
            timer.cancel()
            if job.process.stdin:
                job.process.stdin.close()
            if job.process.stdout:
                job.process.stdout.close()
            try:
                tmp.cleanup()
            except OSError:
                status = "cleanup_error"
            with self.lock:
                job.status = status
                job.done.set()

    def launch(self, kind: str, name: str = "", seconds: int = 30) -> dict:
        if kind == "command" and name in {"version", "check"}:
            kind, name = name, ""
        if kind not in {"version", "check", "command", "build", "test", "app"}:
            raise ValueError("Unknown runner action.")
        if not 1 <= seconds <= (120 if kind == "app" else 30):
            raise ValueError("Time limit outside allowed range.")
        with self.lock:
            if self.closed or any(not j.done.is_set() for j in self.jobs.values()):
                raise ValueError("Runner unavailable or busy. Check the current job first.")
            digest, files = self._prepare(kind, name)
            tmp = tempfile.TemporaryDirectory(prefix="mcp-wasi-")
            try:
                _stage(self.root, Path(tmp.name), files)
                env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
                if os.name == "nt":
                    # Python 3.11 uses this for platform.machine(). Stdio clients may omit it.
                    # Derive it from the interpreter, and expose it only to the host worker.
                    env["PROCESSOR_ARCHITECTURE"] = sysconfig.get_platform().split("-")[-1].upper()
                process = subprocess.Popen(
                    [sys.executable, "-I", "-B", str(WORKER), kind, name],
                    env=env, cwd=tmp.name, shell=False, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as err:
                tmp.cleanup()
                raise ValueError("Could not start WASI. Check sandbox.py install and disk space.") from err
            except Exception:
                tmp.cleanup()
                raise
            job = Job(kind, digest, process)
            if len(self.jobs) >= 10:
                del self.jobs[next(iter(self.jobs))]
            self.jobs[job.id] = job
            threading.Thread(target=self._collect, args=(job, tmp, files, seconds),
                             daemon=True).start()
            if kind == "app":
                return self._view(job)
        job.done.wait()
        with self.lock:
            return self._view(job)

    def _find(self, job_id: str) -> Job:
        if job_id not in self.jobs:
            raise ValueError("Unknown job ID. Only the last 10 jobs in this process are retained.")
        return self.jobs[job_id]

    def logs(self, job_id: str, tail: int) -> dict:
        if not 1 <= tail <= 100:
            raise ValueError("tail must be between 1 and 100.")
        with self.lock:
            return self._view(self._find(job_id), tail)

    def stop(self, job_id: str) -> dict:
        with self.lock:
            job = self._find(job_id)
            if job.kind != "app":
                raise ValueError("Only an app job started by this server can be stopped.")
            self._kill(job, "stopped")
        job.done.wait()
        with self.lock:
            return self._view(job)

    def close(self) -> None:
        with self.lock:
            self.closed = True
            pending = [j for j in self.jobs.values() if not j.done.is_set()]
            for job in pending:
                self._kill(job, "stopped")
        for job in pending:
            job.done.wait(5)
