(module
  (memory 1)
  (func $overflow (export "test")
    (local $i i32)
    (local.set $i (i32.const 0))
    (block $break
      (loop $continue
        (i32.store
          (local.get $i)
          (i32.const 42))
        (local.set $i
          (i32.add (local.get $i) (i32.const 4)))
        (br_if $continue
          (i32.lt_u (local.get $i) (i32.const 70000)))))))  ;; Overflow
