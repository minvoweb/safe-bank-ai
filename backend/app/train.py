"""
Huấn luyện các mô hình Machine Learning của SAFE BANK AI.

Chạy:  python -m app.train      (trong thư mục backend/)
Kết quả: models/*.joblib và models/metrics.json (báo cáo kiểm thử).

Có thể chạy y hệt trên Google Colab (upload thư mục backend lên Colab rồi chạy).
Nếu có file dữ liệu thật trong data/ (sms_real.csv, calls_real.csv, urls_real.csv,
transactions_real.csv) cùng cấu trúc cột, chương trình sẽ tự gộp thêm vào dữ liệu giả lập.
"""
from __future__ import annotations

import json
import os
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from .data_gen import gen_call_dataset, gen_sms_dataset, gen_transaction_dataset, gen_url_dataset
from .features import normalize_text, url_features

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE, "models")
DATA_DIR = os.path.join(BASE, "data")

TX_FEATURES = ["amount_ratio", "log_amount", "hour", "is_night", "new_recipient", "recipient_age_days",
               "tx_last_24h", "new_device", "location_change", "urgent_note", "on_call"]


def tx_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame()
    out["amount_ratio"] = df["amount"] / df["avg_amount"].clip(lower=1)
    out["log_amount"] = np.log1p(df["amount"])
    out["hour"] = df["hour"]
    out["is_night"] = ((df["hour"] >= 23) | (df["hour"] <= 5)).astype(int)
    for c in ["new_recipient", "recipient_age_days", "tx_last_24h", "new_device", "location_change", "urgent_note", "on_call"]:
        out[c] = df[c]
    return out[TX_FEATURES]


def _maybe_merge(df: pd.DataFrame, name: str) -> pd.DataFrame:
    p = os.path.join(DATA_DIR, name)
    if os.path.exists(p):
        real = pd.read_csv(p)
        print(f"  + Gộp thêm {len(real)} dòng dữ liệu từ {name}")
        if "source" in df.columns and "source" not in real.columns:
            real["source"] = "real"
        return pd.concat([df, real[df.columns]], ignore_index=True)
    return df


def _metrics(y, pred, proba):
    return {
        "accuracy": round(accuracy_score(y, pred), 4),
        "precision": round(precision_score(y, pred), 4),
        "recall": round(recall_score(y, pred), 4),
        "f1": round(f1_score(y, pred), 4),
        "roc_auc": round(roc_auc_score(y, proba), 4),
        "confusion_matrix": confusion_matrix(y, pred).tolist(),
    }


