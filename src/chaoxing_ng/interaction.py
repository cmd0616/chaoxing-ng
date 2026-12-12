"""UI-independent interaction contracts shared by the CLI, engine and GUI.

The automation core used to call ``input()`` directly, which made it impossible
to host in a GUI: a modal question would block the worker thread with no way to
answer it.  All user-facing prompts now go through :class:`Interactor`, and all
status output through :class:`ProgressReporter`.  Each frontend provides its own
implementation, so the engine never imports UI code.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .exceptions import CancelledError
from .models import Question


@runtime_checkable
class ProgressReporter(Protocol):
    """Receives status lines and progress updates from the engine."""

    def log(self, level: str, message: str) -> None:
        """Receive a message. ``level`` is DEBUG/INFO/WARNING/ERROR."""

    def progress(self, done: int, total: int, stage: str) -> None:
        """Receive progress for the current stage (``total == 0`` = unknown)."""


@runtime_checkable
class Interactor(Protocol):
    """Receives the few decisions that need a human."""

    def ask_not_open(self, course: str, chapter: str) -> bool:
        """Return True to retry a locked chapter, False to skip it."""

    def ask_question(self, question: Question) -> str:
        """Return the answer to one question in manual mode."""

    def ask_answers(self, questions: list[Question], separator: str = ";") -> list[str]:
        """Return answers for a batch of questions, in the same order."""

    def ask_captcha(self, image: bytes) -> str:
        """Return the captcha text for ``image`` (PNG bytes), or '' to skip."""


class NullReporter:
    """Silent reporter. The CLI keeps its own logging configuration."""

    def log(self, level: str, message: str) -> None:
        return None

    def progress(self, done: int, total: int, stage: str) -> None:
        return None


class ConsoleInteractor:
    """Default interactor that preserves the original CLI ``input()`` flow."""

    def ask_not_open(self, course: str, chapter: str) -> bool:
        try:
            return input().strip().lower() != "c"
        except (EOFError, KeyboardInterrupt):
            return False

    def ask_question(self, question: Question) -> str:
        options = "\n".join(question.option_lines)
        prompt = f"题目：{question.title}" + (f"\n选项：\n{options}" if options else "") + "\n答案："
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return ""

    def ask_answers(self, questions: list[Question], separator: str = ";") -> list[str]:
        prompt = "\n".join(f"{index + 1}. {question.title}" for index, question in enumerate(questions))
        try:
            raw = input(f"请按顺序输入答案，用 {separator!r} 分隔：\n{prompt}\n答案：")
        except (EOFError, KeyboardInterrupt):
            return ["" for _ in questions]
        answers = [part.strip() for part in raw.split(separator) if part.strip()]
        return answers[: len(questions)] + [""] * max(0, len(questions) - len(answers))

    def ask_captcha(self, image: bytes) -> str:
        return ""


class CancelToken:
    """Cooperative cancellation token checked at safe points in the engine."""

    def __init__(self) -> None:
        self._cancelled = False

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def cancel(self) -> None:
        self._cancelled = True

    def check(self) -> None:
        if self._cancelled:
            raise CancelledError("任务已取消")
