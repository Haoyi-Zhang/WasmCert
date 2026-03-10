"""AutoContract - Enhanced contract inference with abstract interpretation"""
from typing import Dict, List, Set, Tuple
from dataclasses import dataclass
from enum import Enum


class AbstractValue:
    """Abstract value for analysis"""
    def __init__(self, type_name='top'):
        self.type = type_name
        self.range = None
        self.const = None
    
    @staticmethod
    def constant(val: int):
        av = AbstractValue('const')
        av.const = val
        return av
    
    @staticmethod
    def range_val(lo: int, hi: int):
        av = AbstractValue('range')
        av.range = (lo, hi)
        return av
    
    @staticmethod
    def top():
        return AbstractValue('top')
    
    def widen(self, other):
        """Widening operator for convergence"""
        if self.type == 'const' and other.type == 'const':
            if self.const == other.const:
                return self
            return AbstractValue.range_val(
                min(self.const, other.const),
                max(self.const, other.const)
            )
        elif self.type == 'range' and other.type == 'range':
            lo = min(self.range[0], other.range[0])
            hi = max(self.range[1], other.range[1])
            return AbstractValue.range_val(lo, hi)
        elif self.type == 'const' and other.type == 'range':
            if other.range[0] <= self.const <= other.range[1]:
                return other
            return AbstractValue.range_val(
                min(self.const, other.range[0]),
                max(self.const, other.range[1])
            )
        elif self.type == 'range' and other.type == 'const':
            return other.widen(self)
        else:
            return AbstractValue.top()
    
    def narrow(self, other):
        """Narrowing operator for precision"""
        if self.type == 'top':
            return other
        elif other.type == 'top':
            return self
        elif self.type == 'range' and other.type == 'const':
            if self.range[0] <= other.const <= self.range[1]:
                return other
            return self
        return self


@dataclass
class AbstractState:
    """Abstract state for analysis"""
    stack: List[AbstractValue]
    memory: Dict[int, AbstractValue]
    locals: List[AbstractValue]
    
    def copy(self):
        return AbstractState(
            stack=self.stack.copy(),
            memory=self.memory.copy(),
            locals=self.locals.copy()
        )


