CREATE TABLE alerts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rule text NOT NULL,
  subject text NOT NULL,                -- the person, address or till it is about
  title text NOT NULL,
  severity smallint NOT NULL CHECK (severity BETWEEN 1 AND 4),
  status text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'working', 'closed')),
  verdict text CHECK (verdict IN ('real', 'harmless', 'mistake')),
  owner_id uuid REFERENCES people,
  event_ids text[] NOT NULL,            -- the newest 200. The events themselves are in MongoDB
  event_count integer NOT NULL,
  first_seen timestamptz NOT NULL,
  last_seen timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  closed_at timestamptz,
  version integer NOT NULL DEFAULT 1,   -- goes up when a person changes it, or it becomes more severe
  trace_id text NOT NULL,
  CHECK ((status = 'closed') = (verdict IS NOT NULL)),
  CHECK (status <> 'working' OR owner_id IS NOT NULL)
);

-- One open alert for each problem. More events join it instead of flooding the queue.
CREATE UNIQUE INDEX one_open_alert ON alerts (rule, subject) WHERE status <> 'closed';
-- The queue is always read in this order, and closed alerts would only slow it down.
CREATE INDEX open_queue ON alerts (severity DESC, id DESC) WHERE status <> 'closed';
CREATE INDEX closed_list ON alerts (severity DESC, id DESC) WHERE status = 'closed';

-- What happened to each alert, and who did it.
CREATE TABLE activity (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  alert_id bigint NOT NULL REFERENCES alerts,
  person_id uuid REFERENCES people,     -- empty when the system did it
  kind text NOT NULL CHECK (kind IN ('opened', 'raised', 'drafted', 'claimed', 'note', 'closed')),
  detail text NOT NULL DEFAULT '',
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON activity (alert_id, id);

-- Messages waiting to go to Kafka. They are written in the same transaction as the change they announce.
CREATE TABLE outbox (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  topic text NOT NULL,
  key text NOT NULL,
  value jsonb NOT NULL,
  trace_id text NOT NULL
);

-- The assistant's suggestion. A person still decides.
CREATE TABLE drafts (
  alert_id bigint PRIMARY KEY REFERENCES alerts,
  severity smallint NOT NULL,           -- how severe the alert was when this was written
  suggestion text NOT NULL CHECK (suggestion IN ('real', 'harmless', 'unsure')),
  summary text NOT NULL,
  reasons jsonb NOT NULL,
  steps jsonb NOT NULL,
  written_by text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, UPDATE ON alerts, drafts TO watchpost_app;
GRANT SELECT, INSERT ON activity TO watchpost_app;  -- the app can't rewrite history
GRANT SELECT, INSERT, UPDATE, DELETE ON outbox TO watchpost_app;
