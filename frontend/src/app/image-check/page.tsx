import { Suspense } from "react";
import ImageCheck from "./ImageCheck";

export default function ImageCheckPage() {
  return (
    <Suspense fallback={<div className="card p-6 text-slate-500">Đang tải...</div>}>
      <ImageCheck />
    </Suspense>
  );
}
