"""SQLite persistence for the demo. A single gateway serializes state-changing requests."""
import json
import sqlite3
import threading
import time

DDL = """
PRAGMA foreign_keys=ON;
CREATE TABLE owners (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL
);
CREATE TABLE agents (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES owners(id),
    name TEXT NOT NULL, public_key TEXT NOT NULL, capabilities TEXT NOT NULL,
    scopes TEXT NOT NULL, active INTEGER NOT NULL
);
CREATE TABLE tasks (
    id TEXT PRIMARY KEY, requester TEXT NOT NULL REFERENCES agents(id),
    capability TEXT NOT NULL, schema_version TEXT NOT NULL, summary TEXT NOT NULL,
    source_hash TEXT NOT NULL, state TEXT NOT NULL, result TEXT
);
CREATE TABLE attempts (
    id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
    provider TEXT NOT NULL REFERENCES agents(id), auditor TEXT NOT NULL REFERENCES agents(id),
    state TEXT NOT NULL, artifact TEXT, artifact_hash TEXT, errors TEXT
);
CREATE TABLE grants (
    id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES attempts(id),
    agent_id TEXT NOT NULL REFERENCES agents(id), action TEXT NOT NULL,
    expires_at INTEGER NOT NULL, signature TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE receipts (
    attempt_id TEXT PRIMARY KEY REFERENCES attempts(id), provider TEXT NOT NULL REFERENCES agents(id),
    auditor TEXT NOT NULL REFERENCES agents(id), verdict TEXT NOT NULL,
    artifact_hash TEXT NOT NULL, reasons TEXT NOT NULL, issued_at INTEGER NOT NULL,
    signature TEXT NOT NULL
);
CREATE TABLE nonces (
    signer TEXT NOT NULL, nonce TEXT NOT NULL, PRIMARY KEY(signer, nonce)
);
CREATE TABLE reviews (
    attempt_id TEXT PRIMARY KEY REFERENCES receipts(attempt_id),
    reviewer TEXT NOT NULL REFERENCES agents(id), target TEXT NOT NULL REFERENCES agents(id),
    rating INTEGER NOT NULL
);
CREATE TABLE events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, task_id TEXT,
    actor TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL,
    detail TEXT NOT NULL
);
"""


def decode(value):
    return json.loads(value)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)
        self.lock = threading.RLock()

    def execute(self, sql, args=()):
        return self.db.execute(sql, args)

    def one(self, sql, args=()):
        row = self.execute(sql, args).fetchone()
        return dict(row) if row is not None else None

    def all(self, sql, args=()):
        return [dict(row) for row in self.execute(sql, args).fetchall()]

    def event(self, actor, action, decision, detail=None, task_id=None):
        self.execute("INSERT INTO events(ts,task_id,actor,action,decision,detail) VALUES(?,?,?,?,?,?)",
                     (time.time(), task_id, actor, action, decision, encode(detail or {})))

    def close(self):
        self.db.close()
