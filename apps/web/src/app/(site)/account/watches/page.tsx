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
import { useI18n } from "@/lib/i18n/I18nProvider";

export default function WatchesPage() {
  const { me } = useAuth();
  const { data, error, setData } = useApiData<Watch[]>("/watches");
  const [msg, setMsg] = useState<string | null>(null);
  const { t, fmt } = useI18n();

  return (
    <>
      <PageTitle sub={t("watches.sub")}>{t("watches.title")}</PageTitle>
      {me && !me.entitlements.watch_provisions && (
        <Alert tone="warning">
          {t("watches.planNotice")}{" "}
          <Link href="/pricing" className="link font-medium">
            {t("common.seePlans")}
          </Link>
        </Alert>
      )}
      {msg && <Alert tone="error">{msg}</Alert>}
      <Section title={t("watches.listTitle")} description={t("watches.listDesc")}>
        {error && <Alert tone="error">{error.message}</Alert>}
        {!data && !error && <Spinner />}
        {data?.length === 0 && <p className="text-sm text-fg-muted">{t("watches.empty")}</p>}
        {data && data.length > 0 && (
          <ul className="divide-y divide-line">
            {data.map((w) => (
              <li key={w.provision_id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium">
                    {w.citation}
                    {w.changed && (
                      <span className="badge ml-2 bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100">
                        <BellRing className="h-3 w-3" aria-hidden /> {t("watches.changed")}
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-fg-muted">{t("watches.since", { date: fmt.date(w.created_at) })}</p>
                </div>
                <button
                  className="btn-icon"
                  aria-label={t("watches.unwatch", { citation: w.citation })}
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
