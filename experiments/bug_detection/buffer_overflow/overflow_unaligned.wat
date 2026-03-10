(module
  (memory 1)
  (func $overflow (export "test")
    i32.const 65535  ;; Unaligned i32 store at boundary
    i32.const 42
    i32.store))