// Tiêu đề ngắn cho thẻ nguồn, theo ngôn ngữ giao diện.
//
//   citation    "Khoản 1, 2, 3, 4 Điều 139 Bộ luật Lao động số 45/2019/QH14"
//   citation_en "Article 139.1, 139.2, …, Labour Code No. 45/2019/QH14 (Khoản 1, 2, 3, 4 Điều 139 Bộ luật Lao động)"
//   -> en: { title: "Article 139 (1-4), Labour Code 2019", subtitle: "Điều 139 · Bộ luật Lao động số 45/2019/QH14" }
//   -> vi: { title: "Điều 139 (khoản 1-4), Bộ luật Lao động 2019", subtitle: "Bộ luật Lao động số 45/2019/QH14" }
//
// Tên tiếng Anh của văn bản lấy từ `citation_en` do API sinh (core/generation/citations_en.py: KNOWN_TITLES).
// Văn bản không có tên tiếng Anh thì dùng "<loại văn bản> No. <số hiệu>", không tự dịch tên.
// Trích dẫn không nhận dạng được thì giữ nguyên chuỗi gốc.

import { displayCitation } from "./citations";

export type SourceLabel = { title: string; subtitle: string };

type SourceLike = { citation: string; citation_en?: string; doc_title?: string };

type Ref = { khoan: string | null; diem: string | null };

type Parsed = {
  dieu: string;
  title: string; // tên văn bản tiếng Việt (không kèm số hiệu)
  so: string | null;
  refs: Ref[]; // rỗng = cả Điều
  amended: boolean;
};

// 1 điểm, 2 khoản, 3 Điều, 4 tên văn bản, 5 số hiệu, 6 phần trong ngoặc
const RE_ONE = /^(?:Điểm (\S+) )?(?:Khoản ([\d, ]+?) )?Điều (\S+) (.+?)(?: số (\d{1,4}\/\d{4}\/\S+?))?( \(.*\))?$/u;

/** Loại văn bản (tiếng Anh) mà citations_en.py dùng khi văn bản không có tên tiếng Anh riêng. */
const BARE_KINDS = new Set([
  "Constitution",
  "Code",
  "Law",
  "Resolution",
  "Ordinance",
  "Decree",
  "Decision",
  "Joint Circular",
  "Circular",
  "Official Letter",
  "Document",
]);

// Cùng bảng DOC_KINDS trong core/generation/citations_en.py (dài trước để "Thông tư liên tịch" khớp trước "Thông tư").
const VI_KINDS: [string, string][] = [
  ["Thông tư liên tịch", "Joint Circular"],
  ["Hiến pháp", "Constitution"],
  ["Bộ luật", "Code"],
  ["Nghị quyết", "Resolution"],
  ["Nghị định", "Decree"],
  ["Pháp lệnh", "Ordinance"],
  ["Quyết định", "Decision"],
  ["Thông tư", "Circular"],
  ["Công văn", "Official Letter"],
  ["Luật", "Law"],
];

const NUMBER_ONLY = /^\d{1,4}\/\d{4}\/\S+$/u;

/** Loại văn bản theo hậu tố số hiệu: NĐ-CP = Nghị định, TT-… = Thông tư, QĐ-… = Quyết định. */
function kindFromNumber(so: string): { en: string; vi: string } | null {
  const suffix = so.split("/").slice(2).join("/");
  if (/^NĐ-/u.test(suffix)) return { en: "Decree", vi: "Nghị định" };
  if (/^TTLT-/u.test(suffix)) return { en: "Joint Circular", vi: "Thông tư liên tịch" };
  if (/^TT-/u.test(suffix)) return { en: "Circular", vi: "Thông tư" };
  if (/^QĐ-/u.test(suffix)) return { en: "Decision", vi: "Quyết định" };
  return null;
}

const VI_LETTERS = "a ă â b c d đ e ê g h i k l m n o ô ơ p q r s t u ư v x y".split(" ");

