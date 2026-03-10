(module
  ;; Type mismatch in select - different types for branches
  (memory 1)
  (func $type_select (param $flag i32) (result i32)
    (local $x i32)
    (local $y i64)
    i32.const 100
    local.set $x
    i64.const 200
    local.set $y
    ;; This should be caught: select with different types
    local.get $x
    local.get $y
    i32.wrap_i64
    local.get $flag
    select)
  (export "type_select" (func $type_select)))
