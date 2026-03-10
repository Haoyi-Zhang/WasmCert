(module
  (global $g (mut i32) (i32.const 0))
  (func $uaf (export "test")
    global.get $g
    drop
    i32.const 0
    global.set $g
    global.get $g
    drop))