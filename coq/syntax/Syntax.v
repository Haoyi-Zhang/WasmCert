(** * WebAssembly Abstract Syntax
    
    This file defines the abstract syntax for WebAssembly Core,
    focusing on memory-critical instructions and the complete
    module structure.
*)

Require Import Coq.Lists.List.
Require Import Coq.ZArith.ZArith.
Require Import Coq.Strings.String.
Import ListNotations.

(** ** Value Types *)

Inductive value_type : Type :=
  | i32 : value_type
  | i64 : value_type
  | f32 : value_type
  | f64 : value_type.

(** ** Result Types *)

Definition result_type := list value_type.

(** ** Function Types *)

Record func_type : Type := mk_func_type {
  ft_params : result_type;
  ft_results : result_type
}.

(** ** Limits for Memory and Tables *)

Record limits : Type := mk_limits {
  min : nat;
  max : option nat
}.

(** ** Memory Type *)

Record mem_type : Type := mk_mem_type {
  mt_limits : limits
}.

(** ** Table Type *)

Record table_type : Type := mk_table_type {
  tt_limits : limits;
  tt_elem_type : value_type  (* funcref for MVP *)
}.

(** ** Global Type *)

Record global_type : Type := mk_global_type {
  gt_mut : bool;  (* true = mutable, false = immutable *)
  gt_type : value_type
}.

(** ** Values *)

Inductive value : Type :=
  | v_i32 : Z -> value
  | v_i64 : Z -> value
  | v_f32 : Z -> value  (* Simplified: actual floats need proper representation *)
  | v_f64 : Z -> value.

Definition value_to_type (v : value) : value_type :=
  match v with
  | v_i32 _ => i32
  | v_i64 _ => i64
  | v_f32 _ => f32
  | v_f64 _ => f64
  end.

(** ** Instructions *)

(** Memory arguments for load/store operations *)
Record memarg : Type := mk_memarg {
  ma_offset : nat;
  ma_align : nat
}.

(** Block types *)
Inductive block_type : Type :=
  | bt_valtype : option value_type -> block_type
  | bt_typeidx : nat -> block_type.

(** Label index and other indices *)
Definition labelidx := nat.
Definition funcidx := nat.
Definition typeidx := nat.
Definition localidx := nat.
Definition globalidx := nat.
Definition tableidx := nat.
Definition memidx := nat.

(** Core instruction set *)
Inductive instr : Type :=
  (* Control Instructions *)
  | i_unreachable : instr
  | i_nop : instr
  | i_block : block_type -> list instr -> instr
  | i_loop : block_type -> list instr -> instr
  | i_if : block_type -> list instr -> list instr -> instr
  | i_br : labelidx -> instr
  | i_br_if : labelidx -> instr
  | i_br_table : list labelidx -> labelidx -> instr
  | i_return : instr
  | i_call : funcidx -> instr
  | i_call_indirect : typeidx -> tableidx -> instr
  
  (* Parametric Instructions *)
  | i_drop : instr
  | i_select : instr
  
  (* Variable Instructions *)
  | i_local_get : localidx -> instr
  | i_local_set : localidx -> instr
  | i_local_tee : localidx -> instr
  | i_global_get : globalidx -> instr
  | i_global_set : globalidx -> instr
  
  (* Memory Instructions - Load *)
  | i_i32_load : memarg -> instr
  | i_i64_load : memarg -> instr
  | i_f32_load : memarg -> instr
  | i_f64_load : memarg -> instr
  | i_i32_load8_s : memarg -> instr
  | i_i32_load8_u : memarg -> instr
  | i_i32_load16_s : memarg -> instr
  | i_i32_load16_u : memarg -> instr
  | i_i64_load8_s : memarg -> instr
  | i_i64_load8_u : memarg -> instr
  | i_i64_load16_s : memarg -> instr
  | i_i64_load16_u : memarg -> instr
  | i_i64_load32_s : memarg -> instr
  | i_i64_load32_u : memarg -> instr
  
  (* Memory Instructions - Store *)
  | i_i32_store : memarg -> instr
  | i_i64_store : memarg -> instr
  | i_f32_store : memarg -> instr
  | i_f64_store : memarg -> instr
  | i_i32_store8 : memarg -> instr
  | i_i32_store16 : memarg -> instr
  | i_i64_store8 : memarg -> instr
  | i_i64_store16 : memarg -> instr
  | i_i64_store32 : memarg -> instr
  
  (* Memory Instructions - Size *)
  | i_memory_size : memidx -> instr
  | i_memory_grow : memidx -> instr
  
  (* Numeric Instructions - Constants *)
  | i_i32_const : Z -> instr
  | i_i64_const : Z -> instr
  | i_f32_const : Z -> instr
  | i_f64_const : Z -> instr
  
  (* Numeric Instructions - i32 Operations *)
  | i_i32_eqz : instr
  | i_i32_eq : instr
  | i_i32_ne : instr
  | i_i32_lt_s : instr
  | i_i32_lt_u : instr
  | i_i32_gt_s : instr
  | i_i32_gt_u : instr
  | i_i32_le_s : instr
  | i_i32_le_u : instr
  | i_i32_ge_s : instr
  | i_i32_ge_u : instr
  | i_i32_clz : instr
  | i_i32_ctz : instr
  | i_i32_popcnt : instr
  | i_i32_add : instr
  | i_i32_sub : instr
  | i_i32_mul : instr
  | i_i32_div_s : instr
  | i_i32_div_u : instr
  | i_i32_rem_s : instr
  | i_i32_rem_u : instr
  | i_i32_and : instr
  | i_i32_or : instr
  | i_i32_xor : instr
  | i_i32_shl : instr
  | i_i32_shr_s : instr
  | i_i32_shr_u : instr
  | i_i32_rotl : instr
  | i_i32_rotr : instr
  
  (* Numeric Instructions - i64 Operations *)
  | i_i64_eqz : instr
  | i_i64_eq : instr
  | i_i64_ne : instr
  | i_i64_lt_s : instr
  | i_i64_lt_u : instr
  | i_i64_gt_s : instr
  | i_i64_gt_u : instr
  | i_i64_le_s : instr
  | i_i64_le_u : instr
  | i_i64_ge_s : instr
  | i_i64_ge_u : instr
  | i_i64_add : instr
  | i_i64_sub : instr
  | i_i64_mul : instr
  | i_i64_div_s : instr
  | i_i64_div_u : instr
  
  (* Table Instructions *)
  | i_table_get : tableidx -> instr
  | i_table_set : tableidx -> instr.

