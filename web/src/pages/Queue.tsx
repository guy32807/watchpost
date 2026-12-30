import { useEffect, useState } from "react";
import { NavLink, useLocation, useParams, useSearchParams } from "react-router";
import { type Filters, useAlerts, usePracticeAttack } from "../queries";
import type { Me } from "../types";
import { Button, Field, Notice, SEVERITY, Severity, Status } from "../ui";
import { ago, practiceName } from "../words";
import { AlertView } from "./AlertView";

/** The filters live in the address, so a reload, the back button and a link to a colleague all keep them. */
function useFilters(): [Filters, (change: Record<string, string>) => void] {
  const [params, setParams] = useSearchParams();
  const filters = {
    closed: params.get("show") === "closed",
    mine: params.get("mine") === "1",
    severity: Number(params.get("severity")) || 1,
    q: params.get("q") ?? "",
  };
  const change = (next: Record<string, string>) =>
    setParams(
      (old) => {
        const all = new URLSearchParams(old);
        for (const [name, value] of Object.entries(next)) value ? all.set(name, value) : all.delete(name);
        return all;
      },
      { replace: true },
    );
  return [filters, change];
}

export function Queue({ me }: { me: Me }) {
  const id = Number(useParams().id) || null;
  const [filters, change] = useFilters();
  return (
    <main className={id ? "queue open" : "queue"}>
      <section className="list stack" aria-label="Alerts">
        <h1>Alerts</h1>
        <div className="filters">
          <Search value={filters.q} onChange={(q) => change({ q })} />
          <Field label="Severity">
            <select value={filters.severity} onChange={(e) => change({ severity: e.target.value === "1" ? "" : e.target.value })}>
              <option value={1}>All</option>
              <option value={2}>{SEVERITY[2]} and up</option>
              <option value={3}>{SEVERITY[3]} and up</option>
              <option value={4}>{SEVERITY[4]} only</option>
            </select>
          </Field>
          <Field label="Show">
            <select
              value={filters.closed ? "closed" : filters.mine ? "mine" : ""}
              onChange={(e) =>
                change({ show: e.target.value === "closed" ? "closed" : "", mine: e.target.value === "mine" ? "1" : "" })
              }
            >
              <option value="">Open</option>
              <option value="mine">Open and mine</option>
              <option value="closed">Closed</option>
            </select>
          </Field>
        </div>
        {me.practice.length > 0 && <PracticeAttack names={me.practice} />}
        <List filters={filters} />
      </section>
      {id ? (
        <AlertView key={id} id={id} me={me} />
      ) : (
        <p className="quiet hint">Choose an alert to see what happened.</p>
      )}
    </main>
  );
}

/** Waits until the typing stops, so ten letters don't become ten searches. */
function Search({ value, onChange }: { value: string; onChange: (q: string) => void }) {
  const [text, setText] = useState(value);
  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => onChange(text), 300);
    return () => clearTimeout(timer);
  });
  return (
    <Field label="Search">
      <input type="search" value={text} maxLength={100} onChange={(e) => setText(e.target.value)} />
    </Field>
  );
}

function List({ filters }: { filters: Filters }) {
  const alerts = useAlerts(filters);
  const { search } = useLocation();
  if (alerts.isPending) return <p role="status">Loading the alerts...</p>;
  if (!alerts.data) return <Notice error onRetry={() => void alerts.refetch()}>{alerts.error?.message ?? ""}</Notice>;
  const items = alerts.data.pages.flatMap((p) => p.items);
  return (
    <>
      {alerts.error && <Notice error>{`These may be out of date. ${alerts.error.message}`}</Notice>}
      {items.length === 0 && <Notice>No alerts match.</Notice>}
      <ul className="alerts" data-old={alerts.isPlaceholderData}>
        {items.map((a) => (
          <li key={a.id}>
            <NavLink to={`/alerts/${a.id}${search}`}>
              <span className="line">
                <Severity level={a.severity} />
                <Status status={a.status} owner={a.owner_name} verdict={a.verdict} />
              </span>
              <span className="title">{a.title}</span>
              <span className="quiet small">
                {a.event_count} {a.event_count === 1 ? "event" : "events"}, last {ago(a.last_seen)}
              </span>
            </NavLink>
          </li>
        ))}
      </ul>
      {alerts.hasNextPage && (
        <Button onClick={() => void alerts.fetchNextPage()} busy={alerts.isFetchingNextPage}>
          Show more
        </Button>
      )}
    </>
  );
}

function PracticeAttack({ names }: { names: string[] }) {
  const [name, setName] = useState(names[0]);
  const attack = usePracticeAttack();
  return (
    <div className="stack tight">
      <div className="practice">
        <Field label="Practice attack">
          <select value={name} onChange={(e) => setName(e.target.value)}>
            {names.map((n) => (
              <option key={n} value={n}>
                {practiceName(n)}
              </option>
            ))}
          </select>
        </Field>
        <Button onClick={() => attack.mutate(name)} busy={attack.isPending}>
          Start
        </Button>
      </div>
      {attack.error && <Notice error>{attack.error.message}</Notice>}
      {attack.data && <p className="quiet small" role="status">{`Sent ${attack.data.events} events. Watch the list.`}</p>}
    </div>
  );
}
