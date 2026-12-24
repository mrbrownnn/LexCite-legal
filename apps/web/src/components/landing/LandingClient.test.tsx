import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "@/lib/i18n/I18nProvider";
import { SEED_MESSAGES, type Locale } from "@/lib/i18n/core";
import { HERO_EXAMPLES } from "@/lib/landing";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("@/components/auth/AuthProvider", () => ({ useAuth: () => ({ status: "anonymous" }) }));

const { HeroAsk, SampleQuestion, askTarget } = await import("./LandingClient");

function render(locale: Locale, node: React.ReactNode) {
  return renderToStaticMarkup(
    <I18nProvider locale={locale} messages={SEED_MESSAGES[locale]}>
      {node}
    </I18nProvider>,
  );
}

describe("HeroAsk", () => {
  it("ô hỏi có nhãn, nút gửi và ba câu hỏi mẫu (tiếng Việt)", () => {
    const html = render("vi", <HeroAsk />);
    expect(html).toContain(SEED_MESSAGES.vi["landing.ask.label"]);
    expect(html).toMatch(/<label[^>]*for="[^"]+"/);
    expect(html).toContain(`maxLength="2000"`);
    expect(html).toContain(SEED_MESSAGES.vi["landing.ask.submit"]);
    expect(HERO_EXAMPLES).toHaveLength(3);
    for (const ex of HERO_EXAMPLES) expect(html).toContain(SEED_MESSAGES.vi[ex.q]);
  });

  it("hiện bản tiếng Anh khi giao diện là English", () => {
    const html = render("en", <HeroAsk />);
    expect(html).toContain(SEED_MESSAGES.en["landing.ask.placeholder"]);
    expect(html).not.toContain(SEED_MESSAGES.vi["landing.ask.placeholder"]);
  });

  it("câu hỏi mẫu là nút bấm được", () => {
    const html = render("vi", <SampleQuestion text="Thử việc tối đa bao lâu?" persona="hr" />);
    expect(html).toMatch(/^<button type="button"/);
    expect(html).toContain("Thử việc tối đa bao lâu?");
  });

  it("khách sang /try, đã đăng nhập sang /chat", () => {
    expect(askTarget(false)).toBe("/try");
    expect(askTarget(true)).toBe("/chat");
  });
});
