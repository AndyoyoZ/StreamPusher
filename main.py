# -*- coding: utf-8 -*-
"""RTSP -> RTMP 推流工具 程序入口"""
import os
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from logger.app_logger import setup_app_logger, cleanup_old_logs
from services.config_store import ConfigStore
from services.camera_manager import CameraManager
from services.server_manager import ServerManager
from services.task_manager import TaskManager
from ui.main_window import MainWindow
from ui.tray import create_tray
from services.http_api import HttpApiServer


def get_base_dir() -> str:
    """程序数据目录：打包后为可执行文件所在目录，开发时为源码目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def load_stylesheet(base_dir: str) -> str:
    # PyInstaller 单文件模式下资源在 _MEIPASS
    for root in (getattr(sys, "_MEIPASS", ""), base_dir):
        if not root:
            continue
        path = os.path.join(root, "resources", "styles.qss")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    return ""


def main():
    base_dir = get_base_dir()

    # 先建立配置存储以读取日志保留天数设置
    store = ConfigStore(os.path.join(base_dir, "data", "config.db"))
    try:
        retention = int(store.get_setting("log_retention_days", "30"))
    except ValueError:
        retention = 30

    logger = setup_app_logger(base_dir, retention_days=retention)
    logger.info("=" * 50)
    logger.info("推流工具启动")

    app = QApplication(sys.argv)
    app.setApplicationName("StreamPusher")
    app.setQuitOnLastWindowClosed(False)

    # 每日定时清理过期日志（24h）。必须在 QApplication 创建之后再启动计时器，
    # 否则主线程尚无事件分发器，会报
    # "QObject::startTimer: current thread's event dispatcher has already been destroyed"
    cleanup_timer = QTimer(app)
    cleanup_timer.setInterval(24 * 60 * 60 * 1000)
    cleanup_timer.timeout.connect(cleanup_old_logs)
    cleanup_timer.start()

    # Ctrl+C / SIGINT 优雅退出（保证在终端下也能正常结束并释放 ffmpeg 子进程）
    def _graceful_exit(*_args):
        app.quit()

    signal.signal(signal.SIGINT, _graceful_exit)
    # 退出前统一停止所有推流任务，释放资源
    app.aboutToQuit.connect(lambda: task_mgr.stop_all(wait=True))

    qss = load_stylesheet(base_dir)
    if qss:
        app.setStyleSheet(qss)

    # 数据层 / 服务层（store 已在上面创建用于读取日志设置）
    camera_mgr = CameraManager(store)
    server_mgr = ServerManager(store)
    task_mgr = TaskManager(store, camera_mgr, server_mgr)

    # HTTP 远程 API 服务（按配置决定是否启用；配置变更时自动重启）
    http_server = HttpApiServer(store, camera_mgr, server_mgr, task_mgr)
    http_server.start()
    http_server.bridge.settings_saved.connect(http_server.restart)

    # UI
    window = MainWindow(store, camera_mgr, server_mgr, task_mgr)
    tray = create_tray(app, window, task_mgr)
    window.set_tray(tray)
    window.show()
    window.settings_page.settings_saved.connect(http_server.restart)

    # 自动启动标记为自启的任务
    task_mgr.start_auto_tasks()

    # 启动后自动探测所有服务器节点在线状态
    QTimer.singleShot(800, server_mgr.probe_all)

    # 退出前停止 HTTP 服务
    app.aboutToQuit.connect(http_server.stop)

    code = app.exec()
    task_mgr.stop_all(wait=True)
    logger.info("推流工具退出")
    sys.exit(code)


if __name__ == "__main__":
    main()
