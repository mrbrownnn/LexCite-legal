"""Đo chất lượng topology knowledge graph bằng Cypher trên Neo4j (sau `make graph-load`).

    python -m scripts.graph_quality [--as-of 2026-12-19] [--manifest data/manifest.real.jsonl] [--out FILE.md]

Hai nhóm phép đo:
  A. So với dữ liệu chuẩn: quan hệ cấp văn bản khai trong manifest (amends/amended_by, replaces/replaced_by, guides,
     partially_repealed_by) — tra từ trang chính thức. Cạnh sinh từ chính manifest (method=manifest) bị loại khi chấm
     bộ trích xuất, để không tự chấm điểm cho mình. Manifest có thể chưa đủ, nên precision là cận dưới.
  B. Ràng buộc cấu trúc: điều phải luôn đúng nếu graph đúng (mỗi Điều thuộc đúng một văn bản, phiên bản hiệu lực
     không chồng nhau, dẫn chiếu tới Điều tồn tại, trạng thái hiệu lực khớp quan hệ thay thế...).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
from datetime import date
from pathlib import Path

IMPORT_DIR = Path("data/neo4j/import")
TYPE_MAP = {"SUA_DOI_BO_SUNG": "amends", "THAY_THE": "replaces", "HUONG_DAN": "guides", "BAI_BO": "repeals"}


def cypher(query: str, password: str) -> list[dict]:
    """Chạy Cypher qua cypher-shell trong container neo4j (không cần driver Python)."""
    res = subprocess.run(
        ["docker", "compose", "--profile", "graph", "exec", "-T", "neo4j", "cypher-shell", "-u", "neo4j",
         "-p", password, "--format", "plain"],
        input=query, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip())
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    if not lines:
        return []
    rows = list(csv.reader(io.StringIO("\n".join(lines)), skipinitialspace=True))
    head = rows[0]
    return [dict(zip(head, (_val(v) for v in r))) for r in rows[1:]]


def _val(v: str):
    if v == "NULL":
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def write_truth(manifest: Path) -> int:
    """Quan hệ chuẩn cấp văn bản (src -> dst, loại) ra truth.csv cho LOAD CSV."""
    pairs: set[tuple[str, str, str]] = set()
    for line in manifest.open(encoding="utf-8"):
        d = json.loads(line)
        me = d["doc_id"]
        for t in d.get("amends", []):
            pairs.add((me, t, "amends"))
        for s in d.get("amended_by", []):
            pairs.add((s, me, "amends"))
        for t in d.get("replaces", []):
            pairs.add((me, t, "replaces"))
        for s in d.get("replaced_by", []):
            pairs.add((s, me, "replaces"))
        for t in d.get("guides", []):
            pairs.add((me, t, "guides"))
        for s in d.get("partially_repealed_by", []):
            pairs.add((s, me, "repeals"))
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    with (IMPORT_DIR / "truth.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst", "rel"])
        w.writerows(sorted(pairs))
    return len(pairs)


DOC_OF = "split({x}.id, ':')[0]"
PRED_DOC_EDGES = f"""
MATCH (s:Node)-[r:SUA_DOI_BO_SUNG|THAY_THE|HUONG_DAN|BAI_BO]->(t:Node)
WITH {DOC_OF.format(x='s')} AS src, {DOC_OF.format(x='t')} AS dst, type(r) AS typ, r.method AS method, r.uncertain AS unc
WHERE src <> dst AND EXISTS {{ MATCH (:Document {{id: src}}) }} AND EXISTS {{ MATCH (:Document {{id: dst}}) }}
WITH src, dst, CASE typ WHEN 'SUA_DOI_BO_SUNG' THEN 'amends' WHEN 'THAY_THE' THEN 'replaces'
               WHEN 'HUONG_DAN' THEN 'guides' ELSE 'repeals' END AS rel,
     collect(DISTINCT method) AS methods, all(u IN collect(unc) WHERE u) AS only_uncertain
"""


def eval_against_truth(pw: str) -> list[dict]:
    q = f"""
