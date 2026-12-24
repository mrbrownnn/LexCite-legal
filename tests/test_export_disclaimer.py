"""File xuất PDF/DOCX luôn có lưu ý pháp lý, kể cả khi payload cũ không lưu trường disclaimer."""
import io

import pytest

from apps.api.exports import export_docx
from core.i18n_messages import msg

docx = pytest.importorskip("docx")


def _text(data: bytes) -> str:
    return "\n".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_docx_falls_back_to_default_disclaimer(lang):
    out = _text(export_docx("Q?", {"answer": "A [1].", "sources": []}, lang))
    assert msg("disclaimer", lang) in out


def test_docx_keeps_answer_disclaimer():
    out = _text(export_docx("Q?", {"answer": "A", "disclaimer": "Custom note."}, "en"))
    assert "Custom note." in out
