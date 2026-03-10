(module
  (func $underflow (export "test") (result i32)
    i32.const -2147483648  ;; MIN_INT32
    i32.const 1
    i32.sub))