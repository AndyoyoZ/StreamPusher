# -*- coding: utf-8 -*-
"""主窗口：左侧导航 + 相机/服务器/任务/日志/设置 五个页面 + 状态栏"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core.ffmpeg_wrapper import check_version, find_executable, mask_credentials
from core.rtsp_templates import BRAND_NAME, build_rtsp_url
from ui.camera_dialog import CameraDialog
from ui.log_panel import LogPanel
from ui.server_dialog import ServerDialog
from ui.settings_dialog import SettingsPage
from ui.task_panel import TaskPanel


class CameraPage(QWidget):
    """相机管理页"""
    COL_STATE, COL_NAME, COL_BRAND, COL_URL, COL_TRANSPORT = range(5)

    def __init__(self, camera_mgr, parent=None):
        super().__init__(parent)
        self.camera_mgr = camera_mgr
        self._build_ui()
        self.refresh()
        camera_mgr.changed.connect(self.refresh)
        camera_mgr.online_changed.connect(self._on_online_changed)
        camera_mgr.probing.connect(self._on_probing)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("相机管理")
        title.setObjectName("pageTitle")
        desc = QLabel("添加相机设备：支持直接填写 RTSP 地址，或按品牌自动生成")
        desc.setObjectName("pageDesc")
        layout.addWidget(title)
        layout.addWidget(desc)

        bar = QHBoxLayout()
        add_btn = QPushButton("添加相机")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._add)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self._edit)
        del_btn = QPushButton("删除")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._del)
        probe_btn = QPushButton("探测选中")
        probe_btn.clicked.connect(self._probe)
        probe_all_btn = QPushButton("全部探测")
        probe_all_btn.clicked.connect(self.camera_mgr.probe_all)
        for b in (add_btn, edit_btn, del_btn, probe_btn, probe_all_btn):
            bar.addWidget(b)
        bar.addStretch()
        layout.addLayout(bar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["状态", "名称", "品牌/方式", "RTSP 地址", "协议"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(self.COL_URL, QHeaderView.Stretch)
        self.table.setColumnWidth(self.COL_STATE, 90)
        self.table.setColumnWidth(self.COL_NAME, 160)
        self.table.setColumnWidth(self.COL_BRAND, 130)
        self.table.setColumnWidth(self.COL_TRANSPORT, 70)
        self.table.doubleClicked.connect(self._edit)
        layout.addWidget(self.table)

    def refresh(self):
        cams = self.camera_mgr.list_all()
        self.table.setRowCount(len(cams))
        for row, cam in enumerate(cams):
            state_item = QTableWidgetItem()
            state_item.setData(Qt.UserRole, cam.id)
            self.table.setItem(row, self.COL_STATE, state_item)
            self._render_state(row, self.camera_mgr.is_online(cam.id))
            self.table.setItem(row, self.COL_NAME, QTableWidgetItem(cam.name))
            self.table.setItem(row, self.COL_BRAND, QTableWidgetItem(
                BRAND_NAME.get(cam.brand, cam.brand)))
            self.table.setItem(row, self.COL_URL, QTableWidgetItem(
                mask_credentials(build_rtsp_url(cam))))
            self.table.setItem(row, self.COL_TRANSPORT, QTableWidgetItem(
                cam.transport.upper()))

    def _render_state(self, row: int, online, probing: bool = False):
        item = self.table.item(row, self.COL_STATE)
        if not item:
            return
        if probing:
            item.setText("● 探测中")
            item.setForeground(QColor("#38BDF8"))
        elif online is True:
            item.setText("● 在线")
            item.setForeground(QColor("#22C55E"))
        elif online is False:
            item.setText("● 离线")
            item.setForeground(QColor("#EF4444"))
        else:
            item.setText("● 未探测")
            item.setForeground(QColor("#94A3B8"))

    def _row_of(self, camera_id: str) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, self.COL_STATE)
            if item and item.data(Qt.UserRole) == camera_id:
                return row
        return -1

    def _selected_id(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, self.COL_STATE)
        return item.data(Qt.UserRole) if item else ""

    def _on_online_changed(self, camera_id: str, online: bool, _msg: str):
        row = self._row_of(camera_id)
        if row >= 0:
            self._render_state(row, online)

    def _on_probing(self, camera_id: str):
        row = self._row_of(camera_id)
        if row >= 0:
            self._render_state(row, None, probing=True)

    def _add(self):
        dlg = CameraDialog(parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.camera_mgr.save(dlg.result_camera())

    def _edit(self):
        cam = self.camera_mgr.get(self._selected_id())
        if not cam:
            return
        dlg = CameraDialog(cam, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.camera_mgr.save(dlg.result_camera())

    def _del(self):
        cam = self.camera_mgr.get(self._selected_id())
        if not cam:
            return
        if QMessageBox.question(self, "确认删除",
                                f"确定删除相机「{cam.name}」？") == QMessageBox.Yes:
            self.camera_mgr.remove(cam.id)

    def _probe(self):
        cid = self._selected_id()
        if cid:
            self.camera_mgr.probe(cid)


class ServerPage(QWidget):
    """流媒体服务器管理页"""
    COL_STATE, COL_NAME, COL_TYPE, COL_HOST, COL_PORT, COL_APP, COL_AUTH = range(7)

    def __init__(self, server_mgr, parent=None):
        super().__init__(parent)
        self.server_mgr = server_mgr
        self._build_ui()
        self.refresh()
        server_mgr.changed.connect(self.refresh)
        server_mgr.online_changed.connect(self._on_online_changed)
        server_mgr.probing.connect(self._on_probing)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("服务器管理")
        title.setObjectName("pageTitle")
        desc = QLabel("配置 RTMP 流媒体服务器（SRS / ZLMediaKit / nginx-rtmp 等）与推流鉴权；"
                      "状态列实时显示节点在线情况")
        desc.setObjectName("pageDesc")
        layout.addWidget(title)
        layout.addWidget(desc)

        bar = QHBoxLayout()
        add_btn = QPushButton("添加服务器")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._add)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self._edit)
        del_btn = QPushButton("删除")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._del)
        probe_btn = QPushButton("探测选中")
        probe_btn.clicked.connect(self._probe)
        probe_all_btn = QPushButton("全部探测")
        probe_all_btn.clicked.connect(self.server_mgr.probe_all)
        for b in (add_btn, edit_btn, del_btn, probe_btn, probe_all_btn):
            bar.addWidget(b)
        bar.addStretch()
        layout.addLayout(bar)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["状态", "名称", "类型", "地址", "端口", "应用名", "鉴权"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(True)
        self.table.setColumnWidth(self.COL_STATE, 90)
        self.table.setColumnWidth(self.COL_NAME, 170)
        self.table.setColumnWidth(self.COL_TYPE, 110)
        self.table.setColumnWidth(self.COL_HOST, 180)
        self.table.setColumnWidth(self.COL_PORT, 70)
        self.table.setColumnWidth(self.COL_APP, 100)
        self.table.doubleClicked.connect(self._edit)
        layout.addWidget(self.table)

    def refresh(self):
        servers = self.server_mgr.list_all()
        self.table.setRowCount(len(servers))
        for row, srv in enumerate(servers):
            state_item = QTableWidgetItem()
            state_item.setData(Qt.UserRole, srv.id)
            self.table.setItem(row, self.COL_STATE, state_item)
            self._render_state(row, self.server_mgr.is_online(srv.id))
            self.table.setItem(row, self.COL_NAME, QTableWidgetItem(srv.name))
            self.table.setItem(row, self.COL_TYPE, QTableWidgetItem(srv.type))
            self.table.setItem(row, self.COL_HOST, QTableWidgetItem(srv.host))
            self.table.setItem(row, self.COL_PORT, QTableWidgetItem(str(srv.port)))
            self.table.setItem(row, self.COL_APP, QTableWidgetItem(srv.app))
            auth_item = QTableWidgetItem("已启用" if srv.auth_enabled else "未启用")
            auth_item.setForeground(
                QColor("#22C55E" if srv.auth_enabled else "#94A3B8"))
            self.table.setItem(row, self.COL_AUTH, auth_item)

    def _render_state(self, row: int, online, probing: bool = False):
        item = self.table.item(row, self.COL_STATE)
        if not item:
            return
        if probing:
            item.setText("● 探测中")
            item.setForeground(QColor("#38BDF8"))
        elif online is True:
            item.setText("● 在线")
            item.setForeground(QColor("#22C55E"))
        elif online is False:
            item.setText("● 离线")
            item.setForeground(QColor("#EF4444"))
        else:
            item.setText("● 未探测")
            item.setForeground(QColor("#94A3B8"))

    def _row_of(self, server_id: str) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, self.COL_STATE)
            if item and item.data(Qt.UserRole) == server_id:
                return row
        return -1

    def _selected_id(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, self.COL_STATE)
        return item.data(Qt.UserRole) if item else ""

    def _on_online_changed(self, server_id: str, online: bool, msg: str):
        row = self._row_of(server_id)
        if row >= 0:
            self._render_state(row, online)
            item = self.table.item(row, self.COL_STATE)
            if item:
                item.setToolTip(msg)

    def _on_probing(self, server_id: str):
        row = self._row_of(server_id)
        if row >= 0:
            self._render_state(row, None, probing=True)

    def _add(self):
        dlg = ServerDialog(parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.server_mgr.save(dlg.result_server())

    def _edit(self):
        srv = self.server_mgr.get(self._selected_id())
        if not srv:
            return
        dlg = ServerDialog(srv, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.server_mgr.save(dlg.result_server())

    def _del(self):
        srv = self.server_mgr.get(self._selected_id())
        if not srv:
            return
        if QMessageBox.question(self, "确认删除",
                                f"确定删除服务器「{srv.name}」？") == QMessageBox.Yes:
            self.server_mgr.remove(srv.id)

    def _probe(self):
        sid = self._selected_id()
        if sid:
            self.server_mgr.probe(sid)


class MainWindow(QMainWindow):
    NAV_ITEMS = ["📷  相机管理", "🖥  服务器管理", "📡  推流任务", "📋  日志", "⚙  设置"]

    def __init__(self, store, camera_mgr, server_mgr, task_mgr):
        super().__init__()
        self.store = store
        self.camera_mgr = camera_mgr
        self.server_mgr = server_mgr
        self.task_mgr = task_mgr
        self.tray = None
        self.allow_close = False
        self._tray_tip_shown = False

        self.setWindowTitle("RTSP 推流工具 - StreamPusher")
        self.resize(1180, 720)
        self.setMinimumSize(960, 600)
        self._build_menubar()
        self._build_ui()
        self._build_statusbar()

        # 状态栏定时刷新
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(2000)
        self._status_timer.timeout.connect(self._update_status)
        self._status_timer.start()
        self._update_status()

    def set_tray(self, tray):
        self.tray = tray

    def _build_menubar(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")

        tray_action = QAction("最小化到托盘", self)
        tray_action.triggered.connect(self._to_tray)
        file_menu.addAction(tray_action)

        file_menu.addSeparator()
        quit_action = QAction("退出程序", self)
        quit_action.triggered.connect(self._quit_app)
        file_menu.addAction(quit_action)

        help_menu = menubar.addMenu("帮助")
        about_action = QAction("关于", self)
        about_action.triggered.connect(
            lambda: QMessageBox.about(
                self, "关于",
                "StreamPusher\nRTSP -> RTMP 推流工具\n\n"
                "拉取相机 RTSP 流并推送到 SRS / ZLMediaKit / nginx-rtmp 等服务器。\n\n"
                "by Andyoyo@qsy"
                ))
        help_menu.addAction(about_action)

    def _to_tray(self):
        if self.tray:
            self.allow_close = False
            self.hide()
        else:
            self.showMinimized()

    def _quit_app(self):
        self.allow_close = True
        self.task_mgr.stop_all(wait=True)
        self.close()

    def _build_ui(self):
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 左侧导航
        nav_panel = QWidget()
        nav_panel.setObjectName("navPanel")
        nav_panel.setFixedWidth(210)
        nav_layout = QVBoxLayout(nav_panel)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(0)

        app_title = QLabel("StreamPusher")
        app_title.setObjectName("appTitle")
        app_sub = QLabel("RTSP -> RTMP 推流工具")
        app_sub.setObjectName("appSubtitle")
        nav_layout.addWidget(app_title)
        nav_layout.addWidget(app_sub)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("navList")
        for text in self.NAV_ITEMS:
            QListWidgetItem(text, self.nav_list)
        self.nav_list.setCurrentRow(0)
        nav_layout.addWidget(self.nav_list)
        root.addWidget(nav_panel)

        # 右侧页面
        self.stack = QStackedWidget()
        self.camera_page = CameraPage(self.camera_mgr)
        self.server_page = ServerPage(self.server_mgr)
        self.task_page = TaskPanel(self.camera_mgr, self.server_mgr,
                                   self.task_mgr)
        self.log_page = LogPanel(self.task_mgr)
        self.settings_page = SettingsPage(self.store)
        for page in (self.camera_page, self.server_page, self.task_page,
                     self.log_page, self.settings_page):
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

        self.nav_list.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.setCentralWidget(central)

    def _build_statusbar(self):
        self.ffmpeg_label = QLabel()
        self.task_label = QLabel()
        self.statusBar().addWidget(self.ffmpeg_label)
        self.statusBar().addPermanentWidget(self.task_label)

        ffmpeg = find_executable("ffmpeg", self.store.get_setting("ffmpeg_path", ""))
        if ffmpeg:
            ver = check_version(ffmpeg)
            self.ffmpeg_label.setText(f"  FFmpeg {ver} 就绪")
            self.ffmpeg_label.setStyleSheet("color:#22C55E;")
        else:
            self.ffmpeg_label.setText("  未找到 FFmpeg，请在设置中配置路径")
            self.ffmpeg_label.setStyleSheet("color:#EF4444;")

    def _update_status(self):
        total = len(self.task_mgr.list_all())
        running = self.task_mgr.running_count()
        active = self.task_mgr.active_count()
        self.task_label.setText(
            f"任务: {total}  |  推流中: {running}  |  活动: {active}  ")

    def closeEvent(self, event):
        """点击关闭时最小化到托盘；托盘退出时真正关闭"""
        if self.tray and not self.allow_close:
            event.ignore()
            self.hide()
            if not self._tray_tip_shown:
                self.tray.showMessage(
                    "StreamPusher",
                    "程序已最小化到系统托盘，推流任务继续运行。\n右键托盘图标可退出。")
                self._tray_tip_shown = True
        else:
            self.task_mgr.stop_all(wait=True)
            event.accept()
