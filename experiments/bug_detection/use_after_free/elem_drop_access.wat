(module
  (table 10 funcref)
  (elem func $f)
  (func $f (result i32) (i32.const 42))
  (func $uaf (export "test")
    (elem.drop 0)
    i32.const 0
    call_indirect (result i32)))