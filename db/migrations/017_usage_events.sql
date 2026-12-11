-- Anonymous usage analytics: what happened and how fast, never what was asked or answered.
-- `actor` is a keyed hash of the user id (see app/usage.py), so weekly unique users can be counted
-- without the table naming anyone. Rows are kept by the retention job like questions are.
CREATE TABLE IF NOT EXISTS usage_events (
  id bigserial PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  kind text NOT NULL,              -- question | feedback | sign_in
  actor text,                      -- keyed hash, not reversible without SECRETS_KEY
  ok boolean,                      -- question: produced an answer without an error
  latency_ms int,
  provider text,
  model text,
  input_tokens int,
  output_tokens int,
  decode_tokens_per_s real,        -- model generation speed reported by the server (llama.cpp timings)
  value smallint                   -- feedback: 1 or -1
);
CREATE INDEX IF NOT EXISTS usage_events_at_idx ON usage_events (at);
CREATE INDEX IF NOT EXISTS usage_events_kind_at_idx ON usage_events (kind, at);
