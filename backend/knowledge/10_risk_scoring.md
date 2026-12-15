---
title: Hệ thống chấm điểm rủi ro (Risk Engine)
domains: [general]
---
# Hệ thống chấm điểm rủi ro (Risk Engine)

## Thang điểm 0–100
| Điểm | Mức trên giao diện | Ý nghĩa |
|---|---|---|
| 0–24 | Rủi ro thấp | Chưa phát hiện dấu hiệu đáng kể |
| 25–49 | Rủi ro trung bình | Có dấu hiệu cần xác minh thêm |
| 50–74 | Rủi ro cao | Có nhiều dấu hiệu đáng ngờ |
| 75–100 | Rủi ro rất cao | Có bằng chứng hoặc nhiều tín hiệu nghiêm trọng |

## Công thức
R = Σ Wᵢ × Sᵢ / 4. Wᵢ là trọng số (%) của tiêu chí, Sᵢ là mức độ 0–4 (0 không phát hiện, 1 yếu, 2 trung bình, 3 mạnh, 4 được xác minh rõ ràng).
Tiêu chí không có dữ liệu được ghi "chưa xác định", không tính bằng 0; hệ thống báo thêm điểm tối đa có thể nếu các tiêu chí đó đều xấu.
Mỗi đối tượng (số điện thoại, số tài khoản, mã QR, website, mạng xã hội, email, tin nhắn, cuộc gọi) có bộ trọng số riêng trong file config/risk_weights.json.

## Ba thành phần
1. AI Detection: phát hiện và giải thích dấu hiệu (bộ luật, thư viện kịch bản, phân tích ý đồ, mô hình học máy).
2. Risk Engine: tính điểm theo trọng số đã công khai. AI không tự kết luận ai là lừa đảo.
3. Evidence Engine: lưu bằng chứng, nguồn, thời điểm và độ tin cậy.

## Cảnh báo khẩn cấp
Cảnh báo ngay, không chờ điểm đạt 75, khi có: yêu cầu OTP / mật khẩu / thông tin thẻ / cài ứng dụng điều khiển máy; đường link nằm trong danh sách phishing đã xác minh; giả danh công an, cơ quan nhà nước yêu cầu chuyển tiền hoặc chuyển vào tài khoản cá nhân.

## Độ tin cậy (hiển thị riêng, không nhân vào điểm)
Rất cao: xác nhận từ tổ chức chính thức hoặc nguồn an ninh mạng chuyên môn. Cao: dữ liệu kỹ thuật kiểm chứng được hoặc nhiều nguồn độc lập. Trung bình: nhiều phản ánh chưa xác minh. Thấp: một phản ánh đơn lẻ hoặc AI suy luận.

## Ba chiều xác minh
Hợp lệ (đúng định dạng, tồn tại) – Chính chủ (thuộc đúng người/tổ chức) – An toàn (có liên quan lừa đảo không). Mỗi chiều có 4 trạng thái: Đã xác minh / Cần xác minh / Có dấu hiệu lừa đảo / Không đủ dữ liệu. Không gộp thành "an toàn" khi các chiều mâu thuẫn: tên chủ tài khoản khớp nhưng có cảnh báo thì vẫn hiển thị cả hai.

## Lưu ý
Đây là bộ trọng số khởi tạo (MVP), cần hiệu chỉnh bằng tập dữ liệu đã được chuyên gia kiểm duyệt. Điểm số không phải xác suất lừa đảo.
