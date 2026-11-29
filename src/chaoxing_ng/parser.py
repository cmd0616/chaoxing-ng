from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from bs4 import BeautifulSoup, NavigableString

from .font import FontDecoder
from .models import Chapter, Course, JobInfo, Question, Task, WorkPaper

QUESTION_TYPES = {
    "0": "single",
    "1": "multiple",
    "2": "completion",
    "3": "judgement",
    "4": "shortanswer",
    "6": "shortanswer",
}


def parse_cookie_string(cookie: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for part in cookie.replace("\n", ";").split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"')
        if key:
            result[key] = value
    return result


def parse_courses(html: str) -> list[Course]:
    soup = BeautifulSoup(html, "lxml")
    courses: list[Course] = []
    for node in soup.select("div.course"):
        if node.select_one("a.not-open-tip") or node.select_one("div.not-open-tip"):
            continue
        course_id = _input_value(node, "courseId")
        class_id = _input_value(node, "clazzId")
        if not course_id or not class_id:
            continue
        href = _attr(node.select_one("a"), "href")
        cpi_match = re.search(r"cpi=([^&]+)", href)
        title_node = node.select_one("span.course-name")
        courses.append(
            Course(
                course_id=course_id,
                class_id=class_id,
                cpi=cpi_match.group(1) if cpi_match else "",
                title=_attr(title_node, "title") or _text(title_node),
                teacher=_attr(node.select_one("p.color3"), "title"),
                description=_attr(node.select_one("p.margint10"), "title"),
            )
        )
    return courses


def parse_course_folders(html: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    folders: list[str] = []
    for node in soup.select("ul.file-list > li"):
        folder_id = _attr(node, "fileid")
        if folder_id:
            folders.append(folder_id)
    return folders


def parse_chapters(html: str) -> list[Chapter]:
    soup = BeautifulSoup(html, "lxml")
    chapters: list[Chapter] = []
    for unit in soup.select("div.chapter_unit"):
        for item in unit.find_all("li"):
            node = item.find("div")
            if node is None:
                continue
            match = re.fullmatch(r"cur(\d+)", _attr(node, "id"))
            if match is None:
                continue
            title_node = node.select_one("a.clicktitle")
            if title_node is None:
                continue
            tips = _text(node.select_one("span.bntHoverTips"))
            job_count = 1
            count_node = node.select_one("input.knowledgeJobCount")
            count_value = _attr(count_node, "value")
            if count_value.isdigit():
                job_count = int(count_value)
            chapters.append(
                Chapter(
                    id=match.group(1),
                    title=_text(title_node),
                    job_count=job_count,
                    has_finished_hint="已完成" in tips,
                    need_unlock="解锁" in tips,
                )
            )
    return chapters


def extract_cards_json(html: str) -> dict[str, Any]:
    match = re.search(r"mArg\s*=\s*\{", html)
    if match is None:
        return {}
    brace = match.end() - 1
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace, len(html)):
        char = html[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(html[brace : index + 1])
    return {}


def parse_cards(html: str) -> tuple[list[Task], JobInfo]:
    if "章节未开放" in html:
        return [], JobInfo(not_open=True)
    data = extract_cards_json(html)
    if not data:
        return [], JobInfo()
    defaults = data.get("defaults") or {}
    job_info = JobInfo(
        ktoken=str(defaults.get("ktoken", "")),
        mt_enc=str(defaults.get("mtEnc", "")),
        defenc=str(defaults.get("defenc", "")),
        cpi=str(defaults.get("cpi", "")),
        qnenc=str(defaults.get("qnenc", "")),
        knowledgeid=str(defaults.get("knowledgeid", "")),
        userid=str(defaults.get("userid", "")),
        clazzid=str(defaults.get("clazzId", "")),
    )
    tasks = parse_tasks(data.get("attachments") or [])
    return tasks, job_info


def parse_tasks(cards: Iterable[dict[str, Any]]) -> list[Task]:
    tasks: list[Task] = []
    for card in cards:
        if not isinstance(card, dict):
            continue
        passed_hint = bool(card.get("isPassed"))

        def add(task: Task, passed: bool = passed_hint) -> None:
            task.passed_hint = passed
            tasks.append(task)

        card_type = str(card.get("type") or "").lower()
        prop = card.get("property") or {}
        title = str(prop.get("title") or prop.get("name") or "")
        jobid = _jobid(card, prop)
        otherinfo = str(card.get("otherInfo") or "").split("&")[0]

        if card.get("job") is None:
            if card_type == "workid":
                task = _work_task(card, prop, title, jobid, otherinfo)
            elif card_type == "read":
                task = _read_task(card, title, jobid, otherinfo)
            elif card_type == "video":
                task = _video_task(card, prop, title, jobid, otherinfo)
            elif card_type == "document":
                task = _document_task(card, prop, title, jobid, otherinfo)
            elif _is_live(card_type, prop):
                task = _live_task(card, prop, title, jobid, otherinfo)
            else:
                task = _unsupported(card, title, f"无 job 字段的未知卡片: {card_type or '空类型'}")
            add(task)
            continue

        if _is_live(card_type, prop):
            add(_live_task(card, prop, title, jobid, otherinfo))
        elif card_type == "video":
            add(_video_task(card, prop, title, jobid, otherinfo))
        elif card_type == "document":
            add(_document_task(card, prop, title, jobid, otherinfo))
        elif card_type == "read":
            add(_read_task(card, title, jobid, otherinfo))
        elif card_type == "workid":
            add(_work_task(card, prop, title, jobid, otherinfo))
        else:
            add(_unsupported(card, title, f"未知任务类型: {card_type or '空类型'}"))
    return tasks


def _work_task(card, prop, title, jobid, otherinfo) -> Task:
    if not jobid:
        return _unsupported(card, title, "workid 卡片缺少 jobid")
    return Task(
        type="workid",
        jobid=jobid,
        title=title,
        otherinfo=otherinfo,
        mid=str(card.get("mid", "")),
        enc=str(card.get("enc", "")),
        aid=str(card.get("aid", "")),
        raw=card,
    )


def _read_task(card, title, jobid, otherinfo) -> Task:
    return Task(
        type="read",
        jobid=jobid,
        title=title,
        otherinfo=otherinfo,
        jtoken=str(card.get("jtoken", "")),
        mid=str(card.get("mid", "")),
        enc=str(card.get("enc", "")),
        aid=str(card.get("aid", "")),
        raw=card,
    )


def _video_task(card, prop, title, jobid, otherinfo) -> Task:
    if not jobid or not card.get("mid"):
        return _unsupported(card, title, "视频卡片缺少 mid/jobid")
    return Task(
        type="video",
        jobid=jobid,
        title=title,
        otherinfo=otherinfo,
        mid=str(card.get("mid", "")),
        objectid=str(card.get("objectId") or prop.get("objectid") or ""),
        play_time=int(card.get("playTime") or 0),
        rt=str(prop.get("rt", "")),
        att_duration=str(card.get("attDuration", "")),
        att_duration_enc=str(card.get("attDurationEnc", "")),
        video_face_capture_enc=str(card.get("videoFaceCaptureEnc", "")),
        raw=card,
    )


def _document_task(card, prop, title, jobid, otherinfo) -> Task:
    if not jobid or not card.get("jtoken"):
        return _unsupported(card, title, "文档卡片缺少 jobid/jtoken")
    return Task(
        type="document",
        jobid=jobid,
        title=title,
        otherinfo=otherinfo,
        jtoken=str(card.get("jtoken", "")),
        mid=str(card.get("mid", "")),
        enc=str(card.get("enc", "")),
        aid=str(card.get("aid", "")),
        objectid=str(prop.get("objectid", "")),
        raw=card,
    )


def _live_task(card, prop, title, jobid, otherinfo) -> Task:
    return Task(
        type="live",
        jobid=jobid or str(prop.get("_jobid", "")),
        title=title,
        otherinfo=otherinfo,
        live_id=str(prop.get("liveId", "")),
        stream_name=str(prop.get("streamName", "")),
        vdoid=str(prop.get("vdoid", "")),
        raw=card,
    )


def parse_questions(html: str) -> WorkPaper:
    if "教师未创建完成该测验" in html:
        raise PermissionError("教师未创建完成该测验")

    soup = BeautifulSoup(html, "lxml")
    form = soup.find("form")
    if form is None:
        raise ValueError("题目页面没有表单")

    decoder = FontDecoder(html)
    form_data: dict[str, str] = {}
    for input_tag in form.find_all("input"):
        name = _attr(input_tag, "name")
        # Match the original decoder: only lowercase per-question fields are answers.
        # CamelCase fields such as workAnswerId are required by the submit endpoint.
        if not name or "answer" in name:
            continue
        form_data[name] = _attr(input_tag, "value")

    questions: list[Question] = []
    for node in form.find_all("div", class_="singleQuesId"):
        question_id = _attr(node, "data")
        type_node = node.find("div", class_="TiMu")
        type_code = _attr(type_node, "data")
        title = _node_text(node.select_one("div.Zy_TItle"), decoder)
        option_list = node.find("ul")
        options = sorted(
            filter(
                None,
                (
                    normalize_answer(_node_text(option, decoder))
                    for option in (option_list.find_all("li") if option_list else [])
                ),
            )
        )
        if not question_id:
            continue
        questions.append(
            Question(
                id=question_id,
                title=title,
                options="\n".join(options),
                type=QUESTION_TYPES.get(type_code, "unknown"),
                type_code=type_code,
            )
        )

    if not questions:
        raise ValueError("题目页面没有解析到题目")

    return WorkPaper(
        form=form_data,
        questions=questions,
        answer_wqbid=",".join(question.id for question in questions) + ",",
    )


def _jobid(card: dict[str, Any], prop: dict[str, Any]) -> str:
    return str(card.get("jobid") or prop.get("_jobid") or prop.get("workid") or "")


def _unsupported(card: dict[str, Any], title: str, reason: str) -> Task:
    return Task(
        type="unsupported",
        jobid=str(card.get("jobid") or ""),
        title=title or reason,
        otherinfo=str(card.get("otherInfo") or ""),
        raw={"reason": reason, "card": card},
    )


def _is_live(card_type: str, prop: dict[str, Any]) -> bool:
    prop_type = str(prop.get("type") or "").lower()
    resource_type = str(prop.get("resourceType") or "").lower()
    return (
        "live" in card_type
        or "live" in prop_type
        or "live" in resource_type
        or prop.get("liveId") is not None
        or prop.get("streamName") is not None
        or prop.get("vdoid") is not None
    )


def _input_value(node: Any, name: str) -> str:
    return _attr(node.select_one(f"input.{name}"), "value")


def _attr(node: Any, name: str) -> str:
    if node is None:
        return ""
    value = node.get(name, "")
    if isinstance(value, list | tuple):
        return str(value[0]) if value else ""
    return str(value)


def _text(node: Any) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", "", node.get_text())


def _node_text(node: Any, decoder: FontDecoder) -> str:
    if node is None:
        return ""
    parts: list[str] = []
    for item in node.descendants:
        if isinstance(item, NavigableString):
            parts.append(str(item))
        elif getattr(item, "name", "") == "img":
            parts.append(f'<img src="{_attr(item, "src")}">')
    text = re.sub(r"[\r\t\n]", "", "".join(parts))
    return decoder.decode(text).strip()


def normalize_answer(value: str) -> str:
    value = value.strip()
    if value.endswith("选择"):
        value = value[:-2].rstrip()
    return value
