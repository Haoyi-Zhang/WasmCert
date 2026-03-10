(module
  (func $type_error (export "test") (result i32)
    i32.const 1
    if (result i64)
      i64.const 42
    else
      i64.const 0
    end
    drop
    i32.const 0))