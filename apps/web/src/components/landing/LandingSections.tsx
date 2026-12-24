"use client";

// Interactive pieces below the hero: the as-of-date validity demo and the audience tabs.

import { useId, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n/I18nProvider";
import type { PlainKey } from "@/lib/i18n/core";
import { SERIF, splitCitations } from "@/lib/heroDemo";
import { AUDIENCES, landingDate, LANDING_CONTENT } from "@/lib/landing";
import { SampleQuestion } from "./LandingClient";

/** Answer text with [n] markers styled like the product's citation markers (not interactive here). */
export function CitedText({ text }: { text: string }) {
  return (
    <>
      {splitCitations(text).map((part, i) =>
        typeof part === "string" ? (
          <span key={i}>{part}</span>
        ) : (
          <span key={i} className="text-sm font-semibold text-brand tabular-nums">
            [{part.n}]
          </span>
        ),
      )}
    </>
  );
}

const VERSION_TITLE: Record<string, PlainKey> = {
  v1: "landing.feature.validity.v1",
  v2: "landing.feature.validity.v2",
};

/** Same question, two dates: the provision that applies on the chosen date is marked, the other is not. */
export function ValidityDemo() {
  const { t, locale } = useI18n();
  const { dates, versions } = LANDING_CONTENT.validity;
  const [day, setDay] = useState(dates[0]);
  const group = useId();
  const applies = (v: (typeof versions)[number]) => v.valid_from <= day && (!v.valid_to || day < v.valid_to);

  return (
    <div>
      <fieldset>
        <legend className="text-sm text-fg-muted">
          {t("landing.feature.validity.question")}
        </legend>
        <div className="mt-2 inline-flex rounded-md border border-fg/55 p-0.5">
          {dates.map((d) => (
            <label
              key={d}
              className={`cursor-pointer rounded px-3 py-1.5 text-sm tabular-nums has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand ${
                d === day ? "bg-fg text-surface" : "text-fg hover:bg-surface-2"
              }`}
            >
              <input
                type="radio"
                name={group}
                value={d}
                checked={d === day}
                onChange={() => setDay(d)}
                className="sr-only"
              />
              {landingDate(locale, d)}
            </label>
          ))}
        </div>
      </fieldset>
      <ol className="mt-4 space-y-3" aria-live="polite">
        {versions.map((v) => {
          const on = applies(v);
          return (
            <li key={v.id} className={`border-l-2 pl-3 ${on ? "border-fg" : "border-line"}`}>
              <p className={`text-sm font-semibold ${on ? "" : "text-fg-muted"}`}>{t(VERSION_TITLE[v.id])}</p>
              <p className="text-xs text-fg-muted">
                {v.valid_to
                  ? t("landing.feature.validity.range", {
                      from: landingDate(locale, v.valid_from),
                      // valid_to is exclusive in the corpus: show the last day in force
                      to: landingDate(locale, new Date(Date.parse(`${v.valid_to}T00:00:00Z`) - 86400000).toISOString()),
                    })
                  : t("landing.feature.validity.from", { from: landingDate(locale, v.valid_from) })}
                {" · "}
                <span className={on ? "font-medium text-fg" : ""}>
                  {on ? t("landing.feature.validity.applies") : t("landing.feature.validity.notApplies")}
                </span>
              </p>
              <p lang="vi" className={`${SERIF} mt-1 leading-relaxed ${on ? "" : "text-fg-muted"}`}>
                {on ? <mark className="box-decoration-clone">{v.text}</mark> : v.text}
              </p>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** Audience tabs: each tab shows one real question and an excerpt of the product's answer. */
export function AudienceTabs() {
  const { t } = useI18n();
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const base = useId();

  const move = (to: number) => {
    const n = (to + AUDIENCES.length) % AUDIENCES.length;
    setActive(n);
    tabs.current[n]?.focus();
  };

  return (
    <div>
      <div
        role="tablist"
        aria-label={t("landing.personas.title")}
        className="-mx-4 flex gap-1 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0"
      >
        {AUDIENCES.map((a, i) => (
          <button
            key={a.id}
            ref={(el) => {
              tabs.current[i] = el;
            }}
            role="tab"
            id={`${base}-tab-${a.id}`}
            aria-selected={i === active}
            aria-controls={`${base}-panel-${a.id}`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => setActive(i)}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight") move(i + 1);
              else if (e.key === "ArrowLeft") move(i - 1);
              else if (e.key === "Home") move(0);
              else if (e.key === "End") move(AUDIENCES.length - 1);
              else return;
              e.preventDefault();
            }}
            className={`-mb-px shrink-0 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium focus-visible:outline-2 focus-visible:outline-brand ${
              i === active ? "border-fg text-fg" : "border-transparent text-fg-muted hover:text-fg"
            }`}
          >
            {t(a.title)}
          </button>
        ))}
      </div>
      {AUDIENCES.map((a, i) => (
        <div
          key={a.id}
          role="tabpanel"
          id={`${base}-panel-${a.id}`}
          aria-labelledby={`${base}-tab-${a.id}`}
          hidden={i !== active}
          tabIndex={0}
          data-testid={`persona-${a.id}`}
          className="grid gap-8 pt-6 focus-visible:outline-2 focus-visible:outline-brand md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]"
        >
          <div className="min-w-0">
            <p className="text-sm text-fg-muted">{t(a.body)}</p>
            <p className="mt-5 text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.aud.question")}</p>
            <p className="mt-1 font-medium">{t(a.question)}</p>
            <p className="mt-4 text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.aud.answer")}</p>
            <p className="mt-1 leading-relaxed">
              <CitedText text={t(a.answer)} />
            </p>
            <p className="mt-3 text-xs text-fg-muted">
              <span className="font-medium">{t("landing.aud.sources")}:</span> {t(a.sources)}
            </p>
          </div>
          <div className="min-w-0">
            <p className="text-xs font-medium uppercase tracking-wide text-fg-muted">{t("landing.aud.more")}</p>
            <ul className="-mx-2 mt-2 space-y-1">
              {a.more.map((q) => (
                <li key={q}>
                  <SampleQuestion text={t(q)} persona={a.id} />
                </li>
              ))}
            </ul>
          </div>
        </div>
      ))}
    </div>
  );
}
