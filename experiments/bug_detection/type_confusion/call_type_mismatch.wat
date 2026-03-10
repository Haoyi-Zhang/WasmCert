(module
  (func $f (param i32) (result i32)
    local.get 0)
  (func $type_error (export "test")
    i64.const 42
    call $f
    drop))