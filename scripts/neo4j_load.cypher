// Nạp CSV do scripts/export_neo4j.py sinh ra (thư mục /import trong container). Chạy lại được: xóa sạch rồi nạp.
MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS;

CREATE CONSTRAINT node_id IF NOT EXISTS FOR (n:Node) REQUIRE n.id IS UNIQUE;
CREATE INDEX version_provision IF NOT EXISTS FOR (v:Version) ON (v.provision_id);
CREATE FULLTEXT INDEX text_ft IF NOT EXISTS FOR (n:Article|Version) ON EACH [n.text];

LOAD CSV WITH HEADERS FROM 'file:///documents.csv' AS r
CREATE (:Node:Document {id: r.id, title: r.title, doc_type: r.doc_type, issuer: r.issuer, status: r.status,
  issued_date: CASE r.issued_date WHEN '' THEN null ELSE date(r.issued_date) END,
  effective_date: CASE r.effective_date WHEN '' THEN null ELSE date(r.effective_date) END,
  expiry_date: CASE r.expiry_date WHEN '' THEN null ELSE date(r.expiry_date) END,
  legal_field: r.legal_field, source_url: r.source_url});

LOAD CSV WITH HEADERS FROM 'file:///articles.csv' AS r
CALL (r) {
  MERGE (a:Node {id: r.id}) SET a:Article, a.number = r.number, a.heading = r.heading, a.text = r.text
  WITH a MATCH (d:Document {id: r.doc_id}) MERGE (a)-[:THUOC_VAN_BAN]->(d)
} IN TRANSACTIONS OF 2000 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///provisions.csv' AS r
CALL (r) {
  MERGE (p:Node {id: r.id}) SET p:Provision, p.citation = r.citation, p.doc_id = r.doc_id
  WITH p MATCH (a:Article {id: r.article_id}) WHERE a <> p MERGE (p)-[:THUOC_DIEU]->(a)
} IN TRANSACTIONS OF 2000 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///versions.csv' AS r
CALL (r) {
  CREATE (v:Version {id: r.id, provision_id: r.provision_id, source_doc_id: r.source_doc_id, kind: r.kind,
    text: r.text, breadcrumb: r.breadcrumb,
    valid_from: CASE r.valid_from WHEN '' THEN null ELSE date(r.valid_from) END,
    valid_to: CASE r.valid_to WHEN '' THEN null ELSE date(r.valid_to) END})
  WITH v MATCH (p:Provision {id: r.provision_id}) MERGE (v)-[:PHIEN_BAN_CUA]->(p)
} IN TRANSACTIONS OF 2000 ROWS;

// Cạnh pháp lý: tạo nút thiếu (thuật ngữ / văn bản chưa nạp) rồi nối theo đúng loại.
LOAD CSV WITH HEADERS FROM 'file:///edges.csv' AS r
CALL (r) {
  MERGE (s:Node {id: r.src})
  MERGE (t:Node {id: r.dst})
  FOREACH (_ IN CASE WHEN r.dst STARTS WITH 'term:' THEN [1] ELSE [] END | SET t:Term, t.name = substring(r.dst, 5))
  WITH s, t, r, {evidence: r.evidence, confidence: toFloat(r.confidence), method: r.method,
                 uncertain: r.uncertain = 'True'} AS props
  FOREACH (_ IN CASE r.type WHEN 'SUA_DOI_BO_SUNG' THEN [1] ELSE [] END | CREATE (s)-[x:SUA_DOI_BO_SUNG]->(t) SET x = props)
  FOREACH (_ IN CASE r.type WHEN 'THAY_THE' THEN [1] ELSE [] END | CREATE (s)-[x:THAY_THE]->(t) SET x = props)
  FOREACH (_ IN CASE r.type WHEN 'BAI_BO' THEN [1] ELSE [] END | CREATE (s)-[x:BAI_BO]->(t) SET x = props)
  FOREACH (_ IN CASE r.type WHEN 'HUONG_DAN' THEN [1] ELSE [] END | CREATE (s)-[x:HUONG_DAN]->(t) SET x = props)
  FOREACH (_ IN CASE r.type WHEN 'DAN_CHIEU' THEN [1] ELSE [] END | CREATE (s)-[x:DAN_CHIEU]->(t) SET x = props)
  FOREACH (_ IN CASE r.type WHEN 'DINH_NGHIA' THEN [1] ELSE [] END | CREATE (s)-[x:DINH_NGHIA]->(t) SET x = props)
} IN TRANSACTIONS OF 2000 ROWS;

MATCH (n:Node) WHERE NOT n:Document AND NOT n:Article AND NOT n:Provision AND NOT n:Term SET n:Unresolved;

// Điểm/Khoản được dẫn chiếu nhưng không tách thành chunk riêng (nằm trong chunk của Khoản/Điều cha): gắn vào cha gần nhất.
MATCH (n:Unresolved) WHERE n.id CONTAINS ':D'
WITH n, split(n.id, ':') AS parts
WITH n, [i IN range(size(parts) - 1, 2, -1) | reduce(s = parts[0], p IN parts[1..i] | s + ':' + p)] AS ancestors
CALL (n, ancestors) {
  UNWIND ancestors AS aid
  MATCH (p:Node {id: aid}) WHERE p:Provision OR p:Article
  RETURN p LIMIT 1
}
REMOVE n:Unresolved SET n:SubProvision
MERGE (n)-[:THUOC_DIEU]->(p);

// Đích chưa xác định của cạnh chờ xác nhận (uncertain, chưa áp vào hiệu lực): tách khỏi Unresolved.
MATCH (n:Node) WHERE n.id STARTS WITH '?' REMOVE n:Unresolved SET n:PendingTarget;
// Văn bản ngoài corpus được nêu tên (ext/<tên>): nhãn riêng.
MATCH (n:Node) WHERE n.id STARTS WITH 'ext/' REMOVE n:Unresolved SET n:External;
