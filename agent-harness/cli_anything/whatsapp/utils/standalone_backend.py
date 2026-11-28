"""Run the bundled WhatsApp linked-device backend using a public Node runtime."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time

from platformdirs import user_cache_path, user_data_path

from ..core.storage import atomic_json, file_lock, private_directory

BRIDGE = Path(__file__).resolve().parents[1] / "bridge"
PROFILE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z")


def data_root() -> Path:
    configured = os.environ.get("CLI_ANYTHING_WHATSAPP_HOME")
    return Path(configured).expanduser().resolve() if configured else user_data_path("cli-anything-whatsapp", appauthor=False)


def runtime_root() -> Path:
    content = b"".join(path.read_bytes() for path in sorted(BRIDGE.iterdir()) if path.suffix in (".mjs", ".json"))
    digest = hashlib.sha256(content).hexdigest()[:16]
    configured = os.environ.get("CLI_ANYTHING_WHATSAPP_CACHE")
    root = Path(configured).expanduser() if configured else user_cache_path("cli-anything-whatsapp", appauthor=False)
    return root.resolve() / "node" / digest


def profile_path(root: Path, name: str) -> Path:
    if not PROFILE.fullmatch(name):
        raise ValueError("Profile names use 1–64 letters, digits, underscores or hyphens.")
    return root / "profiles" / name


def node_command() -> str:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 24 or newer is required. Install an LTS release from https://nodejs.org/.")
    result = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10, check=True)
    match = re.fullmatch(r"v(\d+)\.\d+\.\d+\s*", result.stdout)
    if not match or int(match[1]) < 24:
        raise RuntimeError("Node.js 24 or newer is required. Update Node.js before running setup.")
    return node


def npm_command(node: str) -> list[str]:
    executable = shutil.which("npm")
    if not executable:
        raise RuntimeError("npm is required for setup. Install it with Node.js from https://nodejs.org/.")
    path = Path(executable).resolve()
    if path.name == "npm-cli.js":
        return [node, str(path)]
    script = path.parent / "node_modules/npm/bin/npm-cli.js"
    if script.is_file():
        return [node, str(script)]
    if path.suffix.lower() in (".cmd", ".bat"):
        raise RuntimeError("npm-cli.js was unavailable. Install the standard Node.js LTS distribution.")
    return [str(path)]


def setup() -> dict:
    node = node_command()
    npm = npm_command(node)
    root = runtime_root()
    with file_lock(root.parent / (root.name + "-setup"), timeout=300):
        private_directory(root)
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(BRIDGE / name, root / name)
        if not (root / ".ready.json").exists():
            completed = subprocess.run(
                [*npm, "ci", "--omit=dev", "--no-audit", "--no-fund", "--prefix", str(root)],
                capture_output=True, text=True, timeout=300, check=False,
            )
            if completed.returncode:
                raise RuntimeError("npm could not install the locked backend dependencies. Run npm ci in " + str(root) + " for diagnostics.")
        # Copy current bridge code on every setup, including source-only revisions.
        for source in BRIDGE.glob("*.mjs"):
            temporary = root / (source.name + ".tmp")
            shutil.copyfile(source, temporary)
            os.replace(temporary, root / source.name)
        atomic_json(root / ".ready.json", {"lock_sha256": hashlib.sha256((BRIDGE / "package-lock.json").read_bytes()).hexdigest()})
    return {"ok": True, "ready": True, "node": node, "runtime": str(root), "backend": "baileys"}


def request(operation: str, *, root: Path, profile: str = "default", on_qr=None, **arguments) -> dict:
    """Serialize each profile while a single subprocess owns its SQLite connection."""
    runtime = runtime_root()
    if not (runtime / ".ready.json").is_file():
        raise RuntimeError("Backend dependencies are missing. Run cli-anything-whatsapp setup first.")
    node = node_command()
    directory = profile_path(root, profile)
    timeout = 195 if operation == "login" else 60
    payload = {**arguments, "operation": operation, "database": str(directory / "session.sqlite3")}
    with file_lock(directory / "connection", timeout=240):
        child = subprocess.Popen(
            [node, str(runtime / "main.mjs")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
        )
        lines = queue.Queue()

        def read_output():
            for line in child.stdout:
                lines.put(line)
            lines.put(None)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        result = None
        received = 0
        deadline = time.monotonic() + timeout
        try:
            child.stdin.write(json.dumps(payload))
            child.stdin.close()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("Backend timed out. Preserve the draft and request_id before retrying a send.")
                try:
                    line = lines.get(timeout=remaining)
                except queue.Empty:
                    raise RuntimeError("Backend timed out. Preserve the draft and request_id before retrying a send.") from None
                if line is None:
                    break
                received += len(line)
                if received > 2_000_000:
                    raise RuntimeError("Backend output exceeded its limit. Check the existing request_id before retrying.")
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue  # Third-party console output never reaches the caller.
                if not isinstance(event, dict):
                    continue
                if event.get("event") == "qr" and operation == "login" and on_qr:
                    on_qr(event)
                if "result" in event:
                    result = event["result"]
            child.wait(timeout=max(1, deadline - time.monotonic()))
            if not isinstance(result, dict):
                raise RuntimeError("Backend stopped without a result. Check the same request_id before retrying a send.")
            if result.get("ok") is False:
                raise RuntimeError(result.get("error", "WhatsApp operation failed."))
            return result
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            reader.join(timeout=2)
            child.stdout.close()


def offline_status(root: Path, profile: str = "default") -> dict:
    directory = profile_path(root, profile)
    return {"ok": True, "connected": False, "state": "unchecked", "offline": True,
            "state_present": (directory / "session.sqlite3").is_file(),
            "runtime_ready": (runtime_root() / ".ready.json").is_file(), "profile": profile}
