(module
  (memory 1)
  (func $type_error (export "test")
    i32.const 0
    i64.const 42
    i32.store))  ;; Trying to store i64 with i32.store
