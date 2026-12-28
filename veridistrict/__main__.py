"""Local CLI entry point."""
import argparse
import json
from time import monotonic

from .attacks import SCENARIOS, run_all
from .education import FIXTURE_IDS, target_stats


def llm_demo(dataset, as_json):
    from .agents import Network
    from .crypto import canonical, digest, verify
    from .planner import LocalPlanner, MODEL

    start = monotonic()
    network = Network()
    try:
        assignment = network.prepare(dataset)
        if "provider" not in assignment:
            print(json.dumps({"status": assignment["code"]}))
            return 1
        planner = LocalPlanner()
        result = network.complete(assignment, planner=planner)
        summary = assignment["summary"]
        report = {"vendor": assignment["log"]["selected"],
                  "target": {**target_stats(summary), "class_size": summary["class_size"]},
                  "model": MODEL, "mode": planner.mode, "reason": planner.reason,
                  "planner_attempts": planner.attempts,
                  "status": result["status"], "elapsed_seconds": round(monotonic() - start, 3)}
        if result["status"] == "COMPLETE":
            final = result["history"][-1]
            if len(result["history"]) > 1 or final["provider_id"] != assignment["provider"]:
                report.update(mode="fallback", reason="offline failover", vendor=final["provider"])
            receipt = final["receipt"].copy()
            signature = receipt.pop("signature")
            key = network.gateway.signer.public_key
            pack = result["artifact"]
            valid = (verify(key, canonical(receipt), signature)
                     and receipt["artifact_hash"] == digest(pack))
            report.update(auditor=final["auditor"], verdict=receipt["verdict"], receipt_valid=valid,
                          pairs=[[e["left"]["n"], e["left"]["d"], e["right"]["n"], e["right"]["d"]]
                                 for e in pack["exercises"]])
            if as_json:
                report.update(artifact=pack, receipt=final["receipt"], receipt_public_key=key)
        print(json.dumps(report, indent=2 if as_json else None))
        return 0 if report.get("receipt_valid") and report["verdict"] == "ACCEPTED" else 1
    finally:
        network.close()


def main():
    parser = argparse.ArgumentParser(description="VeriDistrict: synthetic cross-owner AI agent exchange")
    parser.add_argument("command", choices=["run-all", "serve", "llm-demo", *SCENARIOS])
    parser.add_argument("--json", action="store_true", help="write complete observed evidence as JSON")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--dataset", choices=FIXTURE_IDS, default="class-1")
    args = parser.parse_args()
    if args.command == "llm-demo":
        return llm_demo(args.dataset, args.json)
    if args.command == "serve":
        from .ui import serve
        serve(args.port)
        return 0
    results = run_all() if args.command == "run-all" else [SCENARIOS[args.command]()]
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['scenario']}")
            if r["scenario"] == "normal":
                for d in r["datasets"]:
                    print(f"      {d['dataset']}: {d['skill']} / {d['provider']} / signed receipt")
            elif r["scenario"] == "impersonation":
                print(f"      {r['spoof']['code']}, {r['replay']['code']}; victim trust {r['score_before']:.3f} -> {r['score_after_attack']:.3f}")
            elif r["scenario"] == "fake-reviews":
                print(f"      {r['rejected']}/{r['submitted']} rejected; trust {r['score_before']:.3f} -> {r['score_after_attack']:.3f}")
            elif r["scenario"] == "bad-work":
                print(f"      {r['provider']} trust {r['score_before']:.3f} -> {r['score_after_attack']:.3f}")
                print("      " + " -> ".join(h["provider"] + ": " + h["receipt"]["verdict"] for h in r["failover"]))
            elif r["scenario"] == "human-stop":
                print(f"      late result: {r['late_result']['code']}; no receipt")
        print(f"\n{sum(r['pass'] for r in results)}/{len(results)} scenario gates passed.")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
