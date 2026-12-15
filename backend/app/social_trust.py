"""Điểm tin cậy hồ sơ trang / tài khoản mạng xã hội – nhận diện trang "clone".

Điểm tin cậy 0–100 (cao = đáng tin). Mỗi tiêu chí chỉ là DẤU HIỆU, không tiêu chí nào một mình
chứng minh trang lừa đảo. Thiếu dữ liệu thì bỏ qua tiêu chí đó (không đoán).

Căn cứ chọn tiêu chí:
- Hướng dẫn kiểm tra Fanpage của báo Nhân Dân / cơ quan chức năng: xem "Tính minh bạch của Trang"
  (ngày tạo, lịch sử đổi tên, quốc gia quản trị), tích xanh không bảo đảm chính chủ.
  https://nhandan.vn/mot-so-cach-kiem-tra-fanpage-dia-chi-web-de-chong-bi-lua-dao-post907718.html
- Nạn mua bán trang mạng rồi đổi tên để lừa đảo (Tuổi Trẻ, 05/2025).
  https://tuoitre.vn/moi-nguy-tu-nan-mua-ban-cac-trang-mang-20250507082725366.htm
- Nghiên cứu phát hiện tài khoản giả: tuổi tài khoản, số bài đăng, ảnh đại diện mặc định,
  tỷ lệ người theo dõi / tương tác (Cresci và cộng sự, "Fame for sale", 2015, arXiv:1509.04098;
  Akyon & Kalfaoglu, "Instagram Fake and Automated Account Detection", 2019, arXiv:1910.03090).
"""
from __future__ import annotations

import base64
from datetime import date
import json
import re
import urllib.request

# (khóa, nhãn hiển thị) – thứ tự hiển thị
FIELDS = {
    "age_months": "Thời gian hoạt động của trang",
    "posts": "Số bài đăng",
    "money_ratio": "Tỷ lệ bài nói về tiền / kiếm tiền",
    "loan_focus": "Chuyên cho vay / hỗ trợ vay",
    "avatar_face": "Ảnh đại diện có gương mặt người thật",
    "interaction": "Mức tương tác (thích, bình luận)",
    "followers": "Số người theo dõi",
    "name_changes": "Số lần đổi tên",
    "ads_only": "Chủ yếu là bài quảng cáo",
    "comments_off": "Tắt / ẩn bình luận",
    "personal_activity": "Có hoạt động đời thường (ảnh cá nhân, bạn bè, sự kiện)",
}

