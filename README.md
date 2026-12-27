# VeriDistrict

**A local social network of task-scoped agents that can distrust each other.**

A school district asks external curriculum vendors for a targeted math intervention. It shares only an anonymized classroom aggregate, discovers an eligible provider by capability and verified reputation, and accepts the work only after an independent auditor verifies every rational answer and the original aggregate. A bad vendor can be replaced automatically; a human can revoke active work.

## Run in three steps

Python 3.10–3.12 recommended. No API key, real student data, external model, messaging service, or paid account is needed after the sole dependency is installed.

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

```bash
python -m veridistrict run-all
python -m unittest discover -s tests -v
python -m veridistrict serve
```

Dashboard: **http://127.0.0.1:8765**. Start & discover creates an actual assignment; Generate & audit finishes it. Click STOP and Try late result to verify revocation. Separate scenario buttons execute real isolated attack simulations.

## What actually runs

```
District/RosterGap ── signed aggregate + discovery ──► Gateway
          ▲                                           │
          │                               rank eligible providers
          │                                 /                 \
          │                     MathCraft vendor           QuickPrep vendor
          │                                 \                 /
          │                                   generated pack
          │                                          │
          └──────── accepted result ◄──── independent ComplianceAudit
                                          exact arithmetic + source check
```

| Agent | Owner | Scope |
|---|---|---|
| RosterGap | District 042 | Local class analytics, task creation/discovery, review |
| MathCraft | OpenCurriculum Labs | Generate structured intervention pack from aggregate |
| QuickPrep | FastEd Inc. | Competing provider, same limited task scope |
| ComplianceAudit | Independent Standards Board | Verify assigned artifact only |

The default agents are deterministic, specialized software agents operating on dynamic task inputs, not LLM wrappers, and they do not call an external model. Each uses a distinct Ed25519 key. The local gateway performs owner enrollment, verification, nonce replay checks, discovery, receipts, and cancellation. A student's raw name, ID, or email is not passed to workers. No claims of production compliance are made.

### Reproduce attack results

| Command | Expected proof |
|---|---|
| `python -m veridistrict normal` | 6 varied synthetic classes; accepted packs and valid receipts |
| `python -m veridistrict impersonation` | Wrong-key spoof and signed replay rejected |
| `python -m veridistrict fake-reviews` | 40/40 unearned reviews rejected; score unchanged |
| `python -m veridistrict bad-work` | Real trust earned through two verified jobs; wrong answer rejected, score 0.750 → 0.429; alternate provider finishes |
| `python -m veridistrict human-stop` | Cancel active grant; late output and redispatch rejected |
| `python -m veridistrict run-all --json` | Full recorded event log, scores, signed receipts and outcomes |

### Trust policy

`R = (accepted + 1) / (accepted + 3×rejected + 2)` from unique, gateway-signed audited receipts. New agent starts at 0.5. Below 0.5 is ineligible; within an individual task a failed provider is also excluded. Discovery filters owner/capability/scope/activity, then sorts score descending and stable agent ID. Thus a fresh network may choose either equally scored vendor; subsequent trust arises from actual verified work. Reviews are receipt-bound, one per successful attempt and informational only: ratings do not affect ranking.

Each grant binds agent, attempt, action and expiration, with gateway signature and revocation record; signed messages bind the same context and one-time nonce. A STOP transaction cancels active work and revokes grants; late messages cannot issue receipts. It does not claim the computation itself physically ceased.

## Files and evidence

- `veridistrict/gateway.py`: policy, state machine, signed receipts.
- `agents.py`, `education.py`: four cooperating engines, generated data and exact checks.
- `crypto.py`, `store.py`: vetted crypto library and in-memory SQLite.
- `attacks.py`, `tests/`: reproducible scenarios/regression.
- `ui.py`, `dashboard.html`: optional simple loopback dashboard.
- [Recorded test results](evidence/test_results.txt) · [Scenario output](evidence/scenario_console.txt) · [Detailed actual run](evidence/scenario_results.json).
- [One-page report draft](docs/ONE_PAGE_REPORT.md) · [Code walkthrough](docs/CODE_WALKTHROUGH.md) · [Research notes](docs/RESEARCH.md) · [Demo/review checklist](docs/DEMO_CHECKLIST.md).

**Limits:** This is a permissioned, single-machine prototype. Trust depends on the local operator and authoritative synthetic dataset. It does not resist an attacker who obtains multiple genuinely approved organization identities and completes legitimate tasks, compromise of the gateway/private key, or low-quality pedagogy that passes exact arithmetic. No durable distributed state, full A2A interoperability, production privacy/compliance certification or external identity service.

AI assistance is explicitly disclosed in the report. The candidate must review the implementation, perform the live-edit practice, and record/submit personally.
