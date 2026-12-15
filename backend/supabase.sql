-- Chạy trong Supabase > SQL Editor để tạo bảng lưu lịch sử kiểm tra (tùy chọn)
create table if not exists public.scan_logs (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  module text not null,            -- scam_checker | trust_check | fraud_detection
  risk_level text not null,        -- low | medium | high
  score real not null,
  input_preview text               -- 80 ký tự đầu của dữ liệu nhập
);
create index if not exists scan_logs_created_idx on public.scan_logs (created_at desc);
-- Backend dùng khóa service_role (chỉ đặt trong biến môi trường Render, KHÔNG đưa lên frontend)
alter table public.scan_logs enable row level security;

-- Báo cáo lừa đảo từ cộng đồng (lớp bảo vệ thứ 3). Không có Supabase thì backend lưu vào SQLite (backend/data/reports.db)
create table if not exists public.scam_reports (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  type text not null,              -- phone | bank_account | domain | social | email | other
  value text not null,             -- giá trị đã chuẩn hóa (vd số điện thoại 0912345678, tên miền không www)
  category text,                   -- hình thức lừa đảo
  description text,                -- mô tả ngắn (không chứa OTP, mật khẩu)
  status text not null default 'pending'  -- pending | verified | rejected (quản trị viên duyệt)
);
create index if not exists scam_reports_lookup_idx on public.scam_reports (type, value);
create index if not exists scam_reports_created_idx on public.scam_reports (created_at desc);
alter table public.scam_reports enable row level security;
