"use client";

import { buyerErrors, type Buyer, type BuyerField } from "@/lib/billing";
import type { PlainKey } from "@/lib/i18n/core";
import { useT } from "@/lib/i18n/I18nProvider";

const LABELS: Record<keyof Omit<Buyer, "type">, PlainKey> = {
  name: "buyer.name",
  company_name: "buyer.companyName",
  tax_code: "buyer.taxCode",
  address: "buyer.address",
  email: "buyer.email",
};

/** Thông tin xuất hóa đơn điện tử: doanh nghiệp (bắt buộc MST hợp lệ) hoặc cá nhân (tùy chọn). */
export function BuyerForm({
  value,
  onChange,
  showErrors,
  idPrefix = "buyer",
}: {
  value: Buyer;
  onChange: (b: Buyer) => void;
  showErrors: boolean;
  idPrefix?: string;
}) {
  const t = useT();
  const errors = showErrors ? buyerErrors(value) : {};
  const fields: (keyof Omit<Buyer, "type">)[] =
    value.type === "company" ? ["company_name", "tax_code", "address", "email", "name"] : ["name", "email", "tax_code", "address"];

  function errText(f: BuyerField): string | null {
    const e = errors[f];
    if (!e) return null;
    if (f === "tax_code" && e === "invalid") return t("buyer.taxCodeInvalid");
    if (f === "email" && e === "invalid") return t("buyer.emailInvalid");
    return t("buyer.required");
  }

  return (
    <div className="space-y-3">
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="sr-only">{t("buyer.type")}</legend>
        {(["personal", "company"] as const).map((ty) => (
          <label key={ty} className="flex items-center gap-2">
            <input
              type="radio"
              name={`${idPrefix}-type`}
              checked={value.type === ty}
              onChange={() => onChange({ ...value, type: ty })}
            />
            {ty === "company" ? t("buyer.typeCompany") : t("buyer.typePersonal")}
          </label>
        ))}
      </fieldset>
      {value.type === "personal" && <p className="text-xs text-fg-muted">{t("buyer.personalHint")}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {fields.map((f) => {
          const err = f === "name" ? null : errText(f);
          const required = value.type === "company" && f !== "name";
          const id = `${idPrefix}-${f}`;
          return (
            <div key={f} className={f === "address" || f === "company_name" ? "sm:col-span-2" : ""}>
              <label htmlFor={id} className="mb-1 block text-sm font-medium">
                {t(LABELS[f])}
                {required && <span className="text-red-600"> *</span>}
              </label>
              <input
                id={id}
                className="input w-full"
                value={value[f]}
                inputMode={f === "tax_code" ? "numeric" : undefined}
                type={f === "email" ? "email" : "text"}
                autoComplete={f === "email" ? "email" : f === "address" ? "street-address" : f === "company_name" ? "organization" : "off"}
                aria-invalid={err ? true : undefined}
                aria-describedby={err ? `${id}-err` : undefined}
                onChange={(e) => onChange({ ...value, [f]: e.target.value })}
              />
              {err && (
                <p id={`${id}-err`} className="mt-1 text-xs text-red-600">
                  {err}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
