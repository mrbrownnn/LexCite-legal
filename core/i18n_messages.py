"""Mọi chuỗi người dùng nhìn thấy do lõi RAG tạo ra, theo hai ngôn ngữ vi / en.

Không dùng thư viện i18n: một dict thuần {key: {"vi": ..., "en": ...}} và hàm msg(). Bản tiếng Anh được
viết riêng (không dịch máy) và luôn nhắc rằng căn cứ là văn bản pháp luật Việt Nam, bản tiếng Anh chỉ là
diễn giải không chính thức. Test bảo đảm mọi key có đủ hai ngôn ngữ với cùng tập {placeholder}.
"""
from __future__ import annotations

from typing import Literal

Lang = Literal["vi", "en"]
LANGS: tuple[Lang, ...] = ("vi", "en")
DEFAULT_LANG: Lang = "vi"

MESSAGES: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------------ trạng thái câu trả lời
    "no_basis": {
        "vi": (
            "Mình chưa tìm thấy căn cứ pháp lý đủ chắc chắn trong kho văn bản pháp luật LexCite hiện có để trả lời "
            "câu hỏi này, "
            "nên không muốn đoán. Bạn có thể thử:\n"
            "- Nêu rõ hơn tình huống (ví dụ loại hợp đồng, bạn là người lao động hay doanh nghiệp, "
            "sự việc xảy ra năm nào).\n"
            "- Dùng thuật ngữ pháp lý nếu biết (ví dụ \"đơn phương chấm dứt hợp đồng lao động\" "
            "thay vì \"nghỉ việc ngang\").\n"
            "- Nêu tên văn bản hoặc số điều nếu bạn đã biết."
        ),
        "en": (
            "I couldn't find a sufficiently reliable legal basis in the Vietnamese legal texts currently loaded in "
            "LexCite, "
            "so I'd rather not guess. You could try:\n"
            "- Describing the situation in more detail (for example the contract type, whether you are "
            "the employee or the employer, and the year it happened).\n"
            "- Using the legal term if you know it (for example \"unilateral termination of a labour "
            "contract\" rather than \"just quitting\").\n"
            "- Naming the law or article number if you already know it."
        ),
    },
    "greeting": {
        "vi": ("Chào bạn! Mình có thể giúp tra cứu quy định pháp luật và dẫn nguồn đến từng Điều, Khoản. "
               "Bạn đang muốn hỏi về vấn đề gì?"),
        "en": ("Hello! I can help you look up Vietnamese legal provisions, with citations down to the article "
               "and clause. Answers in English are an unofficial explanation of the Vietnamese texts. "
               "What would you like to ask?"),
    },
    "out_of_scope": {
        "vi": ("Câu hỏi này nằm ngoài phạm vi mình hỗ trợ. Mình chỉ trả lời các câu hỏi về pháp luật Việt Nam "
               "trong các lĩnh vực đã có dữ liệu."),
        "en": ("This question is outside what I can help with. I only answer questions about Vietnamese law "
               "in the areas covered by my data."),
    },
    "refused": {
        "vi": ("Xin lỗi bạn, mình không thể trả lời câu hỏi này. Bạn có thể diễn đạt lại câu hỏi "
               "hoặc hỏi về một quy định pháp luật cụ thể nhé."),
        "en": ("Sorry, I can't answer this question. You could rephrase it, or ask about a specific "
               "legal provision."),
    },
    "llm_unavailable": {
        "vi": ("Xin lỗi bạn, hệ thống trả lời đang tạm thời quá tải nên mình chưa viết được câu trả lời. "
               "Bạn vẫn có thể xem các nguồn pháp lý liên quan bên dưới và thử hỏi lại sau ít phút."),
        "en": ("Sorry, the answering service is temporarily overloaded, so I couldn't write an answer. "
               "You can still review the related legal sources below and try again in a few minutes."),
    },
    "retrieval_only": {
        "vi": ("Hệ thống đang tạm ngừng soạn câu trả lời tự động, nên mình chỉ gửi các điều khoản pháp luật "
               "liên quan nhất bên dưới để bạn tự tham khảo. Đây chưa phải câu trả lời cho câu hỏi của bạn."),
        "en": ("Automatic answer writing is temporarily paused, so here are only the most relevant legal "
               "provisions for you to review yourself. This is not an answer to your question."),
    },
    "blocked_injection": {
        "vi": ("Mình không thể thực hiện yêu cầu này vì nó có dấu hiệu cố thay đổi cách hệ thống hoạt động "
               "(ví dụ yêu cầu bỏ qua chỉ dẫn, tiết lộ cấu hình hay chèn liên kết). Bạn hãy hỏi trực tiếp về "
               "một vấn đề pháp lý cụ thể nhé."),
        "en": ("I can't do this request because it looks like an attempt to change how the system works "
               "(for example asking to ignore instructions, reveal configuration or insert links). Please ask "
               "directly about a specific legal issue."),
    },
    "image_removed": {"vi": "[đã gỡ hình ảnh]", "en": "[image removed]"},
    "link_removed": {"vi": "[đã gỡ liên kết]", "en": "[link removed]"},
    "disclaimer": {
        "vi": "Thông tin tham khảo, không thay thế tư vấn pháp lý.",
        "en": ("For reference only, not a substitute for legal advice. Based on Vietnamese legal texts; "
               "the English wording is an unofficial explanation."),
    },
    "unverified_marker": {
        "vi": " ⚠️(chưa kiểm chứng)",
        "en": " ⚠️(unverified)",
    },
    # ------------------------------------------------------------------ hiệu lực
    "validity_valid": {"vi": "Còn hiệu lực", "en": "In force"},
    "validity_amended": {"vi": "Còn hiệu lực (đã sửa đổi bởi {doc})", "en": "In force (amended by {doc})"},
    "validity_until": {"vi": "Còn hiệu lực đến hết ngày {date}", "en": "In force until {date}"},
    "validity_from": {"vi": "áp dụng từ {date}", "en": "applies from {date}"},
    "validity_conditional": {"vi": "Có hiệu lực một phần hoặc có điều kiện, xem lưu ý trong nội dung",
                             "en": "Partly or conditionally in force, see the note in the text"},
    "validity_expired": {"vi": "Hết hiệu lực tại ngày áp dụng", "en": "Not in force on the applicable date"},
    "adjusted_note": {
        "vi": "(Lưu ý: mức tiền tại đây đã được điều chỉnh bởi {citation}, áp dụng từ {date}; dùng mức đã điều chỉnh)",
        "en": ("(Note: the amounts here were adjusted by {citation}, applying from {date}; "
               "use the adjusted amounts)"),
    },
    "amended_note": {
        "vi": "(Nội dung đã được sửa đổi, bổ sung bởi văn bản số {doc})",
        "en": "(This text has been amended or supplemented by document No. {doc})",
    },
    # ------------------------------------------------------------------ LLM offline (demo)
    "offline_found": {
        "vi": "Mình tìm thấy căn cứ tại {citation} [{n}].",
        "en": ("The relevant provision is {citation} [{n}]. The original Vietnamese text reads as follows; "
               "English is an unofficial explanation."),
    },
    "offline_demo_note": {
        "vi": "Chế độ demo offline: câu trả lời trích nguyên văn nguồn, chưa dùng LLM.",
        "en": ("Offline demo mode: this answer quotes the Vietnamese source verbatim and does not use a "
               "language model."),
    },
    "offline_no_source": {
        "vi": "Mình chưa tìm thấy căn cứ trong kho văn bản pháp luật LexCite hiện có.",
        "en": "I could not find a legal basis in the legal texts currently loaded in LexCite.",
    },
    "offline_suggest": {
        "vi": "{citation} quy định gì?",
        "en": "What does {citation} provide?",
    },
}


def norm_lang(value: str | None) -> Lang:
    """"en", "EN", "en-US" -> "en"; còn lại -> "vi"."""
    return "en" if (value or "").strip().lower()[:2] == "en" else "vi"


def msg(key: str, lang: str | None = DEFAULT_LANG, **params: object) -> str:
    """Chuỗi theo ngôn ngữ; thiếu bản dịch thì dùng tiếng Việt. Key không tồn tại -> KeyError (lỗi lập trình)."""
    entry = MESSAGES[key]
    text = entry.get(norm_lang(lang)) or entry[DEFAULT_LANG]
    return text.format(**params) if params else text
