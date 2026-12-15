"""Các bộ phân tích rủi ro: kết hợp mô hình ML + luật giải thích."""
from __future__ import annotations

import math
import os
import re

import joblib
import numpy as np
import pandas as pd

from .features import (SAFE_RULES, TEXT_RULES, explain_url, extract_urls, match_text_rules, normalize_text,
                       url_features)
from . import intent
from .train import MODEL_DIR, TX_FEATURES, main as train_main, tx_frame

# Thang điểm theo Knowledge Base (10_risk_scoring.md): 0–29 thấp, 30–59 cần xác minh, 60–79 cao, 80–100 rất cao.
# Giao diện dùng 3 mức; từ 80 điểm hiển thị "Rủi ro rất cao" (vẫn thuộc mức "high").
LEVELS = [(0.30, "Rủi ro thấp", "low"), (0.60, "Cần xác minh", "medium"), (0.80, "Rủi ro cao", "high"), (1.01, "Rủi ro rất cao", "high")]


def level_of(score: float):
    for th, vi, code in LEVELS:
        if score < th:
            return vi, code
    return "Rủi ro rất cao", "high"


# ---------------------------------------------------------------------------
# Đối chiếu kịch bản: một dấu hiệu riêng lẻ chưa đủ kết luận, nhưng các TỔ HỢP dấu hiệu
# dưới đây khớp kịch bản lừa đảo đã được cơ quan chức năng cảnh báo (Knowledge Base 03, 12).
# Điểm cuối = max(điểm ML + luật, điểm sàn của kịch bản) → tránh trường hợp nhiều dấu hiệu
# nhưng mô hình (huấn luyện trên dữ liệu giả lập) vẫn chấm thấp.
# ---------------------------------------------------------------------------
IMPERSONATE = {"authority", "impersonate_bank", "relative", "family_emergency", "org_impersonation"}
MONEY = {"transfer", "fee_first", "pay_to_receive"}
SCENARIOS = [
    # (điểm sàn, điều kiện, tên kịch bản)
    (0.85, lambda c: "otp" in c, "Xin mã OTP / mã xác thực (F02 – giả danh ngân hàng, chiếm đoạt tài khoản)"),
    (0.85, lambda c: "credentials" in c, "Đòi mật khẩu, số thẻ, CVV, mã PIN"),
    (0.85, lambda c: "remote_app" in c, "Dụ cài ứng dụng lạ / cấp quyền điều khiển máy (F07)"),
    (0.85, lambda c: c & MONEY and c & {"authority"}, "Giả danh công an, viện kiểm sát yêu cầu chuyển tiền (F01)"),
    (0.8, lambda c: c & MONEY and c & {"family_emergency", "relative"}, "Giả danh người thân cần tiền gấp – có thể Deepfake (S04)"),
    (0.8, lambda c: c & MONEY and "impersonate_bank" in c, "Giả danh nhân viên ngân hàng yêu cầu chuyển tiền / đóng phí (F02)"),
    (0.75, lambda c: c & MONEY and "secrecy" in c, "Yêu cầu chuyển tiền và giữ bí mật"),
    (0.7, lambda c: "suspicious_link" in c and c & (IMPERSONATE | {"delivery_refund", "threat", "prize", "card_upgrade"}),
     "Gửi link / QR kèm mạo danh hoặc đe dọa (phishing – F02, F10)"),
    (0.75, lambda c: "investment" in c and c & (MONEY | {"prize"}), "Mời đầu tư lợi nhuận cao, nạp tiền (F04)"),
    (0.8, lambda c: "job_scam" in c and c & MONEY, "Việc làm online, nạp tiền làm nhiệm vụ (F06)"),
    (0.8, lambda c: "prize" in c and c & MONEY, "Trúng thưởng / quà tặng nhưng phải đóng phí trước (F08)"),
    (0.8, lambda c: "customs_gift" in c and c & (MONEY | {"prize"}), "Quà từ nước ngoài bị “hải quan giữ”, đòi phí (lừa tình cảm)"),
    (0.8, lambda c: "pay_to_receive" in c, "Bắt nộp tiền trước mới được nhận thưởng / quà / tiền / khoản vay (lừa ứng trước phí)"),
    (0.65, lambda c: "shop_deposit" in c, "Mua hàng online bị đòi cọc / chuyển khoản trước"),
    (0.75, lambda c: "loan" in c and c & MONEY, "Hứa giải ngân khoản vay nhưng đòi phí trước"),
    (0.65, lambda c: "personal_id" in c and c & IMPERSONATE, "Mạo danh để thu thập CCCD / khuôn mặt"),
    (0.65, lambda c: "delivery_refund" in c and c & MONEY, "Giả shipper / sàn TMĐT đòi phí, hoàn tiền (F10)"),
    (0.6, lambda c: "threat" in c and c & IMPERSONATE, "Mạo danh kèm đe dọa khóa tài khoản / xử lý pháp luật"),
    (0.8, lambda c: "extortion" in c, "Đe dọa phát tán ảnh/video nhạy cảm để tống tiền (có thể deepfake)"),
    (0.65, lambda c: "account_rental" in c, "Thuê/mượn tài khoản ngân hàng, SIM, nhận hộ tiền"),
    (0.7, lambda c: "recovery_scam" in c and c & (MONEY | {"otp", "credentials"}), "Dịch vụ “lấy lại tiền bị lừa” đòi phí – lừa đảo lần hai"),
]

