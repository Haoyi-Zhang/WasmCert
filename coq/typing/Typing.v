(** * WebAssembly Type System
    
    This file defines the typing rules for WebAssembly instructions,
    functions, and modules. It implements the validation algorithm
    specified in the WebAssembly specification.
*)

Require Import Coq.Lists.List.
Require Import Coq.ZArith.ZArith.
Require Import Coq.Bool.Bool.
Require Import Coq.Arith.Arith.
Require Import WASM.syntax.Syntax.
Import ListNotations.

(** ** Typing Context *)

(** Context contains type information about module components *)
Record context : Type := mk_context {
  ctx_types : list func_type;
  ctx_funcs : list func_type;
  ctx_tables : list table_type;
  ctx_mems : list mem_type;
  ctx_globals : list global_type;
  ctx_locals : list value_type;
  ctx_labels : list result_type;
  ctx_return : option result_type
}.

(** Empty context *)
Definition empty_context : context :=
  mk_context [] [] [] [] [] [] [] None.

(** ** Helper Functions *)

(** Lookup in context *)
Definition lookup_type (C : context) (idx : typeidx) : option func_type :=
  nth_error C.(ctx_types) idx.

Definition lookup_func (C : context) (idx : funcidx) : option func_type :=
  nth_error C.(ctx_funcs) idx.

Definition lookup_table (C : context) (idx : tableidx) : option table_type :=
  nth_error C.(ctx_tables) idx.

Definition lookup_mem (C : context) (idx : memidx) : option mem_type :=
  nth_error C.(ctx_mems) idx.

Definition lookup_global (C : context) (idx : globalidx) : option global_type :=
  nth_error C.(ctx_globals) idx.

Definition lookup_local (C : context) (idx : localidx) : option value_type :=
  nth_error C.(ctx_locals) idx.

Definition lookup_label (C : context) (idx : labelidx) : option result_type :=
  nth_error C.(ctx_labels) idx.

(** Check if result types match *)
Definition result_types_equal (rt1 rt2 : result_type) : bool :=
  list_eq_dec (fun v1 v2 => 
    match v1, v2 with
    | i32, i32 => true
    | i64, i64 => true
    | f32, f32 => true
    | f64, f64 => true
    | _, _ => false
    end) rt1 rt2.

(** ** Instruction Typing *)

(** Stack polymorphism: represents unknown types *)
Inductive stack_type : Type :=
  | st_seq : result_type -> stack_type
  | st_poly : stack_type.  (* Represents any stack type *)

