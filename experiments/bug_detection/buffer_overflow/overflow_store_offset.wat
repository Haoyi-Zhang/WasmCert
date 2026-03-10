(module
  (memory 1)
  (func $overflow (export "test")
    i32.const 65534
    i32.const 42
    i32.store offset=4))  ;; 65534 + 4 = 65538
