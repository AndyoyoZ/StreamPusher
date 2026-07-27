# -*- coding: utf-8 -*-
"""单路推流任务：QProcess 管理 FFmpeg 进程 + 事件驱动重连状态机

状态机：
  IDLE -> STARTING -> RUNNING
  异常退出 -> RECONNECTING（指数退避）-> STARTING ...
  重试耗尽 -> ERROR
  用户停止 -> STOPPED（不触发自动重连）
"""
import os
import time

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from core.ffmpeg_wrapper import build_push_command, mask_credentials
from models.task import StreamTaskConfig, TaskState

# 运行超过该时长（秒）视为稳定，重置重试计数
_STABLE_SECONDS = 30
# 启动看门狗：拉流连接最长等待时间（秒），超时未建立则判定为失败并重连
_STARTUP_TIMEOUT = 25


class StreamTask(QObject):
    state_changed = Signal(str, str)      # task_id, state(str)
    log_line = Signal(str, str, str)      # task_id, level, text
    stats_updated = Signal(str, str)      # task_id, ffmpeg 进度行

    def __init__(self, cfg: StreamTaskConfig, ffmpeg_path: str,
                 input_url: str, rtmp_url: str, transport: str = "tcp",
                 loop: bool = False, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.ffmpeg_path = ffmpeg_path
        self.input_url = input_url
        self.rtmp_url = rtmp_url
        self.transport = transport
        self.loop = loop

        self._proc: QProcess | None = None
        self._state = TaskState.IDLE
        self._user_stop = False
        self._retry = 0
        self._launch_ts = 0.0

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._launch)

        # 启动看门狗：长时间无法建立推流（如相机不可达、连接挂起）时强制重连
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._on_startup_timeout)

    # ---------- 公共接口 ----------
    @property
    def state(self) -> TaskState:
        return self._state

    def is_active(self) -> bool:
        return self._state in (TaskState.STARTING, TaskState.RUNNING,
                               TaskState.RECONNECTING)

    def start(self):
        if self.is_active():
            return
        self._user_stop = False
        self._retry = 0
        self._launch()

    def stop(self):
        """用户主动停止：取消重连计划并结束进程"""
        self._user_stop = True
        self._timer.stop()
        self._watchdog.stop()
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._emit_log("INFO", "正在停止推流...")
            self._proc.kill()
        else:
            self._set_state(TaskState.STOPPED)

    def wait_finished(self, msecs: int = 3000):
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._proc.waitForFinished(msecs)

    # ---------- 内部实现 ----------
    def _set_state(self, state: TaskState):
        if self._state != state:
            self._state = state
            self.state_changed.emit(self.cfg.id, state.value)

    def _emit_log(self, level: str, text: str):
        self.log_line.emit(self.cfg.id, level, text)

    def _launch(self):
        if self._user_stop:
            return
        cmd = build_push_command(
            self.ffmpeg_path, self.input_url, self.rtmp_url,
            transport=self.transport,
            transcode={
                "enabled": self.cfg.transcode_enabled,
                "video_bitrate": self.cfg.video_bitrate,
                "resolution": self.cfg.resolution,
                "fps": self.cfg.fps,
            },
            loop=self.loop)
        self._emit_log("INFO", "启动 FFmpeg: " + mask_credentials(" ".join(cmd)))

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        # 以 ffmpeg 所在目录为工作目录，确保 ffmpeg 能找到同目录下的 dll 等文件
        proc.setWorkingDirectory(os.path.dirname(self.ffmpeg_path))
        proc.readyReadStandardOutput.connect(self._on_output)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_proc_error)
        self._proc = proc
        self._launch_ts = time.monotonic()
        self._set_state(TaskState.STARTING)
        # 启动看门狗：若 _STARTUP_TIMEOUT 内仍未进入 RUNNING 则视为失败
        self._watchdog.start(_STARTUP_TIMEOUT * 1000)
        proc.start(cmd[0], cmd[1:])

    def _on_output(self):
        if not self._proc:
            return
        data = bytes(self._proc.readAllStandardOutput()).decode("utf-8", "ignore")
        for raw in data.replace("\r", "\n").split("\n"):
            line = raw.strip()
            if not line:
                continue
            if "frame=" in line or "speed=" in line or line.startswith(("size=", "time=")):
                # 收到推流进度 => 确认正常运行，关闭看门狗
                if self._state != TaskState.RUNNING:
                    self._watchdog.stop()
                    self._set_state(TaskState.RUNNING)
                    self._emit_log("INFO", "推流已建立，正在推送数据")
                if time.monotonic() - self._launch_ts > _STABLE_SECONDS:
                    self._retry = 0  # 稳定运行后重置重试计数
                self.stats_updated.emit(self.cfg.id, line)
                continue
            # 仅将真正的异常/告警行写入日志，丢弃 ffmpeg 的常规信息输出
            # （版本信息、Input/Output、流与编码器等），避免日志与信号风暴
            lower = line.lower()
            if any(k in lower for k in (
                    "error", "failed", "refused", "denied", "invalid",
                    "could not", "unable", "no such", "timed out", "timeout")):
                self._emit_log("ERROR", mask_credentials(line))
            elif "warning" in lower:
                self._emit_log("WARNING", mask_credentials(line))

    def _on_proc_error(self, err):
        self._watchdog.stop()
        if err == QProcess.FailedToStart:
            self._emit_log("ERROR", "FFmpeg 启动失败，请在“设置”中检查 FFmpeg 路径")
            if not self._user_stop:
                self._schedule_reconnect()

    def _on_finished(self, exit_code, _exit_status):
        self._watchdog.stop()
        if self._user_stop:
            self._set_state(TaskState.STOPPED)
            self._emit_log("INFO", "推流已停止")
            return
        # 本地文件单次推流：文件播完进程正常退出（code=0）视为任务完成，不再重连
        if self.cfg.source_type == "file" and not self.loop and exit_code == 0:
            self._set_state(TaskState.STOPPED)
            self._emit_log("INFO", "文件推流已完成")
            return
        self._emit_log("WARNING", f"FFmpeg 进程退出 (code={exit_code})")
        self._schedule_reconnect()

    def _on_startup_timeout(self):
        """看门狗触发：超过启动超时仍未建立推流，强制结束并进入重连"""
        if self._state == TaskState.RUNNING or self._user_stop:
            return
        self._emit_log("WARNING",
                       f"拉流连接超时（>{_STARTUP_TIMEOUT}s 未建立），尝试重连...")
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._proc.kill()
        # finished 信号会跟进 _schedule_reconnect；若进程未真正结束则手动触发
        self._schedule_reconnect()

    def _schedule_reconnect(self):
        if self._timer.isActive():
            return  # 已在等待重连，避免重复计划
        self._retry += 1
        if self.cfg.max_retries > 0 and self._retry > self.cfg.max_retries:
            self._set_state(TaskState.ERROR)
            self._emit_log("ERROR",
                           f"已达最大重试次数 ({self.cfg.max_retries})，任务终止")
            return
        base = max(1, int(self.cfg.retry_interval or 5))
        cap = max(base, int(self.cfg.max_retry_interval or 60))
        delay = min(base * (2 ** min(self._retry - 1, 6)), cap)
        self._set_state(TaskState.RECONNECTING)
        self._emit_log("WARNING", f"第 {self._retry} 次重连，{delay} 秒后重试...")
        self._timer.start(delay * 1000)
