import httpx

from chaoxing_ng import client as client_module
from chaoxing_ng.client import ChaoxingClient
from chaoxing_ng.config import Config
from chaoxing_ng.models import Course, Task

COURSE = Course(course_id="c1", class_id="k1", cpi="42", title="课程")
TASK = Task(
    type="video",
    jobid="job1",
    objectid="obj1",
    otherinfo="nodeId_999-cpi_42",
    play_time=5000,
)


def test_video_loop_logs_progress_until_passed(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "/ananas/status/" in request.url.path:
            return httpx.Response(200, json={"status": "success", "dtoken": "dt", "duration": 10})
        if "/multimedia/log/" in request.url.path:
            calls.append(dict(request.url.params))
            return httpx.Response(200, json={"isPassed": len(calls) >= 2})
        return httpx.Response(404)

    monkeypatch.setattr(client_module.random, "uniform", lambda _a, _b: 0.0)
    monkeypatch.setattr(client_module.time, "sleep", lambda _: None)
    http = httpx.Client(transport=httpx.MockTransport(handler), cookies={"_uid": "u1", "fid": "f1"})
    client = ChaoxingClient(Config(), http_client=http)

    assert client.complete_video(COURSE, TASK, speed=1.0) is True
    assert len(calls) >= 2
    assert calls[0]["isdrag"] == "4"
    assert calls[1]["isdrag"] == "3"
    assert calls[1]["playingTime"] == "5"
