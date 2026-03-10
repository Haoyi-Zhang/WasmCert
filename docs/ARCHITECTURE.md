# Project Architecture

## Overview

WasmCert is currently an engineering prototype combining:

- A Python verification pipeline used for experiments
- A Coq formalization workspace under active development
- A bundled public core corpus plus sanitized reference outputs

## Executable Pipeline (`tools/`)

### 1. Front-end parsing

- `tools/verifier/verify.py`
  - `.wat`: token-based static analysis + runtime execution
  - `.wasm`: optional binary parsing + runtime execution
  - `.wast`: extracts `(module ...)` blocks and analyzes each block
- `tools/parser/wast_parser.py`: extracts module blocks from script tests
- `tools/parser/wasm_parser.py`: parses binary modules when `wasmparser` is available

### 2. Static analysis

`WASMInterpreter` in `verify.py` tracks:

- stack element types
- memory access addresses/sizes
- basic arithmetic ranges for overflow checks
- selected control-flow type consistency checks

Outputs:

- `bugs` (high-confidence findings)
- `warnings` (lower-confidence findings)

### 3. Runtime analysis

`RuntimeExecutor` in `verify.py` runs module exports via `wasmtime`:

- captures runtime traps
- tracks memory size/page growth
- instruments memory access hooks for UAF tracking when possible
- reports explicit UAF hook status/reason (`runtime.uaf.status`, `runtime.uaf.reason`) when instrumentation is unavailable

### 4. SMT post-check (`tools/smt/smt_solver.py`)

- optional Z3 checks for selected conditions
- expressions are parsed through a restricted AST whitelist (no `eval`)

### 5. Coq generation (`tools/translator/coq_translator.py`)

- generates proof-obligation scaffolding from verification results
- generated files are templates and may require manual completion

## Coq Workspace (`coq/`)

Contains syntax/typing/semantics/property scripts and composition/inference drafts. This workspace is not yet fully aligned with all Python-side generated artifacts.

## Experiment Suite (`experiments/`)

- `run_all_experiments.py`
  - Exp1: bundled public spec-corpus analysis on manifest-listed `.wast` files (per-file timeout via `WASMCERT_SPEC_FILE_TIMEOUT`)
  - Exp3: scalability micro-benchmark
  - Exp4: bug detection on 355 labeled cases (per-file timeout via `WASMCERT_BUG_FILE_TIMEOUT`)
  - Exp5: runtime-only baseline comparison
  - Exp6: incremental re-verification benchmark
- Additional reports:
  - `run_spec_full_analysis.py` (full corpus coverage report)
  - `run_statistical_summary.py` (Wilson CI + paired sign test)
  - `run_heuristic_ablation.py`
  - `run_negative_precision_table.py`
  - `run_failure_analysis.py`
  - `run_family_generalization.py`
- `visualize_results.py`: chart generation from experiment JSON output
- `spec_tests/manifest.json`: the public corpus boundary consumed by the spec-corpus drivers
- `results/`: sanitized checked-in reference outputs; some spec-corpus reports were generated from a broader internal corpus than the bundled public core corpus

## Current Limitations

- Type and symbolic reasoning are intentionally lightweight in static analysis.
- UAF detection depends on runtime instrumentation/import patterns.
- Coq and Python layers are not yet a fully closed formal verification loop.
- WAST-based metrics should be interpreted as corpus-analysis coverage, not official spec conformance.