LOAD CSV WITH HEADERS FROM 'file:///truth.csv' AS t
WITH t WHERE EXISTS {{ MATCH (:Document {{id: t.src}}) }} AND EXISTS {{ MATCH (:Document {{id: t.dst}}) }}
WITH collect(t.src + '|' + t.dst + '|' + t.rel) AS truth
CALL () {{
  {PRED_DOC_EDGES}
  WHERE NOT only_uncertain
  RETURN collect(CASE WHEN any(m IN methods WHERE m <> 'manifest') THEN src + '|' + dst + '|' + rel END) AS extracted,
         collect(src + '|' + dst + '|' + rel) AS all_pred
}}
UNWIND ['amends', 'replaces', 'guides', 'repeals'] AS rel
WITH rel,
  [x IN truth WHERE x ENDS WITH '|' + rel] AS T,
  [x IN extracted WHERE x ENDS WITH '|' + rel] AS E,
  [x IN all_pred WHERE x ENDS WITH '|' + rel] AS A
RETURN rel, size(T) AS truth,
  size(E) AS extracted, size([x IN E WHERE x IN T]) AS extracted_tp,
  size(A) AS all_pred, size([x IN A WHERE x IN T]) AS all_tp,
  reduce(acc = '', x IN [x IN T WHERE NOT x IN A] | acc + x + ' ; ') AS missed,
  reduce(acc = '', x IN [x IN E WHERE NOT x IN T] | acc + x + ' ; ') AS extra;
