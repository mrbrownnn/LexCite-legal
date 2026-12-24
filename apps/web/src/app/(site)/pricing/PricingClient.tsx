"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Minus } from "lucide-react";
import { api } from "@/lib/api";
import type { Plan, PlanId } from "@/lib/types";
import { ENTITLEMENT_ROWS, FALLBACK_PLANS, planTagline } from "@/lib/plans";
import { planName } from "@/lib/format";
import { useAuth } from "@/components/auth/AuthProvider";
import { Alert } from "@/components/ui/Alert";
import { Modal } from "@/components/ui/Modal";
import { ContactSalesForm } from "./ContactSalesForm";
import { useI18n } from "@/lib/i18n/I18nProvider";
import { useT } from "@/lib/i18n/I18nProvider";

function Cell({ v }: { v: string | boolean }) {
  const t = useT();
  if (v === true) return <Check className="mx-auto h-4 w-4 text-brand" aria-label={t("common.yes")} />;
  if (v === false) return <Minus className="mx-auto h-4 w-4 text-fg-muted" aria-label={t("common.no")} />;
  return <span>{v}</span>;
}

// Gói trả phí chưa có giá niêm yết (Business): không mua trực tuyến, API checkout từ chối -> hiện "Liên hệ".
function isContactSales(p: Plan): boolean {
  return p.id !== "free" && !p.price_vnd;
}

export function PricingClient({ contact = null }: { contact?: "field" | null }) {
  const router = useRouter();
  const { status, me } = useAuth();
  const [plans, setPlans] = useState<Plan[]>(FALLBACK_PLANS);
  const [fallback, setFallback] = useState(false);
  const [busy, setBusy] = useState<PlanId | null>(null);
  // /pricing?contact=field (liên kết "Đề xuất lĩnh vực" ở trang chủ): mở sẵn form liên hệ
  const [contactOpen, setContactOpen] = useState(contact === "field");
  const [contactTopic, setContactTopic] = useState<"field" | null>(contact);
  const { t, locale, fmt } = useI18n();

  useEffect(() => {
    let cancelled = false;
    api
      .get<Plan[]>("/plans", { auth: false })
      .then((p) => {
        if (!cancelled && Array.isArray(p) && p.length) setPlans(p);
      })
      .catch(() => {
        if (!cancelled) setFallback(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const current = me?.org.plan;

  async function choose(plan: Plan) {
    if (plan.id === "free") {
      router.push(status === "authenticated" ? "/chat" : "/register");
      return;
    }
    if (isContactSales(plan)) {
      setContactTopic(null);
      setContactOpen(true);
      return;
    }
    // Trang thanh toán: chọn VietQR (PayOS) / VNPay / thẻ quốc tế, kỳ 1/3/12 tháng và thông tin xuất hóa đơn.
    const checkout = `/checkout?plan=${plan.id}`;
    if (status !== "authenticated") {
      router.push(`/register?next=${encodeURIComponent(checkout)}`);
      return;
    }
    setBusy(plan.id);
    router.push(checkout);
  }

  return (
    <div className="mt-10">
      {fallback && (
        <Alert tone="info" className="mx-auto mb-6 max-w-2xl">
          {t("pricing.fallback")}
        </Alert>
      )}
      <Modal
        open={contactOpen}
        onClose={() => setContactOpen(false)}
        title={contactTopic === "field" ? t("landing.suggest.title") : t("pricing.contactTitle")}
      >
        <p className="mb-4 text-sm text-fg-muted">
          {contactTopic === "field" ? t("landing.suggest.body") : t("pricing.contactBody")}
        </p>
        <ContactSalesForm
          onDone={() => setContactOpen(false)}
          initialMessage={contactTopic === "field" ? t("landing.suggest.prefill") : ""}
        />
      </Modal>
      {/* Mỗi thẻ là subgrid 5 hàng (tên, mô tả, giá, quyền lợi, nút) nên giá của 3 gói luôn thẳng hàng. */}
      <div className="grid gap-4 md:grid-cols-3 md:gap-y-0">
        {plans.map((p) => {
          const highlight = p.id === "pro";
          const isCurrent = current === p.id;
          return (
            <section
              key={p.id}
              aria-labelledby={`plan-${p.id}`}
              className={`card relative flex flex-col p-6 md:row-span-5 md:grid md:grid-rows-subgrid md:gap-y-0 ${highlight ? "border-brand ring-1 ring-brand" : ""}`}
            >
              <h2 id={`plan-${p.id}`} className="text-lg font-semibold">
                {planName(t, p.id)}
              </h2>
              <p className="mt-1 text-sm text-fg-muted">{planTagline(t, p.id)}</p>
              <p className="mt-5">
                <span className="text-3xl font-semibold">{isContactSales(p) ? t("pricing.contact") : fmt.vnd(p.price_vnd)}</span>
                {p.price_vnd > 0 && <span className="text-sm text-fg-muted"> {t("pricing.perMonth")}</span>}
              </p>
              <ul className="mt-5 flex-1 space-y-2 text-sm">
                {ENTITLEMENT_ROWS.map((r) => {
                  const v = r.value(p.entitlements, t, locale);
                  if (v === false) return null;
                  return (
                    <li key={r.label} className="flex items-start gap-2">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
                      <span>
                        {r.standalone && typeof v === "string" ? (
                          v
                        ) : (
                          <>
                            {t(r.label)}
                            {typeof v === "string" && (
                              <>
                                : <strong className="font-medium">{v}</strong>
                              </>
                            )}
                          </>
                        )}
                      </span>
                    </li>
                  );
                })}
              </ul>
              <button
                className={`${highlight ? "btn-primary" : "btn-secondary"} mt-6 w-full self-end py-2.5`}
                disabled={isCurrent || busy !== null}
                onClick={() => void choose(p)}
              >
                {isCurrent
                  ? t("pricing.current")
                  : busy === p.id
                    ? t("pricing.redirecting")
                    : p.id === "free"
                      ? t("pricing.useFree")
                      : isContactSales(p)
                        ? t("pricing.contactSales")
                        : t("pricing.upgradeTo", { plan: planName(t, p.id) })}
              </button>
            </section>
          );
        })}
      </div>

      <div className="mt-14 overflow-x-auto">
        <table className="w-full min-w-[560px] border-collapse text-sm">
          <caption className="mb-3 text-left text-lg font-semibold">{t("pricing.compare")}</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-2 pr-4 text-left font-medium text-fg-muted">
                {t("pricing.benefit")}
              </th>
              {plans.map((p) => (
                <th key={p.id} scope="col" className="px-4 py-2 text-center font-semibold">
                  {planName(t, p.id)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ENTITLEMENT_ROWS.map((r) => (
              <tr key={r.label} className="border-b border-line">
                <th scope="row" className="py-2.5 pr-4 text-left font-normal">
                  {t(r.label)}
                </th>
                {plans.map((p) => (
                  <td key={p.id} className="px-4 py-2.5 text-center">
                    <Cell v={r.value(p.entitlements, t, locale)} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-fg-muted">{t("pricing.footnote")}</p>
      </div>
    </div>
  );
}
