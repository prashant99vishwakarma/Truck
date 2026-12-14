/** Risk colors, formatting helpers, and Spotter threshold constants. */

export const RISK_COLORS = {
  Low: "#10b981",
  Moderate: "#eab308",
  High: "#f97316",
  Severe: "#ef4444",
  "No Travel": "#9333ea",
};

export const RISK_BG_COLORS = {
  Low: "rgba(16, 185, 129, 0.14)",
  Moderate: "rgba(234, 179, 8, 0.16)",
  High: "rgba(249, 115, 22, 0.16)",
  Severe: "rgba(239, 68, 68, 0.16)",
  "No Travel": "rgba(147, 51, 234, 0.16)",
};

export const RISK_TEXT_COLORS = {
  Low: "#047857",
  Moderate: "#a16207",
  High: "#c2410c",
  Severe: "#b91c1c",
  "No Travel": "#6b21a8",
};

export const PRESET_CORRIDORS = [
  {
    label: "Chicago → Denver",
    origin: "Chicago, IL",
    destination: "Denver, CO",
  },
  {
    label: "Seattle → Salt Lake City",
    origin: "Seattle, WA",
    destination: "Salt Lake City, UT",
  },
  {
    label: "Dallas → Atlanta",
    origin: "Dallas, TX",
    destination: "Atlanta, GA",
  },
];

export function formatDurationMinutes(minutes) {
  const total = Math.round(Number(minutes) || 0);
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m}m`;
  return `${h}h ${String(m).padStart(2, "0")}m`;
}

export function formatLocalTime(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatDefaultDepartureInput() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

export function heatmapWeightForPoint(point, metric) {
  if (!point) return 0;
  switch (metric) {
    case "wind":
      return Math.min(1, Math.max(0, (point.wind_mph || 0) / 60));
    case "rain":
      return Math.min(1, Math.max(0, (point.rain_in_hr || 0) / 1.1));
    case "snow":
      return Math.min(1, Math.max(0, (point.snow_in_hr || 0) / 3.2));
    case "risk":
    default:
      // Map score 1..5 -> 0.18..1.0 so even mild corridors show subtle baseline and high risk glows
      return Math.min(1, Math.max(0.15, ((point.score || 1) - 0.5) / 4.5));
  }
}
