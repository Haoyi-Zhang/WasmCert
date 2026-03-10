(module
  (memory 2)
  (func $uaf (export "test") (result i32)
    (drop (memory.grow (i32.const -1)))  ;; Try to shrink
    i32.const 70000  ;; Access freed memory
    i32.load))