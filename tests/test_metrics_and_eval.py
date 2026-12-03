import pytest

from murmur.eval.harness import run_eval
from murmur.eval.metrics import accuracy, macro_f1


def test_macro_f1_known_case() -> None:
    y_true = ["a", "a", "b", "b"]
    y_pred = ["a", "b", "b", "b"]
    # a: precision 1, recall 0.5, f1 2/3
    # b: precision 2/3, recall 1, f1 0.8
    assert accuracy(y_true, y_pred) == 0.75
    assert macro_f1(y_true, y_pred) == pytest.approx((2 / 3 + 0.8) / 2)
    assert macro_f1(["a", "b"], ["a", "b"]) == 1


def test_eval_gate_passes_on_the_labelled_set() -> None:
    report = run_eval()
    assert report["n"] >= 80
    assert report["passed"] is True
    assert report["accuracy"] >= report["thresholds"]["min_accuracy"]
    assert report["macro_f1"] >= report["thresholds"]["min_macro_f1"]
    assert report["source_accuracy"] >= report["thresholds"]["min_source_accuracy"]
    assert report["misses"] == []
    labels = {row["label"] for row in report["per_class"]}
    assert "podcast" in labels
    assert "private_community" in labels
    assert "peer_referral" in labels
    assert "paid_search" in labels
