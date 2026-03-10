(module
  (func $overflow (export "test") (result i32)
    i32.const -2147483648
    i32.const -1
    i32.div_s))  ;; Results in overflow
