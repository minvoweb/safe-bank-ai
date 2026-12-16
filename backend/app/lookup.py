"""
Các công cụ tra cứu nhanh: số điện thoại, số tài khoản, mã QR thanh toán (VietQR), tài khoản mạng xã hội, email,
tên miền. Mỗi công cụ kết hợp 3 lớp:
  1. Database: tra cứu dữ liệu lừa đảo đã ghi nhận (reports.lookup)
  2. AI Detection: phân tích dấu hiệu bất thường (luật + mô hình NLP/URL đã có)
  3. Community Report: số báo cáo từ cộng đồng người dùng
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from difflib import SequenceMatcher

from . import social_trust, webfeeds, phone_intel, emailauth, intent, net, reports, reputation, webcheck
from .analyzers import _s_from, analyze_message, content_criteria as _content_criteria, level_of, scenario_floor
from .data_gen import LEGIT_DOMAINS
from .risk_engine import Risk, apply, now_iso
from .features import TEXT_RULES, explain_url, extract_urls, match_text_rules, normalize_text

ADVICE_GENERIC = {
    "low": ["Chưa phát hiện dấu hiệu bất thường từ dữ liệu hiện có. Vẫn nên xác minh trực tiếp trước khi chuyển tiền."],
    "medium": ["Có dấu hiệu đáng ngờ hoặc thông tin chưa đầy đủ. Hãy xác minh qua kênh chính thức trước khi giao dịch.",
               "Gọi điện / gặp trực tiếp người nhận, hỏi người thân hoặc tổng đài ngân hàng."],
    "high": ["KHÔNG chuyển tiền, không cung cấp thông tin cá nhân, mã OTP.",
             "Nếu đã chuyển tiền: gọi ngay tổng đài ngân hàng để yêu cầu tra soát, phong tỏa; báo công an nơi gần nhất.",
             "Báo cáo cho cộng đồng bằng nút “Báo cáo lừa đảo” để người khác không bị lừa."],
}


def _result(module: str, score: float, signals, safe, db_res=None, extra=None, advice=None):
    score = float(max(0.0, min(1.0, score)))
    lv, code = level_of(score)
    r = {"module": module, "score": round(score, 3), "level": lv, "level_code": code, "signals": signals,
         "safe_signals": safe, "advice": advice or ADVICE_GENERIC[code]}
    if db_res is not None:
        r["db"] = {"value": db_res["value"], "verified": len(db_res["verified"]), "community": db_res["community"]["count"]}
    if extra:
        r.update(extra)
    return r


# ---------------------------------------------------------------------------
# Cầu nối sang Risk Engine
# ---------------------------------------------------------------------------
SAMPLE_DB = "CSDL cảnh báo của SAFE BANK AI (bản demo: dữ liệu mẫu)"
COMMUNITY = "Báo cáo cộng đồng SAFE BANK AI (chưa xác minh)"
OFFICIAL_LIST_UPDATED = "2026-12-15"


def _db_to_risk(rk: Risk, db_res: dict, label: str, verified_crit: str, community_crit: str | None):
    """Lớp CSDL + cộng đồng → tiêu chí của Risk Engine. Trả lịch sử phản ánh (thời gian, nội dung)."""
    for e in db_res["verified"]:
        rk.hit(verified_crit, 4, f"{label} có trong danh sách cảnh báo: {e['category']}.", e.get("note", ""),
               source=SAMPLE_DB, tier="sample_db")
    if db_res["verified"]:
        from .risk_engine import config as _cfg
        rk.floor(_cfg().get("floors", {}).get("verified_db", 75),
                 f"{label} trùng danh sách cảnh báo đã xác minh (bản demo dùng dữ liệu mẫu)")
    if not db_res["verified"]:
        rk.checked(verified_crit, "Không có trong danh sách cảnh báo", source=SAMPLE_DB, tier="sample_db")
    n = db_res["community"]["count"]
    recent = db_res["community"]["recent"]
    crit = community_crit or verified_crit
    if n:
        s = (1 if n == 1 else 2 if n <= 2 else 3 if n <= 4 else 4) if community_crit else (1 if n < 3 else 2)
        rk.hit(crit, s, f"Có {n} phản ánh từ cộng đồng (chưa xác minh) về {label.lower()} này.",
               "; ".join(r.get("category", "") for r in recent[:3]), source=COMMUNITY, tier="community",
               updated_at=(recent[0].get("created_at") if recent else None))
    elif community_crit:
        rk.checked(community_crit, "Chưa có phản ánh nào", source=COMMUNITY, tier="community")
    return [{"time": r.get("created_at"), "category": r.get("category"), "content": (r.get("description") or "")[:300],
             "evidence": "Người dùng tự báo cáo – chưa được kiểm duyệt"} for r in recent]


def _finish(module: str, rk: Risk, safe: list, db_res, extra: dict, valid, ownership, limits=None, advice=None,
            other_signals=None, safety_verified=None):
    res = _result(module, 0.0, rk.signals + (other_signals or []), safe, db_res, extra, advice=advice)
    block = rk.result(valid, ownership, limits, safety_verified)
    return apply(res, block, None if advice else ADVICE_GENERIC)


# ---------------------------------------------------------------------------
# Số điện thoại
# ---------------------------------------------------------------------------
# Đầu số di động (theo Wikipedia "Telephone numbers in Vietnam" và danh sách nhà mạng ảo – quantrimang.com).
# Từ 2018 Việt Nam cho chuyển mạng giữ số, nên đầu số chỉ cho biết nhà mạng CẤP SỐ BAN ĐẦU.
MOBILE_PREFIXES = {
    "Viettel": ["032", "033", "034", "035", "036", "037", "038", "039", "086", "096", "097", "098"],
    "VinaPhone": ["081", "082", "083", "084", "085", "088", "091", "094"],
    "MobiFone": ["070", "076", "077", "078", "079", "089", "090", "093"],
    "Vietnamobile": ["052", "056", "058", "092"],
    "Gmobile": ["059", "099"],
    "iTel (nhà mạng ảo, hạ tầng VinaPhone)": ["087"],
    "Wintel (nhà mạng ảo, trước là Reddi, hạ tầng VinaPhone)": ["055"],
}
MVNO_NOTE = {"089": "Đầu 089 của MobiFone; nhà mạng ảo Local (ASIM) cũng dùng đầu số này trên hạ tầng MobiFone.",
             "077": "Đầu 0777 còn được nhà mạng ảo VNSKY dùng trên hạ tầng MobiFone."}
# Tổng đài chính thức hay bị mạo danh. Luôn đối chiếu thêm với số in sau thẻ / website chính thức.
OFFICIAL_NUMBERS = {
    "113": "Công an – cảnh sát phản ứng nhanh", "114": "Cứu hỏa, cứu nạn", "115": "Cấp cứu y tế", "111": "Tổng đài bảo vệ trẻ em",
    "156": "Tổng đài tiếp nhận phản ánh cuộc gọi, tin nhắn lừa đảo, rác", "5656": "Đầu số nhận tin nhắn phản ánh tin nhắn/cuộc gọi rác, lừa đảo",
    "18008098": "Tổng đài Viettel", "198": "Tổng đài Viettel", "18001091": "Tổng đài VinaPhone", "9191": "Tổng đài VinaPhone",
    "18001090": "Tổng đài MobiFone", "9090": "Tổng đài MobiFone", "789": "Tổng đài Vietnamobile",
    "1900545413": "Tổng đài Vietcombank", "19009247": "Tổng đài BIDV", "1900558868": "Tổng đài VietinBank",
    "1900558818": "Tổng đài Agribank", "1800588822": "Tổng đài Techcombank", "1900545426": "Tổng đài MB Bank",
    "1900545486": "Tổng đài ACB", "1900545415": "Tổng đài VPBank", "1900555588": "Tổng đài Sacombank", "1900585885": "Tổng đài TPBank",
}
# Đầu số quốc tế từng bị cảnh báo gọi nháy máy (Bộ TT&TT/Bộ Công Thương)
WANGIRI_CODES = {"375": "Belarus", "371": "Latvia", "381": "Serbia", "563": "Chile (Valparaíso)", "370": "Lithuania", "255": "Tanzania",
                 "243": "CH Congo", "232": "Sierra Leone", "882": "mạng vệ tinh quốc tế"}
SELF_CHECK = [
    "Nhà mạng KHÔNG công khai tên chủ thuê bao của người khác (thông tin thuê bao được pháp luật bảo vệ), nên không có công cụ hợp pháp nào tra được số này đã đăng ký chính chủ hay chưa và đứng tên ai. Trang/ứng dụng nào nói tra được tên chủ số người khác thì không đáng tin.",
    "Chủ thuê bao tự kiểm tra số CỦA MÌNH: soạn TTTB <số CCCD> gửi 1414 (gửi từ chính số đó), hoặc vào ứng dụng My Viettel / My VNPT / My MobiFone.",
    "Muốn biết người gọi là ai: gọi lại qua số tổng đài chính thức của tổ chức họ tự xưng (số in sau thẻ, trên website), KHÔNG gọi lại số vừa gọi đến.",
    "Màn hình hiện đúng số tổng đài hay đúng tên người thân vẫn có thể bị giả mạo hiển thị. Căn cứ vào NỘI DUNG yêu cầu (chuyển tiền, OTP, cài app) chứ không chỉ vào số.",
]


def phone_info(p: str) -> dict:
    """Phân loại số: di động / cố định / tổng đài / quốc tế / số ngắn, nhà mạng gốc theo đầu số."""
    raw = p
    p = re.sub(r"[^\d+]", "", p or "")
    info: dict = {"Số đã chuẩn hóa": p}
    if p.startswith("+84"):
        p = "0" + p[3:]
    elif p.startswith("0084"):
        p = "0" + p[4:]
    if p.startswith("+") or p.startswith("00"):
        code = p.lstrip("+")[2:] if p.startswith("00") else p[1:]
        cc = next((c for c in sorted(WANGIRI_CODES, key=len, reverse=True) if code.startswith(c)), None)
        info.update({"Loại số": "Số quốc tế (mã nước khác +84)", "kind": "international",
                     "Mã nước": "+" + (cc or code[:3]) + (f" – {WANGIRI_CODES[cc]}" if cc else ""), "wangiri": bool(cc)})
        return info
    if p in OFFICIAL_NUMBERS:
        info.update({"Loại số": "Số tổng đài / khẩn cấp đã biết", "kind": "official", "Thuộc về": OFFICIAL_NUMBERS[p]})
        return info
    if re.fullmatch(r"1[89]00\d{4,6}", p):
        info.update({"Loại số": "Tổng đài doanh nghiệp " + ("1800 (miễn phí cho người gọi)" if p.startswith("1800") else "1900 (người gọi trả cước)"),
                     "kind": "hotline", "Thuộc về": "Chưa có trong danh sách tổng đài đã biết"})
        return info
    if re.fullmatch(r"\d{3,5}", p):
        info.update({"Loại số": "Số ngắn / đầu số dịch vụ", "kind": "short"})
        return info
    if re.fullmatch(r"0\d{9}", p):
        pre = p[:3]
        carrier = next((c for c, ps in MOBILE_PREFIXES.items() if pre in ps), None)
        if carrier:
            info.update({"Loại số": "Di động (thuê bao cá nhân hoặc doanh nghiệp)", "kind": "mobile",
                         "Nhà mạng cấp số (theo đầu số)": carrier,
                         "Lưu ý chuyển mạng": "Số có thể đã chuyển mạng giữ số, nên nhà mạng hiện tại có thể khác."})
            if pre in MVNO_NOTE:
                info["Ghi chú đầu số"] = MVNO_NOTE[pre]
            return info
        if p.startswith("02"):
            info.update({"Loại số": "Lỗi định dạng: số cố định phải có 11 chữ số (02x + 8 số)", "kind": "invalid"})
            return info
        info.update({"Loại số": "Đầu số chưa được cấp cho nhà mạng Việt Nam nào", "kind": "invalid"})
        return info
    if re.fullmatch(r"02\d{9}", p):
        info.update({"Loại số": "Cố định (mã vùng " + p[:3] + ")", "kind": "landline"})
        return info
    info.update({"Loại số": "Không đúng định dạng số Việt Nam", "kind": "invalid"})
    return info


def check_phone(phone: str, context: str = ""):
    db_res = reports.lookup("phone", phone)
    p = db_res["value"]
    info = phone_info(phone)
    kind = info.pop("kind")
    wangiri = info.pop("wangiri", False)
    rk = Risk("phone")
    safe, other = [], []
    history = _db_to_risk(rk, db_res, "Số điện thoại", "verified_report", "report_history")
    if kind == "international":
        other.append({"message": "Số gọi từ NƯỚC NGOÀI (bắt đầu bằng + hoặc 00 với mã nước khác 84)."
                      + (" Mã nước này nằm trong danh sách từng bị cảnh báo gọi nháy máy: gọi lại có thể bị tính cước rất cao." if wangiri else
                         " Ngân hàng, cơ quan nhà nước Việt Nam không gọi cho bạn từ số nước ngoài."), "evidence": info.get("Mã nước", "")})
        valid = ("unverified", "Số quốc tế – đúng định dạng nhưng không thuộc nhà mạng Việt Nam.")
    elif kind == "invalid":
        other.append({"message": f"{info['Loại số']}. Có thể là số ảo hoặc số bị giả mạo hiển thị (spoofing).", "evidence": p})
        valid = ("suspicious", info["Loại số"])
    elif kind == "short":
        valid = ("unverified", "Số ngắn / đầu số dịch vụ – không xác định được đơn vị sở hữu.")
    else:
        valid = ("verified", f"Đúng định dạng: {info['Loại số']}" + (f", đầu số cấp cho {info['Nhà mạng cấp số (theo đầu số)']}" if kind == "mobile" else "")
                 + " (theo quy hoạch đầu số công khai).")
    if kind == "official":
        ownership = ("verified", f"Trùng số {info['Thuộc về']} trong danh sách công bố trên website chính thức (cập nhật {OFFICIAL_LIST_UPDATED}). "
                                 "Nhưng số HIỂN THỊ khi gọi đến có thể bị giả mạo – hãy tự gọi lại số này.")
        safe.append(f"Đây là số {info['Thuộc về']} (theo danh sách công bố chính thức).")
    elif kind == "hotline":
        ownership = ("unknown", "Đầu số tổng đài doanh nghiệp chưa có trong danh sách đã biết – đối chiếu số in sau thẻ / trên website chính thức.")
    else:
        ownership = ("unknown", "Không tra được chủ thuê bao của số người khác (dữ liệu nhà mạng không công khai). Chỉ chủ số tự tra được: soạn TTTB gửi 1414.")
    scen = []
    if context.strip():
        src = "Phân tích nội dung bạn kể (bộ luật + thư viện kịch bản)"
        codes, floor, scen = _content_criteria(rk, context, "impersonation", "urgent_transfer", "otp_request", None, src)
        if kind == "mobile" and codes & {"impersonate_bank", "authority", "org_impersonation"}:
            rk.hit("impersonation", 3, "Người gọi xưng là ngân hàng / công an / cơ quan nhưng dùng số di động cá nhân. Các tổ chức này liên hệ qua tổng đài chính thức.",
                   p, source=src)
        if kind == "official" and codes & {"otp", "credentials", "transfer", "fee_first", "remote_app", "pay_to_receive"}:
            rk.hit("impersonation", 4, "Cuộc gọi hiện số tổng đài nhưng lại đòi OTP / chuyển tiền / cài ứng dụng – tổng đài thật không làm vậy: dấu hiệu GIẢ MẠO HIỂN THỊ SỐ.",
                   context[:120], source=src)
        it = intent.rule_intent(context)
        if it and it["matches"] and it["score"] >= 0.6:
            m0 = it["matches"][0]
            scen = [m0['title']] + list(scen)
            if rk.s_of("urgent_transfer") and m0.get("complete"):
                rk.hit("urgent_transfer", 3, f"Lời kể khớp kịch bản “{m0['title']}”.", "; ".join(it["evidence"][:1]), source=src)
        if scen:
            other.append({"message": "Nội dung bạn kể khớp kịch bản: " + "; ".join(scen[:2]), "evidence": context[:120]})
    else:
        for c in ("impersonation", "urgent_transfer", "otp_request"):
            rk.unknown(c, "Chưa có nội dung cuộc gọi / tin nhắn từ số này – hãy mô tả người gọi nói gì.")
    # Xác thực thuê bao (Twilio / IPQS / Numverify nếu có khóa) – tách khỏi điểm rủi ro
    ext = phone_intel.lookup_all(p) if kind in ("mobile", "landline", "international", "invalid", "hotline") else \
        {k: {"ok": False, "configured": phone_intel.configured()[k], "error": "không áp dụng cho số tổng đài / số ngắn"} for k in ("twilio", "ipqs", "numverify")}
    n_hits = len(db_res["verified"]) + db_res["community"]["count"]
    ver = phone_intel.verification(kind, info, ext, db_checked=True, db_hits=n_hits)
    iq = ext["ipqs"]
    if iq.get("ok") and ((iq.get("fraud_score") or 0) >= 85 or iq.get("recent_abuse")):
        rk.hit("report_history", 2, f"IPQualityScore: điểm gian lận {iq.get('fraud_score')}/100" + (", bị lạm dụng gần đây" if iq.get("recent_abuse") else "") + ".",
               p, source="IPQualityScore", tier="expert")
    if ver["voip"]:
        if context.strip() and rk.s_of("impersonation"):
            rk.hit("impersonation", 3, "Người gọi xưng là tổ chức nhưng số là VoIP / số ảo thuê qua Internet – ngân hàng, cơ quan không gọi bằng số loại này.",
                   p, source="Loại số (dịch vụ tra cứu)", tier="expert")
        other.append({"message": "Số là VoIP / số ảo (gọi qua Internet, dễ thuê và bỏ). Đây chỉ là dấu hiệu phụ, không tự nó chứng minh lừa đảo.", "evidence": p})
        rk.floor(25, "số là VoIP / số ảo (theo dịch vụ tra cứu loại số)")
    if ext["twilio"].get("ok") and ext["twilio"].get("sim_swap_recent"):
        other.append({"message": "Số này vừa được thay SIM gần đây – có thể đã bị chiếm số. Xác minh lại qua kênh khác trước khi tin.", "evidence": p})
        rk.floor(25, "số vừa thay SIM gần đây (Twilio SIM Swap)")
    info["Đăng ký chính chủ"] = "Không tra được với số của người khác (xem hướng dẫn bên dưới)"
    info["Uy tín nhà mạng"] = ("Mọi nhà mạng trong danh sách đều được Nhà nước cấp phép; nhà mạng không quyết định số đó có lừa đảo hay không"
                               if kind == "mobile" else "Không áp dụng")
    limits = ["Số hiển thị khi gọi đến có thể bị GIẢ MẠO (caller ID spoofing): kể cả khi hiện đúng số tổng đài, vẫn có thể là kẻ gian.",
              "Loại số VoIP / số ảo, SIM swap chỉ tra được khi cấu hình dịch vụ Twilio / IPQualityScore / Numverify (" + "; ".join(ver["services_note"] or ["đã cấu hình"]) + ").",
              "Không tra được ai đứng tên số của người khác; nhà mạng không công khai dữ liệu này.",
              "Danh sách cảnh báo trong bản demo là dữ liệu mẫu; phản ánh cộng đồng chưa được kiểm duyệt."]
    return _finish("phone_check", rk, safe, db_res, {"info": info, "self_check": SELF_CHECK, "report_history": history, "scenarios": scen, "phone_verification": ver},
                   valid, ownership, limits, other_signals=other)


# ---------------------------------------------------------------------------
# Số tài khoản + tên người nhận
# ---------------------------------------------------------------------------
AUTHORITY_RE = re.compile(r"cong an|vien kiem sat|toa an|co quan dieu tra|cuc thue|bao hiem xa hoi|ngan hang|kho bac|chinh phu|bo ")
BUSINESS_RE = re.compile(r"cong ty|cty|tnhh|co phan|shop|cua hang|doanh nghiep|truong|benh vien|hop tac xa")
VIETQR_CLIENT_ID = os.getenv("VIETQR_CLIENT_ID", "").strip()
VIETQR_API_KEY = os.getenv("VIETQR_API_KEY", "").strip()


def name_similarity(a: str, b: str) -> float:
    na = " ".join(re.findall(r"[a-z]+", normalize_text(a)))
    nb = " ".join(re.findall(r"[a-z]+", normalize_text(b)))
    return SequenceMatcher(None, na, nb).ratio() if na and nb else 0.0


def bank_bin(bank: str) -> str:
    b = normalize_text(bank).replace(" ", "")
    if re.fullmatch(r"\d{6}", b):
        return b
    for k, v in BANK_BINS.items():
        if normalize_text(v).replace(" ", "") in b or b and b in normalize_text(v).replace(" ", ""):
            return k
    return ""


def licensed_name_lookup(account: str, bank: str) -> dict:
    """Tra tên thụ hưởng qua dịch vụ có cấp phép (tùy chọn). Mặc định TẮT.
    Hỗ trợ API tra cứu của VietQR.io (cần VIETQR_CLIENT_ID + VIETQR_API_KEY từ tài khoản doanh nghiệp đã đăng ký).
    Chưa được kiểm thử với khóa thật trong bản demo."""
    if not (VIETQR_CLIENT_ID and VIETQR_API_KEY):
        return {"ok": False, "configured": False, "result": "Chưa cấu hình dịch vụ tra tên thụ hưởng được cấp phép"}
    b = bank_bin(bank)
    if not b:
        return {"ok": False, "configured": True, "result": "Chưa xác định được ngân hàng (BIN) để tra"}
    req = urllib.request.Request("https://api.vietqr.io/v2/lookup", method="POST",
                                 data=json.dumps({"bin": b, "accountNumber": account}).encode(),
                                 headers={"x-client-id": VIETQR_CLIENT_ID, "x-api-key": VIETQR_API_KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read())
        name = (data.get("data") or {}).get("accountName", "")
        if data.get("code") == "00" and name:
            return {"ok": True, "configured": True, "name": name, "result": f"Tên thụ hưởng: {name}", "updated_at": now_iso()}
        return {"ok": False, "configured": True, "result": f"Không tra được ({data.get('desc', 'không có dữ liệu')})"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "configured": True, "result": f"Không tra được ({type(e).__name__})"}


def check_account(account: str, bank: str = "", expected_name: str = "", shown_name: str = "", note: str = "", amount: float | None = None):
    db_res = reports.lookup("bank_account", account)
    acc = db_res["value"]
    rk = Risk("account")
    safe = []
    history = _db_to_risk(rk, db_res, "Số tài khoản", "verified_warning", "multi_reports")
    look = licensed_name_lookup(acc, bank)
    bank_name, name_src, name_tier = "", "", ""
    if look.get("ok"):
        bank_name, name_src, name_tier = look["name"], "Dịch vụ tra tên thụ hưởng (VietQR.io)", "official"
    elif shown_name.strip():
        bank_name, name_src, name_tier = shown_name.strip(), "Tên app ngân hàng hiển thị (bạn nhập lại)", "user_bank_app"
    if not 6 <= len(acc) <= 19:
        valid = ("suspicious", "Số tài khoản không đúng độ dài thông thường (6–19 chữ số).")
    elif look.get("ok"):
        valid = ("verified", "Tài khoản tồn tại (dịch vụ tra cứu trả về tên thụ hưởng).")
    elif shown_name.strip():
        valid = ("verified", "Tài khoản tồn tại: app ngân hàng hiển thị được tên chủ tài khoản (theo bạn nhập).")
    else:
        valid = ("unverified", "Đúng định dạng; chưa xác nhận được tài khoản có tồn tại.")
    # Không nhất quán người nhận
    if expected_name.strip() and bank_name:
        sim = name_similarity(expected_name, bank_name)
        if sim < 0.75:
            rk.hit("recipient_mismatch", 4 if sim < 0.5 else 3,
                   f"Tên chủ tài khoản (“{bank_name}”) KHÔNG KHỚP với người/đơn vị bạn định chuyển (“{expected_name}”).",
                   f"độ giống {sim*100:.0f}%", source=name_src, tier=name_tier)
            ownership = ("suspicious", f"Tên chủ tài khoản “{bank_name}” không khớp “{expected_name}” ({name_src}).")
        else:
            rk.checked("recipient_mismatch", "Tên chủ tài khoản khớp người bạn định chuyển", source=name_src, tier=name_tier)
            safe.append("Tên chủ tài khoản khớp với người bạn định chuyển tiền.")
            ownership = ("verified" if name_tier == "official" else "verified",
                         f"Tên chủ tài khoản khớp “{expected_name}” – nguồn: {name_src}.")
    elif bank_name:
        ownership = ("unverified", f"Tài khoản đứng tên “{bank_name}” ({name_src}) – chưa có tên người bạn định chuyển để đối chiếu.")
        rk.unknown("recipient_mismatch", "Chưa nhập tên người/đơn vị bạn định chuyển tiền.")
    else:
        ownership = ("unknown", "Không đủ dữ liệu: tra tên thụ hưởng cần dịch vụ được ngân hàng/NAPAS cấp phép (" + look["result"].lower()
                     + "). Hãy nhập số tài khoản vào app ngân hàng (chưa bấm chuyển) để xem tên thật.")
        rk.unknown("recipient_mismatch", "Chưa có tên chủ tài khoản do ngân hàng hiển thị.")
    # Tài khoản trung gian
    target = normalize_text(expected_name or "")
    if expected_name.strip() and bank_name:
        bn = normalize_text(bank_name)
        if AUTHORITY_RE.search(target) and not AUTHORITY_RE.search(bn) and not BUSINESS_RE.search(bn):
            rk.hit("mule", 4, "Bạn được yêu cầu chuyển tiền cho cơ quan nhà nước / ngân hàng nhưng tài khoản nhận đứng tên CÁ NHÂN. Cơ quan chức năng không bao giờ yêu cầu chuyển vào tài khoản cá nhân.",
                   bank_name, source=name_src, tier=name_tier)
            rk.hit("recipient_mismatch", 4, "Người nhận không phải tổ chức như được giới thiệu.", bank_name, source=name_src, tier=name_tier, signal=False)
            rk.emergency("Yêu cầu chuyển tiền cho cơ quan nhà nước / ngân hàng vào tài khoản đứng tên cá nhân")
        elif BUSINESS_RE.search(target) and not BUSINESS_RE.search(bn) and name_similarity(expected_name, bank_name) < 0.75:
            rk.hit("mule", 2, "Bạn trả tiền cho công ty / cửa hàng nhưng tài khoản nhận đứng tên cá nhân khác – có thể là tài khoản trung gian.",
                   bank_name, source=name_src, tier=name_tier)
        else:
            rk.checked("mule", "Không thấy dấu hiệu tài khoản trung gian", source=name_src, tier=name_tier)
    else:
        rk.unknown("mule", "Cần tên người định chuyển và tên chủ tài khoản để đánh giá.")
    # Thông tin giao dịch
    if note.strip():
        hits = {h["code"]: h for h in match_text_rules(note, TEXT_RULES)}
        fl, sc = scenario_floor(set(hits))
        if sc:
            rk.hit("abnormal_tx", _s_from(fl), "Lý do / nội dung chuyển khoản khớp kịch bản: " + "; ".join(sc[:2]), note[:120],
                   source="Phân tích lý do chuyển khoản bạn nhập")
        else:
            rk.checked("abnormal_tx", "Lý do chuyển khoản không có dấu hiệu bất thường", source="Phân tích lý do chuyển khoản bạn nhập", tier="ai")
    else:
        rk.unknown("abnormal_tx", "Chưa có lý do / nội dung chuyển khoản.")
    if not bank_name:
        safe.append("Mẹo: nhập số tài khoản vào app ngân hàng (chưa bấm chuyển) để xem tên chủ tài khoản thật, rồi điền vào ô “Tên hiển thị trong app” để đối chiếu.")
    limits = ["Tên thụ hưởng chỉ tra được qua dịch vụ có cấp phép của ngân hàng/NAPAS; bản demo mặc định không có, nên chiều “Chính chủ” dựa vào tên bạn nhập lại từ app ngân hàng.",
              "Tên khớp KHÔNG có nghĩa là an toàn: kẻ gian có thể dùng tài khoản đứng tên thật của chính chúng hoặc tài khoản thuê/mua.",
              "Danh sách cảnh báo trong bản demo là dữ liệu mẫu; phản ánh cộng đồng chưa được kiểm duyệt."]
    info = {"Ngân hàng": bank} if bank else {}
    info["Tra tên thụ hưởng (dịch vụ cấp phép)"] = look["result"]
    return _finish("account_check", rk, safe, db_res, {"info": info, "report_history": history}, valid, ownership, limits)


# ---------------------------------------------------------------------------
# Tên miền: tra cứu + tuổi tên miền (RDAP)
# ---------------------------------------------------------------------------
_rdap_cache: dict[str, tuple[float, int | None]] = {}


def domain_age_days(domain: str) -> int | None:
    """Tuổi tên miền qua RDAP (chuẩn thay thế WHOIS). Trả None nếu không tra được (mất mạng, .vn chưa hỗ trợ...)."""
    now = time.time()
    if domain in _rdap_cache and now - _rdap_cache[domain][0] < 86400:
        return _rdap_cache[domain][1]
    r = webcheck.rdap(domain)  # dùng chung bộ đệm với trang Website (timeout ngắn)
    age = r.get("age_days") if r.get("ok") else None
    _rdap_cache[domain] = (now, age)
    return age


def registrable(host: str) -> str:
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "edu", "gov", "co") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def domain_signals(host: str):
    signals, safe, s = [], [], 0.0
    if not host:
        return s, signals, safe
    d = registrable(host)
    db_res = reports.lookup("domain", host)
    add, sg, sf = reports.db_signals(db_res, "Tên miền")
    s, signals = add, sg
    if not any(d == L or d.endswith("." + L) for L in LEGIT_DOMAINS) and not d.endswith("gov.vn"):
        age = domain_age_days(d)
        if age is not None:
            if age < 90:
                s = max(s, 0.6)
                signals.append({"message": f"Tên miền {d} mới đăng ký {age} ngày trước – trang lừa đảo thường dùng tên miền mới.", "evidence": d})
            elif age > 3 * 365:
                safe.append(f"Tên miền {d} đã hoạt động hơn {age // 365} năm.")
        for legit in LEGIT_DOMAINS:
            name = legit.split(".")[0]
            dn = d.split(".")[0]
            if dn != name and len(name) >= 5 and SequenceMatcher(None, dn, name).ratio() >= 0.8:
                s = max(s, 0.7)
                signals.append({"message": f"Tên miền “{d}” nhái tên miền chính thức “{legit}”.", "evidence": d})
                break
    return s, signals, safe


# ---------------------------------------------------------------------------
# Mã QR thanh toán (chuẩn EMVCo / VietQR – NAPAS)
# ---------------------------------------------------------------------------
BANK_BINS = {
    "970436": "Vietcombank", "970415": "VietinBank", "970418": "BIDV", "970405": "Agribank", "970407": "Techcombank",
    "970422": "MB Bank", "970416": "ACB", "970432": "VPBank", "970403": "Sacombank", "970423": "TPBank",
    "970437": "HDBank", "970443": "SHB", "970441": "VIB", "970448": "OCB", "970426": "MSB", "970431": "Eximbank",
    "970440": "SeABank", "970449": "LPBank", "970454": "Bản Việt", "970409": "Bac A Bank", "970412": "PVcomBank",
    "970419": "NCB", "970428": "Nam A Bank", "970425": "ABBANK", "970427": "VietABank", "970433": "Vietbank",
    "970438": "BaoViet Bank", "970452": "KienlongBank", "970429": "SCB", "970424": "Shinhan Bank", "970458": "UOB",
}


def tlv(payload: str) -> dict:
    out, i = {}, 0
    while i + 4 <= len(payload):
        tag, ln = payload[i:i + 2], payload[i + 2:i + 4]
        if not ln.isdigit():
            break
        n = int(ln)
        out[tag] = payload[i + 4:i + 4 + n]
        i += 4 + n
    return out


def crc16_ccitt(data: str) -> str:
    crc = 0xFFFF
    for ch in data.encode("utf-8"):
        crc ^= ch << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def parse_vietqr(payload: str) -> dict | None:
    if not payload.startswith("000201"):
        return None
    top = tlv(payload)
    info = {"Loại mã": "QR động (có sẵn số tiền)" if top.get("01") == "12" else "QR tĩnh"}
    acct_info = tlv(top.get("38", ""))
    if acct_info.get("00", "").upper().startswith("A000000727"):
        inner = tlv(acct_info.get("01", ""))
        bin_ = inner.get("00", "")
        info["Ngân hàng"] = BANK_BINS.get(bin_, f"Mã BIN {bin_}")
        info["Số tài khoản / thẻ"] = inner.get("01", "")
        info["Dịch vụ"] = {"QRIBFTTA": "Chuyển tiền đến tài khoản", "QRIBFTTC": "Chuyển tiền đến thẻ"}.get(acct_info.get("02", ""), acct_info.get("02", ""))
        info["_vietqr"] = True
    if "54" in top:
        try:
            info["Số tiền"] = f"{float(top['54']):,.0f} đ".replace(",", ".")
            info["_amount"] = float(top["54"])
        except ValueError:
            pass
    if "59" in top:
        info["Tên người nhận (trong mã)"] = top["59"]
    add = tlv(top.get("62", ""))
    if "08" in add:
        info["Nội dung chuyển khoản"] = add["08"]
    crc_ok = None
    idx = payload.rfind("6304")
    if idx != -1 and len(payload) >= idx + 8:
        crc_ok = crc16_ccitt(payload[:idx + 4]) == payload[idx + 4:idx + 8].upper()
    info["_crc_ok"] = crc_ok
    return info


def decode_qr_image(raw: bytes) -> list[str]:
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Không đọc được ảnh.")
    det = cv2.QRCodeDetector()
    tries = [img, cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)]
    h, w = img.shape[:2]
    if max(h, w) > 1600:
        f = 1600 / max(h, w)
        tries.append(cv2.resize(img, (int(w * f), int(h * f))))
    if max(h, w) < 400:
        tries.append(cv2.resize(img, (w * 3, h * 3), interpolation=cv2.INTER_NEAREST))
    for im in tries:
        ok, texts, _, _ = det.detectAndDecodeMulti(im)
        texts = [t for t in (texts or []) if t]
        if ok and texts:
            return texts
        t, _, _ = det.detectAndDecode(im)
        if t:
            return [t]
    return []


def check_qr(raw: bytes | None = None, text: str = "", expected_name: str = "", expected_amount: float | None = None, purpose: str = ""):
    payloads = [text.strip()] if text.strip() else decode_qr_image(raw or b"")
    if not payloads:
        raise ValueError("Không tìm thấy mã QR trong ảnh. Hãy chụp rõ, thẳng và đủ sáng.")
    rk = Risk("qr")
    safe, other = [], []
    info: dict = {}
    payload = payloads[0]
    tech = "Giải mã QR + chuẩn EMVCo/VietQR (NAPAS)"
    if len(payloads) > 1:
        rk.hit("abnormal_payment", 2, f"Ảnh chứa {len(payloads)} mã QR – cẩn thận mã QR bị dán đè lên mã thật.", "", source=tech, tier="technical")
    q = parse_vietqr(payload)
    db_res = None
    history: list = []
    advice_extra: list[str] = []
    safety_ok = None
    if q is not None:
        info = {k: v for k, v in q.items() if not k.startswith("_")}
        rk.checked("malicious_url", "Mã thanh toán không chứa đường link", source=tech)
        rk.checked("content_mismatch", "Đúng loại mã thanh toán chuyển khoản", source=tech)
        if q.get("_crc_ok") is False:
            rk.hit("abnormal_payment", 4, "Mã kiểm tra (CRC) của QR không đúng – nội dung mã có thể đã bị chỉnh sửa / tạo giả.", "", source=tech, tier="technical")
            valid = ("suspicious", "Sai mã kiểm tra CRC – mã có thể đã bị sửa.")
        else:
            safe.append("Mã QR đúng chuẩn EMVCo/VietQR (mã kiểm tra CRC hợp lệ).")
            valid = ("verified", f"Đúng chuẩn VietQR, CRC hợp lệ, ngân hàng: {info.get('Ngân hàng', 'không rõ')}.")
        acc = q.get("Số tài khoản / thẻ", "")
        if acc:
            db_res = reports.lookup("bank_account", acc)
            history = _db_to_risk(rk, db_res, "Số tài khoản trong mã QR", "reports", None)
        else:
            rk.unknown("reports", "Mã không chứa số tài khoản để tra.")
        note = q.get("Nội dung chuyển khoản", "")
        if note:
            hits = {h["code"]: h for h in match_text_rules(note, TEXT_RULES)}
            fl, sc = scenario_floor(set(hits))
            scam_reason = set(hits) & {"fee_first", "pay_to_receive", "investment", "job_scam", "prize", "loan", "customs_gift", "authority"}
            if sc or scam_reason:
                rk.hit("abnormal_payment", max(_s_from(fl), 2), "Nội dung chuyển khoản trong mã có dấu hiệu: " +
                       "; ".join(sc[:2] or [hits[c]["message"] for c in sorted(scam_reason)][:1]), note, source="Phân tích nội dung chuyển khoản")
                rk.hit("content_mismatch", 3, "Nội dung chuyển khoản là lý do thường gặp trong lừa đảo (phí, thuế, xác minh...), không giống thanh toán hàng hóa / dịch vụ.",
                       note, source="Phân tích nội dung chuyển khoản", signal=False)
        amt = q.get("_amount", 0)
        if expected_amount and amt and abs(amt - expected_amount) > 0.5:
            rk.hit("abnormal_payment", 3, f"Số tiền cài sẵn trong mã ({info.get('Số tiền')}) KHÁC số tiền bạn định trả ({expected_amount:,.0f} đ).".replace(",", "."),
                   "", source=tech, tier="technical")
        elif expected_amount and amt:
            safe.append("Số tiền trong mã khớp số tiền bạn định trả.")
        if amt >= 20_000_000:
            rk.hit("abnormal_payment", 1, f"Mã QR cài sẵn số tiền lớn ({info.get('Số tiền')}). Kiểm tra kỹ trước khi xác nhận.", "", source=tech, tier="technical")
        if rk.s_of("abnormal_payment") is None:
            rk.checked("abnormal_payment", "Thông tin thanh toán không có gì bất thường", source=tech)
        name = q.get("Tên người nhận (trong mã)", "")
        if expected_name and name:
            sim = name_similarity(expected_name, name)
            if sim < 0.75:
                rk.hit("recipient_mismatch", 4 if sim < 0.5 else 3,
                       f"Tên người nhận trong mã QR (“{name}”) không khớp với người/cửa hàng bạn định trả tiền (“{expected_name}”).",
                       f"độ giống {sim*100:.0f}%", source=tech, tier="technical")
                ownership = ("suspicious", f"Tên trong mã “{name}” không khớp “{expected_name}”.")
            else:
                rk.checked("recipient_mismatch", "Tên người nhận trong mã khớp", source=tech)
                safe.append("Tên người nhận trong mã QR khớp với người bạn định trả tiền.")
                ownership = ("unverified", f"Tên ghi trong mã khớp “{expected_name}”, nhưng tên này do người tạo mã tự ghi – hãy đối chiếu tên app ngân hàng hiện ra khi quét.")
        else:
            rk.unknown("recipient_mismatch", "Chưa nhập tên người/cửa hàng bạn định trả tiền" if name else "Mã không ghi tên người nhận.")
            ownership = ("unknown", "Mã không ghi tên người nhận – tên thật chỉ thấy khi quét bằng app ngân hàng." if not name else
                         f"Mã ghi tên “{name}” (do người tạo mã tự ghi). Nhập tên người/cửa hàng bạn định trả để đối chiếu.")
        advice_extra = ["Sau khi quét, app ngân hàng sẽ hiện TÊN CHỦ TÀI KHOẢN thật – luôn đối chiếu trước khi bấm chuyển.",
                        "Ở cửa hàng: kiểm tra mã QR có bị dán đè lên mã cũ không."]
    elif re.match(r"^(https?://|www\.)", payload, re.I):
        info = {"Loại mã": "Đường link", "Nội dung": payload[:200]}
        valid = ("unverified", "Mã QR chứa đường link, không phải mã thanh toán VietQR.")
        ownership = ("unknown", "Không xác định được chủ sở hữu đường link từ mã QR.")
        host = (payload.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower()
        reps = reputation.check(payload)
        listed = [r for r in reps if r.get("listed")]
        for r in reps:
            info[f"Danh tiếng – {r['source']}"] = r["result"]
        if listed:
            rk.hit("malicious_url", 4, f"Đường link trong QR bị {listed[0]['source']} cảnh báo: {listed[0]['result']}.", payload[:80],
                   source=listed[0]["source"], tier="expert", updated_at=listed[0].get("updated_at"))
            rk.emergency("Đường link trong mã QR nằm trong danh sách phishing/mã độc")
        ds, dsig, _ = domain_signals(host)
        reasons, url_safe = explain_url(payload)
        for x in dsig:
            rk.hit("malicious_url", 3 if ds >= 0.6 else 2, x["message"], x.get("evidence", host), source="RDAP / so khớp tên miền", tier="technical")
        for r in reasons[:3]:
            rk.hit("malicious_url", 2, r, host, source="Phân tích cấu trúc URL")
        if rk.s_of("malicious_url") is None:
            if any(r.get("ok") for r in reps):
                rk.checked("malicious_url", "Không có trong danh sách cảnh báo đã tra", source=", ".join(r["source"] for r in reps if r.get("ok")), tier="expert")
            else:
                rk.unknown("malicious_url", "Chưa tra được nguồn danh tiếng URL bên ngoài.")
        safe += url_safe
        rk.hit("content_mismatch", 3, "Mã QR thanh toán thật (VietQR) không mở trang web. QR dẫn tới đường link cần đặc biệt cẩn thận, KHÔNG nhập mật khẩu/OTP trên trang mở ra.",
               payload[:80], source=tech, tier="technical")
        rk.unknown("recipient_mismatch", "Mã không chứa thông tin người nhận.")
        rk.unknown("abnormal_payment", "Mã không chứa thông tin thanh toán.")
        db_res = reports.lookup("domain", host)
        history = _db_to_risk(rk, db_res, "Tên miền trong mã QR", "reports", None)
    else:
        info = {"Loại mã": "Văn bản", "Nội dung": payload[:200]}
        valid = ("unverified", "Mã QR chứa văn bản, không phải mã thanh toán VietQR.")
        ownership = ("unknown", "Không xác định được người tạo mã.")
        rk.checked("malicious_url", "Không chứa đường link", source=tech)
        rk.hit("content_mismatch", 2, "Mã QR không phải mã thanh toán chuẩn – đọc kỹ nội dung trước khi làm theo.", payload[:80], source=tech, tier="technical")
        _content_criteria(rk, payload, None, None, None, None, "Phân tích nội dung mã")
        for c in ("recipient_mismatch", "abnormal_payment", "reports"):
            rk.unknown(c, "Mã không chứa thông tin thanh toán.")
    if purpose.strip():
        info["Mục đích bạn nhập"] = purpose.strip()
    limits = ["Tên người nhận ghi trong mã do người tạo mã tự điền; tên thật chỉ hiện khi quét bằng app ngân hàng.",
              "Danh sách cảnh báo trong bản demo là dữ liệu mẫu; phản ánh cộng đồng chưa được kiểm duyệt."]
    res = _finish("qr_check", rk, safe, db_res, {"info": info, "raw": payload[:500], "report_history": history}, valid, ownership, limits,
                  other_signals=other, safety_verified=safety_ok)
    res["advice"] = res["advice"] + advice_extra
    return res


# ---------------------------------------------------------------------------
# Tài khoản mạng xã hội
# ---------------------------------------------------------------------------
PLATFORMS = {"facebook.com": "Facebook", "zalo.me": "Zalo", "t.me": "Telegram", "tiktok.com": "TikTok",
             "instagram.com": "Instagram", "x.com": "X (Twitter)", "twitter.com": "X (Twitter)", "youtube.com": "YouTube"}
BANK_WORDS = re.compile(r"vietcombank|vcb|vietinbank|bidv|agribank|techcombank|mbbank|acb|vpbank|sacombank|tpbank|nganhang|ngan-hang|bank")
SUPPORT_WORDS = re.compile(r"ho ?tro|hotro|cskh|cham soc|support|24h|24/7|tong dai|khieu nai|lay lai tien|thu hoi|cuu ho")
INVEST_WORDS = re.compile(r"dau ?tu|x2|x3|loi nhuan|forex|coin|crypto|bitcoin|usdt|san giao dich|lai cao|kiem tien")


GOV_WORDS = re.compile(r"cong an|bo cong an|vien kiem sat|toa an|chinh phu|ubnd|cuc thue|bao hiem xa hoi|bhxh|vneid|dich vu cong|bo tai chinh")
SHOP_WORDS = re.compile(r"(giam|sale|off) ?\d{2} ?%|gia (re|soc|si)|xa kho|thanh ly|dong gia|chi con \d+ (suat|san pham)")
GROUP_LABELS = {
    "G1": ("Yêu cầu thông tin xác thực nhạy cảm / chiếm quyền thiết bị", 25),
    "G2": ("Yêu cầu chuyển tiền có tính ép buộc (gấp, đe dọa, giữ bí mật)", 20),
    "G3": ("Mạo danh tổ chức (ngân hàng, cơ quan, thương hiệu)", 20),
    "G4": ("Yêu cầu phí trước để nhận tiền / hoàn tiền / rút tiền", 15),
    "G5": ("Đường link có dấu hiệu độc hại", 15),
    "G6": ("Thông tin nhận tiền mâu thuẫn với trang", 5),
}


def _points_to_score(p: int) -> float:
    """Thang sàng lọc trong hồ sơ Fanpage (0–24 / 25–49 / 50–74 / 75–100) → thang 0–1 của hệ thống."""
    if p < 25:
        return round(0.05 + p / 100, 3)
    if p < 50:
        return round(0.32 + (p - 25) / 25 * 0.26, 3)
    if p < 75:
        return round(0.62 + (p - 50) / 25 * 0.16, 3)
    return round(min(0.98, 0.82 + (p - 75) / 100), 3)


LOGIN_WALL = re.compile(r"log in|dang nhap|sign up|you must log in|log into facebook|create new account|tao tai khoan moi")


GENERIC_META = re.compile(r"dang nhap|log in|login|sign up|dang ky|create an account|tao tai khoan|see posts, photos and more|"
                          r"ket noi voi ban be|connect with friends|watch the latest videos|xem video moi nhat|zalo web|^facebook$|^tiktok")


def fetch_social_public(v: str) -> dict:
    """Đọc phần CÔNG KHAI của trang (thẻ og:title/description, chữ hiển thị). Facebook/TikTok thường chặn khi chưa đăng nhập:
    khi đó ghi rõ là không đọc được, không đoán."""
    url = "https://" + v if not v.startswith("http") else v
    page = net.result(net.submit(webcheck.fetch, url), 6) or {"ok": False, "error": "trang phản hồi quá chậm"}
    if not page.get("ok"):
        return {"ok": False, "reason": page.get("error") or "không tải được trang"}
    html = page["html"]
    meta = {}
    for prop in ("og:title", "og:description", "description", "twitter:description"):
        m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) + r'["\'][^>]*content=["\']([^"\']*)', html, re.I) or \
            re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']' + re.escape(prop), html, re.I)
        if m and m.group(1).strip():
            meta[prop] = webcheck.unescape(m.group(1).strip())
    text = webcheck.page_text(html)
    # Bỏ thẻ mô tả chung chung của nền tảng ("Đăng nhập Facebook…", "Log in or sign up…") – đó không phải nội dung của Trang.
    meta = {k: x for k, x in meta.items() if not GENERIC_META.search(normalize_text(x))}
    parts = list(dict.fromkeys(meta.values()))
    useful = " ".join(parts)
    host = (page.get("final_url") or url).split("//")[-1].split("/")[0].lower()
    on_platform = any(host == d or host.endswith("." + d) for d in PLATFORMS)
    wall = bool(LOGIN_WALL.search(normalize_text(text[:3000]))) or bool(LOGIN_WALL.search(normalize_text((page.get("final_url") or "").lower())))
    if on_platform:
        # Chữ trên giao diện Facebook/TikTok (nút đăng nhập, "Quên mật khẩu?", chân trang...) KHÔNG phải nội dung của Trang
        # → chỉ dùng thẻ mô tả công khai của chính Trang. Trước đây chữ "mật khẩu" của khung đăng nhập làm mọi trang bị báo đòi mật khẩu.
        if len(useful) < 30:
            return {"ok": False, "reason": "Trang yêu cầu đăng nhập nên không đọc được nội dung công khai" if wall else
                    "Trang không có mô tả công khai đọc được", "meta": meta}
        return {"ok": True, "text": useful, "meta": meta, "final_url": page.get("final_url"), "reason": None}
    if wall and len(useful) < 60:
        return {"ok": False, "reason": "Trang yêu cầu đăng nhập nên không đọc được nội dung công khai", "meta": meta}
    body = useful + "\n" + text[:8000]
    return {"ok": len(body.strip()) > 40, "text": body.strip(), "meta": meta, "final_url": page.get("final_url"),
            "reason": None if len(body.strip()) > 40 else "Trang gần như không có chữ công khai"}


def check_social(link: str, page_name: str = "", content: str = "", beneficiary: str = "", fetch: bool = True, image_text: str = "",
                 official_site: str = "", page_info: dict | None = None, vision_profile: dict | None = None):
    """Kiểm tra Fanpage / tài khoản mạng xã hội theo "Hồ sơ nhận diện Fanpage có dấu hiệu lừa đảo".
    Nguồn nội dung: (1) phần công khai đọc được của trang, (2) nội dung người dùng dán, (3) chữ đọc từ ảnh chụp trang."""
    _host0 = reports.normalize("social", link).split("/")[0] if link.strip() else ""
    if re.search(r"(^|\.)(facebook\.com|fb\.com|fb\.me|m\.me)$", _host0):
        # Facebook luôn chặn đọc khi chưa đăng nhập → không vào trang nữa; chỉ dùng ảnh chụp, nội dung dán và thông tin bấm chọn
        pub = {"ok": False, "reason": "không vào đọc trang Facebook (Facebook chặn khi chưa đăng nhập); dùng ảnh chụp, nội dung dán và thông tin bạn chọn", "skipped": True}
    elif fetch and link.strip():
        pub = fetch_social_public(reports.normalize("social", link))
    else:
        pub = {"ok": False, "reason": "không yêu cầu đọc trang"}
    sources = []
    if pub.get("ok"):
        sources.append("nội dung công khai của trang")
    if content.strip():
        sources.append("nội dung bạn dán")
    if image_text.strip():
        sources.append("chữ đọc từ ảnh chụp trang")
    content = "\n".join(x for x in [pub.get("text", "") if pub.get("ok") else "", content, image_text] if x.strip())
    db_res = reports.lookup("social", link)
    v = db_res["value"]
    signals, safe = [], []
    host = v.split("/")[0]
    platform = next((p for d, p in PLATFORMS.items() if host == d or host.endswith("." + d)), None)
    handle = normalize_text(v.split("/", 1)[1] if "/" in v else v).replace(".", " ").replace("_", " ").replace("-", " ")
    name_n = normalize_text(page_name)
    ident = f"{handle} {name_n}"
    groups: dict[str, str] = {}

    def hit(g, msg, ev=""):
        if g not in groups:
            groups[g] = ev or msg
        signals.append({"message": msg, "evidence": ev})

    if "." in host and not platform:
        hit("G5", f"Đường link không thuộc mạng xã hội chính thức ({host}) – có thể là trang giả mạo đăng nhập Facebook/Zalo.", host)
    if BANK_WORDS.search(ident.replace(" ", "")) and (SUPPORT_WORDS.search(ident) or "ngan hang" in ident):
        hit("G3", "Trang tự xưng ngân hàng / “hỗ trợ khách hàng ngân hàng”. Ngân hàng chỉ dùng fanpage chính thức dẫn về website chính thức, không nhắn tin trước xin thông tin thẻ, OTP.", ident.strip())
    elif GOV_WORDS.search(ident):
        hit("G3", "Trang dùng tên cơ quan nhà nước. Cơ quan chức năng thông báo trên cổng thông tin chính thức, không thu phí qua tin nhắn Fanpage.", ident.strip())
    if re.search(r"lay lai tien|thu hoi (tien|tai san)|ho tro nan nhan|cuu ho|ho tro lua dao", ident + " " + normalize_text(content)):
        hit("G4", "Trang “hỗ trợ lấy lại tiền bị lừa” – thường đòi phí hồ sơ, phí luật sư trước: chiêu lừa đảo LẦN HAI nhắm vào nạn nhân.", "lấy lại tiền")
    invest = bool(INVEST_WORDS.search(ident))
    scen = []
    floor = 0.0

    if content.strip():
        cn = normalize_text(content)
        codes = {h["code"]: h for h in match_text_rules(content, TEXT_RULES)}
        floor, scen = scenario_floor(set(codes))
        scen = list(scen)
        if {"otp", "credentials", "remote_app"} & codes.keys() or re.search(r"ma khoi phuc|chup (man hinh )?(ung dung|app) ngan hang", cn):
            h = codes.get("otp") or codes.get("credentials") or codes.get("remote_app")
            hit("G1", h["message"] if h else "Đòi mã khôi phục / ảnh chụp ứng dụng ngân hàng.", h["evidence"] if h else "")
        money = {"transfer", "fee_first"} & codes.keys() or re.search(r"chuyen khoan (truoc|ngay)|coc truoc|dat coc", cn)
        if money and {"urgent", "threat", "secrecy"} & codes.keys():
            hit("G2", "Thúc ép chuyển tiền (gấp, đe dọa hoặc yêu cầu giữ bí mật).", next(codes[c]["evidence"] for c in ("urgent", "threat", "secrecy") if c in codes))
        if "fee_first" in codes or ("prize" in codes and money) or ("loan" in codes and money):
            ev = (codes.get("fee_first") or codes.get("prize") or codes.get("loan"))["evidence"]
            hit("G4", "Yêu cầu nộp phí / thuế / tiền mở khóa trước khi nhận tiền, quà, khoản vay hoặc hoàn tiền.", ev)
        if "investment" in codes or invest:
            invest = True
        if "job_scam" in codes and money:
            scen.append("Tuyển cộng tác viên / làm nhiệm vụ phải nạp tiền")
            hit("G4", "Tuyển cộng tác viên nhưng yêu cầu đặt cọc / nạp tiền làm nhiệm vụ.", codes["job_scam"]["evidence"])
        if SHOP_WORDS.search(cn) and money:
            scen.append("Shop giá rẻ bất thường yêu cầu chuyển khoản / đặt cọc trước")
            signals.append({"message": "Giá thấp bất thường kèm yêu cầu chuyển khoản/đặt cọc trước – ưu tiên thanh toán có bảo vệ (COD, sàn TMĐT).", "evidence": SHOP_WORDS.search(cn).group(0)})
            groups.setdefault("G2", "giá rẻ + chuyển khoản trước")
        links3 = extract_urls(content)[:3]
        net.parallel({u: (lambda u=u: domain_signals((u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower())) for u in links3}, budget=5)
        for u in links3:
            host_u = (u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower()
            ds, dsig, _ = domain_signals(host_u)
            reasons, _safe = explain_url(u)
            if ds >= 0.6 or reasons:
                hit("G5", f"Đường link trong nội dung trang có dấu hiệu đáng ngờ: {(dsig[0]['message'] if dsig else reasons[0])}", u)
    if invest:
        scen.append("Đầu tư / tiền ảo / ngoại hối lợi nhuận cao")
        if "G4" not in groups and "G2" not in groups:
            signals.append({"message": "Trang quảng bá đầu tư / kiếm tiền nhanh – kiểm tra giấy phép tại cơ quan quản lý, không dựa vào ảnh khoe lãi.", "evidence": ""})
            groups.setdefault("G4", "đầu tư")
    if beneficiary.strip() and page_name.strip():
        if SequenceMatcher(None, normalize_text(beneficiary), name_n).ratio() < 0.5:
            hit("G6", f"Tên người nhận tiền “{beneficiary}” không khớp tên trang “{page_name}” – cần lời giải thích/giấy tờ hợp lệ.", beneficiary)

    profile = intent.topic_profile(content) if content.strip() else None
    it = intent.rule_intent(content) if content.strip() else None
    if it and it["matches"] and it["score"] >= 0.6:
        m0 = it["matches"][0]
        scen.append(m0['title'])
        floor = max(floor, it["score"])
        signals.append({"message": "Phân tích ý đồ: " + it["reasoning"], "evidence": "; ".join(it["evidence"][:2])})
    if profile and profile["sentences"] >= 4 and profile["money_ratio"] >= 0.4:
        top = ", ".join(t["topic"] for t in sorted(profile["topics"], key=lambda x: -x["count"])[:3])
        signals.append({"message": f"Nội dung trang nói về tiền rất nhiều: {profile['money_sentences']}/{profile['sentences']} câu liên quan tới {top}.",
                        "evidence": profile["topics"][0]["example"] if profile["topics"] else ""})
        groups.setdefault("G2", "nội dung xoay quanh tiền")
    points = sum(GROUP_LABELS[g][1] for g in groups)
    breakdown = [{"group": GROUP_LABELS[g][0], "points": GROUP_LABELS[g][1], "evidence": ev} for g, ev in groups.items()]
    # ---- Risk Engine (bảng E) ----
    rk = Risk("social")
    src_c = "Phân tích nội dung trang (" + (", ".join(sources) or "không có nội dung") + ")"
    history = _db_to_risk(rk, db_res, "Tài khoản mạng xã hội", "verified_warning", None)
    if "G3" in groups:
        rk.hit("brand_impersonation", 3, "Trang dùng tên ngân hàng / cơ quan nhà nước – cần đối chiếu với trang chính thức.", groups["G3"], source="Phân tích tên trang và đường dẫn", signal=False)
    if "G5" in groups:
        rk.hit("brand_impersonation", 3, "Đường link không thuộc mạng xã hội chính thức hoặc dẫn tới trang đáng ngờ.", groups["G5"], source="Phân tích đường dẫn", tier="technical", signal=False)
    if rk.s_of("brand_impersonation") is None:
        rk.checked("brand_impersonation", "Tên trang / đường dẫn không mạo danh thương hiệu đã biết", source="Phân tích tên trang và đường dẫn", tier="ai")
    if content.strip():
        if "G1" in groups:
            rk.hit("money_request", 4, "Đòi OTP / mật khẩu / mã khôi phục / ảnh chụp app ngân hàng.", groups["G1"], source=src_c, signal=False)
            rk.emergency("Trang yêu cầu cung cấp OTP / mật khẩu / mã khôi phục")
        if "G4" in groups:
            rk.hit("money_request", 4, "Yêu cầu nộp phí / cọc / nạp tiền trước.", groups["G4"], source=src_c, signal=False)
        if "G2" in groups:
            rk.hit("money_request", 3, "Thúc ép chuyển tiền / nội dung xoay quanh tiền.", groups["G2"], source=src_c, signal=False)
        if rk.s_of("money_request") is None:
            rk.checked("money_request", "Không thấy yêu cầu chuyển tiền", source=src_c, tier="ai")
        ads = 0
        if invest:
            ads = 3
        if profile and profile["sentences"] >= 4 and profile["money_ratio"] >= 0.4:
            ads = max(ads, 3 if profile["money_ratio"] >= 0.6 else 2)
        if it and it["matches"] and it["score"] >= 0.6:
            ads = max(ads, _s_from(it["score"]))
        if SHOP_WORDS.search(normalize_text(content)):
            ads = max(ads, 2)
        if ads:
            rk.hit("suspicious_ads", ads, "Nội dung quảng cáo / mời gọi đáng ngờ: " + ("; ".join(scen[:2]) or "nói nhiều về tiền"), "", source=src_c, signal=False)
        else:
            rk.checked("suspicious_ads", "Không thấy quảng cáo đáng ngờ", source=src_c, tier="ai")
    else:
        for c in ("money_request", "suspicious_ads"):
            rk.unknown(c, "Chưa đọc được nội dung trang – hãy dán nội dung hoặc tải ảnh chụp trang.")
    # Hồ sơ trang: điểm tin cậy (trang clone: mới lập, ít bài, toàn chuyện tiền/cho vay, không mặt người, ít tương tác...)
    pfacts, psrc = social_trust.merge(social_trust.normalize_facts(page_info), vision_profile or {})
    cmr = (profile["money_ratio"] if profile and profile["sentences"] >= 4 else None)
    trust = social_trust.score(pfacts, psrc, content_money_ratio=cmr)
    ts = social_trust.risk_s(trust)
    if ts is None:
        rk.unknown("profile_trust", "Chưa đủ thông tin hồ sơ trang (ngày tạo, số bài, tương tác...) – điền nhanh ở mục “Thông tin về trang” hoặc tải ảnh chụp trang.")
    elif ts == 0:
        rk.checked("profile_trust", f"Hồ sơ trang đáng tin (điểm tin cậy {trust['trust']}/100)", source="Điểm tin cậy hồ sơ trang", tier="user")
    else:
        bad = [i["note"].rstrip(".") for i in trust["items"] if i["verdict"] == "bad"] or [i["note"].rstrip(".") for i in trust["items"] if i["verdict"] == "warn"]
        rk.hit("profile_trust", ts, f"Điểm tin cậy hồ sơ trang {trust['trust']}/100 ({trust['level']}): " + "; ".join(bad[:3]),
               "", source="Điểm tin cậy hồ sơ trang (" + ", ".join(sorted(set(psrc.values()) | ({"Phân tích nội dung trang"} if cmr is not None else set()))) + ")",
               tier="user", signal=False)
        # Nhiều dấu hiệu hồ sơ cùng lúc: nâng điểm sàn (không dùng một dấu hiệu đơn lẻ)
        if trust["trust"] < 30 and trust.get("bad_count", 0) >= 3:
            rk.floor(50, f"hồ sơ trang có {trust['bad_count']} dấu hiệu giống trang clone (điểm tin cậy {trust['trust']}/100)")
        elif trust["trust"] < 50 and sum(1 for i in trust["items"] if i["verdict"] != "good") >= 3:
            rk.floor(25, f"hồ sơ trang kém tin cậy (điểm tin cậy {trust['trust']}/100)")
        if trust["trust"] < 50:
            signals.append({"message": f"Hồ sơ trang kém tin cậy ({trust['trust']}/100): " + "; ".join(bad[:3]), "evidence": ""})
    # Thông tin liên hệ: tên người nhận tiền + link về website chính thức
    official_host = webcheck.registrable(re.sub(r"^https?://", "", official_site.strip().lower()).split("/")[0]) if official_site.strip() else ""
    links = extract_urls(content) if content.strip() else []
    if "G6" in groups:
        rk.hit("contact_inconsistent", 3, "Tên người nhận tiền không khớp tên trang.", groups["G6"], source="Thông tin bạn cung cấp", tier="user", signal=False)
    if official_host:
        outside = [u for u in links if webcheck.registrable(u.split("//")[-1].split("/")[0].lower()) not in (official_host,) and
                   not any(u.split("//")[-1].startswith(d) for d in PLATFORMS)]
        to_official = [u for u in links if webcheck.registrable(u.split("//")[-1].split("/")[0].lower()) == official_host]
        if outside:
            rk.hit("contact_inconsistent", 3, f"Trang dẫn tới website khác với website chính thức {official_host}.", outside[0], source="So sánh link trên trang với website chính thức", tier="technical")
        elif to_official:
            safe.append(f"Link trên trang dẫn về đúng website chính thức {official_host}.")
            rk.checked("contact_inconsistent", "Link trên trang dẫn về website chính thức", source="So sánh link trên trang với website chính thức", tier="technical")
        else:
            rk.unknown("contact_inconsistent", "Nội dung không có link để so với website chính thức.")
    elif "G6" not in groups:
        if beneficiary.strip() and page_name.strip():
            rk.checked("contact_inconsistent", "Tên người nhận tiền khớp tên trang", source="Thông tin bạn cung cấp", tier="user")
        else:
            rk.unknown("contact_inconsistent", "Chưa có website chính thức / tên người nhận tiền để đối chiếu.")
    observed = {"Nền tảng": platform or "Không xác định", "Đường dẫn đã chuẩn hóa": v}
    if page_name:
        observed["Tên trang (người dùng cung cấp)"] = page_name
    if beneficiary:
        observed["Tên người nhận tiền"] = beneficiary
    if official_host:
        observed["Website chính thức để đối chiếu"] = official_host
    observed["Nội dung đã phân tích"] = (f"{len(content.split())} từ, nguồn: " + ", ".join(sources)) if content.strip() else "Không có (chỉ phân tích đường dẫn)"
    observed["Đọc trang công khai"] = "Đọc được" if pub.get("ok") else ("Không vào trang – " if pub.get("skipped") else "Không đọc được – ") + str(pub.get("reason"))
    if pub.get("meta", {}).get("og:title"):
        observed["Tên trang (thẻ công khai)"] = pub["meta"]["og:title"]
    safe.append("Trang mới tạo, ít bài hay ít tương tác chỉ làm GIẢM điểm tin cậy, không tự nó chứng minh trang lừa đảo.")
    limits = ["Facebook, TikTok, Zalo không có API công khai cho người ngoài để xác minh chủ sở hữu Trang; hệ thống không đoán phần không đọc được.",
              "Với Facebook, hệ thống không vào đọc trang (Facebook chặn khi chưa đăng nhập): chỉ phân tích đường dẫn, tên trang, nội dung bạn dán, ảnh chụp trang và thông tin bạn bấm chọn."]
    if not content.strip():
        limits.append("Chưa có nội dung bài đăng / tin nhắn: hãy dán thêm hoặc tải ảnh chụp trang để đánh giá đầy đủ hơn.")
    if platform:
        valid = ("verified" if pub.get("ok") else "unverified",
                 f"Đường dẫn thuộc {platform}" + (" và trang đọc được công khai." if pub.get("ok") else " (không vào trang để xác nhận còn tồn tại)." if pub.get("skipped") else " (chưa đọc được trang để xác nhận còn tồn tại)."))
    elif "." in host:
        valid = ("suspicious", f"Đường dẫn không thuộc mạng xã hội chính thức ({host}).")
    else:
        valid = ("unknown", "Chưa có đường dẫn trang hợp lệ.")
    ownership = ("unknown", "Không có API công khai để xác minh ai quản lý Trang. Tự kiểm tra: mục “Tính minh bạch của Trang” và đối chiếu từ website chính thức của tổ chức.")
    if official_host and rk.s_of("contact_inconsistent") == 0:
        ownership = ("unverified", f"Trang có link về {official_host}; hãy kiểm tra ngược: website chính thức có dẫn tới đúng Trang này không.")
    elif official_host and rk.s_of("contact_inconsistent"):
        ownership = ("suspicious", f"Trang dẫn tới website khác với {official_host}.")
    transparency = ["Mở Trang trên Facebook → mục “Giới thiệu” → “Tính minh bạch của Trang” (Page transparency).",
                    "Xem NGÀY TẠO TRANG và LỊCH SỬ ĐỔI TÊN: trang mang tên ngân hàng nhưng từng là trang bán hàng / đổi tên nhiều lần là dấu hiệu xấu.",
                    "Xem QUỐC GIA của người quản lý Trang và mục “Quảng cáo trang đang chạy” (Thư viện quảng cáo).",
                    "Tự vào website chính thức của tổ chức (gõ địa chỉ, không bấm link) → tìm biểu tượng Facebook ở cuối trang → so đúng đường dẫn Trang.",
                    "Lưu ý: tích xanh, số người theo dõi lớn KHÔNG chứng minh chính chủ (tài khoản có thể bị chiếm và đổi tên)."]
    advice = ["Tự mở ứng dụng hoặc website chính thức của tổ chức (tìm độc lập, không dùng link do trang cung cấp) để đối chiếu.",
              "Không cung cấp OTP, mật khẩu, mã khôi phục; không chuyển tiền trước khi xác minh.",
              "Nếu đã chuyển tiền: gọi ngay tổng đài ngân hàng (số in sau thẻ) và lưu bằng chứng để trình báo công an."]
    return _finish("social_check", rk, safe, db_res,
                   {"info": observed, "points": points, "breakdown": breakdown, "scenarios": scen, "transparency_guide": transparency,
                    "topic_profile": profile, "intent": it, "trust": trust, "public_read": bool(pub.get("ok")), "report_history": history},
                   valid, ownership, limits, advice=advice, other_signals=signals)


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "yandex.com", "mail.ru"}
ORG_WORDS = re.compile(r"vietcombank|vietinbank|bidv|agribank|techcombank|mb ?bank|acb|vpbank|sacombank|tpbank|ngan hang|cong an|cuc thue|bao hiem xa hoi|evn|shopee|lazada|tiki|momo|zalopay|vneid|bo cong an")
AUTH_SRC = "Header Authentication-Results do máy chủ nhận thư ghi"


def _official_domain(d: str) -> bool:
    return bool(d) and (any(d == L or d.endswith("." + L) for L in LEGIT_DOMAINS) or d.endswith("gov.vn"))


def _link_risk(rk: Risk, crit: str, urls: list[str], html_links=None):
    """Kiểm tra link: danh tiếng bên ngoài + tên miền + cấu trúc URL."""
    checked_any = False
    hosts = {u: (u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower() for u in urls[:5]}
    pre = net.parallel({**{("rep", u): (lambda u=u: reputation.check(u)) for u in hosts},
                        **{("ds", u): (lambda h=h: domain_signals(h)) for u, h in hosts.items()}}, budget=6)
    for u in urls[:5]:
        reps = pre.get(("rep", u)) or []
        for r in reps:
            if r.get("listed"):
                rk.hit(crit, 4, f"Link bị {r['source']} cảnh báo: {r['result']}.", u[:100], source=r["source"], tier="expert", updated_at=r.get("updated_at"))
                rk.emergency("Có đường link nằm trong danh sách phishing/mã độc")
            elif r.get("ok"):
                checked_any = True
        ds, dsig, _ = pre.get(("ds", u)) or (0.0, [], [])
        for x in dsig:
            rk.hit(crit, 3 if ds >= 0.6 else 2, x["message"], u[:100], source="RDAP / so khớp tên miền", tier="technical")
        reasons, _s = explain_url(u)
        for r in reasons[:2]:
            rk.hit(crit, 2, r, u[:100], source="Phân tích cấu trúc URL")
        if not dsig and not reasons:
            checked_any = True
    for href, label in (html_links or [])[:20]:
        shown = re.search(r"([\w-]+\.)+[a-z]{2,}", re.sub(r"<[^>]+>", "", label).lower())
        hh = href.split("//")[-1].split("/")[0].lower()
        if shown and href.startswith("http") and webcheck.registrable(shown.group(0)) != webcheck.registrable(hh):
            rk.hit(crit, 3, f"Chữ hiển thị là “{shown.group(0)}” nhưng link thật dẫn tới “{hh}”.", href[:100], source="Phân tích HTML của thư", tier="technical")
    if rk.s_of(crit) is None:
        if urls and checked_any:
            rk.checked(crit, "Link không có dấu hiệu đáng ngờ theo các nguồn đã tra", source="Phân tích link")
        elif not urls:
            rk.checked(crit, "Không có link", source="Phân tích nội dung")


def check_email(sender: str, subject: str = "", body: str = "", raw: bytes | None = None):
    rk = Risk("email")
    safe, other = [], []
    parsed = None
    auth_info: dict = {}
    if raw:
        try:
            parsed = emailauth.parse(raw)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"Không đọc được nội dung thư: {type(e).__name__}") from e
        sender = sender or (f"{parsed['from_name']} <{parsed['from']}>" if parsed["from"] else "")
        subject = subject or parsed["subject"]
        body = body or parsed["body"]
    sender = (sender or "").strip()
    m = re.search(r"[\w.+-]+@([\w-]+\.)+[\w-]+", sender)
    addr = m.group(0).lower() if m else ""
    domain = addr.split("@")[1] if addr else ""
    display = sender.split("<")[0].strip(' "') if "<" in sender else ""
    db_res = reports.lookup("email", addr) if addr else None
    history = []
    if db_res:
        for e in db_res["verified"]:
            rk.hit("domain_spoof", 4, f"Địa chỉ email có trong danh sách cảnh báo: {e['category']}.", e.get("note", ""), source=SAMPLE_DB, tier="sample_db")
        if db_res["community"]["count"]:
            n = db_res["community"]["count"]
            rk.hit("sender_inconsistent", 2 if n >= 3 else 1, f"Có {n} phản ánh cộng đồng (chưa xác minh) về địa chỉ này.", "", source=COMMUNITY, tier="community")
        history = [{"time": r.get("created_at"), "category": r.get("category"), "content": (r.get("description") or "")[:300],
                    "evidence": "Người dùng tự báo cáo – chưa được kiểm duyệt"} for r in db_res["community"]["recent"]]
    # Các tra cứu mạng của thư (DNS, RDAP) chạy song song ngay từ đầu; kết quả được lưu đệm để các bước sau dùng lại
    warm = {}
    if domain:
        warm = {"ds": lambda: domain_signals(domain), "pol": lambda: emailauth.dns_policy(domain), "mx": lambda: emailauth.dns_has_mail(domain)}
    for u in extract_urls(f"{subject}\n{body}")[:5]:
        h = (u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower()
        warm[("ds", u)] = lambda h=h: domain_signals(h)
        warm[("rep", u)] = lambda u=u: reputation.check(u)
    net.parallel(warm, budget=6)
    text_all = normalize_text(f"{sender} {subject} {body[:600]}")
    claims = ORG_WORDS.search(text_all)
    official = _official_domain(domain)
    # 1) Giả mạo tên miền tổ chức
    if domain:
        ds, dsig, _ = domain_signals(domain)
        for x in dsig:
            rk.hit("domain_spoof", 3 if ds >= 0.6 else 2, x["message"], domain, source="RDAP / so khớp tên miền", tier="technical")
        if claims and domain in FREE_MAIL:
            rk.hit("domain_spoof", 3, f"Email tự xưng là tổ chức ({claims.group(0)}) nhưng gửi từ hộp thư miễn phí {domain}. Tổ chức thật dùng tên miền riêng.", addr)
        elif claims and not official and not dsig:
            rk.hit("domain_spoof", 2, f"Email nhắc tới “{claims.group(0)}” nhưng gửi từ tên miền {domain} không nằm trong danh sách tên miền chính thức đã biết.", addr)
        if rk.s_of("domain_spoof") is None:
            rk.checked("domain_spoof", "Tên miền gửi không nhái tổ chức đã biết", source="So khớp danh sách tên miền chính thức")
    else:
        rk.unknown("domain_spoof", "Không xác định được địa chỉ người gửi.")
        if sender:
            other.append({"message": "Không xác định được địa chỉ email người gửi.", "evidence": sender[:60]})
    # 2) Xác thực SPF / DKIM / DMARC
    if parsed and (parsed["auth"] or parsed["received_count"]):
        a = parsed["auth"]
        auth_info = {"SPF (máy chủ nhận ghi)": a.get("spf", "không có"), "DKIM (máy chủ nhận ghi)": a.get("dkim", "không có"),
                     "DMARC (máy chủ nhận ghi)": a.get("dmarc", "không có")}
        bad = {k: v for k, v in a.items() if k in ("spf", "dkim", "dmarc") and v in ("fail", "permerror")}
        weak = {k: v for k, v in a.items() if k in ("spf", "dkim", "dmarc") and v in ("softfail", "neutral", "none", "temperror")}
        if a.get("dmarc") == "fail" and (official or claims):
            rk.hit("domain_spoof", 4, f"Thư ghi người gửi là {domain} nhưng DMARC thất bại – tên miền của tổ chức bị GIẢ MẠO ở ô Người gửi.", addr,
                   source=AUTH_SRC, tier="technical", signal=False)
        if a.get("dmarc") == "fail":
            rk.hit("auth_fail", 4, "DMARC THẤT BẠI: thư không chứng minh được là gửi từ tên miền ghi ở ô Người gửi – dấu hiệu giả mạo người gửi.",
                   (parsed["auth_raw"][0] if parsed["auth_raw"] else "")[:160], source=AUTH_SRC, tier="technical")
        elif bad:
            rk.hit("auth_fail", 3, "Xác thực thất bại: " + ", ".join(f"{k.upper()}={v}" for k, v in bad.items()) + ".",
                   (parsed["auth_raw"][0] if parsed["auth_raw"] else "")[:160], source=AUTH_SRC, tier="technical")
        elif weak:
            rk.hit("auth_fail", 2, "Xác thực không đầy đủ: " + ", ".join(f"{k.upper()}={v}" for k, v in weak.items()) + ".", "", source=AUTH_SRC, tier="technical")
        elif a.get("dmarc") == "pass" or (a.get("spf") == "pass" and a.get("dkim") == "pass"):
            rk.checked("auth_fail", "SPF/DKIM/DMARC đạt", source=AUTH_SRC)
            safe.append("Thư vượt qua kiểm tra xác thực (" + ", ".join(f"{k.upper()}={v}" for k, v in a.items() if k in ("spf", "dkim", "dmarc")) + ").")
        elif not a:
            rk.unknown("auth_fail", "Header không có kết quả Authentication-Results (thư chưa qua máy chủ nhận hoặc bị cắt bớt).")
        else:
            rk.hit("auth_fail", 1, "Thiếu một phần kết quả xác thực.", "", source=AUTH_SRC, tier="technical")
        if raw and parsed["has_body"] and parsed["dkim_domains"]:
            res_d, note_d = emailauth.verify_dkim(raw)
            auth_info["DKIM (tự kiểm bằng dkimpy)"] = note_d
            if res_d == "fail" and a.get("dkim") != "pass":
                rk.hit("auth_fail", 3, "Tự kiểm chữ ký DKIM: không khớp.", note_d, source="dkimpy + DNS", tier="technical")
        if domain:
            pol = emailauth.dns_policy(domain)
            auth_info["Bản ghi SPF (DNS)"] = pol["spf"][:120]
            auth_info["Bản ghi DMARC (DNS)"] = pol["dmarc"][:120]
            if pol["dmarc_ok"] and not pol["dmarc_policy"] and official and pol["spf"].lower().startswith("v=spf1"):
                other.append({"message": f"Tên miền {domain} chưa có chính sách DMARC – kẻ gian dễ giả mạo tên miền này hơn.", "evidence": pol["dmarc"][:80]})
    elif domain:
        pol = emailauth.dns_policy(domain)
        auth_info = {"Bản ghi SPF (DNS)": pol["spf"][:120], "Bản ghi DMARC (DNS)": pol["dmarc"][:120]}
        rk.unknown("auth_fail", "Chỉ có địa chỉ người gửi, chưa có header gốc: không kiểm được thư CỤ THỂ này có qua SPF/DKIM/DMARC không. Hãy dán header gốc hoặc tải file .eml.")
    else:
        rk.unknown("auth_fail", "Chưa có header gốc.")
    # 3) Người gửi nhất quán
    if parsed:
        incons = []
        rdoms = {emailauth._domain(x) for x in parsed["reply_to"] if x}
        if rdoms and any(not emailauth.aligned(d, domain) for d in rdoms):
            incons.append(("Địa chỉ trả lời (Reply-To) thuộc tên miền khác người gửi: " + ", ".join(rdoms), 3))
        if parsed["mailfrom_domain"] and domain and not emailauth.aligned(parsed["mailfrom_domain"], domain):
            incons.append((f"Địa chỉ gửi thật (Return-Path/mail from: {parsed['mailfrom_domain']}) khác tên miền hiển thị ({domain}).", 2))
        if display and re.search(r"@|\.(com|vn|net)", display) and domain not in display.lower():
            incons.append((f"Tên hiển thị “{display}” chứa địa chỉ / tên miền khác địa chỉ thật.", 3))
        for msg, s in incons:
            rk.hit("sender_inconsistent", s, msg, "", source="Phân tích header thư", tier="technical")
        if not incons and rk.s_of("sender_inconsistent") is None:
            rk.checked("sender_inconsistent", "From / Reply-To / Return-Path nhất quán", source="Phân tích header thư")
    elif display and domain and re.search(r"@|\.(com|vn|net)", display) and domain not in display.lower():
        rk.hit("sender_inconsistent", 3, f"Tên hiển thị “{display}” chứa địa chỉ / tên miền khác địa chỉ thật.", sender[:80])
    else:
        rk.unknown("sender_inconsistent", "Cần header gốc (Reply-To, Return-Path) để đối chiếu.")
    # 4) Link + nội dung
    text = f"{subject}\n{body}".strip()
    urls = list(dict.fromkeys(extract_urls(text) + [h for h, _ in (parsed["html_links"] if parsed else []) if h.startswith("http")]))
    if text or urls:
        _link_risk(rk, "malicious_link", urls, parsed["html_links"] if parsed else None)
        _content_criteria(rk, text, None, None, "credential_request", "pressure", "Phân tích nội dung thư")
    else:
        for c in ("malicious_link", "credential_request", "pressure"):
            rk.unknown(c, "Chưa có nội dung thư.")
    valid_note = ""
    if domain:
        mx, note = emailauth.dns_has_mail(domain)
        valid_note = f"Tên miền {domain}: {note}."
        valid = ("verified", "Đúng định dạng; " + valid_note) if mx else (("suspicious", valid_note) if mx is False else ("unverified", "Đúng định dạng; " + valid_note))
    else:
        valid = ("unknown", "Không có địa chỉ email hợp lệ.")
    a = parsed["auth"] if parsed else {}
    if a.get("dmarc") == "pass" and official:
        ownership = ("verified", f"DMARC đạt: thư thật sự gửi từ {domain}, là tên miền chính thức đã biết.")
    elif a.get("dmarc") == "pass":
        ownership = ("unverified", f"DMARC đạt: thư thật sự gửi từ {domain}. Nhưng {domain} có phải của tổ chức được nhắc tới không thì cần đối chiếu website chính thức.")
    elif a.get("dmarc") == "fail" or a.get("spf") == "fail":
        ownership = ("suspicious", "Xác thực thất bại: không chứng minh được thư gửi từ tên miền hiển thị.")
    elif parsed and a:
        ownership = ("unverified", "Xác thực chưa đầy đủ để khẳng định người gửi.")
    else:
        ownership = ("unknown", "Chưa có header gốc nên không xác minh được thư có thật sự gửi từ địa chỉ này. Địa chỉ người gửi có thể bị giả mạo.")
    info = {"Người gửi": addr or sender, "Tên miền": domain}
    if parsed:
        info.update({"Tiêu đề": subject[:120], "Số chặng máy chủ (Received)": parsed["received_count"]})
    info.update(auth_info)
    limits = ["Kết quả SPF/DKIM/DMARC lấy từ header do máy chủ nhận ghi; nếu chỉ dán địa chỉ người gửi thì không kiểm được thư cụ thể.",
              "DMARC đạt chỉ chứng minh thư gửi từ đúng tên miền đó – tên miền nhái (vd vietcombank-hotro.com) vẫn có thể đạt DMARC.",
              "Không dán mật khẩu, mã OTP hay nội dung nhạy cảm của bạn vào đây."]
    msg = analyze_message(text) if text else None
    extra = {"info": info, "urls": msg["urls"] if msg else [], "keywords": msg["keywords"] if msg else [], "report_history": history,
             "email_auth": auth_info}
    return _finish("email_check", rk, safe, db_res, extra, valid, ownership, limits, other_signals=other)


# ---------------------------------------------------------------------------
# Website: danh tiếng, tuổi tên miền, SSL, chuyển hướng, nội dung trang
# ---------------------------------------------------------------------------
def check_website(url: str):
    host = (re.sub(r"^https?://", "", url.strip(), flags=re.I).split("/")[0].split("@")[-1].split(":")[0]).lower()
    full = url if url.startswith("http") else "https://" + url
    rk = Risk("website")
    db_res = reports.lookup("domain", host)
    history = []
    for e in db_res["verified"]:
        rk.hit("phishing_feed", 4, f"Tên miền có trong danh sách cảnh báo: {e['category']}.", e.get("note", ""), source=SAMPLE_DB, tier="sample_db")
        rk.emergency("Tên miền có trong danh sách cảnh báo phishing (bản demo: dữ liệu mẫu)")
    n = db_res["community"]["count"]
    if n:
        rk.hit("phishing_feed", 2 if n >= 3 else 1, f"Có {n} phản ánh cộng đồng (chưa xác minh) về tên miền này.", "", source=COMMUNITY, tier="community")
        history = [{"time": r.get("created_at"), "category": r.get("category"), "content": (r.get("description") or "")[:300],
                    "evidence": "Người dùng tự báo cáo – chưa được kiểm duyệt"} for r in db_res["community"]["recent"]]
    par = net.parallel({"rep": lambda: reputation.check(full), "web": lambda: webcheck.evaluate(url)}, budget=9)
    reps = par["rep"] or [{"source": "Danh tiếng URL", "ok": False, "result": "Quá thời gian chờ"}]
    for r in reps:
        if r.get("listed"):
            rk.hit("phishing_feed", 4, f"{r['source']}: {r['result']}.", full[:100], source=r["source"], tier="expert", updated_at=r.get("updated_at"))
            rk.emergency(f"Website nằm trong danh sách phishing/mã độc của {r['source']}")
    ok_srcs = [r["source"] for r in reps if r.get("ok")]
    feed_listed = webfeeds.phishing_listed(host)
    if feed_listed:
        rk.hit("phishing_feed", 4, "Tên miền có trong danh sách website phishing đang hoạt động (dữ liệu cộng đồng an ninh mạng).", host,
               source=webfeeds.PHISH_SOURCE, tier="expert")
        rk.emergency("Website nằm trong danh sách phishing của Phishing.Database")
    if webfeeds.available()["phish"]:
        ok_srcs.append("Phishing.Database (ngoại tuyến)")
    is_popular = webfeeds.popular(host)
    if rk.s_of("phishing_feed") is None:
        if ok_srcs:
            rk.checked("phishing_feed", "Không có trong danh sách cảnh báo", source=", ".join(ok_srcs), tier="expert")
        else:
            rk.unknown("phishing_feed", "Chưa tra được nguồn danh tiếng bên ngoài (" + "; ".join(f"{r['source']}: {r['result']}" for r in reps) + ").")
    s, sig, sf, info = par["web"] or (0.0, [], [], {"Tên miền": host, "Nội dung trang": "Không đọc được: quá thời gian chờ"})
    official = info.pop("_official", False)
    feats = info.pop("_features", None) or {"domain": webcheck.registrable(host), "official_domain_match": official}
    content_read = info.pop("_content_read", False)
    age_ok = info.pop("_age_ok", False)
    for x in sig:
        rk.hit(x.get("crit", "content_conflict"), x.get("s", 2), x["message"], x.get("evidence", ""), source=x.get("src", "Truy cập trang"),
               tier="technical" if x.get("crit") in ("suspicious_domain",) else "ai")
        if x.get("emergency"):
            rk.emergency("Trang yêu cầu nhập OTP / mật khẩu / thông tin thẻ trên tên miền không chính thức")
    reasons, url_safe = explain_url(full)
    for r in reasons:
        rk.hit("suspicious_domain", 2, r, host, source="Phân tích cấu trúc URL")
    brand_sim, brand_ref = 0.0, ""
    for legit in LEGIT_DOMAINS:
        name, dn = legit.split(".")[0], webcheck.registrable(host).split(".")[0]
        r_ = SequenceMatcher(None, dn, name).ratio() if len(name) >= 4 else 0.0
        if dn == name or (name in dn and len(name) >= 5):
            r_ = max(r_, 0.9 if dn != name else 1.0)
        if r_ > brand_sim:
            brand_sim, brand_ref = r_, legit
    for legit in LEGIT_DOMAINS:
        name, dn = legit.split(".")[0], webcheck.registrable(host).split(".")[0]
        if dn != name and len(name) >= 5 and SequenceMatcher(None, dn, name).ratio() >= 0.8:
            rk.hit("suspicious_domain", 3, f"Tên miền “{host}” nhái tên miền chính thức “{legit}”.", host, source="So khớp danh sách tên miền chính thức", tier="technical")
            rk.hit("brand_impersonation", 3, f"Tên miền mượn thương hiệu “{name}”.", host, source="So khớp danh sách tên miền chính thức", tier="technical", signal=False)
            break
    if rk.s_of("suspicious_domain") is None:
        rk.checked("suspicious_domain", "Tên miền không có dấu hiệu giả mạo" + ("" if age_ok else " (chưa tra được tuổi tên miền)"), source="RDAP / so khớp tên miền")
    if content_read:
        for c in ("brand_impersonation", "sensitive_collection", "content_conflict"):
            if rk.s_of(c) is None:
                rk.checked(c, "Không thấy dấu hiệu trong nội dung trang", source="Nội dung trang (đọc trực tiếp)", tier="technical")
    else:
        if rk.s_of("brand_impersonation") is None:
            rk.unknown("brand_impersonation", "Không đọc được nội dung trang.")
        for c in ("sensitive_collection", "content_conflict"):
            if rk.s_of(c) is None:
                rk.unknown(c, "Không đọc được nội dung trang.")
    for r in reps:
        info[f"Danh tiếng – {r['source']}"] = r["result"]
    valid = ("verified", "Tên miền tồn tại và trang phản hồi.") if content_read or age_ok else ("unverified", "Chưa xác nhận được tên miền đang hoạt động (không đọc được trang / không tra được RDAP).")
    if official:
        ownership = ("verified", f"{webcheck.registrable(host)} nằm trong danh sách tên miền chính thức đã biết.")
    else:
        ownership = ("unknown", "Không xác định được tổ chức sở hữu (chứng chỉ SSL chỉ xác thực tên miền, dữ liệu chủ thể WHOIS thường bị ẩn). Đối chiếu địa chỉ trên ứng dụng / giấy tờ chính thức.")
    safety_ok = "Tên miền chính thức đã biết và không có trong danh sách cảnh báo đã tra." if official and ok_srcs else None
    limits = ["Google Safe Browsing chỉ chạy khi cấu hình khóa API; OpenPhish là danh sách cộng đồng, có độ trễ.",
              "Website mới tạo có thể chưa kịp vào danh sách cảnh báo nào – không có trong danh sách KHÔNG có nghĩa là an toàn.",
              "Danh sách cảnh báo nội bộ trong bản demo là dữ liệu mẫu."]
    if is_popular and not feed_listed:
        sf = sf + ["Tên miền thuộc nhóm 50.000 website được truy cập nhiều nhất (Chrome UX Report) – bằng chứng phụ, không bảo đảm an toàn."]
        info["Mức độ phổ biến"] = "Thuộc top 50.000 website (Chrome UX Report)"
    elif webfeeds.available()["popular"]:
        info["Mức độ phổ biến"] = "Không thuộc top 50.000 website phổ biến (không có nghĩa là lừa đảo)"
    # PQ 16/12: website "Đáng nghi" vẫn phải cộng điểm – có dấu hiệu mức 2 trở lên thì điểm không thấp hơn mức Trung bình (25)
    sus = [c for c, row in rk.rows.items() if (row.get("s") or 0) >= 2 and c != "phishing_feed"]
    if sus and not official:
        rk.floor(25, "website có dấu hiệu đáng nghi (" + ", ".join(rk.rows[c].get("label", c) for c in sus[:3]) + ")")
    out = _finish("website_check", rk, sf + url_safe, db_res, {"info": info, "report_history": history, "reputation": reps},
                  valid, ownership, limits, safety_verified=safety_ok)
    listed_by = [r["source"] for r in reps if r.get("listed")] + (["Phishing.Database (ngoại tuyến)"] if feed_listed else []) + \
        (["Danh sách cảnh báo nội bộ (dữ liệu mẫu)"] if db_res["verified"] else [])
    out["web_label"] = web_label(out, official=official, listed=bool(listed_by), popular=is_popular, sources=ok_srcs, listed_by=listed_by)
    feats.update({"url": full, "brand_similarity": round(brand_sim, 2), "brand_reference": brand_ref if brand_sim >= 0.6 else "",
                  "popular_top50k": is_popular, "in_phishing_feed": bool(feed_listed),
                  "label": out["web_label"]["code"], "evidence_source": out["web_label"]["evidence_source"]})
    out["dataset_row"] = feats
    return out


WEB_LABELS = {
    0: ("legitimate", "Hợp pháp", "Tên miền chính thức đã được xác minh và không nằm trong danh sách cảnh báo nào."),
    1: ("suspicious", "Đáng nghi", "Có dấu hiệu bất thường nhưng chưa đủ bằng chứng kết luận lừa đảo – cần kiểm tra thêm trước khi nhập thông tin hay chuyển tiền."),
    2: ("phishing", "Lừa đảo (đã có trong danh sách cảnh báo)", "Website nằm trong danh sách phishing / cảnh báo đã được xác minh. Không nhập bất kỳ thông tin nào."),
    -1: ("insufficient", "Chưa đủ bằng chứng", "Không thấy dấu hiệu bất thường, nhưng cũng chưa có bằng chứng xác minh đây là website chính thức. Không có trong danh sách cảnh báo KHÔNG có nghĩa là an toàn."),
}


def web_label(res: dict, official: bool, listed: bool, popular: bool, sources: list[str], listed_by: list[str] | None = None) -> dict:
    """Nhãn 3 lớp theo đặc tả bộ dữ liệu website (0 hợp pháp / 1 đáng nghi / 2 lừa đảo) + trạng thái chưa đủ bằng chứng.
    - 2 chỉ khi có trong danh sách cảnh báo đã xác minh (không suy đoán).
    - 0 chỉ khi là tên miền chính thức đã biết và không bị liệt kê (HTTPS hay phổ biến KHÔNG đủ để kết luận hợp pháp).
    - 1 khi điểm rủi ro ≥ 25 hoặc có dấu hiệu mức 2 trở lên."""
    score = res["risk"]["score"]
    strong = any((row.get("s") or 0) >= 2 for row in res["risk"]["rows"])
    if listed:
        code, ev = 2, "Có trong danh sách cảnh báo: " + (", ".join(listed_by or []) or "đã xác minh")
    elif official and score < 25:
        code, ev = 0, "Danh sách tên miền chính thức đã biết (ngân hàng, cơ quan nhà nước, TMĐT)"
    elif score >= 25 or strong:
        code, ev = 1, "Phân tích kỹ thuật: tên miền, SSL, chuyển hướng, nội dung trang, cấu trúc URL"
    else:
        code, ev = -1, "Không có trong danh sách cảnh báo đã tra (" + (", ".join(sources) or "không tra được nguồn nào") + ")" + ("; tên miền phổ biến" if popular else "")
    k, name, text = WEB_LABELS[code]
    return {"code": code, "key": k, "label": name, "text": text, "evidence_source": ev}
