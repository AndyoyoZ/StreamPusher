# -*- coding: utf-8 -*-
"""流媒体服务器数据模型"""
import uuid
from dataclasses import dataclass, field, asdict


def new_id() -> str:
    return uuid.uuid4().hex[:12]


SERVER_TYPES = ["SRS", "ZLMediaKit", "nginx-rtmp", "其他"]


@dataclass
class Server:
    """RTMP 流媒体服务器

    auth_type:
        query  - 键值参数拼接（如 SRS 的 ?secret=xxx、ZLM 的 ?sign=xxx）
        custom - 自定义 Query 模板（支持 {stream_key}、{app} 占位符）
    """
    id: str = field(default_factory=new_id)
    name: str = ""
    type: str = "SRS"
    host: str = ""
    port: int = 1935
    app: str = "live"
    auth_enabled: bool = False
    auth_type: str = "query"
    auth_params: dict = field(default_factory=dict)
    custom_query: str = ""
    remark: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Server":
        obj = cls()
        for k, v in (d or {}).items():
            if hasattr(obj, k):
                setattr(obj, k, v)
        return obj
