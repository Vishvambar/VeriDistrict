"""Four autonomous, narrowly scoped local engines and a task orchestrator."""
from copy import deepcopy

from .crypto import Identity
from .education import aggregate, build_pack, make_dataset, verify_pack
from .gateway import Gateway


class Agent:
    def __init__(self, gateway, owner, name):
        self.gateway = gateway
        self.owner = owner
        self.name = name
        self.identity = Identity()
        self.id = self.identity.agent_id
        gateway.enroll(self.identity, owner, name)

    def send(self, action, body, **binding):
        return self.gateway.handle(self.identity.seal(action, body, **binding))


class DistrictAgent(Agent):
    def create(self, dataset):
        summary = aggregate(dataset, make_dataset(dataset))
        return self.send("CREATE_TASK", {"dataset_id": dataset, "summary": summary})

    def discover(self, task):
        return self.send("DISCOVER", {}, task=task)


class VendorAgent(Agent):
    def produce(self, assignment, malicious=False, *, planner=None):
        # This engine receives only an anonymized aggregate. No student rows.
        if planner is not None and not malicious:
            def active():
                # Skip unnecessary inference after STOP. Signed submission remains authoritative.
                store = self.gateway.store
                with store.lock:
                    return bool(store.one("SELECT 1 FROM attempts WHERE id=? AND state='RUNNING'",
                                          (assignment["attempt"],)))

            return planner.plan(assignment["summary"], self.owner, active=active)
        artifact = build_pack(assignment["summary"], self.owner)
        if malicious:
            # Only enabled by the explicit synthetic attack harness.
            artifact = deepcopy(artifact)
            artifact["exercises"][0]["answer"] = {"n": 999, "d": 1}
        return artifact

    def submit(self, assignment, artifact):
        return self.send("SUBMIT_ARTIFACT", {"artifact": artifact}, task=assignment["task"],
                         attempt=assignment["attempt"], grant=assignment["grants"]["provider"])


class AuditorAgent(Agent):
    def audit(self, assignment, submission):
        errors = verify_pack(submission["artifact"], assignment["summary"])
        return self.send("AUDIT", {"artifact_hash": submission["artifact_hash"], "errors": errors},
                         task=assignment["task"], attempt=assignment["attempt"],
                         grant=assignment["grants"]["auditor"])


class Network:
    def __init__(self):
        self.gateway = Gateway()
        self.district = DistrictAgent(self.gateway, "district", "RosterGap")
        self.vendors = [VendorAgent(self.gateway, "mathcraft", "MathCraft"),
                        VendorAgent(self.gateway, "quickprep", "QuickPrep")]
        self.auditor = AuditorAgent(self.gateway, "board", "ComplianceAudit")
        self.agents = {a.id: a for a in [self.district, *self.vendors, self.auditor]}

    def prepare(self, dataset="class-1"):
        request = self.district.create(dataset)
        if not request["ok"]:
            return request
        return self.district.discover(request["task"])

    def complete(self, assignment, malicious_provider=None, *, planner=None):
        """Execute selected worker, assigned independent audit and bounded failover."""
        history = []
        if not assignment.get("ok") or "provider" not in assignment:
            return {"status": assignment.get("code", "FAILED"), "history": history,
                    "task": assignment.get("task")}
        task = assignment["task"]
        while assignment.get("ok") and "provider" in assignment:
            provider = self.agents[assignment["provider"]]
            auditor = self.agents[assignment["auditor"]]
            artifact = provider.produce(assignment, malicious=provider.id == malicious_provider,
                                        planner=planner if malicious_provider is None else None)
            planner = None  # Any failover uses the offline generator.
            submitted = provider.submit(assignment, artifact)
            if not submitted["ok"]:
                if submitted["code"] == "INVALID_ARTIFACT_SCHEMA":
                    assignment = self.district.discover(task)
                    continue
                return {"status": submitted["code"], "task": task, "history": history}
            audited = auditor.audit(assignment, submitted)
            if not audited["ok"]:
                return {"status": audited["code"], "task": task, "history": history}
            history.append({"provider": provider.name, "provider_id": provider.id,
                            "auditor": auditor.name, **audited})
            if audited["receipt"]["verdict"] == "ACCEPTED":
                return {"status": "COMPLETE", "task": task, "history": history, "artifact": artifact}
            assignment = self.district.discover(task)
        return {"status": assignment.get("code", "FAILED"), "task": task, "history": history}

    def run(self, dataset="class-1", malicious_provider=None):
        return self.complete(self.prepare(dataset), malicious_provider)

    def close(self):
        self.gateway.store.close()
