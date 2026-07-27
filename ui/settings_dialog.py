# -*- coding: utf-8 -*-
"""设置页：FFmpeg 路径检测、探测参数、HTTP 远程 API、配置导入导出"""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QFrame,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from core.ffmpeg_wrapper import check_version, find_executable
from logger.app_logger import get_app_logger


class NoWheelSpinBox(QSpinBox):
    """屏蔽鼠标滚轮改变数值，避免误触修改配置参数"""

    def wheelEvent(self, event):
        event.ignore()


class SettingsPage(QWidget):
    settings_saved = Signal()  # 配置保存后发出，供主程序感知（如重启 HTTP 服务）

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.log = get_app_logger()
        self._build_ui()
        self._load_values()
        self._detect()

    def _build_ui(self):
        # 外层仅放一个可滚动区域：窗口高度不足时整体出现纵向滚动条，
        # 内部控件保持自然高度，文字始终清晰可见。
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        content = QWidget()
        content.setObjectName("settingsContent")
        content.setMinimumHeight(560)  # 保证最小可读高度，超出则滚动
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("设置")
        title.setObjectName("pageTitle")
        desc = QLabel("FFmpeg 路径、探测参数与配置管理")
        desc.setObjectName("pageDesc")
        layout.addWidget(title)
        layout.addWidget(desc)

        # ---- FFmpeg ----
        ff_group = QGroupBox("FFmpeg 配置")
        ff_form = QFormLayout(ff_group)

        row1 = QHBoxLayout()
        self.ffmpeg_edit = QLineEdit()
        self.ffmpeg_edit.setPlaceholderText(
            "留空自动查找：程序目录 ffmpeg/ 文件夹 或 系统 PATH")
        btn1 = QPushButton("浏览...")
        btn1.clicked.connect(lambda: self._browse(self.ffmpeg_edit, "ffmpeg"))
        row1.addWidget(self.ffmpeg_edit)
        row1.addWidget(btn1)
        ff_form.addRow("ffmpeg 路径", row1)

        row2 = QHBoxLayout()
        self.ffprobe_edit = QLineEdit()
        self.ffprobe_edit.setPlaceholderText("留空自动查找（在线探测需要）")
        btn2 = QPushButton("浏览...")
        btn2.clicked.connect(lambda: self._browse(self.ffprobe_edit, "ffprobe"))
        row2.addWidget(self.ffprobe_edit)
        row2.addWidget(btn2)
        ff_form.addRow("ffprobe 路径", row2)

        detect_row = QHBoxLayout()
        detect_btn = QPushButton("检测 FFmpeg")
        detect_btn.setObjectName("primaryBtn")
        detect_btn.clicked.connect(self._save_and_detect)
        detect_row.addWidget(detect_btn)
        detect_row.addStretch()
        ff_form.addRow("", detect_row)

        self.ffmpeg_status = QLabel("未检测")
        self.ffmpeg_status.setWordWrap(True)
        ff_form.addRow("检测结果", self.ffmpeg_status)
        layout.addWidget(ff_group)

        # ---- 探测参数 ----
        probe_group = QGroupBox("在线探测")
        probe_form = QFormLayout(probe_group)
        self.probe_timeout_spin = NoWheelSpinBox()
        self.probe_timeout_spin.setRange(3, 60)
        self.probe_timeout_spin.setSuffix(" 秒")
        self.probe_timeout_spin.setValue(12)
        probe_form.addRow("节点探测超时", self.probe_timeout_spin)
        layout.addWidget(probe_group)

        # ---- 日志管理 ----
        log_group = QGroupBox("日志管理")
        log_form = QFormLayout(log_group)
        self.log_retention_spin = QSpinBox()
        self.log_retention_spin.setRange(1, 365)
        self.log_retention_spin.setSuffix(" 天")
        self.log_retention_spin.setValue(30)
        log_form.addRow("日志保存天数", self.log_retention_spin)
        log_form.addRow(QLabel(
            "日志文件保存在程序目录下 logs/ 目录，超过保存天数的文件将自动清理"))
        layout.addWidget(log_group)

        # ---- HTTP 远程 API ----
        api_group = QGroupBox("HTTP 远程 API")
        api_form = QFormLayout(api_group)
        self.http_enabled_check = QCheckBox("启用 HTTP 远程 API（重启后生效）")
        api_form.addRow("", self.http_enabled_check)
        self.http_host_edit = QLineEdit()
        self.http_host_edit.setPlaceholderText("0.0.0.0（监听所有网卡）")
        api_form.addRow("监听地址", self.http_host_edit)
        self.http_port_spin = NoWheelSpinBox()
        self.http_port_spin.setRange(1, 65535)
        self.http_port_spin.setValue(8900)
        api_form.addRow("监听端口", self.http_port_spin)
        self.api_token_edit = QLineEdit()
        self.api_token_edit.setPlaceholderText("留空=不鉴权；建议设置访问令牌")
        self.api_token_edit.setEchoMode(QLineEdit.Password)
        api_form.addRow("访问令牌", self.api_token_edit)
        api_form.addRow(QLabel(
            "启用后可通过 http://<地址>:<端口>/api/... 远程查看配置、节点状态并控制推流"))
        layout.addWidget(api_group)

        # ---- 配置管理 ----
        cfg_group = QGroupBox("配置管理")
        cfg_layout = QHBoxLayout(cfg_group)
        export_btn = QPushButton("导出配置...")
        export_btn.clicked.connect(self._export)
        import_btn = QPushButton("导入配置...")
        import_btn.clicked.connect(self._import)
        cfg_layout.addWidget(export_btn)
        cfg_layout.addWidget(import_btn)
        cfg_layout.addStretch()
        layout.addWidget(cfg_group)

        save_row = QHBoxLayout()
        save_btn = QPushButton("保存设置")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save)
        save_row.addWidget(save_btn)
        save_row.addStretch()
        layout.addLayout(save_row)

        scroll.setWidget(content)
        outer.addWidget(scroll)

    # ---------- 数据 ----------
    def _load_values(self):
        self.ffmpeg_edit.setText(self.store.get_setting("ffmpeg_path", ""))
        self.ffprobe_edit.setText(self.store.get_setting("ffprobe_path", ""))
        try:
            self.probe_timeout_spin.setValue(
                int(self.store.get_setting("probe_timeout", "12")))
        except ValueError:
            pass
        try:
            self.log_retention_spin.setValue(
                int(self.store.get_setting("log_retention_days", "30")))
        except ValueError:
            pass
        self.http_enabled_check.setChecked(
            self.store.get_setting("http_enabled", "0") in ("1", "true", "True"))
        self.http_host_edit.setText(self.store.get_setting("http_host", "0.0.0.0"))
        try:
            self.http_port_spin.setValue(
                int(self.store.get_setting("http_port", "8900")))
        except ValueError:
            pass
        self.api_token_edit.setText(self.store.get_setting("api_token", ""))

    def _save(self):
        self.store.set_setting("ffmpeg_path", self.ffmpeg_edit.text().strip())
        self.store.set_setting("ffprobe_path", self.ffprobe_edit.text().strip())
        self.store.set_setting("probe_timeout",
                               str(self.probe_timeout_spin.value()))
        self.store.set_setting("log_retention_days",
                               str(self.log_retention_spin.value()))
        self.store.set_setting(
            "http_enabled",
            "1" if self.http_enabled_check.isChecked() else "0")
        self.store.set_setting("http_host",
                               self.http_host_edit.text().strip() or "0.0.0.0")
        self.store.set_setting("http_port", str(self.http_port_spin.value()))
        self.store.set_setting("api_token", self.api_token_edit.text().strip())
        self.log.info("设置已保存")
        self.settings_saved.emit()
        QMessageBox.information(
            self, "成功",
            "设置已保存。HTTP 远程 API 相关修改需重启程序后方完全生效")

    def _save_and_detect(self):
        self.store.set_setting("ffmpeg_path", self.ffmpeg_edit.text().strip())
        self.store.set_setting("ffprobe_path", self.ffprobe_edit.text().strip())
        self._detect()

    def _detect(self):
        ffmpeg = find_executable("ffmpeg", self.ffmpeg_edit.text().strip())
        ffprobe = find_executable("ffprobe", self.ffprobe_edit.text().strip())
        lines = []
        ok = True
        if ffmpeg:
            ver = check_version(ffmpeg)
            lines.append(f"✔ ffmpeg {ver}  ({ffmpeg})")
        else:
            ok = False
            lines.append("✘ 未找到 ffmpeg，请安装或指定路径")
        if ffprobe:
            ver = check_version(ffprobe)
            lines.append(f"✔ ffprobe {ver}  ({ffprobe})")
        else:
            lines.append("✘ 未找到 ffprobe（在线流探测将退化为 TCP 探测）")
        self.ffmpeg_status.setText("\n".join(lines))
        self.ffmpeg_status.setStyleSheet(
            f"color:{'#22C55E' if ok else '#EF4444'}; font-size:12px;")

    # ---------- 操作 ----------
    def _browse(self, edit: QLineEdit, name: str):
        filt = "可执行文件 (*.exe)" if os.name == "nt" else "所有文件 (*)"
        path, _ = QFileDialog.getOpenFileName(self, f"选择 {name}", "", filt)
        if path:
            edit.setText(path)

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出配置", "stream_pusher_config.json", "JSON (*.json)")
        if not path:
            return
        if self.store.export_json(path):
            QMessageBox.information(self, "成功", f"配置已导出到\n{path}")
        else:
            QMessageBox.critical(self, "失败", "配置导出失败，详见日志")

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "导入配置", "", "JSON (*.json)")
        if not path:
            return
        try:
            counts = self.store.import_json(path)
        except (OSError, ValueError) as e:
            QMessageBox.critical(self, "失败", f"配置导入失败：{e}")
            return
        self._load_values()
        QMessageBox.information(
            self, "成功",
            "导入完成：相机 {cameras} 台，服务器 {servers} 个，任务 {tasks} 个\n"
            "请重启程序以完全生效".format(**counts))
