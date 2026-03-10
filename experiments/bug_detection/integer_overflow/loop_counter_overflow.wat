(module
  (func $overflow (export "test") (result i32)
    (local $i i32)
    (local.set $i (i32.const 2147483647))
    (block $break
      (loop $continue
        (local.set $i (i32.add (local.get $i) (i32.const 1)))
        (br_if $continue (i32.const 1))))
    (local.get $i)))
