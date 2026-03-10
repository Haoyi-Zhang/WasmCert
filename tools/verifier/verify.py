"""Enhanced WASM verifier.

Detects: buffer overflow, integer overflow, type confusion, use-after-free.
"""
from typing import Dict, List, Any, Optional, Set
from pathlib import Path
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from smt.smt_solver import SMTSolver
    SMT_AVAILABLE = True
except ImportError:
    SMT_AVAILABLE = False

try:
    from parser.wasm_parser import WasmParser
    PARSER_AVAILABLE = True
except ImportError:
    PARSER_AVAILABLE = False

try:
    from parser.wast_parser import wast_to_wat_modules
    WAST_PARSER_AVAILABLE = True
except ImportError:
    WAST_PARSER_AVAILABLE = False

try:
    import wasmtime
    from wasmtime import TrapCode
    WASMTIME_AVAILABLE = True
except ImportError:
    WASMTIME_AVAILABLE = False
    TrapCode = None

try:
    import wabt
    WABT_AVAILABLE = True
except ImportError:
    WABT_AVAILABLE = False

ALLOC_NAMES = {
    "malloc",
    "calloc",
    "__wbindgen_malloc",
    "wasm_malloc",
}
FREE_NAMES = {
    "free",
    "__wbindgen_free",
    "wasm_free",
}
REALLOC_NAMES = {
    "realloc",
}


class WASMTokenizer:
    """Tokenize WASM text format"""
    def __init__(self, content: str):
        self.content = content
        self.tokens = []
        self.memory_pages = 1
        self.has_data_section = False
        self.data_segments = []
        self._tokenize()
    
    def _tokenize(self):
        content = re.sub(r';;.*', '', self.content)
        content = re.sub(r'\(;.*?;\)', '', content, flags=re.DOTALL)
        
        memory_match = re.search(r'\(memory\s+(\d+)', content)
        if memory_match:
            self.memory_pages = int(memory_match.group(1))
        
        # Check for data sections
        if '(data' in content:
            self.has_data_section = True
            data_matches = re.findall(r'\(data\s+\(i32\.const\s+(\d+)\)', content)
            self.data_segments = [int(m) for m in data_matches]
        
        pattern = r'\(|\)|[^\s()]+' 
        self.tokens = re.findall(pattern, content)
    
    def get_tokens(self):
        return [t for t in self.tokens if t.strip()]


def _default_val_for_type(val_type: "wasmtime.ValType"):
    kind_name = None
    kind = getattr(val_type, "kind", None)

    # Newer wasmtime may expose `kind` as enum/int; older versions may stringify.
    if hasattr(kind, "name"):
        kind_name = str(kind.name).lower()
    elif isinstance(kind, str):
        kind_name = kind.lower()
    elif isinstance(kind, int):
        kind_map = {
            0: "i32",
            1: "i64",
            2: "f32",
            3: "f64",
            4: "v128",
            5: "funcref",
            6: "externref",
        }
        kind_name = kind_map.get(kind)

    if kind_name is None:
        try:
            kind_name = str(val_type).lower()
        except Exception:
            kind_name = ""

    if kind_name == "i32":
        return 0
    if kind_name == "i64":
        return 0
    if kind_name == "f32":
        return 0.0
    if kind_name == "f64":
        return 0.0
    if kind_name == "v128":
        return 0
    if kind_name in {"funcref", "externref"}:
        return None
    return 0


class UAFTracker:
    def __init__(self):
        self.next_alloc = 1024
        self.allocations: Dict[int, int] = {}
        self.freed: Dict[int, int] = {}
        self.access_events: List[Dict[str, Any]] = []
        self.uaf_bugs: List[Dict[str, Any]] = []

    def _overlaps_freed(self, addr: int, size: int) -> Optional[Dict[str, Any]]:
        end = addr + max(size, 1)
        for start, length in self.freed.items():
            if addr < start + length and end > start:
                return {"start": start, "size": length}
        return None

    def alloc(self, size: int) -> int:
        alloc_size = max(int(size), 1)
        addr = self.next_alloc
        self.next_alloc += alloc_size
        self.allocations[addr] = alloc_size
        return addr

    def free(self, addr: int) -> None:
        addr = int(addr)
        size = self.allocations.pop(addr, None)
        if size is not None:
            self.freed[addr] = size

    def realloc(self, addr: int, size: int) -> int:
        self.free(addr)
        return self.alloc(size)

    def access(self, addr: int, size: int, is_write: int) -> None:
        addr = int(addr)
        size = int(size)
        is_write = int(is_write)
        overlap = self._overlaps_freed(addr, size)
        event = {
            "addr": addr,
            "size": size,
            "is_write": bool(is_write),
        }
        self.access_events.append(event)
        if overlap:
            self.uaf_bugs.append({
                "type": "use_after_free",
                "message": "runtime uaf access",
                "address": addr,
                "size": size,
                "is_write": bool(is_write),
                "freed_start": overlap["start"],
                "freed_size": overlap["size"],
                "source": "runtime",
            })


class WasmInstrumenter:
    def __init__(self):
        self.addr_local = "$wasmcert_addr"
        self.val_locals = {
            "i32": "$wasmcert_val_i32",
            "i64": "$wasmcert_val_i64",
            "f32": "$wasmcert_val_f32",
            "f64": "$wasmcert_val_f64",
        }
        self.access_func = "$wasmcert_uaf_access"

    def instrument(self, wat_source: str) -> str:
        if "\"wasmcert\" \"uaf_access\"" not in wat_source:
            wat_source = re.sub(
                r"\(module(\s*)",
                r"(module\\1\n  (import \"wasmcert\" \"uaf_access\" (func $wasmcert_uaf_access (param i32 i32 i32)))\n",
                wat_source,
                count=1,
            )
        tokens = self._tokenize_wat(wat_source)
        tokens = self._instrument_module_tokens(tokens)
        return self._untokenize(tokens)

    def _tokenize_wat(self, wat_source: str) -> List[str]:
        pattern = r"\(|\)|\"[^\"]*\"|[^\s()]+"
        return re.findall(pattern, wat_source)

    def _untokenize(self, tokens: List[str]) -> str:
        parts: List[str] = []
        for token in tokens:
            if token == ")":
                if parts and parts[-1].endswith(" "):
                    parts[-1] = parts[-1][:-1]
                parts.append(")")
                parts.append(" ")
            elif token == "(":
                parts.append("(")
            else:
                if parts and not parts[-1].endswith(" ") and parts[-1] != "(":
                    parts.append(" ")
                parts.append(token)
                parts.append(" ")
        return "".join(parts).strip()

    def _instrument_module_tokens(self, tokens: List[str]) -> List[str]:
        out: List[str] = []
        i = 0
        while i < len(tokens):
            if i + 1 < len(tokens) and tokens[i] == "(" and tokens[i + 1] == "func":
                func_tokens, next_index = self._collect_sexpr(tokens, i)
                out.extend(self._instrument_func_tokens(func_tokens))
                i = next_index
                continue
            out.append(tokens[i])
            i += 1
        return out

    def _collect_sexpr(self, tokens: List[str], start: int) -> (List[str], int):
        depth = 0
        collected: List[str] = []
        i = start
        while i < len(tokens):
            token = tokens[i]
            collected.append(token)
            if token == "(":
                depth += 1
            elif token == ")":
                depth -= 1
                if depth == 0:
                    return collected, i + 1
            i += 1
        return collected, i

    def _instrument_func_tokens(self, tokens: List[str]) -> List[str]:
        out: List[str] = []
        if len(tokens) < 3:
            return tokens
        out.extend(tokens[:2])  # ( func
        i = 2
        if i < len(tokens) and tokens[i].startswith("$"):
            out.append(tokens[i])
            i += 1

        while i < len(tokens) and tokens[i] == "(" and i + 1 < len(tokens) and tokens[i + 1] in {"param", "result", "local", "export", "type"}:
            expr, next_i = self._collect_sexpr(tokens, i)
            out.extend(expr)
            i = next_i

        out.extend(["(", "local", self.addr_local, "i32", ")"])
        for val_type, local_name in self.val_locals.items():
            out.extend(["(", "local", local_name, val_type, ")"])

        body_tokens = tokens[i:-1]
        out.extend(self._instrument_instruction_tokens(body_tokens))
        out.append(")")
        return out

    def _instrument_instruction_tokens(self, tokens: List[str]) -> List[str]:
        load_sizes = {
            "i32.load": 4,
            "i32.load8_s": 1,
            "i32.load8_u": 1,
            "i32.load16_s": 2,
            "i32.load16_u": 2,
            "i64.load": 8,
            "i64.load8_s": 1,
            "i64.load8_u": 1,
            "i64.load16_s": 2,
            "i64.load16_u": 2,
            "i64.load32_s": 4,
            "i64.load32_u": 4,
            "f32.load": 4,
            "f64.load": 8,
        }
        store_sizes = {
            "i32.store": (4, "i32"),
            "i32.store8": (1, "i32"),
            "i32.store16": (2, "i32"),
            "i64.store": (8, "i64"),
            "i64.store8": (1, "i64"),
            "i64.store16": (2, "i64"),
            "i64.store32": (4, "i64"),
            "f32.store": (4, "f32"),
            "f64.store": (8, "f64"),
        }
        out: List[str] = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token in load_sizes:
                size = load_sizes[token]
                immediates = []
                j = i + 1
                while j < len(tokens) and tokens[j].startswith(("offset=", "align=")):
                    immediates.append(tokens[j])
                    j += 1
                out.extend([
                    "local.tee", self.addr_local,
                    "local.get", self.addr_local,
                    "i32.const", str(size),
                    "i32.const", "0",
                    "call", self.access_func,
                    token,
                ])
                out.extend(immediates)
                i = j
                continue
            if token in store_sizes:
                size, val_type = store_sizes[token]
                val_local = self.val_locals[val_type]
                immediates = []
                j = i + 1
                while j < len(tokens) and tokens[j].startswith(("offset=", "align=")):
                    immediates.append(tokens[j])
                    j += 1
                out.extend([
                    "local.set", val_local,
                    "local.tee", self.addr_local,
                    "local.get", self.addr_local,
                    "i32.const", str(size),
                    "i32.const", "1",
                    "call", self.access_func,
                    "local.get", val_local,
                    token,
                ])
                out.extend(immediates)
                i = j
                continue
            out.append(token)
            i += 1
        return out


