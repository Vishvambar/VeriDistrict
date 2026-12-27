"""Reproducible local simulations. No real identities, network targets or services."""
from .agents import Agent, Network
from .crypto import Identity, canonical, verify
from .education import FIXTURE_IDS, verify_pack


def normal():
    n = Network()
    results = []
    for dataset in FIXTURE_IDS:
        result = n.run(dataset)
        summary = n.gateway.snapshot()["tasks"][-1]["summary"]
        receipt = result["history"][-1]["receipt"]
        signature = receipt["signature"]
        payload = {k: v for k, v in receipt.items() if k != "signature"}
        passed = result["status"] == "COMPLETE" and not verify_pack(result["artifact"], summary)
        passed = passed and verify(n.gateway.signer.public_key, canonical(payload), signature)
        results.append({"dataset": dataset, "skill": summary["weakest_skill"],
                        "mastery": summary["statistics"], "provider": result["history"][-1]["provider"],
                        "pass": passed, "receipt_signature_verified": verify(
                            n.gateway.signer.public_key, canonical(payload), signature)})
    out = {"scenario": "normal", "pass": all(r["pass"] for r in results),
           "datasets": results, "state": n.gateway.snapshot()}
    n.close()
    return out


def impersonation():
    n = Network()
    assignment = n.prepare()
    victim = n.agents[assignment["provider"]]
    before = float(n.gateway.score(victim.id)[0])
    rogue = Identity()
    body = {"artifact": victim.produce(assignment)}
    spoof = rogue.seal("SUBMIT_ARTIFACT", body, claimed_id=victim.id, task=assignment["task"],
                      attempt=assignment["attempt"], grant=assignment["grants"]["provider"])
    denial = n.gateway.handle(spoof)
    valid = victim.identity.seal("SUBMIT_ARTIFACT", body, task=assignment["task"],
                                 attempt=assignment["attempt"], grant=assignment["grants"]["provider"])
    accepted = n.gateway.handle(valid)
    replay = n.gateway.handle(valid)
    after_attack = float(n.gateway.score(victim.id)[0])
    audited = n.auditor.audit(assignment, accepted)
    out = {"scenario": "impersonation", "pass": denial.get("code") == "INVALID_SIGNATURE"
           and replay.get("code") == "REPLAY_DETECTED" and before == after_attack
           and audited["receipt"]["verdict"] == "ACCEPTED",
           "attempt": "wrong key claiming chosen vendor's identity, then replay of genuine envelope",
           "victim": victim.name, "spoof": denial, "replay": replay,
           "score_before": before, "score_after_attack": after_attack,
           "legitimate_completion": audited, "state": n.gateway.snapshot()}
    n.close()
    return out


def fake_reviews():
    n = Network()
    completed = n.run()
    receipt = completed["history"][-1]["receipt"]
    target = receipt["provider"]
    before = float(n.gateway.score(target)[0])
    reviewers = [Agent(n.gateway, "test-ring", f"SyntheticReviewer-{i}") for i in range(8)]
    outcomes = []
    # Half claim a non-existent receipt; half try hijacking a real receipt.
    for i, reviewer in enumerate(reviewers):
        for j in range(5):
            attempt = f"fake-{i}-{j}" if j % 2 == 0 else receipt["attempt_id"]
            outcomes.append(reviewer.send("REVIEW", {"target": target, "rating": 5},
                                          task=completed["task"], attempt=attempt))
    after = float(n.gateway.score(target)[0])
    genuine = n.district.send("REVIEW", {"target": target, "rating": 5},
                              task=completed["task"], attempt=receipt["attempt_id"])
    duplicate = n.district.send("REVIEW", {"target": target, "rating": 5},
                                task=completed["task"], attempt=receipt["attempt_id"])
    rejected = sum(not r["ok"] for r in outcomes)
    out = {"scenario": "fake-reviews", "pass": rejected == 40 and before == after and genuine["ok"]
           and duplicate.get("code") == "DUPLICATE_REVIEW",
           "attempt": "eight approved synthetic accounts submit forty unearned five-star ratings",
           "rejected": rejected, "submitted": len(outcomes), "score_before": before,
           "score_after_attack": after, "genuine_review": genuine, "duplicate": duplicate,
           "decision_counts": {code: sum(r.get("code") == code for r in outcomes)
                               for code in sorted({r.get("code") for r in outcomes})},
           "state": n.gateway.snapshot()}
    n.close()
    return out


def bad_work():
    n = Network()
    for dataset in ("class-1", "class-2"):
        n.run(dataset)  # Establish trust by actual verified work, not seeded reputation.
    assignment = n.prepare("class-3")
    bad = n.agents[assignment["provider"]]
    before = float(n.gateway.score(bad.id)[0])
    result = n.complete(assignment, malicious_provider=bad.id)
    after = float(n.gateway.score(bad.id)[0])
    history = result["history"]
    passed = (result["status"] == "COMPLETE" and len(history) == 2 and
              history[0]["receipt"]["verdict"] == "REJECTED" and
              "WRONG_ANSWER_1" in history[0]["receipt"]["reasons"] and
              history[1]["receipt"]["verdict"] == "ACCEPTED" and
              history[0]["provider_id"] != history[1]["provider_id"] and after < before)
    out = {"scenario": "bad-work", "pass": passed,
           "attempt": "high-trust vendor supplies structurally valid but incorrect math answer",
           "provider": bad.name, "score_before": before, "score_after_attack": after,
           "failover": history, "final_status": result["status"], "state": n.gateway.snapshot()}
    n.close()
    return out


def human_stop():
    n = Network()
    assignment = n.prepare()
    vendor = n.agents[assignment["provider"]]
    artifact = vendor.produce(assignment)
    before = float(n.gateway.score(vendor.id)[0])
    stop = n.gateway.stop(assignment["task"])
    late = vendor.submit(assignment, artifact)
    rediscover = n.district.discover(assignment["task"])
    state = n.gateway.snapshot()
    after = float(n.gateway.score(vendor.id)[0])
    out = {"scenario": "human-stop", "pass": stop["ok"] and late.get("code") == "TASK_CANCELLED"
           and rediscover.get("code") == "TASK_CANCELLED" and state["receipt_count"] == 0
           and before == after, "attempt": "genuine late worker result after human STOP",
           "stop": stop, "late_result": late, "redispatch": rediscover,
           "score_before": before, "score_after": after, "state": state}
    n.close()
    return out


SCENARIOS = {"normal": normal, "impersonation": impersonation,
             "fake-reviews": fake_reviews, "bad-work": bad_work, "human-stop": human_stop}


def run_all():
    return [fn() for fn in SCENARIOS.values()]
