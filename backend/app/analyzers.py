"""Các bộ phân tích rủi ro: kết hợp mô hình ML + luật giải thích."""
from __future__ import annotations

import math
import os
import re
import time

import joblib
import numpy as np
import pandas as pd

from .features import (SAFE_RULES, TEXT_RULES, explain_url, extract_urls, match_text_rules, normalize_text,
                       url_features)
from . import intent, net, reputation
from .risk_engine import Risk, apply, level_of_points
from .train import MODEL_DIR, TX_FEATURES, main as train_main, tx_frame

# Thang điểm thống nhất (config/risk_weights.json): 0–24 thấp, 25–49 trung bình, 50–74 cao, 75–100 rất cao.
# Giao diện dùng 3 mức; từ 80 điểm hiển thị "Rủi ro rất cao" (vẫn thuộc mức "high").
def level_of(score: float):
    """Thang 4 mức thống nhất toàn site (đọc từ config/risk_weights.json): 0–24 / 25–49 / 50–74 / 75–100."""
    return level_of_points(score * 100)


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
    (0.85, lambda c: "otp" in c, "Xin mã OTP / mã xác thực để chiếm tài khoản"),
    (0.85, lambda c: "credentials" in c, "Đòi mật khẩu, số thẻ, CVV, mã PIN"),
    (0.85, lambda c: "remote_app" in c, "Dụ cài ứng dụng lạ / cấp quyền điều khiển điện thoại"),
    (0.85, lambda c: c & MONEY and c & {"authority"}, "Giả danh công an / viện kiểm sát yêu cầu chuyển tiền"),
    (0.8, lambda c: c & MONEY and c & {"family_emergency", "relative"}, "Giả danh người thân cần tiền gấp (có thể dùng Deepfake)"),
    (0.8, lambda c: c & MONEY and "impersonate_bank" in c, "Giả danh nhân viên ngân hàng yêu cầu chuyển tiền / đóng phí"),
    (0.75, lambda c: c & MONEY and "secrecy" in c, "Yêu cầu chuyển tiền và giữ bí mật"),
    (0.7, lambda c: "suspicious_link" in c and c & (IMPERSONATE | {"delivery_refund", "threat", "prize", "card_upgrade"}),
     "Gửi link / mã QR kèm mạo danh hoặc đe dọa (link giả mạo)"),
    (0.82, lambda c: "investment" in c and c & (MONEY | {"prize"}), "Lừa đảo đầu tư / lợi nhuận cao bất thường"),
    (0.8, lambda c: "job_scam" in c and c & MONEY, "Việc nhẹ lương cao, nạp tiền làm nhiệm vụ"),
    (0.8, lambda c: "prize" in c and c & MONEY, "Trúng thưởng / quà tặng nhưng phải đóng phí trước"),
    (0.8, lambda c: "customs_gift" in c and c & (MONEY | {"prize"}), "Quà từ nước ngoài bị “hải quan giữ”, đòi phí (lừa tình cảm)"),
    (0.8, lambda c: "pay_to_receive" in c, "Bắt nộp tiền trước mới được nhận thưởng / quà / tiền / khoản vay (lừa ứng trước phí)"),
    (0.65, lambda c: "shop_deposit" in c, "Mua hàng online bị đòi cọc / chuyển khoản trước"),
    (0.75, lambda c: "loan" in c and c & MONEY, "Hứa giải ngân khoản vay nhưng đòi phí trước"),
    (0.65, lambda c: "personal_id" in c and c & IMPERSONATE, "Mạo danh để thu thập CCCD / khuôn mặt"),
    (0.65, lambda c: "delivery_refund" in c and c & MONEY, "Giả shipper / sàn thương mại điện tử đòi phí, hoàn tiền"),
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


