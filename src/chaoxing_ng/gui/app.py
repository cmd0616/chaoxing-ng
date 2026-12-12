"""Main window and application entry point for the PySide6 GUI."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QTabWidget

from ..config import load_config
from .accounts import AccountsPanel
from .adapters import LogBridge, QtInteractor, QtReporter
from .config_form import ConfigForm
from .run_panel import RunPanel


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("chaoxing-ng · 图形界面")
        self.resize(1280, 820)

        self.reporter = QtReporter(self)
        self.interactor = QtInteractor(self)
        self.log_bridge = LogBridge(self.reporter)
        self.log_bridge.setLevel(logging.INFO)
        root_logger = logging.getLogger()
        root_logger.addHandler(self.log_bridge)
        root_logger.setLevel(logging.INFO)

        self.config_form = ConfigForm(self)
        self.run_panel = RunPanel(self.reporter, self.interactor, self)
        self.accounts = AccountsPanel(self)

        tabs = QTabWidget()
        tabs.addTab(self.run_panel, "运行台")
        tabs.addTab(self.config_form, "配置")
        tabs.addTab(self.accounts, "多账号")
        self.setCentralWidget(tabs)

        self.config_form.config_changed.connect(self._on_config_changed)
        self.accounts.run_requested.connect(self.run_panel.start)

        self._build_menu()
        self.statusBar().showMessage("就绪")
        self._load_default_config()

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("文件")
        open_action = QAction("打开配置", self)
        open_action.triggered.connect(self.config_form.open_config)
        file_menu.addAction(open_action)
        save_action = QAction("保存配置", self)
        save_action.triggered.connect(self.config_form.save_config)
        file_menu.addAction(save_action)
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        run_menu = self.menuBar().addMenu("运行")
        start_action = QAction("开始运行", self)
        start_action.triggered.connect(lambda: self.run_panel.start())
        run_menu.addAction(start_action)
        stop_action = QAction("停止", self)
        stop_action.triggered.connect(lambda: self.run_panel.stop())
        run_menu.addAction(stop_action)

        help_menu = self.menuBar().addMenu("帮助")
        about_action = QAction("关于", self)
        about_action.triggered.connect(
            lambda: QMessageBox.about(
                self,
                "关于 chaoxing-ng",
                "chaoxing-ng GUI\n\n基于 PySide6 的图形界面，复用 CLI 的引擎层。\n遵循 GPL-3.0 许可证。",
            )
        )
        help_menu.addAction(about_action)

    def _load_default_config(self) -> None:
        candidate = Path("config.ini")
        if candidate.exists():
            self.config_form.load(candidate)

    def _on_config_changed(self) -> None:
        path = self.config_form.path
        if path is None:
            return
        try:
            load_config(path)
        except Exception as exc:
            self.statusBar().showMessage(f"配置可能无效: {exc}")
            return
        self.run_panel.set_config(path)
        self.statusBar().showMessage(f"已加载配置: {path}")

    def closeEvent(self, event: object) -> None:  # noqa: N802 - Qt callback name
        if self.run_panel.worker is not None and self.run_panel.worker.isRunning():
            answer = QMessageBox.question(
                self, "确认退出", "任务正在运行，确定要停止并退出吗？"
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()  # type: ignore[attr-defined]
                return
            self.run_panel.worker.stop()
            self.run_panel.worker.wait(3000)
        root_logger = logging.getLogger()
        root_logger.removeHandler(self.log_bridge)
        event.accept()  # type: ignore[attr-defined]


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("chaoxing-ng")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
