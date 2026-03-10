(module
  ;; Shift-based address calculation
  (memory 1)
  (func $shift_addr (param $idx i32)
    ;; addr = idx << 16 (could be huge)
    local.get $idx
    i32.const 16
    i32.shl
    i32.const 1
    i32.store)
  (export "shift_addr" (func $shift_addr)))
