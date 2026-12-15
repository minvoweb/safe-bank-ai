"""
Các công cụ tra cứu nhanh: số điện thoại, số tài khoản, mã QR thanh toán (VietQR), tài khoản mạng xã hội, email,
tên miền. Mỗi công cụ kết hợp 3 lớp:
  1. Database: tra cứu dữ liệu lừa đảo đã ghi nhận (reports.lookup)
  2. AI Detection: phân tích dấu hiệu bất thường (luật + mô hình NLP/URL đã có)
  3. Community Report: số báo cáo từ cộng đồng người dùng
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from difflib import SequenceMatcher

from . import intent, reports, webcheck
from .analyzers import analyze_message, level_of, scenario_floor
from .data_gen import LEGIT_DOMAINS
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
    add, signals, safe = reports.db_signals(db_res, "Số điện thoại")
    s = add
    info = phone_info(phone)
    kind = info.pop("kind")
    wangiri = info.pop("wangiri", False)
    ctx_codes = {h["code"] for h in match_text_rules(context)} if context else set()
    asks = ctx_codes & {"otp", "credentials", "transfer", "fee_first", "remote_app", "pay_to_receive"}
    claims_org = ctx_codes & {"impersonate_bank", "authority", "org_impersonation"}
    if kind == "international":
        s = max(s, 0.5 if wangiri else 0.4)
        signals.append({"message": "Số gọi từ NƯỚC NGOÀI (bắt đầu bằng + hoặc 00 với mã nước khác 84)."
                        + (" Mã nước này nằm trong danh sách từng bị cảnh báo gọi nháy máy: gọi lại có thể bị tính cước rất cao." if wangiri else
                           " Ngân hàng, cơ quan nhà nước Việt Nam không gọi cho bạn từ số nước ngoài."), "evidence": info.get("Mã nước", "")})
    elif kind == "invalid":
        s = max(s, 0.45)
        signals.append({"message": f"{info['Loại số']}. Có thể là số ảo hoặc số bị giả mạo hiển thị (spoofing).", "evidence": p})
    elif kind == "official":
        safe.append(f"Đây là số {info['Thuộc về']} (theo danh sách công khai). Lưu ý: kẻ gian có thể giả mạo hiển thị số tổng đài; "
                    "nếu cuộc gọi đòi OTP, mật khẩu hay chuyển tiền thì vẫn là lừa đảo – hãy cúp máy và tự gọi lại số này.")
        if asks:
            s = max(s, 0.6)
            signals.append({"message": "Cuộc gọi hiện số tổng đài nhưng lại đòi OTP / chuyển tiền / cài ứng dụng – dấu hiệu giả mạo hiển thị số.", "evidence": context[:120]})
    elif kind == "hotline":
        safe.append("Đầu số tổng đài doanh nghiệp, nhưng chưa có trong danh sách tổng đài đã biết – đối chiếu với số in sau thẻ / trên website chính thức.")
    elif kind == "mobile":
        if claims_org:
            s = max(s, 0.6)
            signals.append({"message": "Người gọi xưng là ngân hàng / công an / cơ quan nhưng dùng số di động. Các tổ chức này liên hệ qua tổng đài chính thức và không yêu cầu chuyển tiền, OTP qua điện thoại.",
                            "evidence": p})
        if asks:
            s = max(s, 0.55)
            signals.append({"message": "Nội dung cuộc gọi/tin nhắn từ số này có yêu cầu chuyển tiền, OTP hoặc cài ứng dụng.", "evidence": context[:120]})
    if context:
        fl, sc = scenario_floor(ctx_codes)
        if sc:
            s = max(s, fl)
            signals.append({"message": "Nội dung bạn kể khớp kịch bản: " + "; ".join(sc[:2]), "evidence": context[:120]})
    info["Đăng ký chính chủ"] = "Không tra được với số của người khác (xem hướng dẫn bên dưới)"
    info["Uy tín nhà mạng"] = ("Mọi nhà mạng trong danh sách đều được Nhà nước cấp phép; nhà mạng không quyết định số đó có lừa đảo hay không"
                               if kind == "mobile" else "Không áp dụng")
    if not signals:
        s = max(s, 0.05)
    return _result("phone_check", s, signals, safe, db_res, {"info": info, "self_check": SELF_CHECK})


# ---------------------------------------------------------------------------
# Số tài khoản + tên người nhận
# ---------------------------------------------------------------------------
AUTHORITY_RE = re.compile(r"cong an|vien kiem sat|toa an|co quan dieu tra|cuc thue|bao hiem xa hoi|ngan hang|kho bac|chinh phu|bo ")


def name_similarity(a: str, b: str) -> float:
    na = " ".join(re.findall(r"[a-z]+", normalize_text(a)))
    nb = " ".join(re.findall(r"[a-z]+", normalize_text(b)))
    return SequenceMatcher(None, na, nb).ratio() if na and nb else 0.0


def check_account(account: str, bank: str = "", expected_name: str = "", shown_name: str = ""):
    db_res = reports.lookup("bank_account", account)
    acc = db_res["value"]
    add, signals, safe = reports.db_signals(db_res, "Số tài khoản")
    s = add
    if not 6 <= len(acc) <= 19:
        s = max(s, 0.3)
        signals.append({"message": "Số tài khoản không đúng độ dài thông thường (6–19 chữ số).", "evidence": acc})
    if expected_name and shown_name:
        sim = name_similarity(expected_name, shown_name)
        if sim < 0.75:
            s = max(s, 0.75)
            signals.append({"message": f"Tên chủ tài khoản hiển thị trong app ngân hàng (“{shown_name}”) KHÔNG KHỚP với người/đơn vị bạn định chuyển (“{expected_name}”).",
                            "evidence": f"độ giống {sim*100:.0f}%"})
        else:
            safe.append("Tên chủ tài khoản khớp với người bạn định chuyển tiền.")
    target = normalize_text(expected_name or "")
    if AUTHORITY_RE.search(target) and shown_name and not AUTHORITY_RE.search(normalize_text(shown_name)):
        s = max(s, 0.85)
        signals.append({"message": "Bạn được yêu cầu chuyển tiền cho cơ quan nhà nước / ngân hàng nhưng tài khoản nhận đứng tên CÁ NHÂN. Cơ quan chức năng không bao giờ yêu cầu chuyển tiền vào tài khoản cá nhân.",
                        "evidence": shown_name})
    if not shown_name:
        safe.append("Mẹo: nhập số tài khoản vào app ngân hàng (chưa bấm chuyển) để xem tên chủ tài khoản thật, rồi điền vào ô “Tên hiển thị trong app” để đối chiếu.")
    return _result("account_check", s if signals else 0.05, signals, safe, db_res, {"info": {"Ngân hàng": bank} if bank else {}})


# ---------------------------------------------------------------------------
# Tên miền: tra cứu + tuổi tên miền (RDAP)
# ---------------------------------------------------------------------------
_rdap_cache: dict[str, tuple[float, int | None]] = {}


def domain_age_days(domain: str) -> int | None:
    """Tuổi tên miền qua RDAP (chuẩn thay thế WHOIS). Trả None nếu không tra được (mất mạng, .vn chưa hỗ trợ...)."""
    now = time.time()
    if domain in _rdap_cache and now - _rdap_cache[domain][0] < 86400:
        return _rdap_cache[domain][1]
    age = None
    try:
        req = urllib.request.Request(f"https://rdap.org/domain/{domain}", headers={"Accept": "application/rdap+json",
                                                                                 "User-Agent": "safe-bank-ai/1.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read())
        for ev in data.get("events", []):
            if ev.get("eventAction") == "registration":
                reg = datetime.fromisoformat(ev["eventDate"].replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - reg).days
    except Exception:
        age = None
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


def check_qr(raw: bytes | None = None, text: str = "", expected_name: str = ""):
    payloads = [text.strip()] if text.strip() else decode_qr_image(raw or b"")
    if not payloads:
        raise ValueError("Không tìm thấy mã QR trong ảnh. Hãy chụp rõ, thẳng và đủ sáng.")
    signals, safe, s = [], [], 0.0
    info: dict = {}
    payload = payloads[0]
    if len(payloads) > 1:
        s = max(s, 0.5)
        signals.append({"message": f"Ảnh chứa {len(payloads)} mã QR – cẩn thận mã QR bị dán đè lên mã thật.", "evidence": ""})
    q = parse_vietqr(payload)
    db_res = None
    if q is not None:
        info = {k: v for k, v in q.items() if not k.startswith("_")}
        if q.get("_crc_ok") is False:
            s = max(s, 0.8)
            signals.append({"message": "Mã kiểm tra (CRC) của QR không đúng – nội dung mã có thể đã bị chỉnh sửa / tạo giả.", "evidence": ""})
        elif q.get("_crc_ok"):
            safe.append("Mã QR đúng chuẩn EMVCo/VietQR (mã kiểm tra CRC hợp lệ).")
        acc = q.get("Số tài khoản / thẻ", "")
        if acc:
            db_res = reports.lookup("bank_account", acc)
            add, sg, sf = reports.db_signals(db_res, "Số tài khoản trong mã QR")
            s, signals, safe = max(s, add), signals + sg, safe + sf
        note = q.get("Nội dung chuyển khoản", "")
        if note:
            m = analyze_message(note)
            if m["level_code"] != "low":
                s = max(s, m["score"])
                signals += [{"message": "Nội dung chuyển khoản trong mã: " + x["message"], "evidence": x.get("evidence", "")} for x in m["signals"]]
        name = q.get("Tên người nhận (trong mã)", "")
        if expected_name and name:
            sim = name_similarity(expected_name, name)
            if sim < 0.75:
                s = max(s, 0.75)
                signals.append({"message": f"Tên người nhận trong mã QR (“{name}”) không khớp với người/cửa hàng bạn định trả tiền (“{expected_name}”).",
                                "evidence": f"độ giống {sim*100:.0f}%"})
            else:
                safe.append("Tên người nhận trong mã QR khớp với người bạn định trả tiền.")
        if q.get("_amount", 0) >= 20_000_000:
            s = max(s, 0.35)
            signals.append({"message": f"Mã QR cài sẵn số tiền lớn ({info.get('Số tiền')}). Kiểm tra kỹ trước khi xác nhận.", "evidence": ""})
        advice_extra = ["Sau khi quét, app ngân hàng sẽ hiện TÊN CHỦ TÀI KHOẢN thật – luôn đối chiếu trước khi bấm chuyển.",
                        "Ở cửa hàng: kiểm tra mã QR có bị dán đè lên mã cũ không."]
    elif re.match(r"^(https?://|www\.)", payload, re.I):
        info = {"Loại mã": "Đường link", "Nội dung": payload[:200]}
        m = analyze_message("", payload)
        s = max(s, m["score"], 0.25)
        signals += m["signals"]
        safe += m["safe_signals"]
        signals.append({"message": "Mã QR thanh toán thật (VietQR) không mở trang web. QR dẫn tới đường link cần đặc biệt cẩn thận, KHÔNG nhập mật khẩu/OTP trên trang mở ra.",
                        "evidence": payload[:80]})
        advice_extra = []
    else:
        info = {"Loại mã": "Văn bản", "Nội dung": payload[:200]}
        m = analyze_message(payload)
        s = max(s, m["score"])
        signals += m["signals"]
        advice_extra = []
    lv_res = _result("qr_check", s if signals else 0.05, signals, safe, db_res, {"info": info, "raw": payload[:500]})
    lv_res["advice"] = lv_res["advice"] + advice_extra
    return lv_res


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


def fetch_social_public(v: str) -> dict:
    """Đọc phần CÔNG KHAI của trang (thẻ og:title/description, chữ hiển thị). Facebook/TikTok thường chặn khi chưa đăng nhập:
    khi đó ghi rõ là không đọc được, không đoán."""
    url = "https://" + v if not v.startswith("http") else v
    page = webcheck.fetch(url)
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
    parts = list(dict.fromkeys(meta.values()))
    useful = " ".join(parts)
    wall = bool(LOGIN_WALL.search(normalize_text(text[:3000]))) and len(useful) < 60
    if wall:
        return {"ok": False, "reason": "Trang yêu cầu đăng nhập nên không đọc được nội dung công khai", "meta": meta}
    body = useful + "\n" + text[:8000]
    return {"ok": len(body.strip()) > 40, "text": body.strip(), "meta": meta, "final_url": page.get("final_url"),
            "reason": None if len(body.strip()) > 40 else "Trang gần như không có chữ công khai"}


def check_social(link: str, page_name: str = "", content: str = "", beneficiary: str = "", fetch: bool = True, image_text: str = ""):
    """Kiểm tra Fanpage / tài khoản mạng xã hội theo "Hồ sơ nhận diện Fanpage có dấu hiệu lừa đảo".
    Nguồn nội dung: (1) phần công khai đọc được của trang, (2) nội dung người dùng dán, (3) chữ đọc từ ảnh chụp trang."""
    pub = fetch_social_public(reports.normalize("social", link)) if fetch and link.strip() else {"ok": False, "reason": "không yêu cầu đọc trang"}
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
    add, signals, safe = reports.db_signals(db_res, "Tài khoản mạng xã hội")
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
        for u in extract_urls(content)[:3]:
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
        scen.append(f"{m0['id']} – {m0['title']}")
        floor = max(floor, it["score"])
        signals.append({"message": "Phân tích ý đồ: " + it["reasoning"], "evidence": "; ".join(it["evidence"][:2])})
    if profile and profile["sentences"] >= 4 and profile["money_ratio"] >= 0.4:
        top = ", ".join(t["topic"] for t in sorted(profile["topics"], key=lambda x: -x["count"])[:3])
        signals.append({"message": f"Nội dung trang nói về tiền rất nhiều: {profile['money_sentences']}/{profile['sentences']} câu liên quan tới {top}.",
                        "evidence": profile["topics"][0]["example"] if profile["topics"] else ""})
        groups.setdefault("G2", "nội dung xoay quanh tiền")
    points = sum(GROUP_LABELS[g][1] for g in groups)
    s = max(add, _points_to_score(points), floor)
    if "G3" in groups and "G2" not in groups and points < 25:
        s = max(s, 0.45)  # mạo danh ngân hàng/cơ quan một mình đã cần xác minh
    breakdown = [{"group": GROUP_LABELS[g][0], "points": GROUP_LABELS[g][1], "evidence": ev} for g, ev in groups.items()]
    observed = {"Nền tảng": platform or "Không xác định", "Đường dẫn đã chuẩn hóa": v}
    if page_name:
        observed["Tên trang (người dùng cung cấp)"] = page_name
    if beneficiary:
        observed["Tên người nhận tiền"] = beneficiary
    observed["Nội dung đã phân tích"] = (f"{len(content.split())} từ, nguồn: " + ", ".join(sources)) if content.strip() else "Không có (chỉ phân tích đường dẫn)"
    observed["Đọc trang công khai"] = "Đọc được" if pub.get("ok") else f"Không đọc được – {pub.get('reason')}"
    if pub.get("meta", {}).get("og:title"):
        observed["Tên trang (thẻ công khai)"] = pub["meta"]["og:title"]
    safe.append("Không coi trang mới tạo, ít người theo dõi hay không có tích xanh là bằng chứng lừa đảo (theo hồ sơ nhận diện Fanpage).")
    limits = ["Facebook, TikTok, Zalo thường chặn đọc khi chưa đăng nhập; khi đó hệ thống chỉ phân tích đường dẫn, nội dung bạn dán và ảnh chụp trang, không đoán phần không đọc được.",
              "Điểm là quy tắc sàng lọc thử nghiệm, không phải xác suất trang lừa đảo."]
    if not content.strip():
        limits.append("Chưa có nội dung bài đăng / tin nhắn: hãy dán thêm hoặc tải ảnh chụp trang để đánh giá đầy đủ hơn.")
    advice = ["Tự mở ứng dụng hoặc website chính thức của tổ chức (tìm độc lập, không dùng link do trang cung cấp) để đối chiếu.",
              "Xem mục “Tính minh bạch của Trang” trên Facebook: ngày tạo, lịch sử đổi tên, quốc gia quản trị.",
              "Không cung cấp OTP, mật khẩu, mã khôi phục; không chuyển tiền trước khi xác minh.",
              "Nếu đã chuyển tiền: gọi ngay tổng đài ngân hàng (số in sau thẻ) và lưu bằng chứng để trình báo công an."]
    return _result("social_check", s if signals else 0.05, signals, safe, db_res,
                   {"info": observed, "points": points, "breakdown": breakdown, "scenarios": scen, "limits": limits,
                    "topic_profile": profile, "intent": it, "public_read": bool(pub.get("ok"))},
                   advice=advice if s >= 0.3 else None)


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "yandex.com", "mail.ru"}
ORG_WORDS = re.compile(r"vietcombank|vietinbank|bidv|agribank|techcombank|mb ?bank|acb|vpbank|sacombank|tpbank|ngan hang|cong an|cuc thue|bao hiem xa hoi|evn|shopee|lazada|tiki|momo|zalopay|vneid|bo cong an")


def check_email(sender: str, subject: str = "", body: str = ""):
    sender = (sender or "").strip()
    m = re.search(r"[\w.+-]+@([\w-]+\.)+[\w-]+", sender)
    addr = m.group(0).lower() if m else ""
    domain = addr.split("@")[1] if addr else ""
    db_res = reports.lookup("email", addr) if addr else None
    add, signals, safe = reports.db_signals(db_res, "Địa chỉ email") if db_res else (0.0, [], [])
    s = add
    claims = ORG_WORDS.search(normalize_text(f"{sender} {subject} {body[:400]}"))
    if domain:
        ds, dsig, dsafe = domain_signals(domain)
        s, signals, safe = max(s, ds), signals + dsig, safe + dsafe
        if claims and domain in FREE_MAIL:
            s = max(s, 0.75)
            signals.append({"message": f"Email tự xưng là tổ chức ({claims.group(0)}) nhưng gửi từ hộp thư miễn phí {domain}. Tổ chức thật dùng tên miền riêng.",
                            "evidence": addr})
        official = any(domain == L or domain.endswith("." + L) for L in LEGIT_DOMAINS) or domain.endswith("gov.vn")
        if official:
            safe.append(f"Gửi từ tên miền chính thức {domain} (lưu ý: địa chỉ người gửi vẫn có thể bị giả mạo, hãy kiểm tra link trong thư).")
    elif sender:
        s = max(s, 0.3)
        signals.append({"message": "Không xác định được địa chỉ email người gửi.", "evidence": sender[:60]})
    text = f"{subject}\n{body}".strip()
    msg = analyze_message(text) if text else None
    if msg:
        s = max(s, msg["score"])
        signals += msg["signals"]
        safe += msg["safe_signals"]
    extra = {"info": {"Người gửi": addr or sender, "Tên miền": domain}, "urls": msg["urls"] if msg else [],
             "keywords": msg["keywords"] if msg else []}
    return _result("email_check", s if signals else 0.05, signals, safe, db_res, extra,
                   advice=(msg["advice"] if msg and msg["level_code"] != "low" else None))


# ---------------------------------------------------------------------------
# Website: tuổi tên miền, SSL, chuyển hướng, nội dung trang
# ---------------------------------------------------------------------------
def check_website(url: str):
    host = (re.sub(r"^https?://", "", url.strip(), flags=re.I).split("/")[0].split("@")[-1].split(":")[0]).lower()
    db_res = reports.lookup("domain", host)
    add, signals, safe = reports.db_signals(db_res, "Tên miền")
    s, sig, sf, info = webcheck.evaluate(url)
    reasons, url_safe = explain_url(url if url.startswith("http") else "https://" + url)
    signals = signals + sig + [{"message": r, "evidence": host} for r in reasons]
    safe = safe + sf + url_safe
    s = max(add, s, 0.35 if reasons else 0.0)
    for legit in LEGIT_DOMAINS:
        name, dn = legit.split(".")[0], webcheck.registrable(host).split(".")[0]
        if dn != name and len(name) >= 5 and SequenceMatcher(None, dn, name).ratio() >= 0.8:
            s = max(s, 0.75)
            signals.append({"message": f"Tên miền “{host}” nhái tên miền chính thức “{legit}”.", "evidence": host})
            break
    if not signals:
        s = max(s, 0.1)
    return _result("website_check", s, signals, safe, db_res, {"info": info})