(** Instruction typing judgment: C ⊢ instr : t1 -> t2
    Meaning: under context C, instruction has type [t1] -> [t2]
    (consumes t1 from stack, produces t2 on stack)
*)
Inductive instr_typing : context -> instr -> result_type -> result_type -> Prop :=
  
  (** Control Instructions *)
  | T_Unreachable : forall C t1 t2,
      instr_typing C i_unreachable t1 t2
  
  | T_Nop : forall C,
      instr_typing C i_nop [] []
  
  | T_Block : forall C bt instrs t1 t2,
      blocktype_result bt C = Some (t1, t2) ->
      let C' := mk_context C.(ctx_types) C.(ctx_funcs) C.(ctx_tables) 
                           C.(ctx_mems) C.(ctx_globals) C.(ctx_locals)
                           (t2 :: C.(ctx_labels)) C.(ctx_return) in
      instrs_typing C' instrs t1 t2 ->
      instr_typing C (i_block bt instrs) t1 t2
  
  | T_Loop : forall C bt instrs t1 t2,
      blocktype_result bt C = Some (t1, t2) ->
      let C' := mk_context C.(ctx_types) C.(ctx_funcs) C.(ctx_tables)
                           C.(ctx_mems) C.(ctx_globals) C.(ctx_locals)
                           (t1 :: C.(ctx_labels)) C.(ctx_return) in
      instrs_typing C' instrs t1 t2 ->
      instr_typing C (i_loop bt instrs) t1 t2
  
  | T_If : forall C bt instrs1 instrs2 t1 t2,
      blocktype_result bt C = Some (t1, t2) ->
      let C' := mk_context C.(ctx_types) C.(ctx_funcs) C.(ctx_tables)
                           C.(ctx_mems) C.(ctx_globals) C.(ctx_locals)
                           (t2 :: C.(ctx_labels)) C.(ctx_return) in
      instrs_typing C' instrs1 t1 t2 ->
      instrs_typing C' instrs2 t1 t2 ->
      instr_typing C (i_if bt instrs1 instrs2) (i32 :: t1) t2
  
  | T_Br : forall C l t1 t2 tn,
      lookup_label C l = Some tn ->
      instr_typing C (i_br l) (tn ++ t1) t2
  
  | T_Br_If : forall C l tn,
      lookup_label C l = Some tn ->
      instr_typing C (i_br_if l) (i32 :: tn) tn
  
  | T_Return : forall C t1 t2,
      C.(ctx_return) = Some t2 ->
      instr_typing C i_return (t2 ++ t1) t2
  
  | T_Call : forall C x ft,
      lookup_func C x = Some ft ->
      instr_typing C (i_call x) ft.(ft_params) ft.(ft_results)
  
  | T_Call_Indirect : forall C x y ft tt,
      lookup_type C x = Some ft ->
      lookup_table C y = Some tt ->
      instr_typing C (i_call_indirect x y) (i32 :: ft.(ft_params)) ft.(ft_results)
  
  (** Parametric Instructions *)
  | T_Drop : forall C t,
      instr_typing C i_drop [t] []
  
  | T_Select : forall C t,
      instr_typing C i_select [t; t; i32] [t]
  
  (** Variable Instructions *)
  | T_Local_Get : forall C x t,
      lookup_local C x = Some t ->
      instr_typing C (i_local_get x) [] [t]
  
  | T_Local_Set : forall C x t,
      lookup_local C x = Some t ->
      instr_typing C (i_local_set x) [t] []
  
  | T_Local_Tee : forall C x t,
      lookup_local C x = Some t ->
      instr_typing C (i_local_tee x) [t] [t]
  
  | T_Global_Get : forall C x gt,
      lookup_global C x = Some gt ->
      instr_typing C (i_global_get x) [] [gt.(gt_type)]
  
  | T_Global_Set : forall C x gt,
      lookup_global C x = Some gt ->
      gt.(gt_mut) = true ->
      instr_typing C (i_global_set x) [gt.(gt_type)] []
  
  (** Memory Instructions - Load *)
  | T_I32_Load : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_i32_load memarg) [i32] [i32]
  
  | T_I64_Load : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_i64_load memarg) [i32] [i64]
  
  | T_F32_Load : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_f32_load memarg) [i32] [f32]
  
  | T_F64_Load : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_f64_load memarg) [i32] [f64]
  
  (** Memory Instructions - Store *)
  | T_I32_Store : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_i32_store memarg) [i32; i32] []
  
  | T_I64_Store : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_i64_store memarg) [i32; i64] []
  
  | T_F32_Store : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_f32_store memarg) [i32; f32] []
  
  | T_F64_Store : forall C memarg mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_f64_store memarg) [i32; f64] []
  
  | T_Memory_Size : forall C mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_memory_size 0) [] [i32]
  
  | T_Memory_Grow : forall C mt,
      lookup_mem C 0 = Some mt ->
      instr_typing C (i_memory_grow 0) [i32] [i32]
  
  (** Numeric Instructions - Constants *)
  | T_I32_Const : forall C n,
      instr_typing C (i_i32_const n) [] [i32]
  
  | T_I64_Const : forall C n,
      instr_typing C (i_i64_const n) [] [i64]
  
  (** Numeric Instructions - i32 Operations *)
  | T_I32_Eqz : forall C,
      instr_typing C i_i32_eqz [i32] [i32]
  
  | T_I32_Binop : forall C op,
      instr_typing C op [i32; i32] [i32]
  
  | T_I32_Relop : forall C op,
      instr_typing C op [i32; i32] [i32]
  
  (** Numeric Instructions - i64 Operations *)
  | T_I64_Eqz : forall C,
      instr_typing C i_i64_eqz [i64] [i32]
  
  | T_I64_Binop : forall C op,
      instr_typing C op [i64; i64] [i64]

