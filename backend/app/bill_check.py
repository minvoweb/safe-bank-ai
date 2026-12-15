"""
Kiểm tra ảnh bill chuyển khoản có dấu hiệu bị làm giả / chỉnh sửa / do AI tạo.

Chiêu lừa phổ biến: kẻ gian gửi ảnh "chuyển tiền thành công" giả cho người bán hàng online,
chủ nhà trọ... để nhận hàng mà không trả tiền.

Kết hợp:
1. Pháp y ảnh (dùng chung image_check): siêu dữ liệu AI, phần mềm chỉnh sửa ảnh, ELA, độ nhiễu...
2. Kiểm tra logic nội dung đọc được từ ảnh:
   - Số tiền bằng số và bằng chữ có khớp nhau không
   - Mã giao dịch có đúng định dạng (chữ in hoa + số, 6–25 ký tự)
   - Thời gian giao dịch có nằm ở tương lai / không hợp lệ
   - Trạng thái giao dịch (thành công / đang xử lý / thất bại)
3. Bất thường thị giác do AI thị giác (Groq vision) nhận ra: font, cỡ chữ, căn lề, màu nền không đồng nhất.

CHỈ MANG TÍNH CẢNH BÁO. Cách kiểm tra chắc chắn duy nhất là xem biến động số dư trong app ngân hàng.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from . import image_check
from .analyzers import level_of
from .features import normalize_text

DIGITS = {"khong": 0, "mot": 1, "mo": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "nham": 5,
          "sau": 6, "bay": 7, "tam": 8, "chin": 9}
SCALES = {"nghin": 1_000, "ngan": 1_000, "trieu": 1_000_000, "ty": 1_000_000_000, "ti": 1_000_000_000}
NUM_WORDS = set(DIGITS) | set(SCALES) | {"muoi", "tram", "linh", "le"}
WORDS_RE = re.compile(r"((?:\b(?:" + "|".join(sorted(NUM_WORDS, key=len, reverse=True)) + r")\b[\s,]*){2,})(?:dong|vnd|chan)?")

HOW_TO_VERIFY = [
    "Cách kiểm tra CHẮC CHẮN: mở app ngân hàng của BẠN, xem biến động số dư / lịch sử giao dịch tiền vào. Chưa thấy tiền vào = chưa nhận tiền, dù bill trông thật đến đâu.",
    "Không giao hàng, không trả cọc chỉ dựa vào ảnh chụp bill hoặc tin nhắn SMS 'báo có' gửi từ số lạ.",
    "Nếu người mua nói 'đã chuyển, chờ ngân hàng xử lý': hãy gọi tổng đài ngân hàng của bạn để tra soát, đừng làm theo hướng dẫn của người mua.",
    "Cảnh giác khi người mua hối thúc giao hàng gấp, hoặc tự xưng 'chuyển nhầm' rồi đòi bạn chuyển trả.",
]


def words_to_number(text: str) -> int | None:
    """Đọc số tiền viết bằng chữ tiếng Việt: 'Hai mươi lăm triệu đồng' → 25_000_000."""
    toks = re.findall(r"[a-z]+", normalize_text(text))
    total, group, cur, seen = 0, 0, 0, False
    after_muoi = False
    for t in toks:
        if t in DIGITS:
            d = DIGITS[t]
            cur = cur + d if after_muoi else d
            after_muoi, seen = False, True
        elif t == "muoi":
            cur = 10 if cur == 0 else cur * 10
            after_muoi, seen = True, True
        elif t == "tram":
            group += (cur or 1) * 100
            cur, after_muoi, seen = 0, False, True
        elif t in ("linh", "le"):
            after_muoi = False
        elif t in SCALES:
            scale = SCALES[t]
            part = group + cur or 1
            if scale == 1_000_000_000:
                total = (total + part) * scale
            else:
                total += part * scale
            group, cur, after_muoi, seen = 0, 0, False, True
        elif t in ("dong", "vnd", "chan", "bang", "chu", "so", "tien"):
            continue
        else:
            if seen:
                break
    if not seen:
        return None
    return total + group + cur


def find_amount_in_words(text: str) -> str | None:
    n = normalize_text(text or "")
    m = re.search(r"bang chu[\s:]*([a-z ,]+)", n)
    if m:
        return m.group(1)
    m = WORDS_RE.search(n)
    return m.group(1) if m and any(s in m.group(1) for s in SCALES) else None


# Mô hình đọc ảnh hay coi "nội dung chuyển khoản viết không dấu" là bất thường, trong khi app ngân hàng
# VN luôn ghi nội dung không dấu → bỏ các nhận xét kiểu này để không chấm nhầm bill thật.
_STYLE_RE = re.compile(r"khong dau|dau tieng viet|dau thanh|thieu dau|khong co dau|bo dau|diacritic|unaccent|accent|viet hoa|chu in hoa|uppercase")


def _drop_style_issues(info: dict) -> dict:
    if not info:
        return info
    out = dict(info)
    for k in ("text_issues", "layout_issues", "visual_anomalies"):
        v = out.get(k)
        if isinstance(v, list):
            out[k] = [x for x in v if not (isinstance(x, str) and _STYLE_RE.search(normalize_text(x)))]
    return out


def check_bill(raw: bytes, tx: dict | None, info: dict) -> dict:
    """info: amount_in_words, transaction_id, status, visual_anomalies, text (từ Groq vision hoặc OCR)."""
    img = image_check.analyze_image(raw, use_vision=False)  # nội dung ảnh đã được Groq vision đọc ở bước trước
    info = _drop_style_issues(info)
    signals: list[dict] = []
    safe: list[str] = []
    s = 0.0

    # 1. Pháp y ảnh
    if img["ai_metadata"]:
        s += 0.6
        signals.append({"message": "Ảnh mang dấu vân tay của công cụ tạo ảnh AI – bill có thể do AI tạo ra.", "evidence": ""})
    if img["edited_software"]:
        s += 0.45
        signals.append({"message": "Ảnh bill đã qua phần mềm chỉnh sửa ảnh (Photoshop, PicsArt, Canva...). Bill thật chụp từ app ngân hàng không cần chỉnh sửa.",
                        "evidence": img["metadata"].get("Phần mềm", "")})
    if img["ml_probability"] is not None and img["ml_probability"] >= 0.7:
        s += 0.25
        signals.append({"message": f"Mô hình phát hiện ảnh AI đánh giá {img['ml_probability']*100:.0f}% ảnh do AI tạo.", "evidence": ""})
    ela_uneven = img["metrics"].get("Độ lệch ELA", 0)
    if img["metadata"].get("Định dạng") == "JPEG" and isinstance(ela_uneven, (int, float)) and ela_uneven > 1.6:
        s += 0.2
        signals.append({"message": "Bản đồ ELA có vùng lệch hẳn phần còn lại – có thể một vùng (số tiền, tên, thời gian) đã bị dán đè.",
                        "evidence": f"độ lệch {ela_uneven}"})

    if img.get("screen_noise"):
        s += 0.4
        signals.append({"message": "Nền bill có nhiễu li ti, không phẳng tuyệt đối như ảnh chụp màn hình app ngân hàng thật – dấu hiệu bill được tạo bằng AI hoặc đã chỉnh sửa rồi xuất lại.",
                        "evidence": f"{img['metrics'].get('Ô nền một màu tuyệt đối')} ô nền một màu tuyệt đối"})

    # 2. Logic nội dung
    text = info.get("text") or ""
    words = info.get("amount_in_words") or find_amount_in_words(text)
    if tx and words:
        w = words_to_number(words)
        if w:
            if abs(w - tx["amount"]) > max(1, 0.001 * tx["amount"]):
                s += 0.5
                signals.append({"message": f"Số tiền bằng số ({tx['amount']:,.0f} đ) KHÔNG KHỚP số tiền bằng chữ ({w:,.0f} đ) – dấu hiệu bill bị sửa số.".replace(",", "."),
                                "evidence": words.strip()[:80]})
            else:
                safe.append("Số tiền bằng số và bằng chữ khớp nhau.")
    tid = (info.get("transaction_id") or "").strip()
    if tid:
        clean = re.sub(r"[\s\-_.]", "", tid)
        if not re.fullmatch(r"[A-Za-z0-9]{6,30}", clean):
            s += 0.2
            signals.append({"message": "Mã giao dịch có định dạng lạ (ký tự đặc biệt / quá ngắn / quá dài).", "evidence": tid[:40]})
        else:
            safe.append("Mã giao dịch có định dạng hợp lệ (vẫn cần tra soát với ngân hàng).")
    elif info.get("is_receipt", True):
        s += 0.1
        signals.append({"message": "Không thấy mã giao dịch / mã tham chiếu trên bill – bill thật thường có mã này.", "evidence": ""})
    if tx and tx.get("time"):
        if tx["time"] > datetime.now() + timedelta(hours=1):
            s += 0.4
            signals.append({"message": "Thời gian trên bill nằm ở TƯƠNG LAI – bill bị chỉnh sửa hoặc tạo giả.", "evidence": tx["time"].strftime("%d/%m/%Y %H:%M")})
    status = normalize_text(info.get("status") or "")
    if status and any(k in status for k in ("dang xu ly", "cho", "pending", "that bai", "khong thanh cong", "loi")):
        s += 0.3
        signals.append({"message": f"Trạng thái giao dịch không phải 'thành công' ({info.get('status')}) – tiền có thể chưa hoặc sẽ không về.",
                        "evidence": ""})

    # 3. Bất thường thị giác (Groq vision)
    for a in (info.get("visual_anomalies") or [])[:5]:
        if isinstance(a, str) and len(a) > 3:
            s += 0.2
            signals.append({"message": f"AI thị giác nhận thấy: {a}", "evidence": ""})

    for key, label in (("text_issues", "chữ / ký tự"), ("layout_issues", "bố cục"), ("logo_issues", "logo")):
        for a in (info.get(key) or [])[:3]:
            if isinstance(a, str) and len(a) > 3:
                s += 0.15
                signals.append({"message": f"Bất thường về {label}: {a}", "evidence": "Groq vision"})
    if info.get("amount_consistent") is False:
        s += 0.4
        signals.append({"message": "Số tiền hiển thị ở các vị trí trên bill không giống nhau.", "evidence": ""})

    # Bill KHÔNG BAO GIỜ chứng minh được tiền đã vào tài khoản. Không có dấu hiệu thì điểm thấp,
    # nhưng luôn kèm lời nhắc "Cần xác minh trong app ngân hàng" (hiển thị riêng, không cộng vào điểm).
    score = float(min(1.0, s))
    lv, code = level_of(score)
    criteria = _criteria(img, tx, info, words, signals)
    questions = [
        {"q": "Ảnh có dấu hiệu được tạo bằng AI không?",
         "a": "Có dấu hiệu" if (img["ai_metadata"] or img.get("screen_noise") or info.get("text_issues") or (img["ml_probability"] or 0) >= 0.7)
         else "Chưa thấy dấu hiệu rõ (không có nghĩa là ảnh thật)"},
        {"q": "Ảnh có dấu hiệu bị chỉnh sửa không?",
         "a": "Có dấu hiệu" if (img["edited_software"] or any(c["status"] == "Bất thường" for c in criteria if c["code"] in ("R02", "R03", "R05", "R06", "R08", "R09")))
         else "Chưa thấy dấu hiệu rõ"},
        {"q": "Giao dịch có thực sự xảy ra không?",
         "a": "KHÔNG THỂ xác nhận bằng ảnh. Chỉ xác nhận khi thấy tiền vào trong app ngân hàng của chính bạn."},
    ]
    return {
        "score": round(score, 3), "level": lv, "level_code": code, "signals": signals, "safe_signals": safe,
        "criteria": criteria, "questions": questions,
        "image": {"metadata": img["metadata"], "metrics": img["metrics"], "ela_image": img["ela_image"]},
        "how_to_verify": HOW_TO_VERIFY,
        "must_verify": "Cần xác minh trong app ngân hàng: bill chỉ là ảnh, không chứng minh tiền đã về. "
                       "Hãy mở app ngân hàng của chính bạn và xem số dư / lịch sử giao dịch trước khi giao hàng hoặc trả lại tiền.",
        "note": "Điểm rủi ro minh họa, không phải xác suất ảnh giả. Bill giả làm tinh vi có thể không để lại dấu vết; bill thật cũng có thể bị đánh giá nhầm.",
    }


def _criteria(img: dict, tx: dict | None, info: dict, words: str | None, signals: list[dict]) -> list[dict]:
    """Bảng 10 tiêu chí R01–R10 (Knowledge Base 09_receipt_analysis.md)."""
    have_reader = bool(info) and not info.get("read_error")
    ND = "Chưa đủ dữ liệu"

    def st(issues, ok_note=""):
        if not have_reader:
            return ND, "Cần GROQ_API_KEY hoặc OCR để đọc nội dung ảnh"
        issues = [x for x in (issues or []) if isinstance(x, str) and x.strip()]
        return ("Bất thường", "; ".join(issues)[:160]) if issues else ("Chưa thấy bất thường", ok_note)

    msg = " ".join(x["message"] for x in signals)
    rows = []
    rows.append(("R01", "Văn bản", *st(info.get("text_issues"), "Chữ, ký tự đọc được bình thường")))
    rows.append(("R02", "Bố cục", *st((info.get("layout_issues") or []) + (info.get("visual_anomalies") or []))))
    if "KHÔNG KHỚP" in msg or info.get("amount_consistent") is False:
        r03 = ("Bất thường", "Số tiền không nhất quán (bằng số / bằng chữ / các vị trí)")
    elif tx and words:
        r03 = ("Nhất quán", f"{tx['amount']:,.0f} đ khớp số tiền bằng chữ".replace(",", "."))
    else:
        r03 = (ND, "Không tìm thấy số tiền bằng chữ để đối chiếu")
    rows.append(("R03", "Số tiền", *r03))
    rows.append(("R04", "Người nhận", *(("Cần kiểm tra", f"Đọc được: {tx['counterparty']} – đối chiếu với tên tài khoản của bạn")
                                         if tx and tx.get("counterparty") else (ND, ""))))
    if "TƯƠNG LAI" in msg:
        r05 = ("Bất thường", "Thời gian ở tương lai")
    elif tx and tx.get("time"):
        r05 = ("Chưa thấy bất thường", tx["time"].strftime("%d/%m/%Y %H:%M"))
    else:
        r05 = (ND, "")
    rows.append(("R05", "Thời gian", *r05))
    tid = (info.get("transaction_id") or "").strip()
    if "Mã giao dịch có định dạng lạ" in msg:
        r06 = ("Bất thường", tid[:40])
    elif tid:
        r06 = ("Chưa thấy bất thường", f"{tid[:40]} (chỉ ngân hàng tra soát được mã thật)")
    else:
        r06 = ("Cần kiểm tra" if have_reader else ND, "Không thấy mã giao dịch" if have_reader else "")
    rows.append(("R06", "Mã giao dịch", *r06))
    rows.append(("R07", "Logo", *st(info.get("logo_issues"), info.get("bank_name") or "")))
    pix_bad = img.get("screen_noise") or ("ELA" in msg) or (img["ml_probability"] or 0) >= 0.7
    rows.append(("R08", "Hình ảnh", "Bất thường" if pix_bad else "Chưa thấy bất thường",
                 "Nền nhiễu / ELA lệch / mô hình AI" if pix_bad else "Nhiễu nền, ELA chưa thấy lệch rõ"))
    if img["ai_metadata"] or img["edited_software"]:
        r09 = ("Bất thường", img["metadata"].get("Phần mềm", "Dấu vân tay công cụ AI"))
    else:
        r09 = (ND, "Không có hoặc đã bị xóa (mạng xã hội thường xóa metadata)")
    rows.append(("R09", "Metadata", *r09))
    rows.append(("R10", "Xác minh thực tế", "Chưa xác minh", "Mở app ngân hàng của bạn kiểm tra biến động số dư"))
    return [{"code": c, "name": n, "status": stt, "note": note} for c, n, stt, note in rows]
