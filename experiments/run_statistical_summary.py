#!/usr/bin/env python3
"""Statistical summary for detection rates, CIs, and paired significance."""
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple

from run_all_experiments import _verify_with_timeout, _runtime_bug_signal, _env_timeout


def _wilson_interval(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) / total) + (z * z) / (4.0 * total * total))
    return max(0.0, center - margin), min(1.0, center + margin)


def _exact_sign_test_p(d10: int, d01: int) -> float:
    """Two-sided exact sign test p-value on discordant pairs."""
    n = d10 + d01
    if n == 0:
        return 1.0
    k = min(d10, d01)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def main() -> int:
    bugs_dir = Path(__file__).parent / "bug_detection"
    categories = {
        "buffer_overflow": bugs_dir / "buffer_overflow",
        "integer_overflow": bugs_dir / "integer_overflow",
        "type_confusion": bugs_dir / "type_confusion",
        "use_after_free": bugs_dir / "use_after_free",
        "real_bugs": bugs_dir / "real_bugs",
    }

    bug_timeout_s = _env_timeout("WASMCERT_BUG_FILE_TIMEOUT", 2.0)
    print(f"Using WASMCERT_BUG_FILE_TIMEOUT={bug_timeout_s:.1f}s")

    category_stats: Dict[str, Dict] = {}
    all_pairs = []

    total = 0
    hybrid_detected_total = 0
    runtime_detected_total = 0

    for name, directory in categories.items():
        files = sorted(directory.glob("*.wat"))
        tested = len(files)
        hybrid_detected = 0
        runtime_detected = 0
        d10 = 0  # runtime only
        d01 = 0  # hybrid only

        for file in files:
            result = _verify_with_timeout(file, timeout=bug_timeout_s)
            hybrid_yes = bool(result.get("bugs"))
            runtime_yes = _runtime_bug_signal(result)

            if hybrid_yes:
                hybrid_detected += 1
            if runtime_yes:
                runtime_detected += 1
            if runtime_yes and not hybrid_yes:
                d10 += 1
            if hybrid_yes and not runtime_yes:
                d01 += 1

            all_pairs.append((runtime_yes, hybrid_yes))

        hy_l, hy_u = _wilson_interval(hybrid_detected, tested)
        rt_l, rt_u = _wilson_interval(runtime_detected, tested)
        p_val = _exact_sign_test_p(d10, d01)

        category_stats[name] = {
            "total": tested,
            "hybrid_detected": hybrid_detected,
            "runtime_baseline_detected": runtime_detected,
            "hybrid_rate": f"{(hybrid_detected / tested * 100.0) if tested else 0.0:.2f}%",
            "runtime_baseline_rate": f"{(runtime_detected / tested * 100.0) if tested else 0.0:.2f}%",
            "hybrid_wilson_95ci": [round(hy_l * 100.0, 2), round(hy_u * 100.0, 2)],
            "runtime_wilson_95ci": [round(rt_l * 100.0, 2), round(rt_u * 100.0, 2)],
            "discordant_pairs": {
                "runtime_only": d10,
                "hybrid_only": d01,
            },
            "exact_sign_test_pvalue": p_val,
        }

        total += tested
        hybrid_detected_total += hybrid_detected
        runtime_detected_total += runtime_detected

    overall_d10 = sum(1 for rt, hy in all_pairs if rt and not hy)
    overall_d01 = sum(1 for rt, hy in all_pairs if hy and not rt)
    overall_p = _exact_sign_test_p(overall_d10, overall_d01)
    hy_l, hy_u = _wilson_interval(hybrid_detected_total, total)
    rt_l, rt_u = _wilson_interval(runtime_detected_total, total)

    report = {
        "timestamp": datetime.now().isoformat(),
        "dataset": "355 positive vulnerability-oriented samples",
        "overall": {
            "total": total,
            "hybrid_detected": hybrid_detected_total,
            "runtime_baseline_detected": runtime_detected_total,
            "hybrid_rate": f"{(hybrid_detected_total / total * 100.0) if total else 0.0:.2f}%",
            "runtime_baseline_rate": f"{(runtime_detected_total / total * 100.0) if total else 0.0:.2f}%",
            "hybrid_wilson_95ci": [round(hy_l * 100.0, 2), round(hy_u * 100.0, 2)],
            "runtime_wilson_95ci": [round(rt_l * 100.0, 2), round(rt_u * 100.0, 2)],
            "absolute_lift_points": round((hybrid_detected_total - runtime_detected_total) / total * 100.0, 2) if total else 0.0,
            "discordant_pairs": {
                "runtime_only": overall_d10,
                "hybrid_only": overall_d01,
            },
            "exact_sign_test_pvalue": overall_p,
        },
        "by_category": category_stats,
    }

    output = Path(__file__).parent / "results" / "statistical_summary.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("STATISTICAL SUMMARY COMPLETE")
    print("=" * 60)
    print(f"Output: {output}")
    print(
        "Overall hybrid vs runtime baseline: "
        f"{report['overall']['hybrid_rate']} vs {report['overall']['runtime_baseline_rate']}, "
        f"p={report['overall']['exact_sign_test_pvalue']:.3e}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
