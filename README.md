# VeriDistrict

Four local agents use class results to create and independently verify fraction exercises.

**[▶ Watch the demo (1:56)](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)**

[![VeriDistrict demo](docs/media/demo-preview.jpg)](https://raw.githubusercontent.com/Vishvambar/VeriDistrict/main/docs/media/VeriDistrict_Demo_Final.mp4)

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m veridistrict serve
```

[Open the dashboard](http://127.0.0.1:8765) · No API key required

<details>
<summary>Optional AI demo and tests</summary>

For the AI demo, run Ollama locally with `qwen2.5:1.5b`.

```bash
python -m veridistrict llm-demo --dataset class-5 --json
python -m unittest discover -s tests
python -m veridistrict run-all
```

</details>

[Project report](docs/ONE_PAGE_REPORT.md) · [61 tests passed](evidence/reflection_tests.txt) · [5/5 scenarios passed](evidence/reflection_scenarios.txt)
