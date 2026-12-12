"""Multi-account manager, mirroring the CLI ``multi-run`` command."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import load_config
from .adapters import RunJob


class AccountsPanel(QWidget):
    """Manage account configs and hand selected ones to the run panel."""

    run_requested = Signal(list, bool)  # list[RunJob], parallel

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.addWidget(QLabel("多账号管理：每个账号使用独立的 config.ini（cookie_file 与 cache_file 必须不同）"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["启用", "配置文件", "账号"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.table)

        bar = QHBoxLayout()
        self.parallel = QCheckBox("并行运行")
        bar.addWidget(self.parallel)
        buttons = (
            ("添加配置", self.add_config),
            ("移除", self.remove_config),
            ("运行选中账号", self.run_selected),
        )
        for text, slot in buttons:
            button = QPushButton(text)
            button.clicked.connect(slot)
            bar.addWidget(button)
        root.addLayout(bar)

    def add_config(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "选择账号配置", "", "INI (*.ini)")
        existing = {
            item.text()
            for row in range(self.table.rowCount())
            if (item := self.table.item(row, 1)) is not None
        }
        for path in paths:
            if path in existing:
                continue
            try:
                config = load_config(path)
                label = config.username_effective or Path(path).stem
            except Exception as exc:
                QMessageBox.warning(self, "读取失败", f"{path}: {exc}")
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, QTableWidgetItem(path))
            self.table.setItem(row, 2, QTableWidgetItem(label))

    def remove_config(self) -> None:
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)

    def selected_jobs(self) -> list[RunJob]:
        jobs: list[RunJob] = []
        for row in range(self.table.rowCount()):
            check = self.table.item(row, 0)
            if check is None or check.checkState() != Qt.CheckState.Checked:
                continue
            path_item = self.table.item(row, 1)
            label_item = self.table.item(row, 2)
            if path_item is None or label_item is None:
                continue
            path = path_item.text()
            config = load_config(path)
            jobs.append(RunJob(label_item.text(), config))
        return jobs

    def run_selected(self) -> None:
        jobs = self.selected_jobs()
        if not jobs:
            QMessageBox.information(self, "提示", "请先添加并勾选至少一个账号配置")
            return
        self.run_requested.emit(jobs, self.parallel.isChecked())
