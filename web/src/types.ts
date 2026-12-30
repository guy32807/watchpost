/** These follow the models in services/watchpost/console.py and pipeline.py. */
export type Verdict = "real" | "harmless" | "mistake";

export type Me = { id: string; name: string; role: "analyst" | "lead"; practice: string[] };

export type Alert = {
  id: number;
  rule: string;
  subject: string;
  title: string;
  severity: number;
  status: "new" | "working" | "closed";
  verdict: Verdict | null;
  event_count: number;
  first_seen: string;
  last_seen: string;
  created_at: string;
  closed_at: string | null;
  version: number;
  trace_id: string;
  owner_id: string | null;
  owner_name: string | null;
};

export type SecurityEvent = { id: string; at: string } & (
  | { kind: "sign_in"; user: string; ok: boolean; ip: string; city: string; agent: string }
  | { kind: "role_change"; actor: string; user: string; role: string }
  | { kind: "connection"; till: string; destination: string; sent_bytes: number }
);

export type Draft = {
  suggestion: "real" | "harmless" | "unsure";
  summary: string;
  reasons: { text: string; event_id: string }[];
  steps: string[];
  written_by: string;
};

export type Activity = { id: number; kind: string; detail: string; at: string; person: string | null };
export type AlertDetail = Alert & { events: SecurityEvent[]; draft: Draft | null; activity: Activity[] };
export type AlertPage = { items: Alert[]; next: string | null };

export type Pipeline = {
  services: { name: string; running: number; lag: number; delay_ms: number; failed: number }[];
  minutes: { minute: string; events: number }[];
  outcomes: {
    open: number;
    closed: number;
    median_minutes_to_close: number | null;
    real_share: number | null;
    draft_agreement: number | null;
  };
};
