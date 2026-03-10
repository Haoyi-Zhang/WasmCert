#!/usr/bin/env python3
"""Generate representative false-negative/missed-case analysis."""
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

from run_all_experiments import _verify_with_timeout, _env_timeout

REPO_ROOT = Path(__file__).resolve().parent.parent


def _infer_failure_reason(path: Path, result: Dict[str, Any]) -> str:
    stem = path.stem.lower()
    status = result.get("status")
    reason = (result.get("reason") or "").lower()
    runtime = result.get("runtime") or {}
    runtime_reason = (runtime.get("reason") or "").lower()

    if status == "error":
        if reason == "timeout":
            return "analysis-timeout-or-nontermination"
        if "instantiate_failed" in reason:
            return "unsupported-import-or-runtime-environment"
        if "module_load_failed" in reason:
            return "unsupported-or-invalid-module-features"
        return "analysis-error"

    if "symbolic" in stem or "dynamic" in stem:
        return "symbolic-address-or-dynamic-control-flow-gap"
    if "indirect" in stem or "table" in stem:
        return "indirect-call-or-table-flow-limited"
    if "uaf" in stem:
        return "uaf-pattern-not-covered-by-current-runtime-hooks"
    if "overflow" in stem or "boundary" in stem:
        return "bounds-check-heuristics-missed-this-pattern"
    if runtime_reason:
        return f"runtime-not-fully-covered: {runtime_reason}"
    return "rule-coverage-gap"


def _repo_relative_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def _read_head(path: Path, max_lines: int = 20) -> str:
    if not path.is_absolute():
        path = REPO_ROOT / path
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        return "\n".join(lines[:max_lines])
    except Exception:
        return ""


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

    per_category = {}
    missed_samples: List[Dict[str, Any]] = []
    unresolved_samples: List[Dict[str, Any]] = []
    reason_counts = defaultdict(int)

    for category, directory in categories.items():
        files = sorted(directory.glob("*.wat"))
        total = len(files)
        detected = 0
        missed = 0
        unresolved = 0

        for file in files:
            result = _verify_with_timeout(file, timeout=timeout_s)
            has_bug = bool(result.get("bugs"))
            if has_bug:
                detected += 1
                continue

            status = result.get("status")
            inferred = _infer_failure_reason(file, result)
            reason_counts[inferred] += 1

            record = {
                "category": category,
                "file": _repo_relative_path(file),
                "status": status,
                "reason": result.get("reason"),
                "runtime_status": (result.get("runtime") or {}).get("status"),
                "runtime_reason": (result.get("runtime") or {}).get("reason"),
                "inferred_failure_cause": inferred,
            }
            if status == "error":
                unresolved += 1
                unresolved_samples.append(record)
            else:
                missed += 1
                missed_samples.append(record)

        per_category[category] = {
            "total": total,
            "detected": detected,
            "missed_no_findings": missed,
            "unresolved_errors": unresolved,
            "detection_rate": f"{(detected / total * 100.0) if total else 0.0:.1f}%",
        }

    representatives = []
    used_categories = set()
    for sample in missed_samples:
        if sample["category"] in used_categories:
            continue
        sample = dict(sample)
        sample["snippet"] = _read_head(Path(sample["file"]))
        representatives.append(sample)
        used_categories.add(sample["category"])
        if len(representatives) >= 3:
            break
    if len(representatives) < 3:
        for sample in missed_samples:
            if sample in representatives:
                continue
            sample = dict(sample)
            sample["snippet"] = _read_head(Path(sample["file"]))
            representatives.append(sample)
            if len(representatives) >= 3:
                break

    report = {
        "timestamp": datetime.now().isoformat(),
        "summary_by_category": per_category,
        "missed_cases_total": len(missed_samples),
        "unresolved_error_cases_total": len(unresolved_samples),
        "inferred_failure_reason_distribution": dict(
            sorted(reason_counts.items(), key=lambda kv: kv[1], reverse=True)
        ),
        "representative_missed_cases": representatives,
    }

    output = Path(__file__).parent / "results" / "failure_analysis.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("FAILURE ANALYSIS COMPLETE")
    print("=" * 60)
    print(f"Output: {output}")
    for category, stats in per_category.items():
        print(
            f"{category}: detected={stats['detected']}/{stats['total']} "
            f"missed={stats['missed_no_findings']} unresolved={stats['unresolved_errors']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
