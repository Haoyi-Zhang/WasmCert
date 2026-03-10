(module
  ;; External input overflow - value from function parameter
  (memory 1)
  (func $ext_input (param $user_addr i32)
    ;; User-provided address - could be out of bounds
    local.get $user_addr
    i32.const 99
    i32.store)
  (export "ext_input" (func $ext_input)))
