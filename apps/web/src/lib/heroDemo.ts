// Hero demo data: a real answer (text in the i18n seed, landing.hero.answer) and the provisions it cites,
// quoted verbatim from the corpus (heroDemo.json; tests/test_hero_demo.py checks the quotes).

import data from "./heroDemo.json";
import { INTL_LOCALE, type Locale, type PlainKey } from "./i18n/core";

/** Serif for the headline and law quotes (Source Serif 4, loaded with next/font on the landing page). */
export const SERIF = "font-[family-name:var(--font-source-serif),Georgia,serif]";

export type HeroSource = {
  n: number;
  provision_id: string;
  doc_id: string;
  valid_from: string;
  url: string;
  /** Lines of the clause, verbatim. */
  lines: string[];
  /** Indexes of the lines the answer relies on, per answer language. */
  marked: Record<Locale, number[]>;
};

export const HERO_DEMO: { generated: Record<Locale, string>; sources: HeroSource[] } = data;

const SOURCE_KEYS: Record<number, { title: PlainKey; sub: PlainKey }> = {
  1: { title: "landing.hero.src1.title", sub: "landing.hero.src1.sub" },
  2: { title: "landing.hero.src2.title", sub: "landing.hero.src2.sub" },
};

export function heroSourceKeys(n: number): { title: PlainKey; sub: PlainKey } {
  const k = SOURCE_KEYS[n];
  if (!k) throw new Error(`hero demo: no source ${n}`);
  return k;
}

export type CitePart = string | { n: number };

/** Split answer text into plain text and [n] markers. Markers render inline, so "[1][2]." never wraps apart. */
export function splitCitations(text: string): CitePart[] {
  const out: CitePart[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[(\d+)\]/g)) {
    const i = m.index ?? 0;
    if (i > last) out.push(text.slice(last, i));
    out.push({ n: Number(m[1]) });
    last = i + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Calendar date ("2021-01-01") formatted without shifting through the viewer's time zone. */
export function formatDay(locale: Locale, day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return day;
  return d.toLocaleDateString(INTL_LOCALE[locale], { dateStyle: "medium", timeZone: "UTC" });
}
