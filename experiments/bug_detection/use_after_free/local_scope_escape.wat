(module
  (func $uaf (export "test") (result i32)
    (local $ptr i32)
    (block
      (local.set $ptr (i32.const 100)))
    local.get $ptr  ;; Using local after scope
    i32.load))