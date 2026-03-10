(module
  (memory 1)
  (func $uaf (export "test")
    (memory.copy
      (i32.const 100)
      (i32.const 100)
      (i32.const 10))))  ;; Overlapping copy
