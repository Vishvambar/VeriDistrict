"""The trusted control plane. All agent-originating requests are authenticated here."""
import re
import secrets
import time
from fractions import Fraction

from .crypto import Envelope, Identity, canonical, digest, identity_of, verify
from .education import expected_aggregate, shape_errors, verify_pack
from .store import Store, decode, encode

ROLE_RULES = {
    "district": ({"class_analytics"}, {"CREATE_TASK", "DISCOVER", "REVIEW"}),
    "vendor": ({"math_intervention_v1"}, {"SUBMIT_ARTIFACT"}),
    "auditor": ({"verify_math_v1"}, {"AUDIT"}),
    "reviewer": ({"review_only"}, {"REVIEW"}),
}
OWNERS = {
    "district": ("District 042", "district"),
    "mathcraft": ("OpenCurriculum Labs", "vendor"),
    "quickprep": ("FastEd Inc.", "vendor"),
    "board": ("Independent Standards Board", "auditor"),
    "test-ring": ("Synthetic review accounts", "reviewer"),
}


class Reject(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Reject(code)


def fields(body, keys):
    require(type(body) is dict and set(body) == set(keys), "INVALID_BODY")


def uid(prefix):
    return prefix + "-" + secrets.token_hex(8)


class Gateway:
    def __init__(self):
        self.store = Store()
        self.signer = Identity()
        with self.store.db:
            for owner, (name, role) in OWNERS.items():
                self.store.execute("INSERT INTO owners VALUES(?,?,?)", (owner, name, role))

    def enroll(self, identity, owner, name):
        """Local operator-controlled enrollment; not public self-registration."""
        require(owner in OWNERS, "UNKNOWN_OWNER")
        caps, scopes = ROLE_RULES[OWNERS[owner][1]]
        require(identity.agent_id == identity_of(identity.public_key), "INVALID_ID")
        challenge = secrets.token_bytes(32)
        require(verify(identity.public_key, challenge, identity.sign_bytes(challenge)), "NO_KEY_PROOF")
        with self.store.lock, self.store.db:
            self.store.execute("INSERT INTO agents VALUES(?,?,?,?,?,?,1)",
                               (identity.agent_id, owner, name, identity.public_key,
                                encode(sorted(caps)), encode(sorted(scopes))))
            self.store.event(identity.agent_id, "ENROLL", "APPROVED", {"owner": owner})

    def score(self, agent):
        counts = self.store.one(
            "SELECT SUM(verdict='ACCEPTED') AS good,SUM(verdict='REJECTED') AS bad FROM receipts WHERE provider=?",
            (agent,))
        good, bad = counts["good"] or 0, counts["bad"] or 0
        return Fraction(good + 1, good + 3 * bad + 2), good, bad

    def handle(self, env):
        """One transaction lock serializes STOP, receipt issuance and dispatch."""
        with self.store.lock, self.store.db:
            actor = "unverified"
            try:
                require(isinstance(env, Envelope), "INVALID_ENVELOPE")
                require(all(type(v) is str and len(v) <= 160 for v in (
                    env.sender, env.recipient, env.action, env.task, env.attempt,
                    env.grant, env.nonce, env.signature)), "INVALID_ENVELOPE")
                require(type(env.timestamp) is int and abs(int(time.time()) - env.timestamp) <= 60,
                        "STALE_TIMESTAMP")
                require(isinstance(env.nonce, str) and re.fullmatch(r"[0-9a-f]{32}", env.nonce),
                        "INVALID_NONCE")
                agent = self.store.one("SELECT * FROM agents WHERE id=?", (env.sender,))
                require(agent is not None and verify(agent["public_key"], env.message(), env.signature),
                        "INVALID_SIGNATURE")
                actor = agent["id"]
                require(env.recipient == "veridistrict-gateway", "WRONG_RECIPIENT")
                require(self.store.one("SELECT * FROM nonces WHERE signer=? AND nonce=?",
                                       (actor, env.nonce)) is None, "REPLAY_DETECTED")
                self.store.execute("INSERT INTO nonces VALUES(?,?)", (actor, env.nonce))
                require(agent["active"], "AGENT_INACTIVE")
                require(env.action in decode(agent["scopes"]), "SCOPE_DENIED")
                handlers = {"CREATE_TASK": self._create, "DISCOVER": self._discover,
                            "SUBMIT_ARTIFACT": self._submit, "AUDIT": self._audit, "REVIEW": self._review}
                data = handlers[env.action](agent, env)
                self.store.event(actor, env.action, data.get("code", "ACCEPTED"),
                                 data.get("log", {}), data.get("task", env.task))
                return {"ok": True, **data}
            except (Reject, TypeError, ValueError, KeyError, OverflowError) as err:
                code = str(err) if isinstance(err, Reject) else "INVALID_BODY"
                action_value = getattr(env, "action", "")
                task_value = getattr(env, "task", "")
                safe_action = action_value if type(action_value) is str and action_value in {
                    action for _, scopes in ROLE_RULES.values() for action in scopes
                } else "UNKNOWN"
                safe_task = task_value if (actor != "unverified" and type(task_value) is str and
                                            re.fullmatch(r"task-[0-9a-f]{16}", task_value)) else None
                self.store.event(actor, safe_action, code, {}, safe_task)
                return {"ok": False, "code": code}

    def _create(self, agent, env):
        require(not any((env.task, env.attempt, env.grant)), "UNEXPECTED_BINDING")
        fields(env.body, ("dataset_id", "summary"))
        summary = expected_aggregate(env.body["dataset_id"])
        require(canonical(summary) == canonical(env.body["summary"]), "AGGREGATE_MISMATCH")
        task = uid("task")
        self.store.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,NULL)",
                           (task, agent["id"], "math_intervention_v1", "v1", encode(summary),
                            digest(summary), "CREATED"))
        return {"task": task, "log": {"dataset": summary["dataset_id"], "aggregate_hash": digest(summary)}}

    def _task(self, env):
        task = self.store.one("SELECT * FROM tasks WHERE id=?", (env.task,))
        require(task is not None, "UNKNOWN_TASK")
        require(task["state"] != "CANCELLED", "TASK_CANCELLED")
        return task

    def _discover(self, agent, env):
        fields(env.body, ())
        require(not env.attempt and not env.grant, "UNEXPECTED_BINDING")
        task = self._task(env)
        require(task["requester"] == agent["id"], "NOT_REQUESTER")
        require(task["state"] in {"CREATED", "RETRY"}, "INVALID_TASK_STATE")
        tried = {a["provider"] for a in self.store.all("SELECT provider FROM attempts WHERE task_id=?", (env.task,))}
        choices, trace = [], []
        profiles = self.store.all("SELECT * FROM agents")
        for p in profiles:
            if task["capability"] not in decode(p["capabilities"]):
                continue
            score, _, _ = self.score(p["id"])
            reason = "eligible"
            if not p["active"]:
                reason = "inactive"
            elif p["owner_id"] == agent["owner_id"]:
                reason = "same owner"
            elif score < Fraction(1, 2):
                reason = "below trust threshold"
            elif p["id"] in tried:
                reason = "already tried for this task"
            elif "SUBMIT_ARTIFACT" not in decode(p["scopes"]):
                reason = "scope missing"
            trace.append({"agent": p["id"], "name": p["name"], "owner": p["owner_id"],
                          "score": float(score), "reason": reason})
            if reason == "eligible":
                choices.append((score, p["id"], p))
        choices.sort(key=lambda c: (-c[0], c[1]))
        for _, _, provider in choices:
            auditors = sorted((p for p in profiles if p["active"] and
                               "verify_math_v1" in decode(p["capabilities"]) and
                               "AUDIT" in decode(p["scopes"]) and
                               p["owner_id"] not in {agent["owner_id"], provider["owner_id"]}),
                              key=lambda p: p["id"])
            if not auditors:
                continue
            auditor = auditors[0]
            attempt = uid("attempt")
            self.store.execute("INSERT INTO attempts VALUES(?,?,?,?,'RUNNING',NULL,NULL,NULL)",
                               (attempt, env.task, provider["id"], auditor["id"]))
            self.store.execute("UPDATE tasks SET state='RUNNING' WHERE id=?", (env.task,))
            grants = {}
            for role, selected, action in (("provider", provider, "SUBMIT_ARTIFACT"),
                                           ("auditor", auditor, "AUDIT")):
                token = uid("grant")
                expires = int(time.time()) + 120
                claims = {"id": token, "attempt_id": attempt, "agent_id": selected["id"],
                          "action": action, "expires_at": expires}
                signature = self.signer.sign_bytes(canonical(claims))
                self.store.execute("INSERT INTO grants VALUES(?,?,?,?,?,?,0)",
                                   (token, attempt, selected["id"], action, expires, signature))
                grants[role] = token
            return {"task": env.task, "attempt": attempt, "provider": provider["id"],
                    "auditor": auditor["id"], "grants": grants, "summary": decode(task["summary"]),
                    "log": {"candidates": trace, "selected": provider["name"],
                            "auditor": auditor["name"], "basis": "score desc, stable ID tie-break"}}
        self.store.execute("UPDATE tasks SET state='FAILED' WHERE id=?", (env.task,))
        return {"task": env.task, "code": "NO_ELIGIBLE_PARTNER", "log": {"candidates": trace}}

    def _bound(self, agent, env, state, role):
        task = self._task(env)
        require(task["state"] == state, "INVALID_TASK_STATE")
        attempt = self.store.one("SELECT * FROM attempts WHERE id=?", (env.attempt,))
        require(attempt and attempt["task_id"] == env.task and attempt[role] == agent["id"], "WRONG_ASSIGNMENT")
        grant = self.store.one("SELECT * FROM grants WHERE id=?", (env.grant,))
        require(grant and grant["attempt_id"] == env.attempt and grant["agent_id"] == agent["id"]
                and grant["action"] == env.action, "INVALID_GRANT")
        claims = {k: grant[k] for k in ("id", "attempt_id", "agent_id", "action", "expires_at")}
        require(verify(self.signer.public_key, canonical(claims), grant["signature"]), "INVALID_GRANT_SIGNATURE")
        require(not grant["revoked"], "GRANT_REVOKED")
        require(grant["expires_at"] >= int(time.time()), "GRANT_EXPIRED")
        return task, attempt

    def _submit(self, agent, env):
        task, _ = self._bound(agent, env, "RUNNING", "provider")
        fields(env.body, ("artifact",))
        artifact = env.body["artifact"]
        errors = shape_errors(artifact)
        if errors:
            # Reject at the data boundary; never forward malformed data or award a receipt.
            self.store.execute("UPDATE attempts SET state='REJECTED_SCHEMA',errors=? WHERE id=?",
                               (encode(errors), env.attempt))
            self.store.execute("UPDATE tasks SET state='RETRY' WHERE id=?", (env.task,))
            self.store.execute("UPDATE grants SET revoked=1 WHERE attempt_id=?", (env.attempt,))
            # No verifier-issued receipt: reputation unchanged; provider excluded for this task.
            self.store.event(agent["id"], env.action, "SCHEMA_REJECTED", {"errors": errors}, env.task)
            raise Reject("INVALID_ARTIFACT_SCHEMA")
        artifact_hash = digest(artifact)
        self.store.execute("UPDATE attempts SET state='SUBMITTED',artifact=?,artifact_hash=? WHERE id=?",
                           (encode(artifact), artifact_hash, env.attempt))
        self.store.execute("UPDATE tasks SET state='SUBMITTED' WHERE id=?", (env.task,))
        self.store.execute("UPDATE grants SET revoked=1 WHERE id=?", (env.grant,))
        return {"artifact": artifact, "artifact_hash": artifact_hash,
                "log": {"artifact_hash": artifact_hash}}

    def _audit(self, agent, env):
        task, attempt = self._bound(agent, env, "SUBMITTED", "auditor")
        fields(env.body, ("artifact_hash", "errors"))
        require(env.body["artifact_hash"] == attempt["artifact_hash"], "ARTIFACT_MISMATCH")
        # Recompute deterministic checks at the trusted receipt boundary.
        errors = verify_pack(decode(attempt["artifact"]), decode(task["summary"]))
        require(env.body["errors"] == errors, "AUDIT_MISMATCH")
        before = float(self.score(attempt["provider"])[0])
        verdict = "REJECTED" if errors else "ACCEPTED"
        receipt = {"attempt_id": env.attempt, "provider": attempt["provider"], "auditor": agent["id"],
                   "verdict": verdict, "artifact_hash": attempt["artifact_hash"], "reasons": errors,
                   "issued_at": int(time.time())}
        receipt["signature"] = self.signer.sign_bytes(canonical(receipt))
        self.store.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?)",
                           (env.attempt, receipt["provider"], receipt["auditor"], verdict,
                            receipt["artifact_hash"], encode(errors), receipt["issued_at"], receipt["signature"]))
        self.store.execute("UPDATE attempts SET state=?,errors=? WHERE id=?",
                           (verdict, encode(errors), env.attempt))
        self.store.execute("UPDATE tasks SET state=?,result=? WHERE id=?",
                           ("RETRY" if errors else "COMPLETE", None if errors else attempt["artifact"], env.task))
        self.store.execute("UPDATE grants SET revoked=1 WHERE attempt_id=?", (env.attempt,))
        after = float(self.score(attempt["provider"])[0])
        return {"receipt": receipt, "log": {"verdict": verdict, "errors": errors,
                                              "score_before": before, "score_after": after}}

    def _review(self, agent, env):
        fields(env.body, ("target", "rating"))
        require(not env.grant, "UNEXPECTED_BINDING")
        require(type(env.body["rating"]) is int and 1 <= env.body["rating"] <= 5, "INVALID_RATING")
        receipt = self.store.one("SELECT * FROM receipts WHERE attempt_id=?", (env.attempt,))
        require(receipt and receipt["verdict"] == "ACCEPTED", "UNVERIFIED_INTERACTION")
        attempt = self.store.one("SELECT * FROM attempts WHERE id=?", (env.attempt,))
        task = self._task(env)
        require(attempt["task_id"] == task["id"] and task["requester"] == agent["id"], "NOT_REQUESTER")
        require(receipt["provider"] == env.body["target"], "WRONG_REVIEW_TARGET")
        require(self.store.one("SELECT * FROM reviews WHERE attempt_id=?", (env.attempt,)) is None,
                "DUPLICATE_REVIEW")
        self.store.execute("INSERT INTO reviews VALUES(?,?,?,?)",
                           (env.attempt, agent["id"], receipt["provider"], env.body["rating"]))
        return {"log": {"informational_only": True}}

    def stop(self, task_id):
        """Human operator control. No claim that remote computation physically stopped."""
        with self.store.lock, self.store.db:
            task = self.store.one("SELECT * FROM tasks WHERE id=?", (task_id,))
            if not task or task["state"] in {"COMPLETE", "FAILED", "CANCELLED"}:
                return {"ok": False, "code": "NOT_STOPPABLE"}
            self.store.execute("UPDATE tasks SET state='CANCELLED' WHERE id=?", (task_id,))
            self.store.execute("UPDATE grants SET revoked=1 WHERE attempt_id IN (SELECT id FROM attempts WHERE task_id=?)", (task_id,))
            self.store.execute("UPDATE attempts SET state='CANCELLED' WHERE task_id=? AND state IN ('RUNNING','SUBMITTED')", (task_id,))
            self.store.event("human", "STOP", "TASK_CANCELLED",
                             {"all_live_grants_revoked": True}, task_id)
            return {"ok": True, "code": "TASK_CANCELLED"}

    def snapshot(self):
        with self.store.lock:
            agents = self.store.all("SELECT id,owner_id,name,capabilities,scopes,active FROM agents")
            for a in agents:
                value, success, failure = self.score(a["id"])
                a.update(score=float(value), successes=success, failures=failure)
                for key in ("capabilities", "scopes"):
                    a[key] = decode(a[key])
            tasks = self.store.all("SELECT * FROM tasks")
            for t in tasks:
                t["summary"] = decode(t["summary"])
                if t["result"]:
                    t["result"] = decode(t["result"])
            events = self.store.all("SELECT * FROM events ORDER BY seq")
            for e in events:
                e["detail"] = decode(e["detail"])
            attempts = self.store.all("SELECT id,task_id,provider,auditor,state,artifact_hash,errors FROM attempts")
            for a in attempts:
                a["errors"] = decode(a["errors"]) if a["errors"] else []
            receipts = self.store.all("SELECT * FROM receipts")
            for r in receipts:
                r["reasons"] = decode(r["reasons"])
            return {"agents": agents, "tasks": tasks, "attempts": attempts, "receipts": receipts,
                    "events": events, "receipt_public_key": self.signer.public_key,
                    "receipt_count": self.store.one("SELECT count(*) AS n FROM receipts")["n"]}
