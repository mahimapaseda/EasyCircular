import importlib.util
from pathlib import Path

import pytest


def _load_factcheck():
    path = Path(__file__).resolve().parents[2] / "scripts" / "factcheck.py"
    spec = importlib.util.spec_from_file_location("factcheck", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_split_sentences_strips_bullets_and_keeps_abbreviations():
    fc = _load_factcheck()
    text = "• List officers under No. 04 of the circular. Sort by service.\n2) Submit Rs. 500 fee."
    assert fc.split_sentences(text) == [
        "List officers under No. 04 of the circular.",
        "Sort by service.",
        "Submit Rs. 500 fee.",
    ]


def test_extract_statements_skips_empty_metadata():
    fc = _load_factcheck()
    summary = {
        "circularNumber": "23/2026",
        "issuedDate": None,
        "issuedBy": "Not specified",
        "effectiveDate": " ",
        "title": "MOE Circular 23/2026",
        "sections": [{"heading": "Purpose", "content": "Requires staff registers."}],
        "actionItems": ["Submit Annexure 02."],
    }
    assert fc.extract_statements(summary) == [
        ("Circular number", "Circular number: 23/2026"),
        ("Title", "MOE Circular 23/2026"),
        ("Summary text", "Requires staff registers."),
        ("Action item", "Submit Annexure 02."),
    ]


def test_build_items_merges_statements_shared_by_systems():
    fc = _load_factcheck()
    circulars = {"23-2026": {"source": "x", "served": "extractive"}}
    systems = {
        "23-2026": {
            "extractive": {"circularNumber": "23/2026", "actionItems": ["Submit by 31.12.2026."]},
            "llm_rejected": {"circularNumber": "23/2026", "actionItems": ["Submit by 30.06.2027."]},
        }
    }
    items = fc.build_items(circulars, systems, seed=1)
    by_text = {entry["statement"]: entry["systems"] for entry in items.values()}
    assert by_text["Circular number: 23/2026"] == ["extractive", "llm_rejected"]
    assert by_text["Submit by 30.06.2027."] == ["llm_rejected"]
    assert sorted(items) == ["23-2026-01", "23-2026-02", "23-2026-03"]


def test_consensus_breaks_ties_toward_more_severe_label():
    fc = _load_factcheck()
    assert fc.consensus(["S", "S", "N"]) == "S"
    assert fc.consensus(["S", "N"]) == "N"
    assert fc.consensus(["P", "C", "S", "N"]) == "C"


def test_cohen_kappa_known_values():
    fc = _load_factcheck()
    assert fc.cohen_kappa(["S", "N", "S"], ["S", "N", "S"]) == 1.0
    a = ["S"] * 20 + ["N"] * 5 + ["S"] * 10 + ["N"] * 15
    b = ["S"] * 20 + ["S"] * 5 + ["N"] * 10 + ["N"] * 15
    assert fc.cohen_kappa(a, b) == pytest.approx(0.4)


def test_fleiss_kappa_perfect_and_chance_agreement():
    fc = _load_factcheck()
    assert fc.fleiss_kappa([["S", "S", "S"], ["N", "N", "N"]]) == 1.0
    assert fc.fleiss_kappa([["S", "N"], ["N", "S"]]) == pytest.approx(-1.0)
