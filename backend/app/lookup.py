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

from . import reports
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
CARRIERS = [(r"^03[2-9]|^086|^09[678]", "Viettel"), (r"^07[06789]|^089|^09[03]", "MobiFone"),
            (r"^08[1-58]|^09[14]", "VinaPhone"), (r"^05[2689]|^092", "Vietnamobile / Gmobile"),
            (r"^099|^059", "Gmobile"), (r"^087", "iTel"), (r"^055", "Reddi")]


def check_phone(phone: str):
    db_res = reports.lookup("phone", phone)
    p = db_res["value"]
    add, signals, safe = reports.db_signals(db_res, "Số điện thoại")
    s = add
    info = {}
    if p.startswith("+") or p.startswith("00"):
        s = max(s, 0.45)
        signals.append({"message": f"Số gọi từ NƯỚC NGOÀI ({p[:4]}...). Kẻ gian hay dùng số quốc tế giả danh cơ quan, ngân hàng Việt Nam.",
                        "evidence": p})
        info["Loại số"] = "Quốc tế"
    elif re.fullmatch(r"1[89]00\d{4,6}", p):
        info["Loại số"] = "Tổng đài 1900/1800"
        safe.append("Đầu số tổng đài doanh nghiệp. Vẫn nên đối chiếu với số in sau thẻ / trên website chính thức của ngân hàng.")
    elif re.fullmatch(r"0\d{9}", p):
        carrier = next((name for rx, name in CARRIERS if re.match(rx, p)), None)
        if carrier:
            info["Nhà mạng (theo đầu số)"] = carrier
            info["Loại số"] = "Di động cá nhân"
            signals.append({"message": "Đây là số di động cá nhân. Ngân hàng, công an, cơ quan nhà nước không dùng số di động cá nhân để yêu cầu chuyển tiền hay xin OTP.",
                            "evidence": ""}) if s > 0 else None
        elif p.startswith("02"):
            info["Loại số"] = "Cố định"
        else:
            s = max(s, 0.4)
            signals.append({"message": "Đầu số không thuộc nhà mạng Việt Nam hiện hành – có thể là số ảo / số giả mạo hiển thị.", "evidence": p})
    elif re.fullmatch(r"02\d{9}", p):
        info["Loại số"] = "Cố định"
    else:
        s = max(s, 0.4)
        signals.append({"message": "Số điện thoại không đúng định dạng Việt Nam – có thể là số ảo hoặc bị giả mạo hiển thị.", "evidence": p})
    return _result("phone_check", s if signals else 0.05, signals, safe, db_res, {"info": info})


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


def check_social(link: str, page_name: str = "", content: str = "", beneficiary: str = ""):
    """Kiểm tra Fanpage / tài khoản mạng xã hội theo "Hồ sơ nhận diện Fanpage có dấu hiệu lừa đảo".
    Hệ thống KHÔNG truy cập Facebook: chỉ phân tích URL và nội dung người dùng dán vào."""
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
    observed["Nội dung đã phân tích"] = f"{len(content.split())} từ" if content.strip() else "Không có (chỉ phân tích đường dẫn)"
    safe.append("Không coi trang mới tạo, ít người theo dõi hay không có tích xanh là bằng chứng lừa đảo (theo hồ sơ nhận diện Fanpage).")
    limits = ["SAFE BANK AI không truy cập trực tiếp Facebook/Zalo; chỉ phân tích đường dẫn và nội dung bạn cung cấp.",
              "Điểm là quy tắc sàng lọc thử nghiệm, không phải xác suất trang lừa đảo."]
    if not content.strip():
        limits.append("Chưa có nội dung bài đăng / tin nhắn: hãy dán thêm để đánh giá đầy đủ hơn.")
    advice = ["Tự mở ứng dụng hoặc website chính thức của tổ chức (tìm độc lập, không dùng link do trang cung cấp) để đối chiếu.",
              "Xem mục “Tính minh bạch của Trang” trên Facebook: ngày tạo, lịch sử đổi tên, quốc gia quản trị.",
              "Không cung cấp OTP, mật khẩu, mã khôi phục; không chuyển tiền trước khi xác minh.",
              "Nếu đã chuyển tiền: gọi ngay tổng đài ngân hàng (số in sau thẻ) và lưu bằng chứng để trình báo công an."]
    return _result("social_check", s if signals else 0.05, signals, safe, db_res,
                   {"info": observed, "points": points, "breakdown": breakdown, "scenarios": scen, "limits": limits},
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
