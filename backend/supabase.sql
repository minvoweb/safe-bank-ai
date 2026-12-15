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