# Nhãn phân loại theo "Tài liệu huấn luyện AI nhận diện và ứng phó lừa đảo trực tuyến" (mục 6.1)
LABEL_MAP = {
    "impersonation": {"authority", "impersonate_bank", "relative", "family_emergency", "org_impersonation"},
    "phishing_or_credential_theft": {"otp", "credentials", "suspicious_link", "remote_app", "card_upgrade", "personal_id"},
    "payment_scam": {"transfer", "fee_first", "pay_to_receive", "customs_gift", "shop_deposit", "investment", "job_scam", "prize", "loan", "delivery_refund", "recovery_scam"},
    "account_takeover": {"remote_app", "relative"},
    "extortion_or_sextortion": {"extortion"},
    "money_mule_risk": {"account_rental"},
}
LABEL_VI = {"impersonation": "Giả danh", "phishing_or_credential_theft": "Đánh cắp thông tin / phishing",
            "payment_scam": "Lừa chuyển tiền", "account_takeover": "Chiếm quyền tài khoản/thiết bị",
            "extortion_or_sextortion": "Tống tiền / đe dọa", "money_mule_risk": "Tài khoản trung gian (thuê/mượn)",
            "benign_or_unverified": "Chưa thấy dấu hiệu rõ / chưa đủ dữ liệu"}


def labels_of(codes: set[str]) -> list[str]:
    out = [lb for lb, cs in LABEL_MAP.items() if codes & cs]
    return [LABEL_VI[x] for x in (out or ["benign_or_unverified"])]


def _merge_intent(score: float, it: dict | None) -> float:
    """Không bao giờ hạ điểm vì phân tích ý đồ; chỉ nâng khi phân tích ý đồ thấy rủi ro cao hơn.
    Kết quả của mô hình ngôn ngữ được tin hơn một chút (nó đọc cả ngữ cảnh), nhưng luật vẫn là sàn."""
    if not it:
        return score
    return max(score, float(it.get("score") or 0))


def scenario_floor(codes: set[str]) -> tuple[float, list[str]]:
    codes = codes - {"otp_mention"}  # chỉ nhắc tới OTP (vd tin nhắn OTP thật) không tính là dấu hiệu
    matched = [(f, name) for f, cond, name in SCENARIOS if cond(codes)]
    floor = max((f for f, _ in matched), default=0.0)
    n = len(codes)
    if n >= 4:
        floor = max(floor, 0.65)
    elif n == 3:
        floor = max(floor, 0.5)
    elif n == 2:
        floor = max(floor, 0.38)
    return floor, [name for _, name in sorted(matched, key=lambda x: -x[0])]


def _load(name):
    path = os.path.join(MODEL_DIR, name)
    if not os.path.exists(path):
        print("Chưa có mô hình, đang huấn luyện lần đầu...")
        train_main()
    return joblib.load(path)


class Models:
    def __init__(self):
        self.sms = _load("sms_model.joblib")
        self.call = _load("call_model.joblib")
        self.url = _load("url_model.joblib")
        tx = _load("tx_model.joblib")
        self.tx_clf, self.tx_iso = tx["clf"], tx["iso"]


_models: Models | None = None


def models() -> Models:
    global _models
    if _models is None:
        _models = Models()
    return _models


