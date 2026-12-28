# VeriDistrict

Four local agents turn synthetic class results into five targeted fraction exercises. The district selects a vendor by capability and verified reputation. An independent auditor checks every answer before the gateway signs the receipt.

**[▶ Watch the demo · 1:56](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)** · [Download MP4](https://github.com/Vishvambar/VeriDistrict/raw/refs/heads/main/docs/media/VeriDistrict_Demo_Final.mp4?download=1) · 720p · English captions

[![Watch VeriDistrict select MathCraft and assign ComplianceAudit](docs/media/demo-preview.jpg)](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)

## Quick start

The default workflow runs offline after installation. No API key or model is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m veridistrict serve
```

Open the [dashboard](http://127.0.0.1:8765). Select **Start & discover**, then **Generate & audit**. To test cancellation, start another task, select **STOP**, then **Try late result**.

## Optional local AI

With Ollama running locally and `qwen2.5:1.5b` installed, run the following command in an activated environment.

```bash
python -m veridistrict llm-demo --dataset class-5 --json
```

Qwen proposes operands using only class-level statistics. Python checks the pairs and calculates exact answers. One revision is allowed within a shared 40-second limit. The output reports `llm` for model choices or `fallback` for offline generation.

## Verification

```bash
python -m unittest discover -s tests
python -m veridistrict run-all
```

[61 tests passed](evidence/reflection_tests.txt) · [5/5 scenarios passed](evidence/reflection_scenarios.txt) · [Live AI results](evidence/reflection_live.json)

[Design report and AI disclosure](docs/ONE_PAGE_REPORT.md) · [Code walkthrough](docs/CODE_WALKTHROUGH.md)
