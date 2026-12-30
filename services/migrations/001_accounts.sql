REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Systems that may send events. Only a hash of each key is kept.
CREATE TABLE sources (
  id text PRIMARY KEY,
  name text NOT NULL,
  key_hash bytea NOT NULL UNIQUE,
  active boolean NOT NULL DEFAULT true
);

CREATE TABLE people (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL UNIQUE CHECK (email = lower(email)),
  name text NOT NULL,
  role text NOT NULL CHECK (role IN ('analyst', 'lead')),
  password_hash text NOT NULL
);

CREATE TABLE sessions (
  token_hash bytea PRIMARY KEY,
  person_id uuid NOT NULL REFERENCES people ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);

CREATE TABLE sign_in_failures (
  email text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON sign_in_failures (email, at);

GRANT SELECT ON sources, people TO watchpost_app;
GRANT SELECT, INSERT, DELETE ON sessions, sign_in_failures TO watchpost_app;
