#!/usr/bin/env python3
"""Run runtime-only baseline comparison and persist results."""
import json
from datetime import datetime
from pathlib import Path

from run_all_experiments import run_experiment_5_runtime_baseline


def main() -> int:
    result = run_experiment_5_runtime_baseline()
    report = {
        "timestamp": datetime.now().isoformat(),
        "exp5_runtime_baseline": result,
    }
    output = Path(__file__).parent / "results" / "baseline_comparison.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("BASELINE COMPARISON SAVED")
    print("=" * 60)
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
