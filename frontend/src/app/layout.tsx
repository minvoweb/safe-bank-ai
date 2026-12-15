import type { Metadata } from "next";
import { Be_Vietnam_Pro } from "next/font/google";
import Nav from "@/components/Nav";
import SafeAiFab from "@/components/SafeAiFab";
import ServerWarmup from "@/components/ServerWarmup";
import "./globals.css";

const font = Be_Vietnam_Pro({
  variable: "--font-be-vietnam",
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
});

export const metadata: Metadata = {
  title: "SAFE BANK AI – Trợ lý an toàn số",
  description: "Nền tảng AI hỗ trợ phát hiện, cảnh báo và phòng tránh lừa đảo trong ngân hàng số.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" className={`${font.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Nav />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-28 pt-8 sm:px-6">{children}</main>
        <footer className="border-t border-slate-200 bg-white pb-24 pt-6 text-center text-sm text-slate-500">
          SAFE BANK AI · Sản phẩm demo phục vụ cuộc thi · Mô hình huấn luyện trên dữ liệu giả lập, không thay thế cảnh báo
          chính thức của ngân hàng.
        </footer>
        <SafeAiFab />
        <ServerWarmup />
      </body>
    </html>
  );
}
