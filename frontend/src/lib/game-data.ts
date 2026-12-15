export type Scenario = {
  type: "sms" | "call" | "link" | "social" | "transfer";
  from: string;
  content: string;
  question: string;
  options: { text: string; correct: boolean }[];
  explain: string;
};

export const TYPE_LABEL: Record<Scenario["type"], string> = {
  sms: "Tin nhắn SMS",
  call: "Cuộc gọi",
  link: "Đường link",
  social: "Mạng xã hội",
  transfer: "Chuyển tiền",
};

export const SCENARIOS: Scenario[] = [
  {
    type: "call",
    from: "0987 654 321",
    content: "“Alo, em là nhân viên ngân hàng. Tài khoản anh vừa phát sinh giao dịch 20 triệu đáng ngờ. Anh đọc giúp em mã OTP vừa gửi về để em hủy giao dịch nhé!”",
    question: "Bạn sẽ làm gì?",
    options: [
      { text: "Đọc mã OTP để họ hủy giao dịch nhanh", correct: false },
      { text: "Cúp máy, tự gọi tổng đài in sau thẻ để kiểm tra", correct: true },
      { text: "Hỏi tên nhân viên rồi mới đọc OTP", correct: false },
    ],
    explain: "Ngân hàng KHÔNG BAO GIỜ yêu cầu khách đọc OTP. Mã OTP chính là chìa khóa để kẻ gian chuyển tiền của bạn đi.",
  },
  {
    type: "sms",
    from: "VCB-Notice",
    content: "Tài khoản của quý khách sẽ bị khóa sau 24h do chưa cập nhật sinh trắc học. Cập nhật tại: http://vcb-capnhat.xyz",
    question: "Tin nhắn này có đáng tin không?",
    options: [
      { text: "Đáng tin, vì đúng là phải cập nhật sinh trắc học", correct: false },
      { text: "Lừa đảo: tên miền lạ .xyz, đe dọa khóa tài khoản", correct: true },
    ],
    explain: "Ngân hàng chỉ hướng dẫn cập nhật sinh trắc học trong ứng dụng chính thức hoặc tại quầy. Tên miền .xyz không phải tên miền ngân hàng.",
  },
  {
    type: "link",
    from: "Đường link",
    content: "https://vietcombank.com.vn-khuyenmai.top/dang-nhap",
    question: "Tên miền thật của trang web này là gì?",
    options: [
      { text: "vietcombank.com.vn", correct: false },
      { text: "vietcombank.com.vn-khuyenmai.top", correct: true },
      { text: "dang-nhap", correct: false },
    ],
    explain: "Kẻ gian lồng tên ngân hàng vào đầu tên miền. Hãy đọc phần ngay trước dấu “/” đầu tiên: tên miền thật kết thúc bằng .top.",
  },
  {
    type: "social",
    from: "Facebook – “Mẹ”",
    content: "“Con ơi mẹ đang kẹt tiền viện phí, con chuyển gấp 5 triệu vào số tài khoản này giúp mẹ, đừng gọi lại vì mẹ đang trong phòng khám.”",
    question: "Cách xử lý an toàn nhất?",
    options: [
      { text: "Chuyển ngay vì là mẹ nhờ", correct: false },
      { text: "Gọi điện thoại/video trực tiếp cho mẹ để xác minh", correct: true },
      { text: "Nhắn lại hỏi “có thật là mẹ không?”", correct: false },
    ],
    explain: "Tài khoản mạng xã hội có thể bị chiếm. Luôn xác minh qua kênh khác (gọi số điện thoại quen thuộc). Cẩn thận cả video call Deepfake ngắn, mờ.",
  },
  {
    type: "call",
    from: "Số lạ – xưng Công an",
    content: "“Anh liên quan vụ án rửa tiền. Anh phải giữ bí mật, không được cúp máy và chuyển toàn bộ tiền vào tài khoản tạm giữ để cơ quan điều tra xác minh.”",
    question: "Đây là tình huống gì?",
    options: [
      { text: "Làm việc với công an, phải hợp tác chuyển tiền", correct: false },
      { text: "Lừa đảo giả danh cơ quan chức năng", correct: true },
    ],
    explain: "Công an làm việc bằng giấy triệu tập trực tiếp, không bao giờ yêu cầu chuyển tiền vào “tài khoản tạm giữ” qua điện thoại.",
  },
  {
    type: "sms",
    from: "Ngân hàng (đầu số chính thức)",
    content: "Mã OTP của bạn là 482913. Tuyệt đối KHÔNG cung cấp mã này cho bất kỳ ai, kể cả nhân viên ngân hàng.",
    question: "Tin nhắn này thế nào?",
    options: [
      { text: "Tin nhắn hợp lệ – nhưng không chia sẻ mã cho ai", correct: true },
      { text: "Lừa đảo, vì có chứa mã số", correct: false },
    ],
    explain: "Đây là tin OTP chuẩn, có lời nhắc bảo mật. Rủi ro chỉ xảy ra khi ai đó tìm cách xin mã này từ bạn.",
  },
  {
    type: "social",
    from: "Zalo – Tuyển dụng",
    content: "“Việc nhẹ lương cao! Làm nhiệm vụ thả tim, chốt đơn online, nạp 500k nhận lại 650k ngay. Càng nạp nhiều hoa hồng càng cao.”",
    question: "Bạn đánh giá lời mời này?",
    options: [
      { text: "Thử nạp ít tiền xem sao", correct: false },
      { text: "Lừa đảo “làm nhiệm vụ” – từ chối và chặn", correct: true },
    ],
    explain: "Kẻ gian cho bạn thắng vài lần đầu để tạo niềm tin, sau đó yêu cầu nạp số tiền lớn rồi chiếm đoạt.",
  },
  {
    type: "transfer",
    from: "Tình huống chuyển tiền",
    content: "Bạn nhận được 3 triệu “chuyển nhầm” từ người lạ. Ngay sau đó có người gọi đến đe dọa, yêu cầu chuyển trả gấp vào một số tài khoản KHÁC.",
    question: "Bạn nên làm gì?",
    options: [
      { text: "Chuyển trả ngay vào tài khoản họ đưa", correct: false },
      { text: "Báo ngân hàng để tra soát, hoàn trả đúng quy trình", correct: true },
    ],
    explain: "Đây có thể là chiêu “chuyển nhầm” để gán nợ vay app tín dụng đen. Chỉ hoàn trả qua ngân hàng hoặc công an.",
  },
  {
    type: "call",
    from: "Tổng đài 1900 xxxx",
    content: "“Bên em là nhân viên ngân hàng, để hỗ trợ cập nhật thông tin anh cần cài ứng dụng qua link em gửi Zalo và cấp quyền điều khiển màn hình.”",
    question: "Có nên cài ứng dụng không?",
    options: [
      { text: "Có, vì gọi từ đầu số 1900", correct: false },
      { text: "Không – có thể là app độc hại chiếm quyền điện thoại", correct: true },
    ],
    explain: "Số hiển thị có thể bị giả mạo. Ứng dụng ngân hàng chỉ tải từ App Store / Google Play, không bao giờ qua link Zalo hay file .apk.",
  },
  {
    type: "link",
    from: "Đường link",
    content: "https://bit.ly/nhan-qua-tri-an-2026",
    question: "Vì sao cần thận trọng với link này?",
    options: [
      { text: "Link rút gọn che giấu địa chỉ thật của trang web", correct: true },
      { text: "Không sao, bit.ly là trang uy tín", correct: false },
    ],
    explain: "Dịch vụ rút gọn link hợp pháp nhưng hay bị lợi dụng để che trang giả mạo. Đừng nhập thông tin ngân hàng sau khi bấm link rút gọn.",
  },
];
