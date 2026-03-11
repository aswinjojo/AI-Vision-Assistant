import React from "react";
import { TurnLatencySnapshot, RecentError } from "../types";
import { MAX_LATENCY_HISTORY, latencyColor, fmtMs } from "../utils/latency";

interface Props {
  latencyHistory: TurnLatencySnapshot[];
  recentErrors: RecentError[];
}

export const ObservabilityDashboard: React.FC<Props> = ({
  latencyHistory,
  recentErrors,
}) => (
  <div className="dashboard-panel">
    <div className="dashboard-section">
      <h3 className="dashboard-heading">
        Per-step Latency (last {MAX_LATENCY_HISTORY} turns)
      </h3>
      {latencyHistory.length === 0 ? (
        <p className="dashboard-empty">No data yet — start a conversation.</p>
      ) : (
        <table className="latency-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Time</th>
              <th>Vision</th>
              <th>TTS</th>
              <th>Total</th>
            </tr>
          </thead>
          <tbody>
            {latencyHistory.map((row) => (
              <tr key={row.turnIndex}>
                <td className="lat-idx">{row.turnIndex}</td>
                <td className="lat-time">{row.time}</td>
                <td style={{ color: latencyColor(row.vision_ms) }}>
                  {fmtMs(row.vision_ms)}
                </td>
                <td style={{ color: latencyColor(row.tts_ms) }}>
                  {fmtMs(row.tts_ms)}
                </td>
                <td
                  className="lat-total"
                  style={{ color: latencyColor(row.total_ms) }}
                >
                  {fmtMs(row.total_ms)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>

    <div className="dashboard-section">
      <h3 className="dashboard-heading">Recent Errors</h3>
      {recentErrors.length === 0 ? (
        <p className="dashboard-empty">No errors recorded.</p>
      ) : (
        <ul className="error-list">
          {recentErrors.map((err, i) => (
            <li key={i} className="error-item">
              <span className="error-step">{err.step}</span>
              <span className="error-msg">{err.message}</span>
              <span className="error-time">{err.time}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  </div>
);
