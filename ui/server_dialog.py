# -*- coding: utf-8 -*-
"""流媒体服务器添加/编辑对话框（含鉴权配置）"""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from core.ffmpeg_wrapper import mask_credentials
from core.rtmp_builder import build_rtmp_url
from models.server import SERVER_TYPES, Server

_AUTH_HINT = {
    "SRS": "SRS 常用 ?secret=xxx（配合服务端鉴权配置）",
    "ZLMediaKit": "ZLM 常用 ?sign=xxx 或 ?token=xxx（on_publish 钩子校验）",
    "nginx-rtmp": "nginx-rtmp 常用 ?user=xxx&pass=xxx（on_publish 回调校验）",
    "其他": "按目标服务器要求填写 Query 鉴权参数",
}


class ServerDialog(QDialog):
    def __init__(self, server: Server | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑服务器" if server else "添加服务器")
        self.setMinimumWidth(520)
        self.server = server or Server()
        self._build_ui()
        self._load_values()
        self._on_auth_toggled()
        self._update_preview()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("如：中心机房 SRS")
        form.addRow("服务器名称 *", self.name_edit)

        self.type_combo = QComboBox()
        self.type_combo.addItems(SERVER_TYPES)
        self.type_combo.currentTextChanged.connect(self._on_type_changed)
        form.addRow("服务器类型", self.type_combo)

        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("192.168.1.100 或 srs.example.com")
        self.host_edit.textChanged.connect(self._update_preview)
        form.addRow("地址 *", self.host_edit)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(1935)
        self.port_spin.valueChanged.connect(self._update_preview)
        form.addRow("RTMP 端口", self.port_spin)

        self.app_edit = QLineEdit("live")
        self.app_edit.textChanged.connect(self._update_preview)
        form.addRow("应用名 (app)", self.app_edit)
        layout.addLayout(form)

        # ---- 鉴权配置 ----
        self.auth_group = QGroupBox("推流鉴权")
        auth_layout = QVBoxLayout(self.auth_group)

        self.auth_check = QCheckBox("启用推流鉴权")
        self.auth_check.toggled.connect(self._on_auth_toggled)
        auth_layout.addWidget(self.auth_check)

        self.auth_hint = QLabel(_AUTH_HINT["SRS"])
        self.auth_hint.setStyleSheet("color:#94A3B8; font-size:12px;")
        self.auth_hint.setWordWrap(True)
        auth_layout.addWidget(self.auth_hint)

        self.auth_mode_combo = QComboBox()
        self.auth_mode_combo.addItem("键值参数（key=value）", "query")
        self.auth_mode_combo.addItem("自定义 Query 模板", "custom")
        self.auth_mode_combo.currentIndexChanged.connect(self._on_auth_toggled)
        auth_layout.addWidget(self.auth_mode_combo)

        self.params_table = QTableWidget(0, 2)
        self.params_table.setHorizontalHeaderLabels(["参数名", "参数值"])
        self.params_table.horizontalHeader().setStretchLastSection(True)
        self.params_table.setColumnWidth(0, 150)
        self.params_table.setMaximumHeight(140)
        self.params_table.itemChanged.connect(lambda *_: self._update_preview())
        auth_layout.addWidget(self.params_table)

        row_btns = QHBoxLayout()
        self.add_param_btn = QPushButton("添加参数")
        self.add_param_btn.clicked.connect(self._add_param_row)
        self.del_param_btn = QPushButton("删除选中")
        self.del_param_btn.clicked.connect(self._del_param_row)
        row_btns.addWidget(self.add_param_btn)
        row_btns.addWidget(self.del_param_btn)
        row_btns.addStretch()
        auth_layout.addLayout(row_btns)

        self.custom_query_edit = QLineEdit()
        self.custom_query_edit.setPlaceholderText(
            "如：sign=abc123&t={stream_key}  （支持 {stream_key} {app} 占位符）")
        self.custom_query_edit.textChanged.connect(self._update_preview)
        auth_layout.addWidget(self.custom_query_edit)

        layout.addWidget(self.auth_group)

        layout.addWidget(QLabel("推流地址预览（以流Key \"demo\" 为例，敏感值已掩码）:"))
        self.preview_label = QLabel()
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("color:#22D3EE; font-size:12px;")
        layout.addWidget(self.preview_label)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("保存")
        btns.button(QDialogButtonBox.Ok).setObjectName("primaryBtn")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    # ---------- 数据加载/收集 ----------
    def _load_values(self):
        srv = self.server
        self.name_edit.setText(srv.name)
        idx = self.type_combo.findText(srv.type)
        self.type_combo.setCurrentIndex(max(0, idx))
        self.host_edit.setText(srv.host)
        self.port_spin.setValue(srv.port or 1935)
        self.app_edit.setText(srv.app or "live")
        self.auth_check.setChecked(bool(srv.auth_enabled))
        self.auth_mode_combo.setCurrentIndex(
            max(0, self.auth_mode_combo.findData(srv.auth_type)))
        self.custom_query_edit.setText(srv.custom_query)
        for k, v in (srv.auth_params or {}).items():
            self._add_param_row(k, str(v))

    def _add_param_row(self, key: str = "", value: str = ""):
        r = self.params_table.rowCount()
        self.params_table.insertRow(r)
        self.params_table.setItem(r, 0, QTableWidgetItem(key if isinstance(key, str) else ""))
        self.params_table.setItem(r, 1, QTableWidgetItem(value))

    def _del_param_row(self):
        r = self.params_table.currentRow()
        if r >= 0:
            self.params_table.removeRow(r)
            self._update_preview()

    def _collect(self) -> Server:
        params = {}
        for r in range(self.params_table.rowCount()):
            k_item = self.params_table.item(r, 0)
            v_item = self.params_table.item(r, 1)
            k = (k_item.text() if k_item else "").strip()
            v = (v_item.text() if v_item else "").strip()
            if k:
                params[k] = v
        return Server(
            id=self.server.id,
            name=self.name_edit.text().strip(),
            type=self.type_combo.currentText(),
            host=self.host_edit.text().strip(),
            port=self.port_spin.value(),
            app=self.app_edit.text().strip() or "live",
            auth_enabled=self.auth_check.isChecked(),
            auth_type=self.auth_mode_combo.currentData(),
            auth_params=params,
            custom_query=self.custom_query_edit.text().strip(),
        )

    # ---------- 交互 ----------
    def _on_type_changed(self, text: str):
        self.auth_hint.setText(_AUTH_HINT.get(text, _AUTH_HINT["其他"]))

    def _on_auth_toggled(self):
        enabled = self.auth_check.isChecked()
        mode = self.auth_mode_combo.currentData()
        self.auth_mode_combo.setEnabled(enabled)
        is_query = mode == "query"
        self.params_table.setVisible(enabled and is_query)
        self.add_param_btn.setVisible(enabled and is_query)
        self.del_param_btn.setVisible(enabled and is_query)
        self.custom_query_edit.setVisible(enabled and not is_query)
        self._update_preview()
        self.adjustSize()

    def _update_preview(self):
        srv = self._collect()
        if not srv.host:
            self.preview_label.setText("（请先填写服务器地址）")
            return
        self.preview_label.setText(mask_credentials(build_rtmp_url(srv, "demo")))

    def _on_accept(self):
        srv = self._collect()
        if not srv.name:
            QMessageBox.warning(self, "校验失败", "请填写服务器名称")
            return
        if not srv.host:
            QMessageBox.warning(self, "校验失败", "请填写服务器地址")
            return
        self.server = srv
        self.accept()

    def result_server(self) -> Server:
        return self.server
