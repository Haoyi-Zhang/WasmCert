"""
WAST (WebAssembly Script Test) parser.

Extracts concrete `(module ...)` blocks from `.wast` files using a
comment/string-aware state machine.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple


def _skip_ws(content: str, i: int) -> int:
    while i < len(content) and content[i].isspace():
        i += 1
    return i


def _starts_with_keyword(content: str, i: int, keyword: str) -> bool:
    if not content.startswith(keyword, i):
        return False
    end = i + len(keyword)
    if end >= len(content):
        return True
    return content[end].isspace() or content[end] in {"(", ")", '"'}


def _collect_balanced_sexpr(content: str, start: int) -> Tuple[Optional[str], int]:
    """Collect one balanced S-expression from `start` (must point to `(`)."""
    if start >= len(content) or content[start] != "(":
        return None, start

    depth = 0
    i = start
    in_string = False
    escaped = False
    line_comment = False
    block_comment_depth = 0

    while i < len(content):
        c = content[i]
        nxt = content[i + 1] if i + 1 < len(content) else ""

        if line_comment:
            if c == "\n":
                line_comment = False
            i += 1
            continue

        if block_comment_depth > 0:
            if c == "(" and nxt == ";":
                block_comment_depth += 1
                i += 2
                continue
            if c == ";" and nxt == ")":
                block_comment_depth -= 1
                i += 2
                continue
            i += 1
            continue

        if in_string:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                in_string = False
            i += 1
            continue

        if c == ";" and nxt == ";":
            line_comment = True
            i += 2
            continue
        if c == "(" and nxt == ";":
            block_comment_depth = 1
            i += 2
            continue
        if c == '"':
            in_string = True
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return content[start:i + 1], i + 1
        i += 1

    return None, len(content)


def _module_kind(module_src: str) -> Optional[str]:
    """Return second atom after `module` when present (e.g., quote/binary/$name)."""
    m = re.match(r"^\(\s*module\s+([^\s()]+)", module_src)
    if not m:
        return None
    return m.group(1)


def extract_modules_from_wast(wast_content: str) -> List[Tuple[str, str]]:
    """
    Extract all concrete `(module ...)` blocks from a `.wast` script.

    Returns:
        A list of `(module_name, module_source)` tuples.
    """
    modules: List[Tuple[str, str]] = []
    i = 0
    module_count = 0
    in_string = False
    escaped = False
    line_comment = False
    block_comment_depth = 0

    while i < len(wast_content):
        c = wast_content[i]
        nxt = wast_content[i + 1] if i + 1 < len(wast_content) else ""

        if line_comment:
            if c == "\n":
                line_comment = False
            i += 1
            continue

        if block_comment_depth > 0:
            if c == "(" and nxt == ";":
                block_comment_depth += 1
                i += 2
                continue
            if c == ";" and nxt == ")":
                block_comment_depth -= 1
                i += 2
                continue
            i += 1
            continue

        if in_string:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                in_string = False
            i += 1
            continue

        if c == ";" and nxt == ";":
            line_comment = True
            i += 2
            continue
        if c == "(" and nxt == ";":
            block_comment_depth = 1
            i += 2
            continue
        if c == '"':
            in_string = True
            i += 1
            continue

        if c == "(":
            j = _skip_ws(wast_content, i + 1)
            if _starts_with_keyword(wast_content, j, "module"):
                module_src, next_i = _collect_balanced_sexpr(wast_content, i)
                if not module_src:
                    break

                kind = _module_kind(module_src)
                # Skip script-only payloads that are not concrete modules.
                if kind in {"quote", "binary", "definition"}:
                    i = next_i
                    continue

                if kind and kind.startswith("$"):
                    name = kind
                else:
                    name = f"module_{module_count}"
                modules.append((name, module_src))
                module_count += 1
                i = next_i
                continue

        i += 1

    return modules


def wast_to_wat_modules(wast_path: Path) -> List[Tuple[str, str]]:
    """
    Read a `.wast` file and extract all concrete WAT modules.
    """
    try:
        content = wast_path.read_text(encoding="utf-8")
    except Exception:
        return []
    return extract_modules_from_wast(content)


def save_extracted_modules(wast_path: Path, output_dir: Path) -> List[Path]:
    """
    Extract modules from a `.wast` file and save them as `.wat` files.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    modules = wast_to_wat_modules(wast_path)
    saved: List[Path] = []
    base_name = wast_path.stem

    for name, source in modules:
        safe_name = re.sub(r"[^\w]", "_", name)
        out_path = output_dir / f"{base_name}_{safe_name}.wat"
        try:
            out_path.write_text(source, encoding="utf-8")
            saved.append(out_path)
        except Exception:
            continue
    return saved


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        wast_file = Path(sys.argv[1])
        modules = wast_to_wat_modules(wast_file)
        print(f"Found {len(modules)} modules in {wast_file.name}")
        for name, src in modules[:5]:
            print(f"  - {name}: {len(src)} chars")