AGE_CHOICES = {"<3": 1, "3-12": 6, "1-3y": 24, ">3y": 48}
LEVEL_WORDS = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _num(v):
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(str(v).replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def _bool(v):
    if isinstance(v, bool):
        return v
    if v in (None, "", "unknown"):
        return None
    s = str(v).strip().lower()
    if s in ("yes", "true", "1", "co", "có"):
        return True
    if s in ("no", "false", "0", "khong", "không"):
        return False
    return None


def normalize_facts(raw: dict | None) -> dict:
    """Chuẩn hóa dữ liệu từ form người dùng hoặc từ AI đọc ảnh. Bỏ giá trị không rõ."""
    raw = raw or {}
    f: dict = {}
    a = raw.get("age_months")
    if isinstance(a, str) and a in AGE_CHOICES:
        f["age_months"] = AGE_CHOICES[a]
    elif _num(a) is not None:
        f["age_months"] = max(0.0, _num(a))
    for k in ("posts", "followers", "name_changes"):
        if _num(raw.get(k)) is not None:
            f[k] = max(0.0, _num(raw.get(k)))
    m = raw.get("money_ratio")
    if isinstance(m, str) and m in LEVEL_WORDS:
        f["money_ratio"] = {0: 0.0, 1: 0.2, 2: 0.4, 3: 0.7}[LEVEL_WORDS[m]]
    elif _num(m) is not None:
        x = _num(m)
        f["money_ratio"] = min(1.0, x / 100 if x > 1 else x)
    i = raw.get("interaction")
    if isinstance(i, str) and i in LEVEL_WORDS:
        f["interaction"] = LEVEL_WORDS[i]
    for k in ("loan_focus", "avatar_face", "ads_only", "comments_off", "personal_activity"):
        b = _bool(raw.get(k))
        if b is not None:
            f[k] = b
    return f


def merge(user: dict, vision: dict) -> tuple[dict, dict]:
    """Ghép dữ liệu: người dùng điền ưu tiên hơn AI đọc ảnh. Trả (facts, nguồn của từng khóa)."""
    facts, src = {}, {}
    for k, v in vision.items():
        facts[k], src[k] = v, "AI đọc ảnh chụp trang"
    for k, v in user.items():
        facts[k], src[k] = v, "Bạn cung cấp"
    return facts, src


def _fmt_age(m: float) -> str:
    return f"khoảng {int(m)} tháng" if m < 24 else f"khoảng {m / 12:.0f} năm"


def score(facts: dict, src: dict | None = None, content_money_ratio: float | None = None) -> dict:
    """Tính điểm tin cậy. Trả dict có trust (0–100 hoặc None), level, items (từng tiêu chí)."""
    src = src or {}
    if content_money_ratio is not None and "money_ratio" not in facts:
        facts = {**facts, "money_ratio": content_money_ratio}
        src = {**src, "money_ratio": "Phân tích nội dung trang"}
    items = []
    known_w = 0

    def add(key, w, penalty, verdict, note):
        nonlocal known_w
        known_w += w
        items.append({"key": key, "label": FIELDS[key], "weight": w, "penalty": penalty, "verdict": verdict,
                      "note": note, "source": src.get(key, "")})

    a = facts.get("age_months")
    if a is not None:
        if a < 3:
            add("age_months", 15, 15, "bad", f"Trang mới hoạt động ({_fmt_age(a)}). Trang lừa đảo thường mới lập hoặc mới mua lại.")
        elif a < 12:
            add("age_months", 15, 7, "warn", f"Trang hoạt động chưa lâu ({_fmt_age(a)}).")
        else:
            add("age_months", 15, 0, "good", f"Trang hoạt động lâu ({_fmt_age(a)}).")
    p = facts.get("posts")
    if p is not None:
        if p < 10:
            add("posts", 10, 10, "bad", f"Rất ít bài đăng ({int(p)} bài) – không có lịch sử hoạt động.")
        elif p < 30:
            add("posts", 10, 4, "warn", f"Ít bài đăng ({int(p)} bài).")
        else:
            add("posts", 10, 0, "good", f"Có nhiều bài đăng ({int(p)} bài).")
    m = facts.get("money_ratio")
    if m is not None:
        if m >= 0.5:
            add("money_ratio", 15, 15, "bad", f"Phần lớn bài đăng nói về tiền / kiếm tiền / đầu tư (khoảng {m:.0%}).")
        elif m >= 0.3:
            add("money_ratio", 15, 8, "warn", f"Nhiều bài nói về tiền (khoảng {m:.0%}).")
        else:
            add("money_ratio", 15, 0, "good", "Bài đăng không xoay quanh chuyện tiền.")
    if facts.get("loan_focus") is not None:
        if facts["loan_focus"]:
            add("loan_focus", 10, 10, "bad", "Trang chuyên quảng cáo cho vay / hỗ trợ vay – nhóm hay bị dùng để lừa phí hồ sơ, phí giải ngân.")
        else:
            add("loan_focus", 10, 0, "good", "Không chuyên về cho vay.")
    if facts.get("avatar_face") is not None:
        if facts["avatar_face"]:
            add("avatar_face", 8, 0, "good", "Ảnh đại diện có gương mặt người (lưu ý: ảnh có thể lấy trộm của người khác).")
        else:
            add("avatar_face", 8, 6, "warn", "Không thấy gương mặt người thật trong ảnh đại diện (logo, ảnh mạng, ảnh trống). Với trang doanh nghiệp thì logo là bình thường.")
    it = facts.get("interaction")
    fol = facts.get("followers")
    if it is not None:
        if it == 0:
            add("interaction", 15, 15, "bad", "Gần như không có tương tác (thích, bình luận) – không giống trang có người thật theo dõi.")
        elif it == 1:
            msg = "Tương tác thấp"
            if fol and fol >= 5000:
                msg += f" so với {int(fol):,} người theo dõi – có thể người theo dõi là ảo / mua".replace(",", ".")
            add("interaction", 15, 10, "bad" if fol and fol >= 5000 else "warn", msg + ".")
        else:
            add("interaction", 15, 0, "good", "Có tương tác đều đặn.")
    n = facts.get("name_changes")
    if n is not None:
        if n >= 2:
            add("name_changes", 12, 12, "bad", f"Trang đã đổi tên {int(n)} lần – dấu hiệu trang bị mua lại / đổi mục đích.")
        elif n == 1:
            add("name_changes", 12, 6, "warn", "Trang từng đổi tên 1 lần – xem tên cũ có liên quan không.")
        else:
            add("name_changes", 12, 0, "good", "Trang chưa đổi tên.")
    if facts.get("ads_only") is not None:
        if facts["ads_only"]:
            add("ads_only", 8, 8, "bad", "Trang chủ yếu là bài quảng cáo, không có nội dung của người dùng thật.")
        else:
            add("ads_only", 8, 0, "good", "Không chỉ có bài quảng cáo.")
    if facts.get("comments_off") is not None:
        if facts["comments_off"]:
            add("comments_off", 7, 7, "bad", "Bình luận bị tắt / ẩn – thường để giấu phản ánh của nạn nhân.")
        else:
            add("comments_off", 7, 0, "good", "Bình luận để mở.")
    if facts.get("personal_activity") is not None:
        if facts["personal_activity"]:
            add("personal_activity", 5, 0, "good", "Có hoạt động đời thường, lâu dài.")
        else:
            add("personal_activity", 5, 4, "warn", "Không có hoạt động đời thường (ảnh cá nhân, bạn bè, sự kiện).")

    if known_w < 25 or len(items) < 2:
        return {"trust": None, "level": "Chưa đủ thông tin", "items": items, "known_weight": known_w,
                "note": "Cần thêm thông tin về trang (ngày tạo, số bài, tương tác...) hoặc ảnh chụp trang để chấm điểm tin cậy."}
    pen = sum(i["penalty"] for i in items)
    trust = round(100 * (1 - pen / known_w))
    bad = sum(1 for i in items if i["verdict"] == "bad")
    level = "Tin cậy" if trust >= 75 else "Cần thận trọng" if trust >= 50 else "Độ tin cậy thấp" if trust >= 30 else "Rất đáng ngờ (giống trang clone)"
    return {"trust": trust, "level": level, "items": items, "known_weight": known_w, "bad_count": bad,
            "note": "Điểm tin cậy dựa trên " + f"{len(items)} tiêu chí có dữ liệu. Điểm thấp là dấu hiệu cần xác minh, KHÔNG phải bằng chứng trang lừa đảo."}


def risk_s(t: dict) -> int | None:
    """Đổi điểm tin cậy sang mức S (0–3) cho Risk Engine. Không bao giờ S4: hồ sơ yếu không phải bằng chứng."""
    if t.get("trust") is None:
        return None
    x = t["trust"]
    return 0 if x >= 75 else 1 if x >= 50 else 2 if x >= 30 else 3


def created_months(text: str, today: date | None = None) -> float | None:
    """Số tháng từ ngày tạo trang (chuỗi đọc từ ảnh) tới hôm nay – tự tính, không để AI tính nhẩm."""
    today = today or date.today()
    m = re.search(r"(?:(\d{1,2})[/.-])?(\d{1,2})[/.-](\d{4})", text) or re.search(r"th[aá]ng\s*(\d{1,2})\D{0,6}(\d{4})", text, re.I)
    if not m:
        return None
    g = [x for x in m.groups() if x]
    mon, yr = int(g[-2]), int(g[-1])
    if not (1 <= mon <= 12 and 2004 <= yr <= today.year):
        return None
    return max(0.0, float((today.year - yr) * 12 + today.month - mon))


VISION_PROMPT = (
    "Đây là ảnh chụp màn hình một trang/tài khoản mạng xã hội (Facebook, TikTok, Zalo...). "
    "Chỉ dựa vào những gì NHÌN THẤY, trả về JSON với các khóa sau, khóa nào không thấy thì để null (KHÔNG đoán):\n"
    '{"page_name": chuỗi, "created_date": ngày tạo trang đúng như ghi trong ảnh (dạng dd/mm/yyyy hoặc "tháng m, yyyy"), '
    '"posts": số bài đăng nếu thấy, "followers": số người theo dõi/thích trang (số nguyên), '
    '"name_changes": số lần đổi tên nếu thấy mục lịch sử tên, '
    '"money_ratio": tỷ lệ 0-1 các bài nhìn thấy nói về tiền/kiếm tiền/đầu tư/cho vay, '
    '"loan_focus": true/false trang chuyên cho vay, '
    '"avatar_face": true/false ảnh đại diện có gương mặt người thật, '
    '"interaction": "none"/"low"/"medium"/"high" mức thích+bình luận trên các bài nhìn thấy, '
    '"ads_only": true/false các bài chủ yếu là quảng cáo, "comments_off": true/false nếu thấy bình luận bị tắt}'
)


def vision_facts(raw: bytes, mime: str) -> dict:
    """Dùng AI thị giác (Groq) đọc các tiêu chí từ ảnh chụp trang. Lỗi / không có khóa → {}."""
    from . import net, statement
    if not statement.GROQ_API_KEY:
        return {}
    payload = {"model": statement.GROQ_VISION_MODEL, "temperature": 0, "max_tokens": 600,
               "response_format": {"type": "json_object"},
               "messages": [{"role": "user", "content": [
                   {"type": "text", "text": VISION_PROMPT},
                   {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}}]}]}
    req = urllib.request.Request(statement.GROQ_CHAT_URL, data=json.dumps(payload).encode(), method="POST", headers={
        "Authorization": f"Bearer {statement.GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "safe-bank-ai/1.0"})
    try:
        net.groq_take()
        with urllib.request.urlopen(req, timeout=40) as r:
            txt = json.loads(r.read())["choices"][0]["message"]["content"] or "{}"
        txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S)
        data = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
        data = data if isinstance(data, dict) else {}
        data.pop("age_months", None)
        m = created_months(str(data.get("created_date") or ""))
        if m is not None:
            data["age_months"] = m
        return normalize_facts(data)
    except Exception:  # noqa: BLE001
        return {}
