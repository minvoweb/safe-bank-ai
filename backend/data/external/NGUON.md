# Dữ liệu bên ngoài (chỉ lấy một phần nhỏ)

| File | Nguồn | Giấy phép | Dùng để |
|---|---|---|---|
| sms_vn_sample.jsonl (1.000 tin) | [trannguyenthaituan/vietnamese_sms_dataset](https://huggingface.co/datasets/trannguyenthaituan/vietnamese_sms_dataset) – tin nhắn SMS THẬT tiếng Việt, nhãn 1 = rác/lừa đảo, 0 = hợp lệ (gồm cả tin khuyến mãi thật của nhà mạng) | CC BY 4.0 | huấn luyện (lấy ngẫu nhiên từ train.csv) |
| sms_vn_sample.jsonl (500 tin) | [wikiepeidia/vnphish-dataset](https://huggingface.co/datasets/wikiepeidia/vnphish-dataset) – tin nhắn lừa đảo tài chính tiếng Việt do mô hình ngôn ngữ viết từ cảnh báo công khai (dữ liệu tổng hợp) | CC BY-NC 4.0 (phi thương mại) | huấn luyện (benign = 0, còn lại = 1) |
| urls_sample.jsonl / urls_test.jsonl | [pirocheto/phishing-url](https://huggingface.co/datasets/pirocheto/phishing-url) (3.000 học + 1.500 kiểm tra) và URL trong SMS tiếng Việt thật ở trên | CC BY 4.0 | mô hình URL |
| urls_phishdb_sample.jsonl / urls_phishdb_test.jsonl | [Phishing.Database](https://github.com/mitchellkrogza/Phishing.Database) – URL phishing đang hoạt động, tổng hợp từ PhishTank, OpenPhish… (3.000 + 1.000; khi học chỉ dùng 1.500) | MIT | mô hình URL |
| phish_hosts.npy | Phishing.Database – phishing-domains-ACTIVE (324.738 tên miền, đã bỏ tên miền thuộc website phổ biến), lưu dạng băm | MIT | tra cứu ngoại tuyến |
| popular_domains.npy | [Chrome UX Report top lists](https://github.com/zakird/crux-top-lists) – 40.124 tên miền thuộc top 50.000 website (thay cho Tranco: tranco-list.eu bị chặn từ máy làm việc) | CC BY 4.0 | bằng chứng phụ "website phổ biến" |
| sms_vn_test.jsonl | test.csv (597 tin) + test.jsonl (220 tin) của 2 bộ trên | như trên | CHỈ để đánh giá, không huấn luyện |

Ảnh AI: mô hình [OwensLab/commfor-model-224](https://huggingface.co/OwensLab/commfor-model-224) (MIT), đánh giá trên một phần nhỏ
[CommunityForensics-Eval](https://huggingface.co/datasets/OwensLab/CommunityForensics-Eval) (CC BY-NC-SA 4.0).
