from pathlib import Path

from tools.verifier.verify import verify_wasm_module


def test_verify_wat_smoke():
    sample = Path("experiments/bug_detection/buffer_overflow/simple_overflow.wat")
    result = verify_wasm_module(sample)
    assert "status" in result
    assert "bug_count" in result
    assert result["status"] in {"verified", "bugs_found", "partial", "error"}


def test_verify_wast_extracts_modules():
    sample = Path("experiments/spec_tests/core/address.wast")
    result = verify_wasm_module(sample)
    assert "modules_total" in result
    assert result["modules_total"] > 0
    assert "modules_analyzed" in result
