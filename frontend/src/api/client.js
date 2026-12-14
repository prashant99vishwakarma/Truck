/** API client for Django weather-aware truck routing endpoints. */

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export async function searchLocations(query, signal) {
  const trimmed = (query || "").trim();
  if (trimmed.length < 2) return [];
  const res = await fetch(
    `${API_BASE}/geocode/?q=${encodeURIComponent(trimmed)}`,
    { signal }
  );
  if (!res.ok) return [];
  const data = await res.json();
  return data.results || [];
}

export async function planTruckRoutes({
  origin,
  destination,
  departureTimeIso,
  loadWeightLb,
  intervalMiles,
}) {
  const res = await fetch(`${API_BASE}/routes/plan/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      origin,
      destination,
      departure_time: departureTimeIso,
      load_weight_lb: Number(loadWeightLb),
      interval_miles: Number(intervalMiles),
    }),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed with status ${res.status}`);
  }
  return data;
}
