"""
Sinh dữ liệu GIẢ LẬP (synthetic) để huấn luyện các mô hình demo của SAFE BANK AI.

Lưu ý: đây là dữ liệu mô phỏng dựa trên các kịch bản lừa đảo phổ biến đã được
cơ quan chức năng và ngân hàng cảnh báo công khai. Không chứa dữ liệu thật của
khách hàng. Nhóm có thể bổ sung dữ liệu thật/công khai vào thư mục data/ để
huấn luyện lại (xem README).
"""
from __future__ import annotations

import random
import re

import numpy as np
import pandas as pd

BANKS = ["Vietcombank", "VietinBank", "BIDV", "Agribank", "Techcombank", "MB Bank",
         "ACB", "VPBank", "Sacombank", "TPBank", "HDBank", "SHB"]
BANK_SHORT = ["vcb", "vietin", "bidv", "agri", "tcb", "mb", "acb", "vpb", "stb", "tpb", "hdb", "shb"]
AMOUNTS = ["500.000đ", "1.200.000đ", "2.500.000đ", "5.000.000đ", "10.000.000đ", "15.000.000đ",
           "3.750.000 VND", "20.000.000 VND", "850.000 VND", "50.000.000đ"]
NAMES = ["Nguyễn Văn An", "Trần Thị Bình", "Lê Minh Châu", "Phạm Quốc Dũng", "Hoàng Thu Hà",
         "Vũ Đức Huy", "Đặng Mai Lan", "Bùi Thanh Long", "Đỗ Ngọc Minh", "Ngô Phương Thảo"]
SHORTENERS = ["bit.ly", "tinyurl.com", "cutt.ly", "shorturl.at", "rb.gy", "t.ly"]
BAD_TLDS = [".xyz", ".top", ".club", ".online", ".site", ".info", ".vip", ".icu", ".cc", ".live"]
LEGIT_DOMAINS = ["vietcombank.com.vn", "vietinbank.vn", "bidv.com.vn", "agribank.com.vn",
                 "techcombank.com", "mbbank.com.vn", "acb.com.vn", "vpbank.com.vn",
                 "sacombank.com.vn", "tpb.vn", "shopee.vn", "tiki.vn", "chinhphu.vn",
                 "dichvucong.gov.vn", "vnexpress.net", "momo.vn", "zalopay.vn", "google.com",
                 "facebook.com", "youtube.com", "thuvienphapluat.vn", "evn.com.vn"]


def _pick(xs):
    return random.choice(xs)


def _fake_url(scam: bool) -> str:
    if not scam:
        d = _pick(LEGIT_DOMAINS)
        path = _pick(["", "/", "/khuyen-mai", "/tin-tuc", "/ca-nhan", "/lien-he", "/uu-dai-thang-12"])
        return f"https://{d}{path}"
    b = _pick(BANK_SHORT)
    style = random.randint(0, 6)
    if style == 0:
        return f"http://{b}-xacthuc{_pick(BAD_TLDS)}/login"
    if style == 1:
        return f"https://{_pick(SHORTENERS)}/{''.join(random.choices('abcdefghijkXYZ0123456789', k=6))}"
    if style == 2:
        return f"http://{random.randint(10,250)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}/{b}/otp"
    if style == 3:
        return f"https://{b}.com.vn-capnhat{_pick(BAD_TLDS)}/verify?id={random.randint(1000,9999)}"
    if style == 4:
        return f"http://{_pick(['vietcornbank','vietconbank','techcombnk','bidv-vn','mbbank-vn','agribankk'])}{_pick(['.com','.net','.vn.com','.xyz'])}/dang-nhap"
    if style == 5:
        return f"https://nhanqua-{b}{_pick(BAD_TLDS)}"
    return f"http://dichvucong-{_pick(['gov','vn','online'])}{_pick(BAD_TLDS)}/dinh-danh"


