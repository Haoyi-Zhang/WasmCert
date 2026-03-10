(module
  (table 1 funcref)
  (func $f (result i32) (i32.const 42))
  (func $type_error (export "test")
    i32.const 0
    ref.null func
    table.set 0))