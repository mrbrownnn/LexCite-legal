import type { Metadata } from "next";
import { StatusChecks } from "./StatusChecks";

export const metadata: Metadata = { title: "Trạng thái hệ thống" };

export default function StatusPage() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-14">
      <h1 className="text-3xl font-semibold">Trạng thái hệ thống</h1>
      <p className="mt-2 text-fg-muted">Kiểm tra trực tiếp từ trình duyệt của bạn tới máy chủ dịch vụ.</p>
      <StatusChecks />
    </div>
  );
}
