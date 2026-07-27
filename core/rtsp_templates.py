# -*- coding: utf-8 -*-
"""多品牌相机 RTSP 地址模板与生成

新增品牌只需在 BRAND_BUILDERS 中追加一个构建函数（开放封闭原则）。
"""
from urllib.parse import quote

from models.camera import Camera

# 品牌显示名（顺序即 UI 下拉顺序）
BRANDS = [
    ("direct", "直接填写 RTSP 地址"),
    ("hikvision", "海康威视"),
    ("dahua", "大华"),
    ("uniview", "宇视"),
    ("huawei", "华为"),
    ("custom", "自定义模板"),
]

BRAND_NAME = dict(BRANDS)

# 自定义模板占位符说明（UI 提示用）
CUSTOM_TEMPLATE_HINT = (
    "支持占位符：{username} {password} {ip} {port} {channel} {stream}\n"
    "其中 {stream}: 主码流=0，子码流=1\n"
    "示例：rtsp://{username}:{password}@{ip}:{port}/media/video{channel}"
)


def _hikvision(cam: Camera, user: str, pwd: str, ch: int, main: bool) -> str:
    # 海康：/Streaming/Channels/101 (通道1主码流) /102 (子码流)
    return (f"rtsp://{user}:{pwd}@{cam.ip}:{cam.port}"
            f"/Streaming/Channels/{ch}0{1 if main else 2}")


def _dahua(cam: Camera, user: str, pwd: str, ch: int, main: bool) -> str:
    # 大华：/cam/realmonitor?channel=1&subtype=0
    return (f"rtsp://{user}:{pwd}@{cam.ip}:{cam.port}"
            f"/cam/realmonitor?channel={ch}&subtype={0 if main else 1}")


def _uniview(cam: Camera, user: str, pwd: str, ch: int, main: bool) -> str:
    # 宇视：/unicast/c1/s0/live （s0 主码流 / s1 子码流）
    return (f"rtsp://{user}:{pwd}@{cam.ip}:{cam.port}"
            f"/unicast/c{ch}/s{0 if main else 1}/live")


def _huawei(cam: Camera, user: str, pwd: str, ch: int, main: bool) -> str:
    # 华为：/LiveMedia/ch1/Media1 （Media1 主码流 / Media2 子码流）
    return (f"rtsp://{user}:{pwd}@{cam.ip}:{cam.port}"
            f"/LiveMedia/ch{ch}/Media{1 if main else 2}")


BRAND_BUILDERS = {
    "hikvision": _hikvision,
    "dahua": _dahua,
    "uniview": _uniview,
    "huawei": _huawei,
}


def build_rtsp_url(cam: Camera) -> str:
    """根据相机配置生成最终 RTSP 地址"""
    if cam.brand == "direct":
        return (cam.rtsp_url or "").strip()

    user = quote(cam.username or "", safe="")
    pwd = quote(cam.password or "", safe="")
    try:
        ch = int(cam.channel or 1)
    except (TypeError, ValueError):
        ch = 1
    main = cam.stream_type != "sub"

    if cam.brand == "custom":
        tpl = (cam.custom_template or "").strip()
        if not tpl:
            return ""
        try:
            return tpl.format(username=user, password=pwd, ip=cam.ip,
                              port=cam.port, channel=ch,
                              stream=0 if main else 1)
        except (KeyError, IndexError, ValueError):
            return ""

    builder = BRAND_BUILDERS.get(cam.brand)
    if builder:
        return builder(cam, user, pwd, ch, main)
    return (cam.rtsp_url or "").strip()
