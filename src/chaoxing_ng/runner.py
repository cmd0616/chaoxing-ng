from __future__ import annotations

import logging
import time
from collections import Counter
from typing import Any

from .client import ChaoxingClient
from .config import Config
from .exceptions import ChaoxingNgError, IncompleteAnswers, WorkClosedError
from .interaction import CancelToken, ConsoleInteractor, Interactor, NullReporter, ProgressReporter
from .models import Chapter, ChapterOutcome, Course, JobInfo, Task, TaskOutcome
from .scheduler import Scheduler
from .tiku.answer_check import answer_to_field, random_answer

logger = logging.getLogger(__name__)


class Runner:
    def __init__(
        self,
        client: ChaoxingClient,
        provider: Any | None = None,
        submit: bool = True,
        not_open_action: str = "retry",
        *,
        config: Config | None = None,
        speed: float = 1.0,
        query_delay: float = 0.0,
        reporter: ProgressReporter | None = None,
        interactor: Interactor | None = None,
        cancel: CancelToken | None = None,
    ):
        self.client = client
        self.config = config
        self.provider = provider
        self.submit = submit
        self.not_open_action = not_open_action
        self.speed = max(1.0, min(2.0, speed))
        self.query_delay = max(0.0, query_delay)
        self.cover_rate = config.cover_rate if config else 0.8
        self.work_redo_enabled = config.work_redo_enabled if config else False
        self.work_max_retries = config.work_max_retries if config else 0
        self.reporter = reporter or NullReporter()
        self.interactor = interactor or ConsoleInteractor()
        self.cancel = cancel or CancelToken()

    def _on_progress(self, done: int, total: int) -> None:
        self.reporter.progress(done, total, "处理章节")

    def run(
        self,
        course_ids: list[str] | None = None,
        chapter_ids: list[str] | None = None,
    ) -> list[ChapterOutcome]:
        self.cancel.check()
        courses = self.client.list_courses()
        if course_ids:
            wanted = set(course_ids)
            courses = [course for course in courses if course.course_id in wanted]
        scheduler = Scheduler(
            self,
            jobs=self.config.jobs if self.config else 1,
            max_tries=self.config.max_tries if self.config else 1,
            retry_interval=self.config.retry_interval if self.config else 0.0,
            notopen_backoff=self.config.notopen_backoff if self.config else 0.0,
            notopen_action=self.not_open_action,
            interactor=self.interactor,
            cancel=self.cancel,
        )
        outcomes = scheduler.run(courses, chapter_ids, on_progress=self._on_progress)
        for outcome in outcomes:
            logger.info("[%s] %s / %s: %s", outcome.status, outcome.course, outcome.chapter, outcome.detail)
        return outcomes

    def run_chapter(self, course: Course, chapter: Chapter) -> ChapterOutcome:
        self.cancel.check()
        try:
            tasks, job_info = self.client.get_tasks(course, chapter)
        except Exception as exc:
            return ChapterOutcome(course.title, chapter.title, "failed", f"读取任务失败: {exc}")

        if job_info.not_open:
            status = "skipped" if self.not_open_action in {"skip", "continue"} else "failed"
            return ChapterOutcome(course.title, chapter.title, status, "章节未开放", not_open=True)

        if not tasks:
            try:
                self.client.visit_chapter(course, chapter)
            except Exception as exc:
                return ChapterOutcome(course.title, chapter.title, "failed", f"访问空章节失败: {exc}")
            return ChapterOutcome(course.title, chapter.title, "success", "无未完成任务")

        if chapter.has_finished_hint:
            logger.info(
                "%s / %s 被平台标记为已完成，但仍有 %d 个未完成任务，继续处理",
                course.title,
                chapter.title,
                len(tasks),
            )

        task_outcomes: list[TaskOutcome] = []
        for task in tasks:
            self.cancel.check()
            task_outcomes.append(self.run_task(course, chapter, task, job_info))
        counts = Counter(item.status for item in task_outcomes)
        if counts["failed"]:
            status = "failed"
        elif counts["skipped"]:
            status = "skipped"
        else:
            status = "success"
        detail = ", ".join(f"{item.status}: {item.detail}" for item in task_outcomes)
        return ChapterOutcome(course.title, chapter.title, status, detail, tuple(task_outcomes))

    def run_task(self, course: Course, chapter: Chapter, task: Task, job_info: JobInfo) -> TaskOutcome:
        self.cancel.check()
        try:
            if task.type == "workid":
                return self._run_work(course, chapter, task, job_info)
            if task.type == "document":
                self.client.complete_document(course, task)
                return TaskOutcome("success", "文档任务点完成")
            if task.type == "read":
                self.client.complete_read(course, task, job_info)
                return TaskOutcome("success", "阅读任务点完成")
            if task.type == "video":
                passed = self.client.complete_video(course, task, self.speed)
                if passed:
                    return TaskOutcome("success", "视频任务点完成")
                return TaskOutcome("skipped", "视频任务未确认完成")
            if task.type == "live":
                passed = self.client.complete_live(course, task, job_info, self.speed)
                if passed:
                    return TaskOutcome("success", "直播任务点完成")
                return TaskOutcome("skipped", "直播任务未确认完成")
            reason = (task.raw or {}).get("reason", "未知任务类型")
            return TaskOutcome("skipped", f"暂不支持: {reason}")
        except Exception as exc:
            return TaskOutcome("failed", str(exc))

    def _provider_available(self) -> bool:
        if self.provider is None or getattr(self.provider, "disabled", False):
            return False
        available = getattr(self.provider, "available", True)
        return bool(available)

    def _run_work(self, course: Course, chapter: Chapter, task: Task, job_info: JobInfo) -> TaskOutcome:
        if not self._provider_available():
            return TaskOutcome("failed", "未配置题库/AI，拒绝把作业标记为完成")
        assert self.provider is not None
        try:
            paper = self.client.get_work_paper(course, task, job_info, chapter.id)
        except PermissionError:
            return TaskOutcome("skipped", "教师未创建完成该测验")
        except WorkClosedError as exc:
            if exc.definitive:
                return TaskOutcome("success", f"题目页确认已提交: {exc}")
            try:
                status, detail = self.client.verify_work_completion(course, task, job_info)
            except Exception as verify_exc:
                return TaskOutcome(
                    "failed",
                    f"无法确认是否完成，拒绝假完成: {exc}; 提交记录查询异常: {verify_exc}",
                )
            if status == "submitted":
                return TaskOutcome("success", f"提交记录确认完成: {detail}")
            if status == "not_submitted":
                return TaskOutcome("failed", f"提交记录确认未完成: {detail}")
            return TaskOutcome("failed", f"无法确认是否完成，拒绝假完成: {exc}; {detail}")
        except Exception as exc:
            return TaskOutcome("failed", f"获取题目失败: {exc}")

        total = len(paper.questions)
        for attempt in range(self.work_max_retries + 1 if self.work_redo_enabled else 1):
            self.cancel.check()
            try:
                raw_answers = self.provider.query_all(paper.questions, delay=self.query_delay)
            except Exception as exc:
                return TaskOutcome("failed", f"题库查询失败: {exc}")
            raw_answers = (raw_answers + [""] * total)[:total]
            found = sum(1 for answer in raw_answers if str(answer).strip())
            coverage = (found / total * 100) if total else 100.0
            manual = bool(getattr(self.provider, "is_manual", False))
            rollback = attempt > 0
            should_submit = self.submit and (
                manual or rollback or coverage >= self.cover_rate * 100
            )

            answers = {
                question.id: answer_to_field(question, raw_answers[index], self.provider)
                for index, question in enumerate(paper.questions)
            }
            sources = {
                question.id: "cover" if answers[question.id].strip() else "random"
                for question in paper.questions
            }
            missing = [question.id for question in paper.questions if not answers[question.id].strip()]
            guessed = 0
            random_fallback = bool(
                getattr(self.config, "random_fallback", False) if self.config else False
            )
            if missing and random_fallback:
                for question in paper.questions:
                    if answers[question.id].strip():
                        continue
                    guess = random_answer(question.options, question.type)
                    if guess:
                        answers[question.id] = guess
                        sources[question.id] = "random"
                        guessed += 1
                missing = [question.id for question in paper.questions if not answers[question.id].strip()]
                if guessed:
                    logger.warning("AI 未找到 %d 题，按配置随机补答", guessed)
            if missing:
                return TaskOutcome(
                    "failed",
                    f"答案不完整，拒绝保存/提交 ({len(missing)}/{total}): {', '.join(missing)}",
                )
            note = f" (随机补答 {guessed} 题)" if guessed else ""
            found = sum(1 for answer in answers.values() if answer.strip())
            coverage = (found / total * 100) if total else 100.0
            should_submit = self.submit and (
                manual or rollback or coverage >= self.cover_rate * 100
            )
            self.cancel.check()
            try:
                message = self.client.submit_work(course, paper, answers, should_submit, sources=sources)
            except IncompleteAnswers as exc:
                return TaskOutcome("failed", str(exc))
            except ChaoxingNgError as exc:
                return TaskOutcome("failed", str(exc))
            except Exception as exc:
                return TaskOutcome("failed", f"提交异常: {exc}")

            if not self.submit:
                return TaskOutcome("skipped", f"--no-submit 模式：仅保存未提交: {message}{note}")
            if not should_submit:
                return TaskOutcome(
                    "skipped",
                    f"题库覆盖率 {coverage:.0f}% 低于 {self.cover_rate * 100:.0f}%，仅保存未提交: {message}{note}",
                )
            if not self.work_redo_enabled:
                return TaskOutcome(
                    "success",
                    f"提交成功: {message} ({total} 题, 覆盖率 {coverage:.0f}%){note}",
                )

            try:
                result = self.client.get_work_result(course, task, job_info, paper)
            except Exception:
                result = None
            if result is None:
                return TaskOutcome("success", f"提交成功但无法复查成绩: {message}")
            if result.all_correct or result.score >= 99.95 or result.unknown > 0:
                return TaskOutcome(
                    "success",
                    f"提交成功: {message} ({total} 题, 成绩 {result.score:.1f})",
                )
            if attempt >= self.work_max_retries:
                return TaskOutcome(
                    "success",
                    f"提交完成但未全对: 成绩 {result.score:.1f}, 错题 {len(result.feedback)}",
                )
            setter = getattr(self.provider, "set_work_feedback", None)
            if callable(setter):
                setter(result.feedback)
            time.sleep(2)
        return TaskOutcome("failed", "作业重做达到上限")


def format_summary(outcomes: list[ChapterOutcome]) -> str:
    counts = Counter(item.status for item in outcomes)
    unfinished = counts["failed"] + counts["skipped"]
    lines = [
        f"汇总: 完成 {counts['success']}, 失败 {counts['failed']}, "
        f"跳过 {counts['skipped']}, 未完成 {unfinished}"
    ]
    if unfinished == 0:
        lines.append("结果: 全部完成")
        return "\n".join(lines)
    lines.append("结果: 存在未完成项")
    lines.append("失败/跳过:")
    for outcome in outcomes:
        if outcome.status != "success":
            lines.append(f"  - {outcome.course} / {outcome.chapter} [{outcome.status}] {outcome.detail}")
    return "\n".join(lines)
