"""Đo chất lượng topology knowledge graph bằng Cypher trên Neo4j (sau `make graph-load`).

    python -m scripts.graph_quality [--as-of 2026-12-19] [--manifest data/manifest.real.jsonl] [--out FILE.md]

Kết nối: NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD (mặc định như compose dev).

Ba nhóm phép đo:
  A. So với dữ liệu chuẩn: quan hệ cấp văn bản khai trong manifest (amends/amended_by, replaces/replaced_by, guides,
     partially_repealed_by) — tra từ trang chính thức. Cạnh sinh từ chính manifest (method=manifest) bị loại khi chấm
     bộ trích xuất, để không tự chấm điểm cho mình. Manifest có thể chưa đủ, nên precision là cận dưới.
  B. Ràng buộc cấu trúc: điều phải luôn đúng nếu graph đúng (mỗi Điều thuộc đúng một văn bản, phiên bản hiệu lực
     không chồng nhau, dẫn chiếu tới Điều tồn tại, trạng thái hiệu lực khớp quan hệ thay thế...).
  C. Số liệu mô tả (không chấm điểm): cỡ graph theo nhãn, nút hub, thuật ngữ dùng chung.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

Run = Callable[..., list[dict]]


def load_truth(manifest: Path) -> list[str]:
    """Quan hệ chuẩn cấp văn bản khai trong manifest, dạng "src|dst|loại"."""
    pairs: set[tuple[str, str, str]] = set()
    for line in manifest.open(encoding="utf-8"):
        d = json.loads(line)
        me = d["doc_id"]
        pairs |= {(me, t, "amends") for t in d.get("amends", [])}
        pairs |= {(s, me, "amends") for s in d.get("amended_by", [])}
        pairs |= {(me, t, "replaces") for t in d.get("replaces", [])}
        pairs |= {(s, me, "replaces") for s in d.get("replaced_by", [])}
        pairs |= {(me, t, "guides") for t in d.get("guides", [])}
        pairs |= {(s, me, "repeals") for s in d.get("partially_repealed_by", [])}
    return ["|".join(x) for x in sorted(pairs)]


DOC_OF = "split({x}.id, ':')[0]"
PRED_DOC_EDGES = f"""
MATCH (s:Node)-[r:SUA_DOI_BO_SUNG|THAY_THE|HUONG_DAN|BAI_BO]->(t:Node)
WITH {DOC_OF.format(x='s')} AS src, {DOC_OF.format(x='t')} AS dst, type(r) AS typ, r.method AS method, r.uncertain AS unc
WHERE src <> dst AND EXISTS {{ MATCH (:Document {{id: src}}) }} AND EXISTS {{ MATCH (:Document {{id: dst}}) }}
WITH src, dst, CASE typ WHEN 'SUA_DOI_BO_SUNG' THEN 'amends' WHEN 'THAY_THE' THEN 'replaces'
               WHEN 'HUONG_DAN' THEN 'guides' ELSE 'repeals' END AS rel,
     collect(DISTINCT method) AS methods, all(u IN collect(unc) WHERE u) AS only_uncertain
"""


def eval_against_truth(run: Run, truth: list[str]) -> list[dict]:
    return run(f"""
UNWIND $truth AS line
WITH line, split(line, '|') AS t
WHERE EXISTS {{ MATCH (:Document {{id: t[0]}}) }} AND EXISTS {{ MATCH (:Document {{id: t[1]}}) }}
WITH collect(line) AS truth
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
  [x IN T WHERE NOT x IN A] AS missed, [x IN E WHERE NOT x IN T] AS extra
