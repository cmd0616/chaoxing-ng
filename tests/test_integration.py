import json
from urllib.parse import parse_qsl

import httpx

from chaoxing_ng.client import ChaoxingClient
from chaoxing_ng.config import Config
from chaoxing_ng.parser import parse_cookie_string
from chaoxing_ng.runner import Runner, format_summary

COURSE_HTML = """
<div class="course" id="c1" info="info" roleid="1">
  <input class="clazzId" value="k1">
  <input class="courseId" value="course1">
  <a href="/visit?cpi=42&amp;x=1"><span class="course-name" title="测试课程"></span></a>
  <p class="color3" title="老师"></p>
</div>
"""

CHAPTER_HTML = """
<div class="chapter_unit">
  <li><div id="cur123">
    <a class="clicktitle">练习1</a>
    <span class="bntHoverTips">已完成</span>
    <input class="knowledgeJobCount" value="1">
  </div></li>
</div>
"""

CARDS_DATA = {
    "defaults": {"ktoken": "kt", "cpi": "42", "knowledgeid": "123"},
    "attachments": [
        {
            "type": "workid",
            "otherInfo": "nodeId_999-cpi_42",
            "property": {
                "title": "练习1",
                "_jobid": "work-abc",
                "workid": "abc",
            },
            "mid": "m1",
            "enc": "enc1",
            "aid": "a1",
        }
    ],
}

WORK_HTML = """
<form>
  <input name="formToken" value="abc">
  <div class="singleQuesId" data="q1">
    <div class="TiMu" data="0"></div>
    <div class="Zy_TItle">1+1等于几？</div>
    <ul><li aria-label="A.2">A.2</li><li aria-label="B.3">B.3</li></ul>
  </div>
</form>
"""


class FakeProvider:
    available = True
    disabled = False
    is_manual = False
    true_list = []
    false_list = []

    def answer(self, question):
        return "2"

    def query_all(self, questions, delay=0.0):
        return ["2" for _ in questions]


def test_full_run_answers_and_submits_even_when_chapter_marked_finished():
    submitted = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = request.url.path
        if url.endswith("/courselistdata"):
            return httpx.Response(200, text=COURSE_HTML)
        if url.endswith("/visit/interaction"):
            return httpx.Response(200, text="<ul class='file-list'></ul>")
        if url.endswith("/studentcourse"):
            return httpx.Response(200, text=CHAPTER_HTML)
        if url.endswith("/knowledge/cards"):
            return httpx.Response(200, text=f"<script>mArg={json.dumps(CARDS_DATA)};</script>")
        if url.endswith("/api/work"):
            return httpx.Response(200, text=WORK_HTML)
        if url.endswith("/addStudentWorkNew"):
            submitted.update(dict(parse_qsl(request.content.decode(), keep_blank_values=True)))
            return httpx.Response(200, json={"status": True, "msg": "提交成功"})
        return httpx.Response(404, text="unexpected")

    config = Config(cookie="_uid=u1; fid=f1; UID=u1")
    cookies = parse_cookie_string(config.cookie_string)
    http = httpx.Client(transport=httpx.MockTransport(handler), cookies=cookies)
    with ChaoxingClient(config, http_client=http) as client:
        outcomes = Runner(client, provider=FakeProvider(), submit=True).run(["course1"])

    assert len(outcomes) == 1
    assert outcomes[0].status == "success"
    assert submitted["pyFlag"] == ""
    assert submitted["answerq1"] == "A"
    assert "全部完成" in format_summary(outcomes)