/** Tách "A; B" nhưng không tách trong ngoặc. */
function splitTop(citation: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < citation.length; i++) {
    const ch = citation[i];
    if (ch === "(") depth++;
    else if (ch === ")") depth--;
    else if (depth === 0 && citation.startsWith("; ", i)) {
      out.push(citation.slice(start, i));
      start = i + 2;
    }
  }
  out.push(citation.slice(start));
  return out.map((s) => s.trim()).filter(Boolean);
}

/** "(khoản 2; điểm b khoản 1; toàn Điều)" -> các khoản/điểm; null nếu không phải danh sách khoản. */
function parseRefList(inner: string): Ref[] | null {
  const refs: Ref[] = [];
  for (const raw of inner.split(";")) {
    const s = raw.trim().toLowerCase();
    if (s === "toàn điều") {
      refs.push({ khoan: null, diem: null });
      continue;
    }
    const m = /^(?:điểm (\S+) )?khoản (\S+)$/u.exec(s);
    if (!m) return null;
    refs.push({ khoan: m[2], diem: m[1] ?? null });
  }
  return refs;
}

function parseOne(c: string): Parsed | null {
  const m = RE_ONE.exec(c.trim());
  if (!m) return null;
  const g = { diem: m[1], khoan: m[2], dieu: m[3], title: m[4], so: m[5], rest: m[6] };
  let refs: Ref[] = [];
  let amended = false;
  const khoans = (g.khoan ?? "")
    .split(",")
    .map((k) => k.trim())
    .filter(Boolean);
  if (khoans.length) refs = khoans.map((k, i) => ({ khoan: k, diem: i === 0 && g.diem ? g.diem : null }));
  else if (g.diem) return null; // "Điểm a Điều 5" (không có khoản) hiếm, giữ nguyên chuỗi gốc
  if (g.rest) {
    const inner = g.rest.trim().slice(1, -1);
    if (inner.startsWith("được sửa đổi")) amended = true;
    else {
      const listed = parseRefList(inner);
      if (!listed) return null;
      refs = refs.concat(listed);
    }
  }
  let title = g.title.trim();
  let so = g.so ?? null;
  // Văn bản chỉ có số hiệu làm tên ("Điều 11 88/2020/NĐ-CP"): loại văn bản suy từ hậu tố số hiệu.
  if (!so && NUMBER_ONLY.test(title)) {
    so = title;
    title = kindFromNumber(so)?.vi ?? "";
  }
  return { dieu: g.dieu, title, so, refs, amended };
}

function compressNumbers(ns: string[]): string {
  const nums = [...new Set(ns)];
  if (!nums.every((n) => /^\d+$/.test(n))) return nums.join(", ");
  const sorted = nums.map(Number).sort((a, b) => a - b);
  const parts: string[] = [];
  for (let i = 0; i < sorted.length; ) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j++;
    if (j - i >= 2) parts.push(`${sorted[i]}-${sorted[j]}`);
    else for (let k = i; k <= j; k++) parts.push(String(sorted[k]));
    i = j + 1;
  }
  return parts.join(", ");
}

function sortLetters(ls: string[]): string[] {
  const idx = (l: string) => {
    const i = VI_LETTERS.indexOf(l.toLowerCase());
    return i === -1 ? 99 : i;
  };
  return [...new Set(ls)].sort((a, b) => idx(a) - idx(b) || a.localeCompare(b));
}