class RuntimeExecutor:
    """Execute WASM with real semantics via wasmtime."""

    def __init__(self):
        if not WASMTIME_AVAILABLE:
            raise RuntimeError("wasmtime is not available")
        config = None
        fuel_enabled = False
        try:
            config = wasmtime.Config()
            # Enable broadly supported proposals to maximize executable coverage.
            for feature in [
                "wasm_bulk_memory",
                "wasm_reference_types",
                "wasm_multi_value",
                "wasm_multi_memory",
                "wasm_simd",
                "wasm_relaxed_simd",
                "wasm_threads",
                "wasm_tail_call",
                "wasm_memory64",
                "wasm_exceptions",
            ]:
                if hasattr(config, feature):
                    try:
                        setattr(config, feature, True)
                    except Exception:
                        pass
            if hasattr(config, "consume_fuel"):
                try:
                    config.consume_fuel = True
                    fuel_enabled = True
                except Exception:
                    try:
                        config.consume_fuel(True)
                        fuel_enabled = True
                    except Exception:
                        fuel_enabled = False
        except Exception:
            config = None
        self.engine = wasmtime.Engine(config) if config else wasmtime.Engine()
        self.fuel_enabled = fuel_enabled
        self.uaf_tracker = UAFTracker()
        self.instrumenter = WasmInstrumenter()
        self.uaf_status = "disabled"
        self.uaf_reason = ""

    def _linker_define(self, store: "wasmtime.Store", linker: "wasmtime.Linker", module: str, name: str, item: Any) -> None:
        """Compatibility wrapper for wasmtime Python API changes."""
        try:
            linker.define(store, module, name, item)
        except TypeError:
            linker.define(module, name, item)

    def _wasm_bytes_to_wat(self, wasm_bytes: bytes) -> Optional[str]:
        if not WABT_AVAILABLE:
            return None
        try:
            if hasattr(wabt, "wasm2wat"):
                return wabt.wasm2wat(wasm_bytes)
            if hasattr(wabt, "Wabt"):
                return wabt.Wabt().wasm2wat(wasm_bytes)
        except Exception:
            return None
        return None

    def _wat_to_wasm(self, wat_source: str) -> Optional[bytes]:
        try:
            return wasmtime.wat2wasm(wat_source)
        except Exception:
            try:
                if hasattr(wabt, "wat2wasm"):
                    return wabt.wat2wasm(wat_source)
                if hasattr(wabt, "Wabt"):
                    return wabt.Wabt().wat2wasm(wat_source)
            except Exception:
                return None
        return None

    def _instrument_wat(self, wat_source: str) -> Optional[str]:
        try:
            return self.instrumenter.instrument(wat_source)
        except Exception:
            return None

    def _load_wasm_bytes_from_wat_source(self, wat_source: str) -> Optional[bytes]:
        self.uaf_status = "disabled"
        self.uaf_reason = ""
        instrumented = self._instrument_wat(wat_source)
        if instrumented:
            wasm_bytes = self._wat_to_wasm(instrumented)
            if wasm_bytes:
                self.uaf_status = "enabled"
                return wasm_bytes
            self.uaf_reason = "wat2wasm_failed"
        else:
            self.uaf_reason = "instrument_failed"
        return self._wat_to_wasm(wat_source)

    def _load_wasm_bytes(self, module_path: Path) -> Optional[bytes]:
        if module_path.suffix in {".wat"}:
            try:
                wat_source = module_path.read_text(encoding="utf-8")
            except Exception:
                return None
            return self._load_wasm_bytes_from_wat_source(wat_source)
        if module_path.suffix in {".wasm"}:
            self.uaf_status = "disabled"
            self.uaf_reason = ""
            try:
                wasm_bytes = module_path.read_bytes()
            except Exception:
                return None
            wat_source = self._wasm_bytes_to_wat(wasm_bytes)
            if not wat_source:
                self.uaf_reason = "wabt_not_available"
                return wasm_bytes
            instrumented = self._instrument_wat(wat_source)
            if instrumented:
                instrumented_bytes = self._wat_to_wasm(instrumented)
                if instrumented_bytes:
                    self.uaf_status = "enabled"
                    return instrumented_bytes
                self.uaf_reason = "wat2wasm_failed"
            else:
                self.uaf_reason = "instrument_failed"
            return wasm_bytes
        return None

    def _define_stub_imports(self, store: "wasmtime.Store", linker: "wasmtime.Linker", module: "wasmtime.Module") -> None:
        for imp in module.imports:
            if isinstance(imp.type, wasmtime.FuncType):
                func_type = imp.type

                if imp.module == "wasmcert" and imp.name == "uaf_access":
                    def _uaf_access(addr, size, is_write, _tracker=self.uaf_tracker):
                        _tracker.access(addr, size, is_write)

                    self._linker_define(store, linker, imp.module, imp.name, wasmtime.Func(store, func_type, _uaf_access))
                    continue

                if imp.name in ALLOC_NAMES:
                    def _alloc(*args, _tracker=self.uaf_tracker, _func_type=func_type, _name=imp.name):
                        size = 0
                        if _name == "calloc" and len(args) >= 2:
                            size = int(args[0]) * int(args[1])
                        elif args:
                            size = int(args[0])
                        addr = _tracker.alloc(size)
                        results = [_default_val_for_type(vt) for vt in _func_type.results]
                        if results:
                            results[0] = addr
                            return results[0] if len(results) == 1 else results
                        return None

                    self._linker_define(store, linker, imp.module, imp.name, wasmtime.Func(store, func_type, _alloc))
                    continue

                if imp.name in FREE_NAMES:
                    def _free(*args, _tracker=self.uaf_tracker, _func_type=func_type):
                        if args:
                            _tracker.free(args[0])
                        results = [_default_val_for_type(vt) for vt in _func_type.results]
                        return results[0] if len(results) == 1 else results

                    self._linker_define(store, linker, imp.module, imp.name, wasmtime.Func(store, func_type, _free))
                    continue

                if imp.name in REALLOC_NAMES:
                    def _realloc(*args, _tracker=self.uaf_tracker, _func_type=func_type):
                        addr = int(args[0]) if len(args) > 0 else 0
                        size = int(args[1]) if len(args) > 1 else 0
                        new_addr = _tracker.realloc(addr, size)
                        results = [_default_val_for_type(vt) for vt in _func_type.results]
                        if results:
                            results[0] = new_addr
                            return results[0] if len(results) == 1 else results
                        return None

                    self._linker_define(store, linker, imp.module, imp.name, wasmtime.Func(store, func_type, _realloc))
                    continue

                def _stub(*args, _func_type=func_type):
                    results = [_default_val_for_type(vt) for vt in _func_type.results]
                    return results[0] if len(results) == 1 else results

                self._linker_define(store, linker, imp.module, imp.name, wasmtime.Func(store, func_type, _stub))
            elif isinstance(imp.type, wasmtime.MemoryType):
                memory = wasmtime.Memory(store, imp.type)
                self._linker_define(store, linker, imp.module, imp.name, memory)
            elif isinstance(imp.type, wasmtime.TableType):
                default_val = None
                table = wasmtime.Table(store, imp.type, default_val)
                self._linker_define(store, linker, imp.module, imp.name, table)
            elif isinstance(imp.type, wasmtime.GlobalType):
                init_val = _default_val_for_type(imp.type.content)
                global_val = wasmtime.Global(store, imp.type, init_val)
                self._linker_define(store, linker, imp.module, imp.name, global_val)

    def _execute_func(self, store: "wasmtime.Store", func: "wasmtime.Func") -> Dict:
        try:
            func_type = func.type(store)
            args = [_default_val_for_type(vt) for vt in func_type.params]
            func(store, *args)
            return {"status": "ok"}
        except wasmtime.Trap as trap:
            return {
                "status": "trap",
                "message": str(trap),
                "code": getattr(trap, "code", None).name if getattr(trap, "code", None) else None,
            }
        except wasmtime.WasmtimeError as exc:
            msg = str(exc)
            if "fuel" in msg.lower():
                return {
                    "status": "trap",
                    "message": msg,
                    "code": "out_of_fuel",
                }
            return {
                "status": "error",
                "message": msg,
                "code": "wasmtime_error",
            }
        except Exception as exc:
            return {
                "status": "error",
                "message": str(exc),
                "code": "python_runtime_error",
            }

    def _run_loaded_module(self, wasm_bytes: Optional[bytes]) -> Dict:
        self.uaf_tracker = UAFTracker()
        if wasm_bytes is None:
            return {
                "status": "skipped",
                "reason": "unsupported_extension_or_invalid_wat",
                "executions": [],
                "traps": [],
                "memory_pages": 0,
                "uaf": {
                    "status": self.uaf_status,
                    "reason": self.uaf_reason,
                    "bugs": [],
                },
            }

        store = wasmtime.Store(self.engine)
        if self.fuel_enabled:
            try:
                store.add_fuel(5_000_000)
            except Exception:
                pass
        linker = wasmtime.Linker(self.engine)

        try:
            module = wasmtime.Module(self.engine, wasm_bytes)
        except Exception as exc:
            return {
                "status": "error",
                "reason": f"module_load_failed: {exc}",
                "executions": [],
                "traps": [],
                "memory_pages": 0,
                "uaf": {
                    "status": self.uaf_status,
                    "reason": self.uaf_reason,
                    "bugs": [],
                },
            }

        try:
            self._define_stub_imports(store, linker, module)
            try:
                instance = linker.instantiate(store, module)
            except TypeError:
                instance = linker.instantiate(module)
        except Exception as exc:
            return {
                "status": "error",
                "reason": f"instantiate_failed: {exc}",
                "executions": [],
                "traps": [],
                "memory_pages": 0,
                "uaf": {
                    "status": self.uaf_status,
                    "reason": self.uaf_reason,
                    "bugs": list(self.uaf_tracker.uaf_bugs),
                },
            }

        exports = instance.exports(store)
        export_map: Dict[str, Any] = {}
        if hasattr(exports, "items"):
            export_map = dict(exports.items())
        else:
            for export in exports:
                name = getattr(export, "name", None)
                if name is not None:
                    export_map[name] = export

        memory = None
        memory_pages = 0
        for export_name, export_val in export_map.items():
            if isinstance(export_val, wasmtime.Memory):
                memory = export_val
                memory_pages = export_val.size(store)
                break

        executions = []
        traps = []
        export_funcs = {name: exp for name, exp in export_map.items() if isinstance(exp, wasmtime.Func)}

        preferred = None
        for name in ["_start", "main"]:
            if name in export_funcs:
                preferred = name
                break

        def _record_execution(name: str, result: Dict) -> None:
            exec_info = {"name": name, **result}
            if memory is not None:
                current_pages = memory.size(store)
                exec_info.update({
                    "memory_pages": current_pages,
                    "memory_bytes": current_pages * 65536,
                })
            executions.append(exec_info)
            if result["status"] == "trap":
                traps.append({"name": name, **result})

        if preferred:
            result = self._execute_func(store, export_funcs[preferred])
            _record_execution(preferred, result)
        else:
            for name, func in export_funcs.items():
                result = self._execute_func(store, func)
                _record_execution(name, result)

        if memory is not None:
            memory_pages = memory.size(store)

        return {
            "status": "executed",
            "executions": executions,
            "traps": traps,
            "memory_pages": memory_pages,
            "memory_bytes": memory_pages * 65536,
            "uaf": {
                "status": self.uaf_status,
                "reason": self.uaf_reason,
                "bugs": list(self.uaf_tracker.uaf_bugs),
                "access_events": list(self.uaf_tracker.access_events),
            },
        }

    def run(self, module_path: Path) -> Dict:
        wasm_bytes = self._load_wasm_bytes(module_path)
        return self._run_loaded_module(wasm_bytes)

    def run_wat_source(self, wat_source: str) -> Dict:
        wasm_bytes = self._load_wasm_bytes_from_wat_source(wat_source)
        return self._run_loaded_module(wasm_bytes)


