#!/usr/bin/env python3
"""Blind human factual-accuracy check of generated summaries against their sources.

Usage (from repo root):
    python scripts/evaluate_rouge.py --save-summaries --out docs/evaluation/factcheck/run-fallback.json
    python scripts/evaluate_rouge.py --llm --provider ollama --save-summaries \
        --out docs/evaluation/factcheck/run-llm.json
    python scripts/factcheck.py build --annotators A B C
    python scripts/factcheck.py score

`build` splits every summary into short statements, merges statements that two
systems share, shuffles them per circular, and writes one identical workbook per
annotator plus key.json. key.json maps each statement back to the system that
produced it; annotators must never see it. `score` reads the filled workbooks and
reports statement-level and summary-level factual accuracy per system, error
types, guardrail catches and misses, and inter-annotator agreement.

Requires openpyxl (pip install openpyxl).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTCHECK_DIR = ROOT / "docs" / "evaluation" / "factcheck"

LABELS = {
    "Supported": "S",
    "Partially supported": "P",
    "Not in source": "N",
    "Contradicts source": "C",
}
SEVERITY = {"S": 0, "P": 1, "N": 2, "C": 3}
ERROR_TYPES = [
    "Date",
    "Amount or number",
    "Name or designation",
    "Organization",
    "Legal reference",
    "Circular number",
    "Other",
]
METADATA_FIELDS = [
    ("circularNumber", "Circular number"),
    ("issuedDate", "Issued date"),
    ("issuedBy", "Issued by"),
    ("targetAudience", "Target audience"),
    ("effectiveDate", "Effective date"),
]
GROUPS = {
    "extractive": "Extractive mode",
    "llm_drafts": "LLM drafts (served + rejected)",
    "as_served": "As served to the user",
}

INSTRUCTIONS = [
    "EasyCircular factual-accuracy check",
    "",
    "Each block on the Statements sheet starts with a grey SOURCE row containing the circular "
    "text the system was given. Below it are short statements taken from automatic summaries "
    "of that text, in random order.",
    "",
    "For every statement, judge it ONLY against the grey source text above it, not against "
    "your own knowledge of the circular, and pick a Label:",
    "  Supported - everything in the statement is stated in or directly implied by the source.",
    "  Partially supported - the main point is in the source, but a detail is missing, vague "
    "or slightly wrong.",
    "  Not in source - the statement adds a fact the source does not contain.",
    "  Contradicts source - the statement conflicts with the source.",
    "",
    "For 'Not in source' or 'Contradicts source', also pick the Error type that best describes "
    "the wrong fact. Use Comment for anything unclear.",
    "",
    "Work independently: do not discuss labels with the other annotators until everyone has "
    "finished.",
]

_NO_VALUE = re.compile(r"^(?:not (?:specified|stated|mentioned)|n/?a|none|unknown|-)\.?$", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[•\-\*–]|\d+[.)])\s+")
_ABBREVIATION = re.compile(r"\b(?:No|Rs|e\.g|i\.e|Mr|Mrs|Dr|etc|Vol|St)\.\s", re.IGNORECASE)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?;])\s+(?=[A-Z\"(])")


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for line in str(text or "").splitlines():
        line = _BULLET.sub("", line).strip()
        if not line:
            continue
        protected = _ABBREVIATION.sub(lambda m: m.group(0)[:-1] + "\x00", line)
        for part in _SENTENCE_BREAK.split(protected):
            part = part.replace("\x00", " ").strip()
            if len(re.findall(r"\w+", part)) >= 2:
                sentences.append(part)
    return sentences


def extract_statements(summary: dict) -> list[tuple[str, str]]:
    """(field, statement) pairs; empty or placeholder metadata fields are skipped."""
    statements: list[tuple[str, str]] = []
    for key, label in METADATA_FIELDS:
        value = summary.get(key)
        if value is None or not str(value).strip() or _NO_VALUE.match(str(value).strip()):
            continue
        statements.append((label, f"{label}: {str(value).strip()}"))
    title = str(summary.get("title") or "").strip()
    if title:
        statements.append(("Title", title))
    for section in summary.get("sections") or []:
        for sentence in split_sentences(section.get("content") or ""):
            statements.append(("Summary text", sentence))
    for item in summary.get("actionItems") or []:
        for sentence in split_sentences(str(item)):
            statements.append(("Action item", sentence))
    return statements


def _normalize(statement: str) -> str:
    return re.sub(r"\s+", " ", statement).strip().rstrip(".;").lower()


def collect_items(fallback_run: dict, llm_run: dict | None) -> tuple[dict, dict]:
    """Return (circulars, systems_by_circular) from saved evaluate_rouge runs."""
    circulars: dict[str, dict] = {}
    systems: dict[str, dict[str, dict]] = {}
    for row in fallback_run["docs"]:
        if "summary" not in row:
            raise SystemExit("fallback run has no summaries; rerun with --save-summaries")
        circulars[row["id"]] = {"source": row["source"], "served": "extractive"}
        systems.setdefault(row["id"], {})["extractive"] = row["summary"]
    for row in (llm_run or {}).get("docs", []):
        if "summary" not in row:
            raise SystemExit("LLM run has no summaries; rerun with --save-summaries")
        entry = circulars.setdefault(row["id"], {"source": row["source"]})
        if row["mode"] == "llm":
            systems.setdefault(row["id"], {})["llm"] = row["summary"]
            entry["served"] = "llm"
        else:
            entry["served"] = "extractive"
            if row.get("rejectedDraft"):
                systems.setdefault(row["id"], {})["llm_rejected"] = row["rejectedDraft"]
                entry["rejectionLog"] = row.get("rejectionLog") or []
    return circulars, systems


def build_items(circulars: dict, systems: dict, seed: int) -> dict[str, dict]:
    rng = random.Random(seed)
    items: dict[str, dict] = {}
    for circular in sorted(circulars):
        merged: dict[str, dict] = {}
        for system, summary in sorted(systems.get(circular, {}).items()):
            for field, statement in extract_statements(summary):
                entry = merged.setdefault(
                    _normalize(statement),
                    {"circular": circular, "field": field, "statement": statement, "systems": []},
                )
                if system not in entry["systems"]:
                    entry["systems"].append(system)
        ordered = list(merged.values())
        rng.shuffle(ordered)
        for index, entry in enumerate(ordered, start=1):
            items[f"{circular}-{index:02d}"] = entry
    return items


def write_workbook(path: Path, circulars: dict, items: dict[str, dict]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    guide = wb.active
    guide.title = "Instructions"
    for row, line in enumerate(INSTRUCTIONS, start=1):
        guide.cell(row=row, column=1, value=line)
    guide["A1"].font = Font(bold=True, size=13)
    guide.column_dimensions["A"].width = 120

    sheet = wb.create_sheet("Statements")
    headers = ["Item ID", "Circular", "Field", "Statement", "Label", "Error type", "Comment"]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFG", (12, 10, 16, 70, 22, 22, 30)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"

    label_check = DataValidation(
        type="list", formula1='"' + ",".join(LABELS) + '"', allow_blank=True
    )
    error_check = DataValidation(
        type="list", formula1='"' + ",".join(ERROR_TYPES) + '"', allow_blank=True
    )
    sheet.add_data_validation(label_check)
    sheet.add_data_validation(error_check)

    grey = PatternFill("solid", fgColor="E7E6E6")
    wrap = Alignment(wrap_text=True, vertical="top")
    for circular in sorted(circulars):
        sheet.append(["", circular, "SOURCE", circulars[circular]["source"], "", "", ""])
        source_row = sheet.max_row
        for cell in sheet[source_row]:
            cell.fill = grey
            cell.alignment = wrap
        for item_id, entry in items.items():
            if entry["circular"] != circular:
                continue
            sheet.append([item_id, circular, entry["field"], entry["statement"], "", "", ""])
            row = sheet.max_row
            for cell in sheet[row]:
                cell.alignment = wrap
            label_check.add(f"E{row}")
            error_check.add(f"F{row}")
    wb.save(path)


def build(args: argparse.Namespace) -> int:
    out_dir = args.dir
    fallback_run = json.loads((out_dir / "run-fallback.json").read_text(encoding="utf-8"))
    llm_path = out_dir / "run-llm.json"
    llm_run = json.loads(llm_path.read_text(encoding="utf-8")) if llm_path.exists() else None
    circulars, systems = collect_items(fallback_run, llm_run)
    items = build_items(circulars, systems, args.seed)

    key = {
        "seed": args.seed,
        "circulars": {
            cid: {k: v for k, v in info.items() if k != "source"} for cid, info in circulars.items()
        },
        "items": items,
    }
    (out_dir / "key.json").write_text(json.dumps(key, indent=2, ensure_ascii=False), encoding="utf-8")

    sheets = out_dir / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    for annotator in args.annotators:
        write_workbook(sheets / f"annotator-{annotator}.xlsx", circulars, items)

    by_system = Counter(system for entry in items.values() for system in entry["systems"])
    print(f"{len(items)} statements across {len(circulars)} circulars: {dict(by_system)}")
    print(f"Wrote {len(args.annotators)} workbook(s) to {sheets} and key to {out_dir / 'key.json'}")
    return 0


def read_workbook(path: Path, key_items: dict[str, dict]) -> dict[str, tuple[str, str | None]]:
    from openpyxl import load_workbook

    sheet = load_workbook(path, read_only=True)["Statements"]
    labels: dict[str, tuple[str, str | None]] = {}
    for row in sheet.iter_rows(min_row=2, values_only=True):
        item_id, label, error_type = row[0], row[4], row[5]
        if not item_id or item_id not in key_items:
            continue
        code = LABELS.get(str(label or "").strip())
        if code:
            labels[str(item_id)] = (code, str(error_type).strip() if error_type else None)
    return labels


def consensus(labels: list[str]) -> str:
    """Majority label; ties go to the more severe label."""
    counts = Counter(labels)
    top = max(counts.values())
    return max((label for label, n in counts.items() if n == top), key=SEVERITY.__getitem__)


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    expected = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def fleiss_kappa(ratings: list[list[str]]) -> float:
    items, raters = len(ratings), len(ratings[0])
    categories = {label for row in ratings for label in row}
    share = {c: sum(row.count(c) for row in ratings) / (items * raters) for c in categories}
    per_item = [
        (sum(row.count(c) ** 2 for c in categories) - raters) / (raters * (raters - 1))
        for row in ratings
    ]
    observed = sum(per_item) / items
    expected = sum(v * v for v in share.values())
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def _binary(label: str) -> str:
    return "ok" if label in ("S", "P") else "error"


def group_systems(group: str, served: str) -> set[str]:
    if group == "extractive":
        return {"extractive"}
    if group == "llm_drafts":
        return {"llm", "llm_rejected"}
    return {served}


def score(args: argparse.Namespace) -> int:
    key = json.loads((args.dir / "key.json").read_text(encoding="utf-8"))
    key_items: dict[str, dict] = key["items"]
    paths = [Path(p) for p in args.sheets] or sorted((args.dir / "sheets").glob("*.xlsx"))
    if not paths:
        raise SystemExit("no workbooks found")
    annotations = {p.stem.removeprefix("annotator-"): read_workbook(p, key_items) for p in paths}

    for name, labels in annotations.items():
        missing = [item for item in key_items if item not in labels]
        if missing and not args.allow_incomplete:
            raise SystemExit(f"{name}: {len(missing)} unlabeled statements, e.g. {missing[:5]}")

    complete = [i for i in key_items if all(i in labels for labels in annotations.values())]
    final = {i: consensus([labels[i][0] for labels in annotations.values()]) for i in complete}

    report: dict = {"annotators": list(annotations), "statements": len(complete), "groups": {}}
    for group, title in GROUPS.items():
        stats = Counter()
        errors = Counter()
        per_circular: dict[str, bool] = {}
        for item_id in complete:
            entry = key_items[item_id]
            served = key["circulars"][entry["circular"]]["served"]
            if not group_systems(group, served) & set(entry["systems"]):
                continue
            label = final[item_id]
            stats[label] += 1
            per_circular.setdefault(entry["circular"], True)
            if label in ("N", "C"):
                per_circular[entry["circular"]] = False
                errors.update(
                    labels[item_id][1] or "Unspecified"
                    for labels in annotations.values()
                    if labels[item_id][0] in ("N", "C")
                )
        total = sum(stats.values())
        if not total:
            continue
        report["groups"][group] = {
            "title": title,
            "statements": total,
            "labels": {label: stats[label] for label in SEVERITY},
            "supported_strict": round(stats["S"] / total, 4),
            "supported_lenient": round((stats["S"] + stats["P"]) / total, 4),
            "unsupported": round((stats["N"] + stats["C"]) / total, 4),
            "summaries": len(per_circular),
            "summaries_without_unsupported_facts": sum(per_circular.values()),
            "error_types": dict(errors.most_common()),
        }

    guardrail = {"caught": [], "missed": []}
    for item_id in complete:
        entry = key_items[item_id]
        if final[item_id] not in ("N", "C"):
            continue
        if "llm_rejected" in entry["systems"]:
            guardrail["caught"].append({"item": item_id, **entry})
        elif "llm" in entry["systems"]:
            guardrail["missed"].append({"item": item_id, **entry})
    report["guardrail"] = guardrail
    report["rejections"] = {
        cid: info.get("rejectionLog", []) for cid, info in key["circulars"].items()
        if info.get("rejectionLog")
    }

    names = list(annotations)
    if len(names) >= 2 and complete:
        agreement: dict = {"pairs": {}}
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                la = [annotations[a][x][0] for x in complete]
                lb = [annotations[b][x][0] for x in complete]
                agreement["pairs"][f"{a}~{b}"] = {
                    "percent_agreement": round(sum(x == y for x, y in zip(la, lb)) / len(la), 4),
                    "cohen_kappa_4class": round(cohen_kappa(la, lb), 4),
                    "cohen_kappa_binary": round(
                        cohen_kappa([_binary(x) for x in la], [_binary(x) for x in lb]), 4
                    ),
                }
        if len(names) >= 3:
            rows = [[annotations[n][x][0] for n in names] for x in complete]
            agreement["fleiss_kappa_4class"] = round(fleiss_kappa(rows), 4)
            agreement["fleiss_kappa_binary"] = round(
                fleiss_kappa([[_binary(v) for v in row] for row in rows]), 4
            )
        report["agreement"] = agreement

    out = args.dir / "factcheck-report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Annotators: {', '.join(names)}  statements: {len(complete)}")
    for stats in report["groups"].values():
        print(
            f"  {stats['title']}: {stats['statements']} statements, "
            f"supported {stats['supported_strict']:.1%} strict / "
            f"{stats['supported_lenient']:.1%} lenient, unsupported {stats['unsupported']:.1%}; "
            f"{stats['summaries_without_unsupported_facts']}/{stats['summaries']} summaries "
            "free of unsupported facts"
        )
    print(f"  Guardrail: caught {len(guardrail['caught'])}, missed {len(guardrail['missed'])} "
          "unsupported LLM statements")
    for pair, values in report.get("agreement", {}).get("pairs", {}).items():
        print(f"  Agreement {pair}: kappa {values['cohen_kappa_4class']:.2f} (4-class), "
              f"{values['cohen_kappa_binary']:.2f} (binary)")
    if "fleiss_kappa_4class" in report.get("agreement", {}):
        print(f"  Fleiss kappa: {report['agreement']['fleiss_kappa_4class']:.2f} (4-class)")
    print("Wrote", out)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Blind factual-accuracy check of summaries")
    parser.add_argument("--dir", type=Path, default=FACTCHECK_DIR, help="Fact-check folder")
    sub = parser.add_subparsers(dest="command", required=True)

    build_cmd = sub.add_parser("build", help="Write annotator workbooks and key.json")
    build_cmd.add_argument("--annotators", nargs="+", required=True, help="Annotator names")
    build_cmd.add_argument("--seed", type=int, default=705, help="Shuffle seed")

    score_cmd = sub.add_parser("score", help="Score filled workbooks")
    score_cmd.add_argument("sheets", nargs="*", help="Workbooks (default: <dir>/sheets/*.xlsx)")
    score_cmd.add_argument(
        "--allow-incomplete", action="store_true", help="Score only statements every annotator labeled"
    )

    args = parser.parse_args()
    args.dir = args.dir if args.dir.is_absolute() else ROOT / args.dir
    return build(args) if args.command == "build" else score(args)


if __name__ == "__main__":
    sys.exit(main())
