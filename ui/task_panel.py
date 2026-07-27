# -*- coding: utf-8 -*-
"""推流任务页：任务表格、启停/批量操作、任务编辑对话框"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from core.ffmpeg_wrapper import mask_credentials
from core.rtmp_builder import build_rtmp_url
from models.task import STATE_COLOR, STATE_TEXT, StreamTaskConfig, TaskState


class TaskDialog(QDialog):
    """推流任务添加/编辑对话框（支持相机 RTSP 与本地 MP4 文件两种信号源）"""

    def __init__(self, camera_mgr, server_mgr,
                 cfg: StreamTaskConfig | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑任务" if cfg else "添加任务")
        self.setMinimumWidth(480)
        self.cfg = cfg or StreamTaskConfig()
        self.camera_mgr = camera_mgr
        self.server_mgr = server_mgr
        self._build_ui()
        self._load_values()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        self._form = form

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("如：大门东侧 -> 中心SRS")
        form.addRow("任务名称 *", self.name_edit)

        self.source_combo = QComboBox()
        self.source_combo.addItem("相机 (RTSP)", "camera")
        self.source_combo.addItem("本地文件 (MP4)", "file")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        form.addRow("信号源类型", self.source_combo)

        self.camera_combo = QComboBox()
        for cam in self.camera_mgr.list_all():
            self.camera_combo.addItem(cam.name, cam.id)
        form.addRow("相机 *", self.camera_combo)

        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("选择本地 MP4 文件")
        self.file_browse = QPushButton("浏览")
        self.file_browse.clicked.connect(self._browse_file)
        file_h = QHBoxLayout()
        file_h.addWidget(self.file_edit)
        file_h.addWidget(self.file_browse)
        self.file_row = QWidget()
        self.file_row.setLayout(file_h)
        form.addRow("本地文件 *", self.file_row)

        self.loop_check = QCheckBox("循环推流（文件播完自动重播）")
        form.addRow("", self.loop_check)

        self.server_combo = QComboBox()
        for srv in self.server_mgr.list_all():
            self.server_combo.addItem(f"{srv.name} ({srv.type})", srv.id)
        form.addRow("目标服务器 *", self.server_combo)

        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("留空则使用任务ID，如 camera01")
        form.addRow("流 Key", self.key_edit)

        self.auto_check = QCheckBox("程序启动时自动开始推流")
        form.addRow("", self.auto_check)
        layout.addLayout(form)

        # 转码参数
        tc_group = QGroupBox("转码设置（默认关闭，直接转封装推流）")
        tc_form = QFormLayout(tc_group)
        self.tc_check = QCheckBox("启用转码（H.264 + AAC，CPU 占用较高）")
        self.tc_check.toggled.connect(self._on_tc_toggled)
        tc_form.addRow(self.tc_check)
        self.bitrate_edit = QLineEdit("2000k")
        tc_form.addRow("视频码率", self.bitrate_edit)
        self.res_edit = QLineEdit()
        self.res_edit.setPlaceholderText("如 1280x720，留空不缩放")
        tc_form.addRow("分辨率", self.res_edit)
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(0, 120)
        self.fps_spin.setSpecialValueText("不修改")
        tc_form.addRow("帧率", self.fps_spin)
        layout.addWidget(tc_group)

        # 重连参数
        rc_group = QGroupBox("重连策略（拉流/推流断开自动重连，指数退避）")
        rc_form = QFormLayout(rc_group)
        self.retries_spin = QSpinBox()
        self.retries_spin.setRange(0, 9999)
        self.retries_spin.setSpecialValueText("无限重试")
        rc_form.addRow("最大重试次数", self.retries_spin)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 600)
        self.interval_spin.setSuffix(" 秒")
        self.interval_spin.setValue(5)
        rc_form.addRow("基础重连间隔", self.interval_spin)
        self.max_interval_spin = QSpinBox()
        self.max_interval_spin.setRange(1, 3600)
        self.max_interval_spin.setSuffix(" 秒")
        self.max_interval_spin.setValue(60)
        rc_form.addRow("最大重连间隔", self.max_interval_spin)
        layout.addWidget(rc_group)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("保存")
        btns.button(QDialogButtonBox.Ok).setObjectName("primaryBtn")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _load_values(self):
        cfg = self.cfg
        self.name_edit.setText(cfg.name)
        idx = self.source_combo.findData(cfg.source_type or "camera")
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        idx = self.camera_combo.findData(cfg.camera_id)
        if idx >= 0:
            self.camera_combo.setCurrentIndex(idx)
        idx = self.server_combo.findData(cfg.server_id)
        if idx >= 0:
            self.server_combo.setCurrentIndex(idx)
        self.file_edit.setText(cfg.file_path or "")
        self.loop_check.setChecked(cfg.loop_file)
        self.key_edit.setText(cfg.stream_key)
        self.auto_check.setChecked(cfg.auto_start)
        self.tc_check.setChecked(cfg.transcode_enabled)
        self.bitrate_edit.setText(cfg.video_bitrate)
        self.res_edit.setText(cfg.resolution)
        self.fps_spin.setValue(cfg.fps or 0)
        self.retries_spin.setValue(cfg.max_retries or 0)
        self.interval_spin.setValue(cfg.retry_interval or 5)
        self.max_interval_spin.setValue(cfg.max_retry_interval or 60)
        self._on_tc_toggled()
        self._on_source_changed()

    def _on_tc_toggled(self):
        on = self.tc_check.isChecked()
        for w in (self.bitrate_edit, self.res_edit, self.fps_spin):
            w.setEnabled(on)

    def _on_source_changed(self):
        is_file = self.source_combo.currentData() == "file"
        self.camera_combo.setVisible(not is_file)
        self.file_row.setVisible(is_file)
        self.loop_check.setVisible(is_file)
        # 同步对应行标签的可见性
        cam_label = self._form.labelForField(self.camera_combo)
        file_label = self._form.labelForField(self.file_row)
        loop_label = self._form.labelForField(self.loop_check)
        if cam_label:
            cam_label.setVisible(not is_file)
        if file_label:
            file_label.setVisible(is_file)
        if loop_label:
            loop_label.setVisible(is_file)

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "",
            "视频文件 (*.mp4 *.flv *.ts *.mkv *.mov);;所有文件 (*.*)")
        if path:
            self.file_edit.setText(path)

    def _on_accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "校验失败", "请填写任务名称")
            return
        if self.server_combo.count() == 0:
            QMessageBox.warning(self, "校验失败", "请先在“服务器管理”中添加流媒体服务器")
            return
        source_type = self.source_combo.currentData()
        if source_type == "file":
            if not self.file_edit.text().strip():
                QMessageBox.warning(self, "校验失败", "请选择本地视频文件")
                return
            if not os.path.isfile(self.file_edit.text().strip()):
                QMessageBox.warning(self, "校验失败", "所选文件不存在")
                return
        else:
            if self.camera_combo.count() == 0:
                QMessageBox.warning(self, "校验失败", "请先在“相机管理”中添加相机")
                return
        res = self.res_edit.text().strip()
        if res and "x" not in res.lower():
            QMessageBox.warning(self, "校验失败", "分辨率格式应为 宽x高，如 1280x720")
            return
        if source_type == "file":
            camera_id = ""
            file_path = self.file_edit.text().strip()
            loop_file = self.loop_check.isChecked()
        else:
            camera_id = self.camera_combo.currentData()
            file_path = ""
            loop_file = False
        self.cfg = StreamTaskConfig(
            id=self.cfg.id,
            name=self.name_edit.text().strip(),
            camera_id=camera_id,
            server_id=self.server_combo.currentData(),
            stream_key=self.key_edit.text().strip(),
            auto_start=self.auto_check.isChecked(),
            source_type=source_type,
            file_path=file_path,
            loop_file=loop_file,
            transcode_enabled=self.tc_check.isChecked(),
            video_bitrate=self.bitrate_edit.text().strip() or "2000k",
            resolution=res,
            fps=self.fps_spin.value(),
            max_retries=self.retries_spin.value(),
            retry_interval=self.interval_spin.value(),
            max_retry_interval=self.max_interval_spin.value(),
        )
        self.accept()

    def result_config(self) -> StreamTaskConfig:
        return self.cfg


class TaskPanel(QWidget):
    """推流任务列表页"""
    COL_NAME, COL_CAM, COL_SRV, COL_URL, COL_STATE, COL_STATS = range(6)

    def __init__(self, camera_mgr, server_mgr, task_mgr, parent=None):
        super().__init__(parent)
        self.camera_mgr = camera_mgr
        self.server_mgr = server_mgr
        self.task_mgr = task_mgr
        self._build_ui()
        self.refresh()

        task_mgr.changed.connect(self.refresh)
        task_mgr.task_state_changed.connect(self._on_state_changed)
        task_mgr.task_stats.connect(self._on_stats)
        camera_mgr.changed.connect(self.refresh)
        server_mgr.changed.connect(self.refresh)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("推流任务")
        title.setObjectName("pageTitle")
        desc = QLabel("管理 RTSP / 本地文件 -> RTMP 推流任务，支持批量启停与自动重连")
        desc.setObjectName("pageDesc")
        layout.addWidget(title)
        layout.addWidget(desc)

        bar = QHBoxLayout()
        add_btn = QPushButton("添加任务")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._add_task)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self._edit_task)
        del_btn = QPushButton("删除")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._del_task)
        bar.addWidget(add_btn)
        bar.addWidget(edit_btn)
        bar.addWidget(del_btn)
        bar.addSpacing(20)
        start_btn = QPushButton("启动")
        start_btn.setObjectName("successBtn")
        start_btn.clicked.connect(self._start_task)
        stop_btn = QPushButton("停止")
        stop_btn.clicked.connect(self._stop_task)
        start_all_btn = QPushButton("全部启动")
        start_all_btn.setObjectName("successBtn")
        start_all_btn.clicked.connect(self.task_mgr.start_all)
        stop_all_btn = QPushButton("全部停止")
        stop_all_btn.setObjectName("dangerBtn")
        stop_all_btn.clicked.connect(self.task_mgr.stop_all)
        bar.addWidget(start_btn)
        bar.addWidget(stop_btn)
        bar.addWidget(start_all_btn)
        bar.addWidget(stop_all_btn)
        bar.addStretch()
        layout.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["任务名称", "来源", "服务器", "推流地址", "状态", "速率/进度"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(True)
        self.table.setColumnWidth(self.COL_NAME, 160)
        self.table.setColumnWidth(self.COL_CAM, 130)
        self.table.setColumnWidth(self.COL_SRV, 130)
        self.table.setColumnWidth(self.COL_URL, 260)
        self.table.setColumnWidth(self.COL_STATE, 90)
        self.table.doubleClicked.connect(self._edit_task)
        layout.addWidget(self.table)

    # ---------- 数据渲染 ----------
    def refresh(self):
        configs = self.task_mgr.list_all()
        self.table.setRowCount(len(configs))
        for row, cfg in enumerate(configs):
            srv = self.server_mgr.get(cfg.server_id)
            if cfg.source_type == "file":
                src_text = (os.path.basename(cfg.file_path)
                            if cfg.file_path else "（未指定文件）")
                if cfg.loop_file:
                    src_text += " ⟳"
            else:
                cam = self.camera_mgr.get(cfg.camera_id)
                src_text = cam.name if cam else "（相机已删除）"
            url = ""
            if srv:
                url = mask_credentials(
                    build_rtmp_url(srv, cfg.stream_key or cfg.id))

            name_item = QTableWidgetItem(cfg.name)
            name_item.setData(Qt.UserRole, cfg.id)
            self.table.setItem(row, self.COL_NAME, name_item)
            self.table.setItem(row, self.COL_CAM, QTableWidgetItem(src_text))
            self.table.setItem(row, self.COL_SRV, QTableWidgetItem(
                srv.name if srv else "（服务器已删除）"))
            self.table.setItem(row, self.COL_URL, QTableWidgetItem(url))
            self.table.setItem(row, self.COL_STATE, QTableWidgetItem(""))
            self.table.setItem(row, self.COL_STATS, QTableWidgetItem(""))
            self._render_state(row, self.task_mgr.get_state(cfg.id))

    def _render_state(self, row: int, state: TaskState):
        item = self.table.item(row, self.COL_STATE)
        if not item:
            return
        item.setText("● " + STATE_TEXT.get(state, str(state)))
        item.setForeground(QColor(STATE_COLOR.get(state, "#94A3B8")))

    def _row_of_task(self, task_id: str) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, self.COL_NAME)
            if item and item.data(Qt.UserRole) == task_id:
                return row
        return -1

    def _selected_task_id(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, self.COL_NAME)
        return item.data(Qt.UserRole) if item else ""

    # ---------- 信号响应 ----------
    def _on_state_changed(self, task_id: str, state: str):
        row = self._row_of_task(task_id)
        if row >= 0:
            try:
                self._render_state(row, TaskState(state))
            except ValueError:
                pass
            if state in (TaskState.STOPPED.value, TaskState.ERROR.value,
                         TaskState.RECONNECTING.value):
                stats = self.table.item(row, self.COL_STATS)
                if stats:
                    stats.setText("")

    def _on_stats(self, task_id: str, line: str):
        row = self._row_of_task(task_id)
        if row >= 0:
            item = self.table.item(row, self.COL_STATS)
            if item:
                item.setText(line)

    # ---------- 操作 ----------
    def _add_task(self):
        if not self.server_mgr.list_all():
            QMessageBox.information(self, "提示", "请先在“服务器管理”中添加流媒体服务器")
            return
        dlg = TaskDialog(self.camera_mgr, self.server_mgr, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.task_mgr.save(dlg.result_config())

    def _edit_task(self):
        tid = self._selected_task_id()
        cfg = self.task_mgr.get(tid) if tid else None
        if not cfg:
            return
        state = self.task_mgr.get_state(tid)
        if state in (TaskState.RUNNING, TaskState.STARTING,
                     TaskState.RECONNECTING):
            QMessageBox.information(self, "提示", "请先停止该任务再编辑")
            return
        dlg = TaskDialog(self.camera_mgr, self.server_mgr, cfg, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.task_mgr.save(dlg.result_config())

    def _del_task(self):
        tid = self._selected_task_id()
        cfg = self.task_mgr.get(tid) if tid else None
        if not cfg:
            return
        if QMessageBox.question(self, "确认删除",
                                f"确定删除任务「{cfg.name}」？") == QMessageBox.Yes:
            self.task_mgr.remove(tid)

    def _start_task(self):
        tid = self._selected_task_id()
        if tid:
            self.task_mgr.start_task(tid)

    def _stop_task(self):
        tid = self._selected_task_id()
        if tid:
            self.task_mgr.stop_task(tid)
