# Research-to-design map

These sources motivate decisions, not claims of faithful full implementations.

| Source | Applied decision |
|---|---|
| [A Novel Zero-Trust Identity Framework for Agentic AI](https://arxiv.org/abs/2505.19301) | Identity authentication and fine-grained grants across owner boundaries; deny by default. |
| [NANDA Index / Verified AgentFacts](https://arxiv.org/abs/2507.14263) | Discovery based on verified capability/owner and active status, revocable grants. No claim of complete NANDA/A2A protocol support. |
| [Sybil-Resistant Service Discovery for Agent Economies](https://arxiv.org/abs/2510.27554) | Receipt-backed work ranking instead of raw popularity; reject unauthenticated/unearned ratings. |
| [Douceur, The Sybil Attack (2002)](https://www.microsoft.com/en-us/research/publication/the-sybil-attack/) | Public-key identities alone are not Sybil resistance: operator approves owners, with residual multi-owner/legitimate-task risk. |
| [Kamvar et al., EigenTrust (2003)](https://doi.org/10.1145/775152.775242) | Untrusted ratings require care; choose simple verified receipt score instead of implementing EigenTrust. |
| [Multi-Agent Security Tax](https://arxiv.org/abs/2502.19145) | Keep narrowly scoped deterministic verification at boundary; no extra inference services. |
| [Secret Collusion among AI Agents (arXiv:2402.07510)](https://arxiv.org/abs/2402.07510) | Workers cannot select auditors; typed artifact schema and exact objective checks rather than natural-language approval. |

Important: this local prototype has centralized approval and a trusted gateway. It is not trustless or production secure. Cryptographic signatures authenticate bytes; validation independently checks meaning. Reputation reflects objectively verified successful work, not a graph algorithm or comprehensive defense against fraud.
