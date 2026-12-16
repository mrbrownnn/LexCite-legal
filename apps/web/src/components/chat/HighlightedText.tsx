import { useMemo } from "react";
import { highlightSegments } from "@/lib/highlight";

export function HighlightedText({ text, highlights }: { text: string; highlights: string[] }) {
  const segs = useMemo(() => highlightSegments(text, highlights), [text, highlights]);
  return (
    <>
      {segs.map((s, i) => (s.mark ? <mark key={i}>{s.text}</mark> : <span key={i}>{s.text}</span>))}
    </>
  );
}
