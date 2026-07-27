# -*- coding: utf-8 -*-
"""HTTP 远程 API 服务

功能：
- 远程查看 / 修改配置（FFmpeg、探测参数、日志天数、HTTP 服务自身参数）
- 远程启停推流任务
- 远程查看相机、任务、流媒体（RTMP）节点状态及在线探测结果

实现要点：
- 仅依赖标准库 http.server，在守护线程中运行，不阻塞 Qt UI 事件循环。
- 所有「会触碰 SQLite（ConfigStore）」或「会创建 Qt 对象（QProcess/QTimer）」
  的写操作，统一通过 MainThreadBridge + QMetaObject.invokeMethod
  (BlockingQueuedConnection) 投递到主线程执行，避免在 HTTP 线程中操作
  SQLite 连接或 Qt 对象导致崩溃。
- 相机 / 服务器 / 任务的只读查询直接读取各 Manager 的内存缓存（不触碰数据库），
  安全高效；状态字段（online / state）一并随实体返回。
"""
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from PySide6.QtCore import (QMetaObject, Qt, Q_ARG, Q_RETURN_ARG,
                            QObject, Signal, Slot)

from core.ffmpeg_wrapper import check_version, find_executable
from logger.app_logger import get_app_logger
from models.camera import Camera
from models.server import Server
from models.task import STATE_TEXT, StreamTaskConfig


# --------------------------------------------------------------------------- #
# 主线程桥：所有写操作通过它在主线程执行，保证 DB 与 Qt 对象线程安全
# --------------------------------------------------------------------------- #
class MainThreadBridge(QObject):
    settings_saved = Signal()  # 配置被 API 修改后发出，便于主程序感知（如重启服务）

    def __init__(self, store, camera_mgr, server_mgr, task_mgr, parent=None):
        super().__init__(parent)
        self.store = store
        self.camera_mgr = camera_mgr
        self.server_mgr = server_mgr
        self.task_mgr = task_mgr

    @Slot(str, result=bool)
    def start_task(self, tid):
        return bool(self.task_mgr.start_task(tid))

    @Slot(str)
    def stop_task(self, tid):
        self.task_mgr.stop_task(tid)

    @Slot(object)
    def save_camera(self, cam):
        self.camera_mgr.save(cam)

    @Slot(str)
    def remove_camera(self, cid):
        self.camera_mgr.remove(cid)

    @Slot(object)
    def save_server(self, srv):
        self.server_mgr.save(srv)

    @Slot(str)
    def remove_server(self, sid):
        self.server_mgr.remove(sid)

    @Slot(object)
    def save_task(self, cfg):
        self.task_mgr.save(cfg)

    @Slot(str)
    def remove_task(self, tid):
        self.task_mgr.remove(tid)

    @Slot(str, str)
    def save_setting(self, k, v):
        self.store.set_setting(k, v)
        self.settings_saved.emit()

    @Slot(str, result=str)
    def get_setting(self, k):
        return self.store.get_setting(k, "")

    @Slot(result=str)
    def all_settings(self):
        return json.dumps(self.store.all_settings(), ensure_ascii=False)


# --------------------------------------------------------------------------- #
# 路由处理函数（h 为请求处理器实例，封装了 store / bridge / token / log_dir）
# --------------------------------------------------------------------------- #
def _get_setting(h, key, default=""):
    val = QMetaObject.invokeMethod(
        h.bridge, "get_setting", Qt.BlockingQueuedConnection,
        Q_RETURN_ARG(str), Q_ARG(str, key))
    return val if val is not None else default


def _h_health(h):
    h._send_json(200, {"status": "ok"})


