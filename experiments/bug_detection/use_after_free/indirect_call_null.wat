(module
  (table 1 funcref)
  (func $uaf (export "test")
    i32.const 0
    call_indirect))  ;; Null funcref
