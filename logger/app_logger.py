# -*- coding: utf-8 -*-
"""日志管理：分级日志、文件轮转、UI 信号桥接、每路推流独立日志、过期清理"""
import glob
import logging
import os
import sys
import time
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QObject, Signal

_LOG_FORMAT = "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class QtLogEmitter(QObject):
    """将日志以 Qt 信号形式发给 UI 日志面板"""
    message = Signal(str, str, str)  # level, source, text


# 全局单例，UI 面板直接 connect
log_emitter = QtLogEmitter()


class _QtSignalHandler(logging.Handler):
    def emit(self, record: logging.LogRecord):
        try:
            log_emitter.message.emit(
                record.levelname,
                record.name,
                record.getMessage(),
            )
        except RuntimeError:
            pass


_task_loggers: dict = {}
_log_dir = ""
_retention_days = 30


def setup_app_logger(base_dir: str, retention_days: int = 30) -> logging.Logger:
    """初始化应用主日志：文件轮转 + 控制台 + UI 信号

    retention_days: 日志文件保留天数，超过该天数的 .logs/.log.x 文件会被清理。
    """
    global _log_dir, _retention_days
    _retention_days = max(1, int(retention_days))
    _log_dir = os.path.join(base_dir, "logs")
    os.makedirs(_log_dir, exist_ok=True)
    os.makedirs(os.path.join(_log_dir, "tasks"), exist_ok=True)

    logger = logging.getLogger("app")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(_LOG_FORMAT, _DATE_FORMAT)

    fh = RotatingFileHandler(
        os.path.join(_log_dir, "app.log"),
        maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    # 控制台输出：仅当存在可用 stderr 时添加（窗口化发布版 --windowed 下
    # sys.stderr 为 None，直接写入会报错，此时以文件日志 + UI 信号为准）
    if sys.stderr is not None:
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        ch.setFormatter(fmt)
        logger.addHandler(ch)

    qh = _QtSignalHandler()
    qh.setLevel(logging.INFO)
    logger.addHandler(qh)

    # 启动时清理一次过期日志
    cleanup_old_logs()
    return logger


def get_app_logger() -> logging.Logger:
    return logging.getLogger("app")


def get_task_logger(task_id: str, task_name: str = "") -> logging.Logger:
    """获取每路推流任务独立的轮转日志（logs/tasks/<task_id>.log）"""
    if task_id in _task_loggers:
        return _task_loggers[task_id]

    name = f"task.{task_id}"
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if _log_dir:
        fh = RotatingFileHandler(
            os.path.join(_log_dir, "tasks", f"{task_id}.log"),
            maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
        fh.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))
        logger.addHandler(fh)

    _task_loggers[task_id] = logger
    return logger


def cleanup_old_logs():
    """删除超过保留天数的日志文件（依据文件修改时间）"""
    if not _log_dir or not os.path.isdir(_log_dir):
        return
    if _retention_days <= 0:
        return
    cutoff = time.time() - _retention_days * 86400
    patterns = (os.path.join(_log_dir, "*.log*"),
                os.path.join(_log_dir, "tasks", "*.log*"))
    removed = 0
    for pat in patterns:
        for fp in glob.glob(pat):
            try:
                if os.path.getmtime(fp) < cutoff:
                    os.remove(fp)
                    removed += 1
            except OSError:
                pass
    if removed:
        get_app_logger().info(
            "已清理 %d 个过期日志文件（保留 %d 天）", removed, _retention_days)


def close_task_logger(task_id: str):
    logger = _task_loggers.pop(task_id, None)
    if logger:
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
