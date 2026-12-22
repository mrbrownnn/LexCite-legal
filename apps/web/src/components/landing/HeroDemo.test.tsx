import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "@/lib/i18n/I18nProvider";
import { LOCALES, SEED_MESSAGES, type Locale } from "@/lib/i18n/core";
import { formatDay, HERO_DEMO, splitCitations } from "@/lib/heroDemo";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/",
}));

const { HeroDemo } = await import("./HeroDemo");

function render(locale: Locale) {
  return renderToStaticMarkup(
    <I18nProvider locale={locale} messages={SEED_MESSAGES[locale]}>
      <HeroDemo />
    </I18nProvider>,
  );
}

const cited = (text: string) =>
  splitCitations(text).flatMap((p) => (typeof p === "string" ? [] : [p.n]));

describe("splitCitations", () => {
  it("keeps text and markers in order", () => {
    expect(splitCitations("a [1].\n\nb [1][2].")).toEqual(["a ", { n: 1 }, ".\n\nb ", { n: 1 }, { n: 2 }, "."]);
  });
});

describe("HeroDemo", () => {
  it.each(LOCALES)("every marker in the %s answer points at a quoted, marked passage", (locale) => {
    const nums = new Set(cited(SEED_MESSAGES[locale]["landing.hero.answer"]));
    const sources = new Map(HERO_DEMO.sources.map((s) => [s.n, s]));
    expect([...nums].sort()).toEqual([...sources.keys()].sort());
    for (const n of nums) {
      const s = sources.get(n)!;
      expect(s.marked[locale].length).toBeGreaterThan(0);
      for (const i of s.marked[locale]) expect(s.lines[i]).toBeTruthy();
    }
  });

  it.each(LOCALES)("renders [n] as links to the passage and marks the cited points (%s)", (locale) => {
    const html = render(locale);
    for (const s of HERO_DEMO.sources) {
      expect(html).toContain(`href="#hero-src-${s.n}"`);
      expect(html).toContain(`id="hero-src-${s.n}"`);
      for (const i of s.marked[locale]) expect(html).toContain(`>${s.lines[i]}</mark>`);
    }
    // Folded points stay out of the first render; the toggle says how many.
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain(SEED_MESSAGES[locale]["landing.hero.question"].replace(/'/g, "&#x27;"));
  });

  it("quotes the law in Vietnamese in both interface languages", () => {
    expect(render("en")).toContain('lang="vi"');
    expect(render("en")).toContain(HERO_DEMO.sources[0].lines[1]);
  });

  it("formats calendar days without time-zone drift", () => {
    expect(formatDay("en", "2021-01-01")).toBe("Jan 1, 2021");
  });
});
