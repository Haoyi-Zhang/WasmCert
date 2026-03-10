#!/usr/bin/env python3
"""Unified quality table: positive recall + negative-sample precision/FP."""
import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

from parser.wast_parser import wast_to_wat_modules
from run_all_experiments import _verify_with_timeout, _env_timeout

SECURITY_BUG_TYPES = {"buffer_overflow", "integer_overflow", "use_after_free", "runtime_trap"}


def _safe_div(n: float, d: float) -> float:
    return n / d if d else 0.0


def _collect_positive_cases(timeout_s: float) -> Dict:
    bugs_dir = Path(__file__).parent / "bug_detection"
    categories = {
        "buffer_overflow": bugs_dir / "buffer_overflow",
        "integer_overflow": bugs_dir / "integer_overflow",
        "type_confusion": bugs_dir / "type_confusion",
        "use_after_free": bugs_dir / "use_after_free",
        "real_bugs": bugs_dir / "real_bugs",
    }

    per_category = {}
    tp_all = 0
    total_all = 0
    tp_security = 0
    total_security = 0
    for category, directory in categories.items():
        files = sorted(directory.glob("*.wat"))
        detected_any = 0
        detected_security = 0
        for file in files:
            result = _verify_with_timeout(file, timeout=timeout_s)
            bugs = result.get("bugs", []) or []
            has_any = bool(bugs)
            has_security = any((b.get("type") in SECURITY_BUG_TYPES) for b in bugs)
            if has_any:
                detected_any += 1
            if has_security:
                detected_security += 1
        count = len(files)
        per_category[category] = {
            "total": count,
            "detected_any": detected_any,
            "detected_security": detected_security,
            "recall_any_rate": round(_safe_div(detected_any, count) * 100.0, 2),
            "recall_security_rate": round(_safe_div(detected_security, count) * 100.0, 2),
        }
        tp_all += detected_any
        total_all += count
        if category != "type_confusion":
            tp_security += detected_security
            total_security += count

    return {
        "total_positive_cases_all": total_all,
        "tp_all": tp_all,
        "fn_all": total_all - tp_all,
        "positive_recall_all": round(_safe_div(tp_all, total_all) * 100.0, 2),
        "total_positive_cases_security": total_security,
        "tp_security": tp_security,
        "fn_security": total_security - tp_security,
        "positive_recall_security": round(_safe_div(tp_security, total_security) * 100.0, 2),
        "by_category": per_category,
    }


def _collect_negative_cases(timeout_s: float) -> Dict:
    # Curated benign corpus used in quick-FP checks.
    benign_files = [
        Path("experiments/spec_tests/core/i32.wast"),
        Path("experiments/spec_tests/core/memory.wast"),
        Path("experiments/spec_tests/core/block.wast"),
        Path("experiments/spec_tests/core/func.wast"),
        Path("experiments/spec_tests/core/store.wast"),
        Path("experiments/spec_tests/core/load.wast"),
    ]

    fp_any = 0
    tn_any = 0
    fp_security = 0
    tn_security = 0
    invalid_or_unanalyzable = 0
    total_modules = 0
    fp_bug_type_counts: Dict[str, int] = {}
    fp_examples: List[Dict] = []

    with tempfile.TemporaryDirectory(prefix="wasmcert_neg_eval_") as td:
        temp_dir = Path(td)
        for wast_file in benign_files:
            if not wast_file.exists():
                continue
            modules: List[Tuple[str, str]] = wast_to_wat_modules(wast_file)
            for idx, (name, source) in enumerate(modules):
                total_modules += 1
                out_name = f"{wast_file.stem}_{idx:04d}.wat"
                temp_path = temp_dir / out_name
                try:
                    temp_path.write_text(source, encoding="utf-8")
                except Exception:
                    invalid_or_unanalyzable += 1
                    continue

                result = _verify_with_timeout(temp_path, timeout=timeout_s)
                if result.get("status") == "error":
                    invalid_or_unanalyzable += 1
                    continue

                bugs = result.get("bugs", []) or []
                has_any = bool(bugs)
                has_security = any((bug.get("type") in SECURITY_BUG_TYPES) for bug in bugs)

                if has_any:
                    fp_any += 1
                    for bug in bugs:
                        bug_type = bug.get("type", "unknown")
                        fp_bug_type_counts[bug_type] = fp_bug_type_counts.get(bug_type, 0) + 1
                    if len(fp_examples) < 10:
                        fp_examples.append({
                            "module_file": out_name,
                            "bug_count": len(bugs),
                            "bug_types": [b.get("type", "unknown") for b in bugs[:5]],
                        })
                else:
                    tn_any += 1

                if has_security:
                    fp_security += 1
                else:
                    tn_security += 1

    analyzed_negative = fp_any + tn_any
    return {
        "benign_source_files": [str(p) for p in benign_files if p.exists()],
        "total_extracted_modules": total_modules,
        "invalid_or_unanalyzable_modules": invalid_or_unanalyzable,
        "analyzed_negative_cases": analyzed_negative,
        "fp_any": fp_any,
        "tn_any": tn_any,
        "false_positive_rate_any": round(_safe_div(fp_any, analyzed_negative) * 100.0, 2),
        "specificity_any": round(_safe_div(tn_any, analyzed_negative) * 100.0, 2),
        "fp_security": fp_security,
        "tn_security": tn_security,
        "false_positive_rate_security": round(_safe_div(fp_security, analyzed_negative) * 100.0, 2),
        "specificity_security": round(_safe_div(tn_security, analyzed_negative) * 100.0, 2),
        "fp_bug_type_counts": dict(sorted(fp_bug_type_counts.items(), key=lambda kv: kv[1], reverse=True)),
        "fp_examples": fp_examples,
    }


