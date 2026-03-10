(module
  (func $int_overflow (result i32)
    ;; Maximum i32 value + 1
    i32.const 2147483647
    i32.const 1
    i32.add)  ;; This overflows
  (export "overflow" (func $int_overflow)))