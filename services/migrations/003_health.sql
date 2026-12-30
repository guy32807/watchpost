-- Each running worker writes here every five seconds.
CREATE TABLE beats (
  service text NOT NULL,
  instance text NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  lag bigint NOT NULL,                  -- messages waiting for this worker
  delay_ms integer NOT NULL,            -- 95% of recent messages were handled faster than this
  PRIMARY KEY (service, instance)
);

CREATE TABLE minutes (
  service text NOT NULL,
  minute timestamptz NOT NULL,
  processed integer NOT NULL,
  failed integer NOT NULL,
  PRIMARY KEY (service, minute)
);

GRANT SELECT, INSERT, UPDATE, DELETE ON beats, minutes TO watchpost_app;
