"""Mở rộng truy vấn BM25: cách nói đời thường / viết tắt -> thuật ngữ trong văn bản pháp luật.

Bảng này là từ điển chung theo lĩnh vực (lao động, BHXH, thuế TNCN), không gắn với câu hỏi cụ thể nào.
Chỉ dùng cho nhánh từ khóa (BM25): model embedding đã tự hiểu được phần lớn các cách nói này.
Thuật ngữ được nối thêm vào cuối truy vấn, không thay thế từ gốc.

Câu hỏi tiếng Anh: kho văn bản và BM25 chỉ có tiếng Việt, nên EN_VI chuyển thuật ngữ tiếng Anh thông dụng
(lao động, BHXH, thuế TNCN) sang thuật ngữ pháp lý tiếng Việt. Khi có LLM, bước hiểu câu hỏi đã trả truy vấn
tiếng Việt; bảng này là đường dự phòng khi LLM lỗi hoặc chạy offline (translate_query), và để mở rộng BM25.
Đây là bảng thuật ngữ tự viết, không phải dịch máy: chỉ giữ thuật ngữ và con số, bỏ các từ còn lại.
"""
from __future__ import annotations

import re

from core.text.lang import EN_WORDS, detect_lang
from core.text.normalize import fold_for_match

# cụm đời thường (đã fold: chữ thường, chuẩn dấu) -> thuật ngữ pháp lý
COLLOQUIAL: dict[str, str] = {
    # viết tắt
    "hđlđ": "hợp đồng lao động",
    "bhxh": "bảo hiểm xã hội",
    "bhyt": "bảo hiểm y tế",
    "bhtn": "bảo hiểm thất nghiệp",
    "tncn": "thu nhập cá nhân",
    "nlđ": "người lao động",
    "nsdlđ": "người sử dụng lao động",
    "mst": "mã số thuế",
    # lao động
    "nghỉ việc": "đơn phương chấm dứt hợp đồng lao động",
    "xin nghỉ": "đơn phương chấm dứt hợp đồng lao động",
    "thôi việc": "chấm dứt hợp đồng lao động trợ cấp thôi việc",
    "đuổi việc": "đơn phương chấm dứt hợp đồng lao động sa thải",
    "cho nghỉ": "chấm dứt hợp đồng lao động",
    "sa thải": "kỷ luật sa thải",
    "bỏ việc": "tự ý bỏ việc",
    "tăng ca": "làm thêm giờ",
    "làm thêm": "làm thêm giờ",
    "nghỉ phép": "nghỉ hằng năm",
    "phép năm": "nghỉ hằng năm",
    "công ty": "người sử dụng lao động",
    "sếp": "người sử dụng lao động",
    "nhân viên": "người lao động",
    "lương tối thiểu": "mức lương tối thiểu vùng",
    "lương thử việc": "tiền lương thử việc",
    "nghỉ đẻ": "chế độ thai sản",
    "sinh con": "chế độ thai sản",
    "thai sản": "chế độ thai sản",
    "nghỉ hưu": "tuổi nghỉ hưu hưởng lương hưu",
    "về hưu": "tuổi nghỉ hưu hưởng lương hưu",
    "rút bhxh một lần": "bảo hiểm xã hội một lần",
    "ký hợp đồng": "giao kết hợp đồng lao động",
    "nợ lương": "trả lương chậm",
    # thuế TNCN
    "bán nhà": "chuyển nhượng bất động sản",
    "bán đất": "chuyển nhượng bất động sản quyền sử dụng đất",
    "nhà đất": "bất động sản",
    "mua bán nhà": "chuyển nhượng bất động sản",
    "cho nhau": "quà tặng",
    "tặng cho": "quà tặng",
    "cho tặng": "quà tặng",
    "thừa kế": "nhận thừa kế",
    "xổ số": "trúng thưởng",
    "trúng số": "trúng thưởng xổ số",
    "giảm trừ bản thân": "giảm trừ gia cảnh đối tượng nộp thuế",
    "người phụ thuộc": "giảm trừ gia cảnh người phụ thuộc",
    "bậc thuế": "biểu thuế lũy tiến từng phần",
    "thuế lũy tiến": "biểu thuế lũy tiến từng phần",
    "quyết toán thuế": "quyết toán thuế thu nhập cá nhân",
    "hoàn thuế": "hoàn thuế thu nhập cá nhân",
    "lương gross": "thu nhập chịu thuế tiền lương tiền công",
    "tiền lương": "tiền lương tiền công",
    "cho thuê nhà": "cho thuê tài sản",
    "bán hàng online": "kinh doanh thương mại điện tử",
    "anh em ruột": "anh chị em ruột",
    "chị em ruột": "anh chị em ruột",
    "ông bà": "ông nội bà nội ông ngoại bà ngoại",
}

