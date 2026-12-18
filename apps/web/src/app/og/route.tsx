// Ảnh Open Graph / Twitter (1200x630) theo ngôn ngữ: /og?lang=vi|en. Sinh bằng next/og, cache dài ở CDN.
import { ImageResponse } from "next/og";
import { createTranslator, normalizeLocale, SEED_MESSAGES } from "@/lib/i18n/core";
import { SITE_NAME, stripTags } from "@/lib/landing";

export const runtime = "nodejs";

const SIZE = { width: 1200, height: 630 };

export function GET(request: Request) {
  const locale = normalizeLocale(new URL(request.url).searchParams.get("lang")) ?? "vi";
  const t = createTranslator(locale, SEED_MESSAGES[locale], { strict: false });
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: 72,
          background: "linear-gradient(135deg, #0f6e5c 0%, #0b4a3e 100%)",
          color: "#ffffff",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16, fontSize: 32, fontWeight: 600 }}>
          <div
            style={{
              width: 56,
              height: 56,
              borderRadius: 14,
              background: "#ffffff",
              color: "#0f6e5c",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 34,
              fontWeight: 700,
            }}
          >
            §
          </div>
          {SITE_NAME}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ fontSize: 60, fontWeight: 700, lineHeight: 1.15, maxWidth: 1000 }}>
            {stripTags(t("landing.headline"))}
          </div>
          <div style={{ fontSize: 28, opacity: 0.85, maxWidth: 1000 }}>{t("landing.og.tagline")}</div>
        </div>
        <div style={{ display: "flex", fontSize: 24, opacity: 0.8 }}>{t("landing.beta")}</div>
      </div>
    ),
    { ...SIZE, headers: { "Cache-Control": "public, max-age=86400, s-maxage=86400" } },
  );
}