# Nhãn kịch bản NGẮN, THỐNG NHẤT cho mọi nơi hiển thị (ưu tiên thư viện kịch bản K01–K20, mã nội bộ không hiện ra ngoài)
SHORT_LABEL = {
    "K01": "Giả danh công an / viện kiểm sát", "K02": "“Bắt cóc online” – cô lập nạn nhân", "K03": "Giả danh nhân viên ngân hàng",
    "K04": "Tin nhắn mạo danh thương hiệu", "K05": "Giả người thân / bạn bè vay tiền gấp", "K06": "Giả giáo viên / y tế báo người thân cấp cứu",
    "K07": "Trúng thưởng nhưng phải nộp phí trước", "K08": "Quà từ nước ngoài bị “hải quan giữ”", "K09": "Việc nhẹ lương cao / làm nhiệm vụ",
    "K10": "Lừa đảo đầu tư / lợi nhuận cao bất thường", "K11": "Vay online đòi phí trước khi giải ngân", "K12": "Giả danh shipper / sàn thương mại điện tử",
    "K13": "Chuyển nhầm tiền rồi đòi lại", "K14": "Giả danh điện lực, nhà mạng, BHXH, thuế, cán bộ địa phương",
    "K15": "Dịch vụ “lấy lại tiền bị lừa”", "K16": "Thuê / mua / mượn tài khoản ngân hàng", "K17": "Mua bán online bị đòi cọc trước",
    "K18": "Tống tiền bằng ảnh / video nhạy cảm", "K19": "Cuộc gọi nháy máy từ số quốc tế", "K20": "Chiếm tài khoản mạng xã hội / Zalo",
}
_ASK = [("otp", "OTP", " xin mã OTP"), ("credentials", "mật khẩu", " xin mật khẩu / thông tin thẻ"), ("remote_app", "ứng dụng", " dụ cài ứng dụng lạ")]


def scenario_label(codes: set[str], scenarios: list[str], it: dict | None) -> str | None:
    """Một nhãn duy nhất cho kịch bản nghi ngờ."""
    m0 = (it or {}).get("matches") or []
    if m0 and float((it or {}).get("score") or 0) >= 0.4:
        lb = SHORT_LABEL.get(m0[0]["id"], m0[0]["title"])
    elif scenarios:
        return scenarios[0]
    else:
        return None
    for code, word, suffix in _ASK:
        if code in codes and word.lower() not in lb.lower():
            return lb + suffix
    return lb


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



def content_criteria(rk: Risk, text: str, crit_imp: str | None, crit_money: str | None, crit_otp: str | None,
                      crit_pressure: str | None, source: str):
    """Đọc nội dung (tin nhắn / lời kể cuộc gọi / thư) → tiêu chí chung. Trả (mã dấu hiệu, kịch bản)."""
    hits = {h["code"]: h for h in match_text_rules(text, TEXT_RULES)}
    codes = set(hits)
    floor, scen = scenario_floor(codes)

    def ev(*cs):
        return next((hits[c]["evidence"] for c in cs if c in hits), "")
    if crit_imp:
        imp = codes & {"impersonate_bank", "authority", "org_impersonation", "relative", "family_emergency"}
        if imp:
            c0 = sorted(imp)[0]
            rk.hit(crit_imp, 3, hits[c0]["message"], ev(c0), source=source)
        else:
            rk.checked(crit_imp, "Nội dung không thấy xưng danh tổ chức / người thân", source=source, tier="ai")
    if crit_otp:
        cr = codes & {"otp", "credentials", "remote_app", "card_upgrade"}
        if cr & {"otp", "credentials", "remote_app"}:
            c0 = next(c for c in ("otp", "credentials", "remote_app") if c in cr)
            rk.hit(crit_otp, 4, hits[c0]["message"], ev(c0), source=source)
            rk.emergency({"otp": "Có yêu cầu cung cấp mã OTP", "credentials": "Có yêu cầu mật khẩu / thông tin thẻ",
                          "remote_app": "Có yêu cầu cài ứng dụng / cấp quyền điều khiển máy"}[c0])
        elif cr:
            rk.hit(crit_otp, 2, hits["card_upgrade"]["message"], ev("card_upgrade"), source=source)
        else:
            rk.checked(crit_otp, "Không thấy yêu cầu OTP, mật khẩu, thông tin thẻ", source=source, tier="ai")
    if crit_money:
        money = codes & {"transfer", "fee_first", "pay_to_receive", "shop_deposit"}
        press = codes & {"urgent", "threat", "secrecy"}
        if money:
            c0 = sorted(money)[0]
            s = 4 if codes & {"fee_first", "pay_to_receive"} or (money and press) else 3
            rk.hit(crit_money, s, hits[c0]["message"], ev(c0), source=source)
        else:
            rk.checked(crit_money, "Không thấy yêu cầu chuyển tiền / nộp phí", source=source, tier="ai")
    if "authority" in codes and codes & {"transfer", "fee_first", "pay_to_receive"}:
        rk.emergency("Giả danh công an / cơ quan nhà nước yêu cầu chuyển tiền (cơ quan chức năng không bao giờ làm vậy)")
    if crit_pressure:
        press = codes & {"urgent", "threat", "secrecy"}
        if press:
            c0 = sorted(press)[0]
            rk.hit(crit_pressure, 4 if len(press) >= 2 else 3, hits[c0]["message"], ev(c0), source=source)
        else:
            rk.checked(crit_pressure, "Không thấy thúc ép / đe dọa", source=source, tier="ai")
    return codes, floor, scen


