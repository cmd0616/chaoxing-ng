from __future__ import annotations

import configparser
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_TEMPLATE = """[common]
# Cookie reuse is preferred. Leave cookie_file empty and set username/password to log in.
cookie_file = cookies.txt
use_cookies = true
captcha_enabled = true
username =
password =
course_ids =
speed = 1.0
jobs = 4
notopen_action = retry
retry_interval = 1
max_tries = 5
notopen_backoff = 5
work_redo_enabled = false
work_max_retries = 3
add_learning_count = false
target_count = 100
request_timeout = 15
log_level = INFO

[tiku]
# Comma-separated provider chain: TikuYanxi,TikuGo,TikuLike,TikuAdapter,AI,SiliconFlow,TikuManual
provider =
check_llm_connection = false
submit = true
cover_rate = 0.8
# When AI cannot answer a question, guess from the available options.
random_fallback = false
delay = 0
tokens =
cache_file = cache.json
work_record_cache_file = work_records.json
true_list =
false_list =

# TikuYanxi / TikuLike tokens are read from `tokens` above.
likeapi_search = false
likeapi_vision = false
likeapi_model =
likeapi_retry = false
likeapi_retry_times = 3

# TikuAdapter
url =

# TikuGo
go_authorization =
go_min_interval = 0
go_retry_times = 3
go_retry_backoff = 2

# AI / OpenAI-compatible providers (for example DeepSeek)
endpoint = https://api.deepseek.com/v1
model = deepseek-v4-flash
key =
timeout = 30
max_retries = 3
min_interval_seconds = 0
http_proxy =

# SiliconFlow
siliconflow_endpoint = https://api.siliconflow.cn/v1/chat/completions
siliconflow_key =
siliconflow_model =

# Manual provider
manual_mode_default = batch
manual_mode_separator = ;

[notification]
provider =
url =
tg_chat_id =
"""


@dataclass
class Config:
    path: Path = field(default_factory=Path)
    cookie: str = ""
    cookie_file: Path = field(default_factory=lambda: Path("cookies.txt"))
    use_cookies: bool = True
    captcha_enabled: bool = True
    username: str = ""
    password: str = ""
    course_ids: list[str] = field(default_factory=list)
    speed: float = 1.0
    jobs: int = 4
    not_open_action: str = "retry"
    retry_interval: float = 1.0
    max_tries: int = 5
    notopen_backoff: float = 5.0
    work_redo_enabled: bool = False
    work_max_retries: int = 3
    add_learning_count: bool = False
    target_count: int = 100
    request_timeout: float = 15.0
    log_level: str = "INFO"
    submit: bool = True
    providers: list[str] = field(default_factory=list)
    check_llm_connection: bool = False
    cover_rate: float = 0.8
    random_fallback: bool = False
    query_delay: float = 0.0
    tokens: list[str] = field(default_factory=list)
    cache_file: Path = field(default_factory=lambda: Path("cache.json"))
    work_record_cache_file: Path = field(default_factory=lambda: Path("work_records.json"))
    true_list: list[str] = field(default_factory=list)
    false_list: list[str] = field(default_factory=list)
    likeapi_search: bool = False
    likeapi_vision: bool = False
    likeapi_model: str = ""
    likeapi_retry: bool = False
    likeapi_retry_times: int = 3
    adapter_url: str = ""
    go_authorization: str = ""
    go_min_interval: float = 0.0
    go_retry_times: int = 3
    go_retry_backoff: float = 2.0
    ai_endpoint: str = "https://api.deepseek.com/v1"
    ai_model: str = "deepseek-v4-flash"
    ai_key: str = ""
    ai_timeout: float = 30.0
    ai_max_retries: int = 3
    ai_min_interval: float = 0.0
    http_proxy: str = ""
    siliconflow_endpoint: str = "https://api.siliconflow.cn/v1/chat/completions"
    siliconflow_key: str = ""
    siliconflow_model: str = ""
    manual_mode_default: str = "batch"
    manual_mode_separator: str = ";"
    notification_provider: str = ""
    notification_url: str = ""
    tg_chat_id: str = ""

    @property
    def cookie_string(self) -> str:
        for value in (
            os.getenv("CHAOXING_COOKIE", "").strip(),
            self.cookie.strip(),
            self._read_cookie_file(),
        ):
            if value:
                return value
        return ""

    @property
    def username_effective(self) -> str:
        return os.getenv("CHAOXING_USERNAME", "").strip() or self.username.strip()

    @property
    def password_effective(self) -> str:
        return os.getenv("CHAOXING_PASSWORD", "").strip() or self.password.strip()

    @property
    def ai_enabled(self) -> bool:
        return "AI" in self.providers

    @property
    def tiku_enabled(self) -> bool:
        return bool(self.providers)

    def _read_cookie_file(self) -> str:
        try:
            return self.cookie_file.read_text(encoding="utf-8").strip()
        except OSError:
            return ""