/** Phần "Article 139 (1-4)" / "Điều 139 (khoản 1-4)". */
function articleRef(dieu: string, refs: Ref[], locale: "en" | "vi"): string {
  const whole = refs.length === 0 || refs.some((r) => r.khoan === null);
  if (whole) return locale === "en" ? `Article ${dieu}` : `Điều ${dieu}`;
  const khoans = [...new Set(refs.map((r) => r.khoan!))];
  if (khoans.length === 1) {
    const k = khoans[0];
    const points = refs.every((r) => r.diem) ? sortLetters(refs.map((r) => r.diem!)) : [];
    if (points.length === 0) return locale === "en" ? `Article ${dieu}.${k}` : `Khoản ${k} Điều ${dieu}`;
    if (points.length === 1)
      return locale === "en" ? `Article ${dieu}.${k}(${points[0]})` : `Điểm ${points[0]} khoản ${k} Điều ${dieu}`;
    return locale === "en"
      ? `Article ${dieu}.${k} (${points.join(", ")})`
      : `Khoản ${k} Điều ${dieu} (điểm ${points.join(", ")})`;
  }
  const list = compressNumbers(khoans);
  return locale === "en" ? `Article ${dieu} (${list})` : `Điều ${dieu} (khoản ${list})`;
}

/** Tên tiếng Anh của văn bản trong citation_en, ví dụ "Labour Code" từ "Article 35.1, Labour Code No. 45/2019/QH14 (...)". */
function englishDocName(citationEn: string | undefined, so: string | null): string | null {
  if (!citationEn || !so) return null;
  const at = citationEn.indexOf(` No. ${so}`);
  if (at === -1) return null;
  const before = citationEn.slice(0, at);
  const comma = before.lastIndexOf(", ");
  const name = (comma === -1 ? before : before.slice(comma + 2)).trim();
  return name && !name.startsWith("Article") ? name : null;
}

function viKind(title: string): { vi: string; en: string } | null {
  const hit = VI_KINDS.find(([k]) => title === k || title.startsWith(`${k} `));
  return hit ? { vi: hit[0], en: hit[1] } : null;
}

function year(so: string): string | null {
  const y = so.split("/")[1];
  return y && /^\d{4}$/.test(y) ? y : null;
}

/** Tên văn bản ngắn: "Labour Code 2019" / "Bộ luật Lao động 2019"; không có tên riêng: "Decree No. …" / "Nghị định số …". */
function docShortName(p: Parsed, citationEn: string | undefined, locale: "en" | "vi"): string {
  if (!p.so) return p.title;
  const kind = viKind(p.title) ?? kindFromNumber(p.so);
  const en = englishDocName(citationEn, p.so);
  const y = year(p.so);
  const named = !!en && !BARE_KINDS.has(en);
  if (named && y) return locale === "en" ? `${en} ${y}` : `${p.title} ${y}`;
  if (locale === "en") return `${kind?.en ?? en ?? "Document"} No. ${p.so}`;
  return `${kind?.vi ?? "Văn bản"} số ${p.so}`;
}

export function sourceLabel(source: SourceLike, locale: string): SourceLabel {
  const lang: "en" | "vi" = locale === "en" ? "en" : "vi";
  const docTitle = (source.doc_title ?? "").trim();
  const fallback: SourceLabel = { title: displayCitation(source, locale), subtitle: docTitle };
  const parts = splitTop(source.citation).map(parseOne);
  if (parts.length === 0 || parts.some((p) => p === null)) return fallback;
  const ps = parts as Parsed[];
  const first = ps[0];
  // Chỉ gộp khi mọi phần cùng một Điều của cùng một văn bản.
  if (ps.some((p) => p.dieu !== first.dieu || p.title !== first.title || p.so !== first.so)) return fallback;
  const refs = ps.flatMap((p) => (p.refs.length ? p.refs : [{ khoan: null, diem: null }]));
  const title = `${articleRef(first.dieu, refs, lang)}, ${docShortName(first, source.citation_en, lang)}`;
  const official = first.so ? (first.title ? `${first.title} số ${first.so}` : first.so) : first.title;
  const docLine = docTitle || official;
  const subtitle = lang === "en" ? `${articleRef(first.dieu, refs, "vi")} · ${docLine}` : docLine;
  return { title, subtitle };
}
