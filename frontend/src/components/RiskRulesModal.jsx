import React from "react";
import { X } from "lucide-react";

export default function RiskRulesModal({ open, onClose }) {
  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <h3 style={{ margin: 0, fontSize: 16 }}>
            Spotter Weather Risk & Load Rules
          </h3>
          <button
            type="button"
            onClick={onClose}
            style={{
              border: "none",
              background: "transparent",
              cursor: "pointer",
              padding: 4,
            }}
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        <p style={{ fontSize: 12.5, color: "#475569", marginTop: 8 }}>
          Each route checkpoint is evaluated at the truck&apos;s estimated arrival
          time (ETA) using these thresholds:
        </p>

        <table className="rules-table mono">
          <thead>
            <tr>
              <th>Condition</th>
              <th>Low</th>
              <th>Moderate</th>
              <th>High</th>
              <th>Severe</th>
              <th>No Travel</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>
                <strong>Wind</strong>
              </td>
              <td>&lt;25 mph</td>
              <td>25–34</td>
              <td>35–44</td>
              <td>45–54</td>
              <td>&ge;55 mph</td>
            </tr>
            <tr>
              <td>
                <strong>Rain</strong>
              </td>
              <td>&lt;0.10 in/hr</td>
              <td>0.10–0.25</td>
              <td>0.25–0.50</td>
              <td>0.50–1.00</td>
              <td>&gt;1.00</td>
            </tr>
            <tr>
              <td>
                <strong>Snow</strong>
              </td>
              <td>&lt;0.5 in/hr</td>
              <td>0.5–1.0</td>
              <td>1.0–2.0</td>
              <td>2.0–3.0</td>
              <td>&gt;3.0</td>
            </tr>
          </tbody>
        </table>

        <div style={{ marginTop: 14, fontSize: 12.5 }}>
          <strong>Load Weight Escalation Rules:</strong>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18, color: "#334155" }}>
            <li>&ge;55 mph wind &rarr; <strong>No Travel</strong> for any load</li>
            <li>45–54 mph wind + &gt;30,000 lb &rarr; <strong>No Travel</strong></li>
            <li>35–44 mph wind + &gt;40,000 lb &rarr; <strong>Severe</strong></li>
          </ul>
        </div>

        <div style={{ marginTop: 14, fontSize: 12.5 }}>
          <strong>Route Recommendation Ranking:</strong>
          <ol style={{ margin: "6px 0 0", paddingLeft: 18, color: "#334155" }}>
            <li>Avoid <strong>No Travel</strong> miles</li>
            <li>Fewest <strong>Severe</strong> miles</li>
            <li>Fewest <strong>High</strong> miles</li>
            <li>Lowest average risk score</li>
            <li>Shortest travel time</li>
          </ol>
        </div>
      </div>
    </div>
  );
}
