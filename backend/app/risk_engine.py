"""
Risk Engine + Evidence Engine của SAFE BANK AI.

Tách 3 thành phần:
  1. AI Detection (analyzers, intent, webcheck, lookup...): phát hiện và GIẢI THÍCH dấu hiệu.
     Mỗi dấu hiệu được gắn vào một tiêu chí (crit) với mức độ S từ 0 đến 4.
  2. Risk Engine (file này): tính điểm R = Σ W_i × S_i / 4 theo bộ trọng số trong config/risk_weights.json.
     Tiêu chí không có dữ liệu là "chưa xác định" – không mặc định bằng 0 – và được báo khoảng điểm có thể.
  3. Evidence Engine (file này): lưu bằng chứng, nguồn dữ liệu, thời điểm, độ tin cậy.

AI không tự kết luận một đối tượng là lừa đảo: điểm chỉ phản ánh dấu hiệu theo quy tắc đã công khai.
Độ tin cậy (Confidence) được hiển thị RIÊNG, không nhân vào điểm rủi ro.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config", "risk_weights.json")
_cfg: dict | None = None
_cfg_mtime = 0.0

S_MEANING = {0: "Không phát hiện", 1: "Dấu hiệu yếu", 2: "Dấu hiệu trung bình", 3: "Dấu hiệu mạnh", 4: "Được xác minh rõ ràng"}

# Loại nguồn → bậc tin cậy (theo bảng "Độ tin cậy của dữ liệu" trong đặc tả)
TIERS = {
    "official": (4, "Xác nhận từ tổ chức chính thức"),
    "expert": (4, "Nguồn an ninh mạng chuyên môn"),
    "technical": (3, "Dữ liệu kỹ thuật kiểm chứng được (DNS, chứng chỉ, chữ ký, mã kiểm tra)"),
    "sample_db": (3, "Cơ sở dữ liệu cảnh báo (bản demo: DỮ LIỆU MẪU)"),
    "user_bank_app": (3, "Thông tin ngân hàng hiển thị, do bạn nhập lại"),
    "community": (2, "Phản ánh cộng đồng chưa xác minh"),
    "user": (1, "Thông tin bạn cung cấp"),
    "ai": (1, "AI / bộ luật suy luận từ nội dung"),
}
CONF_LABEL = {4: "Rất cao", 3: "Cao", 2: "Trung bình", 1: "Thấp"}


def config() -> dict:
    """Đọc file cấu hình trọng số (tự nạp lại khi file thay đổi)."""
    global _cfg, _cfg_mtime
    m = os.path.getmtime(CONFIG_PATH)
    if _cfg is None or m != _cfg_mtime:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        for k, o in cfg["objects"].items():
            tot = sum(c["weight"] for c in o["criteria"])
            if abs(tot - 100) > 0.01:
                raise ValueError(f"Tổng trọng số của '{k}' là {tot}, phải bằng 100")
        _cfg, _cfg_mtime = cfg, m
    return _cfg


def level_of_points(r: float) -> tuple[str, str]:
    for lv in config()["levels"]:
        if r < lv["max"]:
            return lv["label"], lv["code"]
    return config()["levels"][-1]["label"], "high"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class Risk:
    """Bộ gom dấu hiệu cho một lần kiểm tra. Dùng:
        rk = Risk("phone")
        rk.hit("impersonation", 3, "Xưng ngân hàng nhưng dùng số di động", evidence="...", source="Bộ luật nhận diện", tier="ai")
        rk.checked("verified_report", "Đã tra CSDL cảnh báo", source="CSDL cảnh báo (mẫu)", tier="sample_db")
        out = rk.result()
    """

    def __init__(self, obj: str):
        self.obj = obj
        self.spec = config()["objects"][obj]
        self.rows = {c["id"]: {**c, "s": None, "evidence": [], "sources": [], "notes": []} for c in self.spec["criteria"]}
        self.signals: list[dict] = []
        self.evidence: list[dict] = []
        self.emergencies: list[str] = []
        self.floors: list[tuple[float, str]] = []

    # --- AI Detection đổ dấu hiệu vào ---
    def hit(self, crit: str, s: int, message: str, evidence: str = "", source: str = "Bộ luật nhận diện", tier: str = "ai",
            updated_at: str | None = None, signal: bool = True):
        row = self.rows[crit]
        s = int(max(0, min(4, s)))
        row["s"] = max(row["s"] or 0, s)
        row["evidence"].append(message if not evidence else f"{message} (“{evidence[:120]}”)")
        if source not in row["sources"]:
            row["sources"].append(source)
        self.evidence.append({"criterion": row["label"], "s": s, "finding": message, "quote": evidence[:200], "source": source,
                              "tier": tier, "tier_label": TIERS[tier][1], "updated_at": updated_at or now_iso()})
        if signal and s > 0:
            self.signals.append({"message": message, "evidence": evidence, "crit": crit, "s": s})

    def checked(self, crit: str, note: str = "", source: str = "", tier: str = "technical", updated_at: str | None = None):
        """Đã kiểm tra tiêu chí này và KHÔNG thấy dấu hiệu (S=0) – khác với chưa xác định."""
        row = self.rows[crit]
        if row["s"] is None:
            row["s"] = 0
        if note:
            row["notes"].append(note)
        if source:
            if source not in row["sources"]:
                row["sources"].append(source)
            self.evidence.append({"criterion": row["label"], "s": 0, "finding": note or "Không phát hiện", "quote": "", "source": source,
                                  "tier": tier, "tier_label": TIERS[tier][1], "updated_at": updated_at or now_iso()})

    def unknown(self, crit: str, note: str):
        self.rows[crit]["notes"].append(note)

    def emergency(self, reason: str):
        if reason not in self.emergencies:
            self.emergencies.append(reason)

    def floor(self, points: float, reason: str):
        """Sàn điểm cho tín hiệu cứng (nhóm bổ sung, lệch đặc tả gốc – đã được duyệt). Điểm theo công thức vẫn được giữ và hiển thị."""
        if all(r != reason for _, r in self.floors):
            self.floors.append((float(points), reason))

    def s_of(self, crit: str):
        return self.rows[crit]["s"]

    # --- Risk Engine ---
    def compute(self) -> dict:
        rows, r_min, r_max, known_w = [], 0.0, 0.0, 0.0
        for c in self.spec["criteria"]:
            row = self.rows[c["id"]]
            s = row["s"]
            w = c["weight"]
            pts = None if s is None else w * s / 4
            if s is None:
                r_max += w
            else:
                r_min += pts
                r_max += pts
                known_w += w
            rows.append({"id": c["id"], "label": c["label"], "weight": w, "s": s,
                         "s_label": "Chưa xác định" if s is None else S_MEANING[s],
                         "points": None if pts is None else round(pts, 2),
                         "evidence": row["evidence"][:4], "notes": row["notes"][:3], "sources": row["sources"]})
        cov = known_w
        formula = r_min
        fl = list(self.floors)
        if self.emergencies:
            fl.append((float(config().get("floors", {}).get("emergency", 75)), "Có cảnh báo khẩn cấp: " + "; ".join(self.emergencies)))
        applied = [(p, why) for p, why in fl if p > formula]
        if applied:
            r_min = max(p for p, _ in applied)
            r_max = max(r_max, r_min)
        label, code = level_of_points(r_min)
        insufficient = cov < config().get("min_coverage", 50) and r_min < 25
        if insufficient:
            label, code = "Chưa đủ dữ liệu để kết luận", "medium"
        if self.emergencies:
            code = "high"
            label = "Cảnh báo khẩn cấp"
        return {"object": self.obj, "object_title": self.spec["title"], "weights_origin": self.spec["origin"],
                "formula": "R = Σ Wᵢ × Sᵢ / 4", "score": round(r_min, 1), "score_max": round(r_max, 1),
                "formula_score": round(formula, 1),
                "floor": ({"score": round(r_min, 1), "reasons": [why for _, why in sorted(applied, key=lambda x: -x[0])],
                           "note": "Sàn cảnh báo cho tín hiệu cứng (nhóm bổ sung ngoài đặc tả): điểm không thấp hơn mức này dù công thức cho điểm thấp hơn."}
                          if applied else None),
                "coverage": round(cov), "rows": rows, "level": label, "level_code": code,
                "band": level_of_points(r_min)[0], "insufficient_data": insufficient,
                "emergency": self.emergencies,
                "note": "Điểm số không phải xác suất lừa đảo. Tiêu chí “chưa xác định” không được tính bằng 0 mà được báo riêng: "
                        f"nếu các tiêu chí đó đều xấu nhất, điểm có thể lên tới {round(r_max)}."}

    # --- Evidence Engine: độ tin cậy ---
    def confidence(self) -> dict:
        pos = [e for e in self.evidence if e["s"] >= 2]
        if pos:
            best = max(TIERS[e["tier"]][0] for e in pos)
            srcs = {e["source"] for e in pos}
            n_comm = sum(1 for e in pos if e["tier"] == "community")
            lvl = best
            # Chỉ nâng khi có NHIỀU NGUỒN ĐỘC LẬP thật (phản ánh cộng đồng). Nhiều bộ phát hiện AI cùng đọc
            # một đoạn văn bản không phải là nhiều nguồn → vẫn "Thấp".
            if best == 2 and len(srcs) >= 2:
                lvl = 3
            if best == 2 and n_comm < 2:
                lvl = 1
            why = {4: "Có xác nhận từ nguồn chính thức / chuyên môn.", 3: "Dựa trên dữ liệu kiểm chứng được hoặc nhiều nguồn độc lập.",
                   2: "Có nhiều phản ánh nhưng chưa được xác minh.", 1: "Chủ yếu do AI suy luận từ nội dung bạn cung cấp (hoặc một phản ánh đơn lẻ), chưa có nguồn xác minh."}[lvl]
        else:
            known = sum(1 for r in self.rows.values() if r["s"] is not None)
            tech = any(TIERS[e["tier"]][0] >= 3 for e in self.evidence)
            lvl = 2 if (known >= len(self.rows) * 0.7 and tech) else 1
            why = ("Đã kiểm tra phần lớn tiêu chí bằng dữ liệu kiểm chứng được và không thấy dấu hiệu – nhưng không có nguồn nào xác nhận là an toàn."
                   if lvl == 2 else "Thiếu dữ liệu ở nhiều tiêu chí, kết quả “chưa thấy dấu hiệu” có độ tin cậy thấp.")
        return {"level": CONF_LABEL[lvl], "score": lvl, "reason": why,
                "note": "Độ tin cậy hiển thị riêng, KHÔNG nhân vào điểm rủi ro."}

    def result(self, valid: tuple[str, str] | None, ownership: tuple[str, str] | None, extra_limits: list[str] | None = None,
               safety_verified: str | None = None) -> dict:
        risk = self.compute()
        conf = self.confidence()
        ver = verification(valid, ownership, risk, safety_verified) if valid and ownership else None
        ev = {"id": uuid.uuid4().hex[:12], "checked_at": now_iso(), "items": self.evidence}
        save_evidence(self.obj, ev, risk, ver, conf)
        return {"risk": risk, "confidence": conf, "verification": ver, "evidence": ev,
                "limits": (extra_limits or []) + ["Đây là công cụ sàng lọc hỗ trợ quyết định, không thay thế xác minh trực tiếp qua kênh chính thức."]}


STATUS_VI = {"verified": "Đã xác minh", "unverified": "Cần xác minh", "suspicious": "Có dấu hiệu lừa đảo", "unknown": "Không đủ dữ liệu"}


def _dim(status: str, note: str) -> dict:
    return {"status": status, "label": STATUS_VI[status], "note": note}


def verification(valid: tuple[str, str], ownership: tuple[str, str], risk: dict, safety_verified: str | None = None) -> dict:
    """3 chiều độc lập: Hợp lệ / Chính chủ / An toàn. Không bao giờ gộp thành 'an toàn' khi các chiều mâu thuẫn."""
    if risk["emergency"] or risk["score"] >= 50:
        safety = _dim("suspicious", "Có dấu hiệu lừa đảo theo bảng tính điểm" + (" và cảnh báo khẩn cấp." if risk["emergency"] else "."))
    elif risk["score"] >= 25:
        safety = _dim("unverified", "Có một số dấu hiệu, cần xác minh thêm.")
    elif risk["insufficient_data"]:
        safety = _dim("unknown", f"Mới có dữ liệu cho {risk['coverage']}% trọng số – chưa đủ căn cứ kết luận.")
    elif safety_verified:
        safety = _dim("verified", safety_verified)
    else:
        safety = _dim("unverified", "Chưa thấy dấu hiệu, nhưng không có nguồn nào xác nhận an toàn.")
    v, o = _dim(*valid), _dim(*ownership)
    if "suspicious" in (safety["status"], v["status"], o["status"]):
        overall = "suspicious"
    elif v["status"] == "unknown" and safety["status"] == "unknown":
        overall = "unknown"
    elif v["status"] == "verified" and o["status"] == "verified" and safety["status"] == "verified":
        overall = "verified"
    else:
        overall = "unverified"
    summary = {
        "suspicious": "Có dấu hiệu lừa đảo – không chuyển tiền, không cung cấp thông tin cho tới khi xác minh qua kênh chính thức.",
        "unverified": "Cần thận trọng, chưa đủ căn cứ kết luận. Hãy xác minh qua kênh chính thức.",
        "unknown": "Không đủ dữ liệu để đánh giá. Đừng coi là an toàn.",
        "verified": "Các chiều kiểm tra đều đã được xác minh từ nguồn đáng tin cậy.",
    }[overall]
    if o["status"] == "verified" and safety["status"] in ("suspicious", "unverified"):
        summary += " Lưu ý: tên chủ thể khớp KHÔNG có nghĩa là an toàn."
    return {"valid": v, "ownership": o, "safety": safety, "overall": {"status": overall, "label": STATUS_VI[overall]}, "summary": summary}


def apply(res: dict, block: dict, advice_by_code: dict | None = None) -> dict:
    """Ghép kết quả Risk Engine vào kết quả cũ của công cụ: điểm/mức lấy từ Risk Engine."""
    risk = block["risk"]
    res.update(block)
    res["score"] = round(risk["score"] / 100, 3)
    res["level"], res["level_code"] = risk["level"], risk["level_code"]
    ver = block.get("verification")
    if ver and ver["overall"]["status"] == "suspicious" and risk["level_code"] == "low":
        # Điểm theo trọng số còn thấp nhưng một chiều xác minh có dấu hiệu xấu (vd QR sai CRC): không hiển thị "rủi ro thấp"
        res["level"], res["level_code"] = "Cần thận trọng – có dấu hiệu bất thường", "medium"
        risk["level"], risk["level_code"] = res["level"], "medium"
    if advice_by_code:
        res["advice"] = advice_by_code[risk["level_code"]]
    if risk["emergency"]:
        res["advice"] = ["CẢNH BÁO KHẨN CẤP: " + "; ".join(risk["emergency"]) + ". Dừng lại ngay, không làm theo yêu cầu."] + list(res.get("advice") or [])
    return res


# ---------------------------------------------------------------------------
# Lưu bằng chứng (SQLite cục bộ; trên Render bản miễn phí ổ đĩa không bền vững)
# ---------------------------------------------------------------------------
_DB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "evidence.db")
_lock = threading.Lock()


def _conn():
    os.makedirs(os.path.dirname(_DB), exist_ok=True)
    c = sqlite3.connect(_DB)
    c.execute("create table if not exists evidence_log (id text primary key, object text, checked_at text, score real, "
              "level text, overall text, confidence text, payload text)")
    return c


def save_evidence(obj: str, ev: dict, risk: dict, ver: dict, conf: dict):
    try:
        with _lock, _conn() as c:
            c.execute("insert into evidence_log values (?,?,?,?,?,?,?,?)",
                      (ev["id"], obj, ev["checked_at"], risk["score"], risk["level"], ver["overall"]["label"] if ver else "", conf["level"],
                       json.dumps({"risk": risk, "verification": ver, "confidence": conf, "items": ev["items"]}, ensure_ascii=False)))
    except Exception as e:  # noqa: BLE001
        print("Không lưu được bằng chứng:", e)


def get_evidence(eid: str) -> dict | None:
    with _lock, _conn() as c:
        row = c.execute("select payload from evidence_log where id=?", (eid,)).fetchone()
    return json.loads(row[0]) if row else None
