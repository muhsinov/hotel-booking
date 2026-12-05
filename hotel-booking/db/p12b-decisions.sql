-- P12b: the coordinator's log. One row per booking that changed both databases, written in its own
-- transaction before either database is told to finish. "commit" means: finish both.
-- No row means nobody was ever told to commit, so undoing both is safe.
-- Additive: safe to run on an existing volume (see the README).
CREATE TABLE IF NOT EXISTS decisions (
    reservation_id text PRIMARY KEY,
    decision       text NOT NULL CHECK (decision IN ('commit', 'abort')),
    decided_at     timestamptz NOT NULL DEFAULT now()
);
