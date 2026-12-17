"use client";

import { useT } from "@/lib/i18n/I18nProvider";

/** Biểu đồ cột SVG đơn giản (không cần thư viện). */
export function BarChart({
  data,
  label,
  format,
}: {
  data: { x: string; y: number }[];
  label: string;
  format: (n: number) => string;
}) {
  const t = useT();
  const W = 640;
  const H = 180;
  const pad = { l: 8, r: 8, t: 12, b: 22 };
  const max = Math.max(1e-9, ...data.map((d) => d.y));
  const bw = data.length ? (W - pad.l - pad.r) / data.length : 0;
  const total = data.reduce((s, d) => s + d.y, 0);
  return (
    <figure>
      <figcaption className="mb-2 flex items-baseline justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-fg-muted">{t("admin.chart.total", { value: format(total) })}</span>
      </figcaption>
      {data.length === 0 ? (
        <p className="text-sm text-fg-muted">{t("common.noData")}</p>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={t("admin.chart.byDay", { label })}>
          <line x1={pad.l} x2={W - pad.r} y1={H - pad.b} y2={H - pad.b} stroke="var(--line)" />
          {data.map((d, i) => {
            const h = ((H - pad.t - pad.b) * d.y) / max;
            const x = pad.l + i * bw + bw * 0.15;
            return (
              <g key={d.x}>
                <rect x={x} y={H - pad.b - h} width={bw * 0.7} height={Math.max(h, d.y > 0 ? 1 : 0)} rx={2} fill="var(--brand)">
                  <title>{`${d.x}: ${format(d.y)}`}</title>
                </rect>
                {(i === 0 || i === data.length - 1 || i % 7 === 0) && (
                  <text x={x + bw * 0.35} y={H - 6} textAnchor="middle" fontSize="10" fill="var(--fg-muted)">
                    {d.x.slice(5)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      )}
    </figure>
  );
}
