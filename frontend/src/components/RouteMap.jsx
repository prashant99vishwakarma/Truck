import React, { useEffect, useMemo, useRef } from "react";
import maplibregl from "maplibre-gl";
import { Layers } from "lucide-react";
import {
  RISK_COLORS,
  formatLocalTime,
  heatmapWeightForPoint,
} from "../utils/riskStyles";

const EMPTY_FC = { type: "FeatureCollection", features: [] };

// OpenFreeMap Positron vector style: completely free, no API key or Referer restrictions on hosted domains.
const PRIMARY_MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";

const FALLBACK_RASTER_STYLE = {
  version: 8,
  sources: {
    "osm-raster": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    {
      id: "osm-raster-layer",
      type: "raster",
      source: "osm-raster",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

function buildCheckpointPopupHtml(props) {
  const loadBadge = props.loadRuleApplied
    ? `<div style="margin-top:6px;padding:3px 6px;border-radius:4px;background:#ffedd5;color:#9a3412;font-size:11px;font-weight:600;">Load Rule: ${props.loadRuleApplied}</div>`
    : "";

  return `
    <div style="min-width:215px;font-size:12px;line-height:1.45;color:#0f172a;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
        <strong>${props.routeName} · Mile ${props.mileMarker}</strong>
        <span style="padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;background:${props.color}22;color:${props.color};">${props.riskLevel}</span>
      </div>
      <div style="color:#475569;font-size:11px;margin-bottom:6px;">
        ETA: <strong>${props.etaFormatted}</strong> (+${props.elapsedHours}h)
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;font-family:'JetBrains Mono',monospace;font-size:11px;background:#f8fafc;padding:6px;border-radius:6px;">
        <div>Wind: <strong>${props.windMph} mph</strong></div>
        <div>Gusts: <strong>${props.gustsMph} mph</strong></div>
        <div>Rain: <strong>${props.rainInHr} in/hr</strong></div>
        <div>Snow: <strong>${props.snowInHr} in/hr</strong></div>
        <div>Temp: <strong>${props.tempF}°F</strong></div>
        <div>Driver: <strong>${props.dominantFactor}</strong></div>
      </div>
      ${loadBadge}
    </div>
  `;
}

export default function RouteMap({
  plan,
  selectedRouteId,
  onSelectRoute,
  heatmapVisible,
  onToggleHeatmap,
  heatmapMetric,
  onChangeHeatmapMetric,
  forecastHour,
  focusedCheckpoint,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const mapReadyRef = useRef(false);
  const popupRef = useRef(null);
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  // Precompute all 49 heatmap GeoJSON frames once per plan/metric for 60fps scrubbing
  const heatmapFramesGeoJson = useMemo(() => {
    const frames = plan?.heatmap?.frames || [];
    return frames.map((frame) => ({
      type: "FeatureCollection",
      features: (frame.points || []).map((pt) => ({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [pt.lon, pt.lat],
        },
        properties: {
          weight: heatmapWeightForPoint(pt, heatmapMetric),
          score: pt.score,
          wind: pt.wind_mph,
          rain: pt.rain_in_hr,
          snow: pt.snow_in_hr,
        },
      })),
    }));
  }, [plan, heatmapMetric]);

  const routesGeoJson = useMemo(() => {
    if (!plan?.routes?.length) return EMPTY_FC;
    // Put unselected routes first so selected route renders cleanly on top
    const ordered = [...plan.routes].sort((a, b) => {
      if (a.id === selectedRouteId) return 1;
      if (b.id === selectedRouteId) return -1;
      return b.rank - a.rank;
    });
    return {
      type: "FeatureCollection",
      features: ordered.map((r) => ({
        type: "Feature",
        geometry: {
          type: "LineString",
          coordinates: r.coordinates,
        },
        properties: {
          id: r.id,
          name: r.name,
          color: r.base_color,
          isSelected: r.id === selectedRouteId,
        },
      })),
    };
  }, [plan, selectedRouteId]);

  const checkpointsGeoJson = useMemo(() => {
    if (!plan?.routes?.length) return EMPTY_FC;
    const features = [];
    // Render unselected route checkpoints underneath selected route checkpoints
    const ordered = [...plan.routes].sort((a, b) =>
      a.id === selectedRouteId ? 1 : b.id === selectedRouteId ? -1 : 0
    );
    for (const r of ordered) {
      const isSelectedRoute = r.id === selectedRouteId;
      for (const cp of r.checkpoints || []) {
        features.push({
          type: "Feature",
          geometry: {
            type: "Point",
            coordinates: [cp.lon, cp.lat],
          },
          properties: {
            routeId: r.id,
            routeName: r.name,
            isSelectedRoute,
            mileMarker: cp.mile_marker,
            etaFormatted: formatLocalTime(cp.eta_iso),
            elapsedHours: cp.elapsed_hours,
            riskLevel: cp.risk.level,
            color: RISK_COLORS[cp.risk.level] || "#10b981",
            windMph: cp.weather.wind_mph,
            gustsMph: cp.weather.gusts_mph,
            rainInHr: cp.weather.rain_in_hr,
            snowInHr: cp.weather.snow_in_hr,
            tempF: cp.weather.temp_f,
            dominantFactor: cp.risk.dominant_factor,
            loadRuleApplied: cp.risk.load_rule_applied || "",
            loadEscalated: Boolean(cp.risk.load_rule_applied),
          },
        });
      }
    }
    return { type: "FeatureCollection", features };
  }, [plan, selectedRouteId]);

  const endpointsGeoJson = useMemo(() => {
    if (!plan?.origin || !plan?.destination) return EMPTY_FC;
    return {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: {
            type: "Point",
            coordinates: [plan.origin.lon, plan.origin.lat],
          },
          properties: { title: "Origin", label: plan.origin.label, color: "#0a2a36" },
        },
        {
          type: "Feature",
          geometry: {
            type: "Point",
            coordinates: [plan.destination.lon, plan.destination.lat],
          },
          properties: {
            title: "Destination",
            label: plan.destination.label,
            color: "#0284c7",
          },
        },
      ],
    };
  }, [plan]);

  // Initialize MapLibre once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: PRIMARY_MAP_STYLE,
      center: [-96.5, 38.8],
      zoom: 3.8,
      attributionControl: true,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    let usedFallback = false;
    map.on("error", () => {
      if (!usedFallback && !mapReadyRef.current) {
        usedFallback = true;
        map.setStyle(FALLBACK_RASTER_STYLE);
      }
    });

    const popup = new maplibregl.Popup({
      closeButton: true,
      closeOnClick: false,
      offset: 12,
    });
    popupRef.current = popup;

    map.on("load", () => {
      map.addSource("corridor-heatmap", { type: "geojson", data: EMPTY_FC });
      map.addLayer({
        id: "corridor-heatmap-layer",
        type: "heatmap",
        source: "corridor-heatmap",
        paint: {
          "heatmap-weight": ["get", "weight"],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.9, 8, 1.7],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 22, 6, 40, 9, 64],
          "heatmap-opacity": 0.68,
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0.0,
            "rgba(16, 185, 129, 0)",
            0.18,
            "rgba(16, 185, 129, 0.48)",
            0.42,
            "rgba(234, 179, 8, 0.72)",
            0.65,
            "rgba(249, 115, 22, 0.85)",
            0.84,
            "rgba(239, 68, 68, 0.92)",
            1.0,
            "rgba(147, 51, 234, 0.96)",
          ],
        },
      });

      map.addSource("routes-source", { type: "geojson", data: EMPTY_FC });
      map.addLayer({
        id: "routes-casing",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": ["case", ["get", "isSelected"], 9, 5.5],
          "line-opacity": ["case", ["get", "isSelected"], 0.95, 0.65],
        },
      });
      map.addLayer({
        id: "routes-line",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["case", ["get", "isSelected"], 5.2, 3.2],
          "line-opacity": ["case", ["get", "isSelected"], 0.96, 0.55],
        },
      });

      map.addSource("checkpoints-source", { type: "geojson", data: EMPTY_FC });
      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-color": ["get", "color"],
          "circle-radius": ["case", ["get", "isSelectedRoute"], 6.2, 3.8],
          "circle-stroke-width": ["case", ["get", "loadEscalated"], 2.5, 1.5],
          "circle-stroke-color": [
            "case",
            ["get", "loadEscalated"],
            "#7c2d12",
            "#ffffff",
          ],
          "circle-opacity": ["case", ["get", "isSelectedRoute"], 0.96, 0.52],
        },
      });

      map.addSource("endpoints-source", { type: "geojson", data: EMPTY_FC });
      map.addLayer({
        id: "endpoints-circle",
        type: "circle",
        source: "endpoints-source",
        paint: {
          "circle-color": ["get", "color"],
          "circle-radius": 8,
          "circle-stroke-width": 2.5,
          "circle-stroke-color": "#ffffff",
        },
      });

      map.on("click", "routes-line", (e) => {
        const feature = e.features?.[0];
        if (feature?.properties?.id) {
          onSelectRouteRef.current?.(feature.properties.id);
        }
      });

      map.on("mouseenter", "routes-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-line", () => {
        map.getCanvas().style.cursor = "";
      });

      map.on("click", "checkpoints-circle", (e) => {
        const feature = e.features?.[0];
        if (!feature) return;
        const coords = feature.geometry.coordinates.slice();
        if (feature.properties.routeId) {
          onSelectRouteRef.current?.(feature.properties.routeId);
        }
        popup
          .setLngLat(coords)
          .setHTML(buildCheckpointPopupHtml(feature.properties))
          .addTo(map);
      });

      map.on("mouseenter", "checkpoints-circle", (e) => {
        map.getCanvas().style.cursor = "pointer";
        const feature = e.features?.[0];
        if (!feature) return;
        const coords = feature.geometry.coordinates.slice();
        popup
          .setLngLat(coords)
          .setHTML(buildCheckpointPopupHtml(feature.properties))
          .addTo(map);
      });

      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });

      mapReadyRef.current = true;
    });

    mapRef.current = map;

    return () => {
      mapReadyRef.current = false;
      popup.remove();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Sync routes, checkpoints, endpoints, and fit bounds when plan or selection changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyData = () => {
      map.getSource("routes-source")?.setData(routesGeoJson);
      map.getSource("checkpoints-source")?.setData(checkpointsGeoJson);
      map.getSource("endpoints-source")?.setData(endpointsGeoJson);
    };

    if (mapReadyRef.current) {
      applyData();
    } else {
      map.once("load", applyData);
    }
  }, [routesGeoJson, checkpointsGeoJson, endpointsGeoJson]);

  // Fit map bounds once whenever a new trip plan is loaded
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !plan?.routes?.length) return;

    const fit = () => {
      const bounds = new maplibregl.LngLatBounds();
      for (const r of plan.routes) {
        for (const pt of r.coordinates) {
          bounds.extend(pt);
        }
      }
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, {
          padding: { top: 82, bottom: 130, left: 48, right: 48 },
          duration: 700,
          maxZoom: 9,
        });
      }
    };

    if (mapReadyRef.current) {
      fit();
    } else {
      map.once("load", fit);
    }
  }, [plan]);

  // Fast-path 60fps heatmap source update when scrubbing 0-48h slider or switching metric
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyHeatmap = () => {
      const frameData = heatmapFramesGeoJson[forecastHour] || EMPTY_FC;
      map.getSource("corridor-heatmap")?.setData(frameData);
      if (map.getLayer("corridor-heatmap-layer")) {
        map.setLayoutProperty(
          "corridor-heatmap-layer",
          "visibility",
          heatmapVisible ? "visible" : "none"
        );
      }
    };

    if (mapReadyRef.current) {
      applyHeatmap();
    } else {
      map.once("load", applyHeatmap);
    }
  }, [heatmapFramesGeoJson, forecastHour, heatmapVisible]);

  // Fly to focused checkpoint clicked in sidebar
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReadyRef.current || !focusedCheckpoint) return;

    const cp = focusedCheckpoint.checkpoint;
    map.flyTo({
      center: [cp.lon, cp.lat],
      zoom: Math.max(map.getZoom(), 6.8),
      duration: 500,
    });
    popupRef.current
      ?.setLngLat([cp.lon, cp.lat])
      .setHTML(
        buildCheckpointPopupHtml({
          routeName: focusedCheckpoint.routeName,
          mileMarker: cp.mile_marker,
          etaFormatted: formatLocalTime(cp.eta_iso),
          elapsedHours: cp.elapsed_hours,
          riskLevel: cp.risk.level,
          color: RISK_COLORS[cp.risk.level] || "#10b981",
          windMph: cp.weather.wind_mph,
          gustsMph: cp.weather.gusts_mph,
          rainInHr: cp.weather.rain_in_hr,
          snowInHr: cp.weather.snow_in_hr,
          tempF: cp.weather.temp_f,
          dominantFactor: cp.risk.dominant_factor,
          loadRuleApplied: cp.risk.load_rule_applied || "",
        })
      )
      .addTo(map);
  }, [focusedCheckpoint]);

  return (
    <div className="map-stage">
      <div ref={containerRef} className="map-canvas" />

      <div className="map-overlay-top">
        <div className="floating-card heatmap-controls">
          <button
            type="button"
            className={`toggle-btn ${heatmapVisible ? "active" : ""}`}
            onClick={onToggleHeatmap}
          >
            <Layers size={14} />
            Weather Heatmap {heatmapVisible ? "On" : "Off"}
          </button>

          <select
            className="metric-select"
            value={heatmapMetric}
            onChange={(e) => onChangeHeatmapMetric(e.target.value)}
            aria-label="Heatmap weather metric"
            disabled={!heatmapVisible}
          >
            <option value="risk">Risk Score (Load-Aware)</option>
            <option value="wind">Wind Speed (mph)</option>
            <option value="rain">Rain Rate (in/hr)</option>
            <option value="snow">Snow Rate (in/hr)</option>
          </select>
        </div>

        <div className="floating-card legend-card">
          {Object.entries(RISK_COLORS).map(([level, color]) => (
            <span key={level} className="legend-item">
              <span className="legend-dot" style={{ backgroundColor: color }} />
              {level}
            </span>
          ))}
        </div>
      </div>

      {!plan && (
        <div className="empty-map-prompt">
          <h3 style={{ margin: "0 0 6px", fontSize: 16 }}>
            Plan a Weather-Aware Truck Trip
          </h3>
          <p style={{ margin: 0, fontSize: 13, color: "#475569", lineHeight: 1.5 }}>
            Enter an origin, destination, departure time, and load weight on the
            left — or click one of the freight corridor presets — to evaluate 3
            routes with checkpoint ETAs and a 0–48h corridor weather heatmap.
          </p>
        </div>
      )}
    </div>
  );
}
