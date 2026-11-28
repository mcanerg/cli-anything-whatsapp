"""Private directories and atomic file writes shared by drafts and runtime setup."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from filelock import FileLock


def private_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def atomic_json(path: Path, data: dict) -> None:
    """Replace a complete JSON document after flushing it to disk."""
    private_directory(path.parent)
    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if os.name == "posix" and hasattr(os, "O_DIRECTORY"):
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def file_lock(path: Path, timeout: float = 240) -> FileLock:
    private_directory(path.parent)
    return FileLock(str(path) + ".lock", timeout=timeout, mode=0o600)
