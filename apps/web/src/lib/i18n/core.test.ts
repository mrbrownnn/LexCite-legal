import { isValidElement, type ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  createTranslator,
  interpolate,
  mergeMessages,
  MissingTranslationError,
  parseAcceptLanguage,
  resolveLocale,
  SEED_MESSAGES,
  tokenSignature,
  formatNumber,
  formatDate,
} from "./core";
import { MESSAGE_KEYS } from "./keys.gen";
import { rich } from "./rich";
import type { MessageKey } from "./keys.gen";

describe("bundled catalog", () => {
  it("has every key in both locales with matching tokens", () => {
    for (const key of MESSAGE_KEYS) {
      expect(SEED_MESSAGES.vi[key], key).toBeTruthy();
      expect(SEED_MESSAGES.en[key], key).toBeTruthy();
      expect(tokenSignature(SEED_MESSAGES.en[key]), key).toEqual(tokenSignature(SEED_MESSAGES.vi[key]));
    }
  });
});

describe("t()", () => {
  it("translates and interpolates params", () => {
    const t = createTranslator("en", SEED_MESSAGES.en, { strict: true });
    expect(t("chat.tooFast", { seconds: 5 })).toBe("You're asking a bit fast. Try again in 5 seconds.");
    const tv = createTranslator("vi", SEED_MESSAGES.vi, { strict: true });
    expect(tv("chat.tooFast", { seconds: 5 })).toBe("Bạn hỏi hơi nhanh. Thử lại sau 5 giây nhé.");
  });

  it("keeps unknown placeholders visible instead of dropping them", () => {
    expect(interpolate("Hello {name} {other}", { name: "An" })).toBe("Hello An {other}");
    expect(interpolate("No params", null)).toBe("No params");
  });

  it("throws on a missing key in strict (dev/test) mode", () => {
    const onMissing = vi.fn();
    const t = createTranslator("en", {}, { strict: true, onMissing });
    expect(() => t("nav.faq")).toThrow(MissingTranslationError);
    expect(onMissing).toHaveBeenCalledWith("nav.faq", "en");
  });

  it("falls back to Vietnamese and reports in production mode", () => {
    const onMissing = vi.fn();
    const t = createTranslator("en", { "nav.faq": "" }, { strict: false, onMissing });
    expect(t("nav.faq")).toBe(SEED_MESSAGES.vi["nav.faq"]);
    expect(onMissing).toHaveBeenCalledWith("nav.faq", "en");
    const bare = createTranslator("en", {}, { strict: false, fallback: {}, onMissing });
    expect(bare("nav.faq" as MessageKey & "nav.faq")).toBe("nav.faq");
  });

  it("merges API messages over the bundle and lists keys the API lacks", () => {
    const { messages, missing } = mergeMessages("en", { "nav.faq": "Questions", "chat.share": "" });
    expect(messages["nav.faq"]).toBe("Questions");
    expect(messages["chat.share"]).toBe(SEED_MESSAGES.en["chat.share"]);
    expect(missing).toContain("chat.share");
    expect(missing).not.toContain("nav.faq");
  });
});

describe("locale resolution", () => {
  it("parses Accept-Language by quality", () => {
    expect(parseAcceptLanguage("en-US,en;q=0.9,vi;q=0.8")).toBe("en");
    expect(parseAcceptLanguage("fr-FR, vi;q=0.5, en;q=0.4")).toBe("vi");
    expect(parseAcceptLanguage("de, fr")).toBeNull();
    expect(parseAcceptLanguage("")).toBeNull();
  });

  it("prefers profile, then cookie, then Accept-Language, then vi", () => {
    expect(resolveLocale({ profile: "en", cookie: "vi", acceptLanguage: "vi" })).toBe("en");
    expect(resolveLocale({ profile: null, cookie: "en", acceptLanguage: "vi" })).toBe("en");
    expect(resolveLocale({ cookie: "xx", acceptLanguage: "en-GB" })).toBe("en");
    expect(resolveLocale({ acceptLanguage: "ja" })).toBe("vi");
    expect(resolveLocale({})).toBe("vi");
  });
});

describe("tokens and formatting", () => {
  it("collects placeholders and markup tags", () => {
    expect(tokenSignature("Go <link>to {plan}</link> {n}")).toEqual(["<link>", "{n}", "{plan}"]);
  });

  it("formats with Intl per locale", () => {
    expect(formatNumber("en", 12345)).toBe("12,345");
    expect(formatNumber("vi", 12345)).toBe("12.345");
    expect(formatDate("en", null)).toBe("—");
  });
});

describe("rich()", () => {
  it("renders known tags through callbacks and leaves unknown tags as text", () => {
    const out = rich("A <b>bold</b> and <x>plain</x>", { b: (c) => `[${c}]` }) as ReactElement<{ children: unknown[] }>;
    expect(isValidElement(out)).toBe(true);
    const parts = (out.props.children as ReactElement<{ children: unknown }>[]).map((p) =>
      typeof p === "string" ? p : (p.props.children as string),
    );
    expect(parts).toEqual(["A ", "[bold]", " and ", "plain"]);
  });
});
