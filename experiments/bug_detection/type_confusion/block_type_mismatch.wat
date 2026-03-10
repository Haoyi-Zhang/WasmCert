(module
  (func $type_error (export "test") (result i32)
    (block (result i64)
      (i64.const 42))
    drop
    i32.const 0))