def top_keywords(pipe, text: str, k: int = 5):
    """Lấy các từ/cụm từ đóng góp nhiều nhất vào dự đoán 'lừa đảo' (giải thích mô hình)."""
    union = pipe.named_steps["tfidf"]
    clf = pipe.named_steps["clf"]
    word_vec = dict(union.transformer_list)["word"]
    n_word = len(word_vec.vocabulary_)
    coefs = clf.coef_[0][:n_word]
    vec = word_vec.transform([text])
    names = word_vec.get_feature_names_out()
    contrib = [(names[i], vec[0, i] * coefs[i] * (1.6 if " " in names[i] else 1.0)) for i in vec.nonzero()[1]]
    contrib = [c for c in contrib if c[1] > 0 and not _is_stop(c[0])]
    contrib.sort(key=lambda x: -x[1])
    return [w for w, _ in contrib[:k]]


STOP = set("tai bi la cua va cho de co cac duoc vao ban quy khach anh chi em toi nay ngay http https www com vn the voi khi neu thi da se dang mot nhung".split())


def _is_stop(tok: str) -> bool:
    parts = tok.split()
    return all(p in STOP or len(p) <= 2 or p.isdigit() for p in parts)


def _rule_score(hits):
    s = sum(h["weight"] for h in hits)
    return max(0.0, min(1.0, s))


SCAM_ADVICE = {
    "low": ["Nội dung chưa có dấu hiệu lừa đảo rõ ràng, nhưng vẫn không chia sẻ OTP/mật khẩu cho bất kỳ ai.",
            "Nếu có đường link, hãy kiểm tra kỹ tên miền trước khi đăng nhập."],
    "medium": ["Không bấm vào đường link trong tin nhắn; tự mở ứng dụng ngân hàng chính thức để kiểm tra.",
               "Gọi tổng đài in sau thẻ ngân hàng để xác minh thông tin.",
               "Không cung cấp OTP, mật khẩu, số thẻ, CVV dưới bất kỳ hình thức nào."],
    "high": ["KHÔNG bấm link, KHÔNG trả lời, KHÔNG chuyển tiền.",
             "Nếu đã nhập thông tin: khóa thẻ/tài khoản ngay trong ứng dụng hoặc gọi tổng đài ngân hàng.",
             "Phản ánh: gọi 156 hoặc nhắn tin S [số gửi] [nội dung] tới 5656 (xem hướng dẫn mới nhất tại nospam.vncert.vn); tra cứu tên miền lừa đảo tại tinnhiemmang.vn/website-lua-dao.",
             "Cảnh báo người thân, đặc biệt người lớn tuổi, về hình thức lừa đảo này."],
}

CALL_ADVICE = {
    "low": ["Cuộc gọi chưa có dấu hiệu giả danh rõ ràng. Dù vậy, không đọc OTP hay mật khẩu qua điện thoại."],
    "medium": ["Lịch sự kết thúc cuộc gọi và tự gọi lại số tổng đài chính thức của ngân hàng để xác minh.",
               "Không cài ứng dụng, không bấm link được gửi trong/sau cuộc gọi.",
               "Không làm theo yêu cầu chuyển tiền dù người gọi xưng là ai."],
    "high": ["CÚP MÁY NGAY. Ngân hàng/công an không bao giờ yêu cầu chuyển tiền hay đọc OTP qua điện thoại.",
             "Cơ quan công an làm việc bằng giấy mời trực tiếp, không làm việc qua điện thoại hay Zalo.",
             "Nếu đã cung cấp thông tin: khóa tài khoản ngay và báo cho ngân hàng, công an phường/xã gần nhất.",
             "Chặn số và phản ánh: gọi 156 hoặc nhắn LD [số gọi] [nội dung] tới 5656 (xem hướng dẫn mới nhất tại nospam.vncert.vn)."],
}

TX_ADVICE = {
    "low": ["Giao dịch có vẻ bình thường. Hãy kiểm tra lại tên người nhận trước khi xác nhận."],
    "medium": ["Tạm dừng giao dịch, xác minh người nhận qua một kênh khác (gọi điện trực tiếp, gặp mặt).",
               "Nếu đang có ai đó gọi điện hướng dẫn chuyển tiền, hãy cúp máy và suy nghĩ lại."],
    "high": ["NGỪNG GIAO DỊCH. Đây là mẫu hình thường gặp trong các vụ lừa đảo chuyển tiền.",
             "Không chuyển tiền cho tài khoản mới mở / không quen biết theo yêu cầu gấp.",
             "Liên hệ tổng đài ngân hàng để được hỗ trợ; nếu đã chuyển, yêu cầu tra soát ngay lập tức."],
}