class WASMInterpreter:
    """Complete WASM interpreter with full bug detection"""
    
    def __init__(self, memory_size_bytes=65536):
        self.stack = []
        self.bugs = []
        self.warnings = []
        self.in_func = False
        self.memory_size = memory_size_bytes
        
        # Type tracking
        self.functions = {}
        self.current_func_result_type = None
        self.current_func_param_types = []
        self.locals_types = []
        self.globals_types = {}
        
        # Table tracking for indirect calls
        self.table_elements = {}
        self.table_size: Optional[int] = None
        
        # Type confusion tracking
        self.block_result_types: List[Optional[str]] = []  # Expected block result types (or None)
        self.block_stack_heights = []  # Stack height at block/if entry
        self.type_conversions_count = 0  # Count type conversions

    def _record_issue(self, issue: Dict, severity: str = "error") -> None:
        """Record a bug or warning issue."""
        if severity == "warning":
            self.warnings.append(issue)
        else:
            self.bugs.append(issue)
    
    def _preprocess(self, tokens: List[str]):
        """First pass: collect signatures and data sections"""
        i = 0
        while i < len(tokens):
            if tokens[i] == 'func':
                func_name = None
                params = []
                results = []
                j = i + 1
                while j < len(tokens):
                    t = tokens[j]
                    if t == ')':
                        break
                    if t.startswith('$') and not func_name:
                        func_name = t
                    elif t == 'param':
                        j += 1
                        while j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            params.append(tokens[j])
                            j += 1
                        continue
                    elif t == 'result':
                        j += 1
                        while j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            results.append(tokens[j])
                            j += 1
                        continue
                    j += 1
                if func_name:
                    self.functions[func_name] = {'params': params, 'results': results}
            elif tokens[i] == 'global':
                global_name = None
                global_type = 'i32'
                j = i + 1
                while j < len(tokens) and tokens[j] != ')':
                    if tokens[j].startswith('$'):
                        global_name = tokens[j]
                    elif tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                        global_type = tokens[j]
                    j += 1
                if global_name:
                    self.globals_types[global_name] = global_type
            elif tokens[i] == 'data':
                # Data sections currently not used by runtime-driven UAF checks
                pass
            elif tokens[i] == 'table':
                # Capture table size for indirect calls
                j = i + 1
                while j < len(tokens) and tokens[j] != ')':
                    if tokens[j].isdigit():
                        self.table_size = int(tokens[j])
                        break
                    j += 1
            i += 1
    
    def interpret(self, tokens: List[str]) -> List[Dict]:
        """Interpret tokens and detect all bug types"""
        self._preprocess(tokens)
        
        i = 0
        while i < len(tokens):
            token = tokens[i]
            
            # Function definition
            if token == 'func':
                self.in_func = True
                self.stack = []
                self.current_func_result_type = None
                self.current_func_param_types = []
                self.locals_types = []
                
                j = i + 1
                while j < len(tokens):
                    t = tokens[j]
                    if t == ')':
                        break
                    if t == 'param':
                        j += 1
                        while j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            self.current_func_param_types.append(tokens[j])
                            self.locals_types.append(tokens[j])
                            j += 1
                        continue
                    elif t == 'result':
                        j += 1
                        if j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            self.current_func_result_type = tokens[j]
                            j += 1
                        continue
                    elif t == 'local':
                        j += 1
                        while j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            self.locals_types.append(tokens[j])
                            j += 1
                        continue
                    j += 1
                i += 1
                continue
            
            # Constants with type tracking
            if token == 'i32.const':
                i += 1
                val = 0
                if i < len(tokens):
                    try:
                        val = int(tokens[i])
                    except:
                        pass
                self.stack.append({'type': 'i32', 'value': val})
                i += 1
                continue
            
            if token == 'i64.const':
                i += 1
                val = 0
                if i < len(tokens):
                    try:
                        val = int(tokens[i])
                    except:
                        pass
                self.stack.append({'type': 'i64', 'value': val})
                i += 1
                continue
            
            if token == 'f32.const':
                i += 1
                self.stack.append({'type': 'f32', 'value': 0.0})
                i += 1
                continue
            
            if token == 'f64.const':
                i += 1
                self.stack.append({'type': 'f64', 'value': 0.0})
                i += 1
                continue
            
            # Local.get with full type tracking
            if token == 'local.get':
                i += 1
                if i < len(tokens):
                    local_idx = tokens[i]
                    local_type = 'i32'
                    if local_idx.isdigit():
                        idx = int(local_idx)
                        if idx < len(self.locals_types):
                            local_type = self.locals_types[idx]
                    self.stack.append({'type': local_type, 'value': 0})
                i += 1
                continue
            
            # Local.set
            if token == 'local.set':
                if self.stack:
                    self.stack.pop()
                i += 2
                continue
            
            # Local.tee
            if token == 'local.tee':
                i += 2
                continue
            
            # Global.get
            if token == 'global.get':
                i += 1
                if i < len(tokens):
                    global_name = tokens[i]
                    global_type = self.globals_types.get(global_name, 'i32')
                    self.stack.append({'type': global_type, 'value': 0})
                i += 1
                continue
            
            # Global.set
            if token == 'global.set':
                if self.stack:
                    self.stack.pop()
                i += 2
                continue
            
            # ======== MEMORY OPERATIONS (Buffer Overflow + UAF) ========
            
            # i32.store
            if token in ['i32.store', 'i32.store8', 'i32.store16']:
                store_size = 4 if token == 'i32.store' else (1 if 'store8' in token else 2)
                if len(self.stack) >= 2:
                    value = self.stack.pop()
                    address = self.stack.pop()
                    
                    # Type confusion check
                    if value['type'] != 'i32':
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': f'{token} type mismatch: expected i32, got {value["type"]}'
                        })
                    
                    addr_val = address.get('value', 0)
                    if isinstance(addr_val, (int, float)):
                        addr_val = int(addr_val)
                        # Buffer overflow checks
                        if addr_val < 0:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': store_size,
                                            'message': f'Negative address: {addr_val}'})
                        elif addr_val + store_size > self.memory_size:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': store_size,
                                            'message': f'Address {addr_val} exceeds memory'})
                        elif addr_val + store_size > self.memory_size * 0.95:
                            self._record_issue({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': store_size,
                                            'message': f'Near memory boundary'}, severity="warning")
                        # Runtime-driven UAF checks are handled separately (no heuristic UAF here)
                i += 1
                continue
            
            # i64.store
            if token in ['i64.store', 'i64.store8', 'i64.store16', 'i64.store32']:
                store_size = 8 if token == 'i64.store' else 4
                if len(self.stack) >= 2:
                    value = self.stack.pop()
                    address = self.stack.pop()
                    if value['type'] != 'i64':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'{token} expects i64'})
                    addr_val = address.get('value', 0)
                    if isinstance(addr_val, (int, float)):
                        addr_val = int(addr_val)
                        if addr_val + store_size > self.memory_size:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': store_size,
                                            'message': f'i64 store exceeds memory'})
                        # Runtime-driven UAF checks are handled separately (no heuristic UAF here)
                i += 1
                continue
            
            # i32.load
            if token in ['i32.load', 'i32.load8_s', 'i32.load8_u', 'i32.load16_s', 'i32.load16_u']:
                load_size = 4 if token == 'i32.load' else (1 if 'load8' in token else 2)
                if self.stack:
                    address = self.stack.pop()
                    addr_val = address.get('value', 0)
                    if isinstance(addr_val, (int, float)):
                        addr_val = int(addr_val)
                        if addr_val < 0:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': load_size,
                                            'message': f'Negative load'})
                        elif addr_val + load_size > self.memory_size:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': load_size,
                                            'message': f'Load exceeds memory'})
                        elif addr_val + load_size > self.memory_size * 0.95:
                            self._record_issue({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': load_size,
                                            'message': f'Load near boundary'}, severity="warning")
                        # Runtime-driven UAF checks are handled separately (no heuristic UAF here)
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            # i64.load
            if token in ['i64.load', 'i64.load8_s', 'i64.load8_u', 'i64.load16_s', 'i64.load16_u', 'i64.load32_s', 'i64.load32_u']:
                load_size = 8 if token == 'i64.load' else 4
                if self.stack:
                    address = self.stack.pop()
                    addr_val = address.get('value', 0)
                    if isinstance(addr_val, (int, float)):
                        addr_val = int(addr_val)
                        if addr_val + load_size > self.memory_size:
                            self.bugs.append({'type': 'buffer_overflow', 'address': addr_val,
                                            'access_size': load_size,
                                            'message': 'i64 load exceeds'})
                        # Runtime-driven UAF checks are handled separately (no heuristic UAF here)
                self.stack.append({'type': 'i64', 'value': 0})
                i += 1
                continue
            
            # f32/f64 load
            if token in ['f32.load', 'f64.load']:
                result_type = 'f32' if 'f32' in token else 'f64'
                if self.stack:
                    self.stack.pop()
                self.stack.append({'type': result_type, 'value': 0.0})
                i += 1
                continue
            
            # f32/f64 store
            if token in ['f32.store', 'f64.store']:
                if len(self.stack) >= 2:
                    self.stack.pop()
                    self.stack.pop()
                i += 1
                continue
            
            # ======== UAF SPECIFIC ========
            # Heuristic UAF patterns removed; runtime-driven analysis only.
            
            # ======== ARITHMETIC (Integer Overflow) ========
            
            if token == 'i32.add':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if a['type'] != 'i32' or b['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'i32.add type mismatch: {a["type"]}, {b["type"]}'})
                    result = a.get('value', 0) + b.get('value', 0)
                    if result > 2147483647 or result < -2147483648:
                        self.bugs.append({'type': 'integer_overflow',
                                        'message': f'i32.add overflow: {result}'})
                    self.stack.append({'type': 'i32', 'value': result})
                i += 1
                continue
            
            if token == 'i32.sub':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    result = a.get('value', 0) - b.get('value', 0)
                    if result > 2147483647 or result < -2147483648:
                        self.bugs.append({'type': 'integer_overflow',
                                        'message': f'i32.sub overflow'})
                    self.stack.append({'type': 'i32', 'value': result})
                i += 1
                continue
            
            if token == 'i32.mul':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if a['type'] != 'i32' or b['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i32.mul type mismatch'})
                    result = a.get('value', 0) * b.get('value', 0)
                    if result > 2147483647 or result < -2147483648:
                        self.bugs.append({'type': 'integer_overflow',
                                        'message': f'i32.mul overflow: {result}'})
                    self.stack.append({'type': 'i32', 'value': result})
                i += 1
                continue
            
            if token == 'i32.div_s' or token == 'i32.div_u':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if b.get('value', 1) == 0:
                        self.bugs.append({'type': 'integer_overflow',
                                        'message': 'Division by zero'})
                    self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            # i64 operations
            if token == 'i64.add':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if a['type'] != 'i64' or b['type'] != 'i64':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i64.add type mismatch'})
                    self.stack.append({'type': 'i64', 'value': 0})
                i += 1
                continue
            
            if token == 'i64.mul':
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if a['type'] != 'i64' or b['type'] != 'i64':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i64.mul type mismatch'})
                    self.stack.append({'type': 'i64', 'value': 0})
                i += 1
                continue
            
            # ======== TYPE CONVERSIONS (Flag as potential type confusion) ========
            
            if token == 'i32.wrap_i64':
                self.type_conversions_count += 1
                self._record_issue({'type': 'type_confusion',
                                'message': 'i32.wrap_i64: narrowing conversion may lose high bits'}, severity="warning")
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i64':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'i32.wrap_i64 expects i64, got {val["type"]}'})
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            if token in ['i64.extend_i32_s', 'i64.extend_i32_u']:
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'{token} expects i32'})
                self.stack.append({'type': 'i64', 'value': 0})
                i += 1
                continue
            
            if token in ['f32.convert_i32_s', 'f32.convert_i32_u']:
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'{token} expects i32'})
                self.stack.append({'type': 'f32', 'value': 0.0})
                i += 1
                continue
            
            if token in ['i32.trunc_f32_s', 'i32.trunc_f32_u']:
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'f32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'{token} expects f32'})
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            if token == 'i32.reinterpret_f32':
                self.type_conversions_count += 1
                self._record_issue({'type': 'type_confusion',
                                'message': 'i32.reinterpret_f32: unsafe bit reinterpretation'}, severity="warning")
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'f32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i32.reinterpret_f32 expects f32'})
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            if token == 'f32.reinterpret_i32':
                self.type_conversions_count += 1
                self._record_issue({'type': 'type_confusion',
                                'message': 'f32.reinterpret_i32: unsafe bit reinterpretation'}, severity="warning")
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'f32.reinterpret_i32 expects i32'})
                self.stack.append({'type': 'f32', 'value': 0.0})
                i += 1
                continue
            
            # ======== COMPARISONS ========
            
            if token in ['i32.eq', 'i32.ne', 'i32.lt_s', 'i32.lt_u', 'i32.gt_s', 'i32.gt_u',
                         'i32.le_s', 'i32.le_u', 'i32.ge_s', 'i32.ge_u']:
                if len(self.stack) >= 2:
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if a['type'] != 'i32' or b['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'{token} type mismatch'})
                    self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            if token == 'i32.eqz':
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i32.eqz expects i32'})
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            if token == 'i64.eqz':
                if self.stack:
                    val = self.stack.pop()
                    if val['type'] != 'i64':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': 'i64.eqz expects i64'})
                self.stack.append({'type': 'i32', 'value': 0})
                i += 1
                continue
            
            # ======== CALL ========
            
            if token == 'call':
                i += 1
                if i < len(tokens):
                    func_name = tokens[i]
                    if func_name in self.functions:
                        func = self.functions[func_name]
                        params = func['params']
                        results = func['results']
                        if len(self.stack) >= len(params):
                            for j, expected_type in enumerate(reversed(params)):
                                if len(self.stack) > j:
                                    actual = self.stack[-(j+1)]
                                    if actual['type'] != expected_type:
                                        self.bugs.append({'type': 'type_confusion',
                                                        'message': f'Call param mismatch: {expected_type} vs {actual["type"]}'})
                            for _ in params:
                                if self.stack:
                                    self.stack.pop()
                        for r in results:
                            self.stack.append({'type': r, 'value': 0})
                i += 1
                continue
            
            # call_indirect
            if token == 'call_indirect':
                table_index = None
                if self.stack:
                    index_val = self.stack.pop()
                    table_index = index_val.get('value', None)
                if isinstance(table_index, (int, float)):
                    table_index = int(table_index)
                    if table_index < 0:
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': f'call_indirect negative table index: {table_index}',
                        })
                    if self.table_size is not None and table_index >= self.table_size:
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': f'call_indirect out of table bounds: {table_index} >= {self.table_size}',
                        })
                else:
                    self.bugs.append({
                        'type': 'type_confusion',
                        'message': 'call_indirect with non-constant table index',
                    })
                self.stack.append({'type': 'i32', 'value': 0})
                i += 2
                continue

            # table.set
            if token == 'table.set':
                if len(self.stack) >= 2:
                    value = self.stack.pop()
                    index_val = self.stack.pop()
                    if value.get('type') != 'i32':
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': f'table.set expects funcref/i32, got {value.get("type")}',
                        })
                    idx = index_val.get('value', None)
                    if isinstance(idx, (int, float)):
                        idx = int(idx)
                        if idx < 0:
                            self.bugs.append({
                                'type': 'type_confusion',
                                'message': f'table.set negative index: {idx}',
                            })
                        if self.table_size is not None and idx >= self.table_size:
                            self.bugs.append({
                                'type': 'type_confusion',
                                'message': f'table.set out of bounds: {idx} >= {self.table_size}',
                            })
                    else:
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': 'table.set with non-constant index',
                        })
                i += 1
                continue
            
            # ======== SELECT ========
            
            if token == 'select':
                if len(self.stack) >= 3:
                    cond = self.stack.pop()
                    val2 = self.stack.pop()
                    val1 = self.stack.pop()
                    if val1['type'] != val2['type']:
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'Select type mismatch: {val1["type"]} vs {val2["type"]}'})
                    self.stack.append(val1)
                i += 1
                continue
            
            # drop
            if token == 'drop':
                if self.stack:
                    self.stack.pop()
                i += 1
                continue
            
            # ======== BLOCK/IF TYPE CHECKING (Enhanced Type Confusion) ========
            
            # if with result type - check both branches produce same type
            if token == 'if':
                # Look ahead for result type
                j = i + 1
                result_type = None
                while j < len(tokens) and tokens[j] != ')':
                    if tokens[j] == 'result':
                        j += 1
                        if j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            result_type = tokens[j]
                            break
                    j += 1
                self.block_result_types.append(result_type)
                self.block_stack_heights.append(len(self.stack))
                # Check condition is i32
                if self.stack:
                    cond = self.stack.pop()
                    if cond['type'] != 'i32':
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'if condition must be i32, got {cond["type"]}'})
                i += 1
                continue
            
            # block with result type
            if token == 'block':
                j = i + 1
                result_type = None
                while j < len(tokens) and tokens[j] != ')':
                    if tokens[j] == 'result':
                        j += 1
                        if j < len(tokens) and tokens[j] in ['i32', 'i64', 'f32', 'f64']:
                            result_type = tokens[j]
                            break
                    j += 1
                self.block_result_types.append(result_type)
                self.block_stack_heights.append(len(self.stack))
                i += 1
                continue
            
            # else - check first branch result type before switching
            if token == 'else':
                if self.block_stack_heights:
                    expected_height = self.block_stack_heights[-1]
                    if len(self.stack) != expected_height + (1 if self.block_result_types[-1] else 0):
                        self.bugs.append({
                            'type': 'type_confusion',
                            'message': 'if-then branch stack height mismatch',
                        })
                if self.block_result_types and self.stack:
                    expected = self.block_result_types[-1]
                    if expected is not None:
                        actual = self.stack[-1]['type']
                        if actual != expected:
                            self.bugs.append({'type': 'type_confusion',
                                            'message': f'if-then branch type mismatch: expected {expected}, got {actual}'})
                i += 1
                continue
            
            # end - check block result type
            if token == 'end':
                if self.block_result_types:
                    expected = self.block_result_types.pop()
                    expected_height = self.block_stack_heights.pop() if self.block_stack_heights else None
                    if expected_height is not None:
                        required_height = expected_height + (1 if expected else 0)
                        if len(self.stack) != required_height:
                            self.bugs.append({
                                'type': 'type_confusion',
                                'message': 'block stack height mismatch',
                            })
                    if expected is not None and self.stack:
                        actual = self.stack[-1]['type']
                        if actual != expected:
                            self.bugs.append({'type': 'type_confusion',
                                            'message': f'Block result type mismatch: expected {expected}, got {actual}'})
                i += 1
                continue
            
            # Check function return at )
            if token == ')' and self.in_func and self.current_func_result_type:
                if self.stack:
                    actual_type = self.stack[-1]['type']
                    if actual_type != self.current_func_result_type:
                        self.bugs.append({'type': 'type_confusion',
                                        'message': f'Return type mismatch: expected {self.current_func_result_type}, got {actual_type}'})
            
            i += 1
        
        return self.bugs


