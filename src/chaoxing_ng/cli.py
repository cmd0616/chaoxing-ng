from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import typer

from .auth import ensure_login
from .captcha import build_captcha_handler
from .client import ChaoxingClient
from .config import Config, load_config, write_config_template
from .learning import increase_learning_count
from .notification import build_notification
from .runner import Runner, format_summary
from .tiku import build_provider

app = typer.Typer(help="Clean Chaoxing homework automation CLI")
DEFAULT_CONFIG = Path("config.ini")


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _client(config: Config) -> ChaoxingClient:
    client = ChaoxingClient(config)
    ensure_login(client, config)
    handler = build_captcha_handler(
        config,
        "; ".join(f"{key}={value}" for key, value in client.cookies.items()),
    )
    if handler is not None:
        client.captcha_handler = handler
    return client


def _filtered_courses(client: ChaoxingClient, course_ids: list[str]):
    courses = client.list_courses()
    if course_ids:
        wanted = set(course_ids)
        courses = [course for course in courses if course.course_id in wanted]
    return courses


def _execute(
    config_path: Path,
    course_ids: list[str] | None = None,
    no_submit: bool = False,
    chapter_ids: list[str] | None = None,
) -> tuple[bool, str]:
    cfg = load_config(config_path)
    _setup_logging(cfg.log_level)
    provider = build_provider(cfg)
    if cfg.check_llm_connection and provider is not None and not provider.check():
        typer.echo("警告: 题库连接检查失败，仍将尝试运行")

    with _client(cfg) as client:
        submit = cfg.submit and not no_submit
        runner = Runner(
            client,
            provider=provider,
            submit=submit,
            not_open_action=cfg.not_open_action,
            config=cfg,
            speed=cfg.speed,
            query_delay=cfg.query_delay,
        )
        outcomes = runner.run(course_ids or cfg.course_ids, chapter_ids)
        summary = format_summary(outcomes)

        if cfg.add_learning_count:
            for course in _filtered_courses(client, course_ids or cfg.course_ids):
                count = increase_learning_count(client, course, cfg.target_count)
                typer.echo(f"{course.title}: 学习次数增加 {count} 次")
                build_notification(cfg).send(f"chaoxing-ng: {course.title} 学习次数增加完成")

    build_notification(cfg).send(f"chaoxing-ng:\n{summary}")
    typer.echo(summary)
    return all(item.status == "success" for item in outcomes), summary


@app.command()
def init(path: Path = DEFAULT_CONFIG, force: bool = False) -> None:
    """Write a fresh config template."""
    if path.exists() and not force:
        typer.echo(f"{path} 已存在，使用 --force 覆盖")
        raise typer.Exit(code=1)
    write_config_template(path)
    typer.echo(f"已写入 {path}")


@app.command()
def check(config: Path = DEFAULT_CONFIG) -> None:
    """Check login and optional provider connection."""
    cfg = load_config(config)
    _setup_logging(cfg.log_level)
    with _client(cfg) as client:
        typer.echo(f"登录状态: 有效 ({client.get_uid()})")
    provider = build_provider(cfg)
    if provider is not None:
        typer.echo(f"题库连接: {'可用' if provider.check() else '不可用'}")


@app.command("courses")
def courses(config: Path = DEFAULT_CONFIG) -> None:
    """List courses visible to the current account."""
    cfg = load_config(config)
    _setup_logging(cfg.log_level)
    with _client(cfg) as client:
        for course in client.list_courses():
            typer.echo(
                f"{course.course_id}\t{course.class_id}\t{course.cpi}\t{course.title}\t{course.teacher}"
            )


@app.command("chapters")
def chapters(course: str, config: Path = DEFAULT_CONFIG) -> None:
    """List chapters and real remaining tasks for one course."""
    cfg = load_config(config)
    _setup_logging(cfg.log_level)
    with _client(cfg) as client:
        target = next((item for item in client.list_courses() if item.course_id == course), None)
        if target is None:
            typer.echo(f"找不到课程 {course}")
            raise typer.Exit(code=1)
        for chapter in client.get_chapters(target):
            tasks, info = client.get_tasks(target, chapter)
            hint = "平台标记已完成" if chapter.has_finished_hint else "平台标记未完成"
            if info.not_open:
                hint = "章节未开放"
            labels = []
            for task in tasks:
                if task.type == "unsupported":
                    reason = str(task.raw.get("reason", "未知"))
                    labels.append(f"unsupported[{reason}]")
                else:
                    labels.append(f"{task.type}({task.title or task.jobid})")
            typer.echo(
                f"{chapter.id}\t{chapter.title}\t{hint}\t剩余任务 {len(tasks)}: " + ", ".join(labels)
            )


@app.command("run")
def run(
    config: Path = DEFAULT_CONFIG,
    course: list[str] = typer.Option([], "--course", help="courseId; can be repeated"),
    chapter: list[str] = typer.Option([], "--chapter", help="chapterId; can be repeated"),
    no_submit: bool = typer.Option(False, "--no-submit", help="Save answers only"),
) -> None:
    """Run homework answering and completion checks."""
    ok, _ = _execute(config, course, no_submit, chapter)
    if not ok:
        raise typer.Exit(code=1)


@app.command("multi-run")
def multi_run(
    config: list[Path] = typer.Option([], "--config", help="Account config; can be repeated"),
    parallel: bool = typer.Option(False, "--parallel", help="Run accounts concurrently"),
    no_submit: bool = typer.Option(False, "--no-submit", help="Save answers only"),
) -> None:
    """Run multiple account configs with isolated cookies and cache files."""
    configs = list(config)
    if not configs:
        typer.echo("至少提供一个 --config")
        raise typer.Exit(code=1)
    if parallel:
        with ThreadPoolExecutor(max_workers=len(configs)) as pool:
            results = list(pool.map(lambda path: _execute(path, None, no_submit), configs))
    else:
        results = [_execute(path, None, no_submit) for path in configs]
    if not all(ok for ok, _ in results):
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
