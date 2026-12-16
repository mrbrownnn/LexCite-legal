import type { Metadata } from "next";
import { PricingClient } from "./PricingClient";

export const metadata: Metadata = { title: "Bảng giá" };

export default function PricingPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-14">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="text-3xl font-semibold md:text-4xl">Bảng giá đơn giản, minh bạch</h1>
        <p className="mt-3 text-fg-muted">Bắt đầu miễn phí. Nâng cấp khi bạn cần hỏi nhiều hơn hoặc làm việc theo nhóm.</p>
      </div>
      <PricingClient />
    </div>
  );
}
