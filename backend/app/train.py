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
    report["sms"] = train_text(_maybe_merge(gen_sms_dataset(), "sms_real.csv"), "sms_model")

    print("2) Mô hình cuộc gọi (Trust Check)...")
    report["call"] = train_text(_maybe_merge(gen_call_dataset(), "calls_real.csv"), "call_model")

    print("3) Mô hình đường link...")
    udf = _maybe_merge(gen_url_dataset(), "urls_real.csv")
    X = np.array([url_features(u) for u in udf["url"]])
    Xtr, Xte, ytr, yte = train_test_split(X, udf["label"], test_size=0.2, random_state=0, stratify=udf["label"])
    rf = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=0).fit(Xtr, ytr)
    proba = rf.predict_proba(Xte)[:, 1]
    report["url"] = _metrics(yte, (proba >= 0.5).astype(int), proba)
    report["url"].update(n_train=len(Xtr), n_test=len(Xte), model="Random Forest trên 12 đặc trưng URL")
    joblib.dump(rf, os.path.join(MODEL_DIR, "url_model.joblib"))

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

    with open(os.path.join(MODEL_DIR, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    for k in ["sms", "call", "url", "transaction"]:
        print(f"   {k:12s} acc={report[k]['accuracy']}  f1={report[k]['f1']}  auc={report[k]['roc_auc']}")
    print("Đã lưu mô hình vào", MODEL_DIR)


if __name__ == "__main__":
    main()
