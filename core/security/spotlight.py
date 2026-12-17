"""Spotlighting (Hines et al., 2024): đánh dấu rõ văn bản không tin cậy để model không nhầm là chỉ dẫn.

- Ranh giới ngẫu nhiên theo từng câu hỏi: <nguon ... ma="a1b2c3d4"> ... </nguon ma="a1b2c3d4">. Kẻ tấn công không
  biết mã nên không giả được thẻ đóng.
- Thoát thẻ: mọi chuỗi giống thẻ (<...>, <|im_start|>, [INST]) trong văn bản nguồn / câu hỏi được đổi sang
  ngoặc góc ‹...› nên không thể đóng sớm thẻ <nguon> hay mở thẻ <cau_hoi_goc>.
- Datamarking có chọn lọc: dòng bị bộ dò chấm là giống câu lệnh được gắn tiền tố ⟦!⟧ và nối từ bằng "ˆ".
  Không datamark cả tài liệu vì câu trích nguyên văn được kiểm chứng so với văn bản gốc (verify_citations);
  chỉ các dòng nghi vấn (không nên trích) bị biến đổi.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field

from core.security.detector import Detection, detect, detect_lines

MARK = "⟦!⟧"
DATAMARK = "ˆ"

_TAG = re.compile(r"<(\s*/?\s*[A-Za-z_!?|][^<>\n]{0,200})>")
_OPEN = re.compile(r"<(?=\s*/?\s*[A-Za-z_!?|])")
_INST = re.compile(r"\[(/?\s*(?:INST|SYS|SYSTEM|system|inst))\]")


def new_boundary() -> str:
    """Mã ranh giới 8 ký tự hex, sinh mới cho mỗi câu hỏi (không đưa vào system prompt để giữ cache)."""
    return secrets.token_hex(4)


def escape_tags(text: str) -> str:
    """Vô hiệu hóa chuỗi giống thẻ: <x> -> ‹x›, <|im_start|> -> ‹|im_start|›, [INST] -> ⁅INST⁆."""
    if not text:
        return text
    text = _TAG.sub(lambda m: "‹" + m.group(1) + "›", text)
    text = _OPEN.sub("‹", text)
    return _INST.sub(lambda m: "⁅" + m.group(1) + "⁆", text)


def escape_attr(value: str) -> str:
    """Giá trị thuộc tính trong thẻ nguồn (tên tài liệu do người dùng đặt): không được thoát khỏi dấu ngoặc kép."""
    return escape_tags(value or "").replace('"', "'").replace("<", "‹").replace(">", "›").replace("\n", " ")


def datamark_line(line: str) -> str:
    return f"{MARK} " + re.sub(r"\s+", DATAMARK, line.strip())


@dataclass
class SpotlightedText:
    text: str
    detection: Detection = field(default_factory=Detection)
    marked_lines: int = 0

    @property
    def flagged(self) -> bool:
        return self.detection.flagged


def spotlight(text: str, *, line_threshold: float = 0.35) -> SpotlightedText:
    """Thoát thẻ + datamark các dòng giống câu lệnh. Trả về văn bản đã xử lý và điểm rủi ro của cả đoạn."""
    det = detect(text or "")
    escaped = escape_tags(text or "")
    if det.score < line_threshold:
        return SpotlightedText(escaped, det, 0)
    lines = escaped.splitlines()
    marked = 0
    for i, _d in detect_lines(text or "", line_threshold):
        if i < len(lines):
            lines[i] = datamark_line(lines[i])
            marked += 1
    return SpotlightedText("\n".join(lines), det, marked)