def _h_status(h):
    cm = h.bridge.camera_mgr
    sm = h.bridge.server_mgr
    tm = h.bridge.task_mgr
    ffmpeg = find_executable("ffmpeg", _get_setting(h, "ffmpeg_path"))
    cameras = [dict(c.to_dict(), online=cm.is_online(c.id))
               for c in cm.list_all()]
    servers = [dict(s.to_dict(), online=sm.is_online(s.id))
               for s in sm.list_all()]
    tasks = []
    for cfg in tm.list_all():
        st = tm.get_state(cfg.id)
        tasks.append(dict(cfg.to_dict(), state=STATE_TEXT.get(st, "未启动")))
    h._send_json(200, {
        "app": "StreamPusher",
        "ffmpeg_ready": bool(ffmpeg),
        "ffmpeg_version": check_version(ffmpeg) if ffmpeg else None,
        "counts": {
            "cameras": len(cameras),
            "servers": len(servers),
            "tasks": len(tasks),
        },
        "cameras": cameras,
        "servers": servers,
        "tasks": tasks,
    })


def _h_config_get(h):
    raw = QMetaObject.invokeMethod(
        h.bridge, "all_settings", Qt.BlockingQueuedConnection,
        Q_RETURN_ARG(str))
    try:
        data = json.loads(raw)
    except ValueError:
        data = {}
    h._send_json(200, data)


def _h_config_put(h):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    if not isinstance(body, dict):
        h._send_json(400, {"error": "body must be an object"})
        return
    allowed = {"ffmpeg_path", "ffprobe_path", "probe_timeout",
               "log_retention_days", "http_enabled", "http_host",
               "http_port", "api_token"}
    saved = {}
    for k, v in body.items():
        if k not in allowed:
            continue
        QMetaObject.invokeMethod(
            h.bridge, "save_setting", Qt.BlockingQueuedConnection,
            Q_ARG(str, k), Q_ARG(str, str(v)))
        saved[k] = v
    h._send_json(200, {"saved": saved})


# ---- 相机 ----
def _h_cameras_list(h):
    cm = h.bridge.camera_mgr
    data = [dict(c.to_dict(), online=cm.is_online(c.id))
            for c in cm.list_all()]
    h._send_json(200, data)


def _h_camera_get(h, cid):
    cm = h.bridge.camera_mgr
    c = cm.get(cid)
    if not c:
        h._send_json(404, {"error": "camera not found"})
        return
    h._send_json(200, dict(c.to_dict(), online=cm.is_online(cid)))


def _h_camera_create(h):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    body.pop("id", None)
    cam = Camera.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_camera",
                             Qt.BlockingQueuedConnection, Q_ARG(object, cam))
    h._send_json(201, cam.to_dict())


def _h_camera_update(h, cid):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    cm = h.bridge.camera_mgr
    if not cm.get(cid):
        h._send_json(404, {"error": "camera not found"})
        return
    body["id"] = cid
    cam = Camera.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_camera",
                             Qt.BlockingQueuedConnection, Q_ARG(object, cam))
    h._send_json(200, cam.to_dict())


def _h_camera_delete(h, cid):
    QMetaObject.invokeMethod(h.bridge, "remove_camera",
                             Qt.BlockingQueuedConnection, Q_ARG(str, cid))
    h._send_json(200, {"ok": True})


# ---- 流媒体服务器节点 ----
def _h_servers_list(h):
    sm = h.bridge.server_mgr
    data = [dict(s.to_dict(), online=sm.is_online(s.id))
            for s in sm.list_all()]
    h._send_json(200, data)


def _h_server_get(h, sid):
    sm = h.bridge.server_mgr
    s = sm.get(sid)
    if not s:
        h._send_json(404, {"error": "server not found"})
        return
    h._send_json(200, dict(s.to_dict(), online=sm.is_online(sid)))


def _h_server_create(h):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    body.pop("id", None)
    srv = Server.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_server",
                             Qt.BlockingQueuedConnection, Q_ARG(object, srv))
    h._send_json(201, srv.to_dict())


def _h_server_update(h, sid):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    sm = h.bridge.server_mgr
    if not sm.get(sid):
        h._send_json(404, {"error": "server not found"})
        return
    body["id"] = sid
    srv = Server.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_server",
                             Qt.BlockingQueuedConnection, Q_ARG(object, srv))
    h._send_json(200, srv.to_dict())


def _h_server_delete(h, sid):
    QMetaObject.invokeMethod(h.bridge, "remove_server",
                             Qt.BlockingQueuedConnection, Q_ARG(str, sid))
    h._send_json(200, {"ok": True})


