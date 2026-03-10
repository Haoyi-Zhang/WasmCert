(module
  (memory 1)
  (func $overflow (export "test") (result i32)
    (drop (memory.grow (i32.const 1)))
    i32.const 100000  ;; Beyond even grown memory
    i32.load))