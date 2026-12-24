"use client";

import { memo, useMemo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { citeNumberFromHref, linkifyCitations } from "@/lib/citations";
import { tidyAnswer } from "@/lib/answerText";
import { rehypeCiteNowrap } from "@/lib/rehypeCiteNowrap";
import { useT } from "@/lib/i18n/I18nProvider";

type Props = {
  content: string;
  /** Các số nguồn hợp lệ; nếu bỏ trống thì mọi [n] đều thành chip. */
  validNumbers?: number[];
  onCite?: (n: number) => void;
  streaming?: boolean;
};

const REMARK = [remarkGfm];
const REHYPE = [rehypeCiteNowrap];

function AnswerMarkdownImpl({ content, validNumbers, onCite, streaming }: Props) {
  const t = useT();
  const md = useMemo(
    () => linkifyCitations(tidyAnswer(content), validNumbers && validNumbers.length ? new Set(validNumbers) : undefined),
    [content, validNumbers],
  );
  const components = useMemo<Components>(
    () => ({
      a({ href, children, ...rest }) {
        const n = citeNumberFromHref(href);
        if (n !== null) {
          return (
            <button
              type="button"
              className="cite-chip mx-0.5 inline-flex h-5 min-w-5 -translate-y-px items-center justify-center rounded-md bg-brand-soft px-1 align-baseline text-[11px] font-semibold text-brand hover:bg-brand hover:text-brand-fg focus-visible:outline-2 focus-visible:outline-brand"
              aria-label={t("chat.viewSource", { n })}
              onClick={() => onCite?.(n)}
            >
              {n}
            </button>
          );
        }
        // Liên kết ngoài: mở tab mới, không gửi referrer
        void rest;
        return (
          <a href={href} target="_blank" rel="noopener noreferrer nofollow">
            {children}
          </a>
        );
      },
    }),
    [onCite, t],
  );
  return (
    <div className={`prose-answer text-[15px] ${streaming ? "caret" : ""}`}>
      {/* Không hiển thị ảnh hay HTML từ model: ảnh tự tải URL là kênh rò rỉ dữ liệu (prompt injection). */}
      <ReactMarkdown remarkPlugins={REMARK} rehypePlugins={REHYPE} components={components} disallowedElements={["img"]} unwrapDisallowed>
        {md}
      </ReactMarkdown>
    </div>
  );
}

export const AnswerMarkdown = memo(AnswerMarkdownImpl);
