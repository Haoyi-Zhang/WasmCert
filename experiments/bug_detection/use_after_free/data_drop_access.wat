(module
  (memory 1)
  (data (i32.const 0) "test")
  (func $uaf (export "test")
    (data.drop 0)
    i32.const 0
    i32.load))