from chaoxing_ng.config import Config
from chaoxing_ng.models import Question
from chaoxing_ng.tiku.base import FallbackProvider, TikuProvider
from chaoxing_ng.tiku.cache import AnswerCache


class FixedProvider(TikuProvider):
    def __init__(self, config, cache, answer):
        super().__init__(config, cache)
        self.answer = answer
        self.calls = 0

    def _query(self, question):
        self.calls += 1
        return self.answer


def test_fallback_uses_next_provider_and_caches_result(tmp_path):
    config = Config(cache_file=tmp_path / "cache.json")
    cache = AnswerCache(config.cache_file)
    first = FixedProvider(config, cache, "")
    second = FixedProvider(config, cache, "答案")
    fallback = FallbackProvider(config, [first, second], cache)
    question = Question(id="q1", title="题目", options="", type="single")

    assert fallback.query(question) == "答案"
    assert first.calls == 1
    assert second.calls == 1
    assert fallback.query(question) == "答案"
    assert first.calls == 1
    assert second.calls == 1
