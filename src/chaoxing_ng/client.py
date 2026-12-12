from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from .config import Config
from .exceptions import CancelledError, ChaoxingNgError, IncompleteAnswers, TaskUnsupported, WorkClosedError
from .interaction import CancelToken
from .models import Chapter, Course, JobInfo, Task, WorkPaper, WorkResult
from .parser import (
    parse_cards,
    parse_chapters,
    parse_cookie_string,
    parse_course_folders,
    parse_courses,
    parse_questions,
)
from .tiku.answer_check import normalize_answer_text

logger = logging.getLogger(__name__)

COURSE_LIST_URL = "https://mooc2-ans.chaoxing.com/mooc2-ans/visit/courselistdata"
INTERACTION_URL = "https://mooc2-ans.chaoxing.com/mooc2-ans/visit/interaction"
CHAPTERS_URL = "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/studentcourse"
CARDS_URL = "https://mooc1.chaoxing.com/mooc-ans/knowledge/cards"
WORK_URL = "https://mooc1.chaoxing.com/mooc-ans/api/work"
SUBMIT_URL = "https://mooc1.chaoxing.com/mooc-ans/work/addStudentWorkNew"
RECORD_LIST_URL = "https://mooc1.chaoxing.com/mooc-ans/work/record-list"
RECORD_DETAIL_URL = "https://mooc1.chaoxing.com/mooc-ans/work/record-detail"
DOCUMENT_URL = "https://mooc1.chaoxing.com/ananas/job/document"
READ_URL = "https://mooc1.chaoxing.com/ananas/job/readv2"
STUDY_AJAX_URL = "https://mooc1.chaoxing.com/mooc-ans/mycourse/studentstudyAjax"
VIDEO_STATUS_URL = "https://mooc1.chaoxing.com/ananas/status/{objectid}"
VIDEO_LOG_URL = "https://mooc1.chaoxing.com/mooc-ans/multimedia/log/a/{cpi}/{dtoken}"
LIVE_STATUS_URL = "https://mooc1.chaoxing.com/ananas/live/liveinfo"
LIVE_TIME_URL = "https://zhibo.chaoxing.com/saveTimePc"
MONITOR_URL = "https://detect.chaoxing.com/api/monitor"
SETLOG_SRC_PATTERN = re.compile(r'<script[^>]+src="(https://fystat-ans\.chaoxing\.com/log/setlog[^"]+)"')

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "sec-ch-ua": '"Chromium";v="129", "Not=A?Brand";v="8"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}

SUBMIT_HEADERS = {
    "X-Requested-With": "XMLHttpRequest",
    "Origin": "https://mooc1.chaoxing.com",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
}

VIDEO_HEADERS = {
    "Referer": "https://mooc1.chaoxing.com/ananas/modules/video/index.html?v=2022-0415-1515",
    "User-Agent": DEFAULT_HEADERS["User-Agent"],
}

LIVE_HEADERS = {
    "Referer": "https://mooc1.chaoxing.com/ananas/modules/live/index.html?v=2022-1214-1139",
    "User-Agent": DEFAULT_HEADERS["User-Agent"],
}


