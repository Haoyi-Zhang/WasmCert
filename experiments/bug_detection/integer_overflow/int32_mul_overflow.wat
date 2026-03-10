(module
  (func $overflow (export "test") (result i32)
    i32.const 100000
    i32.const 100000
    i32.mul))