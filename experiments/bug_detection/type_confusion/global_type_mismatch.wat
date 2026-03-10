(module
  (global $g (mut i32) (i32.const 0))
  (func $type_error (export "test")
    i64.const 42
    global.set $g))