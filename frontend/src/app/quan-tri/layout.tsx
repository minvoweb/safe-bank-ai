import type { Metadata } from "next";

// Trang quản trị: không hiện trong menu, không cho công cụ tìm kiếm lập chỉ mục. Vào bằng đường dẫn + ADMIN_KEY.
export const metadata: Metadata = { title: "Quản trị – SAFE BANK AI", robots: { index: false, follow: false } };

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return children;
}
