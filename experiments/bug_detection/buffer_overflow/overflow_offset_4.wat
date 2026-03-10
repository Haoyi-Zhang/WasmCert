(module
  (memory 1)
  (func $test (param i32)
    local.get 0
    i32.const 20000
    i32.add
    i32.const 42
    i32.store)
  (start $test)
  (elem (i32.const 0) $test)
  (func (param i32)))