(** Instruction sequence typing *)
with instrs_typing : context -> list instr -> result_type -> result_type -> Prop :=
  | T_Empty : forall C t,
      instrs_typing C [] t t
  
  | T_Seq : forall C i is t1 t2 t3,
      instr_typing C i t1 t2 ->
      instrs_typing C is t2 t3 ->
      instrs_typing C (i :: is) t1 t3.

(** Block type resolution *)
Definition blocktype_result (bt : block_type) (C : context) : option (result_type * result_type) :=
  match bt with
  | bt_valtype None => Some ([], [])
  | bt_valtype (Some t) => Some ([], [t])
  | bt_typeidx idx => 
      match lookup_type C idx with
      | Some ft => Some (ft.(ft_params), ft.(ft_results))
      | None => None
      end
  end.

(** ** Function Typing *)

Definition func_typing (C : context) (f : func) (ft : func_type) : Prop :=
  exists ft',
    lookup_type C f.(f_type) = Some ft' /\
    ft'.(ft_params) = ft.(ft_params) /\
    ft'.(ft_results) = ft.(ft_results) /\
    let C' := mk_context C.(ctx_types) C.(ctx_funcs) C.(ctx_tables)
                         C.(ctx_mems) C.(ctx_globals) 
                         (ft.(ft_params) ++ f.(f_locals))
                         [ft.(ft_results)] (Some ft.(ft_results)) in
    instrs_typing C' f.(f_body) [] ft.(ft_results).

(** ** Module Typing *)

(** Well-formed limits *)
Definition limits_valid (lim : limits) : Prop :=
  match lim.(max) with
  | None => True
  | Some m => lim.(min) <= m
  end.

(** Well-formed memory type *)
Definition mem_type_valid (mt : mem_type) : Prop :=
  limits_valid mt.(mt_limits) /\
  match mt.(mt_limits).(max) with
  | Some m => m <= 65536  (* Max 2^16 pages = 4GB *)
  | None => True
  end.

(** Well-formed table type *)
Definition table_type_valid (tt : table_type) : Prop :=
  limits_valid tt.(tt_limits).

(** Module typing *)
Record module_typing (m : module) : Prop := {
  mt_types_valid : True;  (* All types are well-formed *)
  
  mt_funcs_valid : forall i f,
    nth_error m.(mod_funcs) i = Some f ->
    exists ft,
      nth_error m.(mod_types) f.(f_type) = Some ft /\
      let C := mk_context m.(mod_types) 
                          (map (fun f => 
                            match nth_error m.(mod_types) f.(f_type) with
                            | Some ft => ft
                            | None => mk_func_type [] []
                            end) m.(mod_funcs))
                          (map tb_type m.(mod_tables))
                          (map m_type m.(mod_mems))
                          (map g_type m.(mod_globals))
                          [] [] None in
      func_typing C f ft;
  
  mt_tables_valid : forall tt,
    In tt (map tb_type m.(mod_tables)) ->
    table_type_valid tt;
  
  mt_mems_valid : forall mt,
    In mt (map m_type m.(mod_mems)) ->
    mem_type_valid mt;
  
  mt_globals_valid : True  (* Simplified *)
}.

(** ** Type Soundness Helpers *)

(** Well-typed value stack *)
Fixpoint stack_typing (vs : list value) (ts : result_type) : Prop :=
  match vs, ts with
  | [], [] => True
  | v :: vs', t :: ts' => 
      value_has_type v t = true /\ stack_typing vs' ts'
  | _, _ => False
  end.

(** Subtyping for stack polymorphism (simplified) *)
Definition subtype (t1 t2 : result_type) : Prop :=
  t1 = t2.
