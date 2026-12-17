"use client";

import { useCallback, useEffect, useState } from "react";
import { CircleCheck, CircleX, Loader2, RefreshCw } from "lucide-react";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { INTL_LOCALE, type PlainKey } from "@/lib/i18n/core";

type Check = { key: string; label: PlainKey; desc: PlainKey; path: string };
type Result = { ok: boolean; ms: number; status: number | null } | null;

const CHECKS: Check[] = [
  { key: "web", label: "status.web", desc: "status.webDesc", path: "" },
  { key: "healthz", label: "status.api", desc: "status.apiDesc", path: "/api/healthz" },
  { key: "readyz", label: "status.ready", desc: "status.readyDesc", path: "/api/readyz" },
];

async function probe(path: string): Promise<Result> {
  if (!path) return { ok: true, ms: 0, status: 200 };
  const t0 = performance.now();
  try {
    const res = await fetch(path, { cache: "no-store" });
    const ms = Math.round(performance.now() - t0);
    return { ok: res.ok, ms, status: res.status };
  } catch {
    return { ok: false, ms: Math.round(performance.now() - t0), status: null };
  }
}

export function StatusChecks() {
  const [results, setResults] = useState<Record<string, Result>>({});
  const [checkedAt, setCheckedAt] = useState<Date | null>(null);
  const [running, setRunning] = useState(false);
  const { t, locale } = useI18n();
  const detail = (r: NonNullable<Result>) =>
    r.ok ? t("status.up") : r.status === null ? t("status.unreachable") : t("status.error", { status: r.status });

  const run = useCallback(async () => {
    setRunning(true);
    const entries = await Promise.all(CHECKS.map(async (c) => [c.key, await probe(c.path)] as const));
    setResults(Object.fromEntries(entries));
    setCheckedAt(new Date());
    setRunning(false);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all(CHECKS.map(async (c) => [c.key, await probe(c.path)] as const)).then((entries) => {
      if (cancelled) return;
      setResults(Object.fromEntries(entries));
      setCheckedAt(new Date());
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const allOk = CHECKS.every((c) => results[c.key]?.ok);
  const done = CHECKS.every((c) => results[c.key]);

  return (
    <div className="mt-8 space-y-4">
      {done && (
        <div
          className={`rounded-xl p-4 font-medium ${
            allOk
              ? "bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100"
              : "bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-100"
          }`}
          role="status"
        >
          {allOk ? t("status.allOk") : t("status.degraded")}
        </div>
      )}
      <ul className="card divide-y divide-line">
        {CHECKS.map((c) => {
          const r = results[c.key];
          return (
            <li key={c.key} className="flex items-center justify-between gap-4 p-4">
              <div>
                <p className="font-medium">{t(c.label)}</p>
                <p className="text-sm text-fg-muted">{t(c.desc)}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2 text-sm">
                {!r ? (
                  <Loader2 className="h-4 w-4 animate-spin text-fg-muted" aria-label={t("status.checking")} />
                ) : r.ok ? (
                  <>
                    <CircleCheck className="h-5 w-5 text-emerald-600" aria-hidden />
                    <span>
                      {detail(r)}
                      {r.ms > 0 && <span className="text-fg-muted"> · {r.ms} ms</span>}
                    </span>
                  </>
                ) : (
                  <>
                    <CircleX className="h-5 w-5 text-red-600" aria-hidden />
                    <span>{detail(r)}</span>
                  </>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <div className="flex items-center justify-between text-sm text-fg-muted">
        <span>{checkedAt ? t("status.checkedAt", { time: checkedAt.toLocaleTimeString(INTL_LOCALE[locale]) }) : t("status.checking")}</span>
        <button className="btn-secondary" onClick={() => void run()} disabled={running}>
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} aria-hidden /> {t("status.recheck")}
        </button>
      </div>
    </div>
  );
}
