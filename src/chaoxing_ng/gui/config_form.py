"""Configuration editor.

The primary surface intentionally asks only for what a normal user must
provide: how to log in and an AI API key. Everything else has a working
default and lives behind an optional "advanced" section.
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import write_config_template


@dataclass(frozen=True)
class Field:
    section: str
    option: str
    label: str
    kind: str = "str"  # str | password | bool | int | float | choice
    choices: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[str, str]:
        return self.section, self.option


FIELDS: list[Field] = [
    # account & login (cookie / username / password live in the quick section)
    Field("common", "cookie", "Cookie 字符串"),
    Field("common", "cookie_file", "Cookie 文件"),
    Field("common", "use_cookies", "优先使用 Cookie", "bool"),
    Field("common", "captcha_enabled", "启用验证码识别", "bool"),
    Field("common", "username", "手机号/账号"),
    Field("common", "password", "密码", "password"),
    # running
    Field("common", "course_ids", "课程 ID（逗号分隔，留空=全部）"),
    Field("common", "speed", "倍速 (1.0-2.0)", "float"),
    Field("common", "jobs", "并发数", "int"),
    Field("common", "notopen_action", "未开放章节策略", "choice", ("retry", "ask", "continue", "skip", "fail")),
    Field("common", "retry_interval", "重试间隔 (秒)", "float"),
    Field("common", "max_tries", "最大重试次数", "int"),
    Field("common", "notopen_backoff", "未开放退避 (秒)", "float"),
    Field("common", "work_redo_enabled", "错题重做", "bool"),
    Field("common", "work_max_retries", "重做次数上限", "int"),
    Field("common", "add_learning_count", "增加学习次数", "bool"),
    Field("common", "target_count", "目标学习次数", "int"),
    Field("common", "request_timeout", "请求超时 (秒)", "float"),
    Field("common", "log_level", "日志级别", "choice", ("DEBUG", "INFO", "WARNING", "ERROR")),
    # tiku basics
    Field("tiku", "provider", "题库 Provider（逗号分隔）"),
    Field("tiku", "check_llm_connection", "启动时检查题库连接", "bool"),
    Field("tiku", "submit", "提交作业", "bool"),
    Field("tiku", "cover_rate", "提交覆盖率阈值", "float"),
    Field("tiku", "random_fallback", "随机补答", "bool"),
    Field("tiku", "delay", "查询间隔 (秒)", "float"),
    Field("tiku", "tokens", "题库 Tokens（逗号分隔）", "password"),
    Field("tiku", "cache_file", "答案缓存文件"),
    Field("tiku", "work_record_cache_file", "作业记录缓存"),
    Field("tiku", "true_list", "判断题-真（逗号分隔）"),
    Field("tiku", "false_list", "判断题-假（逗号分隔）"),
    # provider specifics
    Field("tiku", "likeapi_search", "LikeAPI 搜索", "bool"),
    Field("tiku", "likeapi_vision", "LikeAPI 视觉", "bool"),
    Field("tiku", "likeapi_model", "LikeAPI 模型"),
    Field("tiku", "likeapi_retry", "LikeAPI 重试", "bool"),
    Field("tiku", "likeapi_retry_times", "LikeAPI 重试次数", "int"),
    Field("tiku", "url", "TikuAdapter URL"),
    Field("tiku", "go_authorization", "TikuGo Authorization", "password"),
    Field("tiku", "go_min_interval", "TikuGo 最小间隔", "float"),
    Field("tiku", "go_retry_times", "TikuGo 重试次数", "int"),
    Field("tiku", "go_retry_backoff", "TikuGo 退避", "float"),
    Field("tiku", "endpoint", "AI Endpoint"),
    Field("tiku", "model", "AI 模型"),
    Field("tiku", "key", "AI API Key", "password"),
    Field("tiku", "timeout", "AI 超时 (秒)", "float"),
    Field("tiku", "max_retries", "AI 重试次数", "int"),
    Field("tiku", "min_interval_seconds", "AI 最小间隔 (秒)", "float"),
    Field("tiku", "http_proxy", "HTTP 代理"),
    Field("tiku", "siliconflow_endpoint", "SiliconFlow Endpoint"),
    Field("tiku", "siliconflow_key", "SiliconFlow Key", "password"),
    Field("tiku", "siliconflow_model", "SiliconFlow 模型"),
    Field("tiku", "manual_mode_default", "人工模式", "choice", ("batch", "single")),
    Field("tiku", "manual_mode_separator", "人工答案分隔符"),
    # notification
    Field(
        "notification", "provider", "通知 Provider", "choice",
        ("", "DefaultNotification", "ServerChan", "Qmsg", "Bark", "Telegram"),
    ),
    Field("notification", "url", "通知 URL", "password"),
    Field("notification", "tg_chat_id", "Telegram Chat ID"),
]

# Fields owned by the quick section, not duplicated in advanced.
QUICK_KEYS = {
    ("common", "cookie"),
    ("common", "username"),
    ("common", "password"),
    ("tiku", "key"),
}

GROUPS = [
    ("登录高级项", "common", {"cookie_file", "use_cookies", "captcha_enabled"}),
    (
        "运行参数",
        "common",
        {
            "course_ids", "speed", "jobs", "notopen_action", "retry_interval", "max_tries",
            "notopen_backoff", "work_redo_enabled", "work_max_retries", "add_learning_count",
            "target_count", "request_timeout", "log_level",
        },
    ),
    (
        "题库与答案",
        "tiku",
        {
            "provider", "check_llm_connection", "submit", "cover_rate", "random_fallback", "delay", "tokens",
            "cache_file", "work_record_cache_file", "true_list", "false_list",
        },
    ),
    (
        "题库服务",
        "tiku",
        {
            "likeapi_search", "likeapi_vision", "likeapi_model", "likeapi_retry", "likeapi_retry_times",
            "url", "go_authorization", "go_min_interval", "go_retry_times", "go_retry_backoff",
            "endpoint", "model", "timeout", "max_retries", "min_interval_seconds",
            "http_proxy", "siliconflow_endpoint", "siliconflow_key", "siliconflow_model",
            "manual_mode_default", "manual_mode_separator",
        },
    ),
    ("通知", "notification", {"provider", "url", "tg_chat_id"}),
]


class ConfigForm(QWidget):
    """Editable form for a single config.ini file."""

    config_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.path: Path | None = None
        self.widgets: dict[tuple[str, str], QWidget] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.path_label = QLabel("未加载配置")
        toolbar.addWidget(self.path_label, 1)
        for text, slot in (
            ("新建空白配置", self.new_template),
            ("打开", self.open_config),
            ("保存", self.save_config),
            ("另存为", self.save_as),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            toolbar.addWidget(button)
        root.addLayout(toolbar)

        root.addWidget(self._build_quick())

        self.advanced_check = QCheckBox("展开高级设置（并发、倍速、题库切换等，一般不用改）")
        self.advanced_check.toggled.connect(self._on_advanced_toggled)
        root.addWidget(self.advanced_check)

        self.advanced_scroll = QScrollArea()
        self.advanced_scroll.setWidgetResizable(True)
        self.advanced_scroll.setVisible(False)
        container = QWidget()
        columns = QHBoxLayout(container)
        for title, section, option_names in GROUPS:
            group = QGroupBox(title)
            form = QFormLayout(group)
            for field in FIELDS:
                if field.section != section or field.option not in option_names:
                    continue
                widget = self._make_widget(field)
                self.widgets[field.key] = widget
                form.addRow(field.label, widget)
            columns.addWidget(group)
        self.advanced_scroll.setWidget(container)
        root.addWidget(self.advanced_scroll, 1)

    def _build_quick(self) -> QGroupBox:
        group = QGroupBox("快速设置")
        layout = QVBoxLayout(group)

        radios = QHBoxLayout()
        self.cookie_radio = QRadioButton("使用 Cookie 登录（推荐）")
        self.account_radio = QRadioButton("使用手机号 + 密码")
        self.cookie_radio.setChecked(True)
        self.cookie_radio.toggled.connect(self._on_login_mode_changed)
        radios.addWidget(self.cookie_radio)
        radios.addWidget(self.account_radio)
        radios.addStretch(1)
        layout.addLayout(radios)

        self.login_stack = QStackedWidget()
        cookie_page = QWidget()
        cookie_layout = QVBoxLayout(cookie_page)
        cookie_layout.setContentsMargins(0, 4, 0, 0)
        cookie_layout.addWidget(QLabel("粘贴 Cookie（形如 _uid=...; fid=...; UID=...）："))
        self.cookie_edit = QPlainTextEdit()
        self.cookie_edit.setMaximumHeight(64)
        self.cookie_edit.setPlaceholderText("从浏览器开发者工具中复制完整 Cookie")
        cookie_layout.addWidget(self.cookie_edit)
        self.login_stack.addWidget(cookie_page)

        account_page = QWidget()
        account_form = QFormLayout(account_page)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("手机号")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("密码")
        account_form.addRow("手机号：", self.username_edit)
        account_form.addRow("密码：", self.password_edit)
        self.login_stack.addWidget(account_page)
        layout.addWidget(self.login_stack)

        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("AI API Key："))
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("用于自动答题，例如 DeepSeek API Key")
        key_row.addWidget(self.key_edit, 1)
        layout.addLayout(key_row)

        hint = QLabel("课程可在「运行台」勾选，无需填写课程 ID。填写 API Key 后会自动启用 AI 题库。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return group

    def _on_login_mode_changed(self, checked: bool) -> None:
        self.login_stack.setCurrentIndex(0 if checked else 1)

    def _on_advanced_toggled(self, checked: bool) -> None:
        self.advanced_scroll.setVisible(checked)

    @staticmethod
    def _make_widget(field: Field) -> QWidget:
        widget: QWidget
        if field.kind == "bool":
            widget = QCheckBox()
        elif field.kind == "choice":
            combo = QComboBox()
            combo.addItems(list(field.choices))
            widget = combo
        elif field.kind == "int":
            spin = QSpinBox()
            spin.setRange(0, 100000)
            spin.setSingleStep(1)
            widget = spin
        elif field.kind == "float":
            spin_float = QDoubleSpinBox()
            spin_float.setRange(0, 100000)
            spin_float.setSingleStep(0.1)
            spin_float.setDecimals(2)
            widget = spin_float
        else:
            line = QLineEdit()
            if field.kind == "password":
                line.setEchoMode(QLineEdit.EchoMode.Password)
            widget = line
        widget.setToolTip(f"[{field.section}] {field.option}")
        widget.setObjectName(f"{field.section}.{field.option}")
        return widget

    def new_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "新建配置", "config.ini", "INI (*.ini)")
        if path:
            write_config_template(path)
            self.load(Path(path))

    def open_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开配置", "", "INI (*.ini)")
        if path:
            self.load(Path(path))

    def load(self, path: Path) -> None:
        parser = configparser.ConfigParser()
        parser.read(path, encoding="utf-8")
        self.path = path

        for field in FIELDS:
            widget = self.widgets.get(field.key)
            if widget is None:
                continue
            raw = self._read(parser, field)
            self._set_widget(widget, field, raw)

        cookie = self._read(parser, Field("common", "cookie", ""))
        username = self._read(parser, Field("common", "username", ""))
        self.cookie_edit.setPlainText(cookie)
        self.username_edit.setText(username)
        self.password_edit.setText(self._read(parser, Field("common", "password", "")))
        self.key_edit.setText(self._read(parser, Field("tiku", "key", "")))
        self.cookie_radio.setChecked(bool(cookie) or not bool(username))
        self.account_radio.setChecked(bool(username) and not bool(cookie))

        self.path_label.setText(str(path))
        self.config_changed.emit()

    @staticmethod
    def _read(parser: configparser.ConfigParser, field: Field) -> str:
        if not parser.has_section(field.section):
            return ""
        return parser.get(field.section, field.option, fallback="")

    @staticmethod
    def _set_widget(widget: QWidget, field: Field, raw: str) -> None:
        if isinstance(widget, QCheckBox):
            widget.setChecked(raw.strip().lower() in {"1", "true", "yes", "on"})
        elif isinstance(widget, QComboBox):
            index = widget.findText(raw.strip())
            widget.setCurrentIndex(index if index >= 0 else 0)
        elif isinstance(widget, QSpinBox):
            try:
                widget.setValue(int(float(raw)))
            except ValueError:
                widget.setValue(0)
        elif isinstance(widget, QDoubleSpinBox):
            try:
                widget.setValue(float(raw))
            except ValueError:
                widget.setValue(0)
        elif isinstance(widget, QLineEdit):
            widget.setText(raw.strip())

    @staticmethod
    def _widget_value(widget: QWidget) -> str:
        if isinstance(widget, QCheckBox):
            return "true" if widget.isChecked() else "false"
        if isinstance(widget, QComboBox):
            return widget.currentText()
        if isinstance(widget, QDoubleSpinBox):
            return f"{widget.value():g}"
        if isinstance(widget, QSpinBox):
            return str(widget.value())
        if isinstance(widget, QLineEdit):
            return widget.text()
        return ""

    def save(self, path: Path | None = None) -> bool:
        target = path or self.path
        if target is None:
            return False
        parser = configparser.ConfigParser()
        for field in FIELDS:
            if not parser.has_section(field.section):
                parser.add_section(field.section)
            if field.key in QUICK_KEYS:
                continue
            widget = self.widgets.get(field.key)
            parser.set(field.section, field.option, self._widget_value(widget) if widget else "")

        use_cookie = self.cookie_radio.isChecked()
        if use_cookie:
            parser.set("common", "cookie", self.cookie_edit.toPlainText().strip())
            parser.set("common", "username", "")
            parser.set("common", "password", "")
        else:
            parser.set("common", "cookie", "")
            parser.set("common", "username", self.username_edit.text().strip())
            parser.set("common", "password", self.password_edit.text())
        parser.set("common", "use_cookies", "true" if use_cookie else "false")

        key = self.key_edit.text().strip()
        parser.set("tiku", "key", key)
        if key and not parser.get("tiku", "provider", fallback=""):
            parser.set("tiku", "provider", "AI")

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            lines: list[str] = []
            for section in parser.sections():
                lines.append(f"[{section}]")
                lines.extend(f"{name} = {value}" for name, value in parser.items(section))
                lines.append("")
            target.write_text("\n".join(lines), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "保存失败", str(exc))
            return False
        self.path = target
        self.path_label.setText(str(target))
        self.config_changed.emit()
        return True

    def save_config(self) -> None:
        if self.path is None:
            self.save_as()
        else:
            self.save()

    def save_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "另存为", str(self.path or "config.ini"), "INI (*.ini)")
        if path:
            self.save(Path(path))