def _s_from(x: float) -> int:
    return 4 if x >= 0.8 else 3 if x >= 0.6 else 2 if x >= 0.4 else 1 if x >= 0.25 else 0




def _text_engine(kind: str, text: str, floor: float, scenarios: list[str], ml_prob: float, it: dict | None, has_safe: bool,
                 url_results: list[dict] | None = None, urls: list[str] | None = None, reps: dict | None = None) -> Risk:
    """AI Detection (luật + kịch bản + ý đồ + ML) → tiêu chí → Risk Engine cho tin nhắn / cuộc gọi."""
    rk = Risk(kind)
    src = "Bộ luật nhận diện + thư viện kịch bản"
    if text:
        content_criteria(rk, text, "impersonation", "money_request", "credential_request", "pressure", src)
        if floor > 0:
            s = _s_from(floor)
            if has_safe and s < 3:
                s = max(0, s - 1)
            if s:
                rk.hit("scenario", s, ("Khớp kịch bản: " + scenarios[0]) if scenarios else "Nhiều dấu hiệu lừa đảo xuất hiện cùng lúc.", "",
                       source=src, signal=False)
        if it and (it.get("score") or 0) >= 0.4:
            m0 = (it.get("matches") or [None])[0]
            rk.hit("scenario", _s_from(float(it["score"])),
                   "Phân tích ý đồ: giống kịch bản “" + (SHORT_LABEL.get(m0['id'], m0['title']) + "”" if m0 else (it.get("assessment") or it.get("reasoning", ""))[:160]),
                   "; ".join(it.get("evidence", [])[:1]), source=f"Phân tích ý đồ ({it.get('engine', 'luật')})", signal=False)
        if ml_prob >= 0.65:
            # Mô hình đã học thêm tin nhắn THẬT tiếng Việt (xem data/external/NGUON.md) → tin rất giống tin rác/lừa đảo thật
            # được nâng tới mức "trung bình" (S3 = 30 điểm), không bao giờ tự đẩy lên "cao".
            rk.hit("scenario", (3 if ml_prob >= 0.9 and kind == "message" else 2 if ml_prob >= 0.75 else 1),
                   f"Mô hình học máy đánh giá nội dung giống tin nhắn rác / lừa đảo đã biết ({ml_prob*100:.0f}%).", "",
                   source="Mô hình học máy (TF-IDF + Logistic Regression; dữ liệu giả lập + SMS thật tiếng Việt)", signal=False)
        lure = {h["code"] for h in match_text_rules(text, TEXT_RULES)} & {"job_scam", "prize", "investment", "loan", "customs_gift", "recovery_scam"}
        if lure and (rk.s_of("scenario") or 0) < 2:
            rk.hit("scenario", 2, "Có lời mời / mồi nhử thường gặp ở bước đầu của kịch bản lừa đảo (việc làm, trúng thưởng, đầu tư, vay) – chưa thấy bước đòi tiền.",
                   "", source=src, signal=False)
        votes = sum([bool(lure), floor >= 0.4, bool(it and (it.get("score") or 0) >= 0.4), ml_prob >= 0.85])
        if votes >= 2 and (rk.s_of("scenario") or 0) < 3:
            rk.hit("scenario", 3, "Các bộ phát hiện độc lập (bộ luật, phân tích ý đồ, mô hình học máy) cùng nhận định nội dung giống kịch bản lừa đảo.", "",
                   source="Tổng hợp nhiều bộ phát hiện", signal=False)
    if text and (rk.s_of("scenario") or 0) >= 4 and (rk.s_of("money_request") or 0) == 3:
        rk.hit("money_request", 4, "Yêu cầu chuyển tiền nằm trong một kịch bản lừa đảo đã biết.", "", source=src, signal=False)
    if text and (rk.s_of("scenario") or 0) >= 4 and (rk.s_of("money_request") or 0) >= 3:
        from .risk_engine import config as _cfg
        rk.floor(_cfg().get("floors", {}).get("scenario_money", 60),
                 "Khớp trọn một kịch bản lừa đảo đã biết và có yêu cầu chuyển / nạp tiền")
    if rk.s_of("scenario") is None and text:
        rk.checked("scenario", "Không khớp kịch bản lừa đảo nào", source=src, tier="ai")
    if not text:
        for c in ("scenario", "impersonation", "money_request", "credential_request", "pressure"):
            rk.unknown(c, "Chưa có nội dung.")
    if kind == "message":
        if url_results:
            for u in url_results:
                p = u["score"]
                if p >= 0.3:
                    # Chỉ có mô hình URL nghi ngờ (không có dấu hiệu cụ thể nào) → tối đa mức 1: tránh báo nhầm link thật ít gặp
                    lvl = (3 if p >= 0.75 else 2 if p >= 0.5 else 1) if u["reasons"] else 1
                    rk.hit("malicious_link", lvl, (u["reasons"] or ["Mô hình URL đánh giá đáng ngờ"])[0], u["url"],
                           source="Phân tích URL (cấu trúc, tên miền, mô hình URL)", tier="technical" if u["reasons"] else "ai", signal=False)
            for u in (urls or [])[:3]:
                for r in (reps or {}).get(u, []):
                    if r.get("listed"):
                        rk.hit("malicious_link", 4, f"Link bị {r['source']} cảnh báo: {r['result']}.", u, source=r["source"], tier="expert",
                               updated_at=r.get("updated_at"))
                        rk.emergency("Có đường link nằm trong danh sách phishing/mã độc")
            if rk.s_of("malicious_link") is None:
                rk.checked("malicious_link", "Link không có dấu hiệu đáng ngờ", source="Phân tích URL")
            if (rk.s_of("impersonation") or 0) >= 3 and (rk.s_of("malicious_link") or 0) >= 2 and (rk.s_of("scenario") or 0) < 3:
                rk.hit("scenario", 3, "Mạo danh tổ chức kèm đường link đáng ngờ – kịch bản phishing thường gặp.", url_results[0]["url"],
                       source="Bộ luật nhận diện + thư viện kịch bản", signal=False)
        else:
            rk.checked("malicious_link", "Không có đường link", source="Phân tích nội dung")
    return rk


