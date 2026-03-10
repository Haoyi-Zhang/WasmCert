# WasmCert Reproducibility Guide

## Environment

```bash
pip install -r requirements.txt
```

## Run the Public Experiment Suite

```bash
python experiments/run_all_experiments.py
```

Optional fast run with per-file timeout guards:

```bash
$env:WASMCERT_SPEC_LIMIT=50
$env:WASMCERT_SPEC_FILE_TIMEOUT=2.0
$env:WASMCERT_BUG_FILE_TIMEOUT=2.0
python experiments/run_all_experiments.py
```

Primary output JSON:

- `experiments/results/all_experiments.json`

Additional reports:

```bash
python experiments/run_baseline_comparison.py
python experiments/run_statistical_summary.py
python experiments/run_heuristic_ablation.py
python experiments/run_negative_precision_table.py
python experiments/run_failure_analysis.py
python experiments/run_family_generalization.py
python experiments/run_spec_full_analysis.py
```

Additional output JSON:

- `experiments/results/baseline_comparison.json`
- `experiments/results/statistical_summary.json`
- `experiments/results/heuristic_ablation.json`
- `experiments/results/negative_precision_table.json`
- `experiments/results/failure_analysis.json`
- `experiments/results/generalization_report.json`
- `experiments/results/spec_corpus_full.json`

## Experiments Included

1. Public core-corpus analysis over manifest-listed `.wast` files
2. Scalability micro-benchmark
3. Bug-detection benchmark over 355 labeled samples
4. Runtime-only baseline comparison
5. Incremental re-verification benchmark (cold vs warm)
6. Statistical summary (Wilson CI + paired sign test)
7. Heuristic ablation (on/off)
8. Negative-sample unified quality table (strict and security-focused)
9. Timeout-guarded full public core-corpus analysis (`run_spec_full_analysis.py`)
10. Failure-analysis summary report (`run_failure_analysis.py`)
11. Family-wise generalization report (`run_family_generalization.py`)

## Bundled Public Assets

- Bug benchmark: 355 `.wat` samples under `experiments/bug_detection`
- Public core WAST corpus: 258 `.wast` files under `experiments/spec_tests/core`
- Spec-corpus drivers read the public corpus boundary from `experiments/spec_tests/manifest.json`

## Checked-In Reference Outputs

- The repository keeps sanitized JSON and PNG outputs in `experiments/results/`.
- `all_experiments.json` and `spec_corpus_full.json` include reference results from a broader internal corpus run than the bundled public core corpus.
- Fresh public reruns will therefore reproduce the bundled bug-benchmark numbers directly, but spec-corpus file totals in a fresh public run will be smaller than those archived reference outputs.

## Baseline Bug-Detection Result (355 samples)

| Category | Total | Detected | Rate |
|----------|-------|----------|------|
| Buffer Overflow | 83 | 64 | 77.1% |
| Integer Overflow | 75 | 71 | 94.7% |
| Type Confusion | 75 | 53 | 70.7% |
| Use-After-Free | 72 | 69 | 95.8% |
| Real Bugs | 50 | 50 | 100.0% |
| **Total** | **355** | **307** | **86.48%** |

Runtime-only baseline on the same 355 cases: 29/355 (8.17%).
Hybrid absolute lift: +78.31 percentage points.

Wilson 95% CI:

- Hybrid: [82.53%, 89.65%]
- Runtime-only baseline: [5.75%, 11.49%]

Paired exact sign test: `p = 4.12e-84`.

Negative-sample unified quality table (`negative_precision_table.json`):

- Strict (all findings count as positives): Precision 43.86%, Recall 86.48%, Specificity 4.38%.
- Security-focused (buffer, integer, UAF, and runtime-trap findings only): Precision 96.21%, Recall 90.71%, Specificity 97.57%.

## Notes

- Public WAST experiments report corpus-analysis coverage and errors, not official WASM spec pass rates.
- Per-file timeouts can cause small coverage variance across reruns on constrained machines.
- Coq artifacts are included as work-in-progress formalization; the Python pipeline is the executable baseline shipped in this repository.

## Generalization Signals

From `generalization_report.json` (family-wise holdout proxy):

- Macro family rate:
  - Buffer overflow: 86.3%
  - Integer overflow: 73.3%
  - Type confusion: 63.3%
  - Use-after-free: 80.0%
  - Real bugs: 100.0%
- Weak families include `type_table` (0.0%), `overflow_offset` (0.0%), and `overflow_symbolic` (0.0%).

Interpretation: the analyzer is rule-based and has no training stage, but heuristic coverage can still be dataset-family sensitive, so external validation is still required.