def text_pipeline() -> Pipeline:
    return Pipeline([
        ("tfidf", FeatureUnion([
            ("word", TfidfVectorizer(preprocessor=normalize_text, ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
            ("char", TfidfVectorizer(preprocessor=normalize_text, analyzer="char_wb", ngram_range=(3, 5), min_df=3,
                                     sublinear_tf=True, max_features=30000)),
        ])),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ])


def _with_kb_examples(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Thêm các tin nhắn / cuộc gọi mẫu trích từ Knowledge Base (tài liệu người dùng bổ sung) làm dữ liệu lừa đảo."""
    import random as _r
    from .data_gen import stt_noise
    from .knowledge import load_examples
    ex = load_examples(kind)
    if not ex:
        return df
    rng = _r.Random(1)
    rows = []
    for t in ex:
        variants = [t] + ([stt_noise(t, rng) for _ in range(3)] if kind == "call" else [t.lower(), t])
        rows += [{"text": v, "label": 1, **({"source": "knowledge_base"} if "source" in df.columns else {})} for v in variants]
    print(f"  + Thêm {len(rows)} mẫu từ Knowledge Base ({len(ex)} câu gốc)")
    return pd.concat([df, pd.DataFrame(rows)], ignore_index=True)


EXT_DIR = os.path.join(DATA_DIR, "external")


def _with_external_sms(df: pd.DataFrame) -> pd.DataFrame:
    """Thêm một phần nhỏ dữ liệu tin nhắn tiếng Việt bên ngoài (xem data/external/NGUON.md): 1.000 SMS thật + 500 VNPhish."""
    p = os.path.join(EXT_DIR, "sms_vn_sample.jsonl")
    if not os.path.exists(p):
        return df
    ext = pd.read_json(p, lines=True)
    if "source" not in df.columns:
        ext = ext.drop(columns=["source"])
    print(f"  + Thêm {len(ext)} tin nhắn tiếng Việt từ bộ dữ liệu bên ngoài")
    return pd.concat([df, ext[df.columns]], ignore_index=True)


def evaluate_external_sms(pipe) -> dict | None:
    """Đo mô hình tin nhắn trên tập kiểm tra RIÊNG của 2 bộ dữ liệu bên ngoài (không dùng để huấn luyện)."""
    p = os.path.join(EXT_DIR, "sms_vn_test.jsonl")
    if not os.path.exists(p):
        return None
    te = pd.read_json(p, lines=True)
    out = {}
    for src, g in te.groupby("source"):
        proba = pipe.predict_proba(g["text"])[:, 1]
        m = _metrics(g["label"], (proba >= 0.5).astype(int), proba)
        out[src] = {k: m[k] for k in ("accuracy", "precision", "recall", "f1")} | {"n": int(len(g))}
    return out


def dataset_stats(df: pd.DataFrame) -> dict:
    st = {"total": int(len(df)), "scam": int(df["label"].sum()), "legit": int((df["label"] == 0).sum()),
          "avg_words": round(float(df["text"].str.split().str.len().mean()), 1)}
    if "source" in df.columns:
        st["by_source"] = {k: int(v) for k, v in df["source"].value_counts().items()}
    return st


def train_text(df: pd.DataFrame, name: str):
    Xtr, Xte, ytr, yte = train_test_split(df["text"], df["label"], test_size=0.2, random_state=0, stratify=df["label"])
    pipe = text_pipeline().fit(Xtr, ytr)
    proba = pipe.predict_proba(Xte)[:, 1]
    m = _metrics(yte, (proba >= 0.5).astype(int), proba)
    m.update(n_train=len(Xtr), n_test=len(Xte), model="TF-IDF (từ + ký tự) + Logistic Regression")
    joblib.dump(pipe, os.path.join(MODEL_DIR, f"{name}.joblib"))
    return m


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    report = {"trained_at": datetime.now().isoformat(timespec="seconds"), "note": "Dữ liệu giả lập (synthetic) – chỉ phục vụ demo"}

    print("1) Mô hình tin nhắn (AI Scam Checker)...")
    sdf = _with_external_sms(_with_kb_examples(_maybe_merge(gen_sms_dataset(), "sms_real.csv"), "sms"))
    report["sms"] = train_text(sdf, "sms_model")
    report["sms"]["data"] = dataset_stats(sdf)
    report["sms_external_test"] = evaluate_external_sms(joblib.load(os.path.join(MODEL_DIR, "sms_model.joblib")))

    print("2) Mô hình cuộc gọi (Trust Check)...")
    cdf = _with_kb_examples(_maybe_merge(gen_call_dataset(), "calls_real.csv"), "call")
    report["call"] = train_text(cdf, "call_model")
    report["call"]["data"] = dataset_stats(cdf)

    print("3) Mô hình đường link...")
    udf = _maybe_merge(gen_url_dataset(), "urls_real.csv")
    ext_files = [os.path.join(EXT_DIR, n) for n in ("urls_sample.jsonl", "urls_phishdb_sample.jsonl") if os.path.exists(os.path.join(EXT_DIR, n))]
    if ext_files:  # một phần nhỏ URL thật có nhãn (xem data/external/NGUON.md)
        # Phishing.Database chỉ lấy 1.500 URL để không lệch lớp (thử 0/1.000/1.500/3.000: 1.500 + cân bằng lớp ít báo nhầm nhất)
        ext = pd.concat([pd.read_json(p, lines=True).head(1500 if "phishdb" in p else None) for p in ext_files], ignore_index=True)
        print(f"  + Thêm {len(ext)} URL thật có nhãn từ bộ dữ liệu bên ngoài")
        udf = pd.concat([udf, ext[["url", "label"]]], ignore_index=True)
    X = np.array([url_features(u) for u in udf["url"]])
    Xtr, Xte, ytr, yte = train_test_split(X, udf["label"], test_size=0.2, random_state=0, stratify=udf["label"])
    rf = RandomForestClassifier(n_estimators=200, max_depth=10, min_samples_leaf=3, random_state=0, class_weight="balanced").fit(Xtr, ytr)
    proba = rf.predict_proba(Xte)[:, 1]
    report["url"] = _metrics(yte, (proba >= 0.5).astype(int), proba)
    report["url"].update(n_train=len(Xtr), n_test=len(Xte), model="Random Forest trên 12 đặc trưng URL")
    joblib.dump(rf, os.path.join(MODEL_DIR, "url_model.joblib"))
    te_files = [os.path.join(EXT_DIR, n) for n in ("urls_test.jsonl", "urls_phishdb_test.jsonl") if os.path.exists(os.path.join(EXT_DIR, n))]
    if te_files:
        te = pd.concat([pd.read_json(p, lines=True) for p in te_files], ignore_index=True)
        report["url_external_test"] = {}
        for src, g in te.groupby("source"):
            pr = rf.predict_proba(np.array([url_features(u) for u in g["url"]]))[:, 1]
            m = _metrics(g["label"], (pr >= 0.5).astype(int), pr)
            report["url_external_test"][src] = {k: m[k] for k in ("accuracy", "precision", "recall", "f1")} | {"n": int(len(g))}

    print("4) Mô hình giao dịch (Fraud Detection)...")
    tdf = _maybe_merge(gen_transaction_dataset(), "transactions_real.csv")
    X = tx_frame(tdf)
    Xtr, Xte, ytr, yte = train_test_split(X, tdf["label"], test_size=0.2, random_state=0, stratify=tdf["label"])
    clf = RandomForestClassifier(n_estimators=300, max_depth=10, class_weight="balanced", random_state=0).fit(Xtr, ytr)
    proba = clf.predict_proba(Xte)[:, 1]
    report["transaction"] = _metrics(yte, (proba >= 0.5).astype(int), proba)
    report["transaction"].update(n_train=len(Xtr), n_test=len(Xte),
                                 model="Random Forest (có giám sát) + Isolation Forest (phát hiện bất thường)")
    report["transaction"]["feature_importance"] = {
        k: round(float(v), 4) for k, v in sorted(zip(TX_FEATURES, clf.feature_importances_), key=lambda x: -x[1])}
    iso = IsolationForest(n_estimators=200, contamination=0.05, random_state=0).fit(Xtr[ytr == 0])
    joblib.dump({"clf": clf, "iso": iso}, os.path.join(MODEL_DIR, "tx_model.joblib"))

    print("5) Đánh giá trên bộ kiểm thử thực tế (câu chữ tự viết, không dùng để huấn luyện)...")
    from .evaluate import evaluate_realistic
    report["realistic"] = evaluate_realistic()

    with open(os.path.join(MODEL_DIR, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    for k in ["sms", "call", "url", "transaction"]:
        print(f"   {k:12s} acc={report[k]['accuracy']}  f1={report[k]['f1']}  auc={report[k]['roc_auc']}")
    r = report["realistic"]
    print(f"   bộ thực tế ({r['n']} câu): chỉ ML acc={r['ml_only']['accuracy']} recall={r['ml_only']['recall']}"
          f" | hệ thống đầy đủ acc={r['system']['accuracy']} recall={r['system']['recall']}")
    print("Đã lưu mô hình vào", MODEL_DIR)


if __name__ == "__main__":
    main()
