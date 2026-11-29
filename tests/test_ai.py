from types import SimpleNamespace

from chaoxing_ng.ai import DeepSeekProvider
from chaoxing_ng.config import Config
from chaoxing_ng.models import Question


class FakeCompletions:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeClient:
    def __init__(self, content):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


def _config(retries=1):
    return Config(
        providers=["AI"],
        ai_endpoint="https://api.deepseek.com/v1",
        ai_model="deepseek-v4-flash",
        ai_key="test-key",
        ai_max_retries=retries,
    )


def test_answer_parses_markdown_json():
    client = FakeClient('```json\n{"Answer": ["正确"]}\n```')
    provider = DeepSeekProvider(_config(), client=client)
    answer = provider.answer(Question(id="q1", title="1+1=2?", options="", type="judgement"))
    assert answer == "正确"


def test_answer_uses_complete_option_text():
    client = FakeClient('{"Answer": ["苹果"]}')
    provider = DeepSeekProvider(_config(), client=client)
    provider.answer(
        Question(id="q1", title="水果?", options="A.苹果\nB.香蕉", type="single")
    )
    messages = client.chat.completions.calls[0]["messages"]
    assert "A.苹果" not in messages[1]["content"]
    assert "苹果" in messages[1]["content"]


def test_empty_answer_raises_after_retries():
    client = FakeClient('{"Answer": []}')
    provider = DeepSeekProvider(_config(retries=1), client=client)
    try:
        provider.answer(Question(id="q1", title="题", options="", type="shortanswer"))
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError")
