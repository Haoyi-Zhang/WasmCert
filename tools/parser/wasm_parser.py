"""
WASM Binary Parser

Parses WebAssembly binary format and extracts module structure.
"""

from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass


@dataclass
class WasmFunction:
    """Represents a WASM function"""
    index: int
    type_index: int
    locals: List[str]
    body: bytes
    name: Optional[str] = None


@dataclass
class WasmMemory:
    """Represents WASM linear memory"""
    min_pages: int
    max_pages: Optional[int] = None


@dataclass
class WasmModule:
    """Represents a parsed WASM module"""
    types: List[tuple]  # Function type signatures
    functions: List[WasmFunction]
    memories: List[WasmMemory]
    globals: List[dict]
    exports: List[dict]
    imports: List[dict]
    start_function: Optional[int] = None


class WasmParser:
    """Parser for WebAssembly binary format"""
    
    def __init__(self):
        self.wasm_available = self._check_wasm_library()
    
    def _check_wasm_library(self) -> bool:
        """Check if wasmparser library is available"""
        try:
            import wasmparser
            return True
        except ImportError:
            return False
    
    def parse(self, wasm_file: Path) -> WasmModule:
        """
        Parse a WASM binary file
        
        Args:
            wasm_file: Path to WASM binary
            
        Returns:
            Parsed WasmModule
        """
        if not wasm_file.exists():
            raise FileNotFoundError(f"WASM file not found: {wasm_file}")
        
        # Read binary
        wasm_bytes = wasm_file.read_bytes()
        
        # Check magic number
        if wasm_bytes[:4] != b'\x00asm':
            raise ValueError("Invalid WASM magic number")
        
        # Parse using wasmparser if available
        if self.wasm_available:
            return self._parse_with_wasmparser(wasm_bytes)
        raise RuntimeError("wasmparser is required to parse wasm binaries")
    
    def _parse_with_wasmparser(self, wasm_bytes: bytes) -> WasmModule:
        """Parse using wasmparser library"""
        try:
            import wasmparser
            
            module = WasmModule(
                types=[],
                functions=[],
                memories=[],
                globals=[],
                exports=[],
                imports=[]
            )
            function_type_indices: List[int] = []
            
            # Parse sections
            for section in wasmparser.parse(wasm_bytes):
                if section['section_name'] == 'Type':
                    module.types = section['types']
                elif section['section_name'] == 'Function':
                    function_type_indices = section.get('type_indices', [])
                elif section['section_name'] == 'Memory':
                    for mem in section['memories']:
                        module.memories.append(
                            WasmMemory(
                                min_pages=mem['limits']['initial'],
                                max_pages=mem['limits'].get('maximum')
                            )
                        )
                elif section['section_name'] == 'Code':
                    for idx, code in enumerate(section['codes']):
                        type_index = function_type_indices[idx] if idx < len(function_type_indices) else 0
                        module.functions.append(
                            WasmFunction(
                                index=idx,
                                type_index=type_index,
                                locals=code.get('locals', []),
                                body=code.get('body', b'')
                            )
                        )
            
            return module
            
        except Exception as e:
            raise RuntimeError(f"Failed to parse WASM: {e}")
    
    def _parse_simplified(self, wasm_bytes: bytes) -> WasmModule:
        """
        Simplified parser without external dependencies
        Only extracts basic structure for demonstration
        """
        module = WasmModule(
            types=[],
            functions=[],
            memories=[WasmMemory(min_pages=1, max_pages=10)],
            globals=[],
            exports=[],
            imports=[]
        )
        
        # Add a dummy function for demonstration
        module.functions.append(
            WasmFunction(
                index=0,
                type_index=0,
                locals=[],
                body=b'',
                name='main'
            )
        )
        
        return module
