"""Tạo 2 danh sách tra cứu gọn cho trang Website (lưu dạng băm 64-bit để tiết kiệm RAM máy chủ 512 MB).

    python -m scripts.build_web_feeds <phishing-domains-ACTIVE.txt> <crux current.csv.gz> [<phishing-links-ACTIVE.txt>]

1. data/external/phish_hosts.npy  – tên miền phishing đang hoạt động (Phishing.Database, MIT, tổng hợp từ
   PhishTank, OpenPhish... và tự kiểm tra lại định kỳ). Bỏ các tên miền thuộc website phổ biến (vd. dịch vụ
   lưu trữ chung) để tránh báo nhầm.
2. data/external/popular_domains.npy – tên miền phổ biến (Chrome UX Report top list, CC BY 4.0, top 50.000).
   Phổ biến KHÔNG có nghĩa là an toàn, chỉ là bằng chứng phụ.
3. (tùy chọn) data/external/urls_phishdb_sample.jsonl – mẫu nhỏ URL phishing có đường dẫn để học mô hình URL.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import random
import sys

import numpy as np

from app.webcheck import registrable

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "external")
POPULAR_TOP = 50_000


def h64(s: str) -> int:
    return int.from_bytes(hashlib.sha1(s.encode()).digest()[:8], "little", signed=True)


def main(domains_path: str, crux_path: str, links_path: str | None = None) -> None:
    popular = set()
    with gzip.open(crux_path, "rt") as f:
        next(f)
        for line in f:
            origin, rank = line.rstrip().rsplit(",", 1)
            if int(rank) <= POPULAR_TOP:
                host = origin.split("://", 1)[-1].split("/")[0].split(":")[0].lower()
                popular.add(registrable(host))
    hosts, dropped = set(), 0
    with open(domains_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            d = line.strip().lower()
            if not d or d.startswith("#"):
                continue
            if registrable(d) in popular:
                dropped += 1
                continue
            hosts.add(d)
    np.save(os.path.join(OUT, "phish_hosts.npy"), np.unique(np.array([h64(x) for x in hosts], dtype=np.int64)))
    np.save(os.path.join(OUT, "popular_domains.npy"), np.unique(np.array([h64(x) for x in popular], dtype=np.int64)))
    print(f"phishing hosts: {len(hosts)} (bỏ {dropped} thuộc tên miền phổ biến), popular: {len(popular)}")
    if links_path:
        rnd = random.Random(16)
        links = []
        with open(links_path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                u = line.strip()
                if u.startswith(("http://", "https://")) and len(u) < 300 and "/" in u.split("://", 1)[1]:
                    host = u.split("://", 1)[1].split("/")[0].split(":")[0].lower()
                    if registrable(host) not in popular:
                        links.append(u)
        rnd.shuffle(links)
        with open(os.path.join(OUT, "urls_phishdb_sample.jsonl"), "w", encoding="utf-8") as f:
            for u in links[:3000]:
                f.write(json.dumps({"url": u, "label": 1, "source": "phishing_database"}) + "\n")
        with open(os.path.join(OUT, "urls_phishdb_test.jsonl"), "w", encoding="utf-8") as f:
            for u in links[3000:4000]:
                f.write(json.dumps({"url": u, "label": 1, "source": "phishing_database"}) + "\n")
        print(f"URL phishing mẫu: 3000 học + 1000 kiểm tra (từ {len(links)})")


if __name__ == "__main__":
    main(*sys.argv[1:4])
