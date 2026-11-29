from urllib.parse import parse_qsl

import httpx
import pytest

from chaoxing_ng.client import ChaoxingClient
from chaoxing_ng.config import Config
from chaoxing_ng.exceptions import IncompleteAnswers
from chaoxing_ng.models import Course, JobInfo, Question, Task, WorkPaper

COURSE = Course(course_id="c1", class_id="k1", cpi="42", title="课程")
PAPER = WorkPaper(
    form={"formToken": "abc"},
    questions=[
        Question(id="q1", title="题1", options="", type="single", type_code="0"),
        Question(id="q2", title="题2", options="", type="judgement", type_code="3"),
    ],
    answer_wqbid="q1,q2,",
)


def _client(handler):
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport, cookies={"_uid": "u1"})
    return ChaoxingClient(Config(), http_client=http)


def test_submit_refuses_incomplete_answers():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"status": True, "msg": "ok"})

    client = _client(handler)
    with pytest.raises(IncompleteAnswers):
        client.submit_work(COURSE, PAPER, {"q1": "苹果"}, True)
    assert calls == []


def test_submit_sends_all_answer_fields():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(dict(parse_qsl(request.content.decode(), keep_blank_values=True)))
        return httpx.Response(200, json={"status": True, "msg": "提交成功"})

    client = _client(handler)
    message = client.submit_work(COURSE, PAPER, {"q1": "苹果", "q2": "正确"}, True)
    assert message == "提交成功"
    assert captured["pyFlag"] == ""
    assert captured["answerq1"] == "苹果"
    assert captured["answertypeq2"] == "3"
    assert captured["answerSourceq1"] == "cover"
    assert captured["answerSourceq2"] == "cover"
    assert captured["answerwqbid"] == "q1,q2,"


