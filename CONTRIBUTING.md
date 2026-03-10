# Contributing to WasmCert

This document covers contributions to the public WasmCert code repository.

## Getting Started

1. Fork the repository on GitHub.
2. Clone your fork locally:

   ```bash
   git clone https://github.com/your-username/WasmCert.git
   cd WasmCert
   ```

3. Set up the development environment:

   ```bash
   pip install -r requirements.txt
   coqc --version
   ```

## Development Workflow

### Coq Formalization

1. Make changes in `coq/`.
2. Compile locally:

   ```bash
   cd coq
   make
   ```

3. Avoid introducing new `Admitted` proofs unless the change is explicitly a draft proof update.
4. Keep proof comments and theorem statements in English.

### Python Tooling

1. Follow PEP 8 style guidelines.
2. Add docstrings where they materially improve readability.
3. Keep public-facing text and comments in English.
4. Run the tests for any affected code:

   ```bash
   python -m pytest -q
   ```

### Experiments

1. Keep experiment drivers in `experiments/`.
2. If a change affects the public spec corpus, regenerate `experiments/spec_tests/manifest.json`.
3. If a change affects checked-in reports, regenerate the corresponding files in `experiments/results/`.
4. Keep generated outputs sanitized and free of machine-local absolute paths.

## Coding Standards

### Coq Code

- Use descriptive names for definitions and theorems.
- Add short comments only where they clarify non-obvious proof steps.
- Follow existing naming conventions.

### Python Code

- Use meaningful variable names.
- Keep line length at or below 100 characters.
- Add type annotations when they improve clarity.
- Prefer deterministic behavior in experiment and report scripts.

### Documentation

- Update `README.md` for user-visible changes.
- Keep `docs/GETTING_STARTED.md` and `docs/ARCHITECTURE.md` consistent with the shipped public repository.
- Do not reference private authoring assets or unpublished paper material.

## Commit Messages

Use conventional commits:

```text
type(scope): subject
```

Examples:

```text
feat(verifier): improve .wast temp-dir cleanup on Windows
fix(experiments): store repo-relative paths in failure analysis
docs(readme): clarify public core-corpus scope
```

## Pull Request Checklist

- Describe the functional change clearly.
- Include relevant test commands and outcomes.
- Update docs when behavior, outputs, or public repo scope changes.
- Note any regenerated report artifacts.

## Testing

### Coq

```bash
cd coq
make clean
make
```

### Python

```bash
python -m pytest -q
python tools/verifier/verify.py -i experiments/bug_detection/buffer_overflow/simple_overflow.wat --report
python tools/verifier/verify.py -i experiments/spec_tests/core/address.wast --report
```

### Experiment Smoke Checks

```bash
$env:WASMCERT_SPEC_LIMIT=20
$env:WASMCERT_SPEC_FILE_TIMEOUT=2.0
$env:WASMCERT_BUG_FILE_TIMEOUT=2.0
python experiments/run_all_experiments.py
```

## Questions

- Open an issue for bugs or feature requests.
- Start a discussion for design questions or experiment-scope proposals.

## License

By contributing, you agree that your contributions will be licensed under the same license as the project.
