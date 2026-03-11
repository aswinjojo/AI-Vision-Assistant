import React from "react";
import { HealthData } from "../types";

interface Props {
  health: HealthData | null;
}

export const HealthBadges: React.FC<Props> = ({ health }) => (
  <div className="health-badge-group">
    {health === null ? (
      <span className="health-badge health-checking">Checking...</span>
    ) : (
      <>
        <span className={`health-badge health-${health.status}`}>
          Backend: {health.status.toUpperCase()}
        </span>
        {Object.entries(health.components).map(([name, comp]) => (
          <span
            key={name}
            className={`health-badge health-${comp.status}`}
            title={comp.detail ?? ""}
          >
            {name.charAt(0).toUpperCase() + name.slice(1)}: {comp.status.toUpperCase()}
          </span>
        ))}
      </>
    )}
  </div>
);
