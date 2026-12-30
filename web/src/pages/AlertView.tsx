import { type FormEvent, useState } from "react";
import { Link, useLocation } from "react-router";
import { useAddNote, useAlert, useClaim, useClose } from "../queries";
import type { AlertDetail, Draft, Me, SecurityEvent, Verdict } from "../types";
import { Button, Field, Notice, Severity, Status, VERDICT } from "../ui";
import { activityText, describe, time } from "../words";

const SUGGESTION = { real: "This looks like a real attack", harmless: "This looks harmless", unsure: "A person needs to check" };

export function AlertView({ id, me }: { id: number; me: Me }) {
  const { data: alert, error, refetch } = useAlert(id);
  const claim = useClaim(me);
  const { search } = useLocation();
  if (!alert)
    return error ? <Notice error onRetry={() => void refetch()}>{error.message}</Notice> : <p role="status">Loading the alert...</p>;
  const mine = alert.owner_id === me.id;
  return (
    <article className="detail stack">
      <Link to={`/alerts${search}`} className="back">
        Back to the list
      </Link>
      <header className="stack tight">
        <span className="line">
          <Severity level={alert.severity} />
          <Status status={alert.status} owner={alert.owner_name} verdict={alert.verdict} />
        </span>
        <h2>{alert.title}</h2>
      </header>
      {error && <Notice error>{`This may be out of date. ${error.message}`}</Notice>}
      {claim.error && <Notice error>{claim.error.message}</Notice>}
      {alert.status !== "closed" && !mine && (
        <div>
          <Button primary={alert.status === "new"} onClick={() => claim.mutate(alert)} busy={claim.isPending}>
            {alert.status === "new" ? "Claim it" : `Take over from ${alert.owner_name}`}
          </Button>
        </div>
      )}
      {alert.draft ? <DraftPanel draft={alert.draft} /> : <p className="quiet">A first draft is on its way.</p>}
      <Decision alert={alert} mayClose={alert.status !== "closed" && (mine || me.role === "lead")} />
      <Evidence events={alert.events} cited={alert.draft?.reasons.map((r) => r.event_id) ?? []} total={alert.event_count} />
      <History alert={alert} />
    </article>
  );
}

function DraftPanel({ draft }: { draft: Draft }) {
  return (
    <section className="panel stack tight draft" aria-label="First draft">
      <h3>{SUGGESTION[draft.suggestion]}</h3>
      {/* Plain text, always. A model's answer or an attacker's event must never become part of the page's code. */}
      <p>{draft.summary}</p>
      <ul>
        {draft.reasons.map((r) => (
          <li key={r.event_id + r.text}>{r.text}</li>
        ))}
      </ul>
      <h4>Suggested steps</h4>
      <ol>
        {draft.steps.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      <p className="quiet small">Draft by {draft.written_by}. You decide.</p>
    </section>
  );
}

function Decision({ alert, mayClose }: { alert: AlertDetail; mayClose: boolean }) {
  const close = useClose();
  const addNote = useAddNote(alert.id);
  const [note, setNote] = useState("");
  const [verdict, setVerdict] = useState<Verdict | "">("");
  function submit(e: FormEvent) {
    e.preventDefault();
    // The text stays in the box until the server has it.
    const onSuccess = () => setNote("");
    if (mayClose && verdict) close.mutate({ alert, verdict, note }, { onSuccess });
    else addNote.mutate(note, { onSuccess });
  }
  const error = close.error ?? addNote.error;
  return (
    <form className="panel stack" onSubmit={submit} aria-label="Your decision">
      <Field label={mayClose ? "What did you find?" : "Add a note"}>
        <textarea value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
      </Field>
      {mayClose && (
        <fieldset>
          <legend>Decision</legend>
          <label>
            <input type="radio" name="verdict" checked={verdict === ""} onChange={() => setVerdict("")} /> Not yet, only save the note
          </label>
          {(Object.keys(VERDICT) as Verdict[]).map((v) => (
            <label key={v}>
              <input type="radio" name="verdict" checked={verdict === v} onChange={() => setVerdict(v)} /> {VERDICT[v]}
            </label>
          ))}
        </fieldset>
      )}
      {error && <Notice error>{error.message}</Notice>}
      <div>
        <Button type="submit" primary={Boolean(verdict)} disabled={!note.trim()} busy={close.isPending || addNote.isPending}>
          {mayClose && verdict ? "Close the alert" : "Save the note"}
        </Button>
      </div>
    </form>
  );
}

function Evidence({ events, cited, total }: { events: SecurityEvent[]; cited: string[]; total: number }) {
  return (
    <section className="stack tight">
      <h3>What happened</h3>
      {total > events.length && (
        <p className="quiet small">{`Showing ${events.length} of ${total} events. Events are kept for 30 days.`}</p>
      )}
      <ol className="events">
        {events.map((e) => (
          <li key={e.id} className={cited.includes(e.id) ? "cited" : ""}>
            <time dateTime={e.at}>{time(e.at)}</time>
            <span>
              {describe(e)}
              {cited.includes(e.id) && <em> Used in the draft</em>}
              {e.kind === "sign_in" && e.agent && <code>{e.agent}</code>}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function History({ alert }: { alert: AlertDetail }) {
  return (
    <section className="stack tight">
      <h3>History</h3>
      <ol className="events">
        {alert.activity.map((a) => (
          <li key={a.id}>
            <time dateTime={a.at}>{time(a.at)}</time>
            <span>
              {activityText(a)}
              {a.detail && <span className="quiet"> {a.detail}</span>}
            </span>
          </li>
        ))}
      </ol>
      <p className="quiet small">
        Trace <code>{alert.trace_id}</code>
      </p>
    </section>
  );
}
