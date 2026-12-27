# Code walkthrough for a live explanation

## Follow one task

1. **`agents.py / DistrictAgent.create`**: build the class dataset locally, aggregate the fraction mastery counts, sign a request to the gateway.
2. **`education.py / make_dataset, aggregate`**: deterministic synthetic generator; mastery ≥70; choose minimum mastery fraction; lexical tie-break. The gateway independently rebuilds the fixture.
3. **`crypto.py / Identity.seal, Envelope.message`**: SHA-256 over canonical JSON body, Ed25519 signature over identity/recipient/action/task/attempt/grant/nonce/time. Private key stays in memory. The signed body hash prevents content substitution.
4. **`gateway.py / handle`**: timestamp, nonce, signature, recipient, replay, role scope, dispatch. All agent mutations and STOP serialized under one SQLite transaction lock.
5. **`gateway.py / _discover`**: filter active scoped vendors, require distinct owner and score ≥0.5, exclude attempted provider; rank score descending, agent ID tie-break. Assign independent auditor and create signed 120-second grants (separate provider/auditor actions).
6. **`education.py / build_pack`**: deterministic seeded exercise generation based on actual weakest skill and provider. It produces exact rational answers and validates schema; no canned answer or arbitrary expression execution.
7. **`gateway.py / _submit`**: verify task/attempt/provider/grant bindings, expiration, signature and revocation. Reject malformed fields before auditor exposure; safe retry. Accepted typed artifact gets content hash.
8. **`agents.py / AuditorAgent.audit`**: independently run exact checks and sign observed errors. Gateway recomputes to reject forged audits.
9. **`gateway.py / _audit`**: insert one signed receipt per attempt, update task status, revoke grants. Score is calculated from actual receipts (not a stored mutable popularity value). Failed work triggers rediscovery.
10. **`gateway.py / stop`**: cancel task, revoke live grants and mark pending attempts cancelled. Late signed requests fail before accepting a result/receipt.
11. **`attacks.py`**: actual local test scenarios; each creates a new network. Fake accounts cannot acquire positive trust from unearned reviews.

## Why the trust score behaves this way

New: (0+1)/(0+0+2) = 0.5. Two accepted jobs: 3/4 = 0.75. One rejected job next: 3/7 ≈ 0.429, now below the discovery threshold. The alternate vendor remains eligible. Rating spam changes no numerator or denominator. A rejected spoof cannot be attributed to the impersonated agent.

Schema-invalid work ends the attempt and excludes its provider from this task; no independent audit occurred, so no signed reputation receipt is minted. This is an intentionally conservative boundary.

## Live-edit practice (do personally, without AI)

In a scratch copy, replace the mastery score threshold 70 with 75 in `education.aggregate`, explain how it changes counts and weakest-skill choice, rerun the six-fixture scenario and tests, and undo the edit. Or change the trust failure multiplier 3 to 4, predict 3/8 after two successes and one failure, and run the bad-work scenario. Explain why the failure test remains deterministic. Do not imply this practice already happened.

## Boundaries

In-process simulation rather than a real decentralized cloud network; local operator controls approved owner identities. Ed25519 proves key ownership, not organization legitimacy. Signed hashes prove integrity; the independent data comparison proves fixture fidelity. One-day demo doesn't measure real classroom outcomes. Review all functions yourself before explaining them.
