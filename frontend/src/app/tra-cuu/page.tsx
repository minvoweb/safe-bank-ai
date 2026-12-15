import { Suspense } from "react";
import PageHeader from "@/components/PageHeader";
import LookupTabs from "./LookupTabs";

export default function LookupPage() {
  return (
    <>
      <PageHeader
        tag="Tra cứu"
        title="Tra cứu trước khi tin, trước khi chuyển"
        desc="Kiểm tra số điện thoại, số tài khoản, mã QR thanh toán, trang mạng xã hội và email. Hệ thống đối chiếu 3 lớp: cơ sở dữ liệu cảnh báo, AI phát hiện dấu hiệu và báo cáo của cộng đồng."
      />
      <Suspense fallback={<div className="card p-6 text-slate-500">Đang tải...</div>}>
        <LookupTabs />
      </Suspense>
    </>
  );
}
