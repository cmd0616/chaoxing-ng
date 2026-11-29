from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path


class AnswerCache:
    """Thread-safe, atomic JSON cache keyed by question title."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        if not self.path.exists():
            self._write({})

    def get(self, question: str) -> str:
        with self._lock:
            return str(self._read().get(question, ""))

    def add(self, question: str, answer: str) -> None:
        if not question or not answer:
            return
        with self._lock:
            data = self._read()
            data[question] = answer
            self._write(data)

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            backup = self.path.with_name(f"{self.path.name}.bak.{int(time.time())}")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            return {}

    def _write(self, data: dict[str, str]) -> None:
        fd, temp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".cache-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
