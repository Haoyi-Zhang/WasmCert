(module
  (memory 1)
  (func $overflow (export "test") (result i64)
    i32.const 65530  ;; 65530 + 8 = 65538 > 65536
    i64.load))