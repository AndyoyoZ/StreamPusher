# -*- coding: utf-8 -*-
"""推流任务数据模型与状态枚举"""
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class TaskState(str, Enum):
    IDLE = "idle"                  # 未启动
    STARTING = "starting"          # 启动中
    RUNNING = "running"            # 推流中
    RECONNECTING = "reconnecting"  # 重连中
    STOPPED = "stopped"            # 已停止
    ERROR = "error"                # 错误（重试耗尽）


STATE_TEXT = {
    TaskState.IDLE: "未启动",
    TaskState.STARTING: "启动中",
    TaskState.RUNNING: "推流中",
    TaskState.RECONNECTING: "重连中",
    TaskState.STOPPED: "已停止",
    TaskState.ERROR: "错误",
}

STATE_COLOR = {
    TaskState.IDLE: "#94A3B8",
    TaskState.STARTING: "#38BDF8",
    TaskState.RUNNING: "#22C55E",
    TaskState.RECONNECTING: "#F59E0B",
    TaskState.STOPPED: "#94A3B8",
    TaskState.ERROR: "#EF4444",
}


@dataclass
class StreamTaskConfig:
    """单路推流任务配置"""
    id: str = field(default_factory=new_id)
    name: str = ""
    camera_id: str = ""
    server_id: str = ""
    stream_key: str = ""
    auto_start: bool = False

    # 信号源类型：camera（RTSP 相机）或 file（本地 MP4 文件）
    source_type: str = "camera"
    file_path: str = ""              # source_type=file 时的本地文件路径
    loop_file: bool = False          # source_type=file 时是否循环推流

    # 转码参数（默认 -c copy 转封装）
    transcode_enabled: bool = False
    video_bitrate: str = "2000k"
    resolution: str = ""            # 如 1280x720，空为不缩放
    fps: int = 0                    # 0 为不改变帧率

    # 重连参数
    max_retries: int = 0            # 0 = 无限重试
    retry_interval: int = 5         # 基础重连间隔（秒）
    max_retry_interval: int = 60    # 最大重连间隔（秒）

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "StreamTaskConfig":
        obj = cls()
        for k, v in (d or {}).items():
            if hasattr(obj, k):
                setattr(obj, k, v)
        return obj
