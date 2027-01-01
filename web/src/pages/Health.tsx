import { DEMO } from "../demo";
import { usePipeline } from "../queries";
import { Bars, Notice, Stat } from "../ui";
import { duration, minutesText, percent, shortTime } from "../words";

const JOBS: Record<string, string> = {
  detector: "Checks events against the rules",
  relay: "Announces new alerts",
  triage: "Writes first drafts",
};

export function Health() {
  const { data, error, refetch } = usePipeline();
  if (!data)
    return (
      <main className="page">
        {error ? <Notice error onRetry={() => void refetch()}>{error.message}</Notice> : <p role="status">Loading...</p>}
      </main>
    );
  const { services, minutes, outcomes } = data;
  const down = services.filter((s) => s.running === 0);
  const behind = services.filter((s) => s.lag > 1000);
  return (
    <main className="page stack">
      <h1>
        {down.length > 0
          ? `Not running: ${down.map((s) => s.name).join(", ")}`
          : behind.length > 0
            ? `Falling behind: ${behind.map((s) => s.name).join(", ")}`
            : "Everything is running"}
      </h1>
      {error && <Notice error>{`These numbers may be out of date. ${error.message}`}</Notice>}
      {DEMO && (
        <Notice>
          In this demo one Python program does the work of all three services, so nothing ever waits. The full system shows real copies, queues and
          delays here.
        </Notice>
      )}
      <div className="scroll panel">
        <table>
          <thead>
            <tr>
              <th>Service</th>
              <th>Copies running</th>
              <th>Waiting</th>
              <th>Delay (95%)</th>
              <th>Failed, last hour</th>
            </tr>
          </thead>
          <tbody>
            {services.map((s) => (
              <tr key={s.name}>
                <th scope="row">
                  {s.name}
                  <span className="quiet small">{JOBS[s.name]}</span>
                </th>
                <td className={s.running ? "" : "bad"}>{s.running || "None"}</td>
                <td>{s.lag.toLocaleString()}</td>
                <td>{s.name === "relay" ? "-" : duration(s.delay_ms)}</td>
                <td className={s.failed ? "bad" : ""}>{s.failed}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <Bars
          title="Events checked in the last hour"
          unit="events"
          bars={minutes.map((m) => ({ label: shortTime(m.minute), value: m.events }))}
        />
      </div>
      <section className="stack tight" aria-label="Results">
        <h2>Is it useful? The last 30 days</h2>
        <div className="stats">
          <Stat label="Open" value={`${outcomes.open}`} />
          <Stat label="Closed" value={`${outcomes.closed}`} />
          <Stat
            label="Typical time to close"
            value={minutesText(outcomes.median_minutes_to_close)}
            note="half are faster"
          />
          <Stat label="Real attacks" value={percent(outcomes.real_share)} note="of closed alerts" />
          <Stat label="Draft was right" value={percent(outcomes.draft_agreement)} note="when it took a side" />
        </div>
      </section>
    </main>
  );
}
