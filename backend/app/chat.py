"""
SAFE AI – Trợ lý an toàn giao dịch (AI Chatbox).

Luồng xử lý mỗi câu hỏi:
1. Lọc dữ liệu nhạy cảm: nếu người dùng lỡ gửi OTP, mật khẩu, số thẻ + CVV → che đi và nhắc không chia sẻ.
2. Gọi công cụ kiểm tra: tự tìm số điện thoại, số tài khoản, đường link, email trong câu hỏi → tra cứu
   (Database + Community Report) và phân tích dấu hiệu (AI Detection). Phân tích luôn cả câu chuyện người dùng kể.
3. Tìm kiến thức liên quan trong Knowledge Base (kho kiến thức an toàn số).
4. Trả lời:
   - Có GROQ_API_KEY: mô hình ngôn ngữ lớn (Groq, miễn phí) viết câu trả lời dựa trên kết quả công cụ + kiến thức.
   - Không có khóa: chế độ dự phòng ghép câu trả lời từ luật + kho kiến thức.

Nguyên tắc: KHÔNG khẳng định một cá nhân/tài khoản là lừa đảo khi chưa có bằng chứng xác minh; KHÔNG BAO GIỜ
yêu cầu người dùng cung cấp OTP, mật khẩu, mã PIN, số thẻ.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from . import lookup
from .analyzers import analyze_call, analyze_message, level_of
from .features import extract_urls, normalize_text

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
CHAT_MODELS = [m for m in [os.getenv("GROQ_CHAT_MODEL", ""), "openai/gpt-oss-120b", "llama-3.3-70b-versatile",
                           "qwen/qwen3-32b"] if m]

KB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "kien_thuc_an_toan.json")

SUGGESTIONS = ["Có người gọi tự xưng nhân viên ngân hàng xin mã OTP, có đáng tin không?",
               "Kiểm tra cuộc gọi lạ", "Phân tích tin nhắn", "Tôi vừa chuyển nhầm tiền", "Tôi lỡ chuyển tiền cho kẻ lừa đảo, phải làm gì?",
               "Cách nhận biết website giả", "Người lạ mời đầu tư lãi 30%/tháng", "Kiểm tra số tài khoản trước khi chuyển"]

SYSTEM_PROMPT = """Bạn là SAFE AI – trợ lý an toàn giao dịch của website SAFE BANK AI (sản phẩm demo của sinh viên).
Nhiệm vụ: giúp người dùng Việt Nam nhận diện lừa đảo trực tuyến/tài chính, đánh giá rủi ro và hướng dẫn xử lý.

