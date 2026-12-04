CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  url TEXT,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','scheduled','paused','running','completed','cancelled')),
  scheduled_at TEXT,
  delay_seconds INTEGER NOT NULL DEFAULT 0 CHECK (delay_seconds >= 0),
  notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_status_schedule ON tasks(status, scheduled_at);
CREATE TRIGGER IF NOT EXISTS tasks_max_3000
BEFORE INSERT ON tasks
WHEN (SELECT COUNT(*) FROM tasks) >= 3000
BEGIN
  SELECT RAISE(ABORT, 'maximum of 3000 tasks reached');
END;
