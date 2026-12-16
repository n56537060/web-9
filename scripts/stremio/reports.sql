CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  submitted INTEGER NOT NULL,
  payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suspension (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  report_id TEXT NOT NULL,
  since INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS replacements (
  project TEXT PRIMARY KEY,
  report_id TEXT NOT NULL,
  deployment TEXT NOT NULL,
  started INTEGER NOT NULL
);
