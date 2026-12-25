-- Cạnh knowledge graph chuyển sang Neo4j (core/store/neo4j_graph.py). Bảng này dựng lại được từ corpus nên xóa hẳn;
-- quyết định duyệt tay (legal_edge_reviews) là dữ liệu gốc, giữ lại. Sau migration chạy scripts/load_corpus.py.
DROP TABLE IF EXISTS legal_edges;
