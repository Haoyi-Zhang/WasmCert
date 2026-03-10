(module
  (memory 1)
  (func $overflow (export "test")
    (memory.fill
      (i32.const 65500)
      (i32.const 0)
      (i32.const 100))))  ;; Fills beyond bounds
