import sys

import pytest

pytest.importorskip("pypdf")

from core.ingest.ocr import OCRUnavailable, extract_pdf_text, ingest_pdf

LINES = ["LUAT", "MAU THU NGHIEM", "Dieu 1. Pham vi dieu chinh", "Luat nay quy dinh ve phi thu nghiem rat dai."]


def make_pdf(path, pages: list[list[str]]) -> None:
    """Sinh PDF tối thiểu (Helvetica, ASCII) — trang rỗng mô phỏng trang scan."""
    objs: list[bytes] = []
    n = len(pages)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    font_id = 3 + 2 * n
    for i, lines in enumerate(pages):
        ops = ["BT", "/F1 12 Tf", "14 TL", "50 780 Td"] + [f"({ln}) Tj T*" for ln in lines] + ["ET"]
        stream = "\n".join(ops).encode() if lines else b""
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {4 + 2 * i} 0 R "
                    f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def test_text_pdf_no_ocr(tmp_path):
    p = tmp_path / "a.pdf"
    make_pdf(p, [LINES])
    text, used = extract_pdf_text(p, ocr_page=lambda *a: pytest.fail("không được OCR trang có text"))
    assert "Dieu 1. Pham vi dieu chinh" in text and not used
    doc, _ = ingest_pdf(p, doc_id="01/2090/QH99", title="Luật Mẫu")
    assert doc.ocr is False


def test_scanned_page_uses_ocr(tmp_path):
    p = tmp_path / "scan.pdf"
    make_pdf(p, [LINES, []])
    calls = []

    def fake_ocr(page, index, path):
        calls.append(index)
        return "Điều 2. Đối tượng áp dụng"

    doc, text = ingest_pdf(p, doc_id="01/2090/QH99", title="Luật Mẫu", ocr_page=fake_ocr)
    assert calls == [1]
    assert doc.ocr is True and "Điều 2. Đối tượng áp dụng" in text


def test_ocr_unavailable_is_clear(tmp_path, monkeypatch):
    p = tmp_path / "scan.pdf"
    make_pdf(p, [[]])
    monkeypatch.setitem(sys.modules, "pytesseract", None)  # giả lập chưa cài
    with pytest.raises(OCRUnavailable, match="pytesseract"):
        extract_pdf_text(p)
