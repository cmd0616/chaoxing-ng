from __future__ import annotations

import logging
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from .models import Chapter, ChapterOutcome, Course

if TYPE_CHECKING:
    from .runner import Runner

logger = logging.getLogger(__name__)


class Scheduler:
    """Concurrent chapter runner with bounded retries and not-open policies."""

    def __init__(
        self,
        runner: Runner,
        *,
        jobs: int = 1,
        max_tries: int = 5,
        retry_interval: float = 1.0,
        notopen_backoff: float = 5.0,
        notopen_action: str = "retry",
    ):
        self.runner = runner
        self.jobs = max(1, jobs)
        self.max_tries = max(1, max_tries)
        self.retry_interval = max(0.0, retry_interval)
        self.notopen_backoff = max(0.0, notopen_backoff)
        self.notopen_action = notopen_action if notopen_action in {
            "retry",
            "ask",
            "continue",
            "skip",
            "fail",
        } else "retry"
        self._ask_lock = threading.Lock()

    def run(self, courses: Iterable[Course], chapter_ids: list[str] | None = None) -> list[ChapterOutcome]:
        wanted = set(chapter_ids or [])
        tasks = [
            (course, chapter)
            for course in courses
            for chapter in self.runner.client.get_chapters(course)
            if not wanted or chapter.id in wanted
        ]
        if not tasks:
            return []
        workers = min(self.jobs, len(tasks))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cxng") as pool:
            futures = [pool.submit(self._run_one, course, chapter) for course, chapter in tasks]
            return [future.result() for future in futures]

    def _run_one(self, course: Course, chapter: Chapter) -> ChapterOutcome:
        outcome = ChapterOutcome(course.title, chapter.title, "failed", "未执行")
        for attempt in range(1, self.max_tries + 1):
            try:
                outcome = self.runner.run_chapter(course, chapter)
            except Exception as exc:  # worker must never die with unfinished work
                outcome = ChapterOutcome(course.title, chapter.title, "failed", f"未捕获异常: {exc}")
            if outcome.not_open:
                decision = self._not_open_decision(outcome)
                if decision == "stop":
                    return outcome
                delay = min(self.notopen_backoff * (2 ** (attempt - 1)), 60.0)
                if delay:
                    time.sleep(delay)
                continue
            if outcome.status == "success" or outcome.status == "skipped":
                return outcome
            if attempt >= self.max_tries:
                return outcome
            if self.retry_interval:
                time.sleep(self.retry_interval)
        return outcome

    def _not_open_decision(self, outcome: ChapterOutcome) -> str:
        if self.notopen_action == "continue":
            logger.warning("章节未开放，跳过: %s - %s", outcome.course, outcome.chapter)
            return "stop"
        if self.notopen_action == "skip":
            return "stop"
        if self.notopen_action == "fail":
            return "stop"
        if self.notopen_action == "ask":
            with self._ask_lock:
                logger.warning(
                    "章节未开启: %s - %s，输入 c 跳过，其他键重试",
                    outcome.course,
                    outcome.chapter,
                )
                try:
                    return "stop" if input().strip().lower() == "c" else "retry"
                except (EOFError, KeyboardInterrupt):
                    return "stop"
        return "retry"
