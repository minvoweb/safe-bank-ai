"""Xác thực số điện thoại: loại số (di động / cố định / VoIP / số ảo), nhà mạng, SIM swap, uy tín spam.

Tách 2 điểm:
- Điểm rủi ro (Risk Engine, bảng A): mức độ đáng nghi của số.
- Điểm xác thực (0–100, module này): hệ thống XÁC MINH được bao nhiêu thông tin về thuê bao.
  Điểm xác thực thấp = thiếu thông tin, KHÔNG có nghĩa số đáng ngờ.

eSIM là thuê bao di động hợp pháp, không bị coi là đáng ngờ. Không dịch vụ công khai nào cho biết chắc số đang dùng
eSIM hay SIM vật lý, nên hệ thống luôn ghi "không xác định được". SIM swap cũng không liên quan tới eSIM.

Dịch vụ bên ngoài (đều cần khóa, có thể trả phí) – chỉ chạy khi có biến môi trường, không có thì ghi "chưa tra được",
KHÔNG giả lập kết quả:
- Twilio Lookup v2 – Line Type Intelligence (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN); SIM Swap cần Twilio duyệt riêng
  (bật thêm TWILIO_SIM_SWAP=1). https://www.twilio.com/docs/lookup/v2-api/line-type-intelligence
- IPQualityScore Phone Validation (IPQS_API_KEY): điểm gian lận, VoIP, số ảo/dùng tạm, bị lạm dụng gần đây.
  https://www.ipqualityscore.com/documentation/phone-number-validation-api/overview
- Numverify (NUMVERIFY_API_KEY): hợp lệ, quốc gia, nhà mạng, loại số. https://numverify.com/documentation
- Truecaller: không có API công khai cho bên thứ ba tra số → không tích hợp.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.parse
import urllib.request

from . import net

TWILIO_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_SIM_SWAP = os.getenv("TWILIO_SIM_SWAP", "") == "1"
IPQS_KEY = os.getenv("IPQS_API_KEY", "").strip()
NUMVERIFY_KEY = os.getenv("NUMVERIFY_API_KEY", "").strip()

LINE_TYPE_VI = {"mobile": "Di động", "landline": "Cố định", "fixedVoip": "VoIP cố định (gọi qua Internet, gắn địa chỉ)",
                "nonFixedVoip": "VoIP không cố định / số ảo (thuê qua Internet)", "voip": "VoIP (gọi qua Internet)",
                "personal": "Số cá nhân", "tollFree": "Miễn cước (1800)", "premium": "Tính cước cao (1900)",
                "sharedCost": "Chia sẻ cước", "uan": "Số truy cập chung", "voicemail": "Hộp thư thoại", "pager": "Nhắn tin",
                "fixed_line": "Cố định", "toll_free": "Miễn cước", "special_services": "Dịch vụ đặc biệt", "wireless": "Di động"}
VIRTUAL_TYPES = {"nonFixedVoip", "voip", "VOIP", "Voip"}


def configured() -> dict:
    return {"twilio": bool(TWILIO_SID and TWILIO_TOKEN), "ipqs": bool(IPQS_KEY), "numverify": bool(NUMVERIFY_KEY)}


def e164(p: str) -> str:
    d = "".join(ch for ch in p if ch.isdigit() or ch == "+")
    if d.startswith("+"):
        return d
    if d.startswith("00"):
        return "+" + d[2:]
    if d.startswith("0"):
        return "+84" + d[1:]
    return "+" + d


def _get(url: str, headers: dict | None = None, timeout: float = 6) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "safe-bank-ai/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def twilio(num: str) -> dict:
    if not configured()["twilio"]:
        return {"ok": False, "configured": False}
    fields = "line_type_intelligence" + (",sim_swap" if TWILIO_SIM_SWAP else "")
    auth = base64.b64encode(f"{TWILIO_SID}:{TWILIO_TOKEN}".encode()).decode()
    try:
        d = _get(f"https://lookups.twilio.com/v2/PhoneNumbers/{urllib.parse.quote(num)}?Fields={fields}", {"Authorization": "Basic " + auth})
        lt = d.get("line_type_intelligence") or {}
        ss = d.get("sim_swap") or {}
        out = {"ok": True, "configured": True, "valid": d.get("valid"), "line_type": lt.get("type"), "carrier": lt.get("carrier_name")}
        lsw = (ss.get("last_sim_swap") or {})
        if lsw:
            out["sim_swap_recent"] = lsw.get("swapped_in_period")
            out["sim_swap_period"] = lsw.get("swap_period")
        return out
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "configured": True, "error": type(e).__name__}


def ipqs(num: str) -> dict:
    if not IPQS_KEY:
        return {"ok": False, "configured": False}
    try:
        d = _get(f"https://www.ipqualityscore.com/api/json/phone/{IPQS_KEY}/{urllib.parse.quote(num)}?country[]=VN&strictness=1")
        if not d.get("success", False):
            msg = str(d.get("message", "lỗi"))
            if "credit" in msg.lower():
                msg = "tài khoản IPQualityScore đã hết lượt tra hoặc gói hiện tại chưa có lượt tra số điện thoại"
            elif "key" in msg.lower():
                msg = "khóa IPQualityScore không hợp lệ"
            return {"ok": False, "configured": True, "error": msg[:120]}
        return {"ok": True, "configured": True, "valid": d.get("valid"), "active": d.get("active"), "fraud_score": d.get("fraud_score"),
                "recent_abuse": d.get("recent_abuse"), "voip": d.get("VOIP"), "prepaid": d.get("prepaid"), "risky": d.get("risky"),
                "line_type": d.get("line_type"), "carrier": d.get("carrier"), "spammer": d.get("spammer")}
    except ValueError:
        return {"ok": False, "configured": True, "error": "IPQualityScore trả về dữ liệu không đọc được"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "configured": True, "error": type(e).__name__}


def numverify(num: str) -> dict:
    if not NUMVERIFY_KEY:
        return {"ok": False, "configured": False}
    try:
        d = _get("https://apilayer.net/api/validate?" + urllib.parse.urlencode({"access_key": NUMVERIFY_KEY, "number": num.lstrip("+")}))
        if "valid" not in d:
            return {"ok": False, "configured": True, "error": str((d.get("error") or {}).get("info", "lỗi"))[:80]}
        return {"ok": True, "configured": True, "valid": d.get("valid"), "line_type": d.get("line_type"), "carrier": d.get("carrier"),
                "country": d.get("country_name")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "configured": True, "error": type(e).__name__}


def lookup_all(phone: str) -> dict:
    num = e164(phone)
    jobs = {k: (lambda f=f: f(num)) for k, f in (("twilio", twilio), ("ipqs", ipqs), ("numverify", numverify)) if configured()[k]}
    res = net.parallel(jobs, budget=7) if jobs else {}
    return {k: (res.get(k) or ({"ok": False, "configured": True, "error": "quá thời gian chờ"} if configured()[k] else {"ok": False, "configured": False}))
            for k in ("twilio", "ipqs", "numverify")}


def _status_text(r: dict, name: str) -> str:
    if not r.get("configured"):
        return f"{name}: chưa cấu hình khóa"
    return f"{name}: không tra được ({r.get('error', 'lỗi')})"


def verification(kind: str, info: dict, ext: dict, db_checked: bool, db_hits: int) -> dict:
    """Bảng xác minh 6 tiêu chí + điểm xác thực 0–100."""
    tw, iq, nv = ext["twilio"], ext["ipqs"], ext["numverify"]
    rows, score = [], 0

    def row(key, label, value, source, status, pts):
        nonlocal score
        score += pts
        rows.append({"key": key, "label": label, "value": value, "source": source, "status": status})

    # 1. Hợp lệ
    api_valid = next((r.get("valid") for r in (tw, iq, nv) if r.get("ok") and r.get("valid") is not None), None)
    src_valid = next((n for n, r in (("Twilio", tw), ("IPQualityScore", iq), ("Numverify", nv)) if r.get("ok") and r.get("valid") is not None), "")
    if api_valid is not None:
        row("validity", "Số hợp lệ", "Hợp lệ" if api_valid else "Không hợp lệ", src_valid, "verified" if api_valid else "suspicious", 20)
    elif kind == "invalid":
        row("validity", "Số hợp lệ", info.get("Loại số", "Không hợp lệ"), "Quy hoạch đầu số Việt Nam", "suspicious", 15)
    elif kind == "international":
        row("validity", "Số hợp lệ", "Số quốc tế – không kiểm tra được theo quy hoạch đầu số Việt Nam", "—", "unverified", 5)
    else:
        row("validity", "Số hợp lệ", "Đúng định dạng", "Quy hoạch đầu số Việt Nam", "verified", 15)
    # 2. Nhà mạng
    api_carrier = next((r.get("carrier") for r in (tw, iq, nv) if r.get("ok") and r.get("carrier")), None)
    if api_carrier:
        row("carrier", "Nhà mạng", api_carrier, next(n for n, r in (("Twilio", tw), ("IPQualityScore", iq), ("Numverify", nv)) if r.get("ok") and r.get("carrier")), "verified", 20)
    elif info.get("Nhà mạng cấp số (theo đầu số)"):
        row("carrier", "Nhà mạng", info["Nhà mạng cấp số (theo đầu số)"] + " (nhà mạng cấp số ban đầu; có thể đã chuyển mạng giữ số)", "Đầu số", "unverified", 10)
    else:
        row("carrier", "Nhà mạng", "Không xác định", "—", "unknown", 0)
    # 3. Loại số
    lt_raw = tw.get("line_type") if tw.get("ok") and tw.get("line_type") else (iq.get("line_type") if iq.get("ok") and iq.get("line_type") else
                                                                                  (nv.get("line_type") if nv.get("ok") and nv.get("line_type") else None))
    voip = bool(iq.get("ok") and iq.get("voip")) or (lt_raw in VIRTUAL_TYPES)
    if lt_raw:
        val = LINE_TYPE_VI.get(lt_raw, lt_raw) + (" – có dấu hiệu VoIP / số ảo" if voip and lt_raw not in VIRTUAL_TYPES else "")
        row("line_type", "Loại số", val, "Twilio / IPQualityScore / Numverify", "suspicious" if voip else "verified", 20)
    else:
        by_prefix = {"mobile": "Di động", "landline": "Cố định", "hotline": "Tổng đài doanh nghiệp", "official": "Tổng đài / khẩn cấp đã biết",
                     "short": "Số ngắn dịch vụ", "international": "Số quốc tế"}.get(kind, "Không xác định")
        row("line_type", "Loại số", by_prefix + " (theo đầu số; không phân biệt được VoIP / số ảo nếu không có dịch vụ tra cứu)", "Đầu số", "unverified", 10 if kind != "invalid" else 0)
    # 4. SIM swap
    if tw.get("ok") and tw.get("sim_swap_recent") is not None:
        row("sim_swap", "Thay SIM gần đây", ("Có, trong " + str(tw.get("sim_swap_period", ""))) if tw["sim_swap_recent"] else "Không",
            "Twilio SIM Swap", "suspicious" if tw["sim_swap_recent"] else "verified", 15)
    else:
        row("sim_swap", "Thay SIM gần đây", "Không tra được (cần dịch vụ SIM Swap của nhà mạng / Twilio được duyệt)", "—", "unknown", 0)
    # 5. Uy tín spam
    if iq.get("ok") and iq.get("fraud_score") is not None:
        bad = (iq.get("fraud_score") or 0) >= 85 or iq.get("recent_abuse") or iq.get("spammer")
        row("spam", "Bị báo cáo spam / lạm dụng", f"Điểm gian lận {iq['fraud_score']}/100" + (", bị lạm dụng gần đây" if iq.get("recent_abuse") else ""),
            "IPQualityScore", "suspicious" if bad else "verified", 15)
    elif db_checked:
        row("spam", "Bị báo cáo spam / lạm dụng", f"{db_hits} phản ánh trong cơ sở dữ liệu của hệ thống" if db_hits else "Chưa có phản ánh trong cơ sở dữ liệu của hệ thống",
            "CSDL cảnh báo (mẫu) + báo cáo cộng đồng", "suspicious" if db_hits else "unverified", 8)
    # 6. eSIM
    row("esim", "eSIM hay SIM vật lý", "Không xác định được – nhà mạng không công khai. eSIM là thuê bao hợp pháp, KHÔNG phải dấu hiệu lừa đảo.",
        "—", "unknown", 0)
    score = min(100, score + (10 if kind == "official" else 0))
    level = "Xác thực tốt" if score >= 70 else "Xác thực một phần" if score >= 40 else "Xác thực được rất ít"
    services = [("Twilio", tw), ("IPQualityScore", iq), ("Numverify", nv)]
    used = [n for n, r in services if r.get("ok")]
    notes = [_status_text(r, n) for n, r in services if not r.get("ok")]
    return {"score": score, "level": level, "rows": rows, "voip": voip, "services_used": used, "services_note": notes,
            "note": "Điểm xác thực cho biết hệ thống kiểm chứng được bao nhiêu thông tin về số này. Điểm thấp là do thiếu dữ liệu, "
                    "KHÔNG có nghĩa số đáng ngờ. Truecaller không có API công khai nên không dùng."}
