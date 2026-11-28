"""Open an official WhatsApp deep link using the host's URI handler."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys


def open_command(url: str) -> list[str]:
    if not isinstance(url, str) or not url.startswith("whatsapp://send?"):
        raise ValueError("Only a validated WhatsApp send URL can be opened.")
    if sys.platform == "darwin":
        return ["open", url]
    if os.name == "nt":
        return ["explorer.exe", url]
    executable = shutil.which("xdg-open")
    if not executable:
        raise RuntimeError("A desktop URI handler is required for prepare. Use --dry-run on a headless host.")
    return [executable, url]


def prepare(url: str, dry_run: bool = False) -> dict:
    if not isinstance(url, str) or not url.startswith("whatsapp://send?"):
        raise ValueError("Only a validated WhatsApp send URL can be opened.")
    if dry_run:
        return {"ok": True, "prepared": True, "opened": False, "dry_run": True, "url": url}
    result = subprocess.run(open_command(url), capture_output=True, text=True, timeout=15, check=False)
    if result.returncode:
        raise RuntimeError("The desktop could not open WhatsApp. Check the registered WhatsApp URI handler.")
    return {"ok": True, "prepared": True, "opened": True, "url": url, "method": "official-url-scheme"}
