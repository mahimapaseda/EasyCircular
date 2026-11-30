# Summary evaluation gold set

Human-curated reference summaries live in [`ai-service/training/fewshot/`](../../ai-service/training/fewshot/). Those JSON files are the Phase 5 gold set (circular identity, purpose, requirements, dates, and action items).

EasyCircular can import PDFs from the official catalog. ROUGE scores measure overlap with these gold briefs, not legal correctness. Always treat the original circular as the legal source.

## Run ROUGE

From the repo root, with the AI service virtualenv active:

```bash
npm run evaluate:rouge
```

Writes [`rouge-report.json`](./rouge-report.json). Score the local LLM with leave-one-out few-shot (own gold excluded from the prompt):

```bash
python scripts/evaluate_rouge.py --llm --provider ollama --out docs/evaluation/rouge-report-llm.json
```

That writes [`rouge-report-llm.json`](./rouge-report-llm.json) without overwriting the fallback report. `--provider ollama` overrides `ai-service/.env` so circular text stays on the host.

| File | Circular |
|------|----------|
| `10-2026.json` | Collective Circles / drug-free schools |
| `12-2026.json` | Financial Regulation 135 delegation |
| `15-2026.json` | Vesak Week 2570 |
| `23-2026.json` | SLEAS service registers / annexure |
| `44-2006i.json` | Amendment circular |
| `44-2025.json` | Duty hours |

These are helper scores. Always treat the original PDF as the legal source.

## Human factual-accuracy check

ROUGE does not say whether a summary is true. [`scripts/factcheck.py`](../../scripts/factcheck.py) has annotators judge every summary statement against the source excerpt the system was given.

1. Save the summaries being judged (the fallback run is deterministic; the LLM run is not, so keep its output):

   ```bash
   python scripts/evaluate_rouge.py --save-summaries --out docs/evaluation/factcheck/run-fallback.json
   python scripts/evaluate_rouge.py --llm --provider ollama --save-summaries --out docs/evaluation/factcheck/run-llm.json
   ```

2. Build one workbook per annotator (needs `openpyxl`):

   ```bash
   python scripts/factcheck.py build --annotators A B C
   ```

   Statements from both systems are merged and shuffled per circular, so annotators cannot tell which system wrote them. Send each person only their `sheets/annotator-*.xlsx`; `key.json` maps statements back to systems and must not be shared.

3. Each annotator labels every statement independently as Supported, Partially supported, Not in source, or Contradicts source, with an error type for the last two.

4. Put the filled workbooks back in `factcheck/sheets/` and score them:

   ```bash
   python scripts/factcheck.py score
   ```

   Writes `factcheck/factcheck-report.json`: per system, the share of supported statements and of summaries with no unsupported fact, error types, LLM errors the guardrails caught or missed, and pairwise Cohen's kappa (plus Fleiss' kappa for three or more annotators). Consensus is the majority label, with ties going to the more severe label.
