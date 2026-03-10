(module
  (func $overflow (export "test") (result i64)
    i64.const 9223372036854775807  ;; MAX_INT64
    i64.const 1
    i64.add))