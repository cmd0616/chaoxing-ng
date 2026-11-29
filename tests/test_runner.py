from chaoxing_ng.config import Config
from chaoxing_ng.exceptions import WorkClosedError
from chaoxing_ng.models import (
    Chapter,
    ChapterOutcome,
    Course,
    JobInfo,
    Question,
    Task,
    WorkPaper,
)
from chaoxing_ng.runner import Runner, format_summary

COURSE = Course(course_id="c1", class_id="k1", cpi="42", title="课程")
CHAPTER = Chapter(id="123", title="练习1", has_finished_hint=True)
WORK_TASK = Task(type="workid", jobid="work-abc", title="练习1", enc="enc")


class FakeProvider:
    def __init__(self, answer="答案"):
        self.available = True
        self.disabled = False
        self.is_manual = False
        self.true_list = []
        self.false_list = []
        self.answer_value = answer
        self.calls = 0

    def answer(self, question):
        self.calls += 1
        return self.answer_value

    def query_all(self, questions, delay=0.0):
        self.calls += len(questions)
        return [self.answer_value for _ in questions]


class FakeClient:
    def __init__(self, tasks=None, job_info=None, paper=None):
        self.tasks = tasks if tasks is not None else [WORK_TASK]
        self.job_info = job_info or JobInfo(knowledgeid="123")
        self.paper = paper or WorkPaper(
            form={},
            questions=[Question(id="q1", title="题", options="A.苹果", type="single", type_code="0")],
            answer_wqbid="q1,",
        )
        self.submit_calls = []
        self.visit_calls = 0

    def get_tasks(self, course, chapter):
        return self.tasks, self.job_info

    def visit_chapter(self, course, chapter):
        self.visit_calls += 1

    def get_work_paper(self, course, task, job_info, chapter_id):
        return self.paper

    def verify_work_completion(self, course, task, job_info):
        return "unknown", "测试客户端未配置提交记录"

    def submit_work(self, course, paper, answers, submit, sources=None):
        self.submit_calls.append((answers, submit))
        return "提交成功"


def test_has_finished_hint_does_not_skip_real_tasks():
    client = FakeClient()
    outcome = Runner(client, provider=None).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "failed"
    assert "未配置题库/AI" in outcome.detail
    assert client.submit_calls == []


def test_work_is_answered_and_submitted():
    client = FakeClient()
    provider = FakeProvider("苹果")
    outcome = Runner(client, provider=provider, submit=True).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "success"
    assert provider.calls == 1
    assert client.submit_calls == [({"q1": "A"}, True)]


def test_no_submit_mode_saves_without_submitting():
    client = FakeClient()
    provider = FakeProvider("苹果")
    outcome = Runner(client, provider=provider, submit=False).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "skipped"
    assert "--no-submit 模式" in outcome.detail
    assert client.submit_calls == [({"q1": "A"}, False)]


def test_random_fallback_fills_missing_answer_when_enabled():
    client = FakeClient()
    provider = FakeProvider("")
    config = Config(random_fallback=True)
    outcome = Runner(client, provider=provider, submit=True, config=config).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "success"
    assert "随机补答 1 题" in outcome.detail
    assert client.submit_calls[0][0] == {"q1": "A"}


def test_missing_answer_never_submits_or_saves():
    client = FakeClient()
    provider = FakeProvider("")
    outcome = Runner(client, provider=provider, submit=True).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "failed"
    assert "拒绝保存/提交" in outcome.detail
    assert client.submit_calls == []


def test_empty_chapter_visits_and_succeeds():
    client = FakeClient(tasks=[])
    outcome = Runner(client).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "success"
    assert client.visit_calls == 1


def test_work_403_is_never_treated_as_completion():
    class ClosedClient(FakeClient):
        def get_work_paper(self, course, task, job_info, chapter_id):
            raise WorkClosedError("题目接口返回 403")

    task = Task(type="workid", jobid="work-abc", title="练习1", enc="enc", passed_hint=True)
    client = ClosedClient(tasks=[task])
    outcome = Runner(client, provider=FakeProvider("苹果")).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "failed"
    assert "拒绝假完成" in outcome.detail
    assert client.submit_calls == []


def test_closed_work_without_completion_evidence_is_failed():
    class ClosedClient(FakeClient):
        def get_work_paper(self, course, task, job_info, chapter_id):
            raise WorkClosedError("题目接口返回 403")

    client = ClosedClient()
    unverified_chapter = Chapter(id="123", title="练习1")
    outcome = Runner(client, provider=FakeProvider("苹果")).run_chapter(COURSE, unverified_chapter)
    assert outcome.status == "failed"
    assert "拒绝假完成" in outcome.detail


def test_403_with_submission_record_is_confirmed():
    class VerifiedClient(FakeClient):
        def get_work_paper(self, course, task, job_info, chapter_id):
            raise WorkClosedError("题目接口返回 403")

        def verify_work_completion(self, course, task, job_info):
            return "submitted", "第 1 次提交，成绩 100"

    client = VerifiedClient()
    outcome = Runner(client, provider=FakeProvider("苹果")).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "success"
    assert "提交记录确认完成" in outcome.detail


def test_403_without_submission_record_is_failed():
    class UnverifiedClient(FakeClient):
        def get_work_paper(self, course, task, job_info, chapter_id):
            raise WorkClosedError("题目接口返回 403")

        def verify_work_completion(self, course, task, job_info):
            return "not_submitted", "提交记录列表为空"

    client = UnverifiedClient()
    outcome = Runner(client, provider=FakeProvider("苹果")).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "failed"
    assert "提交记录确认未完成" in outcome.detail


def test_definitive_work_result_page_is_confirmed():
    class ResultPageClient(FakeClient):
        def get_work_paper(self, course, task, job_info, chapter_id):
            raise WorkClosedError("题目页显示作答结果", definitive=True)

    client = ResultPageClient()
    outcome = Runner(client, provider=FakeProvider("苹果")).run_chapter(COURSE, CHAPTER)
    assert outcome.status == "success"
    assert "题目页确认已提交" in outcome.detail
    assert client.submit_calls == []


def test_not_open_chapter_is_skipped():
    client = FakeClient(tasks=[], job_info=JobInfo(not_open=True))
    outcome = Runner(client, not_open_action="skip").run_chapter(COURSE, CHAPTER)
    assert outcome.status == "skipped"
    assert outcome.detail == "章节未开放"
    assert outcome.not_open


def test_summary_explicitly_mentions_unfinished():
    outcomes = [
        ChapterOutcome("课程", "A", "success", "完成"),
        ChapterOutcome("课程", "B", "failed", "未配置 AI"),
    ]
    summary = format_summary(outcomes)
    assert "未完成 1" in summary
    assert "存在未完成项" in summary
    assert "全部完成" not in summary
