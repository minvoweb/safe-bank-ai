# Đặc tả bộ dữ liệu – AI nhận diện website (SAFE BANK AI)

Mục tiêu: phân loại website thành **Hợp pháp / Đáng nghi / Lừa đảo**, và có trạng thái **Chưa đủ bằng chứng**
thay vì ép mọi website vào nhãn thật hoặc giả. Kết hợp URL, thông tin tên miền, nội dung trang và đặc điểm bảo mật
(không chỉ dựa vào ảnh giao diện).

## 1. Nhãn

| Nhãn | Ý nghĩa | Quy tắc gán trong hệ thống |
|---|---|---|
| 0 – Legitimate (Hợp pháp) | Website hợp pháp, có bằng chứng xác minh | Tên miền nằm trong danh sách tên miền chính thức đã biết (ngân hàng, cơ quan nhà nước `.gov.vn`, TMĐT lớn) **và** không có trong danh sách cảnh báo, điểm rủi ro < 25 |
| 1 – Suspicious (Đáng nghi) | Có dấu hiệu bất thường, cần kiểm tra | Điểm rủi ro ≥ 25 hoặc có ít nhất một dấu hiệu mức 2 trở lên (tên miền mới, nhái thương hiệu, SSL lỗi, ô nhập OTP/mật khẩu, chuyển hướng sang tên miền khác, không HTTPS…) |
| 2 – Phishing (Lừa đảo) | Website lừa đảo đã được xác minh | **Chỉ** khi có trong danh sách cảnh báo đã xác minh: Phishing.Database (PhishTank, OpenPhish…), OpenPhish trực tuyến, Google Safe Browsing (nếu có khóa), danh sách cảnh báo nội bộ |
| −1 – Chưa đủ bằng chứng | Không thấy bất thường nhưng cũng không xác minh được | Các trường hợp còn lại |

Lưu ý: HTTPS **không** có nghĩa là website thật; website không có trong danh sách phishing **không** có nghĩa là an toàn;
website phổ biến (top list) chỉ là bằng chứng phụ.

## 2. Trường dữ liệu (API trả về trong `dataset_row` của `/api/check/website`)

| Trường | Kiểu | Cách lấy |
|---|---|---|
| `url` | chuỗi | địa chỉ người dùng nhập (chuẩn hóa thêm `https://` nếu thiếu) |
| `domain` | chuỗi | tên miền gốc (registrable domain) |
| `ssl_status` | `valid_org` / `valid` / `invalid` / `no_https` | kết nối HTTPS trực tiếp, đọc chứng chỉ |
| `domain_age` | số ngày hoặc null | RDAP (tên miền `.vn` không có RDAP → null) |
| `first_cert_age` | số ngày hoặc null | crt.sh (nhật ký chứng chỉ công khai) |
| `brand_similarity` | 0–1 | độ giống tên miền với danh sách tên miền chính thức (kèm `brand_reference`) |
| `redirect_count`, `cross_domain_redirect` | số, đúng/sai | theo dõi chuyển hướng khi truy cập |
| `form_detected`, `sensitive_fields` | đúng/sai, danh sách | đọc HTML: ô mật khẩu, OTP, số thẻ, CVV, PIN; form gửi sang tên miền khác |
| `brand_mentioned` | chuỗi | thương hiệu ngân hàng/TMĐT được nhắc trong nội dung trang |
| `official_domain_match` | đúng/sai | khớp danh sách tên miền chính thức |
| `popular_top50k` | đúng/sai | Chrome UX Report top 50.000 |
| `in_phishing_feed` | đúng/sai | Phishing.Database (ngoại tuyến) |
| `label` | 0 / 1 / 2 / −1 | theo mục 1 |
| `evidence_source` | chuỗi | nguồn làm căn cứ cho nhãn |

Giá trị null = không tra được (hệ thống không đoán).

## 3. Nguồn dữ liệu

| Nguồn | Nhóm | Trạng thái trong bản demo |
|---|---|---|
| Phishing.Database (tổng hợp PhishTank, OpenPhish…) – MIT | Phishing | Đã dùng: 324.738 tên miền tra ngoại tuyến + 1.500 URL để học mô hình URL |
| Chrome UX Report top list – CC BY 4.0 | Benign (phổ biến) | Đã dùng thay cho Tranco (top 50.000) |
| pirocheto/phishing-url (Hugging Face) – CC BY 4.0 | Benign + Phishing | Đã dùng: 3.000 học, 1.500 kiểm tra |
| URL trong SMS tiếng Việt thật (vietnamese_sms_dataset) – CC BY 4.0 | Benign + Phishing | Đã dùng |
| OpenPhish feed | Phishing | Gọi trực tuyến khi kiểm tra (máy chủ) |
| Google Safe Browsing | Phishing / mã độc | Tùy chọn, cần `GOOGLE_SAFE_BROWSING_KEY` |
| PhishTank API, Tranco, Zenodo, Mendeley URL-Phish | | Chưa dùng: không tải được từ máy làm việc của nhóm (bị chặn mạng); có thể bổ sung sau bằng `scripts/build_web_feeds.py` |
| Tín nhiệm mạng, chongluadao.vn, PhishVN | Việt Nam | Chưa dùng: chưa có API / bộ dữ liệu công khai tải được; nên xin quyền truy cập |

## 4. Quy trình

Nguồn → tiền xử lý (lọc trùng, chuẩn hóa tên miền, bỏ tên miền thuộc website phổ biến khỏi danh sách phishing để tránh báo nhầm dịch vụ lưu trữ chung)
→ mô hình URL (Random Forest, 12 đặc trưng, cân bằng lớp) + kiểm tra trực tiếp (RDAP, SSL, chuyển hướng, nội dung) + danh sách cảnh báo
→ Risk Engine (bảng website) → nhãn 3 lớp + chưa đủ bằng chứng → kết quả cho người dùng (điểm rủi ro, dấu hiệu, nguồn bằng chứng, khuyến nghị).

Cập nhật danh sách: `python -m scripts.build_web_feeds phishing-domains-ACTIVE.txt crux-current.csv.gz phishing-links-ACTIVE.txt` rồi `python -m app.train`.

## 5. Kết quả đo (tập kiểm tra tách riêng, không dùng khi học)

| Tập kiểm tra | Mô hình URL trước | Sau khi học thêm |
|---|---|---|
| Phishing.Database (1.000 URL phishing) – tỷ lệ bắt | 65,8% | 86,8% |
| pirocheto/phishing-url (1.500 URL) – độ chính xác | 77,7% | 75,1% |
| URL trong SMS tiếng Việt thật (228 URL) – độ chính xác | 79,0% | 78,5% |

Mô hình URL chỉ là một tín hiệu phụ: khi chỉ mô hình nghi ngờ mà không có dấu hiệu cụ thể, hệ thống chỉ cộng điểm thấp.
