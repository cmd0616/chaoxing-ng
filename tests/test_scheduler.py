from chaoxing_ng.models import Chapter, ChapterOutcome, Course
from chaoxing_ng.scheduler import Scheduler

COURSE = Course(course_id="c1", class_id="k1", cpi="1", title="课程")
CHAPTER = Chapter(id="1", title="章节")


class FakeClient:
    def __init__(self, chapters=None):
        self.chapters = chapters if chapters is not None else [CHAPTER]

    def get_chapters(self, course):
        return self.chapters


class FakeRunner:
    def __init__(self, outcomes):
        self.client = FakeClient()
        self.outcomes = list(outcomes)
        self.calls = 0

    def run_chapter(self, course, chapter):
        self.calls += 1
        return self.outcomes.pop(0) if self.outcomes else ChapterOutcome(
            course.title, chapter.title, "success", "完成"
        )


def _not_open():
    return ChapterOutcome("课程", "章节", "skipped", "章节未开放", not_open=True)


def test_retry_stops_at_max_tries():
    runner = FakeRunner([_not_open() for _ in range(10)])
    scheduler = Scheduler(
        runner,
        max_tries=3,
        notopen_backoff=0,
        notopen_action="retry",
    )
    outcomes = scheduler.run([COURSE])
    assert runner.calls == 3
    assert len(outcomes) == 1
    assert outcomes[0].not_open


def test_continue_skips_first_not_open():
    runner = FakeRunner([_not_open()])
    scheduler = Scheduler(runner, max_tries=5, notopen_action="continue")
    outcomes = scheduler.run([COURSE])
    assert runner.calls == 1
    assert outcomes[0].status == "skipped"


def test_ask_skip(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda: "c")
    runner = FakeRunner([_not_open()])
    scheduler = Scheduler(runner, max_tries=5, notopen_action="ask")
    scheduler.run([COURSE])
    assert runner.calls == 1


def test_chapter_filter_limits_tasks():
    chapters = [Chapter(id="1", title="A"), Chapter(id="2", title="B")]
    runner = FakeRunner([])
    runner.client = FakeClient(chapters)
    scheduler = Scheduler(runner, jobs=2, max_tries=1)
    outcomes = scheduler.run([COURSE], ["2"])
    assert len(outcomes) == 1
    assert outcomes[0].chapter == "B"


def test_error_retries_then_stops():
    failure = ChapterOutcome("课程", "章节", "failed", "读题失败")
    runner = FakeRunner([failure] * 10)
    scheduler = Scheduler(runner, max_tries=2, retry_interval=0, notopen_action="retry")
    outcomes = scheduler.run([COURSE])
    assert runner.calls == 2
    assert outcomes[0].status == "failed"
