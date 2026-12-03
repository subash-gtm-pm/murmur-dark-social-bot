"""Offline demo: eval gate, synthetic book, warehouse, mock CRM write-back."""

from __future__ import annotations

import json

from murmur.classify.rules import RulesClassifier
from murmur.clock import FrozenClock
from murmur.config import load_settings
from murmur.crm.seed import AS_OF, build_book
from murmur.crm.writeback import write_attributions
from murmur.db import Store
from murmur.eval.harness import format_eval, run_eval
from murmur.reporting import format_summary, summarize
from murmur.survey.service import SurveyService
from murmur.warehouse.runner import rebuild_warehouse

EXAMPLES = (
    "heard your CEO on Lenny's podcast",
    "a VP in Pavilion Slack recommended you",
    "friend from Stripe DM'd me",
)


def _reset(settings: object) -> None:
    from murmur.config import Settings

    assert isinstance(settings, Settings)
    for path in (
        settings.sqlite_path,
        settings.warehouse_path,
        settings.results_path,
        settings.eval_report_path,
    ):
        if path.exists():
            path.unlink()
    for suffix in ("-wal", "-shm"):
        sidecar = settings.sqlite_path.with_name(settings.sqlite_path.name + suffix)
        if sidecar.exists():
            sidecar.unlink()


def run_demo(settings: object | None = None) -> dict[str, object]:
    from murmur.config import Settings

    active = settings if isinstance(settings, Settings) else load_settings()
    _reset(active)
    evaluation = run_eval()
    active.eval_report_path.write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    if not evaluation["passed"]:
        raise SystemExit(format_eval(evaluation))
    store = Store(active.sqlite_path)
    clock = FrozenClock(AS_OF)
    service = SurveyService(store, active, RulesClassifier(), clock)
    build_book(service, account_count=220, seed=active.demo_seed, as_of=AS_OF)
    rebuild_warehouse(active)
    write_attributions(store, active)
    report = summarize(active, evaluation)
    active.results_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    settings = load_settings()
    print("Murmur demo")
    print("Synthetic Halcyon CRM. No network calls. Rules classifier. Mock CRM write-back.")
    classifier = RulesClassifier()
    print("Sample answers:")
    for text in EXAMPLES:
        result = classifier.classify(text)
        print(f"  {text}")
        print(
            f"    {result.channel_group} / {result.specific_source}  confidence {result.confidence}"
        )
    report = run_demo(settings)
    print()
    print(format_summary(report))
    print()
    print(f"results  {settings.results_path}")
    print(f"sqlite   {settings.sqlite_path}")
    print(f"warehouse {settings.warehouse_path}")
    print("Next: make api    (http://127.0.0.1:4317)")
    print("      make dashboard   (http://127.0.0.1:4318)")


if __name__ == "__main__":
    main()