SCAM_SMS_TEMPLATES = [
    "Chúc mừng bạn đã trúng thưởng xe máy SH trong chương trình tri ân. Vui lòng chuyển {amount} phí thủ tục vào STK {acc} để nhận giải.",
    "chuc mung ban trung thuong {amount}, nop thue thu nhap ca nhan 10% vao stk {acc} de nhan giai nhe",
    "Quý khách may mắn nhận 1 iPhone tri ân, chỉ cần thanh toán phí vận chuyển {amount} trước khi giao.",
    "Bạn trúng vòng quay may mắn {amount}. Để rút thưởng cần nộp phí kích hoạt tài khoản nhận thưởng.",
    "Chúc mừng anh trúng giải đặc biệt chương trình bốc thăm. Liên hệ Zalo 09{d8} nộp phí nhận giải để nhận ngay.",
    "Kiện hàng quốc tế gửi cho bạn đang bị hải quan tạm giữ, cần đóng phí thông quan {amount} để nhận hàng.",
    "Em gửi quà từ Mỹ về cho anh có trang sức với đô la, hải quan bắt đóng phí {amount}, anh chuyển giúp em nhé.",
    "Hồ sơ vay {amount} đã duyệt. Vui lòng chuyển phí bảo hiểm khoản vay {amount2} trước để được giải ngân.",
    "Tài khoản nhận giải ngân bị sai, bạn chuyển {amount} để mở khóa khoản vay thì mới rút được.",
    "Bạn cần nạp thêm {amount} để hoàn thành nhiệm vụ, sau đó mới rút được tiền gốc và hoa hồng.",
    "Đơn hàng của bạn được hoàn {amount}. Chuyển trước phí xác nhận {amount2} vào STK {acc} để nhận lại tiền.",
    "Shop chỉ nhận cọc trước 50% vào tài khoản cá nhân {acc} mới gửi hàng, hàng giá rẻ số lượng có hạn.",
    "[{bank}] Tài khoản của quý khách đã bị tạm khóa do phát hiện đăng nhập bất thường. Vui lòng xác thực ngay tại {url} để tránh bị phong tỏa vĩnh viễn.",
    "{bank} thông báo: Quý khách được hoàn tiền {amount}. Truy cập {url} và nhập mã OTP để nhận tiền trong 24h.",
    "Chúc mừng quý khách đã trúng thưởng {amount} từ chương trình tri ân của {bank}. Nhận thưởng tại {url}",
    "[{bank}] Tài khoản của bạn sẽ bị khóa sau 24 giờ nếu không cập nhật sinh trắc học. Bấm vào {url} để cập nhật ngay.",
    "Mã OTP của bạn bị lỗi. Vui lòng cung cấp mã OTP vừa nhận cho nhân viên {bank} để hoàn tất xác minh.",
    "Bạn có một khoản vay {amount} đã được duyệt, không cần thế chấp, lãi 0%. Xác nhận tại {url}",
    "THÔNG BÁO: Thẻ ATM của quý khách sắp hết hạn. Vui lòng đăng nhập {url} để gia hạn, nếu không thẻ sẽ bị hủy.",
    "Cục Thuế thông báo bạn còn nợ thuế {amount}. Thanh toán gấp qua {url} để tránh bị xử lý theo pháp luật.",
    "Đơn hàng của bạn giao không thành công. Vui lòng thanh toán phí giao lại {amount} tại {url}",
    "Việc nhẹ lương cao, làm tại nhà 2-3 tiếng mỗi ngày, thu nhập {amount}/ngày. Liên hệ Zalo 09{d8} hoặc {url}",
    "Ban quản lý: Tài khoản định danh điện tử VNeID của bạn cần cập nhật mức 2. Cài ứng dụng tại {url}",
    "EVN thông báo: hộ gia đình bạn sẽ bị cắt điện hôm nay do chưa thanh toán. Liên hệ ngay 09{d8} để được hỗ trợ.",
    "Con đang bị tai nạn cấp cứu ở bệnh viện, cần chuyển gấp {amount} vào tài khoản {acc} để mổ. Đừng gọi lại, đang bận.",
    "Bạn được chọn tham gia nhận quà tri ân khách hàng. Vui lòng cung cấp số thẻ, ngày hết hạn và mã CVV để nhận quà.",
    "[{bank}] Phát hiện giao dịch {amount} đáng ngờ. Nếu không phải bạn, hủy giao dịch ngay tại {url}",
    "Tài khoản {bank} của bạn bị liên quan đến đường dây rửa tiền. Liên hệ cán bộ điều tra theo số 09{d8} ngay lập tức.",
    "Kính gửi khách hàng, để nâng hạn mức thẻ tín dụng lên {amount}, vui lòng đăng nhập {url} và xác nhận OTP.",
    "Nhắn tin xác nhận: Bạn vừa chuyển nhầm {amount} vào tài khoản của tôi, vui lòng chuyển lại gấp vào STK {acc}, không tôi báo công an.",
    "Ưu đãi độc quyền chỉ hôm nay! Đầu tư {amount} nhận lãi 30%/tháng, cam kết không rủi ro. Tham gia: {url}",
    "Shopee tuyển cộng tác viên chốt đơn, hoàn tiền 100% + hoa hồng. Nạp {amount} để bắt đầu nhiệm vụ tại {url}",
]

