#!/usr/bin/env python3
"""Ablation: compare hybrid detection with and without source-level heuristics."""
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict

from run_all_experiments import _env_timeout


def _verify_with_env(path: Path, timeout: float = 2.0, disable_heuristics: bool = False) -> Dict:
    cmd = [
        sys.executable,
        "-c",
        (
            "from pathlib import Path; import json, sys; "
            "from verifier.verify import verify_wasm_module; "
            "result = verify_wasm_module(Path(sys.argv[1])); "
            "print(json.dumps(result))"
        ),
        str(path),
    ]
    env = dict(os.environ)
    tools_path = str(Path(__file__).parent.parent / "tools")
    env["PYTHONPATH"] = tools_path + (";" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    if disable_heuristics:
        env["WASMCERT_DISABLE_HEURISTICS"] = "1"
    else:
        env.pop("WASMCERT_DISABLE_HEURISTICS", None)
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "error", "reason": "timeout", "bugs": []}
    if completed.returncode != 0:
        reason = completed.stderr.strip() or "subprocess_error"
        return {"status": "error", "reason": reason, "bugs": []}
    try:
        return json.loads(completed.stdout.strip() or "{}")
    except json.JSONDecodeError:
        return {"status": "error", "reason": "invalid_json", "bugs": []}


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

    summary = {}
    total = 0
    detected_on = 0
    detected_off = 0

    for category, directory in categories.items():
        files = sorted(directory.glob("*.wat"))
        on = 0
        off = 0
        for file in files:
            r_on = _verify_with_env(file, timeout=timeout_s, disable_heuristics=False)
            r_off = _verify_with_env(file, timeout=timeout_s, disable_heuristics=True)
            if r_on.get("bugs"):
                on += 1
            if r_off.get("bugs"):
                off += 1
        count = len(files)
        total += count
        detected_on += on
        detected_off += off
        summary[category] = {
            "total": count,
            "detected_with_heuristics": on,
            "detected_without_heuristics": off,
            "rate_with_heuristics": f"{(on / count * 100.0) if count else 0.0:.2f}%",
            "rate_without_heuristics": f"{(off / count * 100.0) if count else 0.0:.2f}%",
            "absolute_gain_points": round(((on - off) / count * 100.0), 2) if count else 0.0,
        }
        print(
            f"{category}: with={on}/{count} ({(on / count * 100.0) if count else 0.0:.2f}%), "
            f"without={off}/{count} ({(off / count * 100.0) if count else 0.0:.2f}%)"
        )

    overall_with = (detected_on / total * 100.0) if total else 0.0
    overall_without = (detected_off / total * 100.0) if total else 0.0
    report = {
        "timestamp": datetime.now().isoformat(),
        "overall": {
            "total": total,
            "detected_with_heuristics": detected_on,
            "detected_without_heuristics": detected_off,
            "rate_with_heuristics": f"{overall_with:.2f}%",
            "rate_without_heuristics": f"{overall_without:.2f}%",
            "absolute_gain_points": round(overall_with - overall_without, 2),
        },
        "by_category": summary,
    }

    output = Path(__file__).parent / "results" / "heuristic_ablation.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("=" * 60)
    print("HEURISTIC ABLATION COMPLETE")
    print("=" * 60)
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
