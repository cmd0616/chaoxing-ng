"""Headless execution engine shared by the CLI and the GUI.

Everything here is UI-free: status goes to a ``ProgressReporter``, human
decisions go to an ``Interactor``, and cancellation goes through a
``CancelToken``.  The CLI passes silent/console adapters; the GUI passes Qt
adapters.  This is the single place where a run is assembled.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from .auth import ensure_login
from .captcha import build_captcha_handler
from .client import ChaoxingClient
from .config import Config
from .interaction import CancelToken, ConsoleInteractor, Interactor, NullReporter, ProgressReporter
from .learning import increase_learning_count
from .models import ChapterOutcome, Course
from .notification import build_notification
from .runner import Runner, format_summary
from .tiku import build_provider

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExecuteResult:
    ok: bool
    summary: str
    outcomes: tuple[ChapterOutcome, ...]
    learning_counts: tuple[tuple[str, int], ...] = ()


def _filtered_courses(client: ChaoxingClient, course_ids: list[str] | None) -> list[Course]:
    courses = client.list_courses()
    if course_ids:
        wanted = set(course_ids)
        courses = [course for course in courses if course.course_id in wanted]
    return courses


def build_client(
    config: Config,
    interactor: Interactor | None = None,
    cancel: CancelToken | None = None,
) -> ChaoxingClient:
    cancel = cancel or CancelToken()
    interactor = interactor or ConsoleInteractor()
    cancel.check()
    client = ChaoxingClient(config)
    ensure_login(client, config)
    cancel.check()
    handler = build_captcha_handler(
        config,
        "; ".join(f"{key}={value}" for key, value in client.cookies.items()),
        manual_input=interactor.ask_captcha,
    )
    if handler is not None:
        client.captcha_handler = handler
    client.cancel_token = cancel
    return client


def execute(
    config: Config,
    *,
    reporter: ProgressReporter | None = None,
    interactor: Interactor | None = None,
    cancel: CancelToken | None = None,
    course_ids: list[str] | None = None,
    chapter_ids: list[str] | None = None,
    no_submit: bool = False,
) -> ExecuteResult:
    """Run one account. Raises ``CancelledError`` when ``cancel`` is set."""
    reporter = reporter or NullReporter()
    interactor = interactor or ConsoleInteractor()
    cancel = cancel or CancelToken()
    cancel.check()

    provider = build_provider(config, interactor=interactor)
    if config.check_llm_connection and provider is not None and not provider.check():
        reporter.log("WARNING", "题库连接检查失败，仍将尝试运行")

    selected_courses = course_ids or list(config.course_ids)
    reporter.log("INFO", f"正在登录（{config.username_effective or 'cookie'}）...")
    learning_counts: list[tuple[str, int]] = []
    with build_client(config, interactor, cancel) as client:
        reporter.log("INFO", "登录成功，正在加载课程与章节...")
        cancel.check()
        submit = config.submit and not no_submit
        runner = Runner(
            client,
            provider=provider,
            submit=submit,
            not_open_action=config.not_open_action,
            config=config,
            speed=config.speed,
            query_delay=config.query_delay,
            reporter=reporter,
            interactor=interactor,
            cancel=cancel,
        )
        reporter.progress(0, 0, "处理章节")
        outcomes = runner.run(selected_courses, chapter_ids)
        cancel.check()
        summary = format_summary(outcomes)
        reporter.log("INFO", summary)
        reporter.progress(len(outcomes), len(outcomes), "完成")

        if config.add_learning_count:
            reporter.log("INFO", "正在增加学习次数...")
            for course in _filtered_courses(client, selected_courses):
                cancel.check()
                count = increase_learning_count(client, course, config.target_count)
                learning_counts.append((course.title, count))
                reporter.log("INFO", f"{course.title}: 学习次数增加 {count} 次")

    build_notification(config).send(f"chaoxing-ng:\n{summary}")
    return ExecuteResult(
        ok=all(item.status == "success" for item in outcomes),
        summary=summary,
        outcomes=tuple(outcomes),
        learning_counts=tuple(learning_counts),
    )
