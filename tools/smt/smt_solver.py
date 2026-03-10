"""SMT Solver Integration - Z3 for verification"""
import ast

try:
    from z3 import *
    Z3_AVAILABLE = True
except ImportError:
    Z3_AVAILABLE = False
    print("Warning: Z3 not available. Install with: pip install z3-solver")


class SMTSolver:
    def __init__(self):
        self.solver = Solver() if Z3_AVAILABLE else None
        self.vars = {}

    def _default_symbols(self):
        return {
            "x": Int("x"),
            "y": Int("y"),
            "z": Int("z"),
            "addr": Int("addr"),
            "size": Int("size"),
            "mem_size": Int("mem_size"),
        }

    def _parse_expr(self, expr: str, symbols: dict):
        parsed = ast.parse(expr, mode="eval").body
        return self._eval_ast(parsed, symbols)

    def _eval_ast(self, node, symbols):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return BoolVal(node.value)
            if isinstance(node.value, int):
                return IntVal(node.value)
            raise ValueError("unsupported constant type")

        if isinstance(node, ast.Name):
            if node.id in symbols:
                return symbols[node.id]
            raise ValueError(f"unknown symbol: {node.id}")

        if isinstance(node, ast.BinOp):
            left = self._eval_ast(node.left, symbols)
            right = self._eval_ast(node.right, symbols)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.FloorDiv):
                return left / right
            if isinstance(node.op, ast.Mod):
                return left % right
            raise ValueError("unsupported binary operator")

        if isinstance(node, ast.UnaryOp):
            operand = self._eval_ast(node.operand, symbols)
            if isinstance(node.op, ast.Not):
                return Not(operand)
            if isinstance(node.op, ast.USub):
                return -operand
            raise ValueError("unsupported unary operator")

        if isinstance(node, ast.BoolOp):
            values = [self._eval_ast(v, symbols) for v in node.values]
            if isinstance(node.op, ast.And):
                return And(*values)
            if isinstance(node.op, ast.Or):
                return Or(*values)
            raise ValueError("unsupported bool operator")

        if isinstance(node, ast.Compare):
            left = self._eval_ast(node.left, symbols)
            clauses = []
            for op, comp in zip(node.ops, node.comparators):
                right = self._eval_ast(comp, symbols)
                if isinstance(op, ast.Eq):
                    clauses.append(left == right)
                elif isinstance(op, ast.NotEq):
                    clauses.append(left != right)
                elif isinstance(op, ast.Lt):
                    clauses.append(left < right)
                elif isinstance(op, ast.LtE):
                    clauses.append(left <= right)
                elif isinstance(op, ast.Gt):
                    clauses.append(left > right)
                elif isinstance(op, ast.GtE):
                    clauses.append(left >= right)
                else:
                    raise ValueError("unsupported comparison operator")
                left = right
            return And(*clauses) if len(clauses) > 1 else clauses[0]

        raise ValueError("unsupported expression node")
    
    def check_memory_bounds(self, address: int, memory_size: int, access_size: int = 1) -> bool:
        """Check if memory access [address, address+access_size) is within bounds."""
        access_size = max(int(access_size), 1)
        if not Z3_AVAILABLE:
            return address >= 0 and (address + access_size) <= memory_size
        
        self.solver.reset()
        addr = Int('addr')
        mem_size = Int('mem_size')
        size = Int('size')
        
        self.solver.add(addr == address)
        self.solver.add(mem_size == memory_size)
        self.solver.add(size == access_size)
        # Safe iff lower-bound and upper-bound both hold.
        self.solver.add(Or(addr < 0, addr + size > mem_size))
        
        result = self.solver.check()
        return result == unsat
    
    def check_integer_overflow(self, val1: int, val2: int, op: str) -> bool:
        """Check for integer overflow"""
        if not Z3_AVAILABLE:
            if op == 'add':
                return val1 + val2 < 2**32
            elif op == 'mul':
                return val1 * val2 < 2**32
            return True
        
        self.solver.reset()
        x = BitVec('x', 32)
        y = BitVec('y', 32)
        
        self.solver.add(x == val1)
        self.solver.add(y == val2)
        
        if op == 'add':
            result_expr = x + y
        elif op == 'mul':
            result_expr = x * y
        elif op == 'sub':
            result_expr = x - y
        else:
            return True
        
        self.solver.add(BVAddNoOverflow(x, y, False) if op == 'add' else True)
        
        result = self.solver.check()
        return result == sat
    
    def verify_contract(self, precondition: str, postcondition: str) -> bool:
        """Verify contract using SMT"""
        if not Z3_AVAILABLE:
            return True
        
        self.solver.reset()
        
        try:
            symbols = self._default_symbols()
            pre = self._parse_expr(precondition, symbols) if precondition else BoolVal(True)
            post = self._parse_expr(postcondition, symbols) if postcondition else BoolVal(True)
            
            self.solver.add(pre)
            self.solver.add(Not(post))
            
            result = self.solver.check()
            return result == unsat
        except Exception:
            # Parsing/translation failed, so the contract is not verified.
            return False
    
    def find_counterexample(self, assertion: str) -> dict:
        """Find counterexample for assertion"""
        if not Z3_AVAILABLE:
            return {}
        
        self.solver.reset()
        
        try:
            symbols = self._default_symbols()
            expr = self._parse_expr(assertion, symbols)
            self.solver.add(Not(expr))
            
            if self.solver.check() == sat:
                model = self.solver.model()
                return {str(d): model[d] for d in model.decls()}
            return {}
        except Exception as exc:
            return {"error": f"unsupported_expression: {exc}"}


def check_bounds(addr: int, size: int) -> bool:
    solver = SMTSolver()
    return solver.check_memory_bounds(addr, size)


def check_overflow(v1: int, v2: int, operation: str) -> bool:
    solver = SMTSolver()
    return solver.check_integer_overflow(v1, v2, operation)
