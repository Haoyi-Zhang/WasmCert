(module
  (memory 1)
  (func $memcpy_overflow (export "test")
    (memory.copy
      (i32.const 60000)  ;; Dest
      (i32.const 0)      ;; Source
      (i32.const 10000))))  ;; Size - causes overflow
