from chaoxing_ng.config import load_config, write_config_template


def test_template_loads_with_defaults(tmp_path):
    path = tmp_path / "config.ini"
    write_config_template(path)
    cfg = load_config(path)
    assert cfg.not_open_action == "retry"
    assert cfg.max_tries == 5
    assert cfg.jobs == 4
    assert cfg.providers == []
    assert cfg.cache_file.parent == tmp_path


def test_full_config_is_parsed(tmp_path):
    path = tmp_path / "config.ini"
    path.write_text(
        """
[common]
cookie_file = mycookies.txt
use_cookies = true
username = user
password = pass
course_ids = 1,2
speed = 2.0
jobs = 8
notopen_action = ask
retry_interval = 0.5
max_tries = 9
notopen_backoff = 1.5
work_redo_enabled = true
work_max_retries = 4
add_learning_count = true
target_count = 7

[tiku]
provider = AI,SiliconFlow
submit = false
cover_rate = 0.6
delay = 0.2
tokens = t1,t2
cache_file = answers.json
endpoint = https://example.com/v1
model = test-model
key = secret
timeout = 12
max_retries = 6
min_interval_seconds = 1
siliconflow_key = sf-key
siliconflow_model = sf-model
true_list = 对,是
false_list = 错,否

[notification]
provider = Bark
url = https://api.day.app/test
""",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.course_ids == ["1", "2"]
    assert cfg.speed == 2.0
    assert cfg.jobs == 8
    assert cfg.not_open_action == "ask"
    assert cfg.max_tries == 9
    assert cfg.work_redo_enabled
    assert cfg.target_count == 7
    assert cfg.providers == ["AI", "SiliconFlow"]
    assert cfg.submit is False
    assert cfg.cover_rate == 0.6
    assert cfg.query_delay == 0.2
    assert cfg.tokens == ["t1", "t2"]
    assert cfg.cache_file.name == "answers.json"
    assert cfg.ai_key == "secret"
    assert cfg.true_list == ["对", "是"]
    assert cfg.notification_provider == "Bark"


def test_legacy_ai_section_still_enables_ai(tmp_path):
    path = tmp_path / "config.ini"
    path.write_text(
        """
[common]
course_ids = 1

[ai]
enabled = true
endpoint = https://api.deepseek.com/v1
model = deepseek-v4-flash
key = legacy-key
""",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.providers == ["AI"]
    assert cfg.ai_key == "legacy-key"
