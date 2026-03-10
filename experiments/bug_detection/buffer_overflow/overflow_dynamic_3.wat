(module
  ;; Loop with accumulator - overflow after N iterations
  (memory 1)
  (func $loop_overflow (param $n i32)
    (local $addr i32)
    (local $i i32)
    i32.const 60000
    local.set $addr
    (block $exit
      (loop $continue
        ;; Write at addr (eventually overflows)
        local.get $addr
        i32.const 1
        i32.store
        ;; addr += 2000
        local.get $addr
        i32.const 2000
        i32.add
        local.set $addr
        ;; i++
        local.get $i
        i32.const 1
        i32.add
        local.set $i
        ;; if i < n, continue
        local.get $i
        local.get $n
        i32.lt_s
        br_if $continue)))
  (export "loop_overflow" (func $loop_overflow)))