LEGIT_SMS_TEMPLATES = [
    "Đơn hàng {otp} đã hủy, {amount} được hoàn về ví điện tử của bạn. Bạn không cần thao tác gì thêm.",
    "Tiền hoàn {amount} cho đơn hàng bị hủy đã về tài khoản ShopeePay của bạn.",
    "Ngân hàng Chính sách xã hội thông báo khoản vay học sinh sinh viên kỳ này đã được giải ngân, chuyển thẳng vào tài khoản nhà trường.",
    "Thẻ của quý khách đã được phát hành. Vui lòng mang CCCD đến chi nhánh {bank} để nhận thẻ, không mất phí.",
    "Danh sách trúng thưởng chương trình khuyến mãi được niêm yết tại cửa hàng. Khách trúng giải mang CCCD tới quầy nhận thưởng, không thu phí.",
    "Chúc mừng bạn nhận voucher 50k, voucher đã được thêm vào ví ứng dụng, không cần thanh toán thêm gì.",
    "Mẹ chuyển tiền học phí cho con rồi nhé, con kiểm tra tài khoản xem.",
    "{bank}: Khoản vay của quý khách đã được giải ngân {amount} vào TK {acc4}. Kỳ trả đầu tiên ngày {date}.",
    "Kết quả quay số trúng thưởng tháng {month} được công bố tại quầy và website chính thức; người trúng giải không phải nộp bất kỳ khoản phí nào.",
    "Đơn hoàn tiền {amount} của bạn đã được xử lý, tiền sẽ về tài khoản trong 3-5 ngày làm việc. Bạn không cần thao tác thêm.",
    "Chị ơi em chuyển khoản tiền cọc thuê nhà tháng này rồi nha, chị kiểm tra giúp em.",
    "{bank}: TK {acc4} +{amount} lúc {time} ngày {date}. SD: {amount2}. ND: {name} chuyen tien",
    "{bank}: TK {acc4} -{amount} lúc {time}. SD: {amount2}. ND: Thanh toan hoa don dien",
    "Mã OTP của bạn là {otp}. Tuyệt đối KHÔNG cung cấp mã này cho bất kỳ ai, kể cả nhân viên ngân hàng.",
    "{bank} không bao giờ yêu cầu khách hàng cung cấp mật khẩu, mã OTP qua điện thoại hay tin nhắn. Hãy cảnh giác!",
    "Quý khách đã đăng ký thành công dịch vụ SMS Banking của {bank}. Chi tiết liên hệ tổng đài in trên thẻ.",
    "Mẹ ơi tối nay con về muộn, mẹ ăn cơm trước nhé.",
    "Chiều nay 3h họp nhóm ở thư viện nha mọi người, nhớ mang laptop.",
    "Đơn hàng {otp} của bạn đã được giao thành công. Cảm ơn bạn đã mua sắm!",
    "Lịch thi cuối kỳ môn Kinh tế vi mô vào 8h sáng thứ Hai, phòng B203.",
    "{bank} trân trọng thông báo lịch bảo trì hệ thống từ 23h00 đến 01h00 ngày {date}. Mong quý khách thông cảm.",
    "Cảm ơn quý khách đã sử dụng dịch vụ của {bank}. Lãi suất tiết kiệm 12 tháng hiện là 5,2%/năm, chi tiết tại quầy giao dịch.",
    "Anh ơi mai em gửi lại tiền ăn trưa hôm trước nhé, 85k.",
    "Bạn đã thanh toán thành công {amount} cho hóa đơn Internet tháng {month}.",
    "Nhắc lịch: khám răng định kỳ lúc 9h00 ngày {date} tại Nha khoa Sài Gòn.",
    "Giao hàng: Shipper sẽ giao đơn hàng cho bạn trong hôm nay, vui lòng để ý điện thoại.",
    "{bank}: Khoản vay của quý khách đến hạn thanh toán ngày {date}. Vui lòng thanh toán tại ứng dụng chính thức hoặc quầy giao dịch.",
    "Tối nay đi ăn lẩu không mấy đứa, quán cũ gần trường.",
    "Mã xác thực đăng nhập ứng dụng của bạn là {otp}, có hiệu lực trong 2 phút. Không chia sẻ mã này.",
    "Chúc mừng sinh nhật bạn! Chúc bạn tuổi mới thật nhiều niềm vui và thành công.",
    "{bank}: Thẻ của quý khách sắp hết hạn vào tháng {month}. Vui lòng đến chi nhánh gần nhất để được cấp thẻ mới.",
]

