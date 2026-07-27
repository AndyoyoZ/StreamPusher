# -*- coding: utf-8 -*-
"""FFmpeg/ffprobe 路径检测、版本检查、推流命令构建、凭证掩码"""
import os
import re
import shutil
import subprocess
import sys

# Windows 下隐藏子进程控制台窗口
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_CRED_RE = re.compile(r"://([^/:@\s]+):([^@/\s]+)@")
_QUERY_VAL_RE = re.compile(
    r"([?&](?:secret|sign|token|pass|password|key)=)([^&\s]+)", re.IGNORECASE)


def mask_credentials(text: str) -> str:
    """掩码 URL 中的账号密码与敏感 Query 参数值，用于日志/UI 展示"""
    if not text:
        return text
    text = _CRED_RE.sub("://***:***@", text)
    text = _QUERY_VAL_RE.sub(r"\1***", text)
    return text


def _app_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    # core/ 的上级目录即项目根目录
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_executable(name: str, configured: str = "") -> str:
    """查找可执行文件，优先级：
    1. 用户配置路径（文件或目录）
    2. 程序目录下的 ffmpeg/ 文件夹（内置便携版）
    3. 系统 PATH
    """
    exe = name + (".exe" if sys.platform == "win32" else "")
    if configured:
        configured = configured.strip().strip('"')
        if os.path.isfile(configured):
            return configured
        candidate = os.path.join(configured, exe)
        if os.path.isfile(candidate):
            return candidate
    bundled = os.path.join(_app_base_dir(), "ffmpeg", exe)
    if os.path.isfile(bundled):
        return bundled
    return shutil.which(name) or ""


def check_version(path: str) -> str:
    """获取 ffmpeg/ffprobe 版本号，失败返回空字符串"""
    if not path:
        return ""
    try:
        out = subprocess.run(
            [path, "-version"], capture_output=True, text=True,
            timeout=8, creationflags=CREATE_NO_WINDOW)
        first = (out.stdout or "").splitlines()
        if first:
            m = re.search(r"version\s+(\S+)", first[0])
            return m.group(1) if m else first[0][:50]
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def build_push_command(ffmpeg_path: str, input_url: str, rtmp_url: str,
                       transport: str = "tcp",
                       transcode: dict | None = None,
                       loop: bool = False) -> list:
    """构建 拉流/本地文件 -> RTMP 推流命令（参数列表形式，避免 shell 注入）

    input_url 可为 RTSP 地址或本地文件路径；loop 仅对本地文件生效，
    表示无限循环推流。
    """
    cmd = [ffmpeg_path, "-hide_banner", "-loglevel", "warning", "-stats"]

    if input_url.lower().startswith("rtsp"):
        # rtsp_transport 作为 demuxer 选项放在 -i 之前（本机 ffmpeg 已验证支持）。
        # 注意：部分 ffmpeg 构建不支持 -rw_timeout 及其 URL query 形式，会静默
        # 挂起，因此「拉流/连接超时」改由应用层看门狗（stream_task）统一处理。
        cmd += ["-rtsp_transport",
                transport if transport in ("tcp", "udp") else "tcp"]
    else:
        # 本地文件/非实时源：以原生速率读取，避免一瞬间把文件推完；
        # 循环推流时叠加 -stream_loop -1（均为 -i 之前的输入选项）
        cmd += ["-re"]
        if loop:
            cmd += ["-stream_loop", "-1"]

    cmd += ["-i", input_url]

    tc = transcode or {}
    if tc.get("enabled"):
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency"]
        bitrate = str(tc.get("video_bitrate") or "").strip()
        if bitrate:
            cmd += ["-b:v", bitrate, "-maxrate", bitrate, "-bufsize", bitrate]
        resolution = str(tc.get("resolution") or "").strip()
        if re.fullmatch(r"\d{2,5}x\d{2,5}", resolution):
            cmd += ["-s", resolution]
        fps = int(tc.get("fps") or 0)
        if fps > 0:
            cmd += ["-r", str(fps)]
        cmd += ["-c:a", "aac", "-b:a", "128k", "-ar", "44100"]
    else:
        # 默认转封装，不重编码，CPU 占用极低
        cmd += ["-c", "copy"]

    cmd += ["-f", "flv", rtmp_url]
    return cmd
