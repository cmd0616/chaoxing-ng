"""Qt adapters that bridge the headless engine to the GUI thread."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot

from ..config import Config
from ..engine import build_client, execute
from ..exceptions import CancelledError
from ..interaction import CancelToken
from ..models import Chapter, Question
from .dialogs import BatchAnswerDialog, CaptchaDialog, ManualAnswerDialog, NotOpenDialog

logger = logging.getLogger(__name__)


class _Answer:
    """A thread-safe one-shot answer slot."""

    def __init__(self) -> None:
        self.value: Any = None
        self._event = threading.Event()

    def set(self, value: Any) -> None:
        self.value = value
        self._event.set()

    def wait(self) -> Any:
        self._event.wait()
        return self.value


class QtReporter(QObject):
    """Pushes log lines and progress to the GUI thread via signals."""

    message = Signal(str, str)
    progressed = Signal(int, int, str)

    def log(self, level: str, message: str) -> None:
        self.message.emit(level, message)

    def progress(self, done: int, total: int, stage: str) -> None:
        self.progressed.emit(done, total, stage)


class LogBridge(logging.Handler):
    """Forwards every project log record into a QtReporter."""

    def __init__(self, reporter: QtReporter) -> None:
        super().__init__()
        self._reporter = reporter
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._reporter.log(record.levelname, self.format(record))
        except Exception:
            self.handleError(record)


class QtInteractor(QObject):
    """Implements Interactor with modal dialogs on the GUI thread."""

    not_open_requested = Signal(object, str, str)
    question_requested = Signal(object, object)
    answers_requested = Signal(object, object, str)
    captcha_requested = Signal(object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._skip_all_not_open = False
        self.not_open_requested.connect(self._handle_not_open)
        self.question_requested.connect(self._handle_question)
        self.answers_requested.connect(self._handle_answers)
        self.captcha_requested.connect(self._handle_captcha)

    def ask_not_open(self, course: str, chapter: str) -> bool:
        with self._lock:
            if self._skip_all_not_open:
                return False
            holder = _Answer()
            self.not_open_requested.emit(holder, course, chapter)
            choice = holder.wait()
            if choice == "skip_all":
                self._skip_all_not_open = True
                return False
            return choice == "retry"

    def ask_question(self, question: Question) -> str:
        with self._lock:
            holder = _Answer()
            self.question_requested.emit(holder, question)
            return str(holder.wait() or "")

    def ask_answers(self, questions: list[Question], separator: str = ";") -> list[str]:
        with self._lock:
            holder = _Answer()
            self.answers_requested.emit(holder, questions, separator)
            answers = holder.wait() or []
            return list(answers)

    def ask_captcha(self, image: bytes) -> str:
        with self._lock:
            holder = _Answer()
            self.captcha_requested.emit(holder, image)
            return str(holder.wait() or "")

    @Slot(object, str, str)
    def _handle_not_open(self, holder: _Answer, course: str, chapter: str) -> None:
        dialog = NotOpenDialog(course, chapter)
        dialog.exec()
        holder.set(dialog.choice)

    @Slot(object, object)
    def _handle_question(self, holder: _Answer, question: Question) -> None:
        dialog = ManualAnswerDialog(question)
        holder.set(dialog.answer() if dialog.exec() else "")

    @Slot(object, object, str)
    def _handle_answers(self, holder: _Answer, questions: list[Question], separator: str) -> None:
        dialog = BatchAnswerDialog(questions, separator)
        if dialog.exec():
            holder.set(dialog.answers(len(questions)))
        else:
            holder.set(["" for _ in questions])

    @Slot(object, object)
    def _handle_captcha(self, holder: _Answer, image: bytes) -> None:
        dialog = CaptchaDialog(image)
        holder.set(dialog.code() if dialog.exec() else "")


@dataclass(frozen=True)
class RunJob:
    label: str
    config: Config
    course_ids: tuple[str, ...] = ()
    chapter_ids: tuple[str, ...] = ()


class RunWorker(QThread):
    """Runs one or more accounts off the GUI thread."""

    account_started = Signal(str)
    account_done = Signal(str, object)
    failed = Signal(str)
    cancelled = Signal()
    all_done = Signal()

    def __init__(
        self,
        jobs: list[RunJob],
        reporter: QtReporter,
        interactor: QtInteractor,
        no_submit: bool = False,
        parallel: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.jobs = jobs
        self.reporter = reporter
        self.interactor = interactor
        self.no_submit = no_submit
        self.parallel = parallel
        self.cancel_token = CancelToken()

    def stop(self) -> None:
        self.cancel_token.cancel()

    def _run_job(self, job: RunJob) -> None:
        self.cancel_token.check()
        self.account_started.emit(job.label)
        result = execute(
            job.config,
            reporter=self.reporter,
            interactor=self.interactor,
            cancel=self.cancel_token,
            course_ids=list(job.course_ids) or None,
            chapter_ids=list(job.chapter_ids) or None,
            no_submit=self.no_submit,
        )
        self.account_done.emit(job.label, result)

    def run(self) -> None:
        try:
            if self.parallel and len(self.jobs) > 1:
                with ThreadPoolExecutor(max_workers=len(self.jobs)) as pool:
                    list(pool.map(self._run_job, self.jobs))
            else:
                for job in self.jobs:
                    self._run_job(job)
        except CancelledError:
            self.cancelled.emit()
        except Exception as exc:  # surface unexpected errors instead of dying silently
            logger.exception("运行失败")
            self.failed.emit(str(exc))
        finally:
            self.all_done.emit()


class CourseProbe(QThread):
    """Loads courses/chapters for the tree view without blocking the UI."""

    loaded = Signal(object, str)

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config

    def run(self) -> None:
        try:
            with build_client(self.config) as client:
                courses = client.list_courses()
                chapters: dict[str, list[Chapter]] = {}
                for course in courses:
                    chapters[course.course_id] = client.get_chapters(course)
            self.loaded.emit((courses, chapters), "")
        except Exception as exc:
            self.loaded.emit(None, str(exc))


class ConnectionProbe(QThread):
    """Checks login and optional provider connectivity."""

    finished_probe = Signal(str)

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config

    def run(self) -> None:
        try:
            with build_client(self.config) as client:
                uid = client.get_uid()
            self.finished_probe.emit(f"登录有效（UID: {uid or '未知'}）")
        except Exception as exc:
            self.finished_probe.emit(f"登录失败: {exc}")
