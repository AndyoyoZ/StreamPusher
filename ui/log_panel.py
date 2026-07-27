# -*- coding: utf-8 -*-
"""日志页：应用日志 + 各任务 FFmpeg 日志，分级过滤、缓冲节流刷新"""
import html
from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

from logger.app_logger import log_emitter

_LEVEL_COLOR = {
    "DEBUG": "#64748B",
    "INFO": "#94A3B8",
    "WARNING": "#F59E0B",
    "ERROR": "#EF4444",
    "CRITICAL": "#EF4444",
}

_MAX_BLOCKS = 5000


class LogPanel(QWidget):
    def __init__(self, task_mgr, parent=None):
        super().__init__(parent)
        self.task_mgr = task_mgr
        self._buffer: list[tuple[str, str, str]] = []  # (level, source, text)
        self._build_ui()

        # 缓冲 + 节流刷新，避免高频日志导致 UI 卡顿
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(200)
        self._flush_timer.timeout.connect(self._flush)
        self._flush_timer.start()

        log_emitter.message.connect(self._on_app_log)
        task_mgr.task_log.connect(self._on_task_log)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("日志")
        title.setObjectName("pageTitle")
        desc = QLabel("应用日志与各推流任务 FFmpeg 输出（文件位于 log/ 目录，自动轮转）")
        desc.setObjectName("pageDesc")
        layout.addWidget(title)
        layout.addWidget(desc)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("级别:"))
        self.level_combo = QComboBox()
        self.level_combo.addItems(["全部", "INFO", "WARNING", "ERROR"])
        bar.addWidget(self.level_combo)
        bar.addSpacing(12)
        bar.addWidget(QLabel("来源过滤:"))
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("输入任务名/来源关键字")
        self.source_edit.setMaximumWidth(220)
        bar.addWidget(self.source_edit)
        bar.addStretch()
        clear_btn = QPushButton("清空显示")
        clear_btn.clicked.connect(lambda: self.view.clear())
        bar.addWidget(clear_btn)
        layout.addLayout(bar)

        self.view = QPlainTextEdit()
        self.view.setObjectName("logView")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(_MAX_BLOCKS)
        layout.addWidget(self.view)

    # ---------- 日志接收 ----------
    def _on_app_log(self, level: str, source: str, text: str):
        self._buffer.append((level, source, text))

    def _on_task_log(self, task_id: str, level: str, text: str):
        cfg = self.task_mgr.get(task_id)
        name = cfg.name if cfg else task_id
        self._buffer.append((level, f"任务:{name}", text))

    # ---------- 过滤与刷新 ----------
    def _passes_filter(self, level: str, source: str) -> bool:
        want = self.level_combo.currentText()
        if want != "全部":
            order = {"INFO": 1, "WARNING": 2, "ERROR": 3}
            if order.get(level.upper(), 1) < order.get(want, 1):
                return False
        kw = self.source_edit.text().strip()
        if kw and kw not in source:
            return False
        return True

    def _flush(self):
        if not self._buffer:
            return
        items, self._buffer = self._buffer, []
        parts = []
        now = datetime.now().strftime("%H:%M:%S")
        for level, source, text in items:
            if not self._passes_filter(level, source):
                continue
            color = _LEVEL_COLOR.get(level.upper(), "#94A3B8")
            parts.append(
                f'<span style="color:#475569">{now}</span> '
                f'<span style="color:{color}">[{level}]</span> '
                f'<span style="color:#38BDF8">[{html.escape(source)}]</span> '
                f'<span style="color:#CBD5E1">{html.escape(text)}</span>')
        if parts:
            self.view.appendHtml("<br>".join(parts))
