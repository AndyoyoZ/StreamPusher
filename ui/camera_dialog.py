# -*- coding: utf-8 -*-
"""相机添加/编辑对话框：品牌模板生成 或 直接填写 RTSP 地址"""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QLineEdit, QMessageBox, QSpinBox,
                               QVBoxLayout, QWidget)

from core.ffmpeg_wrapper import mask_credentials
from core.rtsp_templates import BRANDS, CUSTOM_TEMPLATE_HINT, build_rtsp_url
from models.camera import Camera


class CameraDialog(QDialog):
    def __init__(self, camera: Camera | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑相机" if camera else "添加相机")
        self.setMinimumWidth(480)
        self.camera = camera or Camera()
        self._build_ui()
        self._load_values()
        self._on_brand_changed()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("如：大门东侧枪机")
        form.addRow("相机名称 *", self.name_edit)

        self.brand_combo = QComboBox()
        for key, label in BRANDS:
            self.brand_combo.addItem(label, key)
        self.brand_combo.currentIndexChanged.connect(self._on_brand_changed)
        form.addRow("品牌 / 方式", self.brand_combo)

        # 直接填写 RTSP
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("rtsp://user:pass@192.168.1.64:554/...")
        self.url_edit.textChanged.connect(self._update_preview)
        self.url_row = QLabel("RTSP 地址 *")
        form.addRow(self.url_row, self.url_edit)

        # 品牌模板字段
        self.ip_edit = QLineEdit()
        self.ip_edit.setPlaceholderText("192.168.1.64")
        self.ip_edit.textChanged.connect(self._update_preview)
        self.ip_row = QLabel("IP 地址 *")
        form.addRow(self.ip_row, self.ip_edit)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(554)
        self.port_spin.valueChanged.connect(self._update_preview)
        self.port_row = QLabel("RTSP 端口")
        form.addRow(self.port_row, self.port_spin)

        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("admin")
        self.user_edit.textChanged.connect(self._update_preview)
        self.user_row = QLabel("用户名")
        form.addRow(self.user_row, self.user_edit)

        self.pwd_edit = QLineEdit()
        self.pwd_edit.setEchoMode(QLineEdit.Password)
        self.pwd_edit.textChanged.connect(self._update_preview)
        self.pwd_row = QLabel("密码")
        form.addRow(self.pwd_row, self.pwd_edit)

        self.channel_spin = QSpinBox()
        self.channel_spin.setRange(1, 128)
        self.channel_spin.valueChanged.connect(self._update_preview)
        self.channel_row = QLabel("通道号")
        form.addRow(self.channel_row, self.channel_spin)

        self.stream_combo = QComboBox()
        self.stream_combo.addItem("主码流", "main")
        self.stream_combo.addItem("子码流", "sub")
        self.stream_combo.currentIndexChanged.connect(self._update_preview)
        self.stream_row = QLabel("码流类型")
        form.addRow(self.stream_row, self.stream_combo)

        # 自定义模板
        self.template_edit = QLineEdit()
        self.template_edit.setPlaceholderText(
            "rtsp://{username}:{password}@{ip}:{port}/...")
        self.template_edit.setToolTip(CUSTOM_TEMPLATE_HINT)
        self.template_edit.textChanged.connect(self._update_preview)
        self.template_row = QLabel("URL 模板 *")
        form.addRow(self.template_row, self.template_edit)

        self.transport_combo = QComboBox()
        self.transport_combo.addItem("TCP（推荐）", "tcp")
        self.transport_combo.addItem("UDP", "udp")
        form.addRow("拉流协议", self.transport_combo)

        layout.addLayout(form)

        self.preview_label = QLabel()
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("color:#22D3EE; font-size:12px;")
        layout.addWidget(QLabel("生成的 RTSP 地址预览（凭证已掩码）:"))
        layout.addWidget(self.preview_label)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("保存")
        btns.button(QDialogButtonBox.Ok).setObjectName("primaryBtn")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _load_values(self):
        cam = self.camera
        self.name_edit.setText(cam.name)
        idx = self.brand_combo.findData(cam.brand)
        self.brand_combo.setCurrentIndex(max(0, idx))
        self.url_edit.setText(cam.rtsp_url)
        self.ip_edit.setText(cam.ip)
        self.port_spin.setValue(cam.port or 554)
        self.user_edit.setText(cam.username)
        self.pwd_edit.setText(cam.password)
        self.channel_spin.setValue(cam.channel or 1)
        self.stream_combo.setCurrentIndex(
            max(0, self.stream_combo.findData(cam.stream_type)))
        self.template_edit.setText(cam.custom_template)
        self.transport_combo.setCurrentIndex(
            max(0, self.transport_combo.findData(cam.transport)))

    def _on_brand_changed(self):
        brand = self.brand_combo.currentData()
        is_direct = brand == "direct"
        is_custom = brand == "custom"
        for w in (self.url_row, self.url_edit):
            w.setVisible(is_direct)
        for w in (self.template_row, self.template_edit):
            w.setVisible(is_custom)
        for w in (self.ip_row, self.ip_edit, self.port_row, self.port_spin,
                  self.user_row, self.user_edit, self.pwd_row, self.pwd_edit,
                  self.channel_row, self.channel_spin,
                  self.stream_row, self.stream_combo):
            w.setVisible(not is_direct)
        self._update_preview()
        self.adjustSize()

    def _collect(self) -> Camera:
        cam = Camera(
            id=self.camera.id,
            name=self.name_edit.text().strip(),
            brand=self.brand_combo.currentData(),
            ip=self.ip_edit.text().strip(),
            port=self.port_spin.value(),
            username=self.user_edit.text(),
            password=self.pwd_edit.text(),
            channel=self.channel_spin.value(),
            stream_type=self.stream_combo.currentData(),
            rtsp_url=self.url_edit.text().strip(),
            custom_template=self.template_edit.text().strip(),
            transport=self.transport_combo.currentData(),
        )
        return cam

    def _update_preview(self):
        url = build_rtsp_url(self._collect())
        self.preview_label.setText(mask_credentials(url) or "（暂无法生成）")

    def _on_accept(self):
        cam = self._collect()
        if not cam.name:
            QMessageBox.warning(self, "校验失败", "请填写相机名称")
            return
        if cam.brand == "direct":
            if not cam.rtsp_url.lower().startswith("rtsp://"):
                QMessageBox.warning(self, "校验失败",
                                    "请填写合法的 RTSP 地址（rtsp:// 开头）")
                return
        elif cam.brand == "custom":
            if not cam.custom_template or not build_rtsp_url(cam):
                QMessageBox.warning(self, "校验失败",
                                    "自定义模板为空或格式不正确\n\n" + CUSTOM_TEMPLATE_HINT)
                return
            if not cam.ip:
                QMessageBox.warning(self, "校验失败", "请填写相机 IP 地址")
                return
        else:
            if not cam.ip:
                QMessageBox.warning(self, "校验失败", "请填写相机 IP 地址")
                return
        self.camera = cam
        self.accept()

    def result_camera(self) -> Camera:
        return self.camera
