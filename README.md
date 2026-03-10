# WasmCert

Hybrid WebAssembly security analysis prototype with a public code release and bundled core experiment assets.

[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

## What It Implements

- Static analysis over WAT tokens (bounds, type, and arithmetic checks)
- Runtime execution with `wasmtime` trap collection
- Runtime UAF instrumentation with import-based access tracking
- Optional SMT post-checks with Z3
- `.wat`, `.wasm`, and `.wast` input support (`.wast` is analyzed module by module)

## Public Repository Scope

- `tools/` contains the executable Python analysis pipeline.
- `coq/` contains the formalization workspace and proof drafts.
- `experiments/bug_detection/` contains the labeled bug benchmark used by the public scripts.
- `experiments/spec_tests/core/` contains the bundled core WAST corpus used for public corpus-analysis runs.
- `experiments/results/` keeps sanitized reference outputs from prior internal runs.

## Current Scope Notes

- The Coq workspace is still under active development.
- Generated Coq obligations from Python are templates and require manual completion.
- Runtime UAF hooks are best-effort. If instrumentation fails, reports expose `runtime.uaf.status` and `runtime.uaf.reason`, and execution falls back to non-instrumented runtime analysis.

## Quick Start

```bash
pip install -r requirements.txt
python tools/verifier/verify.py -i experiments/bug_detection/buffer_overflow/simple_overflow.wat --report
python experiments/run_all_experiments.py
python experiments/run_baseline_comparison.py
python experiments/run_statistical_summary.py
python experiments/run_heuristic_ablation.py
python experiments/run_negative_precision_table.py
python experiments/run_failure_analysis.py
python experiments/run_family_generalization.py
```

For a faster and timeout-guarded core-corpus run:

```bash
$env:WASMCERT_SPEC_LIMIT=50
$env:WASMCERT_SPEC_FILE_TIMEOUT=2.0
$env:WASMCERT_BUG_FILE_TIMEOUT=2.0
python experiments/run_all_experiments.py
```

## Included Results

### Bug Detection Benchmark (355 test cases)

| Category | Total | Detected | Rate |
|----------|-------|----------|------|
| Buffer Overflow | 83 | 64 | 77.1% |
| Integer Overflow | 75 | 71 | 94.7% |
| Type Confusion | 75 | 53 | 70.7% |
| Use-After-Free | 72 | 69 | 95.8% |
| Real Bugs | 50 | 50 | 100.0% |
| **Total** | **355** | **307** | **86.48%** |

### Runtime-Only Baseline (same 355 cases)

- Detection rate: 8.17% (29/355)
- Absolute hybrid lift: +78.31 percentage points
- Wilson 95% CI:
  - Hybrid: [82.53%, 89.65%]
  - Runtime-only baseline: [5.75%, 11.49%]
- Paired exact sign test (hybrid vs runtime-only): `p = 4.12e-84`

### Heuristic Ablation

- With source-level heuristics: 86.48%
- Without source-level heuristics: 46.76%
- Absolute gain: +39.72 points
- Main gains:
  - `use_after_free`: 95.83% -> 36.11%
  - `type_confusion`: 70.67% -> 10.67%

### Overfitting and Generalization Check

Using `experiments/run_family_generalization.py` (family-wise holdout proxy on naming families, rule-based analyzer with no training phase):

- Macro family rate by category:
  - `buffer_overflow`: 86.3%
  - `integer_overflow`: 73.3%
  - `type_confusion`: 63.3%
  - `use_after_free`: 80.0%
  - `real_bugs`: 100.0%
- Notable weak families in the current benchmark:
  - `type_table`: 0.0%
  - `overflow_offset`: 0.0%
  - `overflow_symbolic`: 0.0%

These results indicate pattern-coverage risk in some families. The implementation is deterministic and rule-based, but heuristic coverage can still be benchmark-sensitive.

### Negative-Sample Quality Table

The script `experiments/run_negative_precision_table.py` reports both strict and security-focused quality views on curated benign modules.

- Strict (all findings count as positives):
  - Precision: 43.86%
  - Recall: 86.48%
  - Specificity: 4.38%
- Security-focused (buffer, integer, UAF, and runtime-trap findings only):
  - Precision: 96.21%
  - Recall: 90.71%
  - Specificity: 97.57%

### Core Corpus Notes

- Bundled public WAST corpus size: 258 files under `experiments/spec_tests/core`
- `run_all_experiments.py` and `run_spec_full_analysis.py` consume the manifest-listed public corpus from `experiments/spec_tests/manifest.json`
- Checked-in `experiments/results/all_experiments.json` and `experiments/results/spec_corpus_full.json` are sanitized reference outputs from a broader internal corpus run; their totals are larger than the bundled public core corpus
- Experiment 1 reports analysis coverage and errors, not spec conformance pass/fail

## Project Layout

```text
coq/
  syntax/
  typing/
  semantics/
  properties/
  composition/
  inference/

tools/
  verifier/
  parser/
  smt/
  translator/
  autocontract/

experiments/
  bug_detection/
  spec_tests/
  results/
```

## API

```python
from pathlib import Path
from tools.verifier.verify import verify_wasm_module

result = verify_wasm_module(Path("module.wat"))
print(result["status"], result["bug_count"])
```

## Requirements

- Python 3.8+
- `wasmtime` for runtime analysis
- `z3-solver` for optional SMT checks

## License

MIT
