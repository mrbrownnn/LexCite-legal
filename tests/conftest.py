from datetime import date
from pathlib import Path

import pytest

from core.corpus import Corpus
from core.ingest.metadata import extract_metadata

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


@pytest.fixture
def blld_text() -> str:
    return load("blld_2019_excerpt.txt")


@pytest.fixture
def corpus() -> Corpus:
    c = Corpus()
    c.add_document(
        extract_metadata(load("blld_2019_excerpt.txt"), title="Bộ luật Lao động", legal_field="lao_dong",
                         aliases=["BLLĐ", "Bộ luật Lao động 2019"], source_url="https://vbpl.vn/"),
        load("blld_2019_excerpt.txt"),
    )
    c.add_document(extract_metadata(load("synthetic_base.txt"), title="Luật Mẫu thử nghiệm", legal_field="mau"),
                   load("synthetic_base.txt"))
    c.add_document(extract_metadata(load("synthetic_amend.txt"),
                                    title="Luật sửa đổi, bổ sung một số điều của Luật Mẫu thử nghiệm", legal_field="mau"),
                   load("synthetic_amend.txt"))
    c.add_document(extract_metadata(load("synthetic_decree.txt"),
                                    title="Nghị định quy định chi tiết Luật Mẫu thử nghiệm", legal_field="mau"),
                   load("synthetic_decree.txt"))
    c.build_graph()
    return c


@pytest.fixture
def today() -> date:
    return date(2026, 12, 16)
