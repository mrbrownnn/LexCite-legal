import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/landing";

// Đọc SITE_URL lúc chạy (không phải lúc build) để một image dùng được cho nhiều môi trường.
export const dynamic = "force-dynamic";

const PUBLIC_PAGES: { path: string; priority: number; changeFrequency: "weekly" | "monthly" }[] = [
  { path: "/pricing", priority: 0.8, changeFrequency: "monthly" },
  { path: "/faq", priority: 0.6, changeFrequency: "monthly" },
  { path: "/try", priority: 0.7, changeFrequency: "monthly" },
  { path: "/privacy", priority: 0.3, changeFrequency: "monthly" },
  { path: "/security", priority: 0.3, changeFrequency: "monthly" },
  { path: "/terms", priority: 0.3, changeFrequency: "monthly" },
  { path: "/status", priority: 0.2, changeFrequency: "weekly" },
];

export default function sitemap(): MetadataRoute.Sitemap {
  const base = siteUrl();
  const home = { languages: { vi: `${base}/`, en: `${base}/en` } };
  return [
    { url: `${base}/`, changeFrequency: "weekly", priority: 1, alternates: home },
    { url: `${base}/en`, changeFrequency: "weekly", priority: 0.9, alternates: home },
    ...PUBLIC_PAGES.map((p) => ({ url: `${base}${p.path}`, changeFrequency: p.changeFrequency, priority: p.priority })),
  ];
}
