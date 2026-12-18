"use client";

// Phần tương tác của trang chủ: ô hỏi thử, câu hỏi mẫu bấm được, liên kết có đo lường và sự kiện xem trang.
// Câu hỏi được chuyển sang /try (khách) hoặc /chat (đã đăng nhập) qua sessionStorage và tự gửi ở đó.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { ArrowRight, MessageSquareText } from "lucide-react";
import { useAuth } from "@/components/auth/AuthProvider";
import { useT } from "@/lib/i18n/I18nProvider";
import { track, type EventProps } from "@/lib/analytics";
import { cleanQuestion, MAX_QUESTION_CHARS, setPendingQuestion } from "@/lib/pendingQuestion";
import { PERSONAS } from "@/lib/landing";

/** Đích của câu hỏi gửi từ trang chủ. */
export function askTarget(authenticated: boolean): "/chat" | "/try" {
  return authenticated ? "/chat" : "/try";
}

export function useLandingAsk() {
  const router = useRouter();
  const { status } = useAuth();
  return useCallback(
    (text: string, source: string, persona?: string) => {
      const q = cleanQuestion(text);
      if (!q) return false;
      const authed = status === "authenticated";
      track("guest_question", { source, ...(persona ? { persona } : {}), authed });
      setPendingQuestion(q);
      router.push(askTarget(authed));
      return true;
    },
    [router, status],
  );
}

export function HeroAsk() {
  const t = useT();
  const ask = useLandingAsk();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const submit = (q: string, source: string, persona?: string) => {
    if (busy) return;
    if (ask(q, source, persona)) setBusy(true);
    else inputRef.current?.focus();
  };

  return (
    <div className="mx-auto mt-8 max-w-2xl text-left" data-testid="hero-ask">
      <form
        className="card flex flex-col gap-2 p-2 shadow-lg focus-within:border-brand sm:flex-row sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          submit(text, "hero_input");
        }}
      >
        <label htmlFor={id} className="sr-only">
          {t("landing.ask.label")}
        </label>
        <textarea
          id={id}
          ref={inputRef}
          rows={2}
          maxLength={MAX_QUESTION_CHARS}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit(text, "hero_input");
            }
          }}
          placeholder={t("landing.ask.placeholder")}
          className="min-h-[3.5rem] flex-1 resize-none bg-transparent px-3 py-2 text-base outline-none placeholder:text-fg-muted"
        />
        <button type="submit" className="btn-primary shrink-0 px-5 py-3 text-base" disabled={busy} aria-busy={busy}>
          {t("landing.ask.submit")}
          <ArrowRight className="h-4 w-4" aria-hidden />
        </button>
      </form>
      <p className="mt-2 px-1 text-xs text-fg-muted">{t("landing.ask.hint")}</p>
      <div className="mt-4">
        <p className="px-1 text-xs font-medium uppercase tracking-wide text-fg-muted" id={`${id}-examples`}>
          {t("landing.ask.examples")}
        </p>
        <ul className="mt-2 flex flex-wrap gap-2" aria-labelledby={`${id}-examples`}>
          {PERSONAS.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                className="chip rounded-2xl text-left"
                disabled={busy}
                onClick={() => submit(t(p.questions[0]), "hero_chip", p.id)}
              >
                <span className="font-medium text-brand">{t(p.title)}:</span> {t(p.questions[0])}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** Câu hỏi mẫu trong khối theo đối tượng: bấm là hỏi thử ngay. */
export function SampleQuestion({ text, persona }: { text: string; persona: string }) {
  const ask = useLandingAsk();
  return (
    <button
      type="button"
      className="group flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-brand-soft focus-visible:bg-brand-soft"
      onClick={() => ask(text, "persona", persona)}
    >
      <MessageSquareText className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
      <span className="group-hover:underline">{text}</span>
    </button>
  );
}

/** Liên kết kêu gọi hành động có ghi sự kiện cta_click (signup_start ghi khi gửi form đăng ký). */
export function TrackedLink({
  href,
  cta,
  className,
  children,
  props,
}: {
  href: string;
  cta: string;
  className?: string;
  children: React.ReactNode;
  props?: EventProps;
}) {
  return (
    <Link
      href={href}
      className={className}
      onClick={() => track("cta_click", { cta, ...props })}
    >
      {children}
    </Link>
  );
}

/** Ghi landing_view một lần cho mỗi lần tải trang. */
export function LandingView({ locale }: { locale: string }) {
  useEffect(() => {
    track("landing_view", { locale });
  }, [locale]);
  return null;
}