# ---- 推流任务 ----
def _h_tasks_list(h):
    tm = h.bridge.task_mgr
    data = [dict(cfg.to_dict(), state=STATE_TEXT.get(tm.get_state(cfg.id), "未启动"))
            for cfg in tm.list_all()]
    h._send_json(200, data)


def _h_task_get(h, tid):
    tm = h.bridge.task_mgr
    cfg = tm.get(tid)
    if not cfg:
        h._send_json(404, {"error": "task not found"})
        return
    st = tm.get_state(tid)
    h._send_json(200, dict(cfg.to_dict(), state=STATE_TEXT.get(st, "未启动")))


def _h_task_create(h):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    body.pop("id", None)
    cfg = StreamTaskConfig.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_task",
                             Qt.BlockingQueuedConnection, Q_ARG(object, cfg))
    h._send_json(201, cfg.to_dict())


def _h_task_update(h, tid):
    body = h._read_body()
    if body is None:
        h._send_json(400, {"error": "invalid json"})
        return
    tm = h.bridge.task_mgr
    if not tm.get(tid):
        h._send_json(404, {"error": "task not found"})
        return
    body["id"] = tid
    cfg = StreamTaskConfig.from_dict(body)
    QMetaObject.invokeMethod(h.bridge, "save_task",
                             Qt.BlockingQueuedConnection, Q_ARG(object, cfg))
    h._send_json(200, cfg.to_dict())


def _h_task_delete(h, tid):
    QMetaObject.invokeMethod(h.bridge, "remove_task",
                             Qt.BlockingQueuedConnection, Q_ARG(str, tid))
    h._send_json(200, {"ok": True})


def _h_task_start(h, tid):
    ok = QMetaObject.invokeMethod(
        h.bridge, "start_task", Qt.BlockingQueuedConnection,
        Q_RETURN_ARG(bool), Q_ARG(str, tid))
    if ok:
        h._send_json(200, {"ok": True, "state": "启动中"})
    else:
        h._send_json(409, {"ok": False,
                           "error": "任务不存在或无法启动（如缺少相机/服务器）"})


def _h_task_stop(h, tid):
    QMetaObject.invokeMethod(h.bridge, "stop_task",
                             Qt.BlockingQueuedConnection, Q_ARG(str, tid))
    h._send_json(200, {"ok": True})


# ---- 日志 ----
def _h_logs(h):
    qs = parse_qs(urlparse(h.path).query)
    task = qs.get("task", [""])[0]
    try:
        lines = int(qs.get("lines", ["200"])[0])
    except ValueError:
        lines = 200
    lines = max(1, min(lines, 2000))
    fp = (os.path.join(h.log_dir, "tasks", f"{task}.log") if task
          else os.path.join(h.log_dir, "app.log"))
    out = []
    if os.path.isfile(fp):
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                out = f.read().splitlines()[-lines:]
        except OSError:
            pass
    h._send_json(200, {"file": fp, "lines": out})


