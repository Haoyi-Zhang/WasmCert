(module
  ;; Conditional overflow - only triggers in specific branch
  (memory 1)
  (func $conditional_overflow (param $flag i32)
    local.get $flag
    (if
      (then
        ;; Overflow only in this branch
        i32.const 80000
        i32.const 99
        i32.store)))
  (export "conditional_overflow" (func $conditional_overflow)))
