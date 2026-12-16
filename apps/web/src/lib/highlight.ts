// Tô sáng các đoạn `highlights` trong toàn văn Điều.
// So khớp không phân biệt hoa thường, chuẩn hóa Unicode (NFC) và gộp khoảng trắng,
// vì văn bản luật thường có xuống dòng/khoảng trắng khác nhau giữa nguồn và đoạn trích.

export type HighlightSegment = { text: string; mark: boolean };

type Normalized = { norm: string; map: number[] }; // map[i] = vị trí trong chuỗi gốc của ký tự chuẩn hóa thứ i

function normalize(text: string): Normalized {
  let norm = "";
  const map: number[] = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; ) {
    const cp = text.codePointAt(i)!;
    const ch = String.fromCodePoint(cp);
    if (/\s/u.test(ch)) {
      if (!prevSpace) {
        norm += " ";
        map.push(i);
      }
      prevSpace = true;
    } else {
      const lower = ch.toLocaleLowerCase("vi");
      for (let k = 0; k < lower.length; k++) {
        norm += lower[k];
        map.push(i);
      }
      prevSpace = false;
    }
    i += ch.length;
  }
  return { norm, map };
}

function normalizeNeedle(s: string): string {
  return normalize(s.normalize("NFC").trim()).norm;
}

/** Tìm các khoảng [start, end) (theo chuỗi đã NFC) cần tô sáng, đã gộp phần chồng lấn. */
export function findHighlightRanges(text: string, highlights: readonly string[]): [number, number][] {
  const src = text.normalize("NFC");
  const { norm, map } = normalize(src);
  const ranges: [number, number][] = [];
  for (const h of highlights) {
    if (!h) continue;
    const needle = normalizeNeedle(h);
    if (needle.length < 2) continue;
    let from = 0;
    for (;;) {
      const at = norm.indexOf(needle, from);
      if (at === -1) break;
      const start = map[at];
      const lastIdx = at + needle.length - 1;
      const lastOrig = map[lastIdx];
      const cp = src.codePointAt(lastOrig)!;
      const end = lastOrig + String.fromCodePoint(cp).length;
      ranges.push([start, end]);
      from = at + needle.length;
    }
  }
  ranges.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const merged: [number, number][] = [];
  for (const r of ranges) {
    const top = merged[merged.length - 1];
    if (top && r[0] <= top[1]) top[1] = Math.max(top[1], r[1]);
    else merged.push([r[0], r[1]]);
  }
  return merged;
}

/** Chia văn bản thành các đoạn thường / được tô sáng. Đoạn trích không tìm thấy bị bỏ qua. */
export function highlightSegments(text: string, highlights: readonly string[]): HighlightSegment[] {
  const src = text.normalize("NFC");
  const ranges = findHighlightRanges(src, highlights);
  const out: HighlightSegment[] = [];
  let pos = 0;
  for (const [s, e] of ranges) {
    if (s > pos) out.push({ text: src.slice(pos, s), mark: false });
    out.push({ text: src.slice(s, e), mark: true });
    pos = e;
  }
  if (pos < src.length || out.length === 0) out.push({ text: src.slice(pos), mark: false });
  return out;
}
