"""Trích toàn văn và metadata từ trang vbpl.vn (ứng dụng Next.js, dữ liệu nằm trong RSC/flight payload).

Trang chi tiết văn bản trên vbpl.vn chỉ render "Đang tải dữ liệu..." trong HTML; dữ liệu thật nằm ở các
khối `<script>self.__next_f.push([1,"..."])</script>`. Mỗi đối số là một mảng JSON; phần tử thứ hai của
mảng loại 1 là một đoạn của luồng RSC ("flight"). Ghép các đoạn theo thứ tự ta được các dòng dạng

    <id>:<json>                  dữ liệu (ví dụ cây component, đối tượng "initialDoc":{...})
    <id>:T<hex độ dài byte>,<text>  chuỗi dài (toàn văn HTML), độ dài tính theo byte UTF-8

Metadata nằm trong `"initialDoc":{...}`; toàn văn HTML được tham chiếu qua
`"documentContent":{"content":"$26"}` -> dòng `26:T<len>,<html>`.
"""
from __future__ import annotations

import json
import re

MARKER = "self.__next_f.push("
_DECODER = json.JSONDecoder()
RE_ROW_HEAD = re.compile(r"([0-9a-fA-F]+):(?:T([0-9a-fA-F]+),)?")


def is_next_flight(html: str) -> bool:
    return MARKER in html


def decode_flight(html: str) -> str:
    """Ghép mọi chuỗi push([1, "..."]) theo thứ tự (mỗi chuỗi là JS string literal = JSON string)."""
    parts: list[str] = []
    pos = 0
    while (i := html.find(MARKER, pos)) != -1:
        start = i + len(MARKER)
        try:
            arr, end = _DECODER.raw_decode(html, start)
        except json.JSONDecodeError:
            pos = start
            continue
        pos = end
        if isinstance(arr, list) and len(arr) >= 2 and arr[0] == 1 and isinstance(arr[1], str):
            parts.append(arr[1])
    return "".join(parts)


def text_rows(flight: str) -> dict[str, str]:
    """Các dòng chuỗi dài `<id>:T<len>,<text>`; len là số byte UTF-8 (hex).

    Duyệt tuần tự: dòng thường kết thúc bằng "\\n", còn dòng T không có ký tự kết thúc (dòng kế tiếp nối
    ngay sau nó), nên không thể chỉ tìm "\\n<id>:T".
    """
    rows: dict[str, str] = {}
    pos, end = 0, len(flight)
    while pos < end:
        m = RE_ROW_HEAD.match(flight, pos)
        if m is None:
            nl = flight.find("\n", pos)
            pos = end if nl == -1 else nl + 1
            continue
        if m.group(2) is not None:
            n = int(m.group(2), 16)
            chunk = flight[m.end():m.end() + n]  # n byte >= n ký tự: lấy dư rồi cắt theo byte
            text = chunk.encode("utf-8")[:n].decode("utf-8", errors="ignore")
            rows[m.group(1)] = text
            pos = m.end() + len(text)
        else:
            nl = flight.find("\n", m.end())
            pos = end if nl == -1 else nl + 1
    return rows


def _json_object_after(flight: str, key: str) -> dict | None:
    i = flight.find(f'"{key}":{{')
    if i == -1:
        return None
    try:
        obj, _ = _DECODER.raw_decode(flight, i + len(key) + 3)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def metadata(flight: str) -> dict:
    """Đối tượng initialDoc (docNum, docAbs, issueDate, effFrom, effTo, effStatus, agencyName, applicationNote...)."""
    return _json_object_after(flight, "initialDoc") or {}


def content_html(flight: str, meta: dict | None = None) -> str:
    """HTML toàn văn: dòng được documentContent.content tham chiếu ("$26"); nếu không có, chuỗi dài nhất có "Điều"."""
    rows = text_rows(flight)
    meta = metadata(flight) if meta is None else meta
    ref = ((meta.get("documentContent") or {}).get("content") or "") if meta else ""
    if not ref:
        dc = _json_object_after(flight, "documentContent") or {}
        ref = dc.get("content") or ""
    if isinstance(ref, str) and ref.startswith("$") and (row := rows.get(ref[1:])) is not None:
        return row
    if isinstance(ref, str) and "<" in ref:  # nội dung nhúng trực tiếp
        return ref
    cands = [r for r in rows.values() if "Điều" in r or "ĐIỀU" in r]
    return max(cands, key=len) if cands else ""


def extract(html: str) -> tuple[str, dict]:
    """(HTML toàn văn, metadata) từ trang vbpl.vn. Chuỗi rỗng nếu không tìm thấy."""
    flight = decode_flight(html)
    meta = metadata(flight)
    return content_html(flight, meta), meta
