"""python -m murmur.eval"""

from __future__ import annotations

import json
import sys

from murmur.config import load_settings
from murmur.eval.harness import format_eval, run_eval


def main() -> None:
    settings = load_settings()
    report = run_eval()
    settings.eval_report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(format_eval(report))
    print(f"wrote {settings.eval_report_path}")
    if not report["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
