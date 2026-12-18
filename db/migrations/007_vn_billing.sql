-- Thanh toán trong nước (PayOS VietQR, VNPay) theo kỳ trả trước 1/3/12 tháng, hóa đơn điện tử, hoàn tiền thủ công.
-- Xem docs/api.md "Thanh toán Việt Nam" và docs/operations.md "Thanh toán Việt Nam & hóa đơn điện tử".

-- Giá theo kỳ trả trước (VND, đã gồm thuế nếu có). Không viết cứng trong code: quản trị sửa trong DB.
CREATE TABLE IF NOT EXISTS plan_periods (
    plan_id   text NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
    months    integer NOT NULL CHECK (months IN (1, 3, 12)),
    price_vnd bigint NOT NULL CHECK (price_vnd > 0),
    PRIMARY KEY (plan_id, months)
);
INSERT INTO plan_periods (plan_id, months, price_vnd)
SELECT 'pro', m, p FROM (VALUES (1, 149000), (3, 399000), (12, 1490000)) AS v(m, p)   -- 3 tháng ~ -10%, 12 tháng ~ tặng 2
WHERE EXISTS (SELECT 1 FROM plans WHERE id = 'pro')
ON CONFLICT DO NOTHING;

-- Mã đơn số nguyên dương (PayOS yêu cầu orderCode integer; VNPay dùng làm vnp_TxnRef). Duy nhất, không tái sử dụng.
CREATE SEQUENCE IF NOT EXISTS payment_order_code_seq START WITH 100001;

CREATE TABLE IF NOT EXISTS payment_orders (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    order_code      bigint NOT NULL UNIQUE DEFAULT nextval('payment_order_code_seq'),
    org_id          uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id) ON DELETE SET NULL,
    method          text NOT NULL CHECK (method IN ('payos', 'vnpay')),     -- người dùng chọn
    provider        text NOT NULL CHECK (provider IN ('payos', 'vnpay', 'mock')),  -- cổng thực sự xử lý
    plan_id         text NOT NULL REFERENCES plans(id),
    months          integer NOT NULL CHECK (months IN (1, 3, 12)),
    amount_vnd      bigint NOT NULL CHECK (amount_vnd > 0),
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'paid', 'failed', 'canceled', 'expired', 'refunded')),
    provider_ref    text,              -- PayOS paymentLinkId; VNPay vnp_TransactionNo
    provider_txn    text,              -- PayOS reference (mã giao dịch ngân hàng); VNPay vnp_BankTranNo
    checkout_url    text,
    qr_code         text,              -- chuỗi VietQR (PayOS) để vẽ mã QR
    buyer           jsonb,             -- thông tin xuất hóa đơn chụp lại lúc thanh toán
    locale          text NOT NULL DEFAULT 'vi',
    client_ip       text,
    expires_at      timestamptz NOT NULL,
    paid_at         timestamptz,
    period_start    timestamptz,
    period_end      timestamptz,
    refunded_vnd    bigint NOT NULL DEFAULT 0,
    failure_reason  text,
    last_checked_at timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS payment_orders_org_idx ON payment_orders(org_id, created_at DESC);
CREATE INDEX IF NOT EXISTS payment_orders_pending_idx ON payment_orders(created_at) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS payment_refunds (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id     uuid NOT NULL REFERENCES payment_orders(id) ON DELETE CASCADE,
    org_id       uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    amount_vnd   bigint NOT NULL CHECK (amount_vnd > 0),
    reason       text NOT NULL DEFAULT '',
    provider_ref text,                 -- mã giao dịch hoàn tiền bên cổng / ngân hàng (ghi tay)
    recorded_by  uuid REFERENCES users(id) ON DELETE SET NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS payment_refunds_order_idx ON payment_refunds(order_id);

-- Thông tin xuất hóa đơn mặc định của tổ chức (điền sẵn ở trang thanh toán).
CREATE TABLE IF NOT EXISTS billing_profiles (
    org_id       uuid PRIMARY KEY REFERENCES orgs(id) ON DELETE CASCADE,
    buyer_type   text NOT NULL CHECK (buyer_type IN ('company', 'personal')),
    name         text NOT NULL DEFAULT '',     -- người mua (cá nhân) / người đại diện
    company_name text NOT NULL DEFAULT '',
    tax_code     text NOT NULL DEFAULT '',
    address      text NOT NULL DEFAULT '',
    email        text NOT NULL DEFAULT '',
    updated_at   timestamptz NOT NULL DEFAULT now()
);

-- Hóa đơn điện tử: một hóa đơn cho mỗi đơn đã thanh toán (idempotent theo order_id và reference_code).
CREATE TABLE IF NOT EXISTS invoices (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id        uuid NOT NULL UNIQUE REFERENCES payment_orders(id) ON DELETE CASCADE,
    org_id          uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    provider        text NOT NULL,
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'processing', 'issued', 'failed', 'skipped')),
    reference_code  text NOT NULL UNIQUE,
    tracking_code   text,
    invoice_number  text,
    lookup_code     text,
    pdf_url         text,
    buyer           jsonb NOT NULL,
    subtotal_vnd    bigint NOT NULL,
    vat_rate        text NOT NULL,
    vat_vnd         bigint NOT NULL,
    total_vnd       bigint NOT NULL,
    attempts        integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    last_error      text,
    issued_at       timestamptz,
    emailed_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS invoices_due_idx ON invoices(next_attempt_at) WHERE status IN ('pending', 'processing');
CREATE INDEX IF NOT EXISTS invoices_org_idx ON invoices(org_id, created_at DESC);

-- Nhắc gia hạn (D-7, D-1, hết hạn): mỗi mốc gửi một lần cho mỗi ngày hết hạn.
CREATE TABLE IF NOT EXISTS subscription_reminders (
    org_id     uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    period_end timestamptz NOT NULL,
    kind       text NOT NULL CHECK (kind IN ('d7', 'd1', 'expired')),
    sent_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, period_end, kind)
);

-- RLS như các bảng multi-tenant khác (001_init.sql).
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['payment_orders', 'payment_refunds', 'billing_profiles', 'invoices'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (app_bypass() OR org_id = app_org()) '
                       'WITH CHECK (app_bypass() OR org_id = app_org())', t);
    END LOOP;
END $$;

GRANT SELECT, INSERT, UPDATE, DELETE ON plan_periods, payment_orders, payment_refunds, billing_profiles, invoices,
    subscription_reminders TO legal_app;
GRANT USAGE, SELECT, UPDATE ON SEQUENCE payment_order_code_seq TO legal_app;
