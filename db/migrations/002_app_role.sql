-- Vai trò ứng dụng: mọi transaction của API chạy dưới vai trò này (SET LOCAL ROLE) để RLS luôn có hiệu lực,
-- kể cả khi chuỗi kết nối dùng tài khoản superuser (superuser và chủ bảng bỏ qua RLS).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'legal_app') THEN
        CREATE ROLE legal_app NOLOGIN NOBYPASSRLS;
    END IF;
END $$;

DO $$
BEGIN
    EXECUTE format('GRANT legal_app TO %I', current_user);
EXCEPTION WHEN others THEN
    RAISE NOTICE 'không cấp được legal_app cho %: %', current_user, SQLERRM;
END $$;

GRANT USAGE ON SCHEMA public TO legal_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO legal_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO legal_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO legal_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO legal_app;

CREATE INDEX IF NOT EXISTS usage_events_created_idx ON usage_events(created_at);
CREATE INDEX IF NOT EXISTS messages_feedback_idx ON messages(feedback) WHERE feedback = -1;
CREATE INDEX IF NOT EXISTS subscriptions_provider_sub_idx ON subscriptions(provider_sub_id);
CREATE INDEX IF NOT EXISTS orgs_stripe_customer_idx ON orgs(stripe_customer_id);