def test_duplicate_cookie_names_do_not_break_cookie_access():
    headers = httpx.Headers(
        [
            ("set-cookie", "route=first; Path=/"),
            ("set-cookie", "route=second; Path=/"),
            ("set-cookie", "_uid=u1; Path=/"),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers=headers, text="ok")

    http = httpx.Client(transport=httpx.MockTransport(handler))
    http.get("https://example.com/")
    client = ChaoxingClient(Config(), http_client=http)
    assert client.cookies["route"] == "second"
    assert client.cookies["_uid"] == "u1"


def test_save_mode_allows_empty_answers():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(dict(parse_qsl(request.content.decode(), keep_blank_values=True)))
        return httpx.Response(200, json={"status": True, "msg": "保存成功"})

    client = _client(handler)
    message = client.submit_work(COURSE, PAPER, {"q1": "苹果"}, False)
    assert message == "保存成功"
    assert captured["pyFlag"] == "1"
    assert captured["answerq2"] == ""
    assert captured["answerSourceq2"] == "random"


WORK_HTML = """
<form>
  <input name="workId" value="91">
  <input id="workAnswerId" value="68">
  <div class="singleQuesId" data="q1">
    <div class="TiMu" data="0"></div>
    <div class="Zy_TItle">题1</div>
  </div>
</form>
"""

ANSWERED_DETAIL_HTML = """
<div class="viewBx_tit">
  <h3 class="viewMenuTit">第1次作答</h3>
  <span class="achievement">本次成绩<i>100.0</i>分</span>
</div>
<div class="viewContain">
  <div class="ZyBottom" id="ZyBottom">
    <div class="TiMu singleQuesId" data="1">
      <div class="newZy_TItle">题1</div>
      <div>正确答案：A 我的答案：A</div>
    </div>
  </div>
</div>
"""

EMPTY_DETAIL_HTML = """
<div class="viewBx_tit">
  <h3 class="viewMenuTit">第1次作答</h3>
  <span class="achievement">本次成绩<i>0.0</i>分</span>
</div>
<div class="viewContain">
  <div class="ZyBottom" id="ZyBottom"></div>
</div>
<script>var selector = ".TiMu .stuAnswerArea";</script>
"""


def _record_client(tmp_path, score: str, detail_html: str):
    record_html = f'<span class="viewNum">第1次</span><span class="viewScore">{score}分</span>'

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/api/work"):
            return httpx.Response(200, text=WORK_HTML)
        if path.endswith("/record-list"):
            return httpx.Response(200, text=record_html)
        if path.endswith("/record-detail"):
            assert request.url.params["times"] == "0"
            return httpx.Response(200, text=detail_html)
        return httpx.Response(404, text="unexpected")

    config = Config(work_record_cache_file=tmp_path / "work_records.json")
    http = httpx.Client(transport=httpx.MockTransport(handler), cookies={"_uid": "u1"})
    client = ChaoxingClient(config, http_client=http)
    task = Task(type="workid", jobid="work-abc", title="练习", enc="enc")
    client.get_work_paper(COURSE, task, JobInfo(), "123")
    return client, task, config


def test_work_ids_are_cached_and_record_list_confirms_submission(tmp_path):
    client, task, config = _record_client(tmp_path, "100", ANSWERED_DETAIL_HTML)
    status, detail = client.verify_work_completion(COURSE, task, JobInfo())
    assert status == "submitted"
    assert "成绩 100" in detail
    assert "已确认作答内容" in detail
    cached = config.work_record_cache_file.read_text(encoding="utf-8")
    assert '"workAnswerId": "68"' in cached


def test_zero_score_without_answer_content_is_not_submitted(tmp_path):
    client, task, _ = _record_client(tmp_path, "0.0", EMPTY_DETAIL_HTML)
    status, detail = client.verify_work_completion(COURSE, task, JobInfo())
    assert status == "not_submitted"
    assert "提交记录无作答内容" in detail
    assert "拒绝假完成" in detail


def test_positive_score_without_detail_is_submitted(tmp_path):
    client, task, _ = _record_client(tmp_path, "100", EMPTY_DETAIL_HTML)
    status, detail = client.verify_work_completion(COURSE, task, JobInfo())
    assert status == "submitted"
    assert "成绩 100" in detail
    assert "已确认作答内容" not in detail


def test_work_paper_falls_back_to_empty_jobid_on_403(tmp_path):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/work"):
            calls.append(dict(request.url.params))
            if request.url.params.get("jobid"):
                return httpx.Response(403, text="<title>403</title>")
            return httpx.Response(200, text=WORK_HTML)
        return httpx.Response(404, text="unexpected")

    config = Config(work_record_cache_file=tmp_path / "work_records.json")
    http = httpx.Client(transport=httpx.MockTransport(handler), cookies={"_uid": "u1"})
    client = ChaoxingClient(config, http_client=http)
    task = Task(type="workid", jobid="work-abc", title="练习", enc="enc")
    paper = client.get_work_paper(COURSE, task, JobInfo(), "123")
    assert len(paper.questions) == 1
    assert calls[0]["jobid"] == "work-abc"
    assert calls[-1]["jobid"] == ""


def test_submit_adds_work_id_from_work_relation(tmp_path):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(dict(parse_qsl(request.content.decode(), keep_blank_values=True)))
        return httpx.Response(200, json={"status": True, "msg": "提交成功"})

    config = Config(work_record_cache_file=tmp_path / "work_records.json")
    http = httpx.Client(transport=httpx.MockTransport(handler), cookies={"_uid": "u1"})
    client = ChaoxingClient(config, http_client=http)
    paper = WorkPaper(
        form={"workRelationId": "91", "workAnswerId": "68"},
        questions=[Question(id="q1", title="题1", options="", type="single", type_code="0")],
        answer_wqbid="q1,",
    )
    client.submit_work(COURSE, paper, {"q1": "A"}, True)
    assert captured["workId"] == "91"
    assert captured["answerq1"] == "A"
