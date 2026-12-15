---
title: Phân tích mã QR thanh toán
domains: [qr]
---
# Phân tích mã QR thanh toán

AI có thể kiểm tra:
- Nội dung được mã hóa trong QR (chuẩn VietQR/EMVCo: ngân hàng, số tài khoản, số tiền, nội dung, tên).
- Mã kiểm tra CRC: sai CRC nghĩa là mã đã bị sửa.
- Đường dẫn được nhúng: QR dẫn tới website thay vì thông tin chuyển khoản là đáng ngờ.
- Sự nhất quán giữa thông tin QR và nội dung giao dịch, tên cửa hàng.

## Thủ đoạn
- Dán QR giả đè lên QR thật của cửa hàng.
- Poster lãi suất ngân hàng giả kèm QR trên mạng xã hội.
- QR "nhận quà", "nhận tiền hoàn" dẫn tới web giả hoặc file cài đặt.
- QR "nộp phí xác minh hồ sơ" gửi qua Zalo.

## Xử lý an toàn
Sau khi quét, app ngân hàng hiện TÊN CHỦ TÀI KHOẢN thật: luôn đối chiếu trước khi bấm chuyển. Không quét QR không rõ nguồn gốc; không cài ứng dụng từ QR.
