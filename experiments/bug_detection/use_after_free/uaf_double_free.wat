(module
  ;; Double free vulnerability
  (memory 1)
  
  (import "env" "malloc" (func $malloc (param i32) (result i32)))
  (import "env" "free" (func $free (param i32)))
  
  (func $double_free
    (local $ptr i32)
    ;; Allocate
    i32.const 32
    call $malloc
    local.set $ptr
    
    ;; First free
    local.get $ptr
    call $free
    
    ;; Double free - dangerous!
    local.get $ptr
    call $free)
  
  (export "double_free" (func $double_free)))