def _split_list(value: str, *, separators: str = ",") -> list[str]:
    for separator in separators:
        value = value.replace(separator, ",")
    return [item.strip() for item in value.split(",") if item.strip()]


def _typed(parser: configparser.ConfigParser, section: str, option: str, getter: str, fallback: Any) -> Any:
    if not parser.has_section(section):
        return fallback
    return getattr(parser, getter)(section, option, fallback=fallback)


def _resolve(path_value: str, base_dir: Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else base_dir / path


def load_config(path: str | Path) -> Config:
    config_path = Path(path)
    parser = configparser.ConfigParser()
    parser.read(config_path, encoding="utf-8")
    base_dir = config_path.resolve().parent

    common = parser["common"] if parser.has_section("common") else {}
    tiku = parser["tiku"] if parser.has_section("tiku") else {}
    notification = parser["notification"] if parser.has_section("notification") else {}
    legacy_ai = parser["ai"] if parser.has_section("ai") else {}

    provider_value = str(tiku.get("provider", "")).strip()
    providers = _split_list(provider_value)
    if not providers and bool(_typed(parser, "ai", "enabled", "getboolean", False)):
        providers = ["AI"]

    not_open_action = str(common.get("notopen_action", "retry")).strip().lower()
    if not_open_action not in {"retry", "ask", "continue", "skip", "fail"}:
        not_open_action = "retry"

    manual_separator = str(tiku.get("manual_mode_separator", ";"))
    if manual_separator == "\\n":
        manual_separator = "\n"

    key = os.getenv("CHAOXING_AI_KEY", "").strip() or str(
        tiku.get("key", legacy_ai.get("key", ""))
    )
    legacy_timeout = _typed(parser, "ai", "timeout", "getfloat", 30.0)
    legacy_retries = _typed(parser, "ai", "max_retries", "getint", 3)

    return Config(
        path=config_path,
        cookie=str(common.get("cookie", "")),
        cookie_file=_resolve(str(common.get("cookie_file", "cookies.txt")), base_dir),
        use_cookies=bool(_typed(parser, "common", "use_cookies", "getboolean", True)),
        captcha_enabled=bool(_typed(parser, "common", "captcha_enabled", "getboolean", True)),
        username=str(common.get("username", "")),
        password=str(common.get("password", "")),
        course_ids=_split_list(str(common.get("course_ids", common.get("course_list", "")))),
        speed=min(2.0, max(1.0, float(_typed(parser, "common", "speed", "getfloat", 1.0)))),
        jobs=max(1, int(_typed(parser, "common", "jobs", "getint", 4))),
        not_open_action=not_open_action,
        retry_interval=max(0.0, float(_typed(parser, "common", "retry_interval", "getfloat", 1.0))),
        max_tries=max(1, int(_typed(parser, "common", "max_tries", "getint", 5))),
        notopen_backoff=max(0.0, float(_typed(parser, "common", "notopen_backoff", "getfloat", 5.0))),
        work_redo_enabled=bool(_typed(parser, "common", "work_redo_enabled", "getboolean", False)),
        work_max_retries=max(0, int(_typed(parser, "common", "work_max_retries", "getint", 3))),
        add_learning_count=bool(_typed(parser, "common", "add_learning_count", "getboolean", False)),
        target_count=max(0, int(_typed(parser, "common", "target_count", "getint", 100))),
        request_timeout=float(_typed(parser, "common", "request_timeout", "getfloat", 15.0)),
        log_level=str(common.get("log_level", "INFO")).upper(),
        submit=bool(
            _typed(
                parser,
                "tiku",
                "submit",
                "getboolean",
                _typed(parser, "common", "submit", "getboolean", True),
            )
        ),
        providers=providers,
        check_llm_connection=bool(_typed(parser, "tiku", "check_llm_connection", "getboolean", False)),
        cover_rate=float(_typed(parser, "tiku", "cover_rate", "getfloat", 0.8)),
        random_fallback=bool(_typed(parser, "tiku", "random_fallback", "getboolean", False)),
        query_delay=max(0.0, float(_typed(parser, "tiku", "delay", "getfloat", 0.0))),
        tokens=_split_list(str(tiku.get("tokens", ""))),
        cache_file=_resolve(str(tiku.get("cache_file", "cache.json")), base_dir),
        work_record_cache_file=_resolve(
            str(tiku.get("work_record_cache_file", "work_records.json")), base_dir
        ),
        true_list=_split_list(str(tiku.get("true_list", ""))),
        false_list=_split_list(str(tiku.get("false_list", ""))),
        likeapi_search=bool(_typed(parser, "tiku", "likeapi_search", "getboolean", False)),
        likeapi_vision=bool(_typed(parser, "tiku", "likeapi_vision", "getboolean", False)),
        likeapi_model=str(tiku.get("likeapi_model", "")),
        likeapi_retry=bool(_typed(parser, "tiku", "likeapi_retry", "getboolean", False)),
        likeapi_retry_times=int(_typed(parser, "tiku", "likeapi_retry_times", "getint", 3)),
        adapter_url=str(tiku.get("url", "")),
        go_authorization=str(tiku.get("go_authorization", "")),
        go_min_interval=float(_typed(parser, "tiku", "go_min_interval", "getfloat", 0.0)),
        go_retry_times=int(_typed(parser, "tiku", "go_retry_times", "getint", 3)),
        go_retry_backoff=float(_typed(parser, "tiku", "go_retry_backoff", "getfloat", 2.0)),
        ai_endpoint=str(tiku.get("endpoint", legacy_ai.get("endpoint", "https://api.deepseek.com/v1"))),
        ai_model=str(tiku.get("model", legacy_ai.get("model", "deepseek-v4-flash"))),
        ai_key=key,
        ai_timeout=float(_typed(parser, "tiku", "timeout", "getfloat", legacy_timeout)),
        ai_max_retries=max(1, int(_typed(parser, "tiku", "max_retries", "getint", legacy_retries))),
        ai_min_interval=max(
            0.0,
            float(
                _typed(
                    parser,
                    "tiku",
                    "min_interval_seconds",
                    "getfloat",
                    _typed(parser, "ai", "min_interval", "getfloat", 0.0),
                )
            ),
        ),
        http_proxy=str(tiku.get("http_proxy", "")),
        siliconflow_endpoint=str(tiku.get("siliconflow_endpoint", "https://api.siliconflow.cn/v1/chat/completions")),
        siliconflow_key=str(tiku.get("siliconflow_key", "")),
        siliconflow_model=str(tiku.get("siliconflow_model", "")),
        manual_mode_default=str(tiku.get("manual_mode_default", "batch")),
        manual_mode_separator=manual_separator,
        notification_provider=str(notification.get("provider", "")),
        notification_url=str(notification.get("url", "")),
        tg_chat_id=str(notification.get("tg_chat_id", "")),
    )


def write_config_template(path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(DEFAULT_TEMPLATE, encoding="utf-8")
