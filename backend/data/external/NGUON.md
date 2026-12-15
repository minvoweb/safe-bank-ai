# Dữ liệu bên ngoài (chỉ lấy một phần nhỏ)

| File | Nguồn | Giấy phép | Dùng để |
|---|---|---|---|
| sms_vn_sample.jsonl (1.000 tin) | [trannguyenthaituan/vietnamese_sms_dataset](https://huggingface.co/datasets/trannguyenthaituan/vietnamese_sms_dataset) – tin nhắn SMS THẬT tiếng Việt, nhãn 1 = rác/lừa đảo, 0 = hợp lệ (gồm cả tin khuyến mãi thật của nhà mạng) | CC BY 4.0 | huấn luyện (lấy ngẫu nhiên từ train.csv) |
| sms_vn_sample.jsonl (500 tin) | [wikiepeidia/vnphish-dataset](https://huggingface.co/datasets/wikiepeidia/vnphish-dataset) – tin nhắn lừa đảo tài chính tiếng Việt do mô hình ngôn ngữ viết từ cảnh báo công khai (dữ liệu tổng hợp) | CC BY-NC 4.0 (phi thương mại) | huấn luyện (benign = 0, còn lại = 1) |
| sms_vn_test.jsonl | test.csv (597 tin) + test.jsonl (220 tin) của 2 bộ trên | như trên | CHỈ để đánh giá, không huấn luyện |

Ảnh AI: mô hình [OwensLab/commfor-model-224](https://huggingface.co/OwensLab/commfor-model-224) (MIT), đánh giá trên một phần nhỏ
[CommunityForensics-Eval](https://huggingface.co/datasets/OwensLab/CommunityForensics-Eval) (CC BY-NC-SA 4.0).
