"use client";

import Link from "next/link";
import { BellRing, Trash2 } from "lucide-react";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { Watch } from "@/lib/types";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageTitle, Section } from "@/components/account/AccountNav";
import { useApiData } from "@/components/account/useApiData";
import { Alert } from "@/components/ui/Alert";
import { Spinner } from "@/components/ui/Spinner";
import { formatDate } from "@/lib/format";

export default function WatchesPage() {
  const { me } = useAuth();
  const { data, error, setData } = useApiData<Watch[]>("/watches");
  const [msg, setMsg] = useState<string | null>(null);

  return (
    <>
      <PageTitle sub="Mình sẽ đánh dấu khi các điều khoản bạn theo dõi bị sửa đổi, thay thế hoặc hết hiệu lực.">
        Điều khoản theo dõi
      </PageTitle>
      {me && !me.entitlements.watch_provisions && (
        <Alert tone="warning">
          Tính năng theo dõi điều khoản có trong gói Pro và Business.{" "}
          <Link href="/pricing" className="link font-medium">
            Xem các gói
          </Link>
        </Alert>
      )}
      {msg && <Alert tone="error">{msg}</Alert>}
      <Section title="Danh sách theo dõi" description="Thêm điều khoản bằng nút “Theo dõi điều khoản” trên thẻ nguồn trong trang hỏi đáp.">
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">Bạn chưa theo dõi điều khoản nào.</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((w) => (
              <li key={w.provision_id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium">
                    {w.citation}
                    {w.changed && (
                      <span className="badge ml-2 bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100">
                        <BellRing className="h-3 w-3" aria-hidden /> Có thay đổi
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-fg-muted">Theo dõi từ {formatDate(w.created_at)}</p>
                </div>
                <button
                  className="btn-icon"
                  aria-label={`Bỏ theo dõi ${w.citation}`}
                  onClick={async () => {
                    try {
                      await api.del(`/watches/${encodeURIComponent(w.provision_id)}`);
                      setData((d) => d?.filter((x) => x.provision_id !== w.provision_id) ?? d);
                    } catch (e) {
                      setMsg(errorMessage(e));
                    }
                  }}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
