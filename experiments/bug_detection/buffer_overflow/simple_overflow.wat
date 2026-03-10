(module
  (memory 1)  ;; 1 page = 64KB
  (func $overflow (param $offset i32)
    ;; Intentional buffer overflow - write beyond memory
    i32.const 70000  ;; Beyond 64KB
    i32.const 42
    i32.store)
  (export "overflow" (func $overflow)))