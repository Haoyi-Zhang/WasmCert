(module
  ;; Symbolic path overflow - requires symbolic execution
  (memory 1)
  (func $symbolic_path (param $x i32) (param $y i32)
    (local $addr i32)
    ;; addr = x * y (symbolic, could be anything)
    local.get $x
    local.get $y
    i32.mul
    local.set $addr
    
    ;; Only overflow if x*y > 65536, but static analysis can't determine this
    local.get $addr
    i32.const 42
    i32.store)
  (export "symbolic_path" (func $symbolic_path)))
