"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { Spinner } from "@/components/ui/Spinner";
import { formatLimit, formatUsd, PLAN_NAMES } from "@/lib/format";

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const color = pct >= 100 ? "bg-red-500" : pct >= 80 ? "bg-amber-500" : "bg-brand";
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm">
        <span>{label}</span>
        <span className="font-medium">
          {used.toLocaleString("vi-VN")} / {formatLimit(limit)}
        </span>
      </div>
      {limit ? (
        <div className="h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
          <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
        </div>
      ) : (
        <p className="text-xs text-fg-muted">Gói của bạn không giới hạn mục này.</p>
      )}
    </div>
  );
}

export default function UsagePage() {
  const { me, reloadMe } = useAuth();
  useEffect(() => {
    void reloadMe();
  }, [reloadMe]);
  if (!me) return <Spinner />;
  const e = me.entitlements;
  return (
    <>
      <PageTitle sub={`Gói hiện tại: ${PLAN_NAMES[me.org.plan] ?? me.org.plan}`}>Mức sử dụng</PageTitle>
      <Section title="Hôm nay">
        <div className="space-y-5">
          <Meter label="Câu hỏi trong ngày" used={me.usage.questions_today} limit={me.usage.questions_per_day} />
          <p className="text-sm text-fg-muted">Tốc độ tối đa: {me.usage.rate_per_minute} câu hỏi/phút.</p>
          {me.usage.cost_today_usd > 0 && (
            <p className="text-xs text-fg-muted">Chi phí xử lý ước tính hôm nay: {formatUsd(me.usage.cost_today_usd, 4)}</p>
          )}
        </div>
      </Section>
      <Section title="Quyền lợi của gói">
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Lưu lịch sử</dt><dd>{e.history_days === null ? "Vĩnh viễn" : `${e.history_days} ngày`}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Tài liệu riêng</dt><dd>{e.private_docs}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Xuất PDF/DOCX</dt><dd>{e.export ? "Có" : "Không"}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Theo dõi điều khoản</dt><dd>{e.watch_provisions ? "Có" : "Không"}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Thành viên</dt><dd>{formatLimit(e.members)}</dd></div>
          <div className="flex justify-between gap-2"><dt className="text-fg-muted">Khóa API</dt><dd>{e.api_keys ? "Có" : "Không"}</dd></div>
        </dl>
        {me.org.plan !== "business" && (
          <Link href="/pricing" className="btn-primary mt-5">
            Nâng cấp gói
          </Link>
        )}
      </Section>
    </>
  );
}
