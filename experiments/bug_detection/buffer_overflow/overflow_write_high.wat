(module
  (memory 1)  ;; 1 page = 64KB (65536 bytes)
  (func $overflow_write (export "overflow_write")
    ;; Write at address 65535 (last valid byte)
    ;; Then write at 65536 (first invalid byte)
    i32.const 65536  ;; Address beyond memory bounds
    i32.const 42
    i32.store)
)
