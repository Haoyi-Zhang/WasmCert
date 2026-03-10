(module
  ;; Symbolic integer overflow - depends on input
  (func $symbolic_overflow (param $a i32) (param $b i32) (result i32)
    ;; a + b could overflow if a and b are large
    local.get $a
    local.get $b
    i32.add)
  (export "symbolic_overflow" (func $symbolic_overflow)))