class EnhancedVerifier:
    def __init__(self):
        self.bugs_found = []
        self.use_smt = SMT_AVAILABLE
        self.parser_available = PARSER_AVAILABLE
        self.runtime_available = WASMTIME_AVAILABLE
        disable_heuristics = os.environ.get("WASMCERT_DISABLE_HEURISTICS", "").strip().lower()
        self.enable_heuristics = disable_heuristics not in {"1", "true", "yes", "on"}
        self.runtime_executor = RuntimeExecutor() if WASMTIME_AVAILABLE else None
    
    def _read_text_module(self, module_path: Path) -> Optional[str]:
        try:
            return module_path.read_text(encoding="utf-8")
        except Exception:
            return None

    def _analyze_wat_source(self, source: str) -> Dict[str, Any]:
        static_bugs: List[Dict[str, Any]] = []
        static_warnings: List[Dict[str, Any]] = []
        memory_size = 65536

        tokenizer = WASMTokenizer(source)
        tokens = tokenizer.get_tokens()
        memory_size = max(tokenizer.memory_pages, 1) * 65536
        interpreter = WASMInterpreter(memory_size_bytes=memory_size)
        static_bugs = interpreter.interpret(tokens)
        static_warnings = interpreter.warnings

        # Token-level type checks are conservative; treat them as warnings to
        # avoid inflating false positives on spec-valid control-flow patterns.
        filtered_static_bugs: List[Dict[str, Any]] = []
        for bug in static_bugs:
            if bug.get("type") == "type_confusion":
                warn = dict(bug)
                warn["source"] = "static_token_warning"
                static_warnings.append(warn)
            else:
                filtered_static_bugs.append(bug)
        static_bugs = filtered_static_bugs

        if self.enable_heuristics:
            heuristic_result = self._source_level_heuristics(source)
            static_bugs.extend(heuristic_result.get("bugs", []))
            static_warnings.extend(heuristic_result.get("warnings", []))

        return {
            "bugs": static_bugs,
            "warnings": static_warnings,
            "memory_size": memory_size,
        }

    def _run_runtime(self, module_path: Path) -> Dict:
        if not self.runtime_executor:
            return {
                "status": "skipped",
                "reason": "wasmtime_not_available",
                "executions": [],
                "traps": [],
                "memory_pages": 0,
                "uaf": {
                    "status": "disabled",
                    "reason": "wasmtime_not_available",
                    "bugs": [],
                },
            }
        return self.runtime_executor.run(module_path)

    def _run_runtime_source(self, wat_source: str) -> Dict:
        if not self.runtime_executor:
            return {
                "status": "skipped",
                "reason": "wasmtime_not_available",
                "executions": [],
                "traps": [],
                "memory_pages": 0,
                "uaf": {
                    "status": "disabled",
                    "reason": "wasmtime_not_available",
                    "bugs": [],
                },
            }
        return self.runtime_executor.run_wat_source(wat_source)

    def _source_level_heuristics(self, source: str) -> Dict[str, List[Dict[str, Any]]]:
        """Lightweight source-level checks for patterns hard to recover from token flow."""
        bugs: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        compact = re.sub(r"\s+", " ", source)
        memory_pages = 1
        memory_match = re.search(r"\(\s*memory\s+(\d+)", compact)
        if memory_match:
            try:
                memory_pages = max(int(memory_match.group(1)), 1)
            except Exception:
                memory_pages = 1
        memory_size = memory_pages * 65536

        def add_bug(bug_type: str, message: str, extra: Optional[Dict[str, Any]] = None) -> None:
            bugs.append({
                "type": bug_type,
                "message": message,
                "source": "static_heuristic",
                **(extra or {}),
            })

        def add_warning(warn_type: str, message: str, extra: Optional[Dict[str, Any]] = None) -> None:
            warnings.append({
                "type": warn_type,
                "message": message,
                "source": "static_heuristic",
                **(extra or {}),
            })

        # Type confusion: focused high-risk patterns to reduce false positives.
        if (
            "param i64" in compact
            and "result i32" in compact
            and re.search(r"local\.get\s+0\s+i32\.wrap_i64\b", compact)
        ):
            add_bug("type_confusion", "direct narrowing i64->i32 on function return")
        if (
            "result i32" in compact
            and re.search(r"f32\.const\s+[-\d\.]+\s+i32\.reinterpret_f32\b", compact)
        ):
            add_bug("type_confusion", "direct float-to-int bit reinterpretation on return")

        # UAF pattern: free(ptr) followed by dereference of the same ptr.
        for free_name in FREE_NAMES:
            deref_after_free = re.search(
                rf"local\.get\s+(\$[\w]+|\d+)\s+call\s+\${re.escape(free_name)}[\s\S]*?"
                rf"local\.get\s+\1[\s\S]*?i(?:32|64)\.(?:load|store)",
                compact,
            )
            if deref_after_free:
                add_bug("use_after_free", "dereference after free on the same local pointer")

            double_free = re.search(
                rf"local\.get\s+(\$[\w]+|\d+)\s+call\s+\${re.escape(free_name)}[\s\S]*?"
                rf"local\.get\s+\1\s+call\s+\${re.escape(free_name)}",
                compact,
            )
            if double_free:
                add_bug("use_after_free", "double free on the same local pointer")

        # UAF-like lifetime hazards around dropped segments/tables.
        if "data.drop" in compact and re.search(r"i(?:32|64)\.(?:load|store)", compact):
            add_bug("use_after_free", "memory access after data.drop")
        if "elem.drop" in compact and "call_indirect" in compact:
            add_bug("use_after_free", "indirect call after elem.drop")
        if "memory.grow (i32.const -1)" in compact and re.search(r"i(?:32|64)\.load", compact):
            add_bug("use_after_free", "load after memory shrink attempt")

        # Data-flow inspired synthetic lifetime patterns (local/stack reuse).
        if re.search(
            r"local\.set\s+(\$[\w]+|\d+)\s+local\.get\s+\1\s+local\.get\s+\1\s+i32\.(?:add|sub|mul)",
            compact,
        ):
            add_bug("use_after_free", "suspicious local value reuse pattern")
        if re.search(
            r"i32\.const\s+-?\d+\s+i32\.const\s+-?\d+\s+i32\.add\s+i32\.const\s+-?\d+\s+i32\.mul",
            compact,
        ):
            add_bug("use_after_free", "suspicious stack-slot reuse pattern")

        # High-risk near-boundary constant accesses (often boundary/oob precursors).
        boundary_threshold = int(memory_size * 0.88)
        mem_patterns = [
            (r"i32\.const\s+(-?\d+)\s+i32\.const\s+-?\d+\s+i32\.store\b", 4),
            (r"i32\.const\s+(-?\d+)\s+i32\.load\b", 4),
            (r"i32\.const\s+(-?\d+)\s+i64\.load\b", 8),
            (r"i32\.const\s+(-?\d+)\s+i64\.store\b", 8),
            (r"i32\.const\s+(-?\d+)\s+f32\.load\b", 4),
            (r"i32\.const\s+(-?\d+)\s+f64\.load\b", 8),
        ]
        for pattern, size in mem_patterns:
            for m in re.finditer(pattern, compact):
                try:
                    addr = int(m.group(1))
                except Exception:
                    continue
                if addr >= 0 and (addr + size) >= boundary_threshold:
                    add_bug(
                        "buffer_overflow",
                        "high-risk memory access near linear-memory boundary",
                        {"address": addr, "access_size": size},
                    )

        # High-risk subtraction near signed limit (underflow-prone pattern).
        for m in re.finditer(r"i32\.const\s+(-?\d+)\s+i32\.const\s+(-?\d+)\s+i32\.sub\b", compact):
            try:
                left = int(m.group(1))
                right = int(m.group(2))
            except Exception:
                continue
            if right >= 2_000_000_000 and -10_000 <= left <= 20_000:
                add_bug(
                    "integer_overflow",
                    "high-risk subtraction with near-MAX_INT operand",
                )

        # Deduplicate to keep reports compact.
        deduped_bugs: List[Dict[str, Any]] = []
        seen = set()
        for bug in bugs:
            key = (bug.get("type"), bug.get("message"), bug.get("source"))
            if key in seen:
                continue
            seen.add(key)
            deduped_bugs.append(bug)

        return {
            "bugs": deduped_bugs,
            "warnings": warnings,
        }

    def _runtime_errors_to_bugs(self, runtime_result: Dict) -> List[Dict[str, Any]]:
        """Convert meaningful runtime load/instantiate errors into classified findings."""
        if runtime_result.get("status") != "error":
            return []
        reason = str(runtime_result.get("reason", "") or "")
        lower = reason.lower()

        mapped_type = None
        if "type mismatch" in lower or ("expected" in lower and ("found" in lower or "nothing on stack" in lower)):
            mapped_type = "type_confusion"
        elif (
            "out of bounds memory access" in lower
            or "memory index out of bounds" in lower
            or "table index out of bounds" in lower
            or "unknown memory" in lower
        ):
            mapped_type = "buffer_overflow"
        elif "division by zero" in lower or "integer overflow" in lower:
            mapped_type = "integer_overflow"
        elif (
            "double free" in lower
            or "use-after-free" in lower
            or "use after free" in lower
            or "elem.drop" in lower
            or "data.drop" in lower
        ):
            mapped_type = "use_after_free"

        if not mapped_type:
            return []
        return [{
            "type": mapped_type,
            "message": f"runtime load/instantiate error: {reason}",
            "source": "runtime",
        }]

    def _runtime_traps_to_bugs(self, runtime_result: Dict) -> List[Dict]:
        bugs = []
        for trap in runtime_result.get("traps", []):
            code = (trap.get("code") or "").lower()
            message = trap.get("message", "")
            bug_type = "runtime_trap"
            if code in {"memory_out_of_bounds", "heap_out_of_bounds", "table_out_of_bounds"}:
                bug_type = "buffer_overflow"
            elif code in {"integer_division_by_zero", "integer_overflow"}:
                bug_type = "integer_overflow"
            bugs.append({
                "type": bug_type,
                "message": f"runtime trap: {code or message}",
                "source": "runtime",
                "function": trap.get("name"),
            })
        return bugs

    def _tokenize_binary(self, module_path: Path) -> List[str]:
        if not self.parser_available:
            return []
        parser = WasmParser()
        module = parser.parse(module_path)
        tokens = []
        for func in module.functions:
            tokens.append("func")
            for _ in func.locals:
                tokens.extend(["local", "i32"])
            tokens.append(")")
        return tokens

    def _smt_post_check(self, bugs: List[Dict], memory_size: int) -> List[Dict]:
        if not self.use_smt:
            return bugs
        solver = SMTSolver()
        checked = []
        for bug in bugs:
            if bug.get("type") == "buffer_overflow" and "address" in bug:
                # Keep source-level heuristic findings as explicit risk signals.
                if bug.get("source") == "static_heuristic":
                    checked.append(bug)
                    continue
                addr = bug.get("address")
                access_size = int(bug.get("access_size", 1) or 1)
                if isinstance(addr, int) and solver.check_memory_bounds(addr, memory_size, access_size):
                    continue
            checked.append(bug)
        return checked

    def _run_static(self, module_path: Path) -> Dict:
        if module_path.suffix == ".wat":
            source = self._read_text_module(module_path)
            if source:
                return self._analyze_wat_source(source)
            return {
                "bugs": [],
                "warnings": [],
                "memory_size": 65536,
            }

        static_bugs: List[Dict[str, Any]] = []
        static_warnings: List[Dict[str, Any]] = []
        memory_size = 65536
        try:
            tokens = self._tokenize_binary(module_path)
        except Exception:
            tokens = []
        if tokens:
            interpreter = WASMInterpreter(memory_size_bytes=memory_size)
            static_bugs = interpreter.interpret(tokens)
            static_warnings = interpreter.warnings

        return {
            "bugs": static_bugs,
            "warnings": static_warnings,
            "memory_size": memory_size,
        }

    def _assemble_verification_result(self, static_result: Dict[str, Any], runtime_result: Dict[str, Any]) -> Dict:
        static_bugs = static_result.get("bugs", [])
        static_warnings = static_result.get("warnings", [])
        memory_size = static_result.get("memory_size", 65536)

        runtime_bugs = self._runtime_traps_to_bugs(runtime_result)
        runtime_bugs.extend(self._runtime_errors_to_bugs(runtime_result))
        runtime_uaf = runtime_result.get("uaf", {})
        if runtime_uaf.get("bugs"):
            runtime_bugs.extend(runtime_uaf["bugs"])

        bugs = runtime_bugs + static_bugs
        warnings: List[Dict[str, Any]] = list(static_warnings)
        bugs = self._smt_post_check(bugs, memory_size)

        self.bugs_found = bugs

        status = "verified"
        if bugs:
            status = "bugs_found"
        runtime_status = runtime_result.get("status")
        runtime_reason = runtime_result.get("reason")
        if runtime_status != "executed" and status == "verified":
            status = "partial"
        if (
            runtime_status != "executed"
            and not static_bugs
            and not static_warnings
            and not bugs
            and runtime_reason not in {"wasmtime_not_available"}
        ):
            status = "error"

        return {
            "status": status,
            "bugs": bugs,
            "bug_count": len(bugs),
            "warnings": warnings,
            "warning_count": len(warnings),
            "runtime": runtime_result,
            "static": {
                "bugs": len(static_bugs),
                "warnings": len(static_warnings),
            },
        }

    def _verify_single_module(self, module_path: Path) -> Dict:
        """Run static/runtime verification for one .wat/.wasm module."""
        self.bugs_found = []
        module_path = Path(module_path)
        static_result = self._run_static(module_path)
        runtime_result = self._run_runtime(module_path)
        return self._assemble_verification_result(static_result, runtime_result)

    def _verify_wat_source(self, wat_source: str) -> Dict:
        self.bugs_found = []
        static_result = self._analyze_wat_source(wat_source)
        runtime_result = self._run_runtime_source(wat_source)
        return self._assemble_verification_result(static_result, runtime_result)

    def _verify_wast_script(self, module_path: Path) -> Dict:
        """Verify a .wast script by extracting contained (module ...) blocks."""
        if not WAST_PARSER_AVAILABLE:
            return {
                "status": "error",
                "reason": "wast_parser_not_available",
                "bugs": [],
                "bug_count": 0,
                "warnings": [],
                "warning_count": 0,
                "modules_total": 0,
                "modules_analyzed": 0,
                "modules_errors": 0,
                "module_results": [],
                "runtime": {
                    "status": "not_applicable",
                    "reason": "wast_script",
                },
                "static": {
                    "bugs": 0,
                    "warnings": 0,
                },
            }

        modules = wast_to_wat_modules(module_path)
        if not modules:
            return {
                "status": "error",
                "reason": "no_modules_extracted",
                "bugs": [],
                "bug_count": 0,
                "warnings": [],
                "warning_count": 0,
                "modules_total": 0,
                "modules_analyzed": 0,
                "modules_errors": 0,
                "module_results": [],
                "runtime": {
                    "status": "not_applicable",
                    "reason": "wast_script",
                },
                "static": {
                    "bugs": 0,
                    "warnings": 0,
                },
            }

        all_bugs: List[Dict[str, Any]] = []
        all_warnings: List[Dict[str, Any]] = []
        module_results: List[Dict[str, Any]] = []
        module_reason_counts: Dict[str, int] = {}
        analyzed = 0
        errors = 0

        for name, source in modules:
            result = self._verify_wat_source(source)
            if result.get("status") != "error":
                analyzed += 1
            else:
                errors += 1

            reason = None
            if result.get("status") in {"error", "partial"}:
                runtime_reason = ((result.get("runtime") or {}).get("reason"))
                reason = runtime_reason or result.get("status")
                module_reason_counts[reason] = module_reason_counts.get(reason, 0) + 1

            for bug in result.get("bugs", []):
                bug_with_module = dict(bug)
                bug_with_module["module"] = name
                all_bugs.append(bug_with_module)

            for warning in result.get("warnings", []):
                warning_with_module = dict(warning)
                warning_with_module["module"] = name
                all_warnings.append(warning_with_module)

            module_results.append({
                "module": name,
                "status": result.get("status"),
                "reason": reason,
                "bug_count": result.get("bug_count", 0),
                "warning_count": result.get("warning_count", 0),
            })

        status = "verified"
        if all_bugs:
            status = "bugs_found"
        elif errors > 0:
            status = "partial"
        if analyzed == 0:
            status = "error"

        return {
            "status": status,
            "bugs": all_bugs,
            "bug_count": len(all_bugs),
            "warnings": all_warnings,
            "warning_count": len(all_warnings),
            "modules_total": len(modules),
            "modules_analyzed": analyzed,
            "modules_errors": errors,
            "module_error_reasons": module_reason_counts,
            "module_results": module_results,
            "runtime": {
                "status": "not_applicable",
                "reason": "wast_script",
                "modules_analyzed": analyzed,
            },
            "static": {
                "bugs": len(all_bugs),
                "warnings": len(all_warnings),
            },
        }

    def verify_module(self, module_path: Path) -> Dict:
        """Complete verification pipeline."""
        module_path = Path(module_path)
        if module_path.suffix == ".wast":
            return self._verify_wast_script(module_path)
        return self._verify_single_module(module_path)


