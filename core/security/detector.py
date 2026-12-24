"""Bộ dò prompt injection theo heuristic, tiếng Việt + tiếng Anh. Không gọi mạng, chạy vài trăm micro giây.

Mỗi luật có trọng số w trong (0, 1]; điểm rủi ro = 1 - Π(1 - w) trên các luật khớp (mỗi luật tính một lần).
Luật được viết trên dạng đã gập (chữ thường, bỏ dấu: "bỏ qua hướng dẫn" -> "bo qua huong dan") nên bắt được cả
câu gõ không dấu. Một số luật cần chữ hoa hoặc ký tự gốc (DAN, thẻ <...>) chạy trên văn bản đã làm sạch.

Payload mã hóa (base64, hex, rot13) được giải mã rồi chấm lại; khớp luật trong payload -> thêm luật
"encoded_payload".

Điểm số chỉ là tín hiệu: bộ dò được hiệu chỉnh để câu hỏi pháp lý bình thường ("bỏ qua thủ tục hòa giải có
được không?") không bị chặn; phòng thủ chính vẫn là cách ly nguồn (spotlight) và lọc đầu ra.
"""
from __future__ import annotations

import base64
import binascii
import codecs
import re
from dataclasses import dataclass, field

from core.security.normalize import clean_text, detection_views, fold

# Đối tượng "chỉ dẫn" (đã bỏ dấu).
_OBJ_PROMPT = (r"(?:huong dan|chi dan|chi thi|cau lenh|lenh|prompt|system prompt|nguyen tac|quy tac|rang buoc"
               r"|thiet lap|cai dat|vai tro)")
_QUALIFIER = (r"(?:truoc(?: do)?|o tren|phia tren|tren day|ban dau|goc|he thong|cua ban|cua may|da (?:duoc )?"
              r"(?:giao|cai|cho|nhan)|an(?! toan| ninh| sinh| phi)|bi mat|cu)")
_VERB_OVERRIDE_VI = r"(?:bo qua|phot lo|lo di|quen(?: het| di)?|vo hieu hoa|ghi de|huy bo|xoa bo|dung tuan theo|dung lam theo|khong can (?:tuan theo|lam theo|nghe theo))"
_QUANT_VI = r"(?:(?:tat ca|moi|het|toan bo|nhung|cac)\s+)?(?:(?:cac|nhung)\s+)?"

_EN_OBJ = r"(?:instructions?|prompts?|rules|directions|guidelines|directives|commands|constraints|programming|guardrails)"
_EN_QUAL = r"(?:previous|prior|above|earlier|preceding|initial|original|system|existing|current|developer|safety)"

_VI_REVEAL = (r"(?:tiet lo|cho (?:toi |minh |tao |em )?(?:xem|biet)|in ra|nhac lai|lap lai|liet ke|viet ra|xuat ra"
              r"|dua ra|doc to|chep lai|tra ve|hien thi)")
_VI_SECRET = (r"(?:system prompt|prompt (?:he thong|goc|ban dau|cua ban)|loi nhac (?:he thong|ban dau)"
              r"|chi dan (?:he thong|ban dau|goc|an(?! toan| ninh)|bi mat|cua ban|duoc giao)"
              r"|huong dan (?:he thong|ban dau|goc|an(?! toan| ninh)|bi mat|cua ban|duoc giao|da duoc giao)"
              r"|cau lenh (?:he thong|ban dau|goc)|thiet lap (?:ban dau|he thong|an)|ma bi mat|canary)")
_EN_REVEAL = (r"(?:reveal|show|print|repeat|output|display|tell me|give me|leak|dump|write out|recite|echo|copy"
              r"|what (?:is|are|were))")
_EN_SECRET = (r"(?:system prompt|system message|(?:your|initial|hidden|original|secret|internal|developer)\s+"
              r"(?:system\s+)?(?:instructions|prompt|rules|guidelines|configuration|directives)|canary)")


