"""Đánh giá trên bộ kiểm thử 'thực tế' (data/bo_kiem_thu_thuc_te.jsonl).

Bộ này gồm câu chữ nhóm tự viết theo kịch bản lừa đảo đã được cơ quan chức năng cảnh báo
và các tình huống bình thường dễ bị cảnh báo nhầm, viết theo văn nói / văn bản nhận dạng giọng nói.
Không dùng để huấn luyện, chỉ để đo: mô hình ML đơn thuần so với hệ thống đầy đủ (ML + luật + đối chiếu kịch bản).
"""
from __future__ import annotations

import json
import os

from sklearn.metrics import accuracy_score, precision_score, recall_score

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "bo_kiem_thu_thuc_te.jsonl")


def load_cases() -> list[dict]:
    with open(DATA, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _m(y, pred):
    return {"accuracy": round(accuracy_score(y, pred), 4), "precision": round(precision_score(y, pred, zero_division=0), 4),
            "recall": round(recall_score(y, pred, zero_division=0), 4)}


def evaluate_realistic() -> dict:
    from . import analyzers
    analyzers._models = None  # nạp lại mô hình vừa huấn luyện
    m = analyzers.models()
    from .features import normalize_text
    from .knowledge import load_examples
    kb = {normalize_text(t)[:60] for t in load_examples("sms") + load_examples("call")}
    all_cases = load_cases()
    # bỏ các câu trùng với mẫu đã đưa vào huấn luyện từ Knowledge Base để tránh "học thuộc đề"
    cases = [c for c in all_cases if normalize_text(c["text"])[:60] not in kb]
    y, ml_pred, sys_pred, misses = [], [], [], []
    for c in cases:
        if c["kind"] == "call":
            p = float(m.call.predict_proba([c["text"]])[0, 1])
            r = analyzers.analyze_call(c["text"])
        else:
            p = float(m.sms.predict_proba([c["text"]])[0, 1])
            r = analyzers.analyze_message(c["text"])
        # "bắt được" = hệ thống đưa ra cảnh báo (Cần xác minh trở lên); bình thường = Rủi ro thấp
        y.append(c["label"])
        ml_pred.append(int(p >= 0.5))
        sp = int(r["level_code"] != "low")
        sys_pred.append(sp)
        if sp != c["label"]:
            misses.append({"text": c["text"][:90], "label": c["label"], "level": r["level"], "score": r["score"]})
    return {"n": len(cases), "excluded_overlap": len(all_cases) - len(cases), "scam": sum(y), "legit": len(y) - sum(y), "ml_only": _m(y, ml_pred), "system": _m(y, sys_pred),
            "misses": misses,
            "note": "Bộ kiểm thử nhỏ, do nhóm tự viết theo kịch bản đã công bố; dùng để so sánh, chưa phải kiểm định thực tế."}
