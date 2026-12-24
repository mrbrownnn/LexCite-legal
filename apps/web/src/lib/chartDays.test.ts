import { describe, expect, it } from "vitest";
import { fillDays, tickIndexes, todayVN } from "./chartDays";

describe("fillDays", () => {
  it("fills every day of the period with zeros", () => {
    const out = fillDays([{ x: "2026-12-20", y: 3 }], 7, "2026-12-22");
    expect(out.map((d) => d.x)).toEqual([
      "2026-12-16",
      "2026-12-17",
      "2026-12-18",
      "2026-12-19",
      "2026-12-20",
      "2026-12-21",
      "2026-12-22",
    ]);
    expect(out.map((d) => d.y)).toEqual([0, 0, 0, 0, 3, 0, 0]);
  });

  it("sums several rows for the same day (cost per model)", () => {
    const out = fillDays(
      [
        { x: "2026-12-22", y: 0.1 },
        { x: "2026-12-22", y: 0.2 },
      ],
      1,
      "2026-12-22",
    );
    expect(out).toEqual([{ x: "2026-12-22", y: 0.30000000000000004 }]);
  });

  it("crosses month and year boundaries", () => {
    expect(fillDays([], 3, "2027-01-01").map((d) => d.x)).toEqual(["2026-12-30", "2026-12-31", "2027-01-01"]);
  });

  it("ends today (Vietnam time) by default", () => {
    const out = fillDays([], 30);
    expect(out).toHaveLength(30);
    expect(out.at(-1)?.x).toBe(todayVN());
  });

  it("todayVN uses the Vietnam time zone", () => {
    expect(todayVN(new Date("2026-12-22T18:30:00Z"))).toBe("2026-12-23");
  });
});

describe("tickIndexes", () => {
  it("labels every day for short periods", () => {
    expect(tickIndexes(7, 7)).toEqual([0, 1, 2, 3, 4, 5, 6]);
  });

  it("keeps first and last and spaces the rest", () => {
    const t = tickIndexes(30, 6);
    expect(t[0]).toBe(0);
    expect(t.at(-1)).toBe(29);
    expect(t.length).toBeLessThanOrEqual(6);
    const gaps = t.slice(1).map((v, i) => v - t[i]);
    expect(Math.max(...gaps) - Math.min(...gaps)).toBeLessThanOrEqual(1);
  });
});