def main() -> int:
    timeout_s = _env_timeout("WASMCERT_BUG_FILE_TIMEOUT", 2.0)
    print(f"Using WASMCERT_BUG_FILE_TIMEOUT={timeout_s:.1f}s")

    pos = _collect_positive_cases(timeout_s)
    neg = _collect_negative_cases(timeout_s)

    tp_all = pos["tp_all"]
    fn_all = pos["fn_all"]
    fp_any = neg["fp_any"]
    tn_any = neg["tn_any"]

    precision_all = _safe_div(tp_all, tp_all + fp_any)
    recall_all = _safe_div(tp_all, tp_all + fn_all)
    f1_all = _safe_div(2.0 * precision_all * recall_all, precision_all + recall_all)
    accuracy_all = _safe_div(tp_all + tn_any, tp_all + tn_any + fp_any + fn_all)

    tp_sec = pos["tp_security"]
    fn_sec = pos["fn_security"]
    fp_sec = neg["fp_security"]
    tn_sec = neg["tn_security"]
    precision_sec = _safe_div(tp_sec, tp_sec + fp_sec)
    recall_sec = _safe_div(tp_sec, tp_sec + fn_sec)
    f1_sec = _safe_div(2.0 * precision_sec * recall_sec, precision_sec + recall_sec)
    accuracy_sec = _safe_div(tp_sec + tn_sec, tp_sec + tn_sec + fp_sec + fn_sec)

    report = {
        "timestamp": datetime.now().isoformat(),
        "notes": "Positive cases are 355 labeled vulnerability samples; negative cases are curated benign modules extracted from six core spec .wast files.",
        "positive_benchmark": pos,
        "negative_benchmark": neg,
        "unified_quality_table": {
            "strict_all_findings": {
                "tp": tp_all,
                "fn": fn_all,
                "fp": fp_any,
                "tn": tn_any,
                "precision": round(precision_all * 100.0, 2),
                "recall": round(recall_all * 100.0, 2),
                "f1": round(f1_all * 100.0, 2),
                "specificity": round(_safe_div(tn_any, tn_any + fp_any) * 100.0, 2),
                "accuracy": round(accuracy_all * 100.0, 2),
            },
            "security_focused": {
                "tp": tp_sec,
                "fn": fn_sec,
                "fp": fp_sec,
                "tn": tn_sec,
                "precision": round(precision_sec * 100.0, 2),
                "recall": round(recall_sec * 100.0, 2),
                "f1": round(f1_sec * 100.0, 2),
                "specificity": round(_safe_div(tn_sec, tn_sec + fp_sec) * 100.0, 2),
                "accuracy": round(accuracy_sec * 100.0, 2),
            },
        },
    }

    output = Path(__file__).parent / "results" / "negative_precision_table.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    strict = report["unified_quality_table"]["strict_all_findings"]
    sec = report["unified_quality_table"]["security_focused"]
    print("=" * 60)
    print("NEGATIVE/PRECISION UNIFIED EVALUATION COMPLETE")
    print("=" * 60)
    print(f"Output: {output}")
    print(
        "Strict(all-findings): "
        f"Precision={strict['precision']}% "
        f"Recall={strict['recall']}% "
        f"F1={strict['f1']}% "
        f"Specificity={strict['specificity']}% "
        f"Accuracy={strict['accuracy']}%"
    )
    print(
        "Security-focused: "
        f"Precision={sec['precision']}% "
        f"Recall={sec['recall']}% "
        f"F1={sec['f1']}% "
        f"Specificity={sec['specificity']}% "
        f"Accuracy={sec['accuracy']}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
