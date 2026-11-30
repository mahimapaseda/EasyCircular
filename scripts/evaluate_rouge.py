#!/usr/bin/env python3
"""ROUGE-1/2/L against human gold summaries in ai-service/training/fewshot.

Usage (from repo root, AI venv active):
    python scripts/evaluate_rouge.py
    python scripts/evaluate_rouge.py --llm --provider ollama --out docs/evaluation/rouge-report-llm.json
    npm run evaluate:rouge

LLM runs are leave-one-out: the circular being scored is removed from the
few-shot pool, so the model never sees its own reference summary.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "ai-service"
FEWSHOT_DIR = AI / "training" / "fewshot"
REPORT_PATH = ROOT / "docs" / "evaluation" / "rouge-report.json"

sys.path.insert(0, str(AI))


def _apply_provider_override(provider: str | None, model: str | None) -> None:
    """Set LLM env after dotenv so a local Ollama run does not use cloud keys."""
    if not provider:
        return
    os.environ["LLM_PROVIDER"] = provider
    if provider == "ollama":
        os.environ["OLLAMA_MODEL"] = model or os.environ.get("OLLAMA_MODEL") or "llama3.2:3b"
    elif model:
        os.environ["LLM_MODEL"] = model


def _import_summarize():
    from app import summarize as summarize_module
    from app.summarize import fallback_summarize, summarize_text

    return summarize_module, fallback_summarize, summarize_text


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def ngrams(tokens: list[str], n: int) -> list[tuple[str, ...]]:
    if n <= 0 or len(tokens) < n:
        return []
    return [tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)]


def f1(precision: float, recall: float) -> float:
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def rouge_n(candidate: str, reference: str, n: int) -> dict[str, float]:
    cand = ngrams(tokenize(candidate), n)
    ref = ngrams(tokenize(reference), n)
    if not cand or not ref:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    overlap = sum((Counter(cand) & Counter(ref)).values())
    precision = overlap / len(cand)
    recall = overlap / len(ref)
    return {"precision": precision, "recall": recall, "f1": f1(precision, recall)}


def lcs_length(a: list[str], b: list[str]) -> int:
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    for token in a:
        current = [0]
        for j, other in enumerate(b, start=1):
            if token == other:
                current.append(prev[j - 1] + 1)
            else:
                current.append(max(current[-1], prev[j]))
        prev = current
    return prev[-1]


def rouge_l(candidate: str, reference: str) -> dict[str, float]:
    cand = tokenize(candidate)
    ref = tokenize(reference)
    if not cand or not ref:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    overlap = lcs_length(cand, ref)
    precision = overlap / len(cand)
    recall = overlap / len(ref)
    return {"precision": precision, "recall": recall, "f1": f1(precision, recall)}


def summary_blob(payload: dict) -> str:
    parts = [str(payload.get("title") or "")]
    for section in payload.get("sections") or []:
        parts.append(str(section.get("heading") or ""))
        parts.append(str(section.get("content") or ""))
    parts.extend(str(item) for item in (payload.get("actionItems") or []))
    return "\n".join(parts)


def load_gold_examples() -> list[dict]:
    examples: list[dict] = []
    if not FEWSHOT_DIR.is_dir():
        return examples
    for path in sorted(FEWSHOT_DIR.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        gold = payload.get("gold")
        if not isinstance(gold, dict) or not payload.get("source_excerpt"):
            continue
        examples.append(payload)
    return examples


def _fallback_reason(llm_error: str | None) -> str | None:
    if not llm_error:
        return None
    if ": discarded LLM summary" in llm_error:
        return llm_error.split(":", 1)[0].strip()
    return "llm-error"


class _RecordingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def evaluate(
    *,
    use_llm: bool,
    summarize_module,
    fallback_summarize,
    summarize_text,
    save_summaries: bool = False,
) -> list[dict]:
    rows: list[dict] = []
    examples = load_gold_examples()
    full_pool = list(summarize_module._load_fewshot_examples()) if use_llm else []
    original_loader = summarize_module._load_fewshot_examples
    original_llm = summarize_module.llm_summarize
    drafts: list[dict] = []

    def recording_llm(*args, **kwargs):
        result = original_llm(*args, **kwargs)
        drafts.append(copy.deepcopy(result[0]))
        return result

    recorder = _RecordingHandler()
    summarize_logger = logging.getLogger("easycircular.ai.summarize")
    if save_summaries:
        summarize_module.llm_summarize = recording_llm
        summarize_logger.addHandler(recorder)
    try:
        for example in examples:
            text = str(example.get("source_excerpt") or "")
            gold = example.get("gold") or {}
            example_id = example.get("id")
            started = time.perf_counter()
            extra: dict = {}
            drafts.clear()
            recorder.messages.clear()
            if use_llm:
                held_out = [ex for ex in full_pool if ex.get("id") != example_id]
                summarize_module._load_fewshot_examples = lambda pool=held_out: pool
                result = summarize_text(text, [], filename=f"{example_id}.pdf")
                summary = result.get("summary") or {}
                meta = result.get("processingMeta") or {}
                mode = meta.get("mode")
                llm_error = meta.get("llmError")
                extra = {
                    "model": meta.get("model"),
                    "provider": meta.get("provider"),
                    "llmError": llm_error,
                    "fallbackReason": _fallback_reason(llm_error) if mode != "llm" else None,
                    "guardrailWarnings": len(result.get("guardrailWarnings") or []),
                }
            else:
                summary = fallback_summarize(text, [], filename=f"{example_id}.pdf")
                mode = "fallback"
            candidate = summary_blob(summary)
            reference = summary_blob(gold)
            row = {
                "id": example_id,
                "mode": mode,
                "seconds": round(time.perf_counter() - started, 2),
                **extra,
                "rouge1": rouge_n(candidate, reference, 1),
                "rouge2": rouge_n(candidate, reference, 2),
                "rougeL": rouge_l(candidate, reference),
            }
            if save_summaries:
                row["source"] = text
                row["summary"] = summary
                if use_llm and mode != "llm" and drafts:
                    row["rejectedDraft"] = drafts[-1]
                    row["rejectionLog"] = list(recorder.messages)
            rows.append(row)
            print(f"  scored {example_id} mode={mode} ({row['seconds']}s)", flush=True)
    finally:
        summarize_module._load_fewshot_examples = original_loader
        summarize_module.llm_summarize = original_llm
        summarize_logger.removeHandler(recorder)
    return rows


def mean_f1(rows: list[dict], key: str) -> float:
    if not rows:
        return 0.0
    return sum(row[key]["f1"] for row in rows) / len(rows)


def macro(rows: list[dict]) -> dict[str, float]:
    return {
        "rouge1_f1": round(mean_f1(rows, "rouge1"), 4),
        "rouge2_f1": round(mean_f1(rows, "rouge2"), 4),
        "rougeL_f1": round(mean_f1(rows, "rougeL"), 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="ROUGE vs few-shot gold summaries")
    parser.add_argument(
        "--llm",
        action="store_true",
        help="Use the configured LLM (otherwise extractive fallback)",
    )
    parser.add_argument(
        "--provider",
        choices=["ollama", "openai", "gemini", "groq"],
        help="Override LLM_PROVIDER from ai-service/.env for this run",
    )
    parser.add_argument(
        "--model",
        help="Override the model name for the chosen provider (Ollama default llama3.2:3b)",
    )
    parser.add_argument("--out", type=Path, default=REPORT_PATH, help="Report JSON path")
    parser.add_argument(
        "--save-summaries",
        action="store_true",
        help="Store source text, served summary and any rejected LLM draft per circular "
        "(input for scripts/factcheck.py)",
    )
    args = parser.parse_args()

    # Load .env first, then override provider so --provider ollama stays local.
    import app.config  # noqa: F401

    _apply_provider_override(args.provider, args.model)
    summarize_module, fallback_summarize, summarize_text = _import_summarize()

    rows = evaluate(
        use_llm=args.llm,
        summarize_module=summarize_module,
        fallback_summarize=fallback_summarize,
        summarize_text=summarize_text,
        save_summaries=args.save_summaries,
    )
    if not rows:
        print("No gold few-shot files found in", FEWSHOT_DIR)
        return 1

    report_path = args.out if args.out.is_absolute() else ROOT / args.out
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "mode": "llm" if args.llm else "fallback",
        "count": len(rows),
        "macro": macro(rows),
    }
    if args.llm:
        served = [row for row in rows if row["mode"] == "llm"]
        reasons = Counter(row.get("fallbackReason") for row in rows if row["mode"] != "llm")
        report.update(
            {
                "protocol": "leave-one-out few-shot (own gold excluded from prompt)",
                "provider": os.environ.get("LLM_PROVIDER"),
                "model": os.environ.get("OLLAMA_MODEL")
                if os.environ.get("LLM_PROVIDER") == "ollama"
                else os.environ.get("LLM_MODEL"),
                "served_llm": len(served),
                "fell_back": len(rows) - len(served),
                "fallback_reasons": {str(k): v for k, v in reasons.items()},
                "macro_as_served": macro(rows),
                "macro_llm_only": macro(served) if served else None,
                "mean_seconds": round(sum(row["seconds"] for row in rows) / len(rows), 2),
            }
        )
    report["docs"] = rows
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Gold docs: {len(rows)}  mode={report['mode']}")
    print(
        "Macro F1  "
        f"ROUGE-1={report['macro']['rouge1_f1']:.3f}  "
        f"ROUGE-2={report['macro']['rouge2_f1']:.3f}  "
        f"ROUGE-L={report['macro']['rougeL_f1']:.3f}"
    )
    for row in rows:
        print(
            f"  {row['id']}: "
            f"R1={row['rouge1']['f1']:.3f} "
            f"R2={row['rouge2']['f1']:.3f} "
            f"RL={row['rougeL']['f1']:.3f} "
            f"({row['mode']})"
        )
    if args.llm:
        print(
            f"Served LLM: {report['served_llm']}/{len(rows)}  "
            f"fell back: {report['fell_back']}  reasons={report['fallback_reasons']}"
        )
    print("Wrote", report_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
