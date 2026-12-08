"""SQLite trajectory store for the PLE harness (pattern: ContextCon Recall).

Purpose: post-hoc analysis for the Stage 1 writeup (failure breakdown,
score-vs-cost plot, ablations) — NOT memory across tasks during evaluation.
Each task run is isolated: nothing recorded here is ever fed back into the
agent of another task. That keeps the harness fair-play legal: no cross-task
learning, no reading its own artifacts at run time.

Schema (adapted from ContextCon `recall/store.py`, Meko fields dropped):
  runs:      one row per task attempt
  turns:     one row per model call (role, tokens in/out, duration)
  failures:  one row per detected failure pattern (verifier gap, domain-check
             failure, timeout, model error, context-full cut)
  artifacts: one row per deliverable the run wrote (path, kind, bytes)

Default DB location is $PLE_MEMORY_DB, else $TMPDIR/ple-trajectories.db —
/opt/harness is read-only in the Stage 2 container, so the DB must never
default to the install directory.
"""

import os
import sqlite3
import tempfile
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    task_kind TEXT DEFAULT '',
    model TEXT DEFAULT '',
    status TEXT DEFAULT 'running',
    started_at INTEGER NOT NULL,
    ended_at INTEGER DEFAULT 0,
    final_message TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    kind TEXT DEFAULT '',
    content TEXT DEFAULT '',
    tokens_in INTEGER DEFAULT 0,
    tokens_out INTEGER DEFAULT 0,
    duration_ms INTEGER DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS failures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    pattern TEXT NOT NULL,
    detail TEXT DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    kind TEXT DEFAULT '',
    bytes INTEGER DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_task ON runs(task_id);
CREATE INDEX IF NOT EXISTS idx_failures_pattern ON failures(pattern);
CREATE INDEX IF NOT EXISTS idx_turns_run ON turns(run_id);
"""


def default_db_path():
    return os.environ.get(
        "PLE_MEMORY_DB",
        os.path.join(tempfile.gettempdir(), "ple-trajectories.db"),
    )


class TrajectoryStore:
    def __init__(self, db_path=None):
        self.db_path = db_path or default_db_path()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---- runs ----
    def start_run(self, task_id, task_kind="", model=""):
        cur = self.conn.execute(
            "INSERT INTO runs (task_id, task_kind, model, started_at)"
            " VALUES (?, ?, ?, ?)",
            (task_id, task_kind, model, int(time.time())),
        )
        self.conn.commit()
        return cur.lastrowid

    def end_run(self, run_id, status, final_message=""):
        self.conn.execute(
            "UPDATE runs SET status=?, ended_at=?, final_message=? WHERE id=?",
            (status, int(time.time()), final_message[:2000], run_id),
        )
        self.conn.commit()

    # ---- turns / failures / artifacts ----
    def log_turn(self, run_id, role, kind="", content="", tokens_in=0, tokens_out=0, duration_ms=0):
        self.conn.execute(
            "INSERT INTO turns (run_id, role, kind, content, tokens_in,"
            " tokens_out, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, role, kind, content[:4000], tokens_in, tokens_out,
             duration_ms, int(time.time())),
        )
        self.conn.commit()

    def log_failure(self, run_id, pattern, detail=""):
        self.conn.execute(
            "INSERT INTO failures (run_id, pattern, detail, created_at)"
            " VALUES (?, ?, ?, ?)",
            (run_id, pattern, detail[:2000], int(time.time())),
        )
        self.conn.commit()

    def log_artifact(self, run_id, path, kind="", size=0):
        self.conn.execute(
            "INSERT INTO artifacts (run_id, path, kind, bytes, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (run_id, path, kind, size, int(time.time())),
        )
        self.conn.commit()

    # ---- analysis (writeup data; read-only queries) ----
    def failure_breakdown(self):
        rows = self.conn.execute(
            "SELECT pattern, COUNT(*) FROM failures GROUP BY pattern"
            " ORDER BY COUNT(*) DESC"
        ).fetchall()
        return [{"pattern": p, "count": c} for p, c in rows]

    def run_summary(self):
        rows = self.conn.execute(
            "SELECT r.id, r.task_id, r.model, r.status,"
            " COALESCE(SUM(t.tokens_in),0), COALESCE(SUM(t.tokens_out),0),"
            " COUNT(DISTINCT t.id) FROM runs r"
            " LEFT JOIN turns t ON t.run_id = r.id"
            " GROUP BY r.id ORDER BY r.id"
        ).fetchall()
        return [
            {"run_id": i, "task_id": t, "model": m, "status": s,
             "tokens_in": ti, "tokens_out": to, "turns": n}
            for i, t, m, s, ti, to, n in rows
        ]
