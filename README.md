# VeriDistrict

Four local agents turn synthetic class results into five targeted fraction exercises. The district selects a vendor by capability and verified reputation. An independent auditor checks every answer before the gateway signs the receipt.

**[▶ Watch the demo · 1:56](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)** · [Download MP4](https://github.com/Vishvambar/VeriDistrict/raw/refs/heads/main/docs/media/VeriDistrict_Demo_Final.mp4?download=1) · 720p · English captions

[![Watch VeriDistrict select MathCraft and assign ComplianceAudit](docs/media/demo-preview.jpg)](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)

## [Open the hosted scenario runner ↗](https://veridistrict.vercel.app/)

Run normal collaboration, impersonation, fake reviews, bad work with failover, or human STOP. Each request uses a fresh network and synthetic data. STOP demonstrates cancellation and a rejected late result within one run.

Hosted mode uses deterministic agents. Optional local LLM planning is not enabled on Vercel.

<details>
<summary>Hosted API and deployment</summary>

- [GET /api/health](https://veridistrict.vercel.app/api/health) reports the service status.
- `POST /api/scenario` accepts only JSON such as `{"scenario":"normal"}`. Valid names are `normal`, `impersonation`, `fake-reviews`, `bad-work` and `human-stop`. The response contains the actual run, gateway events and signed receipts.

After installing the requirements below, preview the hosted UI with `python -m flask --app app run`. To update production, sign in with the Vercel CLI, run `vercel link` from the repository root, select the existing `veridistrict` project and run `vercel deploy --prod`. The Flask function needs no external database, credentials or model service. The current deployment uses the CLI, so GitHub pushes alone do not publish updates.

</details>

## Local dashboard

The default workflow runs offline after installation. No API key or model is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m veridistrict serve
```

Open the [dashboard](http://127.0.0.1:8765). Select **Start & discover**, then **Generate & audit**. To test cancellation, start another task, select **STOP**, then **Try late result**.

## Optional local AI

Start Ollama with `ollama serve`. In a second terminal, activate the same Python environment and run these commands.

```bash
ollama pull qwen2.5:1.5b
python -m veridistrict llm-demo --dataset class-5 --json
```

Qwen proposes operands using only class-level statistics. Python checks the pairs and calculates exact answers. One revision is allowed within a shared 40-second limit. The output reports `llm` for model choices or `fallback` for offline generation.

## Verification

```bash
python -m unittest discover -s tests
python -m veridistrict run-all
```

[61 original tests](evidence/reflection_tests.txt) · [8 hosted tests](tests/test_hosted.py) · [5/5 scenarios passed](evidence/reflection_scenarios.txt) · [Live AI results](evidence/reflection_live.json)

[Design report and AI disclosure](docs/ONE_PAGE_REPORT.md) · [Code walkthrough](docs/CODE_WALKTHROUGH.md)