QUY TẮC BẮT BUỘC:
- Luôn trả lời bằng tiếng Việt, ngắn gọn, dễ hiểu, thân thiện, dùng Markdown (gạch đầu dòng, in đậm).
- TUYỆT ĐỐI KHÔNG yêu cầu người dùng cung cấp OTP, mật khẩu, mã PIN, số thẻ, CVV hay ảnh giấy tờ. Nếu họ lỡ gửi, nhắc họ đổi mật khẩu/khóa thẻ.
- KHÔNG khẳng định một người, số điện thoại hay tài khoản cụ thể "là lừa đảo" nếu KẾT QUẢ CÔNG CỤ không cho thấy đã có trong cơ sở dữ liệu đã xác minh. Hãy nói "có dấu hiệu đáng ngờ", "đã bị phản ánh", "chưa có dữ liệu".
- Khi tình huống có rủi ro, mở đầu bằng một dòng: **Mức cảnh báo: Rủi ro thấp / Cần xác minh / Rủi ro cao**, sau đó nêu lý do và các bước xử lý cụ thể.
- Dựa vào KẾT QUẢ CÔNG CỤ và KIẾN THỨC được cung cấp; không bịa số hotline. Khi cần liên hệ ngân hàng, hướng dẫn gọi số tổng đài in sau thẻ / trên website chính thức của ngân hàng. Khẩn cấp gọi Công an 113.
- Gợi ý dùng công cụ phù hợp trên website khi hữu ích: Tra cứu (SĐT, số tài khoản, mã QR, mạng xã hội, email), AI Scam Checker (tin nhắn, link), Trust Check (cuộc gọi, ghi âm), Fraud Detection (sao kê, bill), Ảnh AI, Báo cáo lừa đảo.
- Không tư vấn đầu tư, pháp lý chuyên sâu; với vấn đề nghiêm trọng, khuyên liên hệ ngân hàng và cơ quan công an.
- Trả lời tối đa khoảng 200 từ."""

SENSITIVE = [
    (re.compile(r"(?i)(otp|ma xac (thuc|nhan)|mã (otp|xác thực|xác nhận))\D{0,15}(\d{4,8})"), "mã OTP"),
    (re.compile(r"(?i)(mat khau|mật khẩu|password|pass|mã pin|ma pin|pin)\s*(la|là|:)?\s*(\S{4,})"), "mật khẩu / mã PIN"),
    (re.compile(r"\b(?:\d[ -]?){15,18}\d\b"), "số thẻ"),
    (re.compile(r"(?i)\bcvv\D{0,5}\d{3,4}\b"), "mã CVV"),
]
PHONE_RE = re.compile(r"(?<![\d])(?:\+84|84|0)(?:[\s.-]?\d){8,10}(?!\d)")
ACCOUNT_CTX_RE = re.compile(r"(?i)(stk|số tài khoản|so tai khoan|tài khoản|tai khoan|tk)\D{0,12}(\d{6,19})")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _kb() -> list[dict]:
    try:
        with open(KB_PATH, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def search_kb(text: str, k: int = 3) -> list[dict]:
    t = normalize_text(text)
    scored = []
    for item in _kb():
        sc = sum(2 if " " in kw else 1 for kw in item["keywords"] if kw in t)
        if sc:
            scored.append((sc, item))
    scored.sort(key=lambda x: -x[0])
    return [it for _, it in scored[:k]]


def mask_sensitive(text: str) -> tuple[str, list[str]]:
    found = []
    for rx, label in SENSITIVE:
        if rx.search(text):
            found.append(label)
            text = rx.sub(lambda m: m.group(0)[: max(0, len(m.group(0)) - len(m.group(m.lastindex)))] + "[đã che]", text)
    return text, found


def run_tools(text: str) -> list[dict]:
    tools = []
    seen = set()
    for m in PHONE_RE.finditer(text):
        p = re.sub(r"[\s.-]", "", m.group(0))
        if p in seen:
            continue
        seen.add(p)
        r = lookup.check_phone(p)
        tools.append({"tool": "Tra cứu số điện thoại", "value": r["db"]["value"], **_brief(r)})
    for m in ACCOUNT_CTX_RE.finditer(text):
        a = m.group(2)
        if a in seen:
            continue
        seen.add(a)
        r = lookup.check_account(a)
        tools.append({"tool": "Tra cứu số tài khoản", "value": a, **_brief(r)})
    for e in EMAIL_RE.findall(text)[:2]:
        r = lookup.check_email(e)
        tools.append({"tool": "Kiểm tra email", "value": e, **_brief(r)})
    for u in [u for u in extract_urls(text) if "@" not in u][:3]:
        r = analyze_message("", u)
        host = lookup.registrable((r["urls"][0]["url"].split("//")[-1].split("/")[0]).lower()) if r["urls"] else ""
        ds, dsig, _ = lookup.domain_signals(host)
        sig = r["signals"] + dsig
        score = max(r["score"], ds)
        lv, code = level_of(score)
        tools.append({"tool": "Kiểm tra đường link", "value": u, "level": lv, "level_code": code, "score": round(score, 3),
                      "reasons": [s["message"] for s in sig][:4]})
    return tools


def _brief(r: dict) -> dict:
    return {"level": r["level"], "level_code": r["level_code"], "score": r["score"],
            "reasons": [s["message"] for s in r["signals"]][:4], "verified_in_db": bool(r.get("db", {}).get("verified"))}


def assess_situation(text: str, tools: list[dict]) -> dict | None:
    """Đánh giá rủi ro của tình huống người dùng kể (gộp phân tích tin nhắn + cuộc gọi + kết quả công cụ)."""
    msg = analyze_message(text)
    call = analyze_call(text) if len(text) > 15 else None
    cands = [msg] + ([call] if call else [])
    best = max(cands, key=lambda r: r["score"])
    score = best["score"]
    reasons = [s["message"] for s in best["signals"]]
    for t in tools:
        if t["score"] > score:
            score = t["score"]
        reasons += [f"{t['tool']} ({t['value']}): {x}" for x in t["reasons"][:2]]
    # câu hỏi kiến thức chung (không kể tình huống) thì không chấm điểm
    if not reasons:
        return None
    lv, code = level_of(score)
    return {"level": lv, "level_code": code, "score": round(score, 3), "reasons": list(dict.fromkeys(reasons))[:6],
            "advice": best["advice"]}


def _groq_reply(history: list[dict], user_text: str, context: str) -> tuple[str, str]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in history[-8:]:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:2000]})
    msgs.append({"role": "user", "content": f"{user_text}\n\n---\n[DỮ LIỆU NỘI BỘ – người dùng không nhìn thấy phần này]\n{context}"})
    last_err = None
    for model in CHAT_MODELS:
        body = {"model": model, "messages": msgs, "temperature": 0.3, "max_tokens": 900}
        req = urllib.request.Request(GROQ_CHAT_URL, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "safe-bank-ai/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                content = json.loads(r.read())["choices"][0]["message"]["content"] or ""
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
            if content:
                return content, model
        except urllib.error.HTTPError as e:
            last_err = f"{e.code} {e.read().decode(errors='ignore')[:200]}"
            if e.code in (400, 404):  # mô hình không còn / sai tên → thử mô hình khác
                continue
            break
        except Exception as e:
            last_err = str(e)
            break
    raise RuntimeError(last_err or "Groq lỗi")


def _rule_reply(text: str, risk: dict | None, tools: list[dict], kb: list[dict], sensitive: list[str]) -> str:
    parts = []
    if risk:
        parts.append(f"**Mức cảnh báo: {risk['level']}**")
        if risk["reasons"]:
            parts.append("Lý do:\n" + "\n".join(f"- {r}" for r in risk["reasons"][:5]))
    for t in tools:
        line = f"- **{t['tool']}** `{t['value']}`: {t['level']}"
        if not t["verified_in_db"] and t["level_code"] != "low":
            line += " (có dấu hiệu đáng ngờ, chưa có dữ liệu xác minh)"
        parts.append(line)
    if kb:
        top = kb[0]
        parts.append(f"**{top['title']}**\n{top['answer']}")
        if top.get("steps"):
            parts.append("Bạn nên:\n" + "\n".join(f"- {s}" for s in top["steps"]))
    elif risk:
        parts.append("Bạn nên:\n" + "\n".join(f"- {a}" for a in risk["advice"]))
    if not parts:
        parts.append("Mình là **SAFE AI**. Bạn hãy kể lại tình huống (nội dung cuộc gọi, tin nhắn, đường link, số điện thoại, "
                     "số tài khoản...) để mình đánh giá mức độ rủi ro nhé. Lưu ý: đừng gửi OTP hay mật khẩu cho bất kỳ ai, kể cả mình.")
    return "\n\n".join(parts)


def chat(message: str, history: list[dict] | None = None) -> dict:
    history = history or []
    text, sensitive = mask_sensitive(message.strip())
    tools = run_tools(text)
    risk = assess_situation(text, tools)
    kb = search_kb(text + " " + " ".join(h.get("content", "") for h in history[-2:] if h.get("role") == "user"))
    warn = ""
    if sensitive:
        warn = (f"⚠️ **Bạn vừa gửi {', '.join(sensitive)}.** Mình đã che thông tin này và không lưu lại. Đừng chia sẻ chúng cho bất kỳ ai. "
                "Nếu đã lỡ đưa cho người khác, hãy đổi mật khẩu / khóa thẻ trong app ngân hàng ngay.\n\n")
    engine = "rules"
    if GROQ_API_KEY:
        ctx = {"ket_qua_cong_cu": tools, "danh_gia_tinh_huong": risk,
               "kien_thuc": [{"chu_de": k["title"], "noi_dung": k["answer"], "buoc_xu_ly": k.get("steps", [])} for k in kb]}
        try:
            reply, engine = _groq_reply(history, text, json.dumps(ctx, ensure_ascii=False))
            engine = f"Groq {engine}"
        except Exception as e:
            print("Chatbot Groq lỗi, dùng chế độ dự phòng:", e)
            reply = _rule_reply(text, risk, tools, kb, sensitive)
    else:
        reply = _rule_reply(text, risk, tools, kb, sensitive)
    follow = [k["title"] for k in kb[1:3]] if kb else SUGGESTIONS[1:4]
    return {"reply": warn + reply, "risk": risk, "tools": tools, "engine": engine, "suggestions": follow,
            "masked": bool(sensitive)}
