#!/usr/bin/env python3
"""Family-wise generalization analysis for bug-detection datasets."""
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Tuple

from run_all_experiments import _verify_with_timeout, _env_timeout


def _family_name(path: Path) -> str:
    return re.sub(r"_[0-9]+$", "", path.stem)


def main() -> int:
    bugs_dir = Path(__file__).parent / "bug_detection"
    categories = {
        "buffer_overflow": bugs_dir / "buffer_overflow",
        "integer_overflow": bugs_dir / "integer_overflow",
        "type_confusion": bugs_dir / "type_confusion",
        "use_after_free": bugs_dir / "use_after_free",
        "real_bugs": bugs_dir / "real_bugs",
    }

    timeout_s = _env_timeout("WASMCERT_BUG_FILE_TIMEOUT", 2.0)
    print(f"Using WASMCERT_BUG_FILE_TIMEOUT={timeout_s:.1f}s")

    raw: Dict[str, Dict[str, Dict[str, int]]] = {}
    category_summary: Dict[str, Dict[str, Any]] = {}
    worst_families = []

    for category, directory in categories.items():
        per_family = defaultdict(lambda: {"total": 0, "detected": 0, "timeouts": 0, "errors": 0})
        files = sorted(directory.glob("*.wat"))
        for file in files:
            fam = _family_name(file)
            result = _verify_with_timeout(file, timeout=timeout_s)
            per_family[fam]["total"] += 1
            if result.get("bugs"):
                per_family[fam]["detected"] += 1
            if result.get("status") == "error":
                if result.get("reason") == "timeout":
                    per_family[fam]["timeouts"] += 1
                else:
                    per_family[fam]["errors"] += 1

        fam_rates = []
        family_records = {}
        for fam, rec in sorted(per_family.items()):
            total = rec["total"]
            detected = rec["detected"]
            rate = (detected / total * 100.0) if total else 0.0
            family_records[fam] = {
                **rec,
                "rate": f"{rate:.1f}%",
            }
            fam_rates.append(rate)
            worst_families.append({
                "category": category,
                "family": fam,
                "total": total,
                "detected": detected,
                "rate": rate,
            })

        category_total = sum(v["total"] for v in per_family.values())
        category_detected = sum(v["detected"] for v in per_family.values())
        weighted_rate = (category_detected / category_total * 100.0) if category_total else 0.0
        macro_rate = (sum(fam_rates) / len(fam_rates)) if fam_rates else 0.0

        raw[category] = family_records
        category_summary[category] = {
            "families": len(per_family),
            "samples": category_total,
            "detected": category_detected,
            "weighted_rate": f"{weighted_rate:.1f}%",
            "macro_family_rate": f"{macro_rate:.1f}%",
        }

    worst_families = sorted(
        [w for w in worst_families if w["total"] >= 2],
        key=lambda x: (x["rate"], -x["total"]),
    )[:20]
    for row in worst_families:
        row["rate"] = f"{row['rate']:.1f}%"

    report = {
        "timestamp": datetime.now().isoformat(),
        "method": "family-wise holdout proxy (rule-based analyzer, no training phase)",
        "category_summary": category_summary,
        "family_breakdown": raw,
        "lowest_performing_families": worst_families,
    }

    output = Path(__file__).parent / "results" / "generalization_report.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("FAMILY GENERALIZATION ANALYSIS COMPLETE")
    print("=" * 60)
    print(f"Output: {output}")
    for category, stats in category_summary.items():
        print(
            f"{category}: weighted={stats['weighted_rate']} "
            f"macro_family={stats['macro_family_rate']} "
            f"families={stats['families']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
