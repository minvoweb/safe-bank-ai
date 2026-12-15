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
from .train import MODEL_DIR, TX_FEATURES, main as train_main, tx_frame

LEVELS = [(0.35, "Rủi ro thấp", "low"), (0.65, "Cần xác minh", "medium"), (1.01, "Rủi ro cao", "high")]


def level_of(score: float):
    for th, vi, code in LEVELS:
        if score < th:
            return vi, code
    return "Rủi ro cao", "high"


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
             "Báo cáo tin nhắn lừa đảo qua đầu số 156 (tin nhắn rác) hoặc canhbao.khonggianmang.vn.",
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
             "Chặn số điện thoại và báo cáo cho nhà mạng."],
}

TX_ADVICE = {
    "low": ["Giao dịch có vẻ bình thường. Hãy kiểm tra lại tên người nhận trước khi xác nhận."],
    "medium": ["Tạm dừng giao dịch, xác minh người nhận qua một kênh khác (gọi điện trực tiếp, gặp mặt).",
               "Nếu đang có ai đó gọi điện hướng dẫn chuyển tiền, hãy cúp máy và suy nghĩ lại."],
    "high": ["NGỪNG GIAO DỊCH. Đây là mẫu hình thường gặp trong các vụ lừa đảo chuyển tiền.",
             "Không chuyển tiền cho tài khoản mới mở / không quen biết theo yêu cầu gấp.",
             "Liên hệ tổng đài ngân hàng để được hỗ trợ; nếu đã chuyển, yêu cầu tra soát ngay lập tức."],
}


def analyze_message(text: str, url: str | None = None):
    m = models()
    text = (text or "").strip()
    urls = extract_urls(text)
    if url:
        urls.insert(0, url.strip())
    urls = list(dict.fromkeys(urls))

    signals, safe_signals = [], []
    ml_prob, rule_s = 0.0, 0.0
    keywords: list[str] = []
    if text:
        ml_prob = float(m.sms.predict_proba([text])[0, 1])
        hits = match_text_rules(text, TEXT_RULES)
        safe = match_text_rules(text, SAFE_RULES)
        rule_s = _rule_score(hits + safe)
        signals += [{"message": h["message"], "evidence": h["evidence"]} for h in hits]
        safe_signals += [h["message"] for h in safe]
        keywords = top_keywords(m.sms, text) if ml_prob > 0.4 else []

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
    else:
        score = url_max
    score = float(max(0.0, min(1.0, score)))
    lv, code = level_of(score)
    return {
        "module": "scam_checker", "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "signals": _dedup(signals), "safe_signals": list(dict.fromkeys(safe_signals)),
        "keywords": keywords, "urls": url_results, "advice": SCAM_ADVICE[code],
    }


def analyze_call(transcript: str, caller: str | None = None):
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
    score = float(max(0.0, min(1.0, 0.55 * ml_prob + 0.45 * rule_s)))
    lv, code = level_of(score)
    impersonation = any(h["code"] in ("impersonate_bank", "authority") for h in hits) and code != "low"
    return {
        "module": "trust_check", "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "impersonation_suspected": impersonation,
        "signals": _dedup(signals), "safe_signals": [h["message"] for h in safe],
        "keywords": top_keywords(m.call, t) if ml_prob > 0.4 else [], "advice": CALL_ADVICE[code],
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
    for row, p, iso in zip(rows, probs, isos):
        anomaly = bool(iso < 0)
        score = float(min(1.0, 0.85 * float(p) + (0.15 if anomaly else 0.0)))
        lv, code = level_of(score)
        out.append({"score": round(score, 3), "level": lv, "level_code": code, "ml_probability": round(float(p), 3),
                    "anomaly": anomaly, "anomaly_score": round(float(iso), 3),
                    "signals": [{"message": r, "evidence": ""} for r in _tx_reasons(row, anomaly)]})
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
