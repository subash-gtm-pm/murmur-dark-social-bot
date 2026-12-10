"""Accuracy and macro-F1. Macro-F1 is averaged over labels present in the gold set."""

from __future__ import annotations


def accuracy(y_true: list[str], y_pred: list[str]) -> float:
    if len(y_true) != len(y_pred):
        raise ValueError("gold and predicted labels differ in length")
    if not y_true:
        return 0.0
    correct = sum(gold == pred for gold, pred in zip(y_true, y_pred, strict=True))
    return correct / len(y_true)


def _counts(y_true: list[str], y_pred: list[str], label: str) -> tuple[int, int, int]:
    tp = fp = fn = 0
    for gold, pred in zip(y_true, y_pred, strict=True):
        if pred == label and gold == label:
            tp += 1
        elif pred == label and gold != label:
            fp += 1
        elif pred != label and gold == label:
            fn += 1
    return tp, fp, fn


def precision_recall_f1(
    y_true: list[str], y_pred: list[str], label: str
) -> tuple[float, float, float]:
    tp, fp, fn = _counts(y_true, y_pred, label)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    """Average per-class F1 over labels that appear in the gold set.

    Accuracy alone would hide a rare channel collapsing. Averaging only gold
    labels means a class with four examples counts the same as one with ten.
    """
    labels = sorted(set(y_true))
    if not labels:
        return 0.0
    scores = [precision_recall_f1(y_true, y_pred, label)[2] for label in labels]
    return sum(scores) / len(scores)


def per_class(y_true: list[str], y_pred: list[str]) -> list[dict[str, float | str | int]]:
    rows: list[dict[str, float | str | int]] = []
    for label in sorted(set(y_true)):
        precision, recall, f1 = precision_recall_f1(y_true, y_pred, label)
        support = sum(gold == label for gold in y_true)
        rows.append(
            {
                "label": label,
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "support": support,
            }
        )
    return rows
