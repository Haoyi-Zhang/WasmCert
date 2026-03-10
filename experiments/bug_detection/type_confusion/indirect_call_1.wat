(module
  ;; Type confusion via indirect call with wrong table index
  (type $t0 (func (param i32) (result i32)))
  (type $t1 (func (param f32) (result f32)))
  
  (table 2 funcref)
  (elem (i32.const 0) $int_func)
  
  (func $int_func (param i32) (result i32)
    local.get 0
    i32.const 1
    i32.add)
  
  (func $confused_call (param $idx i32) (result i32)
    ;; Call with potentially wrong index - may call beyond table
    i32.const 42
    local.get $idx
    call_indirect (type $t0))
  
  (export "confused_call" (func $confused_call)))
