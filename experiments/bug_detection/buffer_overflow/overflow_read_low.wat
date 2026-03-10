(module
  (memory 1)
  (func $overflow_read (export "test") (result i32)
    i32.const -1  ;; Negative address
    i32.load))