"""
    return cypher(q, pw)


CHECKS: list[tuple[str, str, str]] = [
    # (tên, mô tả, Cypher trả về cột `bad` (số vi phạm) và `total`, tùy chọn `sample`)
    ("article_one_document", "Mỗi Điều thuộc đúng 1 văn bản",
     ("MATCH (a:Article) WITH a, COUNT { (a)-[:THUOC_VAN_BAN]->(:Document) } AS n "
     "RETURN sum(CASE WHEN n <> 1 THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN n <> 1 THEN a.id END)[..5] AS sample")),
    ("provision_same_document", "Khoản/Điểm nằm trong Điều của chính văn bản đó",
     ("MATCH (p:Provision)-[:THUOC_DIEU]->(a:Article)-[:THUOC_VAN_BAN]->(d:Document) "
     "RETURN sum(CASE WHEN p.doc_id <> d.id THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN p.doc_id <> d.id THEN p.id END)[..5] AS sample")),
    ("provision_has_parent", "Khoản/Điểm nào cũng gắn được vào Điều",
     ("MATCH (p:Provision) WHERE NOT p:Article "
     "RETURN sum(CASE WHEN NOT (p)-[:THUOC_DIEU]->() THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN NOT (p)-[:THUOC_DIEU]->() THEN p.id END)[..5] AS sample")),
    ("article_numbering_gaps", "Đánh số Điều liên tục 1..max trong mỗi văn bản (thiếu = có thể parse sót)",
     ("MATCH (a:Article)-[:THUOC_VAN_BAN]->(d:Document) WHERE a.number =~ '[0-9]+' "
     "WITH d, collect(toInteger(a.number)) AS nums "
     "WITH d, nums, reduce(m = 0, x IN nums | CASE WHEN x > m THEN x ELSE m END) AS mx "
     "WITH d, [i IN range(1, mx) WHERE NOT i IN nums] AS gaps, mx "
     "RETURN sum(size(gaps)) AS bad, sum(mx) AS total, "
     "collect(CASE WHEN size(gaps) > 0 THEN d.id + ' thiếu ' + "
      "reduce(acc = '', g IN gaps[..6] | acc + toString(g) + ',') END)[..8] AS sample")),
    ("version_overlap", "Không có 2 phiên bản của cùng điều khoản cùng hiệu lực một ngày",
     ("MATCH (v1:Version)-[:PHIEN_BAN_CUA]->(p)<-[:PHIEN_BAN_CUA]-(v2:Version) WHERE v1.id < v2.id "
     "AND coalesce(v1.valid_from, date('1900-01-01')) < coalesce(v2.valid_to, date('9999-12-31')) "
     "AND coalesce(v2.valid_from, date('1900-01-01')) < coalesce(v1.valid_to, date('9999-12-31')) "
     "WITH count(*) AS bad, collect(p.id)[..5] AS sample MATCH (v:Version) "
     "RETURN bad, count(v) AS total, sample")),
    ("in_force_doc_has_valid_text", "Văn bản 'Còn hiệu lực' có nội dung hiệu lực tại ngày kiểm tra",
     ("MATCH (d:Document) WHERE d.status = 'Còn hiệu lực' AND (d.effective_date IS NULL OR d.effective_date <= $asof) "
     "WITH d, COUNT { MATCH (v:Version)-[:PHIEN_BAN_CUA]->()-[:THUOC_DIEU]->(:Article)-[:THUOC_VAN_BAN]->(d) "
     "WHERE coalesce(v.valid_from, date('1900-01-01')) <= $asof AND coalesce(v.valid_to, date('9999-12-31')) > $asof } AS live "
     "RETURN sum(CASE WHEN live = 0 THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN live = 0 THEN d.id END)[..5] AS sample")),
    ("expired_doc_no_valid_text", "Văn bản 'Hết hiệu lực' không còn nội dung hiệu lực tại ngày kiểm tra",
     ("MATCH (d:Document) WHERE d.status = 'Hết hiệu lực' "
     "WITH d, COUNT { MATCH (v:Version)-[:PHIEN_BAN_CUA]->()-[:THUOC_DIEU]->(:Article)-[:THUOC_VAN_BAN]->(d) "
     "WHERE coalesce(v.valid_from, date('1900-01-01')) <= $asof AND coalesce(v.valid_to, date('9999-12-31')) > $asof } AS live "
     "RETURN sum(CASE WHEN live > 0 THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN live > 0 THEN d.id + ' (' + toString(live) + ')' END)[..5] AS sample")),
    ("replaced_doc_status", "Văn bản bị thay thế toàn bộ (bởi văn bản đã có hiệu lực) không còn ghi 'Còn hiệu lực'",
     ("MATCH (n:Document)-[r:THAY_THE]->(o:Document) WHERE NOT r.uncertain "
     "AND (n.effective_date IS NULL OR n.effective_date <= $asof) "
     "RETURN sum(CASE WHEN o.status = 'Còn hiệu lực' THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN o.status = 'Còn hiệu lực' THEN n.id + ' -> ' + o.id END)[..5] AS sample")),
    ("replace_cycles", "Không có vòng thay thế/sửa đổi giữa hai văn bản",
     ("MATCH (a:Document)-[:THAY_THE]->(b:Document)-[:THAY_THE]->(a) "
     "WITH count(*) AS bad, collect(a.id + ' <-> ' + b.id)[..5] AS sample MATCH (:Document)-[r:THAY_THE]->() "
     "RETURN bad, count(r) AS total, sample")),
    ("amendment_applied", "Cạnh sửa đổi tới một điều khoản có sinh phiên bản mới từ văn bản sửa đổi",
     ("MATCH (s)-[r:SUA_DOI_BO_SUNG]->(p:Provision) WHERE NOT r.uncertain "
     "WITH split(s.id, ':')[0] AS src, p "
     "WITH src, p, EXISTS { MATCH (v:Version)-[:PHIEN_BAN_CUA]->(p) WHERE v.source_doc_id = src } AS ok "
     "RETURN sum(CASE WHEN ok THEN 0 ELSE 1 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN NOT ok THEN src + ' -> ' + p.id END)[..5] AS sample")),
    ("guide_direction", "HUONG_DAN đi từ văn bản cấp dưới tới cấp trên (NĐ/TT hướng dẫn Luật/NĐ)",
     ("MATCH (s)-[r:HUONG_DAN]->(t) WITH DISTINCT split(s.id, ':')[0] AS a, split(t.id, ':')[0] AS b "
     "MATCH (da:Document {id: a}), (db:Document {id: b}) "
     "WITH da, db, {luat: 1, bo_luat: 1, nghi_quyet: 2, nghi_dinh: 3, quyet_dinh: 4, thong_tu: 5} AS rank "
     "WITH da, db, coalesce(rank[toLower(replace(da.doc_type, ' ', '_'))], 9) AS ra, "
     "coalesce(rank[toLower(replace(db.doc_type, ' ', '_'))], 9) AS rb "
     "RETURN sum(CASE WHEN ra < rb THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN ra < rb THEN da.id + ' (' + da.doc_type + ') -> ' + db.id END)[..5] AS sample")),
    ("dangling_reference", "Dẫn chiếu tới Điều/Khoản KHÔNG tồn tại trong văn bản đã nạp (lỗi trích hoặc parse sót)",
     ("MATCH (s)-[r:DAN_CHIEU|SUA_DOI_BO_SUNG|BAI_BO]->(t:Unresolved) WHERE t.id CONTAINS ':D' "
     "AND EXISTS { MATCH (:Document {id: split(t.id, ':')[0]}) } "
     "WITH count(r) AS bad, collect(DISTINCT t.id)[..8] AS sample "
     "MATCH ()-[r2:DAN_CHIEU|SUA_DOI_BO_SUNG|BAI_BO]->() RETURN bad, count(r2) AS total, sample")),
    ("implicit_parent_ref", "Dẫn chiếu không ghi tên văn bản trong NĐ/TT hướng dẫn trỏ tới Điều có thật của chính nó",
     ("MATCH (s)-[r:DAN_CHIEU]->(t:Unresolved) WHERE t.id CONTAINS ':D' "
      "AND split(s.id, ':')[0] = split(t.id, ':')[0] "
      "WITH r, s, t MATCH (d:Document {id: split(s.id, ':')[0]})-[:HUONG_DAN]->() "
      "WITH count(DISTINCT r) AS bad, collect(DISTINCT s.id + ' -> ' + t.id)[..6] AS sample "
      "CALL () { MATCH (s2)-[r2:DAN_CHIEU]->(t2) WHERE split(s2.id, ':')[0] = split(t2.id, ':')[0] "
      "AND EXISTS { MATCH (:Document {id: split(s2.id, ':')[0]})-[:HUONG_DAN]->() } RETURN count(r2) AS total } "
      "RETURN bad, total, sample")),
    ("self_loops", "Không có cạnh pháp lý tự trỏ vào chính nó",
     ("MATCH (a)-[r:DAN_CHIEU|SUA_DOI_BO_SUNG|THAY_THE|BAI_BO|HUONG_DAN]->(a) "
     "WITH count(r) AS bad, collect(a.id)[..5] AS sample MATCH ()-[r2:DAN_CHIEU|SUA_DOI_BO_SUNG|THAY_THE|BAI_BO|HUONG_DAN]->() "
     "RETURN bad, count(r2) AS total, sample")),
    ("term_defined_once", "Mỗi thuật ngữ chỉ được định nghĩa một lần trong cùng văn bản",
     ("MATCH (p)-[:DINH_NGHIA]->(t:Term) WITH t, split(p.id, ':')[0] AS doc, count(*) AS n "
     "RETURN sum(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
     "collect(CASE WHEN n > 1 THEN t.name + ' @ ' + doc END)[..5] AS sample")),
]


RE_SO_HIEU = re.compile(r"\b\d+/\d{4}/[A-ZĐ0-9\-]+\b")
RE_NAMES_LAW = re.compile(r"(sửa đổi|bổ sung|bãi bỏ).*\b(của|tại)\s+(bộ luật|luật|nghị định|thông tư|nghị quyết)\b", re.IGNORECASE)


def amend_scope(pw: str) -> tuple[int, int, list[str]]:
    """Cạnh sửa đổi/bãi bỏ có trỏ đúng văn bản mà tiêu đề Điều sửa đổi nêu tên/số hiệu không."""
    rows = cypher(
        "MATCH (s)-[r:SUA_DOI_BO_SUNG|BAI_BO]->(t) WHERE s.id CONTAINS ':D' AND t.id CONTAINS ':D' "
        "WITH r, split(s.id, ':')[0] + ':D' + split(split(s.id, ':D')[1], ':')[0] AS src_art, "
        "split(t.id, ':')[0] AS tdoc MATCH (a:Article {id: src_art}) OPTIONAL MATCH (d:Document {id: tdoc}) "
        "RETURN a.id AS art, a.heading AS heading, tdoc, coalesce(d.title, '') AS title, count(r) AS n;", pw)
    bad, total, sample = 0, 0, []
    for r in rows:
        h, tdoc, title, n = str(r["heading"] or ""), str(r["tdoc"]), str(r["title"]), int(r["n"])
        if not RE_NAMES_LAW.search(h):
            continue  # tiêu đề không nói sửa văn bản nào (vd. Điều 'Hiệu lực thi hành'): không chấm
        total += n
        # văn bản đích không có trong corpus, chỉ biết tên: id giữ chỗ "ext/<tên>" (core/graph/extract_edges.py)
        ext_name = tdoc[4:] if tdoc.startswith("ext/") else ""
        names_target = tdoc in h or (len(title) > 8 and title.lower() in h.lower()) or (
            bool(ext_name) and ext_name.lower() in h.lower())
        other_ids = [x for x in RE_SO_HIEU.findall(h) if x != tdoc]
        if not names_target and (other_ids or RE_NAMES_LAW.search(h)):
            bad += n
            if len(sample) < 6:
                sample.append(f"{r['art']} -> {tdoc} (tiêu đề: {h[:70]}…)")
    return bad, total, sample


def run(as_of: str, manifest: Path, pw: str) -> str:
    n_truth = write_truth(manifest)
    out = [f"# Chất lượng topology knowledge graph (ngày kiểm tra {as_of})", ""]
    sizes = cypher("MATCH (d:Document) WITH count(d) AS docs MATCH ()-[r]->() RETURN docs, count(r) AS rels", pw)[0]
    out += [f"Graph: {sizes['docs']} văn bản, {sizes['rels']} quan hệ. Quan hệ chuẩn trong manifest: {n_truth}.", ""]

    out += ["## A. Quan hệ cấp văn bản so với manifest (dữ liệu chuẩn)", "",
            "| Loại | Chuẩn | Trích xuất (bỏ cạnh từ manifest) | Precision | Recall | Toàn graph | Recall toàn graph |",
            "|---|---|---|---|---|---|---|"]
    missed_all, extra_all = [], []
    for r in eval_against_truth(pw):
        t, e, etp, a, atp = r["truth"], r["extracted"], r["extracted_tp"], r["all_pred"], r["all_tp"]
        p = f"{etp / e:.2f}" if e else "–"
        rc = f"{etp / t:.2f}" if t else "–"
        rca = f"{atp / t:.2f}" if t else "–"
        out.append(f"| {r['rel']} | {t} | {e} ({etp} đúng) | {p} | {rc} | {a} ({atp} đúng) | {rca} |")
        missed_all += [m for m in str(r["missed"] or "").split(" ; ") if m.strip()]
        extra_all += [m for m in str(r["extra"] or "").split(" ; ") if m.strip()]
    out += ["", "Precision là cận dưới: manifest chỉ khai các quan hệ chính, có thể thiếu.", ""]
    if missed_all:
        out += ["Quan hệ chuẩn mà graph bỏ sót:", ""] + [f"- `{m}`" for m in missed_all[:30]] + [""]
    if extra_all:
        out += ["Quan hệ trích xuất được nhưng manifest không khai (sai, hoặc manifest thiếu — cần người xem):", ""]
        out += [f"- `{m}`" for m in extra_all[:40]] + [""]

    out += ["## B. Ràng buộc cấu trúc", "", "| Kiểm tra | Vi phạm | Tổng | Tỉ lệ đúng | Ví dụ |", "|---|---|---|---|---|"]
    score = []
    for name, desc, q in CHECKS:
        q = q.replace("$asof", f"date('{as_of}')")
        q = (f"CALL () {{ {q} }} RETURN bad, total, "
             "reduce(acc = '', x IN coalesce(sample, []) | acc + toString(x) + ' ; ') AS sample")
        try:
            r = cypher(q + ";", pw)[0]
        except RuntimeError as exc:
            out.append(f"| {desc} (`{name}`) | lỗi | | | {str(exc)[:80]} |")
            continue
        bad, total = r.get("bad") or 0, r.get("total") or 0
        ok = 1 - bad / total if total else 1.0
        score.append(ok)
        sample = str(r.get("sample") or "").strip(" ;")[:200]
        out.append(f"| {desc} (`{name}`) | {bad} | {total} | {ok:.3f} | {sample.replace('|', '/')} |")
    bad, total, sample = amend_scope(pw)
    ok = 1 - bad / total if total else 1.0
    score.append(ok)
    out.append(f"| Sửa đổi/bãi bỏ trỏ đúng văn bản nêu trong tiêu đề Điều sửa đổi (`amend_scope`) | {bad} | {total} "
               f"| {ok:.3f} | {' ; '.join(sample).replace('|', '/')[:300]} |")
    if score:
        out += ["", f"Điểm cấu trúc trung bình: **{sum(score) / len(score):.3f}** ({len(score)} kiểm tra)."]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--as-of", default=date.today().isoformat())
    ap.add_argument("--manifest", type=Path, default=Path("data/manifest.real.jsonl"))
    ap.add_argument("--password", default="legalgraph")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    report = run(a.as_of, a.manifest, a.password)
    print(report)
    if a.out:
        a.out.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
