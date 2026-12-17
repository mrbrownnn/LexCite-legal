// Sinh src/lib/i18n/catalog.gen.json (bản dịch dự phòng đóng gói cùng web) và keys.gen.ts (kiểu key + tham số)
// từ nguồn gốc db/seed/ui_messages.json. Chạy: npm run i18n:types (thêm --check để chỉ kiểm tra, không ghi).
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "..");
const seedPath = path.resolve(web, "../../db/seed/ui_messages.json");
const outJson = path.join(web, "src/lib/i18n/catalog.gen.json");
const outTs = path.join(web, "src/lib/i18n/keys.gen.ts");
const LOCALES = ["vi", "en"];
const PH = /\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;
const TAG = /<\/?([a-z][a-z0-9]*)>/g;

const seed = JSON.parse(readFileSync(seedPath, "utf8"));
const problems = [];
const keys = Object.keys(seed).sort();
for (const key of keys) {
  const v = seed[key];
  const sets = LOCALES.map((l) => {
    if (typeof v[l] !== "string" || !v[l].trim()) problems.push(`${key}.${l}: rỗng`);
    const text = v[l] ?? "";
    const names = [...text.matchAll(PH)].map((m) => m[1]);
    const tags = [...text.matchAll(TAG)].map((m) => `<${m[1]}>`);
    return [...new Set([...names, ...tags])].sort().join(",");
  });
  if (new Set(sets).size > 1) problems.push(`${key}: placeholder khác nhau (${sets.join(" | ")})`);
  if (Object.keys(v).sort().join() !== [...LOCALES].sort().join()) problems.push(`${key}: cần đúng ${LOCALES}`);
}
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}

const sorted = Object.fromEntries(keys.map((k) => [k, seed[k]]));
const json = JSON.stringify(sorted, null, 2) + "\n";
const params = keys.map((k) => {
  const names = [...new Set([...seed[k].vi.matchAll(PH)].map((m) => m[1]))].sort();
  const t = names.length ? `{ ${names.map((n) => `${n}: string | number`).join("; ")} }` : "null";
  return `  ${JSON.stringify(k)}: ${t};`;
});
const ts = `// Sinh tự động bởi scripts/gen-i18n.mjs từ db/seed/ui_messages.json. Không sửa tay: npm run i18n:types

export const MESSAGE_KEYS = [
${keys.map((k) => `  ${JSON.stringify(k)},`).join("\n")}
] as const;

export type MessageKey = (typeof MESSAGE_KEYS)[number];

/** Tham số {tên} của từng key (null = không có tham số). */
export type MessageParams = {
${params.join("\n")}
};
`;

if (process.argv.includes("--check")) {
  const same = existsSync(outJson) && existsSync(outTs) && readFileSync(outJson, "utf8") === json && readFileSync(outTs, "utf8") === ts;
  if (!same) {
    console.error("catalog.gen.json / keys.gen.ts lệch db/seed/ui_messages.json: chạy npm run i18n:types");
    process.exit(1);
  }
  console.log(`i18n: ${keys.length} key, khớp seed`);
} else {
  writeFileSync(outJson, json);
  writeFileSync(outTs, ts);
  console.log(`i18n: ${keys.length} key -> ${path.relative(web, outJson)}, ${path.relative(web, outTs)}`);
}
