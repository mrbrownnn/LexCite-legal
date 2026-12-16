import type { Metadata } from "next";
import { DraftNotice } from "@/components/legal/DraftNotice";

export const metadata: Metadata = { title: "Chính sách quyền riêng tư (bản nháp)" };

export default function PrivacyPage() {
  return (
    <article className="prose-answer mx-auto max-w-3xl px-4 py-14">
      <h1 className="text-3xl font-semibold">Chính sách quyền riêng tư</h1>
      <DraftNotice />
      <h2>1. Dữ liệu chúng tôi thu thập</h2>
      <ul>
        <li>Thông tin tài khoản: tên, email, mật khẩu (được băm), cài đặt xác thực 2 bước.</li>
        <li>Nội dung bạn gửi: câu hỏi, đánh giá, tài liệu riêng bạn tải lên.</li>
        <li>Dữ liệu kỹ thuật: địa chỉ IP, trình duyệt của các phiên đăng nhập, nhật ký sử dụng để chống lạm dụng.</li>
      </ul>
      <h2>2. Mục đích sử dụng</h2>
      <ul>
        <li>Cung cấp câu trả lời và lưu lịch sử trò chuyện theo gói của bạn.</li>
        <li>Bảo mật tài khoản, giới hạn tốc độ, tính phí.</li>
        <li>Cải thiện chất lượng câu trả lời (ví dụ: câu trả lời bị đánh giá không tốt có thể được xem xét để đánh giá chất lượng).</li>
      </ul>
      <h2>3. Chia sẻ dữ liệu</h2>
      <p>
        Chúng tôi không bán dữ liệu cá nhân. Dữ liệu có thể được xử lý bởi nhà cung cấp hạ tầng, mô hình ngôn ngữ và cổng thanh toán
        [danh sách cần bổ sung] theo hợp đồng xử lý dữ liệu. Trang web không dùng mã theo dõi quảng cáo.
      </p>
      <h2>4. Quyền của bạn</h2>
      <ul>
        <li>Tải toàn bộ dữ liệu của bạn tại Tài khoản → Vùng nguy hiểm.</li>
        <li>Xóa tài khoản và dữ liệu bất cứ lúc nào.</li>
        <li>Yêu cầu chỉnh sửa, hạn chế xử lý: [kênh liên hệ cần bổ sung].</li>
      </ul>
      <h2>5. Lưu trữ</h2>
      <p>Thời hạn lưu lịch sử theo gói dịch vụ. Cookie duy nhất là cookie đăng nhập (HttpOnly) cần thiết cho dịch vụ.</p>
      <h2>6. Liên hệ</h2>
      <p>[Thông tin người phụ trách bảo vệ dữ liệu – cần bổ sung.]</p>
    </article>
  );
}
