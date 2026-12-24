"use client";

import { useI18n } from "@/lib/i18n/I18nProvider";
import { tickIndexes } from "@/lib/chartDays";

/**
 * Biểu đồ cột theo ngày (SVG, không cần thư viện). `data` phải đủ mọi ngày trong kỳ (xem lib/chartDays.fillDays):
 * ngày bằng 0 vẫn có một vạch mờ để thấy trục thời gian liên tục. Nhãn trục là chữ HTML (không co theo SVG)
 * nên luôn đọc được ở mọi độ rộng.
 */
export function BarChart({
  data,
  label,
  format,
}: {
  data: { x: string; y: number }[];
  label: string;
  format: (n: number) => string;
}) {
  const { t, locale } = useI18n();
  const W = 600;
  const H = 150;
  const max = Math.max(0, ...data.map((d) => d.y));
  const scale = max > 0 ? max : 1;
  const bw = data.length ? W / data.length : 0;
  const total = data.reduce((s, d) => s + d.y, 0);
  const ticks = tickIndexes(data.length, 5);
  // en: "22 Dec"; vi: "22/12" (Intl vi-VN cho "22-12", không quen mắt)
  const enFmt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" });
  const dayLabel = (x: string) =>
    locale === "en" ? enFmt.format(new Date(`${x}T00:00:00Z`)) : `${x.slice(8, 10)}/${x.slice(5, 7)}`;

  return (
    <figure>
      <figcaption className="mb-2 flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-fg-muted">{t("admin.chart.total", { value: format(total) })}</span>
      </figcaption>
      {data.length === 0 ? (
        <p className="text-sm text-fg-muted">{t("common.noData")}</p>
      ) : (
        <>
          <div className="relative pl-1">
            <span className="pointer-events-none absolute left-1 top-0 text-xs tabular-nums text-fg-muted" aria-hidden>
              {format(max)}
            </span>
            <svg
              viewBox={`0 0 ${W} ${H}`}
              preserveAspectRatio="none"
              className="mt-5 block h-36 w-full"
              role="img"
              aria-label={t("admin.chart.byDay", { label })}
            >
              <line x1={0} x2={W} y1={0.5} y2={0.5} stroke="var(--line)" strokeDasharray="4 4" />
              <line x1={0} x2={W} y1={H - 0.5} y2={H - 0.5} stroke="var(--line)" />
              {data.map((d, i) => {
                const h = (H * d.y) / scale;
                const x = i * bw + bw * 0.15;
                const zero = d.y <= 0;
                return (
                  <rect
                    key={d.x}
                    x={x}
                    y={zero ? H - 2 : H - Math.max(h, 1)}
                    width={bw * 0.7}
                    height={zero ? 2 : Math.max(h, 1)}
                    fill={zero ? "var(--line)" : "var(--brand)"}
                  >
                    <title>{`${dayLabel(d.x)}: ${format(d.y)}`}</title>
                  </rect>
                );
              })}
            </svg>
            <div className="relative mt-1 h-4 text-xs tabular-nums text-fg-muted" aria-hidden>
              {ticks.map((i) => {
                const center = ((i + 0.5) / data.length) * 100;
                const align = i === 0 ? "translate-x-0" : i === data.length - 1 ? "-translate-x-full" : "-translate-x-1/2";
                const left = i === 0 ? 0 : i === data.length - 1 ? 100 : center;
                return (
                  <span key={i} className={`absolute top-0 whitespace-nowrap ${align}`} style={{ left: `${left}%` }}>
                    {dayLabel(data[i].x)}
                  </span>
                );
              })}
            </div>
          </div>
          {/* Bảng số liệu cho trình đọc màn hình */}
          <table className="sr-only">
            <caption>{label}</caption>
            <tbody>
              {data.map((d) => (
                <tr key={d.x}>
                  <th scope="row">{dayLabel(d.x)}</th>
                  <td>{format(d.y)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </figure>
  );
}
