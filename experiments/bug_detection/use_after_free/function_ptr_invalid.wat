(module
  (table 1 funcref)
  (func $uaf (export "test")
    i32.const 999  ;; Invalid function index
    call_indirect))