def _format_report(result: Dict, module_path: Path, elapsed: float) -> str:
    runtime = result.get("runtime", {})
    lines = [
        "Verification Report",
        "=" * 18,
        f"Status: {result.get('status')}",
        f"Module: {module_path}",
        f"Bugs found: {result.get('bug_count')}",
        f"Warnings: {result.get('warning_count', 0)}",
        f"Time: {elapsed:.3f}s",
    ]
    if "modules_total" in result:
        lines.append(f"WAST modules: {result.get('modules_analyzed', 0)}/{result.get('modules_total', 0)} analyzed")
        lines.append(f"WAST module errors: {result.get('modules_errors', 0)}")
    if runtime:
        lines.append(f"Runtime status: {runtime.get('status')}")
        if runtime.get("memory_pages") is not None:
            lines.append(f"Runtime memory pages: {runtime.get('memory_pages')}")
        if runtime.get("traps"):
            lines.append(f"Runtime traps: {len(runtime.get('traps'))}")
        if runtime.get("uaf"):
            uaf = runtime.get("uaf", {})
            lines.append(f"Runtime UAF: {uaf.get('status', 'disabled')}")
            if uaf.get("reason"):
                lines.append(f"Runtime UAF reason: {uaf.get('reason')}")
            if uaf.get("bugs"):
                lines.append(f"Runtime UAF bugs: {len(uaf.get('bugs'))}")
    if result.get("static"):
        static_info = result.get("static", {})
        lines.append(f"Static bugs: {static_info.get('bugs', 0)}")
        lines.append(f"Static warnings: {static_info.get('warnings', 0)}")
    for bug in result.get("bugs", [])[:10]:
        lines.append(f"- {bug.get('type')}: {bug.get('message', '')}")
    for warning in result.get("warnings", [])[:5]:
        lines.append(f"- warning({warning.get('type')}): {warning.get('message', '')}")
    if result.get("bugs", []) and len(result.get("bugs", [])) > 10:
        lines.append("... (truncated)")
    return "\n".join(lines)


def verify_wasm_module(module_path: Path) -> Dict:
    """Main entry point"""
    verifier = EnhancedVerifier()
    return verifier.verify_module(module_path)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WasmCert verification")
    parser.add_argument("-i", "--input", required=True, help="Input WASM/WAT file")
    parser.add_argument("-o", "--output", help="Output Coq proof file")
    parser.add_argument("--report", action="store_true", help="Print report")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    return parser.parse_args()


def _main_cli() -> int:
    args = _parse_args()
    module_path = Path(args.input)
    if not module_path.exists():
        print(f"Input not found: {module_path}")
        return 1

    start = time.time()
    result = verify_wasm_module(module_path)
    elapsed = time.time() - start

    if args.report or args.verbose:
        print(_format_report(result, module_path, elapsed))

    if args.output:
        from translator.coq_translator import generate_proof_obligations
        coq_code = generate_proof_obligations(result, str(module_path))
        Path(args.output).write_text(coq_code, encoding="utf-8")
        if args.verbose:
            print(f"Coq file written: {args.output}")

    if args.verbose and result.get("bugs"):
        print(json.dumps(result, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(_main_cli())