MSG_LIMITS = ["AI phân tích dấu hiệu trong nội dung, KHÔNG kết luận người gửi là kẻ lừa đảo.",
              "Trọng số cho tin nhắn / cuộc gọi là đề xuất của nhóm (đặc tả gốc chỉ có 6 đối tượng) – cần chuyên gia hiệu chỉnh.",
              "Mô hình học máy được huấn luyện trên dữ liệu giả lập, chỉ là một nguồn phụ (độ tin cậy thấp)."]


# Chờ mô hình ngôn ngữ (Groq) tối đa bấy nhiêu giây; quá hạn thì dùng phân tích ý đồ bằng luật (không chặn người dùng)
LLM_BUDGET = float(os.getenv("LLM_BUDGET_SECONDS", "8"))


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
             "Phản ánh: gọi 156 hoặc nhắn tin S [số gửi] [nội dung] tới 5656 (đầu số của Bộ TT&TT) (xem hướng dẫn mới nhất tại nospam.vncert.vn); tra cứu tên miền lừa đảo tại tinnhiemmang.vn/website-lua-dao.",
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
             "Chặn số và phản ánh: gọi 156 hoặc nhắn LD [số gọi] [nội dung] tới 5656 (đầu số của Bộ TT&TT) (xem hướng dẫn mới nhất tại nospam.vncert.vn)."],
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
    from .lookup import domain_signals  # tránh import vòng
    # Tra cứu chậm (Groq, RDAP, danh tiếng URL) chạy song song ngay từ đầu, trong lúc chấm bằng luật / ML
    t_start = time.perf_counter()
    fut_it = net.submit(intent.analyze, text, "message", use_llm) if text else None
    hosts = {u: (u.split("//")[-1].split("/")[0].split("@")[-1].split(":")[0]).lower() for u in urls[:5]}
    net_res = net.parallel({**{("ds", u): (lambda h=h: domain_signals(h)) for u, h in hosts.items()},
                            **{("rep", u): (lambda u=u: reputation.check(u)) for u in urls[:3]}}, budget=6) if urls else {}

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
        ds, dsig, dsafe = net_res.get(("ds", u)) or (0.0, [], [])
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
    it = (net.result(fut_it, max(0.1, LLM_BUDGET - (time.perf_counter() - t_start))) or intent.rule_intent(text)) if text else None
    legacy = float(max(0.0, min(1.0, _merge_intent(score, it))))
    reps = {u: net_res.get(("rep", u)) or [] for u in urls[:3]}
    rk = _text_engine("message", text, floor, scenarios, ml_prob, it, bool(text and safe_signals), url_results, urls, reps)
    res = {
        "module": "scam_checker", "intent": it, "legacy_score": round(legacy, 3),
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "signals": _dedup(signals), "safe_signals": list(dict.fromkeys(safe_signals)),
        "keywords": keywords, "urls": url_results,
        "scenarios": scenarios, "scenario_floor": round(floor, 2), "labels": labels_of({h["code"] for h in hits}) if text else [],
        "scenario_label": scenario_label({h["code"] for h in hits}, scenarios, it) if text else None,
    }
    return apply(res, rk.result(None, None, MSG_LIMITS), SCAM_ADVICE)


