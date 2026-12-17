-- Yêu cầu tư vấn gói Business từ trang Bảng giá. Không thuộc tổ chức nào (không RLS): chỉ trang quản trị đọc.
-- org_id/user_id: người gửi đang đăng nhập (để quản trị viên đặt gói đúng tổ chức); NULL nếu khách vãng lai.
CREATE TABLE IF NOT EXISTS sales_leads (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name       text NOT NULL,
    email      text NOT NULL,
    company    text NOT NULL,
    team_size  integer NOT NULL CHECK (team_size > 0),
    message    text NOT NULL DEFAULT '',
    user_id    uuid REFERENCES users(id) ON DELETE SET NULL,
    org_id     uuid REFERENCES orgs(id) ON DELETE SET NULL,
    ip         inet,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sales_leads_created_idx ON sales_leads(created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON sales_leads TO legal_app;