class ChaoxingClient:
    def __init__(
        self,
        config: Config,
        http_client: httpx.Client | None = None,
        captcha_handler: Callable[[], bool] | None = None,
    ):
        self.config = config
        self.captcha_handler = captcha_handler
        self.cancel_token: CancelToken | None = None
        self._owns_http = http_client is None
        if http_client is None:
            cookies = parse_cookie_string(config.cookie_string)
            self._http = httpx.Client(
                timeout=config.request_timeout,
                follow_redirects=True,
                headers=DEFAULT_HEADERS,
                cookies=cookies,
            )
        else:
            self._http = http_client
        self._work_ids = self._load_work_ids()

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> ChaoxingClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def cookies(self) -> dict[str, str]:
        return cookies_to_dict(self._http.cookies)

    def set_cookies(self, cookies: dict[str, str]) -> None:
        self._http.cookies.update(cookies)

    def save_cookies(self, path: Path | str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("; ".join(f"{key}={value}" for key, value in self.cookies.items()), encoding="utf-8")

    def get_uid(self) -> str:
        cookies = self.cookies
        return cookies.get("_uid") or cookies.get("UID") or cookies.get("uid") or ""

    def get_fid(self) -> str:
        return self.cookies.get("fid", "")

    def validate_session(self) -> bool:
        if not self.get_uid():
            return False
        try:
            response = self._post(
                COURSE_LIST_URL,
                data={"courseType": 1, "courseFolderId": 0, "query": "", "superstarClass": 0},
                headers={"Referer": INTERACTION_URL},
            )
        except ChaoxingNgError:
            return False
        if response.status_code != 200:
            return False
        final_url = str(response.url).lower()
        if "passport2" in final_url or "login" in final_url:
            return False
        return "passport2.chaoxing.com" not in response.text

    def relogin(self) -> bool:
        from .auth import ensure_login

        try:
            ensure_login(self, self.config)
            return True
        except Exception as exc:
            logger.warning("重新登录失败: %s", exc)
            return False

    def list_courses(self) -> list[Course]:
        headers = {"Referer": INTERACTION_URL + "?moocDomain=https://mooc1-1.chaoxing.com/mooc-ans"}
        response = self._post(
            COURSE_LIST_URL,
            data={"courseType": 1, "courseFolderId": 0, "query": "", "superstarClass": 0},
            headers=headers,
        )
        courses = parse_courses(response.text)

        folders = parse_course_folders(self._get(INTERACTION_URL).text)
        for folder_id in folders:
            response = self._post(
                COURSE_LIST_URL,
                data={"courseType": 1, "courseFolderId": folder_id, "query": "", "superstarClass": 0},
            )
            courses.extend(parse_courses(response.text))

        unique: dict[tuple[str, str], Course] = {}
        for course in courses:
            unique.setdefault((course.course_id, course.class_id), course)
        return list(unique.values())

    def get_chapters(self, course: Course) -> list[Chapter]:
        response = self._get(
            CHAPTERS_URL,
            params={
                "courseid": course.course_id,
                "clazzid": course.class_id,
                "cpi": course.cpi,
                "ut": "s",
            },
        )
        return parse_chapters(response.text)

    def get_tasks(self, course: Course, chapter: Chapter) -> tuple[list[Task], JobInfo]:
        tasks: list[Task] = []
        job_info = JobInfo()
        seen: set[tuple[str, str, str, str, str]] = set()
        base_params = {
            "clazzid": course.class_id,
            "courseid": course.course_id,
            "knowledgeid": chapter.id,
            "ut": "s",
            "cpi": course.cpi,
            "v": "2025-0424-1038-3",
            "mooc2": 1,
        }
        for num in "0123456":
            response = self._get(CARDS_URL, params=dict(base_params, num=num))
            if response.status_code != 200:
                continue
            page_tasks, page_info = parse_cards(response.text)
            if page_info.not_open:
                return [], JobInfo(not_open=True)
            job_info = _merge_job_info(job_info, page_info)
            for task in page_tasks:
                if task.dedup_key in seen:
                    continue
                seen.add(task.dedup_key)
                tasks.append(task)
        return tasks, job_info

    @staticmethod
    def _work_cache_key(course: Course, task: Task) -> str:
        return f"{course.course_id}:{task.jobid}"

    def _load_work_ids(self) -> dict[str, dict[str, str]]:
        try:
            payload = json.loads(self.config.work_record_cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(payload, dict):
            return {}
        return {
            str(key): {str(name): str(value) for name, value in item.items()}
            for key, item in payload.items()
            if isinstance(item, dict)
        }

    def _save_work_ids(self) -> None:
        try:
            self.config.work_record_cache_file.write_text(
                json.dumps(self._work_ids, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            logger.debug("无法写入作业记录 ID 缓存: %s", self.config.work_record_cache_file)

    def _remember_work_ids(self, course: Course, task: Task, html: str) -> None:
        soup = BeautifulSoup(html, "lxml")
        values: dict[str, str] = {}
        for tag in soup.find_all("input"):
            name = tag.get("name") or tag.get("id")
            value = tag.get("value")
            if name in {"workId", "workAnswerId", "cpi"} and value:
                values[str(name)] = str(value)
        self._remember_work_ids_values(course, task, values)

    def _remember_work_ids_from_form(self, course: Course, task: Task, form: dict[str, str]) -> None:
        values = {
            name: str(form[name])
            for name in ("workId", "workAnswerId", "cpi")
            if form.get(name)
        }
        self._remember_work_ids_values(course, task, values)

    def _remember_work_ids_values(self, course: Course, task: Task, values: dict[str, str]) -> None:
        if not values.get("workId") or not values.get("workAnswerId"):
            return
        key = self._work_cache_key(course, task)
        if self._work_ids.get(key) == values:
            return
        self._work_ids[key] = values
        self._save_work_ids()

    def verify_work_completion(
        self, course: Course, task: Task, job_info: JobInfo
    ) -> tuple[str, str]:
        ids = self._work_ids.get(self._work_cache_key(course, task), {})
        work_id = ids.get("workId", "")
        answer_id = ids.get("workAnswerId", "")
        if not work_id or not answer_id:
            return "unknown", "缺少 workId/workAnswerId 缓存"
        base = {
            "courseId": course.course_id,
            "classId": course.class_id,
            "workId": work_id,
            "workAnswerId": answer_id,
            "cpi": ids.get("cpi") or job_info.cpi or course.cpi,
            "api": "1",
            "mooc2": "1",
            "ut": "s",
        }
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self._get(RECORD_LIST_URL, params=base)
                if response.status_code != 200:
                    raise ChaoxingNgError(f"提交记录接口返回 {response.status_code}")
                records = self._parse_work_record_list(response.text)
                if not records:
                    return "not_submitted", "提交记录列表为空"
                times = max(record[0] for record in records)
                score = dict(records).get(times, 0.0)
                detail_response = self._get(
                    RECORD_DETAIL_URL,
                    params=dict(
                        base,
                        times=str(times - 1),
                        isdisplaytable="0",
                        firstHeader="2",
                        isWork="false",
                        workSystem="0",
                        api="1",
                        archive="false",
                        mooc2="1",
                    ),
                )
                if detail_response.status_code != 200:
                    raise ChaoxingNgError(f"提交记录详情接口返回 {detail_response.status_code}")
                has_answers = self._record_detail_has_answers(detail_response.text)
                if score > 0 or has_answers:
                    note = "，已确认作答内容" if has_answers else ""
                    return "submitted", f"第 {times} 次提交，成绩 {score:g}{note}"
                return "not_submitted", f"提交记录无作答内容，成绩 {score:g}，拒绝假完成"
            except ChaoxingNgError as exc:
                last_error = exc
            if attempt < 2:
                time.sleep(1.5)
        return "unknown", f"查询提交记录失败: {last_error}"

    def get_work_paper(self, course: Course, task: Task, job_info: JobInfo, chapter_id: str) -> WorkPaper:
        raw_jobid = task.jobid or ""
        if not raw_jobid:
            raise ChaoxingNgError("作业任务缺少 jobid")
        params = {
            "api": "1",
            "workId": raw_jobid.replace("work-", ""),
            "jobid": raw_jobid,
            "originJobId": raw_jobid,
            "needRedirect": "true",
            "skipHeader": "true",
            "knowledgeid": job_info.knowledgeid or chapter_id,
            "ktoken": job_info.ktoken,
            "cpi": job_info.cpi or course.cpi,
            "ut": "s",
            "clazzId": course.class_id,
            "type": "",
            "enc": task.enc,
            "mooc2": "1",
            "courseid": course.course_id,
        }
        # Some work tasks reject a populated jobid but accept the same page with
        # an empty one (the rendered browser form also leaves jobid blank).
        candidates = (params, dict(params, jobid=""))
        last_error: Exception | None = None
        for candidate in candidates:
            last_error = None
            for attempt in range(self.config.ai_max_retries):
                try:
                    response = self._get(WORK_URL, params=candidate)
                    if response.status_code == 403:
                        raise WorkClosedError("题目接口返回 403")
                    if response.status_code != 200:
                        raise ChaoxingNgError(f"题目接口返回 {response.status_code}")
                    self._remember_work_ids(course, task, response.text)
                    if "正确答案" in response.text and "我的答案" in response.text:
                        raise WorkClosedError("题目页显示作答结果", definitive=True)
                    return parse_questions(response.text)
                except PermissionError:
                    raise
                except WorkClosedError as exc:
                    if exc.definitive:
                        raise
                    last_error = exc
                    break
                except Exception as exc:  # transient HTML/network failures
                    last_error = exc
                    if attempt + 1 < self.config.ai_max_retries:
                        time.sleep(1 + attempt)
        if isinstance(last_error, WorkClosedError):
            raise last_error
        raise ChaoxingNgError(f"获取题目失败: {last_error}")

    def submit_work(
        self,
        course: Course,
        paper: WorkPaper,
        answers: dict[str, str],
        submit: bool,
        sources: dict[str, str] | None = None,
    ) -> str:
        form = dict(paper.form)
        form["answerwqbid"] = paper.answer_wqbid
        form["pyFlag"] = "" if submit else "1"
        if not form.get("workId") and form.get("workRelationId"):
            form["workId"] = form["workRelationId"]
        sources = sources or {}
        for question in paper.questions:
            answer = answers.get(question.id, "")
            source = sources.get(question.id, "cover" if answer.strip() else "random")
            form[question.answer_field] = answer
            form[question.type_field] = question.type_code
            form[f"answerSource{question.id}"] = source

        if submit:
            missing = [q.id for q in paper.questions if not form[q.answer_field].strip()]
            if missing:
                raise IncompleteAnswers(
                    f"答案不完整，缺少 {len(missing)}/{len(paper.questions)} 题: {', '.join(missing)}"
                )

        response = self._post(SUBMIT_URL, data=form, headers=SUBMIT_HEADERS)
        if response.status_code != 200:
            raise ChaoxingNgError(f"提交接口返回 {response.status_code}: {response.text[:200]}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ChaoxingNgError("提交接口返回的不是 JSON") from exc
        if not payload.get("status"):
            raise ChaoxingNgError(f"提交失败: {payload.get('msg', '未知原因')}")
        return str(payload.get("msg", "成功"))

    def get_work_result(
        self,
        course: Course,
        task: Task,
        job_info: JobInfo,
        paper: WorkPaper,
    ) -> WorkResult | None:
        work_id = str(paper.form.get("workId", "") or task.jobid.replace("work-", ""))
        answer_id = str(paper.form.get("workAnswerId", "") or "")
        cpi = str(paper.form.get("cpi", "") or job_info.cpi or course.cpi)
        base = {"courseId": course.course_id, "classId": course.class_id, "workId": work_id, "cpi": cpi}

        records: list[tuple[int, float]] = []
        for attempt in range(5):
            try:
                response = self._get(
                    RECORD_LIST_URL,
                    params=dict(base, workAnswerId=answer_id, api="1", mooc2="1", ut="s"),
                )
                records = self._parse_work_record_list(response.text)
                if records:
                    break
            except ChaoxingNgError:
                pass
            if attempt < 4:
                time.sleep(1.5)

        if not records:
            return self._fallback_work_result(course, task, job_info, cpi)

        times = max(record[0] for record in records)
        score = dict(records).get(times, 0.0)
        try:
            response = self._get(
                RECORD_DETAIL_URL,
                params=dict(
                    base,
                    workAnswerId=answer_id,
                    times=str(times - 1),
                    ut="s",
                    isdisplaytable="0",
                    firstHeader="2",
                    isWork="false",
                    workSystem="0",
                    api="1",
                    archive="false",
                    mooc2="1",
                ),
            )
        except ChaoxingNgError:
            return None
        detail = self._parse_work_record_detail(response.text)
        if not detail:
            return None
        return self._result_from_detail(detail, score, times)

    def _fallback_work_result(
        self,
        course: Course,
        task: Task,
        job_info: JobInfo,
        cpi: str,
    ) -> WorkResult | None:
        try:
            response = self._get(
                WORK_URL,
                params={
                    "api": "1",
                    "workId": task.jobid.replace("work-", ""),
                    "jobid": task.jobid,
                    "originJobId": task.jobid,
                    "needRedirect": "true",
                    "skipHeader": "true",
                    "knowledgeid": job_info.knowledgeid,
                    "ktoken": job_info.ktoken,
                    "cpi": cpi,
                    "ut": "s",
                    "clazzId": course.class_id,
                    "type": "",
                    "enc": task.enc,
                    "mooc2": "1",
                    "courseid": course.course_id,
                },
            )
        except ChaoxingNgError:
            return None
        html = response.text
        if "answerwqbid" in html:
            return WorkResult(all_correct=False, score=0.0)
        if "正确答案" in html and "我的答案" in html:
            detail = self._parse_work_record_detail(html)
            if not detail:
                return None
            match = re.search(r"本次成绩<i>([\d.]+)</i>分", html)
            score = float(match.group(1)) if match else 0.0
            return self._result_from_detail(detail, score, 0)
        return None

    @staticmethod
    def _result_from_detail(detail: list[dict[str, Any]], score: float, times: int) -> WorkResult:
        feedback: list[str] = []
        all_correct = True
        unknown = 0
        for item in detail:
            if not item.get("parse_ok", False):
                unknown += 1
                all_correct = False
                continue
            mine = str(item.get("my_answer") or "").strip()
            correct = str(item.get("correct_answer") or "").strip()
            if normalize_answer_text(mine) != normalize_answer_text(correct):
                all_correct = False
                feedback.append(
                    f"- 题目：{item.get('title', '')}\n"
                    f"  题型：{item.get('type_label', '')}\n"
                    f"  你的上次答案：{mine or '(空)'}\n"
                    f"  正确答案：{correct or '(空)'}"
                )
        return WorkResult(all_correct, score, tuple(feedback), unknown, times)

    @staticmethod
    def _record_detail_has_answers(html: str) -> bool:
        if "正确答案" in html and "我的答案" in html:
            return True
        soup = BeautifulSoup(html, "lxml")
        container = soup.find(id="ZyBottom")
        if container is None:
            return False
        for class_name in ("TiMu", "Zy_TItle", "stuAnswerArea"):
            if container.find(class_=re.compile(rf"(?:^|\s){class_name}(?:\s|$)")):
                return True
        return False

    @staticmethod
    def _parse_work_record_list(html: str) -> list[tuple[int, float]]:
        times = re.findall(r'viewNum">第(\d+)次', html)
        scores = re.findall(r'viewScore">([\d.]+)分', html)
        if len(times) != len(scores):
            scores = ["0"] * len(times)
        return [(int(index), float(score)) for index, score in zip(times, scores, strict=False)]

    @staticmethod
    def _parse_work_record_detail(html: str) -> list[dict[str, Any]]:
        pattern = re.compile(
            r'<div class="TiMu[^"]*singleQuesId" data="(\d+)"[^>]*>(.*?)(?=<div class="TiMu|$)', re.S
        )
        result: list[dict[str, Any]] = []
        for match in pattern.finditer(html):
            question_id, body = match.group(1), match.group(2)
            title_match = re.search(r'newZy_TItle">(.*?)</span>(.*?)</div>', body, re.S)
            if title_match:
                type_label = re.sub(r"<[^>]+>", "", title_match.group(1)).strip()
                title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title_match.group(2))).strip()
            else:
                type_label, title = "", ""

            def extract(label: str, body: str = body) -> str | None:
                for template in (
                    r'{label}[:：]</span>\s*<div class="fl answerCon">\s*(.*?)\s*</div>',
                    r'{label}[:：]\s*</span>\s*<div[^>]*class="[^"]*answerCon[^"]*"[^>]*>\s*(.*?)\s*</div>',
                    r'{label}[:：]\s*</span>\s*<span[^>]*>\s*(.*?)\s*</span>',
                ):
                    found = re.search(template.format(label=label), body, re.S)
                    if found:
                        return re.sub(r"<[^>]+>", "", found.group(1)).strip()
                return None

            mine = extract("我的答案")
            correct = extract("正确答案")
            result.append(
                {
                    "id": question_id,
                    "title": title,
                    "type_label": type_label,
                    "my_answer": mine or "",
                    "correct_answer": correct or "",
                    "parse_ok": mine is not None and correct is not None,
                }
            )
        return result

    def complete_document(self, course: Course, task: Task) -> None:
        knowledgeid = _knowledge_id(task.otherinfo) or str(task.raw.get("property", {}).get("id", ""))
        response = self._get(
            DOCUMENT_URL,
            params={
                "jobid": task.jobid,
                "knowledgeid": knowledgeid,
                "courseid": course.course_id,
                "clazzid": course.class_id,
                "jtoken": task.jtoken,
                "_dc": int(time.time() * 1000),
            },
        )
        if response.status_code != 200:
            raise ChaoxingNgError(f"文档任务点失败: HTTP {response.status_code}")

    def complete_read(self, course: Course, task: Task, job_info: JobInfo) -> None:
        response = self._get(
            READ_URL,
            params={
                "jobid": task.jobid,
                "knowledgeid": job_info.knowledgeid or _knowledge_id(task.otherinfo),
                "jtoken": task.jtoken,
                "courseid": course.course_id,
                "clazzid": course.class_id,
            },
        )
        if response.status_code != 200:
            raise ChaoxingNgError(f"阅读任务点失败: HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            return
        if "status" in payload and not payload["status"]:
            raise ChaoxingNgError(f"阅读任务点失败: {payload.get('msg', '未知原因')}")

    def visit_chapter(self, course: Course, chapter: Chapter, *, for_count: bool = False) -> str:
        params: dict[str, Any] = {
            "courseId": course.course_id,
            "clazzid": course.class_id,
            "chapterId": chapter.id,
            "cpi": course.cpi,
            "mooc2": 1,
        }
        if for_count:
            params.update({"verificationcode": "", "microTopicId": 0, "editorPreview": 0})
        response = self._get(STUDY_AJAX_URL, params=params)
        if response.status_code != 200:
            raise ChaoxingNgError(f"访问章节失败: HTTP {response.status_code}")
        return response.text

    @staticmethod
    def extract_setlog_url(html: str) -> str:
        match = SETLOG_SRC_PATTERN.search(html or "")
        return match.group(1) if match else ""

    def send_setlog(self, url: str) -> bool:
        response = self._get(url)
        return response.status_code == 200

    def send_monitor_heartbeat(self, course: Course, chapter: Chapter) -> None:
        callback = f"jsonp{random.randint(10**20, 10**21 - 1)}"
        referer = (
            f"https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId={chapter.id}"
            f"&courseId={course.course_id}&clazzid={course.class_id}&cpi={course.cpi}&mooc2=1"
        )
        try:
            self._get(
                MONITOR_URL,
                params={
                    "version": int(time.time() * 1000),
                    "refer": "http://i.mooc.chaoxing.com",
                    "from": "",
                    "fid": self.get_fid(),
                    "jsoncallback": callback,
                    "t": int(time.time() * 1000),
                },
                headers={"Referer": referer},
            )
        except ChaoxingNgError:
            logger.debug("monitor heartbeat failed (non-critical)")

    def complete_video(self, course: Course, task: Task, speed: float = 1.0) -> bool:
        if not task.objectid or not task.jobid:
            raise TaskUnsupported("视频任务缺少 objectid/jobid")
        status = self._video_status(task)
        dtoken = str(status.get("dtoken") or "")
        duration = int(status.get("duration") or 0)
        if not dtoken or duration <= 0:
            raise ChaoxingNgError("视频状态无效")

        play_time: float = min(int(task.play_time) // 1000, duration)
        passed, state = self._video_progress(
            course, task, dtoken, duration, duration, isdrag=4, dtype="Video"
        )
        if passed:
            return True

        forbidden_retry = 0
        last_log_time = 0
        last_iter = time.monotonic()
        wait_time = random.uniform(30, 90)
        max_iterations = min(7200, int((duration - play_time) / max(speed, 0.1)) + 240)

        for _ in range(max_iterations):
            self._check_cancelled()
            if play_time - last_log_time >= wait_time or play_time >= duration:
                passed, state = self._video_progress(
                    course, task, dtoken, duration, int(play_time), isdrag=3, dtype="Video"
                )
                if state == 403:
                    if self.captcha_handler and self.captcha_handler():
                        passed, state = self._video_progress(
                            course, task, dtoken, duration, int(play_time), isdrag=3, dtype="Video"
                        )
                    if state == 403:
                        forbidden_retry += 1
                        if forbidden_retry > 2:
                            return False
                        refreshed = self._refresh_video_status(task)
                        if not refreshed:
                            self.relogin()
                            refreshed = self._refresh_video_status(task)
                        if refreshed:
                            dtoken = str(refreshed.get("dtoken") or dtoken)
                            duration = int(refreshed.get("duration") or duration)
                            play_time = int(refreshed.get("playTime") or play_time)
                        time.sleep(random.uniform(2, 4))
                        continue
                if not passed and state != 200:
                    return False
                wait_time = random.uniform(30, 90)
                last_log_time = int(play_time)

            now = time.monotonic()
            play_time = min(duration, play_time + (now - last_iter) * speed)
            last_iter = now
            if passed:
                return True
            time.sleep(1)
        return False

    def _video_status(self, task: Task) -> dict[str, Any]:
        response = self._get(
            VIDEO_STATUS_URL.format(objectid=task.objectid),
            params={"k": self.get_fid(), "flag": "normal"},
            headers=VIDEO_HEADERS,
        )
        try:
            status = response.json()
        except ValueError as exc:
            raise ChaoxingNgError("视频状态接口返回的不是 JSON") from exc
        if status.get("status") != "success":
            raise ChaoxingNgError(f"视频状态接口异常: {status}")
        return status

    def _refresh_video_status(self, task: Task) -> dict[str, Any] | None:
        try:
            status = self._video_status(task)
        except ChaoxingNgError:
            return None
        return status if status.get("dtoken") and status.get("duration") else None

    def _resolve_rt(self, task: Task) -> str:
        if task.rt:
            return task.rt
        match = re.search(r"-rt_([1d])", task.otherinfo or "")
        if match:
            return "0.9" if match.group(1) == "d" else "1"
        return ""

    def _video_progress(
        self,
        course: Course,
        task: Task,
        dtoken: str,
        duration: int,
        playing_time: int,
        *,
        isdrag: int,
        dtype: str = "Video",
        rt: str | None = None,
    ) -> tuple[bool, int]:
        enc = hashlib.md5(
            f"[{course.class_id}][{self.get_uid()}][{task.jobid}][{task.objectid}]"
            f"[{int(playing_time) * 1000}][d_yHJ!$pdA~5][{duration * 1000}][0_{duration}]".encode()
        ).hexdigest()
        params: dict[str, Any] = {
            "clazzId": course.class_id,
            "playingTime": int(playing_time),
            "duration": duration,
            "clipTime": f"0_{duration}",
            "objectId": task.objectid,
            "otherInfo": task.otherinfo,
            "courseId": course.course_id,
            "jobid": task.jobid,
            "userid": self.get_uid(),
            "isdrag": isdrag,
            "view": "pc",
            "enc": enc,
            "dtype": dtype,
            "rt": rt if rt is not None else self._resolve_rt(task),
            "_t": int(time.time() * 1000),
        }
        if task.att_duration:
            params["attDuration"] = task.att_duration
        if task.att_duration_enc:
            params["attDurationEnc"] = task.att_duration_enc
        if task.video_face_capture_enc:
            params["videoFaceCaptureEnc"] = task.video_face_capture_enc

        candidates = [str(params["rt"])] if params["rt"] else ["0.9", "1"]
        response: httpx.Response | None = None
        for candidate in candidates:
            params["rt"] = candidate
            response = self._get(
                VIDEO_LOG_URL.format(cpi=course.cpi, dtoken=dtoken),
                params=params,
                headers=VIDEO_HEADERS,
            )
            if response.status_code != 403:
                break
            if "验证码" in response.text or "validate" in response.text:
                if self.captcha_handler and self.captcha_handler():
                    response = self._get(
                        VIDEO_LOG_URL.format(cpi=course.cpi, dtoken=dtoken),
                        params=params,
                        headers=VIDEO_HEADERS,
                    )
                break
        if response is None:
            return False, 0
        if response.status_code != 200:
            return False, response.status_code
        try:
            return bool(response.json().get("isPassed")), 200
        except ValueError:
            return False, 200

    def complete_live(self, course: Course, task: Task, job_info: JobInfo, speed: float = 1.0) -> bool:
        raw_jobid = task.jobid.replace("work-", "")
        try:
            response = self._get(
                LIVE_STATUS_URL,
                params={
                    "liveid": task.live_id,
                    "userid": job_info.userid or self.get_uid(),
                    "clazzid": job_info.clazzid or course.class_id,
                    "knowledgeid": job_info.knowledgeid,
                    "courseid": course.course_id,
                    "jobid": raw_jobid,
                    "ut": "s",
                },
                headers=LIVE_HEADERS,
            )
            status = response.json()
            duration = int(status.get("temp", {}).get("data", {}).get("duration", 0) or 0)
        except (ChaoxingNgError, ValueError, AttributeError):
            duration = 0
        duration = duration or 30 * 60
        minutes = max(1, (int(duration / max(speed, 0.1)) + 59) // 60)
        for index in range(minutes):
            self._check_cancelled()
            success = self._finish_live_minute(course, task, job_info)
            if not success:
                time.sleep(5)
                success = self._finish_live_minute(course, task, job_info)
            if not success:
                return False
            if index + 1 < minutes:
                time.sleep(59 / max(speed, 0.1))
        return True

    def _finish_live_minute(self, course: Course, task: Task, job_info: JobInfo) -> bool:
        if not task.stream_name or not task.vdoid:
            return False
        response = self._get(
            LIVE_TIME_URL,
            params={
                "streamName": task.stream_name,
                "vdoid": task.vdoid,
                "userId": job_info.userid or self.get_uid(),
                "isStart": 0,
                "t": int(time.time() * 1000),
                "courseId": course.course_id,
            },
            headers=LIVE_HEADERS,
        )
        return response.text.strip() == "@success"

    def _check_cancelled(self) -> None:
        if self.cancel_token is not None and self.cancel_token.cancelled:
            raise CancelledError("任务已取消")

    def _get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self._request("GET", url, **kwargs)

    def _post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self._request("POST", url, **kwargs)

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise ChaoxingNgError(f"网络请求失败 {method} {url}: {exc}") from exc


def cookies_to_dict(cookies: httpx.Cookies) -> dict[str, str]:
    """Flatten cookie jar safely even when duplicate names exist."""
    result: dict[str, str] = {}
    for cookie in cookies.jar:
        result[cookie.name] = cookie.value or ""
    return result


def _merge_job_info(old: JobInfo, new: JobInfo) -> JobInfo:
    return JobInfo(
        ktoken=old.ktoken or new.ktoken,
        mt_enc=old.mt_enc or new.mt_enc,
        defenc=old.defenc or new.defenc,
        cpi=old.cpi or new.cpi,
        qnenc=old.qnenc or new.qnenc,
        knowledgeid=old.knowledgeid or new.knowledgeid,
        userid=old.userid or new.userid,
        clazzid=old.clazzid or new.clazzid,
        not_open=old.not_open or new.not_open,
    )


def _knowledge_id(otherinfo: str) -> str:
    match = re.search(r"nodeId_(.*?)(?:-|$)", otherinfo or "")
    return match.group(1) if match else ""
