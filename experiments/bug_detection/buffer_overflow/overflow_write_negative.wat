(module
  (memory 1)
  (func $overflow_write (export "test")
    i32.const -100
    i32.const 42
    i32.store))