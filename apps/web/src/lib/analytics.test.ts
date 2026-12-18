import { afterEach, describe, expect, it, vi } from "vitest";
import { buildEvent, track, trackingAllowed } from "./analytics";

describe("analytics", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("tôn trọng Do Not Track và Global Privacy Control", () => {
    expect(trackingAllowed({})).toBe(true);
    expect(trackingAllowed({ doNotTrack: "1" })).toBe(false);
    expect(trackingAllowed({ globalPrivacyControl: true })).toBe(false);
    expect(trackingAllowed({}, { doNotTrack: "1" })).toBe(false);
    expect(trackingAllowed(undefined)).toBe(false);
  });

  it("payload chỉ có đường dẫn, ngôn ngữ hợp lệ và tối đa 8 thuộc tính ngắn", () => {
    const props: Record<string, string> = { "Bad-Key": "x", long: "y".repeat(100) };
    for (let i = 0; i < 10; i++) props[`k${i}`] = "v";
    const e = buildEvent("cta_click", props, { pathname: "/" }, "fr");
    expect(e.name).toBe("cta_click");
    expect(e.path).toBe("/");
    expect(e.locale).toBe("");
    expect(Object.keys(e.props)).toHaveLength(8);
    expect(e.props["Bad-Key"]).toBeUndefined();
    expect(e.props.long).toHaveLength(64);
    expect(buildEvent("landing_view", {}, { pathname: "/en" }, "en")).toMatchObject({ path: "/en", locale: "en" });
  });

  it("gửi bằng fetch keepalive, không kèm cookie; DNT thì không gửi", () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("window", { navigator: {}, location: { pathname: "/" } });
    vi.stubGlobal("document", { documentElement: { lang: "vi" } });
    track("guest_question", { source: "hero_input" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/events");
    expect(init).toMatchObject({ method: "POST", keepalive: true, credentials: "omit" });
    expect(JSON.parse(init.body as string)).toEqual({
      name: "guest_question",
      path: "/",
      locale: "vi",
      props: { source: "hero_input" },
    });

    vi.stubGlobal("window", { navigator: { doNotTrack: "1" }, location: { pathname: "/" } });
    track("landing_view");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
