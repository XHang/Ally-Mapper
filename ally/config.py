"""本地配置。每个作用范围排在最前的配置生效，始终保留全局项。"""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .layout import AUX, AUX_KEYS, DEFAULTS, OUTPUTS, SLOTS, STICKS


def profile(name, path=""):
    return dict(name=name, path=path, bindings={}, mouse=[])


def initial():
    return dict(
        version=1,
        profiles=[profile("全局")],
        sources={},
        regions={kind: dict(rects) for kind, rects in DEFAULTS.items()},
    )


def choose(profiles, path):
    path = path.casefold()
    for p in profiles:
        if p["path"].casefold() == path:
            return p
    return next(p for p in profiles if not p["path"])


def validate(data):
    """拒绝损坏的配置，避免错误坐标或未知键值进入输入线程。"""
    if data["version"] != 1:
        raise ValueError("不支持的配置版本")
    profiles = data["profiles"]
    names = set()
    for item in profiles:
        name = item["name"].strip()
        if not name or name != item["name"] or name in names or not isinstance(item["path"], str):
            raise ValueError("配置名称或应用路径无效")
        names.add(name)
        keys = item["bindings"]
        if not keys.keys() <= SLOTS or not set(keys.values()) <= OUTPUTS:
            raise ValueError("存在无效的按键映射")
        if not isinstance(item["mouse"], list) or not set(item["mouse"]) <= set(STICKS):
            raise ValueError("摇杆模式无效")
    if not any(not p["path"] for p in profiles):
        raise ValueError("需要保留一份全局配置")
    sources = data["sources"]
    used = set(sources.values())
    if not sources.keys() <= set(AUX) or not used <= set(AUX_KEYS) or len(used) != len(sources):
        raise ValueError("辅助输入无效或有重复")
    if any(used.intersection(p["bindings"].values()) for p in profiles):
        raise ValueError("辅助输入不能同时用作输出按键")
    for kind, defaults in DEFAULTS.items():
        rects = data["regions"][kind]
        if rects.keys() != defaults.keys():
            raise ValueError("热区列表不完整")
        for x, y, w, h in rects.values():
            if not (0 <= x < x + w <= 1.00000001 and 0 <= y < y + h <= 1.00000001):
                raise ValueError("热区超出图片")


def read_config(path: Path):
    if not path.exists():
        return initial()
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    validate(data)
    return data


def save_config(path: Path, data):
    """同目录写入后替换，写入失败时旧文件仍可读取。"""
    validate(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False)
    try:
        with temp:
            json.dump(data, temp, ensure_ascii=False, indent=2, allow_nan=False)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
