from __future__ import annotations

import logging
import time

from .client import ChaoxingClient
from .exceptions import CancelledError
from .models import Course

logger = logging.getLogger(__name__)


def increase_learning_count(client: ChaoxingClient, course: Course, target_count: int) -> int:
    """Increase chapter visit count; target_count is a global visit count."""
    if target_count <= 0:
        return 0
    chapters = client.get_chapters(course)
    total = 0
    consecutive_failures = 0
    while total < target_count:
        cancel = getattr(client, "cancel_token", None)
        if cancel is not None and cancel.cancelled:
            raise CancelledError("任务已取消")
        for chapter in chapters:
            if total >= target_count:
                break
            try:
                html = client.visit_chapter(course, chapter, for_count=True)
                setlog_url = client.extract_setlog_url(html)
                if not setlog_url or not client.send_setlog(setlog_url):
                    raise RuntimeError("setlog 未返回成功")
                consecutive_failures = 0
            except Exception as exc:
                consecutive_failures += 1
                logger.warning("章节访问失败 %s: %s", chapter.title, exc)
                if consecutive_failures >= 10:
                    logger.error("连续 10 次访问失败，停止学习次数增加")
                    return total
                continue
            client.send_monitor_heartbeat(course, chapter)
            time.sleep(30)
            client.send_monitor_heartbeat(course, chapter)
            total += 1
    return total
