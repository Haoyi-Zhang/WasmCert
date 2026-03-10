(module
  (func $overflow (export "test") (result i32)
    i32.const 2147483647  ;; MAX_INT32
    i32.const 1
    i32.add))