SCAM_CALL_TEMPLATES = [
    "alo chị ơi em bên chương trình tri ân khách hàng, chị may mắn trúng một chiếc xe máy, giờ chị chỉ cần đóng trước tiền thuế 10% là bên em giao xe tận nhà ạ.",
    "Dạ chúc mừng anh đã trúng giải nhất, phần thưởng {amount}, nhưng anh phải nộp phí nhận giải {amount2} vào tài khoản công ty trước thì bên em mới chuyển thưởng.",
    "Em là nhân viên bên công ty tài chính, hồ sơ vay của chị đã duyệt rồi nhưng chị phải chuyển trước phí bảo hiểm khoản vay {amount} thì mới giải ngân được.",
    "Anh ơi gói quà em gửi từ Anh về bị hải quan giữ rồi, trong đó có vàng với tiền mặt, anh đóng giúp phí thông quan {amount} để nhận nhé.",
    "Chị làm nhiệm vụ đến bước cuối rồi, giờ chị nạp thêm {amount} nữa thì hệ thống mới cho rút toàn bộ tiền gốc và hoa hồng.",
    "Alo, em là nhân viên ngân hàng {bank}. Hiện tài khoản của anh chị đang có giao dịch bất thường, em cần anh chị đọc mã OTP vừa gửi về điện thoại để hủy giao dịch ạ.",
    "Chào chị, tôi gọi từ phòng chăm sóc khách hàng {bank}. Thẻ tín dụng của chị được nâng hạn mức lên {amount}, chị chỉ cần đọc cho tôi số thẻ và mã CVV phía sau để kích hoạt.",
    "Đây là Công an quận {n}. Anh có liên quan đến một vụ án rửa tiền, yêu cầu anh chuyển toàn bộ số tiền trong tài khoản vào tài khoản tạm giữ của cơ quan điều tra để xác minh. Không được nói với ai.",
    "Em bên ngân hàng {bank}, hệ thống đang nâng cấp nên anh chị cần cài ứng dụng hỗ trợ từ đường link em gửi qua Zalo, sau đó cấp quyền điều khiển màn hình để em hướng dẫn.",
    "Chào anh, tài khoản của anh sẽ bị khóa trong 30 phút nữa nếu không xác minh. Anh vui lòng cung cấp tên đăng nhập và mật khẩu internet banking để bên em cập nhật ngay.",
    "Tôi là cán bộ Viện kiểm sát, chị đang bị điều tra. Chị phải giữ bí mật, không được cúp máy và làm theo hướng dẫn chuyển tiền vào tài khoản an toàn.",
    "Bên em là tổng đài {bank}, anh chị vừa trúng thưởng {amount}. Để nhận thưởng anh chị cần chuyển trước phí thuế {amount2} vào số tài khoản em đọc.",
    "Alo, mình gọi từ bộ phận thẻ của {bank}. Thẻ của bạn đang bị người khác sử dụng ở nước ngoài, bạn cần đọc ngay mã OTP để chúng tôi khóa thẻ khẩn cấp.",
    "Chị ơi em là nhân viên giao hàng, chị có đơn hàng cần xác nhận, chị đọc giúp em mã gồm 6 số vừa gửi về tin nhắn nhé.",
    "Chào anh, em là nhân viên ngân hàng hỗ trợ khoản vay. Hồ sơ của anh bị lỗi, anh cần chuyển {amount2} phí bảo hiểm khoản vay để giải ngân trong hôm nay, nếu không sẽ bị phạt.",
    "Bảo hiểm xã hội thông báo anh chị chưa đóng phí, sẽ bị chuyển hồ sơ sang tòa án. Vui lòng bấm phím 9 để gặp nhân viên và cung cấp số căn cước, số tài khoản.",
    "Em là nhân viên {bank}, để cập nhật sinh trắc học anh chị cần quay video khuôn mặt theo hướng dẫn và gửi qua Zalo cho em, kèm ảnh hai mặt căn cước.",
    "Anh ơi gấp lắm, anh chuyển ngay giúp em {amount}, chuyện này không được nói cho ai biết, trong vòng 10 phút nữa là không kịp đâu.",
    "Tôi gọi từ cục viễn thông, số điện thoại của chị sẽ bị khóa 2 chiều trong 2 giờ tới do chưa chuẩn hóa thông tin. Chị cung cấp số căn cước và mã OTP để giữ số.",
    # Bổ sung theo tài liệu "Tổng hợp các vụ lừa đảo qua mạng" (10 nhóm kịch bản, 2025–2026)
    "Tôi là cán bộ Cục Cảnh sát điều tra, dữ liệu căn cước của anh chưa đồng bộ, anh cài ứng dụng VNeID theo đường link tôi gửi rồi bật quyền trợ năng để tôi kiểm tra.",
    "Hồ sơ của chị liên quan đường dây ma túy, chị phải chuyển toàn bộ số dư sang tài khoản của cơ quan điều tra để chứng minh tiền sạch, xong sẽ hoàn lại. Không đủ tiền thì chị mở gói vay trên app.",
    "Mẹ ơi con bị tai nạn đang ở bệnh viện, mẹ chuyển gấp {amount} vào số tài khoản bạn con để đóng viện phí, đừng nói với bố nha mẹ.",
    "Alo chị phải mẹ bé {name} không, em là giáo viên chủ nhiệm, bé bị ngã đang cấp cứu, chị chuyển ngay {amount2} tiền mổ vào tài khoản bác sĩ.",
    "Anh ơi em đang kẹt tiền hàng, chuyển giúp em {amount2} vào số tài khoản này, chiều em trả, em đang họp không nghe máy được.",
    "Bên em là chuyên gia tài chính, anh vào nhóm kín đầu tư chứng khoán quốc tế, lợi nhuận 30% một tháng, cam kết không lỗ, nạp trước {amount2} là có lãi ngay.",
    "Chị ơi để rút được tiền lãi về tài khoản chị cần đóng thêm phí rút vốn và thuế thu nhập {amount2}, đóng xong là hệ thống mở khóa liền.",
    "Bên em tuyển cộng tác viên xử lý đơn hàng, mỗi đơn hoa hồng 15%, chị nạp {amount2} làm nhiệm vụ đầu tiên, năm phút sau hoàn tiền cả hoa hồng.",
    "Chúc mừng anh trúng xe máy trong chương trình tri ân khách hàng, anh chuyển {amount2} phí vận chuyển và thuế để nhận quà trong hôm nay.",
    "Em là shipper, đơn hàng của chị bị hoàn do sai địa chỉ, chị bấm vào đường link em gửi qua Zalo để cập nhật và thanh toán phí ship giúp em.",
    "Dạ em bên sàn thương mại điện tử, đơn hàng của anh bị lỗi thanh toán, anh vào link em gửi đăng nhập ngân hàng để nhận lại tiền hoàn.",
    "Bên em là điện lực, hộ nhà anh đang nợ cước tiền điện, nếu không thanh toán qua đường link trong hôm nay sẽ bị cắt điện.",
    "Anh có thông báo phạt nguội vi phạm giao thông, anh truy cập đường link để tra cứu và nộp phạt, quá hạn sẽ bị tước bằng lái.",
    "Em là nhân viên ngân hàng, hồ sơ vay {amount} của chị đã được duyệt lãi suất 0%, chị chuyển trước phí hồ sơ {amount2} để bên em giải ngân.",
    "Hôm qua em chuyển nhầm {amount2} vào tài khoản anh, anh trả lại giúp em qua đường link này vì tài khoản em chưa liên kết VNeID.",
    "Em là nhân viên bảo hiểm xã hội, chị cần cập nhật hồ sơ trên ứng dụng mới, chị tải app theo link và chụp hai mặt căn cước gửi qua Zalo.",
    "Nhà mạng thông báo sim của anh sắp bị khóa vì chưa chuẩn hóa thuê bao, anh đọc giúp em mã sáu số vừa gửi để giữ số.",
    "Em hỗ trợ kỹ thuật bên ngân hàng, điện thoại anh bị nhiễm mã độc, anh cài ứng dụng chia sẻ màn hình để em xử lý giúp.",
    "Chị ơi em là người mua hàng, em đã chuyển tiền rồi, chị bấm vào link này đăng nhập ngân hàng để nhận tiền nha.",
    "Anh quen em lâu rồi mà, em có gói hàng quà tặng gửi từ nước ngoài bị giữ ở hải quan, anh đóng giúp em phí thông quan {amount2}.",
]

