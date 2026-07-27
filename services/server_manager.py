# -*- coding: utf-8 -*-
"""流媒体服务器管理：增删改查、在线探测调度"""
from PySide6.QtCore import QObject, Signal

from core.probe import ServerProbeWorker
from logger.app_logger import get_app_logger
from models.server import Server


class ServerManager(QObject):
    changed = Signal()                          # 列表变化
    online_changed = Signal(str, bool, str)     # server_id, online, message
    probing = Signal(str)                       # server_id 开始探测

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.log = get_app_logger()
        self._servers: dict[str, Server] = {}
        self._online: dict[str, bool] = {}
        self._workers: dict[str, ServerProbeWorker] = {}
        self._load()

    def _load(self):
        for d in self.store.load_all("servers"):
            srv = Server.from_dict(d)
            self._servers[srv.id] = srv
        self.log.info("已加载 %d 个流媒体服务器", len(self._servers))

    def list_all(self) -> list:
        return sorted(self._servers.values(), key=lambda s: s.name)

    def get(self, server_id: str) -> Server | None:
        return self._servers.get(server_id)

    def save(self, srv: Server):
        is_new = srv.id not in self._servers
        self._servers[srv.id] = srv
        self.store.upsert("servers", srv.id, srv.to_dict())
        self.log.info("%s服务器: %s (%s)", "新增" if is_new else "更新",
                      srv.name, srv.type)
        self.changed.emit()

    def remove(self, server_id: str):
        srv = self._servers.pop(server_id, None)
        if srv:
            worker = self._workers.pop(server_id, None)
            if worker and worker.isRunning():
                worker.requestInterruption()
                worker.quit()
                worker.wait(1000)
            self._online.pop(server_id, None)
            self.store.delete("servers", server_id)
            self.log.info("删除服务器: %s", srv.name)
            self.changed.emit()

    def is_online(self, server_id: str):
        """True/False/None（None 表示未探测）"""
        return self._online.get(server_id)

    # ---------- 在线探测 ----------
    def probe(self, server_id: str):
        srv = self._servers.get(server_id)
        if not srv:
            return
        worker = self._workers.get(server_id)
        if worker and worker.isRunning():
            return  # 探测进行中
        try:
            timeout = float(self.store.get_setting("probe_timeout", "3"))
        except ValueError:
            timeout = 3.0
        worker = ServerProbeWorker(
            server_id=srv.id, host=srv.host,
            port=int(srv.port or 1935), timeout=timeout, parent=self)
        worker.probed.connect(self._on_probed)
        worker.finished.connect(
            lambda sid=srv.id: self._workers.pop(sid, None))
        self._workers[server_id] = worker
        self.probing.emit(server_id)
        self.log.info("开始探测服务器: %s (%s:%s)", srv.name, srv.host, srv.port)
        worker.start()

    def probe_all(self):
        for sid in list(self._servers.keys()):
            self.probe(sid)

    def _on_probed(self, server_id: str, online: bool, message: str):
        self._online[server_id] = online
        srv = self._servers.get(server_id)
        name = srv.name if srv else server_id
        if online:
            self.log.info("服务器 [%s] 在线: %s", name, message)
        else:
            self.log.warning("服务器 [%s] 离线: %s", name, message)
        self.online_changed.emit(server_id, online, message)