# Thuật ngữ tiếng Anh (chữ thường) -> thuật ngữ trong văn bản pháp luật tiếng Việt.
# Khớp theo ranh giới từ, chấp nhận số nhiều -s/-es; cụm dài được ưu tiên hơn cụm ngắn chứa trong nó.
EN_VI: dict[str, str] = {
    # văn bản, cấu trúc
    "labour code": "bộ luật lao động",
    "labor code": "bộ luật lao động",
    "social insurance law": "luật bảo hiểm xã hội",
    "law on social insurance": "luật bảo hiểm xã hội",
    "personal income tax law": "luật thuế thu nhập cá nhân",
    "law on personal income tax": "luật thuế thu nhập cá nhân",
    "decree": "nghị định",
    "circular": "thông tư",
    "resolution": "nghị quyết",
    "law": "luật",
    "article": "điều",
    "clause": "khoản",
    "regulation": "quy định",
    "regulate": "quy định",
    "provide": "quy định",
    "stipulate": "quy định",
    "take effect": "có hiệu lực thi hành",
    "come into force": "có hiệu lực thi hành",
    "came into force": "có hiệu lực thi hành",
    "in force": "có hiệu lực thi hành",
    "effective": "có hiệu lực thi hành",
    "who is": "giải thích từ ngữ",
    "defined": "giải thích từ ngữ",
    "definition": "giải thích từ ngữ",
    "meaning": "giải thích từ ngữ",
    # quan hệ lao động
    "labour contract": "hợp đồng lao động",
    "labor contract": "hợp đồng lao động",
    "employment contract": "hợp đồng lao động",
    "contract": "hợp đồng lao động",
    "indefinite term": "không xác định thời hạn",
    "indefinite-term": "không xác định thời hạn",
    "indefinite": "không xác định thời hạn",
    "open-ended": "không xác định thời hạn",
    "permanent contract": "hợp đồng lao động không xác định thời hạn",
    "fixed-term": "xác định thời hạn",
    "fixed term": "xác định thời hạn",
    "definite term": "xác định thời hạn",
    "employee": "người lao động",
    "worker": "người lao động",
    "staff": "người lao động",
    "employer": "người sử dụng lao động",
    "female employee": "lao động nữ",
    "female worker": "lao động nữ",
    "male employee": "lao động nam",
    "male worker": "lao động nam",
    "foreign worker": "người lao động nước ngoài",
    "work permit": "giấy phép lao động",
    "trade union": "công đoàn",
    "collective agreement": "thỏa ước lao động tập thể",
    "probation": "thử việc",
    "probationary": "thử việc",
    "trial period": "thử việc",
    "resign": "đơn phương chấm dứt hợp đồng lao động",
    "resignation": "đơn phương chấm dứt hợp đồng lao động",
    "quit": "đơn phương chấm dứt hợp đồng lao động",
    "unilateral termination": "đơn phương chấm dứt hợp đồng lao động",
    "unilaterally terminate": "đơn phương chấm dứt hợp đồng lao động",
    "terminate": "chấm dứt hợp đồng lao động",
    "termination": "chấm dứt hợp đồng lao động",
    "notice": "báo trước",
    "notice period": "thời hạn báo trước",
    "notify": "báo trước",
    "without notice": "không cần báo trước",
    "without giving notice": "không cần báo trước",
    "dismiss": "kỷ luật sa thải",
    "dismissal": "kỷ luật sa thải",
    "fired": "kỷ luật sa thải",
    "discipline": "kỷ luật lao động",
    "absent without leave": "tự ý bỏ việc",
    "abandon": "tự ý bỏ việc",
    "skip work": "tự ý bỏ việc",
    "severance allowance": "trợ cấp thôi việc",
    "severance pay": "trợ cấp thôi việc",
    "severance": "trợ cấp thôi việc",
    "job loss allowance": "trợ cấp mất việc làm",
    # thời giờ làm việc, nghỉ
    "working hours": "thời giờ làm việc bình thường",
    "working time": "thời giờ làm việc bình thường",
    "normal hours": "thời giờ làm việc bình thường",
    "overtime": "làm thêm giờ",
    "working day": "ngày làm việc",
    "hour": "giờ",
    "day": "ngày",
    "daily": "ngày",
    "week": "tuần",
    "weekly": "tuần",
    "month": "tháng",
    "monthly": "tháng",
    "year": "năm",
    "weekly day off": "nghỉ hằng tuần",
    "rest day": "nghỉ hằng tuần",
    "public holiday": "nghỉ lễ tết",
    "holiday": "nghỉ lễ tết",
    "lunar new year": "tết âm lịch",
    "tet": "tết âm lịch",
    "annual leave": "nghỉ hằng năm",
    "paid leave": "nghỉ hằng năm hưởng nguyên lương",
    "maternity": "chế độ thai sản",
    "paternity": "lao động nam nghỉ việc hưởng chế độ thai sản khi vợ sinh con",
    "give birth": "sinh con",
    "childbirth": "sinh con",
    "retirement age": "tuổi nghỉ hưu",
    "retire": "tuổi nghỉ hưu",
    "retirement": "tuổi nghỉ hưu",
    "pension": "hưởng lương hưu",
    "college": "cao đẳng",
    "university": "đại học",
    "degree": "trình độ",
    "receive": "hưởng",
    "entitled": "được hưởng",
    # tiền lương
    "minimum wage": "mức lương tối thiểu vùng",
    "salary": "tiền lương",
    "wage": "tiền lương",
    "late payment": "trả lương không đúng thời hạn",
    "paid late": "trả lương không đúng thời hạn",
    "late salary": "trả lương không đúng thời hạn",
    "pay": "trả nộp",
    "paid": "trả nộp",
    "identity card": "giấy tờ tùy thân",
    "original documents": "bản chính giấy tờ tùy thân văn bằng chứng chỉ",
    "diploma": "văn bằng chứng chỉ",
    "certificate": "văn bằng chứng chỉ",
    # bảo hiểm
    "social insurance": "bảo hiểm xã hội",
    "compulsory": "bắt buộc",
    "mandatory": "bắt buộc",
    "voluntary": "tự nguyện",
    "health insurance": "bảo hiểm y tế",
    "unemployment insurance": "bảo hiểm thất nghiệp",
    "unemployment benefit": "trợ cấp thất nghiệp",
    "lump sum": "một lần",
    "lump-sum": "một lần",
    "one-time": "một lần",
    "sick leave": "chế độ ốm đau",
    "occupational accident": "tai nạn lao động",
    "contribute": "đóng",
    "contribution": "đóng",
    # thuế thu nhập cá nhân
    "personal income tax": "thuế thu nhập cá nhân",
    "pit": "thuế thu nhập cá nhân",
    "income tax": "thuế thu nhập cá nhân",
    "corporate income tax": "thuế thu nhập doanh nghiệp",
    "enterprise income tax": "thuế thu nhập doanh nghiệp",
    "tax": "thuế",
    "taxpayer": "người nộp thuế",
    "taxable income": "thu nhập chịu thuế",
    "assessable income": "thu nhập tính thuế",
    "income": "thu nhập",
    "family deduction": "giảm trừ gia cảnh",
    "family circumstance deduction": "giảm trừ gia cảnh",
    "personal deduction": "giảm trừ gia cảnh bản thân",
    "personal allowance": "giảm trừ gia cảnh bản thân",
    "deduction": "giảm trừ",
    "dependant": "người phụ thuộc",
    "dependent": "người phụ thuộc",
    "tax bracket": "biểu thuế lũy tiến từng phần",
    "progressive tax": "biểu thuế lũy tiến từng phần",
    "tax rate": "thuế suất",
    "tax refund": "hoàn thuế",
    "tax finalization": "quyết toán thuế",
    "tax finalisation": "quyết toán thuế",
    "withhold": "khấu trừ",
    "withholding": "khấu trừ",
    "tax resident": "cá nhân cư trú",
    "resident": "cá nhân cư trú",
    "non-resident": "cá nhân không cư trú",
    "lottery": "trúng thưởng xổ số",
    "prize": "trúng thưởng",
    "winning": "trúng thưởng",
    "inheritance": "nhận thừa kế",
    "gift": "quà tặng",
    "real estate": "bất động sản",
    "property": "bất động sản",
    "house": "nhà ở bất động sản",
    "land": "quyền sử dụng đất",
    "sell": "chuyển nhượng",
    "sale": "chuyển nhượng",
    "transfer": "chuyển nhượng",
    "sibling": "anh chị em ruột",
    "brother": "anh chị em ruột",
    "sister": "anh chị em ruột",
    "household business": "hộ kinh doanh",
    "business household": "hộ kinh doanh",
    "self-employed": "cá nhân kinh doanh",
    "revenue": "doanh thu",
    "turnover": "doanh thu",
    "rental": "cho thuê tài sản",
    "tuition": "học phí",
    "medical expense": "khám chữa bệnh",
    "freelancer": "không ký hợp đồng lao động",
    "collaborator": "không ký hợp đồng lao động",
    # lĩnh vực khác hay được hỏi (dịch đúng để bước rerank nhận ra kho văn bản không nói tới và từ chối đúng)
    "marriage": "kết hôn",
    "divorce": "ly hôn",
    "register": "đăng ký",
    "registration": "đăng ký",
    "foreigner": "người nước ngoài",
    "foreign": "nước ngoài",
    "company": "công ty doanh nghiệp",
    "enterprise": "doanh nghiệp",
    "joint stock company": "công ty cổ phần",
    "limited liability company": "công ty trách nhiệm hữu hạn",
    "establish": "thành lập",
    "land use": "sử dụng đất",
    "agricultural": "nông nghiệp",
    "traffic": "giao thông",
    "motorbike": "xe máy",
    "motorcycle": "xe máy",
    "car": "ô tô",
    "red light": "đèn đỏ",
    "running a red light": "vượt đèn đỏ",
    "driving licence": "giấy phép lái xe",
    "driving license": "giấy phép lái xe",
    "value added tax": "thuế giá trị gia tăng",
    "vat": "thuế giá trị gia tăng",
    "interest rate": "lãi suất",
    "vat rate": "thuế suất thuế giá trị gia tăng",
    "corporate income tax rate": "thuế suất thuế thu nhập doanh nghiệp",
    "loan": "vay",
    "agreed": "thỏa thuận",
    "civil code": "bộ luật dân sự",
    "estate": "di sản",
    "marriage age": "tuổi kết hôn",
    "marry": "kết hôn",
    "men": "nam",
    "women": "nữ",
    "apartment": "căn hộ",
    "condominium": "nhà chung cư",
    "apartment building": "nhà chung cư",
    "social housing": "nhà ở xã hội",
    "deposit": "đặt cọc",
    "real estate broker": "môi giới bất động sản",
    "personal data": "dữ liệu cá nhân",
    "data breach": "vi phạm bảo vệ dữ liệu cá nhân",
    "breach": "vi phạm",
    "reported": "thông báo",
    "hours": "giờ",
    "member": "thành viên",
    "consumer": "người tiêu dùng",
    "door-to-door": "bán hàng tận cửa",
    "reconsider": "cân nhắc",
    "speeding": "chạy quá tốc độ",
    "drunk driving": "nồng độ cồn",
    "alcohol": "nồng độ cồn",
    "e-invoice": "hóa đơn điện tử",
    "electronic invoice": "hóa đơn điện tử",
    "late payment interest": "tiền chậm nộp",
    "term": "thời hạn",
    "procedure": "thủ tục",
    "documents": "giấy tờ",
    # đầu tư, thương mại
    "investment law": "luật đầu tư",
    "law on investment": "luật đầu tư",
    "investment project": "dự án đầu tư",
    "foreign investor": "nhà đầu tư nước ngoài",
    "investor": "nhà đầu tư",
    "economic zone": "khu kinh tế",
    "operating term": "thời hạn hoạt động",
    "prohibited business": "ngành, nghề cấm đầu tư kinh doanh",
    "debt collection": "dịch vụ đòi nợ",
    "commercial law": "luật thương mại",
    "commercial contract": "hợp đồng thương mại",
    "penalty for breach": "mức phạt vi phạm",
    "outside": "ngoài",
    "breach of contract": "vi phạm hợp đồng",
    "commercial dispute": "tranh chấp thương mại",
    "statute of limitations": "thời hiệu khởi kiện",
    "lawsuit": "khởi kiện",
    "retail outlet": "cơ sở bán lẻ",
    "economic needs test": "kiểm tra nhu cầu kinh tế",
    "shopping mall": "trung tâm thương mại",
    "chapter": "chương",
    "certify": "xác nhận",
    "certifies": "xác nhận",
    # chung
    "fee": "phí",
    "testing": "thử nghiệm",
    "test": "thử nghiệm",
    "exempt": "miễn",
    "exemption": "miễn",
    "waive": "miễn",
    "application": "hồ sơ",
    "dossier": "hồ sơ",
    "documents required": "hồ sơ",
    "condition": "điều kiện",
    "eligible": "điều kiện",
    "requirement": "điều kiện",
    "deadline": "thời hạn",
    "time limit": "thời hạn",
    "on time": "đúng hạn",
    "penalty": "xử phạt",
    "penalised": "xử phạt",
    "penalized": "xử phạt",
    "fine": "mức phạt",
    "fined": "phạt tiền",
    "sanction": "xử lý vi phạm",
    "consequence": "xử lý vi phạm",
    "violation": "vi phạm",
    "how much": "mức",
    "amount": "mức",
    "rate": "mức",
    "maximum": "tối đa",
    "at most": "tối đa",
    "up to": "tối đa",
    "at least": "ít nhất",
    "minimum": "ít nhất",
    "less than": "dưới",
    "under": "dưới",
    "right": "quyền",
    "obligation": "nghĩa vụ",
    # thương mại, đất đai chuyên ngành (Luật 44/2019, 75/2025, 71/2025, 93/2025, 95/2025)
    "commercial advertising": "quảng cáo thương mại",
    "advertising": "quảng cáo",
    "promotion": "khuyến mại",
    "promotions": "khuyến mại",
    "alcohol content": "độ cồn",
    "railway": "đường sắt",
    "railways": "đường sắt",
    "laboratory": "phòng thí nghiệm",
    "laboratories": "phòng thí nghiệm",
    "incubator": "ươm tạo",
    "incubators": "ươm tạo",
    "digital technology industry": "công nghiệp công nghệ số",
    "digital technology": "công nghệ số",
    "land rent": "tiền thuê đất",
    "land use fee": "tiền sử dụng đất",
    "land use fees": "tiền sử dụng đất",
}

