"""
Tiện ích tốc độ: chạy song song các tra cứu ngoài (RDAP, DNS, Safe Browsing, Groq...) với ngân sách thời gian,
và bộ nhớ đệm có hạn sử dụng. Mục tiêu: một lần kiểm tra không bao giờ phải chờ tổng các timeout cộng dồn.
Tra cứu nào quá hạn thì kết quả là None → công cụ ghi "không tra được / chưa xác định", không đoán.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait

# Ngân sách mặc định cho một nhóm tra cứu ngoài (giây). Chỉnh bằng biến môi trường nếu mạng chậm.
BUDGET = float(os.getenv("NET_BUDGET_SECONDS", "6"))
POOL = ThreadPoolExecutor(max_workers=int(os.getenv("NET_WORKERS", "16")), thread_name_prefix="net")

_cache: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()


def cached(key: str, ttl: float, fn, ok=None, fail_ttl: float = 120):
    """Lưu đệm kết quả trong ttl giây. Nếu ok(kết quả) là False (tra lỗi) thì chỉ giữ fail_ttl giây để sớm thử lại."""
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = fn()
    stamp = now if (ok is None or ok(val)) else now - max(0.0, ttl - fail_ttl)
    with _lock:
        _cache[key] = (stamp, val)
        if len(_cache) > 5000:  # giữ RAM thấp
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:1000]:
                _cache.pop(k, None)
    return val


def parallel(tasks: dict, budget: float | None = None) -> dict:
    """Chạy song song {tên: hàm không tham số}. Trả {tên: kết quả hoặc None nếu lỗi / quá ngân sách}."""
    if not tasks:
        return {}
    futs = {k: POOL.submit(fn) for k, fn in tasks.items()}
    wait(futs.values(), timeout=BUDGET if budget is None else budget)
    out = {}
    for k, f in futs.items():
        if f.done() and not f.exception():
            out[k] = f.result()
        else:
            out[k] = None
    return out


def submit(fn, *a, **k):
    return POOL.submit(fn, *a, **k)


def result(fut, budget: float, default=None):
    try:
        return fut.result(timeout=budget)
    except Exception:  # noqa: BLE001 – quá hạn hoặc lỗi → coi như không tra được
        return default


class Timer:
    """Đo thời gian từng bước (trả về trong kết quả: timings_ms)."""

    def __init__(self):
        self.t0 = time.perf_counter()
        self.last = self.t0
        self.steps: dict[str, int] = {}

    def mark(self, name: str):
        now = time.perf_counter()
        self.steps[name] = round((now - self.last) * 1000)
        self.last = now

    def done(self) -> dict:
        self.steps["tổng"] = round((time.perf_counter() - self.t0) * 1000)
        return self.steps


# ---- Giới hạn lượt gọi Groq (chặn tạm, tránh hết hạn mức đúng lúc demo) ----
GROQ_MAX_PER_HOUR = int(os.getenv("GROQ_MAX_PER_HOUR", "300"))
_groq_calls: list[float] = []


class QuotaExceeded(RuntimeError):
    """Vượt trần lượt gọi Groq trong giờ → công cụ tự chuyển sang chế độ luật / đọc ảnh cục bộ."""


def groq_take() -> None:
    """Gọi ngay trước mỗi yêu cầu tới Groq. Vượt trần thì ném QuotaExceeded (nơi gọi đã có nhánh dự phòng)."""
    now = time.time()
    with _lock:
        while _groq_calls and now - _groq_calls[0] > 3600:
            _groq_calls.pop(0)
        if len(_groq_calls) >= GROQ_MAX_PER_HOUR:
            raise QuotaExceeded("Đã đạt trần lượt gọi AI trong giờ")
        _groq_calls.append(now)


def groq_usage() -> dict:
    now = time.time()
    with _lock:
        used = sum(1 for t in _groq_calls if now - t <= 3600)
    return {"used_last_hour": used, "limit_per_hour": GROQ_MAX_PER_HOUR}
