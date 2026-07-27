# -*- coding: utf-8 -*-
"""系统托盘：最小化后台运行、快捷启停、退出"""
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon


def create_tray(app: QApplication, window, task_mgr) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None

    icon = app.style().standardIcon(QStyle.SP_MediaPlay)
    tray = QSystemTrayIcon(QIcon(icon), app)
    tray.setToolTip("RTSP 推流工具")

    menu = QMenu()

    show_action = QAction("显示主界面", menu)
    show_action.triggered.connect(lambda: (window.showNormal(),
                                           window.raise_(),
                                           window.activateWindow()))
    menu.addAction(show_action)
    menu.addSeparator()

    start_all = QAction("全部启动推流", menu)
    start_all.triggered.connect(task_mgr.start_all)
    menu.addAction(start_all)

    stop_all = QAction("全部停止推流", menu)
    stop_all.triggered.connect(task_mgr.stop_all)
    menu.addAction(stop_all)
    menu.addSeparator()

    quit_action = QAction("退出", menu)

    def _quit():
        window.allow_close = True
        task_mgr.stop_all(wait=True)
        tray.hide()
        app.quit()

    quit_action.triggered.connect(_quit)
    menu.addAction(quit_action)

    tray.setContextMenu(menu)

    def _on_activated(reason):
        if reason == QSystemTrayIcon.Trigger:
            if window.isVisible():
                window.hide()
            else:
                window.showNormal()
                window.raise_()
                window.activateWindow()

    tray.activated.connect(_on_activated)
    tray.show()
    return tray
