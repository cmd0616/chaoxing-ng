import json

from chaoxing_ng.tiku.cache import AnswerCache


def test_cache_add_get_and_survive_reload(tmp_path):
    path = tmp_path / "cache.json"
    cache = AnswerCache(path)
    cache.add("题目", "答案")
    assert cache.get("题目") == "答案"
    assert AnswerCache(path).get("题目") == "答案"


def test_cache_recovers_from_corrupt_file(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text("not json", encoding="utf-8")
    cache = AnswerCache(path)
    assert cache.get("任何题目") == ""
    assert list(tmp_path.glob("cache.json.bak.*"))


def test_cache_ignores_empty_answer(tmp_path):
    cache = AnswerCache(tmp_path / "cache.json")
    cache.add("题目", "")
    assert cache.get("题目") == ""
    assert json.loads((tmp_path / "cache.json").read_text(encoding="utf-8")) == {}
