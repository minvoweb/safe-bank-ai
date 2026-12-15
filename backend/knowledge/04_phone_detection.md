---
title: Phân tích số điện thoại và cuộc gọi
domains: [phone, call]
---
# Phân tích số điện thoại và cuộc gọi

## AI cần phân tích
- Số có đúng định dạng Việt Nam không (10 số, đầu số nhà mạng hợp lệ; đầu 012x, 016x cũ đã ngừng).
- Số quốc tế (+1, +855, +86...) gọi tự xưng cơ quan, ngân hàng trong nước là bất thường.
- Số có được nhiều người phản ánh không (lớp Cộng đồng báo cáo).
- Nội dung cuộc gọi có dấu hiệu giả danh không; có yêu cầu chuyển tiền hoặc cung cấp OTP không.
- Ngân hàng, cơ quan dùng tổng đài 1900/1800 hoặc số in trên thẻ, không dùng số di động cá nhân.

## Đặc thù cuộc gọi
- Cuộc gọi "không nói gì" có thể nhằm thu mẫu giọng nói để làm DeepVoice.
- Video call ngắn, mờ, viện cớ mạng yếu khi bị hỏi lại là dấu hiệu Deepfake.
- Kẻ gian thường không cho cúp máy, yêu cầu ra chỗ vắng, không kể với người thân.

## Văn bản từ ghi âm
Văn bản do máy nhận dạng giọng nói tạo ra thường không có dấu câu, có thể mất dấu tiếng Việt, đọc chữ viết tắt theo âm ("ô tê pê" = OTP, "xê vê vê" = CVV, "vê nê ai đi" = VNeID). Hệ thống đã được huấn luyện thêm với dữ liệu mô phỏng kiểu văn bản này.

## Xử lý an toàn
Cúp máy và tự gọi lại số tổng đài chính thức. Không đọc bất kỳ mã nào. Ghi lại số điện thoại, thời gian, nội dung để trình báo.
