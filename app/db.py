from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import sqlite3

class Database:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "passby.sqlite3"
        self.snapshots = folder / "snapshots"
        self.snapshots.mkdir(exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, session_id TEXT NOT NULL,
                    track_id INTEGER NOT NULL, direction TEXT NOT NULL,
                    snapshot_path TEXT, confidence REAL, camera_id TEXT,
                    source_seconds REAL, synthetic INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS events_time ON events(timestamp);
                CREATE TABLE IF NOT EXISTS settings_log (
                    timestamp TEXT, session_id TEXT, config TEXT);
            """)

            columns = {row[1] for row in db.execute("PRAGMA table_info(events)")}
            if "counting_mode" not in columns:
                db.execute("ALTER TABLE events ADD COLUMN counting_mode TEXT NOT NULL DEFAULT 'line'")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def log_config(self, session_id, config):
        # Stream URLs may contain passwords. Do not persist them in the log.
        safe = config.model_dump()
        source = str(safe["source"])
        if "://" in source:
            safe["source"] = source.split(":", 1)[0] + "://[redacted]"
        with self.connect() as db:
            db.execute("INSERT INTO settings_log VALUES (?,?,?)", (datetime.now(timezone.utc).isoformat(), session_id, json.dumps(safe)))

    def insert(self, event):
        keys = list(event)
        with self.connect() as db:
            db.execute(f"INSERT INTO events ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", tuple(event.values()))

    def events(self, limit=100, synthetic=False, session_id=None, offset=0):
        with self.connect() as db:
            query = "SELECT * FROM events WHERE synthetic=?"
            args = [int(synthetic)]
            if session_id is not None:
                query += " AND session_id=?"
                args.append(session_id)
            query += " ORDER BY timestamp DESC, id DESC LIMIT ? OFFSET ?"
            return [dict(r) for r in db.execute(query, (*args, limit, offset))]

    def stats(self, synthetic=False):
        with self.connect() as db:
            counts = {r["direction"]: r["n"] for r in db.execute("SELECT direction,COUNT(*) n FROM events WHERE synthetic=? GROUP BY direction", (int(synthetic),))}
            hours = [dict(r) for r in db.execute("SELECT substr(timestamp,1,13) hour,COUNT(*) count FROM events WHERE synthetic=? GROUP BY hour ORDER BY hour DESC LIMIT 24", (int(synthetic),))]
        return {"total": sum(counts.values()), "in": counts.get("in",0), "out": counts.get("out",0), "entry": counts.get("entry",0), "hours": list(reversed(hours))}

    def sessions(self, synthetic=False, limit=50):
        # Include sessions with no counts, and collapse repeated config logs.
        with self.connect() as db:
            rows = db.execute("""
                WITH logs AS (
                    SELECT session_id, MIN(timestamp) started_at, MAX(json_extract(config, '$.video_name')) video_name, MAX(json_extract(config, '$.counting_mode')) mode FROM settings_log
                    WHERE CAST(json_extract(config, '$.source') AS TEXT)
                        """ + ("= 'demo'" if synthetic else "!= 'demo'") + """
                    GROUP BY session_id
                ), totals AS (
                    SELECT session_id, MIN(timestamp) first_event, MAX(timestamp) last_event,
                           COUNT(*) count, SUM(counting_mode='circle') circle_count
                    FROM events WHERE synthetic=? GROUP BY session_id
                ), ids AS (SELECT session_id FROM logs UNION SELECT session_id FROM totals)
                SELECT ids.session_id, COALESCE(logs.started_at,totals.first_event) started_at,
                    totals.last_event, logs.video_name, COALESCE(totals.count,0) count,
                    CASE WHEN COALESCE(totals.count,0)=0 THEN COALESCE(logs.mode,'circle') WHEN totals.circle_count=totals.count
                        THEN 'circle' WHEN totals.circle_count=0 THEN 'line' ELSE 'mixed' END counting_mode
                FROM ids LEFT JOIN logs USING(session_id) LEFT JOIN totals USING(session_id)
                ORDER BY started_at DESC LIMIT ?
            """, (int(synthetic), limit))
            return [dict(row) for row in rows]

    def cleanup(self, days):
        cutoff = (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        with self.connect() as db:
            rows = list(db.execute("SELECT snapshot_path FROM events WHERE timestamp < ?", (cutoff,)))
            for row in rows:
                if row[0]:
                    (self.snapshots / Path(row[0]).name).unlink(missing_ok=True)
            db.execute("DELETE FROM events WHERE timestamp < ?", (cutoff,))
            db.execute("DELETE FROM settings_log WHERE timestamp < ?", (cutoff,))
        # Recover files left behind by an interrupted event write.
        with self.connect() as db:
            referenced = {r[0] for r in db.execute("SELECT snapshot_path FROM events WHERE snapshot_path IS NOT NULL")}
        import time
        for path in self.snapshots.glob("*.jpg"):
            if path.name not in referenced and time.time()-path.stat().st_mtime > 3600:
                path.unlink(missing_ok=True)
