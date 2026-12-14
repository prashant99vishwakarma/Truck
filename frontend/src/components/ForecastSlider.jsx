import React from "react";
import { Pause, Play, Wind, CloudRain, Snowflake } from "lucide-react";
import {
  RISK_BG_COLORS,
  RISK_TEXT_COLORS,
  formatLocalTime,
} from "../utils/riskStyles";

const RISK_LEVELS_BY_SCORE = {
  1: "Low",
  2: "Moderate",
  3: "High",
  4: "Severe",
  5: "No Travel",
};

export default function ForecastSlider({
  heatmap,
  forecastHour,
  onChangeHour,
  isPlaying,
  onTogglePlay,
}) {
  if (!heatmap?.frames?.length) return null;

  const frame = heatmap.frames[forecastHour] || heatmap.frames[0];
  const points = frame.points || [];

  let maxWind = 0;
  let maxRain = 0;
  let maxSnow = 0;
  let maxScore = 1;
  for (const p of points) {
    if (p.wind_mph > maxWind) maxWind = p.wind_mph;
    if (p.rain_in_hr > maxRain) maxRain = p.rain_in_hr;
    if (p.snow_in_hr > maxSnow) maxSnow = p.snow_in_hr;
    if (p.score > maxScore) maxScore = p.score;
  }
  const peakLevel = RISK_LEVELS_BY_SCORE[maxScore] || "Low";

  return (
    <div className="slider-dock">
      <div className="slider-top">
        <div className="slider-title">
          <span>Corridor Forecast Timeline</span>
          <span
            className="mono"
            style={{
              background: "#e0f2fe",
              color: "#0369a1",
              padding: "2px 8px",
              borderRadius: 6,
              fontSize: 12,
            }}
          >
            +{forecastHour}h · {formatLocalTime(frame.timestamp_iso)}
          </span>
        </div>

        <div className="slider-stats mono">
          <span>
            <Wind size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
            Max {maxWind.toFixed(1)} mph
          </span>
          <span>
            <CloudRain size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
            {maxRain.toFixed(2)} in/hr
          </span>
          <span>
            <Snowflake size={12} style={{ verticalAlign: "-2px", marginRight: 3 }} />
            {maxSnow.toFixed(2)} in/hr
          </span>
          <span
            className="risk-pill"
            style={{
              background: RISK_BG_COLORS[peakLevel],
              color: RISK_TEXT_COLORS[peakLevel],
            }}
          >
            Corridor Peak: {peakLevel}
          </span>
        </div>
      </div>

      <div className="slider-controls">
        <button
          type="button"
          className="play-btn"
          onClick={onTogglePlay}
          title={isPlaying ? "Pause forecast playback" : "Play 0–48h forecast"}
          aria-label={isPlaying ? "Pause forecast playback" : "Play 0–48h forecast"}
        >
          {isPlaying ? <Pause size={15} /> : <Play size={15} style={{ marginLeft: 2 }} />}
        </button>

        <input
          type="range"
          min={0}
          max={48}
          step={1}
          value={forecastHour}
          onChange={(e) => onChangeHour(Number(e.target.value))}
          className="forecast-range"
          aria-label="0 to 48 hour forecast slider"
        />
      </div>

      <div className="slider-ticks mono">
        <span>+0h</span>
        <span>+12h</span>
        <span>+24h</span>
        <span>+36h</span>
        <span>+48h</span>
      </div>
    </div>
  );
}
