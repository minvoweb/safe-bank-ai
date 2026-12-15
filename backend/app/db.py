"""
Lưu lịch sử kiểm tra. Nếu có biến môi trường SUPABASE_URL và SUPABASE_KEY thì ghi vào
bảng `scan_logs` trên Supabase (qua REST API). Nếu không có, dùng bộ nhớ tạm (in-memory)
để demo vẫn chạy bình thường.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.request
from collections import deque
from datetime import datetime, timezone

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
TABLE = "scan_logs"

_memory: deque = deque(maxlen=500)


def enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _headers():
    return {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": "application/json"}


def _post(row: dict):
    try:
        req = urllib.request.Request(f"{SUPABASE_URL}/rest/v1/{TABLE}", data=json.dumps(row).encode(),
                                     headers={**_headers(), "Prefer": "return=minimal"}, method="POST")
        urllib.request.urlopen(req, timeout=5).read()
    except Exception as e:  # không làm hỏng API nếu Supabase lỗi
        print("Supabase lỗi:", e)


def log_scan(module: str, level_code: str, score: float, preview: str):
    row = {"created_at": datetime.now(timezone.utc).isoformat(), "module": module, "risk_level": level_code,
           "score": score, "input_preview": (preview or "")[:80]}
    _memory.appendleft(row)
    if enabled():
        threading.Thread(target=_post, args=(row,), daemon=True).start()


def recent(limit: int = 20) -> list[dict]:
    if enabled():
        try:
            req = urllib.request.Request(
                f"{SUPABASE_URL}/rest/v1/{TABLE}?select=*&order=created_at.desc&limit={int(limit)}", headers=_headers())
            return json.loads(urllib.request.urlopen(req, timeout=5).read())
        except Exception as e:
            print("Supabase lỗi, dùng bộ nhớ tạm:", e)
    return list(_memory)[:limit]


def stats() -> dict:
    rows = recent(500)
    out: dict = {"total": len(rows), "by_module": {}, "by_level": {"low": 0, "medium": 0, "high": 0}}
    for r in rows:
        out["by_module"][r["module"]] = out["by_module"].get(r["module"], 0) + 1
        out["by_level"][r["risk_level"]] = out["by_level"].get(r["risk_level"], 0) + 1
    out["storage"] = "supabase" if enabled() else "memory"
    return out
