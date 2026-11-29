from chaoxing_ng import learning
from chaoxing_ng.learning import increase_learning_count
from chaoxing_ng.models import Chapter, Course

COURSE = Course(course_id="c1", class_id="k1", cpi="1", title="课程")
CHAPTER = Chapter(id="1", title="章节")


class FakeClient:
    def __init__(self):
        self.setlog_calls = []
        self.heartbeats = 0

    def get_chapters(self, course):
        return [CHAPTER]

    def visit_chapter(self, course, chapter, for_count=False):
        assert for_count
        return '<script src="https://fystat-ans.chaoxing.com/log/setlog?encode=abc"></script>'

    def extract_setlog_url(self, html):
        return "https://fystat-ans.chaoxing.com/log/setlog?encode=abc"

    def send_setlog(self, url):
        self.setlog_calls.append(url)
        return True

    def send_monitor_heartbeat(self, course, chapter):
        self.heartbeats += 1


def test_increase_learning_count_visits_global_target(monkeypatch):
    monkeypatch.setattr(learning.time, "sleep", lambda _: None)
    client = FakeClient()
    count = increase_learning_count(client, COURSE, 3)
    assert count == 3
    assert len(client.setlog_calls) == 3
    assert client.heartbeats == 6


def test_zero_target_does_nothing():
    client = FakeClient()
    assert increase_learning_count(client, COURSE, 0) == 0
    assert client.setlog_calls == []
