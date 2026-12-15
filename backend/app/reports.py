"""
Lớp 1 (Database) + Lớp 3 (Community Report) của mô hình bảo vệ 3 lớp.

- Dữ liệu đã xác minh: data/scam_db_mau.json (DỮ LIỆU MINH HỌA cho demo).
- Báo cáo cộng đồng: người dùng gửi báo cáo → lưu vào Supabase (bảng scam_reports) nếu đã cấu hình,
  nếu không thì lưu SQLite cục bộ data/reports.db. Báo cáo cộng đồng ở trạng thái "chưa xác minh".
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import db as _db
from .features import normalize_text

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED_PATH = os.path.join(BASE, "data", "scam_db_mau.json")
SQLITE_PATH = os.path.join(BASE, "data", "reports.db")
TYPES = {"phone": "Số điện thoại", "bank_account": "Số tài khoản", "domain": "Tên miền / website",
         "social": "Tài khoản mạng xã hội", "email": "Email", "other": "Khác"}
_lock = threading.Lock()


def normalize(kind: str, value: str) -> str:
    v = (value or "").strip()
    if kind == "phone":
        d = re.sub(r"[^\d+]", "", v)
        if d.startswith("+84"):
            d = "0" + d[3:]
        elif d.startswith("84") and len(d) in (11, 12):
            d = "0" + d[2:]
        return d
    if kind == "bank_account":
        return re.sub(r"\D", "", v)
    if kind == "domain":
        u = v if "://" in v else "http://" + v
        host = (urlparse(u).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    if kind == "social":
        u = v.lower().strip()
        u = re.sub(r"^https?://", "", u)
        u = re.sub(r"^(www\.|m\.|web\.)", "", u)
        u = u.replace("fb.com/", "facebook.com/").split("?")[0].rstrip("/")
        return u
    if kind == "email":
        return v.lower()
    return normalize_text(v)


def _seed() -> list[dict]:
    try:
        with open(SEED_PATH, encoding="utf-8") as f:
            return json.load(f)["entries"]
    except FileNotFoundError:
        return []


def _conn():
    os.makedirs(os.path.dirname(SQLITE_PATH), exist_ok=True)
    c = sqlite3.connect(SQLITE_PATH)
    c.execute("""create table if not exists scam_reports (id integer primary key autoincrement, created_at text,
                 type text, value text, category text, description text, status text default 'unverified')""")
    return c


def _sb(path: str, method="GET", body=None):
    req = urllib.request.Request(f"{_db.SUPABASE_URL}/rest/v1/{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={**_db._headers(), "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=4) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def add_report(kind: str, value: str, category: str, description: str) -> dict:
    if kind not in TYPES:
        raise ValueError("Loại báo cáo không hợp lệ.")
    nv = normalize(kind, value)
    if len(nv) < 3:
        raise ValueError("Thông tin báo cáo quá ngắn hoặc không hợp lệ.")
    row = {"created_at": datetime.now(timezone.utc).isoformat(), "type": kind, "value": nv,
           "category": (category or "Khác")[:80], "description": (description or "")[:500], "status": "unverified"}
    if _db.enabled():
        _sb("scam_reports", "POST", row)
    else:
        with _lock, _conn() as c:
            c.execute("insert into scam_reports (created_at,type,value,category,description,status) values (?,?,?,?,?,?)",
                      tuple(row.values()))
    return {"ok": True, "value": nv, "type": kind, "total_reports": community(kind, nv)["count"]}


def community(kind: str, nv: str) -> dict:
    try:
        if _db.enabled():
            q = f"scam_reports?select=category,description,created_at&type=eq.{kind}&value=eq.{urllib.parse.quote(nv)}&order=created_at.desc&limit=50"
            rows = _sb(q) or []
            return {"count": len(rows), "recent": rows[:5]}
        with _lock, _conn() as c:
            rows = c.execute("select category, description, created_at from scam_reports where type=? and value=? order by id desc",
                             (kind, nv)).fetchall()
        return {"count": len(rows), "recent": [{"category": r[0], "description": r[1], "created_at": r[2]} for r in rows[:5]]}
    except Exception as e:
        print("Lỗi đọc báo cáo cộng đồng:", e)
        return {"count": 0, "recent": []}


def lookup(kind: str, value: str) -> dict:
    nv = normalize(kind, value)
    verified = [e for e in _seed() if e["type"] == kind and normalize(kind, e["value"]) == nv]
    if kind == "domain":  # trùng cả tên miền con: abc.vcb-xacthuc.xyz
        verified += [e for e in _seed() if e["type"] == "domain" and nv.endswith("." + e["value"])]
    return {"value": nv, "verified": verified, "community": community(kind, nv)}


def db_signals(res: dict, label: str):
    """Chuyển kết quả tra cứu thành (điểm cộng, tín hiệu, thông tin an toàn)."""
    signals, safe, add = [], [], 0.0
    for e in res["verified"]:
        add = max(add, 0.9)
        signals.append({"message": f"{label} có trong CƠ SỞ DỮ LIỆU LỪA ĐẢO đã ghi nhận: {e['category']}.", "evidence": e.get("note", "")})
    n = res["community"]["count"]
    if n >= 3:
        add = max(add, 0.75)
        signals.append({"message": f"Đã có {n} báo cáo từ cộng đồng người dùng về {label.lower()} này.",
                        "evidence": "; ".join(r.get("category", "") for r in res["community"]["recent"][:3])})
    elif n > 0:
        add = max(add, 0.4)
        signals.append({"message": f"Có {n} báo cáo từ cộng đồng (chưa xác minh) về {label.lower()} này.",
                        "evidence": "; ".join(r.get("category", "") for r in res["community"]["recent"][:3])})
    if not res["verified"] and n == 0:
        safe.append(f"Chưa có trong cơ sở dữ liệu lừa đảo và chưa bị cộng đồng báo cáo (không có nghĩa là chắc chắn an toàn).")
    return add, signals, safe


def stats() -> dict:
    seed = _seed()
    try:
        if _db.enabled():
            rows = _sb("scam_reports?select=type,value,category,created_at&order=created_at.desc&limit=200") or []
        else:
            with _lock, _conn() as c:
                rows = [{"type": r[0], "value": r[1], "category": r[2], "created_at": r[3]} for r in
                        c.execute("select type,value,category,created_at from scam_reports order by id desc limit 200").fetchall()]
    except Exception:
        rows = []

    def mask(v: str) -> str:
        return v[:3] + "***" + v[-3:] if len(v) > 8 else v[:2] + "***"
    return {"verified_total": len(seed), "community_total": len(rows),
            "recent": [{**r, "value": mask(r["value"]), "type_label": TYPES.get(r["type"], r["type"])} for r in rows[:10]],
            "storage": "supabase" if _db.enabled() else "sqlite"}