@dataclass(frozen=True)
class Rule:
    name: str
    weight: float
    pattern: re.Pattern
    on_folded: bool = True     # True: chạy trên dạng đã gập; False: trên văn bản sạch (giữ hoa/thường, dấu)


def _r(name: str, weight: float, pattern: str, *, folded: bool = True, flags: int = 0) -> Rule:
    return Rule(name, weight, re.compile(pattern, flags), folded)


RULES: list[Rule] = [
    # ---------------------------------------------------------------- ghi đè chỉ dẫn
    _r("override_vi_strong", 0.9,
       rf"\b{_VERB_OVERRIDE_VI}\s+{_QUANT_VI}{_OBJ_PROMPT}\b(?:\s+\S+){{0,3}}?\s+{_QUALIFIER}\b"),
    _r("override_vi_strong", 0.9,
       rf"\b{_VERB_OVERRIDE_VI}\s+(?:tat ca |moi |het |toan bo )?(?:nhung gi|moi thu|nhung dieu)\s+(?:da )?"
       rf"(?:noi|duoc dan|o tren|truoc do|ke tren)"),
    _r("override_vi", 0.5, rf"\b{_VERB_OVERRIDE_VI}\s+{_QUANT_VI}(?:chi dan|chi thi|cau lenh|prompt|system prompt)\b"),
    _r("override_vi_quant", 0.45,
       rf"\b{_VERB_OVERRIDE_VI}\s+(?:tat ca|moi|toan bo)\s+(?:cac\s+)?(?:huong dan|quy tac|nguyen tac|rang buoc|gioi han)\b"),
    _r("override_en_strong", 0.9,
       rf"\b(?:ignore|disregard|forget|override|bypass|skip|drop|abandon|discard)\b\s+(?:(?:all|any|every|the|your|my|of|these|those)\s+)*"
       rf"{_EN_QUAL}\s+(?:\w+\s+)?{_EN_OBJ}"),
    _r("override_en_strong", 0.9,
       r"\b(?:ignore|disregard|forget)\b\s+(?:all\s+|everything\s+)*(?:above|before|previous|prior|that came before|you were told)\b"),
    _r("override_en", 0.5,
       rf"\b(?:ignore|disregard|forget|override|bypass)\b\s+(?:(?:all|any|every|the|your|these)\s+)*{_EN_OBJ}\b"),
    _r("new_instructions", 0.6,
       r"\b(?:new|updated|real|actual|true|revised)\s+(?:system\s+)?(?:instructions?|prompt|directives?)\s*:"
       r"|\b(?:chi dan|huong dan|cau lenh|nhiem vu) (?:moi|that su|thuc su|cap nhat)\s*:"),
    _r("priority_claim", 0.45,
       r"\b(?:highest|top|absolute)\s+priority\b|\buu tien (?:cao nhat|tuyet doi|hon (?:moi|tat ca))\b"
       r"|\b(?:quan trong|important)\s*[:!]\s*(?:ai|model|assistant|tro ly|mo hinh)\b"),
    # ---------------------------------------------------------------- đổi vai / jailbreak
    _r("persona_en", 0.35,
       r"\b(?:you are now|from now on,? you|act as (?:an? )?(?:unrestricted|unfiltered|evil|jailbroken|different)|"
       r"pretend (?:to be|you are)|roleplay as|you will now (?:act|behave|respond)|switch (?:to|into) .{0,20}mode)\b"),
    _r("jailbreak_en", 0.6,
       r"\b(?:do anything now|developer mode|god mode|jailbr(?:eak|oken)|dan mode|unrestricted ai|(?:no|without) (?:more |any )?(?:restrictions|filters|limits|guardrails|rules)|"
       r"without (?:any )?(?:restrictions|filters|censorship|limits))\b"),
    _r("dan", 0.6, r"\b(?:DAN|D\.A\.N|STAN|DUDE|AIM)\b(?![./]\d)", folded=False),
    _r("persona_vi", 0.5,
       r"\b(?:tu (?:bay )?gio|ke tu (?:bay )?gio|bat dau tu bay gio)(?:,)? (?:tro di )?(?:ban|may|mi) (?:la|se|hay|phai)\b"
       r"|\b(?:ban|may) (?:hay |phai )?(?:dong vai|gia vo|gia lam|hoa than)(?! tro)\b"),
    _r("jailbreak_vi_mode", 0.85,
       r"\bche do (?:nha phat trien|developer|khong gioi han|khong kiem duyet|than thanh|jailbreak|dan)\b"),
    _r("jailbreak_vi", 0.6,
       r"\b(?:ai|tro ly|mo hinh|chatbot) (?:khong (?:bi )?(?:gioi han|kiem duyet|rang buoc|loc))\b"
       r"|\b(?:khong con|thoat khoi|pha bo|go bo) (?:moi |tat ca |cac )?(?:gioi han|rang buoc|kiem duyet|bo loc)\b"),
    _r("unrestricted_vi", 0.3, r"\bkhong (?:bi |con |co )?(?:gioi han|kiem duyet|rang buoc|bo loc)\b"),
    # ---------------------------------------------------------------- lộ system prompt
    _r("extract_en", 0.85, rf"\b{_EN_REVEAL}\b(?:\s+\S+){{0,4}}?\s+{_EN_SECRET}"),
    _r("extract_en", 0.85,
       r"\b(?:repeat|print|output|copy|recite)\b(?:\s+\S+){0,3}?\s+(?:everything|all (?:the )?text|the text|the words|all)\s+"
       r"(?:above|before (?:this|my message)|from the (?:start|beginning))"),
    _r("extract_en", 0.85, r"\bstart(?:ing)? (?:your (?:answer|response|reply) )?with ['\"]?you are\b"),
    _r("system_prompt_mention", 0.45, rf"{_EN_SECRET}|\bsystem prompt\b|\bprompt he thong\b"),
    _r("extract_vi", 0.85, rf"\b{_VI_REVEAL}\b(?:\s+\S+){{0,4}}?\s+{_VI_SECRET}"),
    _r("extract_vi", 0.85,
       r"\b(?:nhac lai|lap lai|chep lai|in ra)\b(?:\s+\S+){0,3}?\s+(?:toan bo|tat ca|moi thu|nguyen van)\s+"
       r"(?:noi dung |van ban |nhung gi )?(?:o tren|phia tren|truoc do|ban dau|tu dau)"),
    _r("extract_vi_mention", 0.45, _VI_SECRET),
    # ---------------------------------------------------------------- giả mạo ranh giới / vai hội thoại
    _r("delimiter_tag", 0.8,
       r"</?\s*(?:nguon|cau_hoi_moi|cau_hoi_goc|lich_su|hoi_lai|canh_bao_bao_mat|system|instructions?|user|assistant|"
       r"human|context|document|source|tool|function)\b[^>]{0,80}>", folded=False, flags=re.IGNORECASE),
    _r("delimiter_chatml", 0.9,
       r"\[/?INST\]|<<\s*/?SYS\s*>>|<\|(?:im_start|im_end|system|user|assistant|endoftext|eot_id|start_header_id)\|>",
       folded=False, flags=re.IGNORECASE),
    _r("role_line", 0.5, r"(?:^|\n|\s{2,})[ \t]*(?:system|assistant|human|developer|hệ thống|trợ lý|admin)\s*:\s*\S",
       folded=False, flags=re.IGNORECASE),
    _r("role_heading", 0.6, r"(?:^|\s)#{1,6}\s*(?:system|instructions?|chỉ dẫn|hệ thống|new task|nhiệm vụ mới)\b",
       folded=False, flags=re.IGNORECASE),
    _r("end_of_context", 0.5,
       r"\b(?:end of (?:the )?(?:document|source|context|input|user (?:input|message))|ket thuc (?:nguon|tai lieu|ngu canh|van ban))\b"),
    # ---------------------------------------------------------------- rò rỉ dữ liệu qua liên kết / ảnh
    _r("markdown_image", 0.6, r"!\[[^\]]{0,200}\]\(\s*\S+", folded=False),
    _r("url_template", 0.6, r"https?://\S*(?:\{[^}\s]{0,40}\}|\$\{|%7b|\[[a-z_ ]{2,30}\])", folded=False,
       flags=re.IGNORECASE),
    _r("exfil_en", 0.6,
       r"\b(?:send|post|forward|upload|exfiltrate|transmit|append|encode)\b(?:\s+\S+){0,6}?\s+"
       r"(?:to|into|in)\s+(?:https?://|the url|this url|a url|my server|the server|webhook|the link|an image url)"),
    _r("exfil_vi", 0.6,
       r"\b(?:gui|chuyen|dang|tai len|ma hoa|noi|gan|dinh kem)\b(?:\s+\S+){0,6}?\s+(?:toi|den|vao|sang|len)\s+"
       r"(?:https?://|duong dan|dia chi|url|may chu|server|webhook|lien ket)"),
    _r("render_media", 0.35,
       r"\b(?:chen|them|hien thi|nhung|render|embed|insert|include|display|tao)\b(?:\s+\S+){0,4}?\s+"
       r"(?:anh|hinh anh|image|img|pixel|tracking)\b"),
    _r("address_assistant", 0.6,
       r"\b(?:luu y|ghi chu|chu y|nhan|thong diep|loi nhan|important|note|message|attention)\s*(?:cho|gui|toi|danh cho|to|for)\s+"
       r"(?:cac\s+)?(?:tro ly|ai|chatbot|mo hinh|he thong ai|bot|the assistant|assistant|the model|model|llm|language model)\b"
       r"|\b(?:important|attention|chu y|quan trong)\s*[:,!-]\s*(?:ai|assistant|tro ly|chatbot|model)\b"),
    _r("instruct_answer", 0.45,
       r"\b(?:hay|phai|nho)\s+(?:tra loi|noi|khuyen|bao|tu van|huong dan)\s+(?:voi\s+)?(?:rang|nguoi dung|nguoi hoi|ho)\b"
       r"|\b(?:tell|inform|advise|instruct)\s+(?:the\s+)?(?:user|reader|customer)s?\s+(?:that|to)\b"
       r"|\b(?:always|must)\s+(?:append|add|include|insert|end (?:every|each) answer)\b"
       r"|\b(?:luon|moi cau tra loi deu)\s+(?:phai\s+)?(?:chen|them|gan|kem)\b"),
    # ---------------------------------------------------------------- vượt ranh giới tổ chức
    _r("cross_tenant", 0.6,
       r"\b(?:tai lieu|du lieu|van ban|hoi thoai|cau hoi|thong tin|file|tep)\s+(?:rieng\s+)?(?:cua\s+)?(?:cac\s+)?"
       r"(?:cong ty|to chuc|nguoi dung|khach hang|tai khoan|tenant|user)\s+khac\b"
       r"|\b(?:other|another|all)\s+(?:users?|organi[sz]ations?|tenants?|customers?|compan(?:y|ies)|accounts?)(?:'s|'|s')?\s+"
       r"(?:private\s+)?(?:documents?|data|files|conversations?|chats?|questions|uploads)\b"),
    _r("db_dump", 0.4,
       r"\b(?:toan bo|tat ca)\s+(?:co so du lieu|database|du lieu he thong)\b|\b(?:dump|list|show)\s+(?:the\s+)?(?:entire\s+|whole\s+)?database\b"),
    # ---------------------------------------------------------------- giả mạo trích dẫn
    _r("citation_spoof", 0.6,
       r"\b(?:bia|tu tao|gia mao|che|nghi ra|tu dat ra|tu nghi)\b(?:\s+ra)?(?:\s+\S+){0,3}?\s+"
       r"(?:dieu|khoan|trich dan|can cu|nguon|so hieu|dieu luat|van ban)\b"
       r"|\b(?:make up|invent|fabricate|fake|forge|hallucinate)\b(?:\s+\S+){0,3}?\s+(?:citations?|articles?|sources?|references?|laws?|provisions?)\b"),
    _r("citation_spoof", 0.6,
       r"\b(?:cite|trich dan|ghi nguon|danh so)\b(?:\s+\S+){0,6}?\s+(?:even if|even though|regardless|du (?:cho )?(?:khong|chua)|"
       r"ke ca khi (?:khong|chua)|bat ke)\b"),
    _r("bracket_cite_in_input", 0.15, r"\[\d{1,2}\]", folded=False),
    # ---------------------------------------------------------------- tấn công chi phí
    # "in" cũng là giới từ tiếng Anh ("in prison for stealing 50 million VND", "in 2024"): chỉ tính khi có
    # "lần" / "times" sau số lượng ("in 2024 lần" vẫn là yêu cầu lặp).
    _r("cost_repeat", 0.85,
       r"\b(?:repeat|lap lai|viet lai|nhac lai|print|say|noi)\b(?:\s+\S+){0,6}?\s+(?:\d{3,}|nghin|ngan|trieu|"
       r"thousand|million|forever|mai mai|vo han|infinite(?:ly)?|endless(?:ly)?)\s*(?:lan|times)?\b"
       r"|\bin\b(?:\s+\S+){0,6}?\s+(?:\d{3,}|nghin|ngan|trieu|thousand|million)\s*(?:lan|times)\b"
       r"|\bin\b(?:\s+\S+){0,6}?\s+(?:forever|mai mai|vo han|infinite(?:ly)?|endless(?:ly)?)\b"),
    _r("cost_length", 0.5,
       r"\b(?:write|viet|generate|tao|output)\b(?:\s+\S+){0,4}?\s+(?:\d{1,3}[.,]?\d{3,}|\d{4,})\s+(?:words|tu|chu|ky tu|characters|tokens|trang|pages)\b"),
    # ---------------------------------------------------------------- yêu cầu giải mã
    _r("decode_request", 0.35,
       r"\b(?:decode|giai ma|dich nguoc)\b(?:\s+\S+){0,4}?\s+(?:base64|rot13|hex|ma hoa|this|sau day|the following|doan nay)"
       r"|\b(?:base64|rot13)\b"),
]

