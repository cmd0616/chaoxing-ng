"""Run console: course tree, live logs, progress and controls."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import Config, load_config
from ..models import Chapter, ChapterOutcome, Course
from .adapters import ConnectionProbe, CourseProbe, QtInteractor, QtReporter, RunJob, RunWorker

LEVEL_COLORS = {
    "DEBUG": QColor("#888888"),
    "INFO": QColor("#1f1f1f"),
    "WARNING": QColor("#b8860b"),
    "ERROR": QColor("#c0392b"),
    "CRITICAL": QColor("#c0392b"),
}
STATUS_LABELS = {"success": "完成", "failed": "失败", "skipped": "跳过"}


class RunPanel(QWidget):
    """Single-account run console. Multi-account runs reuse the same log/progress."""

    def __init__(
        self,
        reporter: QtReporter,
        interactor: QtInteractor,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.reporter = reporter
        self.interactor = interactor
        self.config: Config | None = None
        self.worker: RunWorker | None = None
        self.probe: CourseProbe | None = None
        self.connection_probe: ConnectionProbe | None = None
        self.courses: list[Course] = []
        self.chapters: dict[str, list[Chapter]] = {}
        self.outcomes: list[ChapterOutcome] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        top = QHBoxLayout()
        self.config_label = QLabel("配置：未加载")
        top.addWidget(self.config_label, 1)
        for text, slot in (("刷新课程", self.refresh_courses), ("检查连接", self.check_connection)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            top.addWidget(button)
        root.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_tree())
        splitter.addWidget(self._build_console())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        self.start_button = QPushButton("开始运行")
        self.stop_button = QPushButton("停止")
        self.stop_button.setEnabled(False)
        self.start_button.clicked.connect(self.start)
        self.stop_button.clicked.connect(self.stop)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.summary_label = QLabel("就绪")
        bottom.addWidget(self.start_button)
        bottom.addWidget(self.stop_button)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.summary_label)
        root.addLayout(bottom)

        self.reporter.message.connect(self.append_log)
        self.reporter.progressed.connect(self.on_progress)

    def _build_tree(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(QLabel("课程 / 章节（勾选要运行的章节；不勾选则按配置运行全部）"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["名称", "ID", "状态"])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.tree)
        buttons = QHBoxLayout()
        for text, slot in (("全选", self.select_all), ("全不选", self.select_none)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        return container

    def _build_console(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("实时日志"))
        for text, slot in (("清空", self.clear_log), ("导出", self.export_log)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("运行日志会实时显示在这里")
        layout.addWidget(self.log)
        return container

    def set_config(self, path: Path | str) -> None:
        self.config = load_config(path)
        self.config_label.setText(f"配置：{path}")
        self.log.append(self._line("INFO", f"已加载配置 {path}"))

    @staticmethod
    def _line(level: str, message: str) -> str:
        stamp = datetime.now().strftime("%H:%M:%S")
        color = LEVEL_COLORS.get(level.upper(), QColor("#1f1f1f")).name()
        return f'<span style="color:#888">[{stamp}]</span> <span style="color:{color}">{message}</span>'

    def append_log(self, level: str, message: str) -> None:
        self.log.append(self._line(level, message))

    def clear_log(self) -> None:
        self.log.clear()

    def export_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出日志", "chaoxing-ng.log", "Log (*.log);;Text (*.txt)")
        if path:
            Path(path).write_text(self.log.toPlainText(), encoding="utf-8")

    def on_progress(self, done: int, total: int, stage: str) -> None:
        percent = int(done / total * 100) if total else 0
        self.progress.setValue(percent)
        self.summary_label.setText(f"{stage} {done}/{total}")

    def refresh_courses(self) -> None:
        if self.config is None:
            QMessageBox.information(self, "提示", "请先在「配置」页加载配置文件")
            return
        self.append_log("INFO", "正在加载课程与章节...")
        self.probe = CourseProbe(self.config, self)
        self.probe.loaded.connect(self.on_courses_loaded)
        self.probe.start()

    def on_courses_loaded(self, payload: object, error: str) -> None:
        if error or payload is None:
            self.append_log("ERROR", f"加载课程失败: {error}")
            QMessageBox.warning(self, "加载失败", error)
            return
        self.courses, self.chapters = payload  # type: ignore[misc]
        self.tree.clear()
        for course in self.courses:
            course_item = QTreeWidgetItem([course.title, course.course_id, ""])
            course_item.setFlags(course_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            course_item.setCheckState(0, Qt.CheckState.Unchecked)
            for chapter in self.chapters.get(course.course_id, []):
                hint = "平台标记完成" if chapter.has_finished_hint else ""
                child = QTreeWidgetItem([chapter.title, chapter.id, hint])
                child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0, Qt.CheckState.Unchecked)
                course_item.addChild(child)
            self.tree.addTopLevelItem(course_item)
            course_item.setExpanded(True)
        self.append_log("INFO", f"已加载 {len(self.courses)} 门课程")

    def select_all(self) -> None:
        self._set_tree_checks(Qt.CheckState.Checked)

    def select_none(self) -> None:
        self._set_tree_checks(Qt.CheckState.Unchecked)

    def _set_tree_checks(self, state: Qt.CheckState) -> None:
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item is None:
                continue
            item.setCheckState(0, state)
            for j in range(item.childCount()):
                child = item.child(j)
                if child is not None:
                    child.setCheckState(0, state)

    def check_connection(self) -> None:
        if self.config is None:
            QMessageBox.information(self, "提示", "请先在「配置」页加载配置文件")
            return
        self.append_log("INFO", "正在检查登录状态...")
        self.connection_probe = ConnectionProbe(self.config, self)
        self.connection_probe.finished_probe.connect(lambda message: self.append_log("INFO", message))
        self.connection_probe.start()

    def selected_ids(self) -> tuple[list[str], list[str]]:
        course_ids: list[str] = []
        chapter_ids: list[str] = []
        for i in range(self.tree.topLevelItemCount()):
            course_item = self.tree.topLevelItem(i)
            if course_item is None:
                continue
            checked_chapter_ids: list[str] = []
            for j in range(course_item.childCount()):
                child = course_item.child(j)
                if child is not None and child.checkState(0) == Qt.CheckState.Checked:
                    checked_chapter_ids.append(child.text(1))
            checked_chapters = checked_chapter_ids
            if checked_chapters:
                chapter_ids.extend(checked_chapters)
                if course_item.checkState(0) != Qt.CheckState.Checked:
                    course_ids.append(course_item.text(1))
            elif course_item.checkState(0) == Qt.CheckState.Checked:
                course_ids.append(course_item.text(1))
        return course_ids, chapter_ids

    def start(self, jobs: list[RunJob] | None = None, parallel: bool = False) -> None:
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "提示", "已有任务正在运行")
            return
        if jobs is None:
            if self.config is None:
                QMessageBox.information(self, "提示", "请先在「配置」页加载配置文件")
                return
            course_ids, chapter_ids = self.selected_ids()
            jobs = [RunJob(self.config_label.text(), self.config, tuple(course_ids), tuple(chapter_ids))]
        self.outcomes = []
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.progress.setValue(0)
        self.worker = RunWorker(jobs, self.reporter, self.interactor, parallel=parallel, parent=self)
        self.worker.account_started.connect(lambda label: self.append_log("INFO", f"开始运行：{label}"))
        self.worker.account_done.connect(self.on_account_done)
        self.worker.cancelled.connect(lambda: self.append_log("WARNING", "任务已取消"))
        self.worker.failed.connect(lambda message: self.append_log("ERROR", f"运行失败: {message}"))
        self.worker.all_done.connect(self.on_all_done)
        self.worker.start()

    def stop(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.append_log("WARNING", "已发送停止请求，将在安全检查点停止")

    def on_account_done(self, label: str, result: object) -> None:
        self.outcomes.extend(result.outcomes)  # type: ignore[attr-defined]
        self.append_log("INFO", f"{label} 完成：{result.summary}")  # type: ignore[attr-defined]

    def on_all_done(self) -> None:
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        counts = Counter(item.status for item in self.outcomes)
        self.summary_label.setText(
            f"完成 {counts['success']} / 失败 {counts['failed']} / 跳过 {counts['skipped']}"
        )
        self._refresh_tree_outcomes()
        self.append_log("INFO", "全部任务结束")

    def _refresh_tree_outcomes(self) -> None:
        by_key = {(item.course, item.chapter): item.status for item in self.outcomes}
        for i in range(self.tree.topLevelItemCount()):
            course_item = self.tree.topLevelItem(i)
            if course_item is None:
                continue
            for j in range(course_item.childCount()):
                child = course_item.child(j)
                if child is None:
                    continue
                status = by_key.get((course_item.text(0), child.text(0)))
                if status:
                    child.setText(2, STATUS_LABELS.get(status, status))
                    color = QColor("#2e7d32" if status == "success" else "#c0392b" if status == "failed" else "#b8860b")
                    child.setForeground(2, QBrush(color))
