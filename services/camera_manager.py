# -*- coding: utf-8 -*-
"""相机管理：增删改查、在线探测调度"""
from PySide6.QtCore import QObject, Signal

from core.ffmpeg_wrapper import find_executable
from core.probe import CameraProbeWorker, extract_host_port
from core.rtsp_templates import build_rtsp_url
from logger.app_logger import get_app_logger
from models.camera import Camera


class CameraManager(QObject):
    changed = Signal()                            # 列表变化
    online_changed = Signal(str, bool, str)       # camera_id, online, message
    probing = Signal(str)                         # camera_id 开始探测

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.log = get_app_logger()
        self._cameras: dict[str, Camera] = {}
        self._online: dict[str, bool] = {}
        self._workers: dict[str, CameraProbeWorker] = {}
        self._load()

    def _load(self):
        for d in self.store.load_all("cameras"):
            cam = Camera.from_dict(d)
            self._cameras[cam.id] = cam
        self.log.info("已加载 %d 台相机", len(self._cameras))

    # ---------- CRUD ----------
    def list_all(self) -> list:
        return sorted(self._cameras.values(), key=lambda c: c.name)

    def get(self, camera_id: str) -> Camera | None:
        return self._cameras.get(camera_id)

    def save(self, cam: Camera):
        is_new = cam.id not in self._cameras
        self._cameras[cam.id] = cam
        self.store.upsert("cameras", cam.id, cam.to_dict())
        self.log.info("%s相机: %s", "新增" if is_new else "更新", cam.name)
        self.changed.emit()

    def remove(self, camera_id: str):
        cam = self._cameras.pop(camera_id, None)
        if cam:
            self.store.delete("cameras", camera_id)
            self._online.pop(camera_id, None)
            self.log.info("删除相机: %s", cam.name)
            self.changed.emit()

    def is_online(self, camera_id: str):
        """True/False/None（None 表示未探测）"""
        return self._online.get(camera_id)

    # ---------- 在线探测 ----------
    def probe(self, camera_id: str):
        cam = self._cameras.get(camera_id)
        if not cam:
            return
        worker = self._workers.get(camera_id)
        if worker and worker.isRunning():
            return  # 探测进行中

        rtsp_url = build_rtsp_url(cam)
        if cam.brand == "direct" or not cam.ip:
            host, port = extract_host_port(rtsp_url)
        else:
            host, port = cam.ip, cam.port

        ffprobe = find_executable(
            "ffprobe", self.store.get_setting("ffprobe_path", ""))
        try:
            timeout = int(self.store.get_setting("probe_timeout", "12"))
        except ValueError:
            timeout = 12

        worker = CameraProbeWorker(
            camera_id=cam.id, host=host, port=port, rtsp_url=rtsp_url,
            ffprobe_path=ffprobe, transport=cam.transport,
            deep=bool(ffprobe), timeout=timeout, parent=self)
        worker.probed.connect(self._on_probed)
        worker.finished.connect(lambda cid=cam.id: self._workers.pop(cid, None))
        self._workers[camera_id] = worker
        self.probing.emit(camera_id)
        self.log.info("开始探测相机: %s (%s:%s)", cam.name, host, port)
        worker.start()

    def probe_all(self):
        for cid in list(self._cameras.keys()):
            self.probe(cid)

    def _on_probed(self, camera_id: str, online: bool, message: str):
        self._online[camera_id] = online
        cam = self._cameras.get(camera_id)
        name = cam.name if cam else camera_id
        if online:
            self.log.info("相机 [%s] 在线: %s", name, message)
        else:
            self.log.warning("相机 [%s] 离线: %s", name, message)
        self.online_changed.emit(camera_id, online, message)