# --------------------------------------------------------------------------- #
# 路由表（更具体的路径需排在前面）
# --------------------------------------------------------------------------- #
ROUTES = [
    ("GET", re.compile(r"^/api/health$"), _h_health),
    ("GET", re.compile(r"^/api/status$"), _h_status),
    ("GET", re.compile(r"^/api/config$"), _h_config_get),
    ("PUT", re.compile(r"^/api/config$"), _h_config_put),
    ("POST", re.compile(r"^/api/config$"), _h_config_put),
    ("GET", re.compile(r"^/api/cameras$"), _h_cameras_list),
    ("POST", re.compile(r"^/api/cameras$"), _h_camera_create),
    ("GET", re.compile(r"^/api/cameras/([\w-]+)$"), _h_camera_get),
    ("PUT", re.compile(r"^/api/cameras/([\w-]+)$"), _h_camera_update),
    ("DELETE", re.compile(r"^/api/cameras/([\w-]+)$"), _h_camera_delete),
    ("GET", re.compile(r"^/api/servers$"), _h_servers_list),
    ("POST", re.compile(r"^/api/servers$"), _h_server_create),
    ("GET", re.compile(r"^/api/servers/([\w-]+)$"), _h_server_get),
    ("PUT", re.compile(r"^/api/servers/([\w-]+)$"), _h_server_update),
    ("DELETE", re.compile(r"^/api/servers/([\w-]+)$"), _h_server_delete),
    ("GET", re.compile(r"^/api/tasks$"), _h_tasks_list),
    ("POST", re.compile(r"^/api/tasks$"), _h_task_create),
    ("GET", re.compile(r"^/api/tasks/([\w-]+)$"), _h_task_get),
    ("PUT", re.compile(r"^/api/tasks/([\w-]+)$"), _h_task_update),
    ("DELETE", re.compile(r"^/api/tasks/([\w-]+)$"), _h_task_delete),
    ("POST", re.compile(r"^/api/tasks/([\w-]+)/start$"), _h_task_start),
    ("POST", re.compile(r"^/api/tasks/([\w-]+)/stop$"), _h_task_stop),
    ("GET", re.compile(r"^/api/logs$"), _h_logs),
]


# --------------------------------------------------------------------------- #
# 请求处理器
# --------------------------------------------------------------------------- #
class ApiHandler(BaseHTTPRequestHandler):
    # 由 HttpApiServer 在实例化时注入
    store = None
    bridge = None
    token = ""
    log_dir = ""

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self):
        if not self.token:
            return True
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[len("Bearer "):].strip() == self.token
        qs = parse_qs(urlparse(self.path).query)
        return qs.get("token", [""])[0] == self.token

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None

    def log_message(self, fmt, *args):  # 静默默认访问日志
        return

    def do_OPTIONS(self):
        self._send_json(204, {})

    def do_GET(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_PUT(self):
        self._route()

    def do_DELETE(self):
        self._route()

    def _route(self):
        if not self._auth_ok():
            self._send_json(401, {"error": "unauthorized"})
            return
        path = urlparse(self.path).path
        for method, pat, fn in ROUTES:
            m = pat.match(path)
            if m:
                try:
                    fn(self, *m.groups())
                except Exception as e:  # 单请求异常不应拖垮服务
                    self._send_json(500, {"error": str(e)})
                return
        self._send_json(404, {"error": "not found", "path": path})


# --------------------------------------------------------------------------- #
# 服务封装
# --------------------------------------------------------------------------- #
def _get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    # 本文件位于 <项目根>/services/http_api.py
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HttpApiServer:
    """在守护线程中运行 HTTP 远程 API"""

    def __init__(self, store, camera_mgr, server_mgr, task_mgr, parent=None):
        self.store = store
        self.bridge = MainThreadBridge(
            store, camera_mgr, server_mgr, task_mgr, parent=parent)
        self._httpd = None
        self._thread = None

    def _make_handler(self, log_dir):
        store = self.store
        bridge = self.bridge
        token = self.store.get_setting("api_token", "")

        class Handler(ApiHandler):
            def __init__(self, *args, **kwargs):
                self.store = store
                self.bridge = bridge
                self.token = token
                self.log_dir = log_dir
                super().__init__(*args, **kwargs)

        return Handler

    def start(self):
        if self._httpd:
            return
        if self.store.get_setting("http_enabled", "0") not in \
                ("1", "true", "True", "yes", "on"):
            return
        host = self.store.get_setting("http_host", "0.0.0.0") or "0.0.0.0"
        try:
            port = int(self.store.get_setting("http_port", "8900"))
        except ValueError:
            port = 8900
        log_dir = os.path.join(_get_base_dir(), "logs")
        try:
            httpd = ThreadingHTTPServer((host, port), self._make_handler(log_dir))
        except OSError as e:
            get_app_logger().error("HTTP 远程 API 启动失败：%s", e)
            return
        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        self._thread.start()
        get_app_logger().info("HTTP 远程 API 已启动: http://%s:%s", host, port)

    def stop(self):
        if self._httpd:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
        self._thread = None

    def restart(self):
        self.stop()
        self.start()
