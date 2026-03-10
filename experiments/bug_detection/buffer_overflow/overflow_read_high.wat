(module
  (memory 1)
  (func $overflow_read (export "test") (result i32)
    i32.const 65536  ;; Beyond 64KB
    i32.load))