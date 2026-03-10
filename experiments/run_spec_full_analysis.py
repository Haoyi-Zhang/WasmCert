#!/usr/bin/env python3
"""Run full bundled `.wast` corpus analysis with per-file timeout and progress output."""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

from run_all_experiments import _env_timeout, _load_manifest_spec_files, _verify_with_timeout


def main() -> int:
    spec_dir = Path(__file__).parent / "spec_tests"
    files, manifest_data, missing_manifest_entries = _load_manifest_spec_files(spec_dir)
    manifest_total = int(manifest_data.get("total_tests", len(manifest_data.get("test_files") or [])) or 0)
    if not files:
        print("No .wast files found")
        return 1

    timeout_s = _env_timeout("WASMCERT_SPEC_FILE_TIMEOUT", 2.0)
    print("=" * 60)
    print("FULL SPEC CORPUS ANALYSIS")
    print("=" * 60)
    print(f"Files: {len(files)}")
    if missing_manifest_entries:
        print(f"Ignoring {len(missing_manifest_entries)} missing manifest entries")
    print(f"Per-file timeout: {timeout_s:.1f}s")

    start = time.time()
    analyzed_files = 0
    file_errors = 0
    files_with_findings = 0
    total_modules = 0
    analyzed_modules = 0
    module_error_reasons: Dict[str, int] = {}
    status_counts: Dict[str, int] = {}
    results = []

    for idx, wast_file in enumerate(files, start=1):
        result = _verify_with_timeout(wast_file, timeout=timeout_s)
        status = result.get("status", "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1

        if status == "error":
            file_errors += 1
        else:
            analyzed_files += 1

        if result.get("bug_count", 0) > 0:
            files_with_findings += 1

        modules_total = int(result.get("modules_total", 0) or 0)
        modules_ok = int(result.get("modules_analyzed", 0) or 0)
        total_modules += modules_total
        analyzed_modules += modules_ok

        if status == "error":
            reason = result.get("reason", "error")
            module_error_reasons[reason] = module_error_reasons.get(reason, 0) + 1

        for reason, count in (result.get("module_error_reasons") or {}).items():
            module_error_reasons[reason] = module_error_reasons.get(reason, 0) + int(count)

        results.append({
            "file": wast_file.relative_to(spec_dir).as_posix(),
            "status": status,
            "reason": result.get("reason"),
            "bugs": result.get("bug_count", 0),
            "warnings": result.get("warning_count", 0),
            "modules_total": modules_total,
            "modules_analyzed": modules_ok,
        })

        if idx % 25 == 0 or idx == len(files):
            elapsed = time.time() - start
            print(
                f"[{idx}/{len(files)}] elapsed={elapsed:.1f}s "
                f"analyzed_files={analyzed_files} errors={file_errors}"
            )

    elapsed = time.time() - start
    file_coverage = (analyzed_files / len(files) * 100.0) if files else 0.0
    module_coverage = (analyzed_modules / total_modules * 100.0) if total_modules else 0.0

    report: Dict[str, Any] = {
        "timestamp": datetime.now().isoformat(),
        "elapsed_seconds": elapsed,
        "exp1_spec_corpus": {
            "status": "completed",
            "manifest_total_tests": manifest_total,
            "discovered_wast_files": len(files),
            "applied_spec_limit": None,
            "per_file_timeout_seconds": timeout_s,
            "total_wast_files": len(files),
            "analyzed_wast_files": analyzed_files,
            "wast_file_errors": file_errors,
            "file_coverage": f"{file_coverage:.1f}%",
            "total_extracted_modules": total_modules,
            "analyzed_modules": analyzed_modules,
            "module_coverage": f"{module_coverage:.1f}%",
            "files_with_findings": files_with_findings,
            "status_counts": status_counts,
            "module_error_reasons": dict(
                sorted(module_error_reasons.items(), key=lambda kv: kv[1], reverse=True)
            ),
            "missing_manifest_entries": missing_manifest_entries,
            "results": results,
        },
    }

    output = Path(__file__).parent / "results" / "spec_corpus_full.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("SPEC CORPUS REPORT WRITTEN")
    print("=" * 60)
    print(f"Elapsed: {elapsed:.2f}s")
    print(f"Output: {output}")
    print(f"File coverage: {file_coverage:.1f}%")
    print(f"Module coverage: {module_coverage:.1f}%")
    print("Top module/file error reasons:")
    for reason, count in list(report["exp1_spec_corpus"]["module_error_reasons"].items())[:10]:
        print(f"  - {reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