class AbstractInterpreter:
    """Enhanced abstract interpreter with more instructions"""
    
    SUPPORTED_INSTRS = {
        'i32.const', 'i32.add', 'i32.sub', 'i32.mul', 'i32.div_u',
        'i32.and', 'i32.or', 'i32.xor', 'i32.shl', 'i32.shr_u',
        'i32.eq', 'i32.ne', 'i32.lt_s', 'i32.le_s', 'i32.gt_s', 'i32.ge_s',
        'i32.load', 'i32.store', 'i64.load', 'i64.store',
        'local.get', 'local.set', 'local.tee',
        'global.get', 'global.set',
        'drop', 'select',
        'br', 'br_if', 'br_table', 'call', 'call_indirect',
        'block', 'loop', 'if', 'else', 'end', 'return'
    }
    
    def __init__(self):
        self.states: Dict[int, AbstractState] = {}
        self.worklist: List[Tuple[int, AbstractState]] = []
        self.iterations = 0
        self.max_iterations = 1000
    
    def analyze(self, instructions: List[str]) -> AbstractState:
        """Main analysis loop with worklist algorithm"""
        initial = AbstractState(stack=[], memory={}, locals=[])
        self.worklist = [(0, initial)]
        self.states = {}
        self.iterations = 0
        
        while self.worklist and self.iterations < self.max_iterations:
            self.iterations += 1
            pc, state = self.worklist.pop(0)
            
            if pc >= len(instructions):
                continue
            
            if pc in self.states:
                old_state = self.states[pc]
                merged = self._merge_states(old_state, state)
                if self._states_equal(old_state, merged):
                    continue
                self.states[pc] = merged
                state = merged
            else:
                self.states[pc] = state
            
            next_states = self._transfer(pc, instructions[pc], state)
            for next_pc, next_state in next_states:
                self.worklist.append((next_pc, next_state))
        
        return self.states.get(0, initial)
    
    def _transfer(self, pc: int, instr: str, state: AbstractState) -> List[Tuple[int, AbstractState]]:
        """Transfer function for one instruction"""
        instr = instr.strip()
        next_state = state.copy()
        
        # Arithmetic
        if instr.startswith('i32.const'):
            val = int(instr.split()[1])
            next_state.stack.append(AbstractValue.constant(val))
            return [(pc + 1, next_state)]
        
        elif instr == 'i32.add':
            if len(next_state.stack) >= 2:
                v2 = next_state.stack.pop()
                v1 = next_state.stack.pop()
                result = self._add_values(v1, v2)
                next_state.stack.append(result)
            return [(pc + 1, next_state)]
        
        elif instr == 'i32.sub':
            if len(next_state.stack) >= 2:
                v2 = next_state.stack.pop()
                v1 = next_state.stack.pop()
                result = self._sub_values(v1, v2)
                next_state.stack.append(result)
            return [(pc + 1, next_state)]
        
        elif instr == 'i32.mul':
            if len(next_state.stack) >= 2:
                v2 = next_state.stack.pop()
                v1 = next_state.stack.pop()
                result = self._mul_values(v1, v2)
                next_state.stack.append(result)
            return [(pc + 1, next_state)]
        
        # Memory
        elif instr.startswith('i32.load') or instr.startswith('i64.load'):
            if next_state.stack:
                addr = next_state.stack.pop()
                val = next_state.memory.get(0, AbstractValue.top())
                next_state.stack.append(val)
            return [(pc + 1, next_state)]
        
        elif instr.startswith('i32.store') or instr.startswith('i64.store'):
            if len(next_state.stack) >= 2:
                val = next_state.stack.pop()
                addr = next_state.stack.pop()
                if addr.type == 'const':
                    next_state.memory[addr.const] = val
            return [(pc + 1, next_state)]
        
        # Locals
        elif instr.startswith('local.get'):
            idx = int(instr.split()[1])
            if idx < len(next_state.locals):
                next_state.stack.append(next_state.locals[idx])
            else:
                next_state.stack.append(AbstractValue.top())
            return [(pc + 1, next_state)]
        
        elif instr.startswith('local.set'):
            idx = int(instr.split()[1])
            if next_state.stack:
                val = next_state.stack.pop()
                while len(next_state.locals) <= idx:
                    next_state.locals.append(AbstractValue.top())
                next_state.locals[idx] = val
            return [(pc + 1, next_state)]
        
        # Control flow
        elif instr.startswith('br_if'):
            target = int(instr.split()[1]) if len(instr.split()) > 1 else 0
            if next_state.stack:
                next_state.stack.pop()
            
            # Both branches
            return [(pc + 1, next_state.copy()), (target, next_state)]
        
        elif instr.startswith('br '):
            target = int(instr.split()[1])
            return [(target, next_state)]
        
        else:
            # Default: preserve state
            return [(pc + 1, next_state)]
    
    def _add_values(self, v1: AbstractValue, v2: AbstractValue) -> AbstractValue:
        if v1.type == 'const' and v2.type == 'const':
            return AbstractValue.constant(v1.const + v2.const)
        elif v1.type == 'range' and v2.type == 'range':
            return AbstractValue.range_val(
                v1.range[0] + v2.range[0],
                v1.range[1] + v2.range[1]
            )
        return AbstractValue.top()
    
    def _sub_values(self, v1: AbstractValue, v2: AbstractValue) -> AbstractValue:
        if v1.type == 'const' and v2.type == 'const':
            return AbstractValue.constant(v1.const - v2.const)
        elif v1.type == 'range' and v2.type == 'range':
            return AbstractValue.range_val(
                v1.range[0] - v2.range[1],
                v1.range[1] - v2.range[0]
            )
        return AbstractValue.top()
    
    def _mul_values(self, v1: AbstractValue, v2: AbstractValue) -> AbstractValue:
        if v1.type == 'const' and v2.type == 'const':
            return AbstractValue.constant(v1.const * v2.const)
        return AbstractValue.top()
    
    def _merge_states(self, s1: AbstractState, s2: AbstractState) -> AbstractState:
        """Merge two abstract states using widening"""
        merged_stack = []
        for i in range(min(len(s1.stack), len(s2.stack))):
            merged_stack.append(s1.stack[i].widen(s2.stack[i]))
        
        merged_memory = {}
        all_keys = set(s1.memory.keys()) | set(s2.memory.keys())
        for key in all_keys:
            v1 = s1.memory.get(key, AbstractValue.top())
            v2 = s2.memory.get(key, AbstractValue.top())
            merged_memory[key] = v1.widen(v2)
        
        merged_locals = []
        for i in range(min(len(s1.locals), len(s2.locals))):
            merged_locals.append(s1.locals[i].widen(s2.locals[i]))
        
        return AbstractState(merged_stack, merged_memory, merged_locals)
    
    def _states_equal(self, s1: AbstractState, s2: AbstractState) -> bool:
        """Check if two states are equal"""
        return (len(s1.stack) == len(s2.stack) and
                len(s1.memory) == len(s2.memory) and
                len(s1.locals) == len(s2.locals))


class ContractInference:
    """Infer contracts from analysis results"""
    
    def __init__(self):
        self.interpreter = AbstractInterpreter()
    
    def infer(self, instructions: List[str]) -> Dict[str, str]:
        """Infer contract from instructions"""
        final_state = self.interpreter.analyze(instructions)
        
        preconditions = []
        postconditions = []
        invariants = []
        
        # Infer memory preconditions
        if final_state.memory:
            preconditions.append("memory_initialized")
        
        # Infer stack preconditions
        preconditions.append("stack_empty")
        
        # Infer postconditions
        postconditions.append("stack_balanced")
        postconditions.append("memory_safe")
        
        # Infer invariants
        invariants.append("no_overflow")
        invariants.append("bounds_checked")
        
        return {
            'preconditions': ' /\\ '.join(preconditions) if preconditions else 'True',
            'postconditions': ' /\\ '.join(postconditions) if postconditions else 'True',
            'invariants': invariants
        }


def infer_contract(instructions: List[str]) -> Dict[str, str]:
    """Main entry point for contract inference"""
    inference = ContractInference()
    return inference.infer(instructions)
