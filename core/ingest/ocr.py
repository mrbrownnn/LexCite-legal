"""Trích text từ PDF, OCR các trang scan bằng Tesseract (tiếng Việt).

- Trang có lớp text: lấy bằng pypdf.
- Trang gần như không có text (ít hơn `min_chars` ký tự): coi là ảnh scan và OCR bằng Tesseract
  (`pytesseract`, ngôn ngữ `vie`). Ảnh lấy từ ảnh nhúng trong trang (pypdf, cần Pillow), hoặc render
  trang bằng pdf2image (cần poppler) nếu có.
- Nếu cần OCR mà thiếu pytesseract / tesseract / gói ngôn ngữ `vie` -> OCRUnavailable với hướng dẫn cài.

Cài đặt: `uv pip install -e '.[ocr]'` và Tesseract hệ thống:
    macOS:  brew install tesseract tesseract-lang
    Debian: apt-get install tesseract-ocr tesseract-ocr-vie poppler-utils

Văn bản OCR phải được gắn doc.ocr = True: giao diện hiển thị cảnh báo "bản OCR, có thể sai chính tả"
và người dùng nên đối chiếu bản gốc.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.ingest.metadata import extract_metadata
from core.models import Document

MIN_CHARS = 30


class OCRUnavailable(RuntimeError):
    pass


def _tesseract_ocr(lang: str) -> Callable[[Any, int, Path], str]:
    try:
        import pytesseract  # type: ignore
    except ImportError as e:
        raise OCRUnavailable(
            "PDF có trang scan cần OCR nhưng chưa cài pytesseract. Cài: uv pip install -e '.[ocr]' "
            "và Tesseract (brew install tesseract tesseract-lang | apt-get install tesseract-ocr tesseract-ocr-vie)"
        ) from e
    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception as e:
        raise OCRUnavailable(f"không chạy được tesseract: {e}. Cài Tesseract và đảm bảo có trong PATH") from e
    if lang not in langs:
        raise OCRUnavailable(f"Tesseract thiếu gói ngôn ngữ '{lang}' (có: {sorted(langs)}). "
                             "Cài tesseract-ocr-vie / tesseract-lang")

    def run(page: Any, index: int, pdf_path: Path) -> str:
        images = []
        try:
            images = [img.image for img in page.images]
        except Exception:  # noqa: BLE001 - ảnh nhúng lạ / thiếu Pillow: thử render cả trang
            images = []
        if not images:
            try:
                from pdf2image import convert_from_path  # type: ignore
            except ImportError as e:
                raise OCRUnavailable("trang không có ảnh nhúng; cần pdf2image + poppler để render trang") from e
            images = convert_from_path(str(pdf_path), dpi=300, first_page=index + 1, last_page=index + 1)
        return "\n".join(pytesseract.image_to_string(im, lang=lang) for im in images)

    return run


def extract_pdf_text(path: Path, *, min_chars: int = MIN_CHARS, lang: str = "vie",
                     ocr_page: Callable[[Any, int, Path], str] | None = None) -> tuple[str, bool]:
    """Trả về (text, đã_dùng_OCR). `ocr_page(page, index, path)` cho phép thay bộ OCR (test)."""
    from pypdf import PdfReader

    path = Path(path)
    reader = PdfReader(str(path))
    pages: list[str] = []
    used_ocr = False
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if len("".join(text.split())) < min_chars:
            if ocr_page is None:
                ocr_page = _tesseract_ocr(lang)
            ocr_text = ocr_page(page, i, path).strip()
            if ocr_text:
                text, used_ocr = ocr_text, True
        pages.append(text)
    return "\n".join(p for p in pages if p), used_ocr


def ingest_pdf(path: Path, **overrides) -> tuple[Document, str]:
    """Đọc PDF -> (Document, text). doc.ocr = True nếu có trang phải OCR."""
    ocr_page = overrides.pop("ocr_page", None)
    text, used = extract_pdf_text(Path(path), ocr_page=ocr_page)
    if not text.strip():
        raise ValueError(f"{path}: không trích được nội dung")
    doc = extract_metadata(text, **overrides)
    doc.ocr = doc.ocr or used
    return doc, text
