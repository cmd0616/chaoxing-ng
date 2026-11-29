from __future__ import annotations

import time
from abc import ABC, abstractmethod

from ..config import Config
from ..models import Question
from .answer_check import check_answer, judgement_select
from .cache import AnswerCache


class TikuProvider(ABC):
    name = "Tiku"

    def __init__(self, config: Config, cache: AnswerCache | None = None):
        self.config = config
        self.cache = cache or AnswerCache(config.cache_file)
        self.disabled = False
        self.is_manual = False
        self.skip_answer_validation = False
        self.cover_rate = config.cover_rate
        self.submit = config.submit
        self.true_list = config.true_list
        self.false_list = config.false_list
        self.work_feedback: str | list[str] | None = None
        self._last_request = 0.0

    @property
    def submit_params(self) -> str:
        return "" if self.submit else "1"

    @abstractmethod
    def _query(self, question: Question) -> str:
        """Return raw provider answer, or empty string when not found."""

    def query(self, question: Question) -> str:
        if self.disabled:
            return ""
        if not self.work_feedback:
            cached = self.cache.get(question.title)
            if cached:
                return cached
        answer = self._query(question)
        if answer and check_answer(answer, question.type, self):
            self.cache.add(question.title, answer)
            return answer
        return ""

    def query_all(self, questions: list[Question], delay: float = 0.0) -> list[str]:
        results: list[str] = []
        for index, question in enumerate(questions):
            if index and delay:
                time.sleep(delay)
            results.append(self.query(question))
        return results

    def set_work_feedback(self, feedback: str | list[str] | None) -> None:
        self.work_feedback = feedback

    def judgement_select(self, answer: str) -> bool:
        return judgement_select(answer, self.true_list, self.false_list)

    def check(self) -> bool:
        return not self.disabled

    def wait_interval(self, minimum: float) -> None:
        if minimum <= 0:
            return
        elapsed = time.monotonic() - self._last_request
        if elapsed < minimum:
            time.sleep(minimum - elapsed)
        self._last_request = time.monotonic()


class FallbackProvider(TikuProvider):
    name = "TikuFallback"

    def __init__(self, config: Config, providers: list[TikuProvider], cache: AnswerCache | None = None):
        super().__init__(config, cache)
        self.providers = [provider for provider in providers if not provider.disabled]
        self.skip_answer_validation = True
        if not self.providers:
            self.disabled = True

    def _query(self, question: Question) -> str:
        for provider in self.providers:
            try:
                answer = provider.query(question)
            except Exception:
                continue
            if answer:
                return answer
        return ""

    def set_work_feedback(self, feedback: str | list[str] | None) -> None:
        super().set_work_feedback(feedback)
        for provider in self.providers:
            setter = getattr(provider, "set_work_feedback", None)
            if callable(setter):
                setter(feedback)

    def check(self) -> bool:
        return all(provider.check() for provider in self.providers)
