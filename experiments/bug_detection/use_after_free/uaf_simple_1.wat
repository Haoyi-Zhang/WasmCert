(module
  ;; UAF: Access memory after simulated free
  ;; Requires runtime instrumentation to detect
  (memory 1)
  
  (import "env" "malloc" (func $malloc (param i32) (result i32)))
  (import "env" "free" (func $free (param i32)))
  
  (func $use_after_free (result i32)
    (local $ptr i32)
    ;; Allocate
    i32.const 16
    call $malloc
    local.set $ptr
    
    ;; Free
    local.get $ptr
    call $free
    
    ;; UAF: Access after free
    local.get $ptr
    i32.load)
  
  (export "use_after_free" (func $use_after_free)))
