from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Course:
    course_id: str
    class_id: str
    cpi: str
    title: str
    teacher: str = ""
    description: str = ""

    @property
    def key(self) -> str:
        return self.course_id


@dataclass(frozen=True)
class Chapter:
    id: str
    title: str
    job_count: int = 1
    has_finished_hint: bool = False
    need_unlock: bool = False


@dataclass
class Task:
    type: str
    jobid: str = ""
    title: str = ""
    otherinfo: str = ""
    mid: str = ""
    enc: str = ""
    aid: str = ""
    jtoken: str = ""
    objectid: str = ""
    play_time: int = 0
    rt: str = ""
    att_duration: str = ""
    att_duration_enc: str = ""
    video_face_capture_enc: str = ""
    live_id: str = ""
    stream_name: str = ""
    vdoid: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    passed_hint: bool = False

    @property
    def dedup_key(self) -> tuple[str, str, str, str, str]:
        return self.type, self.jobid, self.mid, self.title, str(self.raw.get("reason", ""))


@dataclass(frozen=True)
class JobInfo:
    ktoken: str = ""
    mt_enc: str = ""
    defenc: str = ""
    cpi: str = ""
    qnenc: str = ""
    knowledgeid: str = ""
    userid: str = ""
    clazzid: str = ""
    not_open: bool = False


@dataclass
class Question:
    id: str
    title: str
    options: str
    type: str
    type_code: str = ""
    answer: str = ""
    source: str = ""

    @property
    def option_lines(self) -> list[str]:
        """Options with a leading choice letter stripped, blank lines removed."""
        return [
            re.sub(r"^[A-Za-z][\.、:：\)）]?\s*", "", line)
            for line in self.options.splitlines()
            if line.strip()
        ]

    @property
    def answer_field(self) -> str:
        return f"answer{self.id}"

    @property
    def type_field(self) -> str:
        return f"answertype{self.id}"


@dataclass
class WorkPaper:
    form: dict[str, str]
    questions: list[Question]
    answer_wqbid: str = ""


@dataclass(frozen=True)
class TaskOutcome:
    status: str  # success | failed | skipped
    detail: str


@dataclass(frozen=True)
class WorkResult:
    all_correct: bool
    score: float
    feedback: tuple[str, ...] = ()
    unknown: int = 0
    times: int = 0


@dataclass(frozen=True)
class ChapterOutcome:
    course: str
    chapter: str
    status: str  # success | failed | skipped
    detail: str
    task_details: tuple[TaskOutcome, ...] = ()
    not_open: bool = False
