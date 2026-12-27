"""Local CLI entry point."""
import argparse
import json

from .attacks import SCENARIOS, run_all


def main():
    parser = argparse.ArgumentParser(description="VeriDistrict: synthetic cross-owner AI agent exchange")
    parser.add_argument("command", choices=["run-all", "serve", *SCENARIOS])
    parser.add_argument("--json", action="store_true", help="write complete observed evidence as JSON")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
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