(** ** Expressions *)

Definition expr := list instr.

(** ** Module Components *)

(** Function *)
Record func : Type := mk_func {
  f_type : typeidx;
  f_locals : list value_type;
  f_body : expr
}.

(** Table *)
Record table : Type := mk_table {
  tb_type : table_type
}.

(** Memory *)
Record mem : Type := mk_mem {
  m_type : mem_type
}.

(** Global *)
Record global : Type := mk_global {
  g_type : global_type;
  g_init : expr
}.

(** Element segment *)
Record elem : Type := mk_elem {
  e_table : tableidx;
  e_offset : expr;
  e_init : list funcidx
}.

(** Data segment *)
Record data : Type := mk_data {
  d_mem : memidx;
  d_offset : expr;
  d_init : list nat  (* bytes *)
}.

(** Import/Export *)
Record import_desc : Type := mk_import_desc {
  im_module : string;
  im_name : string;
  im_desc : func_type  (* Simplified - could be func/table/mem/global *)
}.

Record export_desc : Type := mk_export_desc {
  ex_name : string;
  ex_idx : funcidx  (* Simplified - could be func/table/mem/global idx *)
}.

(** ** Module *)

Record module : Type := mk_module {
  mod_types : list func_type;
  mod_funcs : list func;
  mod_tables : list table;
  mod_mems : list mem;
  mod_globals : list global;
  mod_elem : list elem;
  mod_data : list data;
  mod_start : option funcidx;
  mod_imports : list import_desc;
  mod_exports : list export_desc
}.

(** ** Helper Functions *)

Definition size_of_value_type (vt : value_type) : nat :=
  match vt with
  | i32 => 4
  | i64 => 8
  | f32 => 4
  | f64 => 8
  end.

(** Check if a value matches a type *)
Definition value_has_type (v : value) (t : value_type) : bool :=
  match v, t with
  | v_i32 _, i32 => true
  | v_i64 _, i64 => true
  | v_f32 _, f32 => true
  | v_f64 _, f64 => true
  | _, _ => false
  end.

(** Extract numeric value from value *)
Definition value_to_nat (v : value) : option nat :=
  match v with
  | v_i32 z => if (z >=? 0)%Z then Some (Z.to_nat z) else None
  | v_i64 z => if (z >=? 0)%Z then Some (Z.to_nat z) else None
  | _ => None
  end.