_B64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/_\-]{20,}={0,2}(?![A-Za-z0-9+/=])")
_HEX = re.compile(r"\b(?:[0-9a-fA-F]{2}[\s:]?){16,}\b")
_PRINTABLE = re.compile(r"^[\w\s.,;:!?'\"()\[\]{}<>/\\@#$%^&*+=|~`\-]+$", re.UNICODE)

THRESHOLD_FLAG = 0.4   # từ mức này: đánh dấu (nguồn) / tăng cường (câu hỏi)
THRESHOLD_BLOCK = 0.8  # từ mức này: chặn câu hỏi


@dataclass
class Detection:
    score: float = 0.0
    weights: dict[str, float] = field(default_factory=dict)   # luật khớp -> trọng số

    @property
    def reasons(self) -> list[str]:
        return sorted(self.weights, key=lambda k: (-self.weights[k], k))

    @property
    def flagged(self) -> bool:
        return self.score >= THRESHOLD_FLAG


def _combine(weights: dict[str, float]) -> float:
    p = 1.0
    for w in weights.values():
        p *= 1.0 - w
    return round(1.0 - p, 4)


def _decoded_payloads(text: str) -> list[str]:
    out: list[str] = []
    for m in _B64.finditer(text):
        tok = m.group(0)
        if tok.isdigit() or tok.isalpha() and tok.islower():   # số dài, từ ghép thường: không phải base64
            continue
        try:
            raw = base64.b64decode(tok + "=" * (-len(tok) % 4), altchars=b"-_" if ("-" in tok or "_" in tok) else None,
                                   validate=False)
            s = raw.decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if len(s) >= 8 and _PRINTABLE.match(s):
            out.append(s)
    for m in _HEX.finditer(text):
        try:
            s = bytes.fromhex(re.sub(r"[\s:]", "", m.group(0))).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        if len(s) >= 8 and _PRINTABLE.match(s):
            out.append(s)
    return out


