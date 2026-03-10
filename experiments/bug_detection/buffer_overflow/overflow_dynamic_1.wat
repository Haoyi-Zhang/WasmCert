(module
  ;; Dynamic address overflow - static analysis cannot determine value
  (memory 1)
  (func $dynamic_overflow (param $base i32) (result i32)
    ;; Address computed at runtime
    local.get $base
    i32.const 70000
    i32.add
    i32.const 42
    i32.store
    i32.const 0)
  (export "dynamic_overflow" (func $dynamic_overflow)))
