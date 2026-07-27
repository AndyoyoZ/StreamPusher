# -*- coding: utf-8 -*-
"""相机在线探测：TCP 端口探测 + ffprobe RTSP 流探测（独立线程，不阻塞 UI）"""
import socket
import subprocess
from urllib.parse import urlparse

from PySide6.QtCore import QThread, Signal

from core.ffmpeg_wrapper import CREATE_NO_WINDOW, mask_credentials


def tcp_check(host: str, port: int, timeout: float = 3.0) -> bool:
    """TCP 端口可达性检测"""
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def ffprobe_check(ffprobe_path: str, rtsp_url: str,
                  transport: str = "tcp", timeout: int = 12) -> tuple:
    """使用 ffprobe 探测 RTSP 流是否可用，返回 (是否在线, 描述)"""
    if not ffprobe_path:
        return False, "未找到 ffprobe，无法进行流探测"
    cmd = [ffprobe_path, "-v", "error",
           "-rtsp_transport", transport if transport in ("tcp", "udp") else "tcp",
           "-select_streams", "v:0",
           "-show_entries", "stream=codec_name,width,height",
           "-of", "csv=p=0",
           rtsp_url]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=timeout, creationflags=CREATE_NO_WINDOW)
        if out.returncode == 0 and out.stdout.strip():
            info = out.stdout.strip().splitlines()[0]
            return True, f"流可用 [{info}]"
        err = (out.stderr or "").strip().splitlines()
        return False, mask_credentials(err[-1] if err else "流探测失败")
    except subprocess.TimeoutExpired:
        return False, "流探测超时"
    except OSError as e:
        return False, f"ffprobe 执行失败: {e}"


def extract_host_port(rtsp_url: str) -> tuple:
    """从 RTSP 地址中提取主机与端口"""
    try:
        u = urlparse(rtsp_url)
        return u.hostname or "", u.port or 554
    except ValueError:
        return "", 554


class CameraProbeWorker(QThread):
    """单相机探测线程：先 TCP，可达时再进行 ffprobe 流探测"""
    probed = Signal(str, bool, str)  # camera_id, online, message

    def __init__(self, camera_id: str, host: str, port: int, rtsp_url: str,
                 ffprobe_path: str, transport: str = "tcp",
                 deep: bool = True, timeout: int = 12, parent=None):
        super().__init__(parent)
        self.camera_id = camera_id
        self.host = host
        self.port = port
        self.rtsp_url = rtsp_url
        self.ffprobe_path = ffprobe_path
        self.transport = transport
        self.deep = deep
        self.timeout = timeout

    def run(self):
        if not self.host:
            self.probed.emit(self.camera_id, False, "地址为空，无法探测")
            return
        if not tcp_check(self.host, self.port):
            self.probed.emit(self.camera_id, False,
                             f"TCP {self.host}:{self.port} 不可达")
            return
        if not self.deep or not self.rtsp_url:
            self.probed.emit(self.camera_id, True,
                             f"TCP {self.host}:{self.port} 可达")
            return
        ok, msg = ffprobe_check(self.ffprobe_path, self.rtsp_url,
                                self.transport, self.timeout)
        self.probed.emit(self.camera_id, ok, msg)


class ServerProbeWorker(QThread):
    """单服务器节点探测线程：TCP 端口探测（RTMP 节点在线状态），不阻塞 UI

    说明：RTMP 服务器在没有已发布流时无法用 ffprobe 直接探测流可用性，
    因此「节点是否在线」以 RTMP 端口（默认 1935）TCP 可达性作为判定依据，
    与相机探测的 TCP 阶段一致。
    """
    probed = Signal(str, bool, str)  # server_id, online, message

    def __init__(self, server_id: str, host: str, port: int,
                 timeout: float = 3.0, parent=None):
        super().__init__(parent)
        self.server_id = server_id
        self.host = host
        self.port = int(port or 1935)
        self.timeout = timeout

    def run(self):
        if not self.host:
            self.probed.emit(self.server_id, False, "地址为空，无法探测")
            return
        if tcp_check(self.host, self.port, self.timeout):
            self.probed.emit(self.server_id, True,
                             f"TCP {self.host}:{self.port} 可达")
        else:
            self.probed.emit(self.server_id, False,
                             f"TCP {self.host}:{self.port} 不可达")
