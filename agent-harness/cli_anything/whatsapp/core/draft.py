"""Validated WhatsApp draft state and official deep-link generation."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import uuid
from urllib.parse import urlencode
from .storage import atomic_json, file_lock

MAX_TEXT = 16000
PHONE_RE = re.compile(r"[0-9()+.\-\s]{7,32}")


def normalize_phone(value: str) -> str:
    if not isinstance(value, str) or not PHONE_RE.fullmatch(value.strip()):
        raise ValueError("Use an international phone number such as +15555550100.")
    digits = re.sub(r"\D", "", value)
    if not 7 <= len(digits) <= 15 or digits.startswith("0"):
        raise ValueError("Use 7–15 digits with a nonzero country code.")
    return digits


def normalize_text(value: str) -> str:
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("Message text must be a string without NUL characters.")
    if len(value) > MAX_TEXT:
        raise ValueError(f"Message text must contain at most {MAX_TEXT} characters.")
    return value


def new_draft(phone: str = "", text: str = "", name: str = "", self_chat: bool = False) -> dict:
    if phone and self_chat:
        raise ValueError("Choose either a phone number or self chat.")
    return {
        "software": "whatsapp",
        "version": "2.0",
        "recipient": {
            "target": "self" if self_chat else "phone",
            "phone": normalize_phone(phone) if phone else None,
            "name": str(name or "").strip()[:80],
        },
        "text": normalize_text(text),
        "request_id": None,
        "prepared": None,
        "send_result": None,
        "modified": datetime.now(timezone.utc).isoformat(),
    }


def _validate(data) -> dict:
    if not isinstance(data, dict) or data.get("software") != "whatsapp":
        raise ValueError("Invalid WhatsApp draft.")
    recipient = data.get("recipient")
    if not isinstance(recipient, dict):
        raise ValueError("Invalid WhatsApp recipient.")
    target = recipient.get("target")
    phone = recipient.get("phone")
    if target is None:
        if not phone:
            raise ValueError("A phone or self recipient is required.")
        target = "phone"
    if target not in ("phone", "self"):
        raise ValueError("The recipient target must be phone or self.")
    if target == "phone":
        if not phone:
            raise ValueError("A phone target requires an international number.")
        phone = normalize_phone(phone)
    else:
        phone = None
    name = recipient.get("name", "")
    if not isinstance(name, str) or len(name) > 80:
        raise ValueError("The recipient label must contain at most 80 characters.")
    text = normalize_text(data.get("text", ""))
    if data.get("send_result") is not None and not isinstance(data["send_result"], dict):
        raise ValueError("The stored send receipt must be an object.")
    request_id = data.get("request_id")
    if request_id is not None:
        try:request_id = str(uuid.UUID(request_id))
        except (ValueError, TypeError, AttributeError):raise ValueError("request_id must be a UUID.") from None
    return {**data, "recipient": {"target": target, "phone": phone, "name": name},
            "text": text, "request_id": request_id}


def set_recipient(draft: dict, phone: str = "", name: str = "", self_chat: bool = False) -> dict:
    result = _validate(draft)
    if phone and self_chat:
        raise ValueError("Choose either a phone number or self chat.")
    if self_chat:
        recipient = {"target": "self", "phone": None, "name": str(name or "")[:80]}
    else:
        recipient = {"target": "phone", "phone": normalize_phone(phone), "name": str(name or "")[:80]}
    if recipient == result["recipient"]:
        return result
    _can_edit(result)
    result["recipient"] = recipient
    result.update({"request_id": None, "prepared": None, "send_result": None, "send_backend": None,
                   "modified": datetime.now(timezone.utc).isoformat()})
    return result


def set_text(draft: dict, text: str) -> dict:
    result = _validate(draft)
    text = normalize_text(text)
    if text == result["text"]:
        return result
    _can_edit(result)
    result["text"] = text
    result.update({"request_id": None, "prepared": None, "send_result": None, "send_backend": None,
                   "modified": datetime.now(timezone.utc).isoformat()})
    return result


def build_url(draft: dict) -> str:
    data = _validate(draft)
    phone = data["recipient"]["phone"]
    text = data["text"]
    if data["recipient"]["target"] == "self":
        raise ValueError("Self-chat drafts use the linked-device connection.")
    if not phone:
        raise ValueError("A phone recipient is required for this URL.")
    if not text.strip():
        raise ValueError("Message text is required for this URL.")
    return "whatsapp://send?" + urlencode({"phone": phone, "text": text}, quote_via=__import__("urllib.parse", fromlist=["quote"]).quote)


def load_draft(path: Path) -> dict:
    try:
        return _validate(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("The WhatsApp draft file could not be read.") from error


def _can_edit(draft: dict) -> None:
    state = (draft.get("send_result") or {}).get("state")
    if draft.get("request_id") and (state in ("sending", "unknown") or state is None):
        raise ValueError("This draft has an unresolved send. Check it with the same request_id before editing.")


def save_draft(path: Path, draft: dict) -> None:
    path = Path(path)
    with file_lock(path):
        atomic_json(path, _validate(draft))
