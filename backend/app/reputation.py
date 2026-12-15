"""
Danh tiếng URL từ nguồn an ninh mạng bên ngoài (Evidence Engine – nguồn "chuyên môn").
  - Google Safe Browsing Lookup API v4: cần biến môi trường GOOGLE_SAFE_BROWSING_KEY (miễn phí, dùng phi thương mại).
  - OpenPhish Community Feed: danh sách URL phishing công khai, tải về và lưu đệm 6 giờ.
  - PhishTank: hiện không nhận đăng ký khóa mới; nếu có sẵn file dữ liệu, đặt đường dẫn ở PHISHTANK_FILE (mỗi dòng một URL).
Không tra được thì báo "không tra được" – không coi là sạch.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone

from . import net

GSB_KEY = os.getenv("GOOGLE_SAFE_BROWSING_KEY", "").strip()
OPENPHISH_URL = os.getenv("OPENPHISH_FEED_URL", "https://openphish.com/feed.txt")
PHISHTANK_FILE = os.getenv("PHISHTANK_FILE", "").strip()
_feed: dict = {"at": 0.0, "urls": set(), "hosts": set(), "ok": False, "error": "", "fetched_at": ""}
_lock = threading.Lock()
THREAT_VI = {"MALWARE": "mã độc", "SOCIAL_ENGINEERING": "lừa đảo / phishing", "UNWANTED_SOFTWARE": "phần mềm không mong muốn",
             "POTENTIALLY_HARMFUL_APPLICATION": "ứng dụng có hại"}


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _host(u: str) -> str:
    return u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0].lower().removeprefix("www.")


def google_safe_browsing(url: str) -> dict:
    if not GSB_KEY:
        return _gsb(url)
    return net.cached("gsb:" + url, 3600, lambda: _gsb(url), ok=lambda r: r.get("ok"))


def _gsb(url: str) -> dict:
    if not GSB_KEY:
        return {"source": "Google Safe Browsing", "ok": False, "configured": False,
                "result": "Chưa cấu hình (đặt GOOGLE_SAFE_BROWSING_KEY để bật)"}
    body = {"client": {"clientId": "safe-bank-ai", "clientVersion": "1.0"},
            "threatInfo": {"threatTypes": list(THREAT_VI), "platformTypes": ["ANY_PLATFORM"],
                           "threatEntryTypes": ["URL"], "threatEntries": [{"url": url}]}}
    req = urllib.request.Request(f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={GSB_KEY}",
                                 data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            data = json.loads(r.read() or b"{}")
    except Exception as e:  # noqa: BLE001
        return {"source": "Google Safe Browsing", "ok": False, "configured": True, "result": f"Không tra được ({type(e).__name__})"}
    matches = data.get("matches") or []
    types = sorted({THREAT_VI.get(m.get("threatType"), m.get("threatType")) for m in matches})
    return {"source": "Google Safe Browsing", "ok": True, "configured": True, "listed": bool(matches),
            "result": ("CÓ trong danh sách cảnh báo: " + ", ".join(types)) if matches else "Không có trong danh sách cảnh báo",
            "updated_at": _now()}


def _load_feed():
    now = time.time()
    with _lock:
        if _feed.get("loading") or (now - _feed["at"] < 6 * 3600 and (_feed["ok"] or now - _feed["at"] < 600)):
            return
        _feed["at"] = now
        _feed["loading"] = True
    try:
        req = urllib.request.Request(OPENPHISH_URL, headers={"User-Agent": "safe-bank-ai/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            lines = [x.strip() for x in r.read().decode("utf-8", "ignore").splitlines() if x.strip().startswith("http")]
        _feed.update(urls={x.rstrip("/") for x in lines}, hosts={_host(x) for x in lines}, ok=True, error="", fetched_at=_now())
    except Exception as e:  # noqa: BLE001
        _feed.update(ok=False, error=type(e).__name__)
    finally:
        _feed["loading"] = False


def _stale() -> bool:
    age = time.time() - _feed["at"]
    return not _feed.get("loading") and (age >= 6 * 3600 or (not _feed["ok"] and age >= 600))


def prefetch():
    """Tải danh sách OpenPhish ở nền (lúc khởi động và mỗi 6 giờ) – lần kiểm tra không phải chờ tải."""
    if _stale():
        threading.Thread(target=_load_feed, daemon=True).start()


def openphish(url: str) -> dict:
    prefetch()  # không chặn: nếu danh sách cũ quá 6 giờ thì tải lại ở nền
    if not _feed["ok"]:
        msg = "đang tải danh sách, thử lại sau ít giây" if _feed.get("loading") else f"không tải được danh sách ({_feed['error'] or 'chưa tải'})"
        return {"source": "OpenPhish (feed cộng đồng)", "ok": False, "result": msg[0].upper() + msg[1:]}
    u, h = url.rstrip("/"), _host(url)
    listed = u in _feed["urls"]
    host_listed = h in _feed["hosts"]
    return {"source": "OpenPhish (feed cộng đồng)", "ok": True, "listed": listed or host_listed,
            "result": "URL có trong danh sách phishing" if listed else ("Tên miền có URL phishing trong danh sách" if host_listed
                                                                       else f"Không có trong {len(_feed['urls'])} URL phishing đang theo dõi"),
            "updated_at": _feed["fetched_at"]}


def phishtank(url: str) -> dict | None:
    if not PHISHTANK_FILE or not os.path.exists(PHISHTANK_FILE):
        return None
    try:
        with open(PHISHTANK_FILE, encoding="utf-8", errors="ignore") as f:
            hosts = {_host(x) for x in f if x.strip()}
        listed = _host(url) in hosts
        return {"source": "PhishTank (tệp dữ liệu cục bộ)", "ok": True, "listed": listed,
                "result": "Có trong danh sách" if listed else "Không có trong danh sách",
                "updated_at": datetime.fromtimestamp(os.path.getmtime(PHISHTANK_FILE), timezone.utc).astimezone().isoformat(timespec="seconds")}
    except Exception:  # noqa: BLE001
        return None


def check(url: str) -> list[dict]:
    if not url.startswith("http"):
        url = "https://" + url
    out = [google_safe_browsing(url), openphish(url)]
    pt = phishtank(url)
    if pt:
        out.append(pt)
    return out
