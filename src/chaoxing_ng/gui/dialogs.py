"""Modal dialogs used by :class:`QtInteractor`."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..models import Question


class NotOpenDialog(QDialog):
    """Ask whether a locked chapter should be retried or skipped."""

    def __init__(self, course: str, chapter: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("章节未开放")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"课程：{course}\n章节：{chapter}\n\n章节尚未开放，请选择处理方式。"))
        buttons = QDialogButtonBox()
        self.retry_button = buttons.addButton("重试", QDialogButtonBox.ButtonRole.AcceptRole)
        self.skip_button = buttons.addButton("跳过本章", QDialogButtonBox.ButtonRole.RejectRole)
        self.skip_all_button = buttons.addButton("全部跳过", QDialogButtonBox.ButtonRole.ActionRole)
        buttons.clicked.connect(self._on_button)
        layout.addWidget(buttons)
        self.choice = "skip"

    def _on_button(self, button: object) -> None:
        if button is self.retry_button:
            self.choice = "retry"
            self.accept()
        elif button is self.skip_button:
            self.choice = "skip"
            self.reject()
        else:
            self.choice = "skip_all"
            self.reject()


class ManualAnswerDialog(QDialog):
    """Enter the answer to one question."""

    def __init__(self, question: Question, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("人工答题")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        options = "\n".join(question.option_lines)
        text = f"[{question.type}] {question.title}"
        if options:
            text += f"\n\n{options}"
        layout.addWidget(QLabel(text))
        layout.addWidget(QLabel("答案："))
        self.answer_edit = QPlainTextEdit()
        self.answer_edit.setMaximumHeight(120)
        layout.addWidget(self.answer_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def answer(self) -> str:
        return self.answer_edit.toPlainText().strip()


class BatchAnswerDialog(QDialog):
    """Enter all answers at once, separated by a configured separator."""

    def __init__(self, questions: list[Question], separator: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("批量人工答题")
        self.setMinimumWidth(620)
        self.separator = separator
        layout = QVBoxLayout(self)
        prompt = "\n".join(
            f"{index + 1}. [{question.type}] {question.title}"
            for index, question in enumerate(questions)
        )
        layout.addWidget(QLabel(f"请按顺序输入答案，用 {separator!r} 分隔："))
        preview = QLabel(prompt)
        preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        preview.setWordWrap(True)
        layout.addWidget(preview)
        self.answers_edit = QPlainTextEdit()
        layout.addWidget(self.answers_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def answers(self, count: int) -> list[str]:
        parts = [part.strip() for part in self.answers_edit.toPlainText().split(self.separator) if part.strip()]
        return parts[:count] + [""] * max(0, count - len(parts))


class CaptchaDialog(QDialog):
    """Show a captcha image and let the user type the code."""

    def __init__(self, image: bytes, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("请输入验证码")
        layout = QVBoxLayout(self)
        picture = QLabel()
        pixmap = QPixmap()
        pixmap.loadFromData(image)
        if not pixmap.isNull():
            picture.setPixmap(pixmap.scaledToWidth(360, Qt.TransformationMode.SmoothTransformation))
        else:
            picture.setText("验证码图片无法加载")
        layout.addWidget(picture)
        self.code_input = QLineEdit()
        layout.addWidget(self.code_input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def code(self) -> str:
        return self.code_input.text().strip()
