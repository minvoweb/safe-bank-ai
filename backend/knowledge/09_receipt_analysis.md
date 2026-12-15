---
title: Phân tích ảnh hóa đơn chuyển khoản và ảnh AI
domains: [image, bill]
---
# Phân tích ảnh hóa đơn chuyển khoản

## Ba câu hỏi phải tách riêng
1. Ảnh có dấu hiệu được tạo bằng AI không?
2. Ảnh có dấu hiệu bị chỉnh sửa không?
3. Giao dịch chuyển tiền có thực sự xảy ra không?
Ba câu hỏi này khác nhau. Ảnh tạo bằng AI không nhất thiết dùng để lừa đảo; ảnh giả rất tinh vi có thể không bị công cụ phát hiện. Chỉ xác minh qua hệ thống ngân hàng mới xác nhận được giao dịch thực tế.

## Dấu hiệu bill giả bằng AI hoặc chỉnh sửa
- Chữ viết, ký tự: chữ méo, nhòe, sai dấu tiếng Việt; khoảng cách ký tự không đều; chữ số không nhất quán; tên ngân hàng, tên người nhận sai.
- Bố cục: thành phần không thẳng hàng; khoảng cách giữa các mục không đều; cỡ chữ không thống nhất; logo, biểu tượng sai thiết kế.
- Thông tin mâu thuẫn: số tiền không thống nhất giữa các vị trí (bằng số và bằng chữ); tên người nhận khác nội dung; ngày giờ không hợp lý; thiếu hoặc trùng thông tin.
- Hình ảnh: vùng có độ nét khác nhau; viền chữ biến dạng; nền và chữ có mức nhiễu không đồng nhất. Ảnh chụp màn hình thật có nền một màu tuyệt đối; ảnh do AI vẽ "giả màn hình" có nhiễu li ti trên nền.
- Metadata: thiết bị tạo ảnh, phần mềm chỉnh sửa (Photoshop, PicsArt, Canva), thời gian xuất file, dấu nguồn gốc C2PA. Metadata có thể bị xóa hoặc thay đổi.

## Bảng tiêu chí R01–R10
| Mã | Tiêu chí | Dữ liệu cần kiểm tra |
|---|---|---|
| R01 | Văn bản | OCR, ký tự, lỗi chính tả |
| R02 | Bố cục | Căn lề, khoảng cách, tỷ lệ |
| R03 | Số tiền | Nhất quán giữa các vị trí, bằng số và bằng chữ |
| R04 | Người nhận | Tên người thụ hưởng |
| R05 | Thời gian | Ngày giờ giao dịch |
| R06 | Mã giao dịch | Tính đầy đủ và nhất quán |
| R07 | Logo | Mức độ phù hợp với ngân hàng |
| R08 | Hình ảnh | Nhiễu, biến dạng, bất thường cục bộ |
| R09 | Metadata | Thông tin nguồn gốc file |
| R10 | Xác minh thực tế | Đối chiếu giao dịch ngân hàng |

## Quy trình
Người dùng tải ảnh → OCR trích xuất (tên, số tiền, thời gian, ngân hàng) → phân tích hình ảnh (bố cục, ký tự, nhiễu, ELA) → đối chiếu nhất quán giữa các trường → trả kết quả, giải thích dấu hiệu và mức độ tin cậy.
Không nên chỉ dùng một mô hình AI Vision để kết luận ảnh thật hay giả; cần kết hợp OCR, Computer Vision, Image Forensics, EXIF Parser và (nếu được ngân hàng cấp quyền) Banking API.

## Quy tắc trả lời
AI chỉ được kết luận ảnh "có dấu hiệu chỉnh sửa hoặc bất thường". Không thể xác nhận tiền đã vào tài khoản chỉ bằng ảnh. Khuyến nghị: không giao hàng/không xác nhận chỉ dựa vào ảnh; mở ứng dụng ngân hàng của chính mình kiểm tra lịch sử biến động số dư.

## Dữ liệu nên thu thập để huấn luyện riêng
100 ảnh hóa đơn hợp lệ được phép sử dụng; 100 ảnh có dấu hiệu chỉnh sửa; 100 ảnh do AI tạo; 50 ảnh nén/chụp lại/giảm chất lượng; 50 ảnh không phải hóa đơn nhưng tương tự. Gắn nhãn nguồn gốc và mức xác minh rõ ràng.
