// Xử lý dấu trích dẫn [1], [2], [1, 3] trong câu trả lời.

export type CitationSegment = { type: "text"; text: string } | { type: "cite"; ns: number[]; raw: string };

// [1] | [1,2] | [1; 2] — không khớp link markdown "[1](...)" hay định nghĩa tham chiếu "[1]: ..."
const MARKER = /\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\](?![(:])/g;

function parseNs(inner: string): number[] {
  return inner
    .split(/[,;]/)
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => Number.isFinite(n) && n > 0);
}

/** Tách văn bản thuần thành các đoạn chữ và dấu trích dẫn. */
export function parseCitationMarkers(text: string): CitationSegment[] {
  const out: CitationSegment[] = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    const idx = m.index ?? 0;
    if (idx > last) out.push({ type: "text", text: text.slice(last, idx) });
    out.push({ type: "cite", ns: parseNs(m[1]), raw: m[0] });
    last = idx + m[0].length;
  }
  if (last < text.length) out.push({ type: "text", text: text.slice(last) });
  return out;
}

/** Các số nguồn được trích trong văn bản (không trùng, theo thứ tự xuất hiện). */
export function extractCitedNumbers(text: string): number[] {
  const seen = new Set<number>();
  for (const seg of parseCitationMarkers(stripCode(text))) {
    if (seg.type === "cite") seg.ns.forEach((n) => seen.add(n));
  }
  return [...seen];
}

function stripCode(md: string): string {
  return md.replace(/```[\s\S]*?(```|$)/g, "").replace(/`[^`\n]*`/g, "");
}

export const CITE_HREF_PREFIX = "#cite-";

/** Lấy số nguồn từ href do `linkifyCitations` sinh ra, hoặc null. */
export function citeNumberFromHref(href: string | undefined | null): number | null {
  if (!href || !href.startsWith(CITE_HREF_PREFIX)) return null;
  const n = parseInt(href.slice(CITE_HREF_PREFIX.length), 10);
  return Number.isFinite(n) && n > 0 ? n : null;
}

/**
 * Biến dấu [n] trong markdown thành link `[n](#cite-n)` để trình hiển thị markdown
 * vẽ thành chip bấm được. Bỏ qua khối code và code nội dòng.
 * Nếu truyền `valid`, số không có trong danh sách nguồn được giữ nguyên dạng chữ.
 */
export function linkifyCitations(markdown: string, valid?: ReadonlySet<number>): string {
  const lines = markdown.split("\n");
  let inFence = false;
  return lines
    .map((line) => {
      if (/^\s*(```|~~~)/.test(line)) {
        inFence = !inFence;
        return line;
      }
      if (inFence) return line;
      // tách theo code nội dòng, chỉ xử lý phần ngoài backtick
      return line
        .split(/(`[^`]*`)/)
        .map((part) => (part.startsWith("`") && part.endsWith("`") && part.length > 1 ? part : linkifyPlain(part, valid)))
        .join("");
    })
    .join("\n");
}

function linkifyPlain(text: string, valid?: ReadonlySet<number>): string {
  return text.replace(MARKER, (raw, inner: string) => {
    const ns = parseNs(inner);
    if (ns.length === 0) return raw;
    if (valid && ns.some((n) => !valid.has(n))) {
      const ok = ns.filter((n) => valid.has(n));
      if (ok.length === 0) return raw.replace(/\[/g, "\\[");
      return ok.map((n) => `[${n}](${CITE_HREF_PREFIX}${n})`).join("");
    }
    return ns.map((n) => `[${n}](${CITE_HREF_PREFIX}${n})`).join("");
  });
}

/** Trích dẫn hiển thị theo ngôn ngữ giao diện: tiếng Anh dùng `citation_en` (kèm tên gốc tiếng Việt) khi API có trả về. */
export function displayCitation(source: { citation: string; citation_en?: string }, locale: string): string {
  return locale === "en" && source.citation_en ? source.citation_en : source.citation;
}

/**
 * Tách nguồn thành "được trích" (có [n] trong câu trả lời, theo thứ tự xuất hiện) và "liên quan" (còn lại).
 * API đã đánh số lại để nguồn được trích là 1..k và trả `cited`; với câu trả lời cũ (trước khi đánh số lại, `cited`
 * chỉ gồm câu đã kiểm chứng) thì gộp thêm các số [n] có trong văn bản để không bỏ sót nguồn được trích.
 */
export function splitCitedSources<T extends { n: number }>(
  sources: T[],
  answer: string,
  cited?: number[] | null,
): { cited: T[]; related: T[] } {
  const byN = new Map(sources.map((s) => [s.n, s] as const));
  const order = [...extractCitedNumbers(answer), ...(cited ?? [])].filter((n) => byN.has(n));
  const seen = new Set<number>();
  const citedList: T[] = [];
  for (const n of order) {
    if (seen.has(n)) continue;
    seen.add(n);
    citedList.push(byN.get(n)!);
  }
  return { cited: citedList, related: sources.filter((s) => !seen.has(s.n)) };
}
