"use client";

// Hero demo: a real answer next to the provisions it cites, quoted verbatim and marked up.
// Each [n] is a link to its passage; clicking it scrolls there (instant under reduced motion),
// moves focus to the passage and flashes the marked text.

import { useCallback, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { HERO_DEMO, heroSourceKeys, SERIF, splitCitations } from "@/lib/heroDemo";
import { landingDate } from "@/lib/landing";

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

export function HeroDemo() {
  const { t, locale } = useI18n();
  const [active, setActive] = useState<{ n: number; key: number } | null>(null);
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set());
  const refs = useRef(new Map<number, HTMLElement>());

  const jump = useCallback((n: number) => {
    const el = refs.current.get(n);
    if (!el) return;
    el.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    el.focus({ preventScroll: true });
    setActive({ n, key: Date.now() });
  }, []);

  const paragraphs = t("landing.hero.answer").split(/\n{2,}/);
  const titleOf = (n: number) => t(heroSourceKeys(n).title);

  return (
    <figure aria-labelledby="hero-demo-label" className="min-w-0 lg:pt-4" data-testid="hero-demo">
      <p id="hero-demo-label" className="sr-only">
        {t("landing.hero.demoLabel")}
      </p>

      <div className="border-l-2 border-fg/80 pl-4 sm:pl-5">
        <p className="text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.hero.questionLabel")}</p>
        <p className="mt-1 font-medium">{t("landing.hero.question")}</p>

        <p className="mt-5 text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.hero.answerLabel")}</p>
        <div className="mt-1 space-y-3 leading-relaxed">
          {paragraphs.map((para, i) => (
            <p key={i}>
              {splitCitations(para).map((part, j) =>
                typeof part === "string" ? (
                  <span key={j}>{part}</span>
                ) : (
                  <a
                    key={j}
                    href={`#hero-src-${part.n}`}
                    aria-label={t("landing.hero.cite", { n: part.n, title: titleOf(part.n) })}
                    className="rounded text-sm font-semibold text-brand tabular-nums underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-brand"
                    onClick={(e) => {
                      e.preventDefault();
                      jump(part.n);
                    }}
                  >
                    [{part.n}]
                  </a>
                ),
              )}
            </p>
          ))}
        </div>
      </div>

      <div className="mt-5 flex items-baseline justify-between gap-3 border-b border-line pb-2">
        <p className="text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.hero.citedLabel")}</p>
        <p className="text-xs text-fg-muted">{t("landing.hero.verbatim")}</p>
      </div>

      <ol className="divide-y divide-line">
        {HERO_DEMO.sources.map((s) => {
          const keys = heroSourceKeys(s.n);
          const marked = new Set(s.marked[locale]);
          const isActive = active?.n === s.n;
          const open = expanded.has(s.n);
          const hidden = s.lines.filter((_, i) => i !== 0 && !marked.has(i)).length;
          return (
            <li key={s.n} className="py-3.5">
              <article
                id={`hero-src-${s.n}`}
                ref={(el) => {
                  if (el) refs.current.set(s.n, el);
                  else refs.current.delete(s.n);
                }}
                tabIndex={-1}
                aria-labelledby={`hero-src-${s.n}-title`}
                className="scroll-mt-20 rounded-sm outline-none focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand"
              >
                <header className="flex items-baseline gap-2">
                  <span className="text-sm font-semibold text-fg-muted tabular-nums" aria-hidden>
                    [{s.n}]
                  </span>
                  <div className="min-w-0">
                    <h3 id={`hero-src-${s.n}-title`} className="text-sm font-semibold">
                      {t(keys.title)}
                    </h3>
                    <p className="text-xs text-fg-muted">
                      {t(keys.sub)} · {t("landing.hero.inForce", { date: landingDate(locale, s.valid_from) })}
                    </p>
                  </div>
                </header>
                <blockquote
                  lang="vi"
                  id={`hero-src-${s.n}-text`}
                  className={`${SERIF} mt-2 space-y-1 text-[0.9375rem] leading-relaxed`}
                >
                  {s.lines.map((line, i) => {
                    // Keep the clause's lead-in and the marked points; the rest folds away until asked for.
                    if (marked.has(i)) {
                      return (
                        <p key={i}>
                          <mark
                            key={isActive ? active.key : 0}
                            className={`box-decoration-clone ${isActive ? "flash outline-2 outline-offset-1 outline-[var(--mark-fg)]" : ""}`}
                          >
                            {line}
                          </mark>
                        </p>
                      );
                    }
                    if (i !== 0 && !open) {
                      // An ellipsis only between marked points, so "a) … d)" never reads as consecutive;
                      // trailing folded points are announced by the toggle below.
                      const prevShown = i - 1 === 0 || marked.has(i - 1);
                      const laterMarked = s.lines.some((_, j) => j > i && marked.has(j));
                      return prevShown && laterMarked ? (
                        <p key={i} className="text-fg-muted" aria-hidden>
                          …
                        </p>
                      ) : null;
                    }
                    return (
                      // Folded view: the clause lead-in is clipped to two lines; "Show full clause" restores it.
                      <p key={i} className={`text-fg-muted ${i === 0 && !open && hidden > 0 ? "line-clamp-2" : ""}`}>
                        {line}
                      </p>
                    );
                  })}
                </blockquote>
                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                  {hidden > 0 && (
                    <button
                      type="button"
                      className="link"
                      aria-expanded={open}
                      aria-controls={`hero-src-${s.n}-text`}
                      onClick={() =>
                        setExpanded((prev) => {
                          const next = new Set(prev);
                          if (next.has(s.n)) next.delete(s.n);
                          else next.add(s.n);
                          return next;
                        })
                      }
                    >
                      {open ? t("landing.hero.lessText") : t("landing.hero.fullText", { n: hidden })}
                    </button>
                  )}
                  {s.url && (
                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="link">
                      {t("landing.hero.official")}
                    </a>
                  )}
                </div>
              </article>
            </li>
          );
        })}
      </ol>

      <figcaption className="text-xs text-fg-muted">
        {t("landing.hero.provenance", { date: landingDate(locale, HERO_DEMO.generated[locale]) })}
      </figcaption>
    </figure>
  );
}