def analyze_message(text: str, url: str | None = None, use_llm: bool = False):
    m = models()
    text = (text or "").strip()
    urls = extract_urls(text)
    if url:
        urls.insert(0, url.strip())
    urls = list(dict.fromkeys(urls))

    signals, safe_signals = [], []
    ml_prob, rule_s = 0.0, 0.0
    keywords: list[str] = []
    floor, scenarios = 0.0, []
    if text:
        ml_prob = float(m.sms.predict_proba([text])[0, 1])
        hits = match_text_rules(text, TEXT_RULES)
        safe = match_text_rules(text, SAFE_RULES)
        rule_s = _rule_score(hits + safe)
        signals += [{"message": h["message"], "evidence": h["evidence"]} for h in hits]
        safe_signals += [h["message"] for h in safe]
        keywords = top_keywords(m.sms, text) if ml_prob > 0.4 else []
        floor, scenarios = scenario_floor({h["code"] for h in hits})
        if safe and floor < 0.6:
            floor = max(0.0, floor - 0.1)

    url_results = []
    url_max = 0.0
    for u in urls[:5]:
        p = float(m.url.predict_proba([url_features(u)])[0, 1])
        reasons, safe = explain_url(u)
        if safe and not reasons:
            p = min(p, 0.1)
        from .lookup import domain_signals  # tránh import vòng
        host = (u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower()
        ds, dsig, dsafe = domain_signals(host)
        if ds > p:
            p = ds
        reasons = reasons + [x["message"] for x in dsig]
        safe = safe + [x for x in dsafe if "Chưa có" not in x]
        url_max = max(url_max, p)
        lv, code = level_of(p)
        url_results.append({"url": u, "score": round(p, 3), "level": lv, "level_code": code, "reasons": reasons, "safe": safe})
        for r in reasons:
            signals.append({"message": r, "evidence": u})
        safe_signals += safe

    if text:
        score = 0.55 * ml_prob + 0.45 * rule_s
        if urls:
            score = max(score, 0.5 * score + 0.5 * url_max, url_max * 0.95)
        score = max(score, floor)
    else:
        score = url_max
    it = intent.analyze(text, "message", use_llm) if text else None
    score = _merge_intent(score, it)
    score = float(max(0.0, min(1.0, score)))
    lv, code = level_of(score)
    return {
        "module": "scam_checker", "intent": it, "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "signals": _dedup(signals), "safe_signals": list(dict.fromkeys(safe_signals)),
        "keywords": keywords, "urls": url_results, "advice": SCAM_ADVICE[code],
        "scenarios": scenarios, "scenario_floor": round(floor, 2), "labels": labels_of({h["code"] for h in hits}) if text else [],
    }


def analyze_call(transcript: str, caller: str | None = None, use_llm: bool = False):
    m = models()
    t = (transcript or "").strip()
    ml_prob = float(m.call.predict_proba([t])[0, 1])
    hits = match_text_rules(t, TEXT_RULES)
    safe = match_text_rules(t, SAFE_RULES)
    rule_s = _rule_score(hits + safe)
    signals = [{"message": h["message"], "evidence": h["evidence"]} for h in hits]
    if caller:
        c = re.sub(r"\D", "", caller)
        if c and not (c.startswith("1900") or c.startswith("1800") or len(c) <= 5):
            if any(h["code"] in ("impersonate_bank", "authority") for h in hits):
                signals.append({"message": "Người gọi xưng là ngân hàng/cơ quan nhưng dùng số di động cá nhân, không phải tổng đài 1900/1800.",
                                "evidence": caller})
                rule_s = min(1.0, rule_s + 0.15)
    floor, scenarios = scenario_floor({h["code"] for h in hits})
    if safe and floor < 0.6:
        floor = max(0.0, floor - 0.1)
    score = float(max(0.0, min(1.0, max(0.55 * ml_prob + 0.45 * rule_s, floor))))
    it = intent.analyze(t, "call", use_llm) if t else None
    score = float(min(1.0, _merge_intent(score, it)))
    lv, code = level_of(score)
    impersonation = any(h["code"] in ("impersonate_bank", "authority", "relative", "family_emergency", "org_impersonation") for h in hits) and code != "low"
    return {
        "module": "trust_check", "intent": it, "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "impersonation_suspected": impersonation,
        "signals": _dedup(signals), "safe_signals": [h["message"] for h in safe],
        "keywords": top_keywords(m.call, t) if ml_prob > 0.4 else [], "advice": CALL_ADVICE[code],
        "scenarios": scenarios, "scenario_floor": round(floor, 2), "labels": labels_of({h["code"] for h in hits}),
    }


URGENT_RE = re.compile(r"gap|khan|cap cuu|tam giu|an toan|phi|thue|ho tro|vay|dau tu|nap|nhiem vu|xac minh")


def _tx_row(tx: dict) -> dict:
    note = tx.get("note") or ""
    urgent = int(bool(tx.get("urgent_note")) or bool(URGENT_RE.search(normalize_text(note))))
    return dict(
        amount=float(tx["amount"]), avg_amount=float(tx.get("avg_amount") or tx["amount"]), hour=int(tx["hour"]),
        new_recipient=int(bool(tx.get("new_recipient"))), recipient_age_days=int(tx.get("recipient_age_days", 365)),
        tx_last_24h=int(tx.get("tx_last_24h", 0)), new_device=int(bool(tx.get("new_device"))),
        location_change=int(bool(tx.get("location_change"))), urgent_note=urgent, on_call=int(bool(tx.get("on_call"))),
    )


def _tx_reasons(row: dict, anomaly: bool) -> list[str]:
    ratio = row["amount"] / max(row["avg_amount"], 1)
    reasons = []
    if ratio >= 3:
        reasons.append(f"Số tiền gấp {ratio:.1f} lần mức giao dịch trung bình của bạn.")
    if row["hour"] >= 23 or row["hour"] <= 5:
        reasons.append(f"Giao dịch vào khung giờ khuya ({row['hour']}h) – khung giờ kẻ gian hay hối thúc nạn nhân.")
    if row["new_recipient"]:
        reasons.append("Người nhận chưa từng giao dịch trước đây.")
    if row["recipient_age_days"] < 30:
        reasons.append(f"Tài khoản nhận mới mở ({row['recipient_age_days']} ngày) – dấu hiệu tài khoản 'tiền rác'.")
    if row["tx_last_24h"] >= 5:
        reasons.append(f"Có {row['tx_last_24h']} giao dịch trong 24 giờ qua – tần suất cao bất thường.")
    if row["new_device"]:
        reasons.append("Thực hiện trên thiết bị mới đăng nhập.")
    if row["location_change"]:
        reasons.append("Vị trí đăng nhập khác thường so với thói quen.")
    if row["urgent_note"]:
        reasons.append("Nội dung chuyển khoản mang tính khẩn cấp/phí/đầu tư/tạm giữ – thường gặp trong lừa đảo.")
    if row["on_call"]:
        reasons.append("Bạn đang trong cuộc gọi khi chuyển tiền – có thể đang bị người khác hướng dẫn, thao túng.")
    if anomaly:
        reasons.append("Mô hình Isolation Forest đánh giá giao dịch lệch khỏi hành vi bình thường.")
    return reasons


def score_transactions(txs: list[dict]) -> list[dict]:
    """Chấm điểm nhiều giao dịch cùng lúc (nhanh hơn gọi từng cái)."""
    if not txs:
        return []
    m = models()
    rows = [_tx_row(t) for t in txs]
    X = tx_frame(pd.DataFrame(rows))
    probs = m.tx_clf.predict_proba(X)[:, 1]
    isos = m.tx_iso.decision_function(X)
    out = []
    for tx, row, p, iso in zip(txs, rows, probs, isos):
        anomaly = bool(iso < 0)
        score = float(min(1.0, 0.85 * float(p) + (0.15 if anomaly else 0.0)))
        # Nội dung chuyển khoản khớp kịch bản lừa đảo (vd "phi nhan thuong", "nop thue nhan giai") → điểm sàn
        note_hits = match_text_rules(tx.get("note") or "") if tx.get("note") else []
        nfloor, nscen = scenario_floor({h["code"] for h in note_hits})
        if nscen:
            score = max(score, nfloor)
        lv, code = level_of(score)
        out.append({"score": round(score, 3), "level": lv, "level_code": code, "ml_probability": round(float(p), 3),
                    "anomaly": anomaly, "anomaly_score": round(float(iso), 3),
                    "signals": [{"message": f"Nội dung chuyển khoản khớp kịch bản: {n}", "evidence": tx.get("note") or ""} for n in nscen]
                               + [{"message": r, "evidence": ""} for r in _tx_reasons(row, anomaly)],
                    "scenarios": nscen})
    return out


def analyze_transaction(tx: dict):
    m = models()
    r = score_transactions([tx])[0]
    imp = m.tx_clf.feature_importances_
    return {
        "module": "fraud_detection", **r,
        "feature_importance": {k: round(float(v), 3) for k, v in sorted(zip(TX_FEATURES, imp), key=lambda x: -x[1])[:6]},
        "advice": TX_ADVICE[r["level_code"]],
    }


def _dedup(signals):
    seen, out = set(), []
    for s in signals:
        if s["message"] not in seen:
            seen.add(s["message"])
            out.append(s)
    return out