LEGIT_CALL_TEMPLATES = [
    "dạ em là nhân viên ngân hàng {bank}, thẻ của chị đã làm xong, chị mang căn cước ra chi nhánh nhận thẻ giúp em, bên em không thu phí gì ạ.",
    "alo anh ơi em gọi từ cửa hàng, anh trúng giải khuyến mãi, anh mang hóa đơn với căn cước ra cửa hàng nhận quà nha, không mất phí gì đâu ạ.",
    "Alo chị ơi em bên shop, đơn hàng chị đặt hôm qua em gửi rồi, chị nhận hàng kiểm tra rồi mới thanh toán cho shipper nha.",
    "Dạ ngân hàng thông báo khoản vay của anh đã giải ngân vào tài khoản, anh kiểm tra trên ứng dụng chính thức, ngân hàng không thu thêm phí gì qua điện thoại.",
    "Chào anh, em gọi từ {bank} để giới thiệu sản phẩm tiết kiệm mới. Nếu anh quan tâm, anh có thể đến chi nhánh gần nhất hoặc xem trên ứng dụng chính thức. Ngân hàng không bao giờ yêu cầu anh cung cấp mã OTP.",
    "Alo chị ơi, em là shipper giao hàng, em đang ở dưới sảnh chung cư, chị xuống nhận hàng giúp em nhé.",
    "Chào chị, đây là tổng đài {bank} gọi xác nhận chị vừa yêu cầu mở thẻ tại chi nhánh. Thẻ đã sẵn sàng, chị mang căn cước đến quầy để nhận trực tiếp ạ.",
    "Con ơi tối nay về nhà ăn cơm nhé, mẹ nấu canh chua.",
    "Chào anh, nhân viên tư vấn bảo hiểm đây ạ. Nếu anh không có nhu cầu thì em xin phép không làm phiền nữa, chúc anh một ngày tốt lành.",
    "Alo, mình là Hà lớp kế toán, thứ Bảy này nhóm mình họp ở quán cà phê gần trường lúc 9h nhé.",
    "Chào chị, phòng khám nha khoa gọi nhắc lịch hẹn của chị vào 9h sáng mai. Nếu chị muốn đổi lịch, chị gọi lại số hotline của phòng khám nhé.",
    "Dạ em chào anh, em gọi từ {bank} khảo sát mức độ hài lòng về dịch vụ. Cuộc gọi khoảng hai phút, anh không cần cung cấp bất kỳ thông tin tài khoản nào ạ.",
    "Anh ơi, em bên phòng nhân sự, mai anh nhớ mang bản sao bằng tốt nghiệp đến công ty để hoàn thiện hồ sơ nhé.",
    "Chào chị, {bank} thông báo khoản vay của chị đến hạn ngày {date}. Chị có thể thanh toán qua ứng dụng chính thức hoặc tại quầy, nếu cần hỗ trợ chị gọi số tổng đài in sau thẻ.",
    "Alo, nhà hàng xác nhận bàn 6 người lúc 7h tối nay của anh, anh có thay đổi gì không ạ?",
    "Chị ơi lớp học tiếng Anh tuần này đổi sang tối thứ Năm, chị sắp xếp đi học giúp em nhé.",
    "Em chào anh, em gọi từ {bank}. Hệ thống ghi nhận anh vừa đăng nhập trên thiết bị mới, nếu không phải anh, anh vui lòng tự khóa tài khoản trong ứng dụng hoặc gọi tổng đài chính thức. Em không cần anh cung cấp mã gì cả.",
    # Tình huống bình thường dễ bị cảnh báo nhầm (có từ khóa tiền bạc, ngân hàng, bệnh viện...)
    "Mẹ ơi con khám xong ở bệnh viện rồi, bác sĩ bảo không sao, chiều con về nhà nha mẹ.",
    "Chị ơi em giao hàng thu hộ {amount2}, chị chuẩn bị tiền mặt hoặc chuyển khoản khi nhận hàng giúp em nha.",
    "Anh ơi tiền điện tháng này bao nhiêu để em chuyển khoản trả anh, anh gửi em số tài khoản qua tin nhắn nhé.",
    "Em là nhân viên {bank}, em gọi nhắc khoản vay đến hạn, anh thanh toán trên ứng dụng chính thức, ngân hàng không yêu cầu cung cấp mã OTP.",
    "Alo con ơi, mẹ chuyển tiền học phí vào tài khoản con rồi đó, con kiểm tra rồi đóng cho trường nha.",
    "Chào chị, em là giáo viên chủ nhiệm, nhắc chị họp phụ huynh lúc 8 giờ sáng chủ nhật tại phòng học lớp 5A.",
    "Anh ơi, công ty đã chuyển lương tháng này, anh kiểm tra tài khoản giúp em xem đã nhận được chưa nhé.",
    "Dạ bên điện lực thông báo sáng mai từ 8 giờ đến 11 giờ khu vực nhà anh tạm ngừng cấp điện để bảo trì đường dây.",
    "Chị ơi tuần sau mình đi du lịch, chị chuyển trước tiền cọc khách sạn cho nhóm nha, em gửi số tài khoản của khách sạn trong nhóm chat.",
    "Chào anh, em bên chăm sóc khách hàng nhà mạng, gói cước của anh sắp hết hạn, anh có thể gia hạn trên ứng dụng chính thức của nhà mạng.",
]

