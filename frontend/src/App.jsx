import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowUpDown,
  BookOpen,
  Loader2,
  Navigation,
  Scale,
  Truck,
} from "lucide-react";
import { planTruckRoutes } from "./api/client";
import ForecastSlider from "./components/ForecastSlider";
import LocationInput from "./components/LocationInput";
import RiskRulesModal from "./components/RiskRulesModal";
import RouteCard from "./components/RouteCard";
import RouteMap from "./components/RouteMap";
import {
  PRESET_CORRIDORS,
  RISK_BG_COLORS,
  RISK_TEXT_COLORS,
  formatDefaultDepartureInput,
  formatLocalTime,
} from "./utils/riskStyles";

export default function App() {
  const [originText, setOriginText] = useState("Chicago, IL");
  const [destinationText, setDestinationText] = useState("Denver, CO");
  const [originPlace, setOriginPlace] = useState(null);
  const [destinationPlace, setDestinationPlace] = useState(null);
  const [departureInput, setDepartureInput] = useState(
    formatDefaultDepartureInput
  );
  const [loadWeight, setLoadWeight] = useState(35000);
  const [intervalMiles, setIntervalMiles] = useState(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [plan, setPlan] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [focusedCheckpoint, setFocusedCheckpoint] = useState(null);

  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [heatmapMetric, setHeatmapMetric] = useState("risk");
  const [forecastHour, setForecastHour] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [rulesOpen, setRulesOpen] = useState(false);

  const selectedRoute = useMemo(() => {
    if (!plan?.routes?.length) return null;
    return (
      plan.routes.find((r) => r.id === selectedRouteId) || plan.routes[0]
    );
  }, [plan, selectedRouteId]);

  useEffect(() => {
    if (!isPlaying || !plan?.heatmap?.frames?.length) return;
    const id = setInterval(() => {
      setForecastHour((prev) => (prev >= 48 ? 0 : prev + 1));
    }, 320);
    return () => clearInterval(id);
  }, [isPlaying, plan]);

  async function runRouteAnalysis(overrides = {}) {
    const oVal = overrides.originPlace ?? originPlace ?? (overrides.originText ?? originText);
    const dVal =
      overrides.destinationPlace ??
      destinationPlace ??
      (overrides.destinationText ?? destinationText);
    const depVal = overrides.departureInput ?? departureInput;
    const weightVal = overrides.loadWeight ?? loadWeight;
    const intVal = overrides.intervalMiles ?? intervalMiles;

    if (!String(overrides.originText ?? originText).trim() || !String(overrides.destinationText ?? destinationText).trim()) {
      setError("Please enter both origin and destination.");
      return;
    }

    const depDate = new Date(depVal);
    if (Number.isNaN(depDate.getTime())) {
      setError("Please enter a valid departure date and time.");
      return;
    }

    setLoading(true);
    setError("");
    setIsPlaying(false);
    setFocusedCheckpoint(null);

    try {
      const data = await planTruckRoutes({
        origin: oVal,
        destination: dVal,
        departureTimeIso: depDate.toISOString(),
        loadWeightLb: Number(weightVal),
        intervalMiles: intVal,
      });
      setPlan(data);
      setSelectedRouteId(data.recommended_route_id || data.routes?.[0]?.id);
      setForecastHour(0);
    } catch (err) {
      setError(err.message || "Failed to analyze routes.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    runRouteAnalysis();
  }

  function handlePreset(preset) {
    setOriginText(preset.origin);
    setDestinationText(preset.destination);
    setOriginPlace(null);
    setDestinationPlace(null);
    runRouteAnalysis({
      originPlace: null,
      destinationPlace: null,
      originText: preset.origin,
      destinationText: preset.destination,
    });
  }

  function handleSwap() {
    setOriginText(destinationText);
    setDestinationText(originText);
    setOriginPlace(destinationPlace);
    setDestinationPlace(originPlace);
  }

  const numericLoad = Number(loadWeight) || 0;
  const loadRuleNotice =
    numericLoad > 40000
      ? "Heavy Load (>40,000 lb): 35–44 mph wind escalates to Severe; 45–54 mph escalates to No Travel."
      : numericLoad > 30000
      ? "Mid-Heavy Load (>30,000 lb): 45–54 mph wind escalates to No Travel."
      : null;

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand">
          <span className="brand-dots" aria-hidden="true">
            <span className="brand-dot" style={{ background: "#ef4444" }} />
            <span className="brand-dot" style={{ background: "#94a3b8" }} />
            <span className="brand-dot" style={{ background: "#e2e8f0" }} />
          </span>
          <span className="brand-title">spotter</span>
          <span className="brand-sub">Weather-Aware Truck Routing</span>
        </div>

        <div className="top-actions">
          <button
            type="button"
            className="btn-ghost-light"
            onClick={() => setRulesOpen(true)}
          >
            <BookOpen size={14} />
            Risk &amp; Load Rules
          </button>
        </div>
      </header>

      <main className="workspace">
        <aside className="sidebar">
          <form className="sidebar-section" onSubmit={handleSubmit}>
            <div className="section-header">
              <span className="section-title">Trip Parameters</span>
              <button
                type="button"
                onClick={handleSwap}
                className="preset-chip"
                title="Swap origin and destination"
              >
                <ArrowUpDown size={11} style={{ verticalAlign: "-1px", marginRight: 4 }} />
                Swap
              </button>
            </div>

            <div className="presets-row">
              {PRESET_CORRIDORS.map((preset) => (
                <button
                  type="button"
                  key={preset.label}
                  className="preset-chip"
                  onClick={() => handlePreset(preset)}
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <div className="form-grid">
              <LocationInput
                id="origin-input"
                label="Origin"
                placeholder="e.g., Chicago, IL"
                value={originText}
                onChange={setOriginText}
                onSelectPlace={setOriginPlace}
              />

              <LocationInput
                id="destination-input"
                label="Destination"
                placeholder="e.g., Denver, CO"
                value={destinationText}
                onChange={setDestinationText}
                onSelectPlace={setDestinationPlace}
              />

              <div className="two-col">
                <div className="field-group">
                  <label className="field-label" htmlFor="departure-input">
                    <span>Departure</span>
                  </label>
                  <input
                    id="departure-input"
                    type="datetime-local"
                    className="text-input"
                    value={departureInput}
                    onChange={(e) => setDepartureInput(e.target.value)}
                  />
                </div>

                <div className="field-group">
                  <label className="field-label" htmlFor="load-input">
                    <span>Load Weight (lb)</span>
                  </label>
                  <input
                    id="load-input"
                    type="number"
                    min={0}
                    max={120000}
                    step={500}
                    className="text-input mono"
                    value={loadWeight}
                    onChange={(e) => setLoadWeight(e.target.value)}
                  />
                </div>
              </div>

              <div className="load-chips">
                {[
                  { label: "15k lb Light", val: 15000 },
                  { label: "35k lb (>30k)", val: 35000 },
                  { label: "45k lb (>40k)", val: 45000 },
                ].map((chip) => (
                  <button
                    type="button"
                    key={chip.val}
                    className={`load-chip ${
                      Number(loadWeight) === chip.val ? "active" : ""
                    }`}
                    onClick={() => setLoadWeight(chip.val)}
                  >
                    {chip.label}
                  </button>
                ))}
              </div>

              {loadRuleNotice && (
                <div className="load-rule-banner">
                  <Scale size={14} style={{ flexShrink: 0 }} />
                  <span>{loadRuleNotice}</span>
                </div>
              )}

              <div className="field-group">
                <span className="field-label">
                  <span>Weather Checkpoint Interval</span>
                  <span className="field-hint">Sampled at ETA</span>
                </span>
                <div className="segmented" role="group" aria-label="Sampling interval">
                  {[10, 25, 50].map((val) => (
                    <button
                      type="button"
                      key={val}
                      className={`seg-btn ${intervalMiles === val ? "active" : ""}`}
                      onClick={() => setIntervalMiles(val)}
                    >
                      Every {val} mi
                    </button>
                  ))}
                </div>
              </div>

              <button type="submit" className="btn-primary" disabled={loading}>
                {loading ? (
                  <>
                    <Loader2 size={16} className="spin" />
                    Fetching 3 Routes &amp; Weather...
                  </>
                ) : (
                  <>
                    <Navigation size={15} />
                    Analyze 3 Route Options
                  </>
                )}
              </button>
            </div>

            {error && (
              <div className="error-banner" role="alert">
                <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
                <span>{error}</span>
              </div>
            )}
          </form>

          {plan && (
            <>
              <section className="sidebar-section">
                <div className="section-header">
                  <span className="section-title">
                    Route Options ({plan.routes.length})
                  </span>
                  <span className="field-hint mono">
                    {Number(plan.load_weight_lb).toLocaleString()} lb ·{" "}
                    {plan.interval_miles} mi step
                  </span>
                </div>

                <div className="routes-list">
                  {plan.routes.map((route) => (
                    <RouteCard
                      key={route.id}
                      route={route}
                      isSelected={selectedRoute?.id === route.id}
                      onSelect={(id) => {
                        setSelectedRouteId(id);
                        setFocusedCheckpoint(null);
                      }}
                    />
                  ))}
                </div>
              </section>

              {selectedRoute && (
                <section className="sidebar-section" style={{ borderBottom: "none" }}>
                  <div className="section-header">
                    <span className="section-title">
                      <Truck
                        size={12}
                        style={{ verticalAlign: "-2px", marginRight: 5 }}
                      />
                      {selectedRoute.name} Checkpoints (
                      {selectedRoute.checkpoints.length})
                    </span>
                    <span className="field-hint">Click to inspect</span>
                  </div>

                  <div className="checkpoints-list">
                    {selectedRoute.checkpoints.map((cp) => {
                      const isActive =
                        focusedCheckpoint?.checkpoint?.index === cp.index &&
                        focusedCheckpoint?.routeName === selectedRoute.name;
                      return (
                        <div
                          key={cp.index}
                          className={`cp-row ${isActive ? "active" : ""}`}
                          onClick={() =>
                            setFocusedCheckpoint({
                              routeName: selectedRoute.name,
                              checkpoint: cp,
                            })
                          }
                          role="button"
                          tabIndex={0}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setFocusedCheckpoint({
                                routeName: selectedRoute.name,
                                checkpoint: cp,
                              });
                            }
                          }}
                        >
                          <div>
                            <div className="cp-mile mono">
                              {cp.is_origin
                                ? "Start"
                                : cp.is_destination
                                ? "Dest"
                                : `${cp.mile_marker} mi`}
                            </div>
                            <div className="cp-eta mono">+{cp.elapsed_hours}h</div>
                          </div>

                          <div>
                            <div className="cp-eta">
                              ETA {formatLocalTime(cp.eta_iso)}
                            </div>
                            <div className="cp-metrics mono">
                              <span>W {cp.weather.wind_mph}mph</span>
                              <span>R {cp.weather.rain_in_hr}&quot;</span>
                              <span>S {cp.weather.snow_in_hr}&quot;</span>
                              <span>{cp.weather.temp_f}°F</span>
                            </div>
                            {cp.risk.load_rule_applied && (
                              <div style={{ marginTop: 3 }}>
                                <span className="cp-load-tag">
                                  {cp.risk.load_rule_applied}
                                </span>
                              </div>
                            )}
                          </div>

                          <span
                            className="risk-pill mono"
                            style={{
                              background: RISK_BG_COLORS[cp.risk.level],
                              color: RISK_TEXT_COLORS[cp.risk.level],
                            }}
                          >
                            {cp.risk.level}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}
            </>
          )}
        </aside>

        <div style={{ position: "relative", minWidth: 0, minHeight: 0, display: "flex" }}>
          <div style={{ flex: 1, position: "relative", display: "flex" }}>
            <RouteMap
              plan={plan}
              selectedRouteId={selectedRoute?.id}
              onSelectRoute={setSelectedRouteId}
              heatmapVisible={heatmapVisible}
              onToggleHeatmap={() => setHeatmapVisible((v) => !v)}
              heatmapMetric={heatmapMetric}
              onChangeHeatmapMetric={setHeatmapMetric}
              forecastHour={forecastHour}
              focusedCheckpoint={focusedCheckpoint}
            />
            {plan && (
              <ForecastSlider
                heatmap={plan.heatmap}
                forecastHour={forecastHour}
                onChangeHour={(h) => {
                  setIsPlaying(false);
                  setForecastHour(h);
                }}
                isPlaying={isPlaying}
                onTogglePlay={() => setIsPlaying((p) => !p)}
              />
            )}
          </div>
        </div>
      </main>

      <RiskRulesModal open={rulesOpen} onClose={() => setRulesOpen(false)} />
    </div>
  );
}
