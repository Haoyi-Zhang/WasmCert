(module
  (func $rem_zero (export "test") (result i32)
    i32.const 100
    i32.const 0
    i32.rem_s))