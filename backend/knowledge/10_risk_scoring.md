---
title: Hệ thống chấm điểm rủi ro
domains: [general]
---
# Hệ thống chấm điểm rủi ro

## Thang điểm 0–100
| Điểm | Mức trên giao diện | Ý nghĩa |
|---|---|---|
| 0–29 | Rủi ro thấp | Chưa phát hiện nhiều dấu hiệu bất thường |
| 30–59 | Cần xác minh | Có dấu hiệu cần xác minh |
| 60–79 | Rủi ro cao | Nhiều dấu hiệu rủi ro |
| 80–100 | Rủi ro rất cao | Dấu hiệu nghiêm trọng hoặc khớp dữ liệu đã xác minh |

## Cách SAFE BANK AI tính điểm
Điểm = lớn nhất của (a) 55% xác suất mô hình NLP + 45% điểm luật và (b) điểm sàn của kịch bản khớp. Không cộng điểm máy móc khi dấu hiệu trùng lặp.

## Điểm sàn theo tổ hợp dấu hiệu (đối chiếu kịch bản)
- Rất cao (≥80–85): xin OTP/mật khẩu/số thẻ; dụ cài ứng dụng lạ; yêu cầu chuyển tiền + mạo danh công an/ngân hàng/người thân.
- Cao (65–75): chuyển tiền + giữ bí mật; link lạ + mạo danh hoặc đe dọa; đầu tư lợi nhuận cao + nạp tiền; việc làm + nạp tiền; trúng thưởng + phí; vay + phí trước; mạo danh + đòi CCCD.
- Cần xác minh (30–59): 2–3 dấu hiệu riêng lẻ (gấp gáp, người lạ, tiền bạc) chưa thành kịch bản rõ ràng.

## Lưu ý
Đây là thang điểm thử nghiệm của nhóm, chưa phải mô hình đã được kiểm định. Cần hiệu chỉnh bằng dữ liệu thực tế và đo sai số (xem "Bộ kiểm thử thực tế" trên trang Cách hoạt động).
