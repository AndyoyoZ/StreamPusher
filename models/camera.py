# -*- coding: utf-8 -*-
"""相机数据模型"""
import uuid
from dataclasses import dataclass, field, asdict


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Camera:
    """相机设备

    brand:
        direct    - 直接填写 RTSP 地址（使用 rtsp_url 字段）
        hikvision - 海康威视
        dahua     - 大华
        uniview   - 宇视
        huawei    - 华为
        custom    - 自定义模板（使用 custom_template 字段）
    """
    id: str = field(default_factory=new_id)
    name: str = ""
    brand: str = "direct"
    ip: str = ""
    port: int = 554
    username: str = ""
    password: str = ""
    channel: int = 1
    stream_type: str = "main"       # main / sub
    rtsp_url: str = ""              # brand == direct 时使用
    custom_template: str = ""       # brand == custom 时使用
    transport: str = "tcp"          # tcp / udp
    remark: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Camera":
        obj = cls()
        for k, v in (d or {}).items():
            if hasattr(obj, k):
                setattr(obj, k, v)
        return obj
