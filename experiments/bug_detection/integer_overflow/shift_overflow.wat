(module
  (func $overflow (export "test") (result i32)
    i32.const 1
    i32.const 33  ;; Shift by 33 bits (more than 32)
    i32.shl))