""", truth=truth)


# Cấp hiệu lực: nghị quyết của Quốc hội ngang luật (được phép sửa luật), nghị quyết khác đứng dưới luật.
_RANK = ("CASE WHEN {d}.id =~ '.*/QH[0-9]+' THEN 1 WHEN {d}.doc_type = 'Nghị quyết' THEN 2 "
         "WHEN {d}.doc_type = 'Nghị định' THEN 3 WHEN {d}.doc_type = 'Quyết định' THEN 4 "
         "WHEN {d}.doc_type STARTS WITH 'Thông tư' THEN 5 ELSE 9 END")
_FROM = "coalesce({v}.valid_from, date('1900-01-01'))"
_TO = "coalesce({v}.valid_to, date('9999-12-31'))"
_LEGAL = "DAN_CHIEU|SUA_DOI_BO_SUNG|THAY_THE|BAI_BO|HUONG_DAN|DINH_NGHIA"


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
    ("amendment_applied", ("Cạnh sửa đổi tới một điều khoản (kể cả điểm nằm trong chunk của khoản) có sinh phiên bản mới "
                           "từ văn bản sửa đổi; bỏ qua sửa tên Điều (không đổi nội dung khoản nào)"),
     ("MATCH (s)-[r:SUA_DOI_BO_SUNG]->(p:Provision|SubProvision) WHERE NOT r.uncertain AND r.method <> 'amend_title' "
     "WITH DISTINCT split(s.id, ':')[0] AS src, p "
     "OPTIONAL MATCH (p)-[:THUOC_DIEU]->(up) WHERE p:SubProvision "
     "WITH src, p, EXISTS { MATCH (v:Version)-[:PHIEN_BAN_CUA]->(q:Provision) WHERE v.source_doc_id = src "
     "AND (q = p OR q = up OR q.id STARTS WITH p.id + ':') } AS ok "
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
    ("domain_range", ("Mỗi loại cạnh nối đúng loại nút (thay thế: văn bản → văn bản; hướng dẫn: từ văn bản; "
                      "định nghĩa: điều khoản → thuật ngữ; sửa đổi: tới điều khoản, hoặc phụ lục khi chỉ sửa một phần phụ lục)"),
     (f"MATCH (s)-[r:{_LEGAL}]->(t) WITH s, r, t, CASE type(r) "
      "WHEN 'THAY_THE' THEN s:Document AND NOT t.id CONTAINS ':' WHEN 'HUONG_DAN' THEN s:Document AND NOT t:Term "
      "WHEN 'DINH_NGHIA' THEN s.id CONTAINS ':' AND t:Term WHEN 'SUA_DOI_BO_SUNG' THEN t.id CONTAINS ':D' "
      "OR (r.method = 'amend_appendix' AND t.id CONTAINS ':PL') "
      "ELSE NOT t:Term END AS ok "
      "RETURN sum(CASE WHEN ok THEN 0 ELSE 1 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN NOT ok THEN type(r) + ' ' + s.id + ' -> ' + t.id END)[..5] AS sample")),
    ("edge_unique", "Không có hai cạnh cùng loại giữa cùng một cặp nút",
     (f"MATCH (s)-[r:{_LEGAL}]->(t) WITH s, t, type(r) AS ty, count(*) AS n "
      "RETURN sum(n - 1) AS bad, sum(n) AS total, collect(CASE WHEN n > 1 THEN ty + ' ' + s.id + ' -> ' + t.id END)[..5] AS sample")),
    ("edge_contradiction", "Không vừa sửa đổi vừa bãi bỏ một điều khoản từ cùng một câu; không vừa thay thế vừa hướng dẫn cùng văn bản",
     ("MATCH (s)-[r:SUA_DOI_BO_SUNG|THAY_THE|BAI_BO|HUONG_DAN]->(t) WHERE NOT r.uncertain "
      "WITH s, t, collect(DISTINCT type(r)) AS ts "
      "WITH s, t, ('SUA_DOI_BO_SUNG' IN ts AND 'BAI_BO' IN ts) OR ('THAY_THE' IN ts AND 'HUONG_DAN' IN ts) AS x "
      "RETURN sum(CASE WHEN x THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN x THEN s.id + ' -> ' + t.id END)[..5] AS sample")),
    ("action_time_order", "Văn bản sửa đổi / bãi bỏ / thay thế / hướng dẫn không ban hành trước văn bản bị tác động",
     ("MATCH (s)-[r:SUA_DOI_BO_SUNG|THAY_THE|BAI_BO|HUONG_DAN]->(t) WHERE NOT r.uncertain "
      "WITH DISTINCT type(r) AS ty, split(s.id, ':')[0] AS a, split(t.id, ':')[0] AS b "
      "MATCH (x:Document {id: a}), (y:Document {id: b}) WHERE x.issued_date IS NOT NULL AND y.issued_date IS NOT NULL "
      "WITH ty, a, b, x.issued_date < y.issued_date AS early "
      "RETURN sum(CASE WHEN early THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN early THEN ty + ' ' + a + ' -> ' + b END)[..5] AS sample")),
    ("action_rank", "Văn bản cấp dưới không sửa đổi / bãi bỏ / thay thế văn bản cấp trên",
     ("MATCH (s)-[r:SUA_DOI_BO_SUNG|THAY_THE|BAI_BO]->(t) WHERE NOT r.uncertain "
      "WITH DISTINCT type(r) AS ty, split(s.id, ':')[0] AS a, split(t.id, ':')[0] AS b "
      "MATCH (x:Document {id: a}), (y:Document {id: b}) "
      f"WITH ty, a, b, {_RANK.format(d='x')} > {_RANK.format(d='y')} AS low "
      "RETURN sum(CASE WHEN low THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN low THEN ty + ' ' + a + ' -> ' + b END)[..5] AS sample")),
    ("version_interval", ("Phiên bản có khoảng hiệu lực hợp lệ (0 ngày chỉ khi một văn bản khác sửa đúng ngày phiên bản đó "
                          "bắt đầu, tức nội dung chưa từng được áp dụng)"),
     ("MATCH (v:Version) WITH v, v.valid_from > v.valid_to OR (v.valid_from = v.valid_to AND NOT EXISTS { "
      "MATCH (s:Node)-[:SUA_DOI_BO_SUNG|BAI_BO|THAY_THE]->(t:Node) WHERE s.doc_id <> v.source_doc_id "
      "AND split(t.id, ':')[0] = v.doc_id AND (v.provision_id = t.id OR v.provision_id STARTS WITH t.id + ':' OR t.id STARTS WITH v.provision_id + ':') }) AS x "
      "RETURN sum(CASE WHEN x THEN 1 ELSE 0 END) AS bad, count(*) AS total, collect(CASE WHEN x THEN v.id END)[..5] AS sample")),
    ("version_gap", "Chuỗi phiên bản của một điều khoản liền nhau, trừ khi bị bãi bỏ ở giữa",
     (f"MATCH (p:Provision)<-[:PHIEN_BAN_CUA]-(v:Version) WITH p, v ORDER BY {_FROM.format(v='v')}, {_TO.format(v='v')} "
      "WITH p, collect(v) AS vs WHERE size(vs) > 1 UNWIND range(0, size(vs) - 2) AS i "
      "WITH p, vs[i].valid_to AS ends, vs[i + 1].valid_from AS starts "
      "RETURN sum(CASE WHEN ends < starts THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN ends < starts THEN p.id + ' ' + toString(ends) + '..' + toString(starts) END)[..5] AS sample")),
    ("version_has_edge", "Phiên bản sinh từ văn bản khác có cạnh sửa đổi / bãi bỏ tương ứng tới điều khoản (hoặc cha, con của nó)",
     ("MATCH (v:Version)-[:PHIEN_BAN_CUA]->(p) WHERE v.source_doc_id <> v.doc_id "
      "WITH v, p, split(p.id, ':') AS q "
      "WITH v, p, [i IN range(0, size(q) - 1) | reduce(a = q[0], x IN q[1..i + 1] | a + ':' + x)] AS up "
      "WITH v, EXISTS { MATCH (s:Node {doc_id: v.source_doc_id})-[:SUA_DOI_BO_SUNG|BAI_BO]->(t) "
      "WHERE t.id IN up OR t.id STARTS WITH p.id + ':' } "
      # sửa phụ lục cũ đã được văn bản chứa p thay bằng phụ lục mới: nội dung sửa nằm ở phụ lục mới
      "OR EXISTS { MATCH (:Node {doc_id: v.source_doc_id})-[:SUA_DOI_BO_SUNG {method: 'amend_appendix'}]->(old)"
      "<-[:BAI_BO {method: 'replace_appendix'}]-(:Node {doc_id: v.doc_id}) WHERE p.id CONTAINS ':PL' } AS ok "
      "RETURN sum(CASE WHEN ok THEN 0 ELSE 1 END) AS bad, count(*) AS total, collect(CASE WHEN NOT ok THEN v.id END)[..5] AS sample")),
    ("amended_text_is_content", "Phiên bản sửa đổi chứa câu chữ mới, không phải câu lệnh sửa đổi (\"Sửa đổi cụm từ ... thành ...\")",
     ("MATCH (v:Version) WHERE v.source_doc_id <> v.doc_id "
      "WITH v, v.head =~ '(?s)([0-9]+[a-zđ]?[.] ?|[a-zđ][)] ?)?(Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Thay cụm|Bỏ) .*' AS x "
      "RETURN sum(CASE WHEN x THEN 1 ELSE 0 END) AS bad, count(*) AS total, collect(CASE WHEN x THEN v.id END)[..5] AS sample")),
    ("repealed_not_live", "Điều khoản bị bãi bỏ bởi văn bản đã có hiệu lực không còn phiên bản hiệu lực tại ngày kiểm tra",
     ("MATCH (s)-[r:BAI_BO]->(p:Provision) WHERE NOT r.uncertain "
      "MATCH (d:Document {id: split(s.id, ':')[0]}) WHERE d.effective_date <= $asof "
      f"WITH DISTINCT d, p, EXISTS {{ MATCH (v:Version)-[:PHIEN_BAN_CUA]->(p) WHERE {_FROM.format(v='v')} <= $asof "
      f"AND {_TO.format(v='v')} > $asof AND {_FROM.format(v='v')} <= d.effective_date }} AS live "
      "RETURN sum(CASE WHEN live THEN 1 ELSE 0 END) AS bad, count(*) AS total, "
      "collect(CASE WHEN live THEN d.id + ' -> ' + p.id END)[..5] AS sample")),
    ("no_orphans", "Không có nút rời (ngoài GraphMeta)",
     ("MATCH (n) WHERE NOT n:GraphMeta WITH n, NOT (n)--() AS x "
      "RETURN sum(CASE WHEN x THEN 1 ELSE 0 END) AS bad, count(*) AS total, collect(CASE WHEN x THEN n.id END)[..5] AS sample")),
]


RE_SO_HIEU = re.compile(r"\b\d+/\d{4}/[A-ZĐ0-9\-]+\b")
# "một số điều của luật, nghị quyết của Quốc hội" không nêu văn bản nào: từng khoản con nêu tên, nên không chấm theo tiêu đề.
RE_NAMES_LAW = re.compile(r"(sửa đổi|bổ sung|bãi bỏ).*\b(của|tại)\s+(bộ luật|luật|nghị định|thông tư|nghị quyết)\b(?!\s*(,|$))",
                          re.IGNORECASE)


def amend_scope(run: Run) -> tuple[int, int, list[str]]:
    """Cạnh sửa đổi/bãi bỏ có trỏ đúng văn bản mà tiêu đề Điều sửa đổi nêu tên/số hiệu không."""
    rows = run(
        "MATCH (s)-[r:SUA_DOI_BO_SUNG|BAI_BO]->(t) WHERE s.id CONTAINS ':D' AND t.id CONTAINS ':D' "
        "WITH r, split(s.id, ':')[0] + ':D' + split(split(s.id, ':D')[1], ':')[0] AS src_art, "
        "split(t.id, ':')[0] AS tdoc MATCH (a:Article {id: src_art}) OPTIONAL MATCH (d:Document {id: tdoc}) "
        "RETURN a.id AS art, a.heading AS heading, tdoc, coalesce(d.title, '') AS title, count(r) AS n")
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


RE_NAME_YEAR = re.compile(r"\b(?:Bộ luật|Luật)\s+[^\d,;.()“”]*?\s+năm\s+(\d{4})\b")


def evidence_target(run: Run) -> tuple[int, int, list[str]]:
    """Câu dẫn chiếu nêu đúng một số hiệu, hoặc đúng một "Luật ... năm N": văn bản đích phải khớp."""
    rows = run("MATCH (s)-[r:DAN_CHIEU]->(t) WHERE NOT r.uncertain WITH s, r, t, split(t.id, ':')[0] AS tdoc "
               "OPTIONAL MATCH (d:Document {id: tdoc}) "
               "RETURN s.id AS src, t.id AS dst, tdoc, r.evidence AS ev, d.issued_date.year AS year")
    bad, total, sample = 0, 0, []
    for x in rows:
        ids, years = set(RE_SO_HIEU.findall(x["ev"])), set(RE_NAME_YEAR.findall(x["ev"]))
        if len(ids) == 1:
            ok = x["tdoc"] in ids
        elif not ids and len(years) == 1 and x["year"]:
            ok = str(x["year"]) in years
        else:
            continue
        total += 1
        if not ok:
            bad += 1
            sample.append(f"{x['src']} -> {x['dst']} ({x['ev'][:80]})")
    return bad, total, sample[:5]


def describe(run: Run) -> list[str]:
    """Số liệu mô tả: không có đúng/sai, để người đọc nhận ra bất thường."""
    out = ["## C. Số liệu mô tả", "", "| Nhãn | Số nút |", "|---|---|"]
    out += [f"| {x['l']} | {x['n']} |" for x in run(
        "MATCH (n) UNWIND labels(n) AS l WITH l, count(*) AS n WHERE l <> 'Node' RETURN l, n ORDER BY n DESC")]
    out += ["", "| Cạnh | Số cạnh | Chưa chắc chắn |", "|---|---|---|"]
    out += [f"| {x['t']} | {x['n']} | {x['u']} |" for x in run(
        "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n, count(CASE WHEN r.uncertain THEN 1 END) AS u ORDER BY n DESC")]
    hubs = run(f"MATCH (n:Node)<-[r:{_LEGAL}]-() WITH n, count(r) AS deg ORDER BY deg DESC LIMIT 8 RETURN n.id AS id, deg")
    out += ["", "Nút có nhiều cạnh đi vào nhất: " + ", ".join(f"`{x['id']}` ({x['deg']})" for x in hubs) + "."]
    terms = run("MATCH (p)-[:DINH_NGHIA]->(t:Term) WITH t, count(DISTINCT split(p.id, ':')[0]) AS docs "
                "RETURN count(*) AS n, count(CASE WHEN docs > 1 THEN 1 END) AS shared")[0]
    out += [(f"Thuật ngữ được định nghĩa ở nhiều văn bản: {terms['shared']}/{terms['n']} "
             "(nghĩa nằm ở điều khoản nguồn của cạnh; truy vấn luôn lọc theo văn bản)."), ""]
    return out


def report(as_of: str, manifest: Path, run: Run) -> str:
    truth = load_truth(manifest)
    out = [f"# Chất lượng topology knowledge graph (ngày kiểm tra {as_of})", ""]
    sizes = run("MATCH (d:Document) WITH count(d) AS docs MATCH ()-[r]->() RETURN docs, count(r) AS rels")[0]
    out += [f"Graph: {sizes['docs']} văn bản, {sizes['rels']} quan hệ. Quan hệ chuẩn trong manifest: {len(truth)}.", ""]

    out += ["## A. Quan hệ cấp văn bản so với manifest (dữ liệu chuẩn)", "",
            "| Loại | Chuẩn | Trích xuất (bỏ cạnh từ manifest) | Precision | Recall | Toàn graph | Recall toàn graph |",
            "|---|---|---|---|---|---|---|"]
    missed_all, extra_all = [], []
    for r in eval_against_truth(run, truth):
        t, e, etp, a, atp = r["truth"], r["extracted"], r["extracted_tp"], r["all_pred"], r["all_tp"]
        p = f"{etp / e:.2f}" if e else "–"
        rc = f"{etp / t:.2f}" if t else "–"
        rca = f"{atp / t:.2f}" if t else "–"
        out.append(f"| {r['rel']} | {t} | {e} ({etp} đúng) | {p} | {rc} | {a} ({atp} đúng) | {rca} |")
        missed_all += r["missed"]
        extra_all += r["extra"]
    out += ["", "Precision là cận dưới: manifest chỉ khai các quan hệ chính, có thể thiếu.", ""]
    if missed_all:
        out += ["Quan hệ chuẩn mà graph bỏ sót:", ""] + [f"- `{m}`" for m in missed_all[:30]] + [""]
    if extra_all:
        out += ["Quan hệ trích xuất được nhưng manifest không khai (sai, hoặc manifest thiếu — cần người xem):", ""]
        out += [f"- `{m}`" for m in extra_all[:40]] + [""]

    out += ["## B. Ràng buộc cấu trúc", "", "| Kiểm tra | Vi phạm | Tổng | Tỉ lệ đúng | Ví dụ |", "|---|---|---|---|---|"]
    score = []

    def row(desc: str, name: str, bad: int, total: int, sample: list) -> None:
        ok = 1 - bad / total if total else 1.0
        score.append(ok)
        ex = " ; ".join(map(str, sample)).replace("|", "/").replace("\n", " ")[:300]
        out.append(f"| {desc} (`{name}`) | {bad} | {total} | {ok:.3f} | {ex} |")

    for name, desc, q in CHECKS:
        r = run(q, asof=date.fromisoformat(as_of))[0]
        row(desc, name, r["bad"] or 0, r["total"] or 0, r["sample"] or [])
    row("Sửa đổi/bãi bỏ trỏ đúng văn bản nêu trong tiêu đề Điều sửa đổi", "amend_scope", *amend_scope(run))
    row("Dẫn chiếu trỏ đúng văn bản có số hiệu / năm nêu trong câu", "evidence_target", *evidence_target(run))
    if score:
        out += ["", f"Điểm cấu trúc trung bình: **{sum(score) / len(score):.3f}** ({len(score)} kiểm tra).", ""]
    out += describe(run)
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--as-of", default=date.today().isoformat())
    ap.add_argument("--manifest", type=Path, default=Path("data/manifest.real.jsonl"))
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    from neo4j import GraphDatabase, RoutingControl

    env = os.environ
    with GraphDatabase.driver(
            env.get("NEO4J_URI", "bolt://localhost:7687"),
            auth=(env.get("NEO4J_USER", "neo4j"), env.get("NEO4J_PASSWORD", "legalgraph")),
            notifications_min_severity="OFF") as driver:

        def run(query: str, **params) -> list[dict]:
            return [r.data() for r in driver.execute_query(
                query, params, routing_=RoutingControl.READ, database_=env.get("NEO4J_DATABASE", "neo4j")).records]

        text = report(a.as_of, a.manifest, run)
    print(text)
    if a.out:
        a.out.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
