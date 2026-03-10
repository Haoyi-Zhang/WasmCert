# Getting Started

This guide focuses on the public WasmCert code release and its bundled executable pipeline.

## Prerequisites

- Python 3.8+
- `wasmtime` for the runtime stage
- `z3-solver` for optional SMT post-checks

Install dependencies:

```bash
pip install -r requirements.txt
```

## Verify a Module

```bash
python tools/verifier/verify.py -i path/to/module.wat --report
python tools/verifier/verify.py -i path/to/module.wasm --report
```

The verifier also accepts `.wast` and analyzes extracted `(module ...)` blocks.

```bash
python tools/verifier/verify.py -i experiments/spec_tests/core/i32.wast --report
```

## Run Experiments

```bash
python experiments/run_all_experiments.py
python experiments/visualize_results.py
```

For faster local runs, limit the bundled core corpus and apply per-file timeouts:

```bash
$env:WASMCERT_SPEC_LIMIT=50
$env:WASMCERT_SPEC_FILE_TIMEOUT=2.0
$env:WASMCERT_BUG_FILE_TIMEOUT=2.0
python experiments/run_all_experiments.py
```

For a timeout-guarded pass over the bundled corpus, run:

```bash
python experiments/run_spec_full_analysis.py
```

`run_all_experiments.py` runs:

1. Public core-corpus analysis (`.wast` coverage, module extraction success, findings)
2. Scalability micro-benchmark
3. Bug-detection benchmark on 355 labeled `.wat` samples
4. Runtime-only baseline comparison (same 355-sample corpus)
5. Incremental re-verification benchmark (cold vs warm run)

Because Exp1 uses per-file timeout guards, coverage numbers can vary slightly across reruns on constrained machines.

## Bundled Dataset Sizes

- Bug detection: 355 samples (`experiments/bug_detection`)
  - Buffer overflow: 83
  - Integer overflow: 75
  - Type confusion: 75
  - Use-after-free: 72
  - Real bugs: 50
- Public core WAST corpus: 258 `.wast` files under `experiments/spec_tests/core`

## Checked-In Reference Outputs

- The JSON and PNG files in `experiments/results/` are sanitized reference outputs retained with the public repository.
- `all_experiments.json` and `spec_corpus_full.json` include results from a broader internal corpus run than the bundled public core corpus.
- Public reruns will use the manifest-listed bundled corpus, so spec-corpus totals in a fresh local run will be smaller than those archived reference outputs.

## Notes on Coq

`coq/` contains formalization and proof scripts under active development. The Python toolchain is the executable analysis path used in the public repository.
