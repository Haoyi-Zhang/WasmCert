(module
  (table 10 funcref)
  (func $f (result i32) (i32.const 42))
  (func $uaf (export "test") (result i32)
    i32.const 0
    call_indirect (result i32)))  ;; Table might be empty