# Danh từ chính đứng sau trong cụm tiếng Anh nhưng đứng trước trong tiếng Việt ("X fee" -> "phí X").
EN_HEAD_NOUNS = frozenset({"fee", "rate", "amount", "deadline", "procedure", "condition", "dossier", "application"})

_RE_EN_TERMS = re.compile(
    r"(?<![a-z])(" + "|".join(re.escape(k) for k in sorted(EN_VI, key=len, reverse=True)) + r")(?:e?s|e?d|ing)?(?![a-z])"
    r"|(\d{1,4}/\d{4}(?:/[a-zđ0-9\-]+)?)|(\d+(?:[.,]\d+)*%?)"
)


# Từ tiếng Anh không mang nội dung (bỏ khi giữ lại từ chưa dịch được).
_EN_FILLER = EN_WORDS | frozenset(
    ["need", "needed", "needs", "want", "wants", "happen", "happens", "happened", "current", "currently", "now", "long", "often", "number", "get", "got", "give", "gives", "given", "make", "made", "according", "vietnam", "vietnamese", "which", "whether", "also", "only", "still", "just", "very"]
)
_RE_EN_WORD = re.compile(r"[a-z]+(?:[-'][a-z]+)*")


def english_content_words(query: str) -> list[str]:
    """Từ nội dung của câu tiếng Anh (bỏ từ chức năng): giữ kèm bản dịch để bước rerank biết câu hỏi còn
    những ý nào mà bảng thuật ngữ chưa dịch được ("marriage", "motorbike")."""
    return [w for w in _RE_EN_WORD.findall(query.lower()) if w not in _EN_FILLER and len(w) > 2]


