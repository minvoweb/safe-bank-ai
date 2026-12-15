// Nhắc người dùng không dán OTP / mật khẩu thật vào ô nhập (đặc biệt người lớn tuổi hay dán nguyên tin nhắn ngân hàng).
export default function OtpNotice() {
  return (
    <p className="flex gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm leading-relaxed text-amber-900" data-testid="otp-notice">
      <span aria-hidden>🔒</span>
      <span>
        <b>Đừng dán mã OTP, mật khẩu hay số thẻ thật</b> vào đây. Nếu tin nhắn có mã OTP, hãy xóa mã đi trước khi dán. SAFE BANK AI không bao giờ hỏi những thông tin này.
      </span>
    </p>
  );
}
