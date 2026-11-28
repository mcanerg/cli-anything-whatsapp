"""File-backed WhatsApp draft session with locked saves and undo/redo."""
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from pathlib import Path

from .draft import load_draft, new_draft, _validate
from .storage import atomic_json, file_lock

DEFAULT_DRAFT = Path.home() / ".cli-anything" / "whatsapp" / "draft.json"


class Session:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path).expanduser().resolve() if path else DEFAULT_DRAFT
        self.lock = file_lock(self.path)
        self.draft = None
        self.modified = False
        self.undo_stack = []
        self.redo_stack = []

    def open(self, create: bool = False) -> dict:
        try:
            self.draft = load_draft(self.path)
        except FileNotFoundError:
            if not create:
                raise ValueError("No WhatsApp draft exists. Run draft new first.")
            self.draft = new_draft()
        return self.draft

    def ensure(self) -> dict:
        return self.draft if self.draft is not None else self.open()

    def replace(self, draft: dict) -> dict:
        if self.draft is not None:
            self.undo_stack.append(deepcopy(self.draft))
        self.redo_stack.clear()
        self.draft = deepcopy(draft)
        self.modified = True
        return self.draft

    def undo(self) -> dict:
        if not self.undo_stack:
            raise ValueError("No draft change is available to undo.")
        self.redo_stack.append(deepcopy(self.ensure()))
        self.draft = self.undo_stack.pop()
        self.modified = True
        return self.draft

    def redo(self) -> dict:
        if not self.redo_stack:
            raise ValueError("No draft change is available to redo.")
        self.undo_stack.append(deepcopy(self.ensure()))
        self.draft = self.redo_stack.pop()
        self.modified = True
        return self.draft

    @contextmanager
    def transaction(self):
        """Hold a draft lock from loading through the last save."""
        with self.lock:
            if self.path.exists():
                self.open()
            yield self

    def save(self) -> Path:
        with self.lock:
            atomic_json(self.path, _validate(self.ensure()))
        self.modified = False
        return self.path
