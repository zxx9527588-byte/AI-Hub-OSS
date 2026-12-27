CREATE TABLE IF NOT EXISTS tasks (
 id TEXT PRIMARY KEY, agent TEXT NOT NULL, project TEXT NOT NULL, instruction TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','claimed','completed','blocked','cancelled')),
 created REAL NOT NULL, claimed REAL, finished REAL, result TEXT, worker TEXT, lease TEXT,
 lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, replay_safe INTEGER NOT NULL DEFAULT 0,
 actor TEXT NOT NULL, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS tasks_queue ON tasks(agent,state,created,id);
CREATE UNIQUE INDEX IF NOT EXISTS one_claim_per_agent ON tasks(agent) WHERE state='claimed';
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, task TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_new AFTER INSERT ON tasks BEGIN
 INSERT INTO audit(at,actor,action,task) VALUES(NEW.updated,NEW.actor,'enqueue',NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS audit_transition AFTER UPDATE ON tasks WHEN NEW.state != OLD.state BEGIN
 INSERT INTO audit(at,actor,action,task) VALUES(NEW.updated,NEW.actor,NEW.state,NEW.id);
END;

-- One bounded fixed-window counter per authenticated identity.
CREATE TABLE IF NOT EXISTS rate_limits(actor TEXT PRIMARY KEY, minute INTEGER NOT NULL, hits INTEGER NOT NULL);
