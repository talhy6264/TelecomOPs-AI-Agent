
# dashboard/runtime.py

import atexit
import os
import secrets
import subprocess
import sys
import threading
import time

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = PROJECT_ROOT / ".local_state"
SECRET_FILE = STATE_DIR / "session.key"
WORKER_LOG = STATE_DIR / "ai_worker.log"

_worker_lock = threading.Lock()
_worker_process = None
_last_start_attempt = 0.0


def get_session_secret():
    """Create a stable local signing key automatically."""

    STATE_DIR.mkdir(parents=True, exist_ok=True)

    if SECRET_FILE.exists():
        if SECRET_FILE.is_symlink():
            raise RuntimeError("Unsafe session key path.")

        secret = SECRET_FILE.read_text(
            encoding="utf-8"
        ).strip()

        if len(secret) < 64:
            raise RuntimeError("Invalid existing session key.")

        return secret

    secret = secrets.token_hex(32)

    # Exclusive creation prevents accidental replacement.
    try:
        with SECRET_FILE.open("x", encoding="utf-8") as file:
            file.write(secret)

        if os.name != "nt":
            SECRET_FILE.chmod(0o600)

        return secret

    except FileExistsError:
        return get_session_secret()


def start_ai_worker(db_path):
    """Start one worker owned by this web server process."""

    global _worker_process
    global _last_start_attempt

    path = Path(db_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Worker database does not exist: {path}"
        )

    with _worker_lock:
        if (
            _worker_process is not None
            and _worker_process.poll() is None
        ):
            return {
                "status": "RUNNING",
                "pid": _worker_process.pid,
                "started": False,
            }

        # Avoid continuously restarting a failing worker.
        now = time.monotonic()

        if now - _last_start_attempt < 30:
            return {
                "status": "RESTART_COOLDOWN",
                "pid": None,
                "started": False,
            }

        _last_start_attempt = now

        STATE_DIR.mkdir(parents=True, exist_ok=True)

        command = [
            sys.executable,
            "-u",
            "-m",
            "automation.ai_worker",
            "--db",
            str(path),
            "--interval",
            "10",
        ]

        flags = (
            subprocess.CREATE_NO_WINDOW
            if os.name == "nt"
            else 0
        )

        # Keep worker logs for troubleshooting.
        with WORKER_LOG.open("ab") as logfile:
            _worker_process = subprocess.Popen(
                command,
                cwd=PROJECT_ROOT,
                stdin=subprocess.DEVNULL,
                stdout=logfile,
                stderr=subprocess.STDOUT,
                creationflags=flags,
                shell=False,
            )

        return {
            "status": "STARTING",
            "pid": _worker_process.pid,
            "started": True,
        }


def get_worker_status():
    """Check the status of the locally managed worker."""

    with _worker_lock:
        if _worker_process is None:
            return {
                "status": "NOT_STARTED",
                "pid": None,
            }

        exit_code = _worker_process.poll()

        if exit_code is None:
            return {
                "status": "RUNNING",
                "pid": _worker_process.pid,
            }

        return {
            "status": "STOPPED",
            "pid": _worker_process.pid,
            "exit_code": exit_code,
        }


def stop_ai_worker():
    """Stop the worker when this web process shuts down."""

    with _worker_lock:
        process = _worker_process

        if process is None or process.poll() is not None:
            return

        process.terminate()

        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


atexit.register(stop_ai_worker)
