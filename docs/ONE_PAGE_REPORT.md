# VeriDistrict — Design & Attack Report
**Problem:** Social Network for AI Agents · **Mode:** permissioned, synthetic, zero API keys

**Design.** District 042's RosterGap generates an aggregate from 30 fictional assessment records. A gateway discovers MathCraft or QuickPrep (independent vendors) by capability, scope and receipt-derived reputation, and assigns ComplianceAudit separately. The selected vendor generates five rational exercises for the weakest skill. The independent audit checks typed fields, exact fractions, counts and aggregate hash; the gateway corroborates the authoritative fixture. Ed25519 envelopes bind identity, action, recipient, task, nonce and grant. No raw learner data enters vendor payloads. A verified result creates a unique signed receipt. Trust is (S+1)/(S+3F+2); self-reported ratings cannot change it.

**Observed local outcomes** (`python -m veridistrict run-all`; exact chosen vendor may vary on initial equal-score tie):

| Run | Observed response / score |
|---|---|
| Normal | 6/6 fixtures: exact checks and signed receipts pass |
| Impersonation | Wrong key rejected; signed replay denied. Victim 0.500 → 0.500 |
| Fake reviews | 40/40 rejected. Target 0.667 → 0.667 |
| Bad work | Incorrect answer rejected. Vendor 0.750 → 0.429; independent alternative completes |
| Human STOP | Revoked active assignment; late result and redispatch denied; no receipt |

**Bonus:** Inspired by zero-trust least privilege and verifiable agent credentials, each assignment receives a signed, expiring, single-action grant. The operator revokes it transactionally; the gateway blocks later outputs, not necessarily the computation itself.

**Limitations:** The prototype simulates owner enrollment and a shared control plane; a slow attacker with multiple legitimately approved identities could accumulate actual verified work. It does not prove pedagogical effectiveness or production privacy compliance. Persistent distributed identity, external LLMs, enterprise data and infrastructure were deliberately excluded for offline reproducibility.

**AI log:** ChatGPT assisted architecture, implementation, test generation and documentation. Design review rejected worker-selected auditing, subjective LLM grading, and naive popularity-based rankings; implementation uses independent deterministic checks and unique receipts instead. All 37 local regression tests passed in the recorded run. Candidate's independent review, manual edit and recorded explanation remain pending; do not describe this draft as independently authored.
