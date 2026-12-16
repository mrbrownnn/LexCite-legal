import Link from "next/link";
import { BadgeCheck, CalendarClock, FileSearch, ShieldCheck } from "lucide-react";
import { DemoPreview } from "@/components/landing/DemoPreview";

const STEPS = [
  {
    icon: FileSearch,
    title: "Dẫn nguồn đến Điều, Khoản, Điểm",
    body: "Mỗi ý trong câu trả lời đều gắn số [1], [2]… Bấm vào là thấy ngay đoạn luật gốc được tô sáng, kèm liên kết tới văn bản.",
  },
  {
    icon: CalendarClock,
    title: "Đúng hiệu lực",
    body: "Mình kiểm tra văn bản còn hiệu lực, đã bị sửa đổi hay hết hiệu lực. Bạn còn có thể hỏi theo một ngày áp dụng cụ thể.",
  },
  {
    icon: ShieldCheck,
    title: "Không bịa",
    body: "Câu nào không kiểm chứng được với nguồn sẽ được đánh dấu ⚠️. Không có căn cứ thì mình nói thẳng là không có.",
  },
];

export default function LandingPage() {
  return (
    <>
      <section className="mx-auto max-w-6xl px-4 pb-16 pt-14 md:pt-20">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-4 inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1 text-xs font-medium text-brand">
            <BadgeCheck className="h-3.5 w-3.5" aria-hidden /> Hỏi đáp pháp luật Việt Nam có dẫn nguồn
          </p>
          <h1 className="text-balance text-4xl font-semibold tracking-tight md:text-5xl">
            Hỏi luật bằng tiếng Việt, nhận câu trả lời <span className="text-brand">có căn cứ rõ ràng</span>
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-pretty text-lg text-fg-muted">
            Đặt câu hỏi như đang trò chuyện. Mình tìm đúng điều khoản, kiểm tra hiệu lực và trích dẫn tận Điều, Khoản, Điểm để bạn
            yên tâm kiểm chứng.
          </p>
          <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/register" className="btn-primary px-6 py-3 text-base">
              Bắt đầu miễn phí
            </Link>
            <Link href="/pricing" className="btn-secondary px-6 py-3 text-base">
              Xem bảng giá
            </Link>
          </div>
        </div>
        <div className="mx-auto mt-14 max-w-5xl">
          <DemoPreview />
          <p className="mt-3 text-center text-xs text-fg-muted">Giao diện minh họa. Bấm vào số [1], [2] để xem nguồn.</p>
        </div>
      </section>

      <section id="cach-hoat-dong" className="scroll-mt-16 border-t border-line bg-surface-2 py-16">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="text-center text-2xl font-semibold md:text-3xl">Cách hoạt động</h2>
          <p className="mx-auto mt-3 max-w-2xl text-center text-fg-muted">
            Ba nguyên tắc giúp câu trả lời đáng tin hơn một chatbot thông thường.
          </p>
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {STEPS.map((s) => (
              <div key={s.title} className="card p-6">
                <s.icon className="h-6 w-6 text-brand" aria-hidden />
                <h3 className="mt-4 font-semibold">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-fg-muted">{s.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="py-16">
        <div className="mx-auto max-w-3xl px-4 text-center">
          <h2 className="text-2xl font-semibold md:text-3xl">Thử ngay với câu hỏi của bạn</h2>
          <p className="mt-3 text-fg-muted">
            Gói miễn phí có sẵn lượt hỏi mỗi ngày, không cần thẻ thanh toán. Thông tin tham khảo, không thay thế tư vấn pháp lý.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Link href="/register" className="btn-primary px-6 py-3 text-base">
              Tạo tài khoản miễn phí
            </Link>
            <Link href="/faq" className="btn-ghost px-6 py-3 text-base">
              Câu hỏi thường gặp
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
