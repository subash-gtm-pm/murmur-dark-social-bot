"""Score the rules classifier against the labelled fixture set and apply the CI gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from murmur.classify.rules import RulesClassifier
from murmur.config import repo_root
from murmur.eval.metrics import accuracy, macro_f1, per_class

FIXTURE_PATH = repo_root() / "evals" / "fixtures" / "buyer_responses.jsonl"
THRESHOLD_PATH = repo_root() / "evals" / "thresholds.json"


def load_fixtures(path: Path | None = None) -> list[dict[str, str]]:
    fixture_path = path or FIXTURE_PATH
    rows: list[dict[str, str]] = []
    for line_number, raw in enumerate(
        fixture_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw.strip()
        if not line:
            continue
        row = json.loads(line)
        for key in ("id", "text", "channel_group", "specific_source"):
            if key not in row:
                raise ValueError(f"{fixture_path}:{line_number} missing {key}")
        rows.append(
            {key: str(row[key]) for key in ("id", "text", "channel_group", "specific_source")}
        )
    if len(rows) < 40:
        raise ValueError("fixture set is too small to gate a taxonomy")
    return rows


def load_thresholds(path: Path | None = None) -> dict[str, float]:
    payload = json.loads((path or THRESHOLD_PATH).read_text(encoding="utf-8"))
    return {
        "min_accuracy": float(payload["min_accuracy"]),
        "min_macro_f1": float(payload["min_macro_f1"]),
        "min_source_accuracy": float(payload["min_source_accuracy"]),
    }


def run_eval(
    *,
    fixture_path: Path | None = None,
    threshold_path: Path | None = None,
) -> dict[str, Any]:
    """Score the rules model only. A live LLM is not part of the gate.

    The thresholds sit under a perfect score so one new awkward sentence does
    not flake CI, and a broken class still fails it.
    """
    fixtures = load_fixtures(fixture_path)
    thresholds = load_thresholds(threshold_path)
    classifier = RulesClassifier()
    gold_channels: list[str] = []
    pred_channels: list[str] = []
    misses: list[dict[str, str]] = []
    source_hits = 0
    for row in fixtures:
        predicted = classifier.classify(row["text"])
        gold_channels.append(row["channel_group"])
        pred_channels.append(predicted.channel_group)
        source_ok = predicted.specific_source == row["specific_source"]
        source_hits += int(source_ok)
        if predicted.channel_group != row["channel_group"] or not source_ok:
            misses.append(
                {
                    "id": row["id"],
                    "text": row["text"],
                    "expected_channel": row["channel_group"],
                    "predicted_channel": predicted.channel_group,
                    "expected_source": row["specific_source"],
                    "predicted_source": predicted.specific_source,
                    "evidence": predicted.evidence,
                }
            )
    channel_accuracy = accuracy(gold_channels, pred_channels)
    channel_macro_f1 = macro_f1(gold_channels, pred_channels)
    source_accuracy = source_hits / len(fixtures)
    passed = (
        channel_accuracy >= thresholds["min_accuracy"]
        and channel_macro_f1 >= thresholds["min_macro_f1"]
        and source_accuracy >= thresholds["min_source_accuracy"]
    )
    return {
        "n": len(fixtures),
        "accuracy": round(channel_accuracy, 4),
        "macro_f1": round(channel_macro_f1, 4),
        "source_accuracy": round(source_accuracy, 4),
        "thresholds": thresholds,
        "passed": passed,
        "per_class": per_class(gold_channels, pred_channels),
        "misses": misses,
        "classifier": "rules",
    }


def format_eval(report: dict[str, Any]) -> str:
    lines = [
        f"fixtures {report['n']}",
        f"channel accuracy {report['accuracy']:.3f}  gate {report['thresholds']['min_accuracy']:.2f}",
        f"macro-F1        {report['macro_f1']:.3f}  gate {report['thresholds']['min_macro_f1']:.2f}",
        f"source accuracy {report['source_accuracy']:.3f}  gate {report['thresholds']['min_source_accuracy']:.2f}",
        f"gate {'PASS' if report['passed'] else 'FAIL'}",
    ]
    if report["misses"]:
        lines.append("misses:")
        for miss in report["misses"]:
            lines.append(
                f"  {miss['id']}: {miss['text']!r} "
                f"expected {miss['expected_channel']}/{miss['expected_source']} "
                f"got {miss['predicted_channel']}/{miss['predicted_source']} "
                f"({miss['evidence']})"
            )
    return "\n".join(lines)
