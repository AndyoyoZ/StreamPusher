# -*- coding: utf-8 -*-
"""RTMP 推流地址构建与鉴权参数拼接

常见服务器鉴权方式：
- SRS         : rtmp://host/app/stream?secret=xxx（配合 vhost 鉴权配置）
- ZLMediaKit  : rtmp://host/app/stream?sign=xxx 或 ?token=xxx（on_publish hook 校验）
- nginx-rtmp  : rtmp://host/app/stream?user=xxx&pass=xxx（on_publish 回调校验）
以上均为「Query 参数」形式，本工具通过 auth_params 键值对 或 自定义 Query 模板支持。
"""
from urllib.parse import urlencode

from models.server import Server


def build_rtmp_url(server: Server, stream_key: str) -> str:
    """生成带鉴权参数的完整 RTMP 推流地址"""
    app = (server.app or "live").strip().strip("/")
    key = (stream_key or "stream").strip().strip("/")
    base = f"rtmp://{server.host}:{server.port}/{app}/{key}"

    if not server.auth_enabled:
        return base

    if server.auth_type == "custom":
        query = (server.custom_query or "").strip().lstrip("?")
        if query:
            try:
                query = query.format(stream_key=key, app=app)
            except (KeyError, IndexError, ValueError):
                pass
            return f"{base}?{query}"
        return base

    # query 键值对形式
    params = {k: str(v) for k, v in (server.auth_params or {}).items()
              if str(k).strip()}
    if params:
        return f"{base}?{urlencode(params)}"
    return base
