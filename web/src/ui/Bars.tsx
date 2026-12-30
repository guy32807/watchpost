import { useState } from "react";

export type Bar = { label: string; value: number };

/** One series over time. Point at a bar to read it. The table holds the same numbers for everyone who can't. */
export function Bars({ title, unit, bars }: { title: string; unit: string; bars: Bar[] }) {
  const [over, setOver] = useState<Bar | null>(null);
  const highest = Math.max(1, ...bars.map((b) => b.value));
  return (
    <figure className="bars">
      <figcaption>{title}</figcaption>
      <p className="readout">{over ? `${over.label}: ${over.value} ${unit}` : `Highest: ${highest} ${unit}`}</p>
      <div className="plot" aria-hidden="true" onMouseLeave={() => setOver(null)}>
        {bars.map((b) => (
          <div key={b.label} className="slot" onMouseEnter={() => setOver(b)}>
            <span style={{ height: `${(b.value / highest) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="ends" aria-hidden="true">
        <span>{bars[0]?.label}</span>
        <span>{bars.at(-1)?.label}</span>
      </div>
      <details>
        <summary>Show as a table</summary>
        <div className="rows" tabIndex={0} role="region" aria-label={title}>
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>{unit}</th>
              </tr>
            </thead>
            <tbody>
              {bars.map((b) => (
                <tr key={b.label}>
                  <td>{b.label}</td>
                  <td>{b.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
