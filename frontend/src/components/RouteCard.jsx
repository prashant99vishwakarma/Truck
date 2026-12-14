import React from "react";
import { AlertTriangle, CheckCircle2, Clock, Route as RouteIcon } from "lucide-react";
import {
  RISK_BG_COLORS,
  RISK_TEXT_COLORS,
  formatDurationMinutes,
} from "../utils/riskStyles";

export default function RouteCard({ route, isSelected, onSelect }) {
  const s = route.summary;
  const arrivalCp = route.checkpoints?.[route.checkpoints.length - 1];

  const exposureBadges = [
    { key: "No Travel", miles: s.no_travel_miles },
    { key: "Severe", miles: s.severe_miles },
    { key: "High", miles: s.high_miles },
    { key: "Moderate", miles: s.moderate_miles },
    { key: "Low", miles: s.low_miles },
  ].filter((b) => b.miles > 0 || b.key === "Severe" || b.key === "High");

  return (
    <div
      className={`route-card ${isSelected ? "selected" : ""}`}
      onClick={() => onSelect(route.id)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(route.id);
        }
      }}
    >
      <div className="route-card-top">
        <div>
          <div className="route-title-row">
            <span
              className="route-swatch"
              style={{ backgroundColor: route.base_color }}
            />
            <span className="route-name">
              #{route.rank} · {route.name}
            </span>
            {route.is_recommended && !s.has_no_travel && (
              <span className="badge-rec">
                <CheckCircle2
                  size={10}
                  style={{ verticalAlign: "-1px", marginRight: 3 }}
                />
                Recommended
              </span>
            )}
            {s.has_no_travel && (
              <span className="badge-warn">
                <AlertTriangle
                  size={10}
                  style={{ verticalAlign: "-1px", marginRight: 3 }}
                />
                No Travel ({s.no_travel_miles} mi)
              </span>
            )}
          </div>
          {route.highway_summary && (
            <div className="route-highway">{route.highway_summary}</div>
          )}
        </div>
        <span
          className="risk-pill mono"
          style={{
            background: RISK_BG_COLORS[s.max_risk_level],
            color: RISK_TEXT_COLORS[s.max_risk_level],
          }}
          title="Highest weather risk encountered on this route"
        >
          Peak: {s.max_risk_level}
        </span>
      </div>

      <div className="route-kpis">
        <span className="kpi-main mono">
          <RouteIcon
            size={12}
            style={{ verticalAlign: "-2px", marginRight: 4, color: "#64748b" }}
          />
          {s.total_distance_miles.toLocaleString()} mi
        </span>
        <span className="kpi-main mono">
          <Clock
            size={12}
            style={{ verticalAlign: "-2px", marginRight: 4, color: "#64748b" }}
          />
          {formatDurationMinutes(s.duration_minutes)}
        </span>
        <span className="field-hint mono">
          Avg Risk: <strong>{s.average_risk_score.toFixed(2)}</strong>
        </span>
      </div>

      <div className="risk-pills">
        {exposureBadges.map((b) => (
          <span
            key={b.key}
            className="risk-pill mono"
            style={{
              background: RISK_BG_COLORS[b.key],
              color: RISK_TEXT_COLORS[b.key],
            }}
          >
            {b.key}: {b.miles} mi
          </span>
        ))}
        {s.load_rule_triggers > 0 && (
          <span className="cp-load-tag mono">
            {s.load_rule_triggers} load escalation{s.load_rule_triggers > 1 ? "s" : ""}
          </span>
        )}
      </div>

      <div className="route-reason">
        {route.recommendation_reason}
        {arrivalCp && (
          <span className="field-hint" style={{ marginLeft: 6 }}>
            · Dest ETA {new Date(arrivalCp.eta_iso).toLocaleString(undefined, {
              month: "short",
              day: "numeric",
              hour: "numeric",
              minute: "2-digit",
            })}
          </span>
        )}
      </div>
    </div>
  );
}
