(module
  (func $type_error (param i32) (result i64)
    ;; Trying to return i32 when i64 expected
    local.get 0)  ;; Type mismatch
  (export "test" (func $type_error)))