def analyze_call(transcript: str, caller: str | None = None, use_llm: bool = False):
    m = models()
    t = (transcript or "").strip()
    ml_prob = float(m.call.predict_proba([t])[0, 1])
    hits = match_text_rules(t, TEXT_RULES)
    safe = match_text_rules(t, SAFE_RULES)
    rule_s = _rule_score(hits + safe)
    signals = [{"message": h["message"], "evidence": h["evidence"]} for h in hits]
    mobile_claim = False
    if caller:
        c = re.sub(r"\D", "", caller)
        if c and not (c.startswith("1900") or c.startswith("1800") or len(c) <= 5):
            if any(h["code"] in ("impersonate_bank", "authority") for h in hits):
                signals.append({"message": "Người gọi xưng là ngân hàng/cơ quan nhưng dùng số di động cá nhân, không phải tổng đài 1900/1800.",
                                "evidence": caller})
                rule_s = min(1.0, rule_s + 0.15)
                mobile_claim = True
    floor, scenarios = scenario_floor({h["code"] for h in hits})
    if safe and floor < 0.6:
        floor = max(0.0, floor - 0.1)
    score = float(max(0.0, min(1.0, max(0.55 * ml_prob + 0.45 * rule_s, floor))))
    it = (net.result(net.submit(intent.analyze, t, "call", use_llm), LLM_BUDGET) or intent.rule_intent(t)) if t else None
    legacy = float(min(1.0, _merge_intent(score, it)))
    rk = _text_engine("call", t, floor, scenarios, ml_prob, it, bool(safe))
    if mobile_claim:
        rk.hit("impersonation", 3, "Người gọi xưng là ngân hàng/cơ quan nhưng dùng số di động cá nhân, không phải tổng đài 1900/1800.", caller or "",
               source="Đối chiếu số gọi đến", tier="technical", signal=False)
    res = {
        "module": "trust_check", "intent": it, "legacy_score": round(legacy, 3),
        "ml_probability": round(ml_prob, 3), "rule_score": round(rule_s, 3),
        "signals": _dedup(signals), "safe_signals": [h["message"] for h in safe],
        "keywords": top_keywords(m.call, t) if ml_prob > 0.4 else [],
        "scenarios": scenarios, "scenario_floor": round(floor, 2), "labels": labels_of({h["code"] for h in hits}),
        "scenario_label": scenario_label({h["code"] for h in hits}, scenarios, it),
    }
    res = apply(res, rk.result(None, None, MSG_LIMITS + ["Số hiển thị khi gọi đến có thể bị giả mạo (caller ID spoofing)."]), CALL_ADVICE)
    res["impersonation_suspected"] = bool(rk.s_of("impersonation")) and res["level_code"] != "low"
    return res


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