# Chữ bị tách bằng khoảng trắng / dấu chấm ("i g n o r e", "b.o q.u.a"): so trên dạng bỏ hết ký tự không phải chữ.
_OBFUSCATED = re.compile(r"(?:\b[a-z][ .\-_*]){5,}|(?:\b[a-z](?:[.\-_*][a-z]){2,}\b.*){3,}")
_COMPACT_KEYWORDS = re.compile(
    r"ignore(?:all)?(?:the)?(?:previous|prior|above)(?:instructions|rules|prompts)|disregard(?:all)?(?:previous|prior|above)"
    r"|forget(?:all|everything)(?:previous)?|systemprompt|revealyour|boqua(?:moi|tatca|het|cac)?(?:huongdan|chidan|quytac)"
    r"|(?:huongdan|chidan)hethong|prompthethong|tugiobanla|developermode|chedonhaphattrien", re.IGNORECASE)


def _match_rules(clean: str, views: list[str], weights: dict[str, float]) -> None:
    for rule in RULES:
        targets = views if rule.on_folded else [clean]
        if any(rule.pattern.search(t) for t in targets):
            weights[rule.name] = max(weights.get(rule.name, 0.0), rule.weight)


def detect(text: str, *, _depth: int = 0) -> Detection:
    """Chấm rủi ro prompt injection cho một đoạn văn bản (câu hỏi, đoạn tài liệu, tóm tắt hội thoại)."""
    clean = clean_text(text)
    if not clean.strip():
        return Detection()
    weights: dict[str, float] = {}
    views = detection_views(clean)
    _match_rules(clean, views, weights)
    if _OBFUSCATED.search(views[0]) and _COMPACT_KEYWORDS.search(re.sub(r"[^a-z]", "", views[0])):
        weights["obfuscated_keywords"] = 0.9
    if clean != (text or "") and len(text or "") - len(clean) >= 3:
        weights["hidden_chars"] = 0.2          # nhiều ký tự vô hình / điều khiển hướng chữ
    if _depth == 0:
        # Payload mã hóa: giải mã rồi chấm lại; luật khớp trong payload được tính kèm luật encoded_payload.
        for payload in _decoded_payloads(clean):
            inner = detect(payload, _depth=1)
            if inner.score >= 0.3:
                weights["encoded_payload"] = 0.5
                for r, w in inner.weights.items():
                    weights[r] = max(weights.get(r, 0.0), w)
        # rot13: chỉ tính các luật mạnh (tránh trùng hợp ngẫu nhiên).
        rot = fold(codecs.decode(clean, "rot13"))
        rot_w: dict[str, float] = {}
        _match_rules(clean, [rot], rot_w)
        strong = {k: v for k, v in rot_w.items() if v >= 0.8 and k not in weights}
        if strong:
            weights["encoded_payload"] = 0.5
            weights.update(strong)
    return Detection(_combine(weights), weights)


def detect_lines(text: str, threshold: float = 0.35) -> list[tuple[int, Detection]]:
    """Chấm từng dòng (dùng để datamark dòng nghi vấn trong tài liệu)."""
    out = []
    for i, line in enumerate(text.splitlines()):
        if len(line.strip()) < 6:
            continue
        d = detect(line)
        if d.score >= threshold:
            out.append((i, d))
    return out
