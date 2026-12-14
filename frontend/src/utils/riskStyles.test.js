import { describe, expect, it } from "vitest";
import {
  formatDurationMinutes,
  heatmapWeightForPoint,
} from "./riskStyles";

describe("riskStyles utilities", () => {
  it("formats duration minutes cleanly", () => {
    expect(formatDurationMinutes(45)).toBe("45m");
    expect(formatDurationMinutes(125)).toBe("2h 05m");
  });

  it("computes bounded heatmap weights across metrics", () => {
    const pt = { score: 5, wind_mph: 60, rain_in_hr: 1.1, snow_in_hr: 3.2 };
    expect(heatmapWeightForPoint(pt, "risk")).toBe(1);
    expect(heatmapWeightForPoint(pt, "wind")).toBe(1);
    expect(heatmapWeightForPoint(pt, "rain")).toBe(1);
    expect(heatmapWeightForPoint(pt, "snow")).toBe(1);

    const calm = { score: 1, wind_mph: 0, rain_in_hr: 0, snow_in_hr: 0 };
    expect(heatmapWeightForPoint(calm, "wind")).toBe(0);
    expect(heatmapWeightForPoint(calm, "risk")).toBeGreaterThan(0);
  });
});
