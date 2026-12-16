import type { Metadata } from "next";
import { DraftNotice } from "@/components/legal/DraftNotice";

export const metadata: Metadata = { title: "Điều khoản sử dụng (bản nháp)" };

export default function TermsPage() {
  return (
    <article className="prose-answer mx-auto max-w-3xl px-4 py-14">
      <h1 className="text-3xl font-semibold">Điều khoản sử dụng</h1>
      <DraftNotice />
      <h2>1. Phạm vi dịch vụ</h2>
      <p>
        Luật Dẫn Nguồn (“Dịch vụ”) là công cụ tra cứu và hỏi đáp thông tin pháp luật Việt Nam, có trích dẫn tới văn bản quy
        phạm pháp luật. Dịch vụ <strong>không</strong> cung cấp dịch vụ pháp lý, không thiết lập quan hệ luật sư – khách hàng.
      </p>
      <h2>2. Tính chất tham khảo</h2>
      <p>
        Mọi câu trả lời chỉ là thông tin tham khảo, có thể chưa đầy đủ, chưa cập nhật hoặc không phù hợp với tình huống cụ thể
        của bạn. Bạn có trách nhiệm đối chiếu với văn bản gốc và tham khảo ý kiến chuyên gia trước khi ra quyết định.
      </p>
      <h2>3. Tài khoản</h2>
      <ul>
        <li>Bạn chịu trách nhiệm bảo mật thông tin đăng nhập và mọi hoạt động trên tài khoản của mình.</li>
        <li>Không chia sẻ tài khoản, không dùng công cụ tự động để khai thác dịch vụ ngoài API được cung cấp.</li>
      </ul>
      <h2>4. Gói dịch vụ và thanh toán</h2>
      <ul>
        <li>Quyền lợi của từng gói được mô tả tại trang Bảng giá và có thể thay đổi kèm thông báo trước.</li>
        <li>Gói trả phí tự động gia hạn theo chu kỳ cho đến khi bạn hủy. Chính sách hoàn tiền: [cần bổ sung].</li>
      </ul>
      <h2>5. Hành vi bị cấm</h2>
      <p>Sử dụng dịch vụ cho mục đích trái pháp luật, phát tán mã độc, cố ý làm quá tải hệ thống hoặc vi phạm quyền của người khác.</p>
      <h2>6. Giới hạn trách nhiệm</h2>
      <p>[Cần luật sư soạn thảo phù hợp với pháp luật Việt Nam.]</p>
      <h2>7. Liên hệ</h2>
      <p>[Thông tin pháp nhân, địa chỉ, email hỗ trợ – cần bổ sung.]</p>
    </article>
  );
}