# Mô phỏng văn bản do bộ nhận dạng giọng nói (Whisper/PhoWhisper) tạo ra: không dấu câu, chữ thường,
# thêm từ đệm, đôi khi mất dấu tiếng Việt hoặc đọc chữ viết tắt theo âm.
STT_FILLERS = ["dạ", "à", "ờ", "ạ", "nha", "á", "thì", "là", "alo alo", "vâng"]
STT_SOUNDS = [("OTP", "ô tê pê"), ("CVV", "xê vê vê"), ("Zalo", "da lô"), ("VNeID", "vê nê ai đi"), ("link", "lin")]
SMALL_TALK = ["Alo anh có rảnh nói chuyện chút không ạ.", "Dạ chào chị, chị khỏe không ạ.",
              "Alo alo nghe rõ không anh.", "Em xin lỗi đã làm phiền anh chị ạ.", ""]


def stt_noise(text: str, rng: random.Random) -> str:
    t = text
    for a, b in STT_SOUNDS:
        if a in t and rng.random() < 0.3:
            t = t.replace(a, b)
    t = re.sub(r"[.,!?;:\"]", " ", t).lower()
    words = t.split()
    out = []
    for w in words:
        if rng.random() < 0.03:  # mất từ
            continue
        out.append(w)
        if rng.random() < 0.06:
            out.append(rng.choice(STT_FILLERS))
    t = " ".join(out)
    if rng.random() < 0.3:  # nhận dạng ra chữ không dấu
        from unicodedata import category, normalize
        t = "".join(c for c in normalize("NFD", t.replace("đ", "d")) if category(c) != "Mn")
    return t


