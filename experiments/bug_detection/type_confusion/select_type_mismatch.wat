(module
  (func $type_error (export "test") (result i32)
    i32.const 1
    i64.const 2
    i32.const 1
    select))
