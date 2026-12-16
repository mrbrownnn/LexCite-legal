import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Câu hỏi thường gặp" };

const FAQ: { q: string; a: React.ReactNode }[] = [
  {
    q: "Câu trả lời có thay thế được luật sư không?",
    a: "Không. Đây là công cụ tra cứu, cung cấp thông tin tham khảo kèm nguồn. Với vụ việc cụ thể, có tranh chấp hoặc giá trị lớn, bạn nên hỏi ý kiến luật sư hoặc cơ quan có thẩm quyền.",
  },
  {
    q: "Dẫn nguồn hoạt động thế nào?",
    a: "Mỗi ý trong câu trả lời có số [1], [2]… trỏ tới Điều, Khoản, Điểm cụ thể. Bấm vào số đó để xem toàn văn Điều với đoạn liên quan được tô sáng và liên kết tới văn bản gốc.",
  },
  {
    q: "Làm sao biết văn bản còn hiệu lực?",
    a: "Mỗi nguồn có nhãn hiệu lực: xanh là còn hiệu lực, vàng là đã được sửa đổi, đỏ là hết hiệu lực. Bạn cũng có thể chọn “Ngày áp dụng” để hỏi theo pháp luật tại một thời điểm trong quá khứ.",
  },
  {
    q: "Ký hiệu ⚠️ trong câu trả lời nghĩa là gì?",
    a: "Đó là câu mà hệ thống chưa kiểm chứng được đầy đủ với nguồn. Bạn nên đối chiếu kỹ văn bản gốc trước khi sử dụng thông tin đó.",
  },
  {
    q: "Nhãn “Bản OCR” là gì?",
    a: "Văn bản được nhận dạng từ bản scan nên có thể sai chính tả hoặc số liệu. Hãy mở văn bản gốc để đối chiếu.",
  },
  {
    q: "Dữ liệu câu hỏi của mình có được bảo mật không?",
    a: (
      <>
        Câu hỏi chỉ dùng để trả lời và cải thiện chất lượng dịch vụ theo{" "}
        <Link href="/privacy" className="link">
          Chính sách quyền riêng tư
        </Link>
        . Bạn có thể tải toàn bộ dữ liệu hoặc xóa tài khoản bất cứ lúc nào trong trang Tài khoản.
      </>
    ),
  },
  {
    q: "Mình hết lượt hỏi trong ngày thì sao?",
    a: (
      <>
        Lượt hỏi được làm mới mỗi ngày. Nếu cần hỏi nhiều hơn, bạn có thể{" "}
        <Link href="/pricing" className="link">
          nâng cấp gói
        </Link>
        .
      </>
    ),
  },
];

export default function FaqPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-14">
      <h1 className="text-3xl font-semibold">Câu hỏi thường gặp</h1>
      <div className="mt-8 space-y-3">
        {FAQ.map((f) => (
          <details key={f.q} className="card group p-4 open:shadow-sm">
            <summary className="cursor-pointer list-none font-medium marker:hidden focus-visible:outline-2 focus-visible:outline-brand">
              <span className="flex items-center justify-between gap-4">
                {f.q}
                <span className="text-fg-muted transition-transform group-open:rotate-45" aria-hidden>
                  +
                </span>
              </span>
            </summary>
            <div className="mt-3 text-sm leading-relaxed text-fg-muted">{f.a}</div>
          </details>
        ))}
      </div>
    </div>
  );
}