# Các cụm từ "nhiễu" thêm vào để câu đa dạng hơn
SCAM_NOISE = ["Gấp!", "Khẩn cấp.", "Trong hôm nay.", "Không chia sẻ cuộc gọi này.", "Liên hệ ngay.",
              "Chỉ còn 30 phút.", "", "", ""]
LEGIT_NOISE = ["Cảm ơn.", "Trân trọng.", "", "", "Chúc bạn một ngày tốt lành."]


def _fill(t: str) -> str:
    return t.format(
        bank=_pick(BANKS), amount=_pick(AMOUNTS), amount2=_pick(AMOUNTS), url=_fake_url(True),
        acc=str(random.randint(10**9, 10**10 - 1)), acc4="xxx" + str(random.randint(1000, 9999)),
        d8=str(random.randint(10**7, 10**8 - 1)), time=f"{random.randint(0,23):02d}:{random.randint(0,59):02d}",
        date=f"{random.randint(1,28):02d}/{random.randint(1,12):02d}", name=_pick(NAMES).upper(),
        otp=str(random.randint(100000, 999999)), month=random.randint(1, 12), n=random.randint(1, 12),
    )


def gen_text_dataset(scam_tpl, legit_tpl, n: int = 1500, seed: int = 42) -> pd.DataFrame:
    random.seed(seed)
    rows = []
    for _ in range(n):
        if random.random() < 0.5:
            s = _fill(_pick(scam_tpl)) + " " + _pick(SCAM_NOISE)
            rows.append((s.strip(), 1))
        else:
            s = _fill(_pick(legit_tpl)) + " " + _pick(LEGIT_NOISE)
            # Một số tin hợp lệ có link chính thống
            if random.random() < 0.15:
                s += " Chi tiết: " + _fake_url(False)
            rows.append((s.strip(), 0))
    # Thêm một ít nhiễu nhãn để mô hình không "quá hoàn hảo"
    df = pd.DataFrame(rows, columns=["text", "label"])
    flip = df.sample(frac=0.03, random_state=seed).index
    df.loc[flip, "label"] = 1 - df.loc[flip, "label"]
    return df


