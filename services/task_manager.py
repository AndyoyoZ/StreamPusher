# -*- coding: utf-8 -*-
"""推流任务调度：多路并发、批量启停、自动启动、日志落盘"""
from PySide6.QtCore import QObject, Signal

from core.ffmpeg_wrapper import find_executable, mask_credentials
from core.rtmp_builder import build_rtmp_url
from core.rtsp_templates import build_rtsp_url
from core.stream_task import StreamTask
from logger.app_logger import close_task_logger, get_app_logger, get_task_logger
from models.task import StreamTaskConfig, TaskState


class TaskManager(QObject):
    changed = Signal()                          # 任务列表变化
    task_state_changed = Signal(str, str)       # task_id, state
    task_log = Signal(str, str, str)            # task_id, level, text
    task_stats = Signal(str, str)               # task_id, stats line

    def __init__(self, store, camera_mgr, server_mgr, parent=None):
        super().__init__(parent)
        self.store = store
        self.camera_mgr = camera_mgr
        self.server_mgr = server_mgr
        self.log = get_app_logger()
        self._configs: dict[str, StreamTaskConfig] = {}
        self._running: dict[str, StreamTask] = {}
        self._load()

    def _load(self):
        for d in self.store.load_all("tasks"):
            cfg = StreamTaskConfig.from_dict(d)
            self._configs[cfg.id] = cfg
        self.log.info("已加载 %d 个推流任务", len(self._configs))

    # ---------- CRUD ----------
    def list_all(self) -> list:
        return sorted(self._configs.values(), key=lambda t: t.name)

    def get(self, task_id: str) -> StreamTaskConfig | None:
        return self._configs.get(task_id)

    def save(self, cfg: StreamTaskConfig):
        is_new = cfg.id not in self._configs
        self._configs[cfg.id] = cfg
        self.store.upsert("tasks", cfg.id, cfg.to_dict())
        self.log.info("%s推流任务: %s", "新增" if is_new else "更新", cfg.name)
        self.changed.emit()

    def remove(self, task_id: str):
        self.stop_task(task_id)
        cfg = self._configs.pop(task_id, None)
        if cfg:
            self.store.delete("tasks", task_id)
            close_task_logger(task_id)
            self.log.info("删除推流任务: %s", cfg.name)
            self.changed.emit()

    # ---------- 状态查询 ----------
    def get_state(self, task_id: str) -> TaskState:
        task = self._running.get(task_id)
        return task.state if task else TaskState.IDLE

    def running_count(self) -> int:
        return sum(1 for t in self._running.values()
                   if t.state == TaskState.RUNNING)

    def active_count(self) -> int:
        return sum(1 for t in self._running.values() if t.is_active())

    # ---------- 启停调度 ----------
    def start_task(self, task_id: str) -> bool:
        cfg = self._configs.get(task_id)
        if not cfg:
            return False
        existing = self._running.get(task_id)
        if existing and existing.is_active():
            self.log.info("任务 [%s] 已在运行", cfg.name)
            return True

        cam = self.camera_mgr.get(cfg.camera_id)
        srv = self.server_mgr.get(cfg.server_id)
        if not srv:
            self.log.error("任务 [%s] 启动失败：服务器不存在", cfg.name)
            return False

        if cfg.source_type == "file":
            input_url = cfg.file_path
            if not input_url:
                self.log.error("任务 [%s] 启动失败：未指定本地文件", cfg.name)
                return False
            transport = "tcp"
            src_desc = input_url
        else:
            if not cam:
                self.log.error("任务 [%s] 启动失败：相机不存在", cfg.name)
                return False
            input_url = build_rtsp_url(cam)
            if not input_url:
                self.log.error("任务 [%s] 启动失败：RTSP 地址为空", cfg.name)
                return False
            transport = cam.transport
            src_desc = input_url

        stream_key = cfg.stream_key or cfg.id
        rtmp_url = build_rtmp_url(srv, stream_key)

        ffmpeg = find_executable(
            "ffmpeg", self.store.get_setting("ffmpeg_path", ""))
        if not ffmpeg:
            self.log.error("任务 [%s] 启动失败：未找到 FFmpeg，请在“设置”中配置路径",
                           cfg.name)
            return False

        # 清理旧实例
        if existing:
            existing.deleteLater()

        task = StreamTask(cfg, ffmpeg, input_url, rtmp_url,
                          transport=transport,
                          loop=(cfg.source_type == "file" and cfg.loop_file),
                          parent=self)
        task.state_changed.connect(self._on_task_state)
        task.log_line.connect(self._on_task_log)
        task.stats_updated.connect(self.task_stats)
        self._running[task_id] = task

        self.log.info("启动推流任务 [%s]: %s -> %s", cfg.name,
                      mask_credentials(src_desc), mask_credentials(rtmp_url))
        task.start()
        return True

    def stop_task(self, task_id: str):
        task = self._running.get(task_id)
        if task:
            task.stop()

    def start_all(self):
        self.log.info("批量启动全部任务")
        for tid in list(self._configs.keys()):
            self.start_task(tid)

    def stop_all(self, wait: bool = False):
        for task in self._running.values():
            task.stop()
        if wait:
            for task in self._running.values():
                task.wait_finished(3000)

    def start_auto_tasks(self):
        auto = [c for c in self._configs.values() if c.auto_start]
        if auto:
            self.log.info("自动启动 %d 个推流任务", len(auto))
            for cfg in auto:
                self.start_task(cfg.id)

    # ---------- 信号转发与日志落盘 ----------
    def _on_task_state(self, task_id: str, state: str):
        self.task_state_changed.emit(task_id, state)

    def _on_task_log(self, task_id: str, level: str, text: str):
        cfg = self._configs.get(task_id)
        tlog = get_task_logger(task_id, cfg.name if cfg else "")
        lvl = level.upper()
        if lvl == "ERROR":
            tlog.error(text)
        elif lvl == "WARNING":
            tlog.warning(text)
        else:
            tlog.info(text)
        self.task_log.emit(task_id, level, text)