def translate_query(query: str) -> str:
    """Câu hỏi tiếng Anh -> chuỗi thuật ngữ pháp lý tiếng Việt (giữ thứ tự, giữ con số và số hiệu).

    "How many days notice for an indefinite-term labour contract?" ->
    "ngày báo trước không xác định thời hạn hợp đồng lao động". Không khớp thuật ngữ nào -> "".
    """
    q = query.lower()
    out: list[str] = []
    has_term = False

    prev_end = -1
    for m in _RE_EN_TERMS.finditer(q):
        adjacent = prev_end >= 0 and not q[prev_end:m.start()].strip()
        prev_end = m.end()
        if m.group(1):
            tok, has_term = EN_VI[m.group(1)], True
        else:
            tok = (m.group(2) or "").upper() or m.group(3)
        if out and out[-1] == tok:
            continue
        if m.group(1) in EN_HEAD_NOUNS and adjacent and out:
            out.insert(len(out) - 1, tok)  # "testing fee" -> "phí thử nghiệm" (danh từ chính đứng trước)
        else:
            out.append(tok)
    return " ".join(out) if has_term else ""  # chỉ có con số / không có thuật ngữ -> ""


# Biến thể chính tả coi là một từ (văn bản dùng lẫn lộn): áp cho cả truy vấn và văn bản trong BM25.
SPELLING_VARIANTS: dict[str, str] = {"hàng": "hằng"}

_PATTERNS = [(re.compile(r"(?<!\w)" + re.escape(k) + r"(?!\w)"), v) for k, v in
             sorted(COLLOQUIAL.items(), key=lambda kv: len(kv[0]), reverse=True)]


def expand_query(query: str) -> str:
    """Nối thêm thuật ngữ pháp lý tương ứng với các cụm đời thường có trong câu hỏi (cả tiếng Anh)."""
    if detect_lang(query) == "en" and (vi := translate_query(query)):
        query = f"{query} {vi}"
    q = fold_for_match(query)
    extra: list[str] = []
    for pat, term in _PATTERNS:
        if pat.search(q) and term not in q and term not in extra:
            extra.append(term)
    return f"{query} {' '.join(extra)}" if extra else query