def gen_sms_dataset(n=1600, seed=42):
    return gen_text_dataset(SCAM_SMS_TEMPLATES, LEGIT_SMS_TEMPLATES, n, seed)


def gen_call_dataset(n=3000, seed=7):
    """Dữ liệu cuộc gọi: ~50% văn bản sạch, ~50% mô phỏng văn bản nhận dạng giọng nói (STT) có nhiễu,
    một phần ghép thêm câu chào hỏi phía trước (hội thoại dài hơn)."""
    df = gen_text_dataset(SCAM_CALL_TEMPLATES, LEGIT_CALL_TEMPLATES, n, seed)
    rng = random.Random(seed)
    texts, src = [], []
    for t in df["text"]:
        if rng.random() < 0.35:
            t = rng.choice(SMALL_TALK) + " " + t
        if rng.random() < 0.5:
            t = stt_noise(t, rng)
            src.append("stt")
        else:
            src.append("clean")
        texts.append(t.strip())
    df["text"] = texts
    df["source"] = src
    return df


def gen_url_dataset(n=2000, seed=11) -> pd.DataFrame:
    random.seed(seed)
    rows = []
    for _ in range(n):
        scam = random.random() < 0.5
        rows.append((_fake_url(scam), int(scam)))
    return pd.DataFrame(rows, columns=["url", "label"])


def gen_transaction_dataset(n: int = 6000, seed: int = 123) -> pd.DataFrame:
    """Giao dịch chuyển tiền giả lập. label=1 là giao dịch gian lận/bất thường."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        fraud = rng.random() < 0.18
        avg_amount = float(rng.lognormal(mean=14.2, sigma=0.7))  # ~1.5tr trung bình
        if not fraud:
            amount = avg_amount * float(rng.lognormal(0, 0.5))
            hour = int(rng.choice(range(24), p=_day_hours()))
            new_recipient = int(rng.random() < 0.25)
            recipient_age_days = int(rng.integers(30, 3000)) if rng.random() > 0.05 else int(rng.integers(0, 30))
            tx_last_24h = int(rng.poisson(1.5))
            new_device = int(rng.random() < 0.05)
            location_change = int(rng.random() < 0.05)
            urgent_note = int(rng.random() < 0.03)
            on_call = int(rng.random() < 0.04)
        else:
            amount = avg_amount * float(rng.lognormal(1.6, 0.8))
            hour = int(rng.choice(range(24), p=_night_hours()))
            new_recipient = int(rng.random() < 0.85)
            recipient_age_days = int(rng.integers(0, 20)) if rng.random() < 0.75 else int(rng.integers(20, 2000))
            tx_last_24h = int(rng.poisson(5))
            new_device = int(rng.random() < 0.55)
            location_change = int(rng.random() < 0.45)
            urgent_note = int(rng.random() < 0.45)
            on_call = int(rng.random() < 0.55)
        rows.append(dict(
            amount=round(amount, -3), avg_amount=round(avg_amount, -3), hour=hour,
            new_recipient=new_recipient, recipient_age_days=recipient_age_days,
            tx_last_24h=tx_last_24h, new_device=new_device, location_change=location_change,
            urgent_note=urgent_note, on_call=on_call, label=int(fraud),
        ))
    return pd.DataFrame(rows)


def _day_hours():
    w = np.array([1, 0.5, 0.3, 0.3, 0.3, 0.8, 2, 4, 6, 7, 7, 7, 7, 6, 6, 6, 6, 6, 6, 6, 5, 4, 3, 2], float)
    return w / w.sum()


def _night_hours():
    w = np.array([6, 7, 7, 6, 5, 3, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 4, 5, 6, 6], float)
    return w / w.sum()


if __name__ == "__main__":
    import os
    out = os.path.join(os.path.dirname(__file__), "..", "data")
    os.makedirs(out, exist_ok=True)
    gen_sms_dataset().to_csv(f"{out}/sms_synthetic.csv", index=False)
    gen_call_dataset().to_csv(f"{out}/calls_synthetic.csv", index=False)
    gen_url_dataset().to_csv(f"{out}/urls_synthetic.csv", index=False)
    gen_transaction_dataset().to_csv(f"{out}/transactions_synthetic.csv", index=False)
    print("Đã sinh dữ liệu vào", os.path.abspath(out))
