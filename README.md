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

Dashboard: **http://127.0.0.1:8765**. Start & discover creates an actual assignment; Generate & audit finishes it. Try late result requires STOP and leaves active work pending. After STOP, try the late result to verify revocation or start a fresh task. Separate scenario buttons execute real isolated attack simulations.

## Optional local planning (V2)

The dashboard, attacks and default commands run offline without a model. For the CLI demo, use an existing local Ollama installation with `qwen2.5:1.5b` installed. If needed, start the service in a separate terminal.

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

```bash
python -m veridistrict llm-demo --dataset class-1
python -m veridistrict llm-demo --dataset class-3 --json
```

Discovery selects either vendor. In `planner.py`, `request_plan` sends only the weakest skill, mastery counts and class size as task data to loopback Ollama. The rubric asks Qwen for five progressively harder exercises suited to mastery and operation. Both drafts use the same JSON schema. `parse_pairs` checks integers 1–12 and uniqueness after reduction. Each row `[a,b,c,d]` means a/b and c/d. Python's `pack_from_pairs` supplies the operation, exact answers and lesson fields. The vendor signs the submission. ComplianceAudit and the gateway independently check the pack. The model has no role in access, ranking or verdicts.

Check `mode` before presenting results. Only `llm` means model operands were used. A service failure, exhausted budget or invalid final draft gives `fallback` with a reason and the original offline generator. Either can earn an accepted receipt. `--json` includes the pack, signed receipt and public key. The receipt binds the artifact, without certifying model authorship or teaching quality.

### Bounded reflection

The CLI reports each draft under `planner_attempts`. If the generated JSON or operands fail local validation, Qwen gets one correction request with the specific error, such as the positions and simplified values of a duplicate. Feedback contains only locally generated labels and checked numbers. Both calls share one 40-second deadline. No raw response enters the gateway log.

Only the resulting pack goes to signed submission. Transport failure, STOP, submission rejection and audit failure never trigger reflection. STOP blocks late submissions even if inference is still running. Malicious scenarios retain their original penalties and deterministic failover.

[61 tests](evidence/reflection_tests.txt) and [5/5 scenarios](evidence/reflection_scenarios.txt) passed, including separate checks for a valid first draft, a corrected draft, a second failure, timeout and STOP between calls.

[Six live Qwen runs](evidence/reflection_live.json) on 28 December 2026 produced six accepted packs with verified receipts. Classes 5 and 6 received the same final pairs despite different mastery counts. Difficulty is guidance, and arithmetic checks cannot establish educational suitability.

| Fixture | First draft | Revision | Submitted source | Seconds |
|---|---|---|---|---:|
| class-1 | Duplicate | Duplicate | Offline fallback | 16.497 |
| class-2 | Valid | Skipped | Qwen | 10.897 |
| class-3 | Valid | Skipped | Qwen | 11.153 |
| class-4 | Valid | Skipped | Qwen | 9.388 |
| class-5 | Duplicate | Valid | Qwen | 22.984 |
| class-6 | Duplicate | Valid | Qwen | 25.616 |

Run `python -m veridistrict llm-demo --dataset class-5 --json` to inspect the draft outcomes and final receipt. Outputs can vary between runs.

### Earlier V2 baseline on 28 December 2026 (before reflection)

[53 tests](evidence/v2_tests.txt) and [5/5 scenario gates](evidence/v2_scenarios.txt) passed. The [four live runs](evidence/v2_live.json) used the command below with an already loaded model. Both vendors won discovery. All four receipts and artifact hashes verified.

```bash
for n in 1 2 3 4; do python -m veridistrict llm-demo --dataset class-$n --json; done
```

| Fixture | Vendor | Seconds | Operand source | Audit |
|---|---|---:|---|---|
| class-1 | QuickPrep | 11.455 | llm | ACCEPTED |
| class-2 | MathCraft | 10.077 | llm | ACCEPTED |
| class-3 | MathCraft | 11.188 | llm | ACCEPTED |
| class-4 | QuickPrep | 16.048 | fallback (duplicate pair) | ACCEPTED |

An earlier cold start timed out after 40.048 seconds. With Ollama stopped, class-1 completed in 0.053 seconds using fallback. Model output can repeat across skills or miss difficulty guidance. Classes 1 and 3 shared operands, and class-2 included a negative result. Review exercises before classroom use.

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
- V1 [Recorded test results](evidence/test_results.txt) · [Scenario output](evidence/scenario_console.txt) · [Detailed actual run](evidence/scenario_results.json).
- [One-page report draft](docs/ONE_PAGE_REPORT.md) · [Code walkthrough](docs/CODE_WALKTHROUGH.md) · [Research notes](docs/RESEARCH.md) · [Demo/review checklist](docs/DEMO_CHECKLIST.md).

**Limits:** This is a permissioned, single-machine prototype. Trust depends on the local operator and authoritative synthetic dataset. It does not resist an attacker who obtains multiple genuinely approved organization identities and completes legitimate tasks, compromise of the gateway/private key, or low-quality pedagogy that passes exact arithmetic. No durable distributed state, full A2A interoperability, production privacy/compliance certification or external identity service.

AI assistance is explicitly disclosed in the report. The candidate must review the implementation, perform the live-edit practice, and record/submit personally.
