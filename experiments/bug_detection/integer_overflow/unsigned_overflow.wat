(module
  (func $overflow (export "test") (result i32)
    i32.const 4294967295  ;; MAX_UINT32
    i32.const 1
    i32.add))