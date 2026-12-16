"""Tra cứu ngoại tuyến 2 danh sách website (xem scripts/build_web_feeds.py, data/external/NGUON.md).

- Phishing.Database: tên miền phishing đang hoạt động, tổng hợp từ PhishTank, OpenPhish... (MIT).
- Chrome UX Report top list: 50.000 website được truy cập nhiều nhất (CC BY 4.0) – chỉ là bằng chứng phụ:
  website phổ biến vẫn có thể bị lợi dụng, website ít người biết không có nghĩa là lừa đảo.
Lưu dạng băm 64-bit (vài MB) để không tốn RAM máy chủ.
"""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache

import numpy as np

from .webcheck import registrable

DIR = os.path.join(os.path.dirname(__file__), "..", "data", "external")
PHISH_SOURCE = "Phishing.Database (tổng hợp PhishTank, OpenPhish…; bản tải 16/12/2026)"
POPULAR_SOURCE = "Chrome UX Report – top 50.000 website (bản tải 16/12/2026)"


def _h64(s: str) -> int:
    return int.from_bytes(hashlib.sha1(s.encode()).digest()[:8], "little", signed=True)


@lru_cache(maxsize=2)
def _arr(name: str):
    p = os.path.join(DIR, name)
    return np.load(p, mmap_mode="r") if os.path.exists(p) else None


def _has(name: str, key: str) -> bool:
    a = _arr(name)
    if a is None or not key:
        return False
    h = _h64(key)
    i = int(np.searchsorted(a, h))
    return i < len(a) and int(a[i]) == h


def available() -> dict:
    return {"phish": _arr("phish_hosts.npy") is not None, "popular": _arr("popular_domains.npy") is not None}


def phishing_listed(host: str) -> bool:
    """Khớp đúng tên máy chủ (hoặc tên miền gốc) trong danh sách phishing."""
    host = host.lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return _has("phish_hosts.npy", host) or _has("phish_hosts.npy", "www." + host) or _has("phish_hosts.npy", registrable(host))


def popular(host: str) -> bool:
    return _has("popular_domains.npy", registrable(host.lower().strip(".")))
