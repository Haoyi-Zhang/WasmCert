(** * WebAssembly Operational Semantics
    
    This file defines the small-step operational semantics for WebAssembly,
    modeling the complete execution environment including value stack,
    call stack, linear memory, tables, and globals.
*)

Require Import Coq.Lists.List.
Require Import Coq.ZArith.ZArith.
Require Import Coq.NArith.NArith.
Require Import Coq.Maps.FMaps.
Require Import WASM.syntax.Syntax.
Require Import WASM.typing.Typing.
Import ListNotations.

(** ** Runtime Structures *)

(** Linear Memory: byte-addressable memory *)
Definition byte := nat.  (* 0..255 *)
Definition address := nat.

(** Memory is a map from addresses to bytes with a size limit *)
Record memory_instance : Type := mk_memory {
  mem_data : list byte;  (* Simplified as list; could use FMap for efficiency *)
  mem_max : option nat   (* Maximum size in pages *)
}.

(** Page size constant: 64 KiB *)
Definition page_size : nat := 65536.

(** Table instance: array of function references *)
Record table_instance : Type := mk_table_instance {
  table_elem : list (option funcidx);
  table_max : option nat
}.

(** Global instance *)
Record global_instance : Type := mk_global_instance {
  global_value : value;
  global_mut : bool
}.

(** Function instance *)
Record func_instance : Type := mk_func_instance {
  func_type : func_type;
  func_module : nat;  (* Reference to module instance *)
  func_code : func
}.

(** Module instance: runtime representation of a module *)
Record module_instance : Type := mk_module_instance {
  mi_types : list func_type;
  mi_funcaddrs : list nat;
  mi_tableaddrs : list nat;
  mi_memaddrs : list nat;
  mi_globaladdrs : list nat
}.

(** Store: global runtime state *)
Record store : Type := mk_store {
  s_funcs : list func_instance;
  s_tables : list table_instance;
  s_mems : list memory_instance;
  s_globals : list global_instance
}.

(** ** Activation Frames and Stack *)

(** Label: for control flow *)
Record label : Type := mk_label {
  lab_arity : nat;
  lab_continuation : list instr
}.

(** Activation frame: represents a function call *)
Record frame : Type := mk_frame {
  frame_locals : list value;
  frame_module : module_instance
}.

(** Administrative instructions (extended syntax for execution) *)
Inductive admin_instr : Type :=
  | ai_instr : instr -> admin_instr
  | ai_trap : admin_instr
  | ai_invoke : nat -> admin_instr  (* Function address *)
  | ai_label : nat -> list admin_instr -> list admin_instr -> admin_instr
  | ai_frame : nat -> frame -> list admin_instr -> admin_instr.

(** Configuration: execution state *)
Record config : Type := mk_config {
  cfg_store : store;
  cfg_frame : frame;
  cfg_code : list admin_instr
}.

(** ** Helper Functions for Memory Operations *)

(** Read bytes from memory *)
Fixpoint read_bytes (mem : list byte) (addr : address) (n : nat) : option (list byte) :=
  match n with
  | 0 => Some []
  | S n' =>
      match nth_error mem addr with
      | Some b =>
          match read_bytes mem (S addr) n' with
          | Some bs => Some (b :: bs)
          | None => None
          end
      | None => None
      end
  end.

(** Write bytes to memory *)
Fixpoint write_bytes (mem : list byte) (addr : address) (bs : list byte) : option (list byte) :=
  match bs with
  | [] => Some mem
  | b :: bs' =>
      if addr <? length mem then
        let mem' := firstn addr mem ++ [b] ++ skipn (S addr) mem in
        write_bytes mem' (S addr) bs'
      else
        None
  end.

(** Convert bytes to i32 value (little-endian) *)
Definition bytes_to_i32 (bs : list byte) : option value :=
  match bs with
  | [b0; b1; b2; b3] =>
      let n := b0 + b1 * 256 + b2 * 256 * 256 + b3 * 256 * 256 * 256 in
      Some (v_i32 (Z.of_nat n))
  | _ => None
  end.

(** Convert i32 value to bytes (little-endian) *)
Definition i32_to_bytes (v : value) : option (list byte) :=
  match v with
  | v_i32 z =>
      let n := Z.to_nat z in
      let b0 := n mod 256 in
      let b1 := (n / 256) mod 256 in
      let b2 := (n / 65536) mod 256 in
      let b3 := (n / 16777216) mod 256 in
      Some [b0; b1; b2; b3]
  | _ => None
  end.

(** ** Memory Operations *)

(** Load from memory *)
Definition mem_load (s : store) (memidx : nat) (addr : address) (n : nat) : option value :=
  match nth_error s.(s_mems) memidx with
  | Some mem =>
      match read_bytes mem.(mem_data) addr n with
      | Some bs => bytes_to_i32 bs
      | None => None
      end
  | None => None
  end.

(** Store to memory *)
Definition mem_store (s : store) (memidx : nat) (addr : address) (v : value) : option store :=
  match nth_error s.(s_mems) memidx with
  | Some mem =>
      match i32_to_bytes v with
      | Some bs =>
          match write_bytes mem.(mem_data) addr bs with
          | Some mem_data' =>
              let mem' := mk_memory mem_data' mem.(mem_max) in
              let mems' := firstn memidx s.(s_mems) ++ [mem'] ++ skipn (S memidx) s.(s_mems) in
              Some (mk_store s.(s_funcs) s.(s_tables) mems' s.(s_globals))
          | None => None
          end
      | None => None
      end
  | None => None
  end.

(** Memory size in pages *)
Definition mem_size (s : store) (memidx : nat) : option nat :=
  match nth_error s.(s_mems) memidx with
  | Some mem => Some ((length mem.(mem_data)) / page_size)
  | None => None
  end.

(** Grow memory *)
Definition mem_grow (s : store) (memidx : nat) (n : nat) : option store :=
  match nth_error s.(s_mems) memidx with
  | Some mem =>
      let current_size := (length mem.(mem_data)) / page_size in
      let new_size := current_size + n in
      match mem.(mem_max) with
      | Some max => if new_size <=? max then
                     let new_data := mem.(mem_data) ++ repeat 0 (n * page_size) in
                     let mem' := mk_memory new_data mem.(mem_max) in
                     let mems' := firstn memidx s.(s_mems) ++ [mem'] ++ skipn (S memidx) s.(s_mems) in
                     Some (mk_store s.(s_funcs) s.(s_tables) mems' s.(s_globals))
                   else None
      | None => 
          let new_data := mem.(mem_data) ++ repeat 0 (n * page_size) in
          let mem' := mk_memory new_data mem.(mem_max) in
          let mems' := firstn memidx s.(s_mems) ++ [mem'] ++ skipn (S memidx) s.(s_mems) in
          Some (mk_store s.(s_funcs) s.(s_tables) mems' s.(s_globals))
      end
  | None => None
  end.

(** ** Operational Semantics: Small-Step Reduction *)

(** Value stack operations *)
Definition pop_value (vs : list value) : option (value * list value) :=
  match vs with
  | v :: vs' => Some (v, vs')
  | [] => None
  end.

Definition push_value (v : value) (vs : list value) : list value :=
  v :: vs.

(** Numeric operations *)
Definition eval_i32_binop (op : instr) (v1 v2 : value) : option value :=
  match v1, v2 with
  | v_i32 n1, v_i32 n2 =>
      match op with
      | i_i32_add => Some (v_i32 (n1 + n2)%Z)
      | i_i32_sub => Some (v_i32 (n1 - n2)%Z)
      | i_i32_mul => Some (v_i32 (n1 * n2)%Z)
      | i_i32_div_u => if (n2 =? 0)%Z then None else Some (v_i32 (n1 / n2)%Z)
      | i_i32_eq => Some (v_i32 (if (n1 =? n2)%Z then 1%Z else 0%Z))
      | i_i32_ne => Some (v_i32 (if (n1 =? n2)%Z then 0%Z else 1%Z))
      | i_i32_lt_u => Some (v_i32 (if (n1 <? n2)%Z then 1%Z else 0%Z))
      | i_i32_gt_u => Some (v_i32 (if (n1 >? n2)%Z then 1%Z else 0%Z))
      | i_i32_and => Some (v_i32 (Z.land n1 n2))
      | i_i32_or => Some (v_i32 (Z.lor n1 n2))
      | i_i32_xor => Some (v_i32 (Z.lxor n1 n2))
      | _ => None
      end
  | _, _ => None
  end.

(** Single-step reduction relation *)
Inductive step : config -> config -> Prop :=
  
  (** Constants *)
  | step_const : forall s f c n,
      step (mk_config s f (ai_instr (i_i32_const n) :: c))
           (mk_config s f c)  (* Value pushed to implicit value stack *)
  
  (** Binary operations *)
  | step_binop : forall s f c op v1 v2 v,
      eval_i32_binop op v1 v2 = Some v ->
      step (mk_config s f (ai_instr op :: c))
           (mk_config s f c)
  
  (** Local variable access *)
  | step_local_get : forall s f c x v,
      nth_error f.(frame_locals) x = Some v ->
      step (mk_config s f (ai_instr (i_local_get x) :: c))
           (mk_config s f c)
  
  | step_local_set : forall s f c x v locals',
      locals' = firstn x f.(frame_locals) ++ [v] ++ skipn (S x) f.(frame_locals) ->
      step (mk_config s f (ai_instr (i_local_set x) :: c))
           (mk_config s (mk_frame locals' f.(frame_module)) c)
  
  (** Memory operations *)
  | step_i32_load : forall s f c memarg addr offset v,
      value_to_nat addr = Some offset ->
      mem_load s 0 (offset + memarg.(ma_offset)) 4 = Some v ->
      step (mk_config s f (ai_instr (i_i32_load memarg) :: c))
           (mk_config s f c)
  
  | step_i32_store : forall s s' f c memarg addr val offset,
      value_to_nat addr = Some offset ->
      mem_store s 0 (offset + memarg.(ma_offset)) val = Some s' ->
      step (mk_config s f (ai_instr (i_i32_store memarg) :: c))
           (mk_config s' f c)
  
  | step_memory_size : forall s f c sz,
      mem_size s 0 = Some sz ->
      step (mk_config s f (ai_instr (i_memory_size 0) :: c))
           (mk_config s f c)
  
  | step_memory_grow : forall s s' f c n,
      mem_grow s 0 (Z.to_nat n) = Some s' ->
      step (mk_config s f (ai_instr (i_memory_grow 0) :: c))
           (mk_config s' f c)
  
  (** Trap: memory access out of bounds *)
  | step_load_trap : forall s f c memarg addr offset,
      value_to_nat addr = Some offset ->
      mem_load s 0 (offset + memarg.(ma_offset)) 4 = None ->
      step (mk_config s f (ai_instr (i_i32_load memarg) :: c))
           (mk_config s f (ai_trap :: c))
  
  | step_store_trap : forall s f c memarg addr val offset,
      value_to_nat addr = Some offset ->
      mem_store s 0 (offset + memarg.(ma_offset)) val = None ->
      step (mk_config s f (ai_instr (i_i32_store memarg) :: c))
           (mk_config s f (ai_trap :: c)).

(** Multi-step reduction (reflexive transitive closure) *)
Inductive steps : config -> config -> Prop :=
  | steps_refl : forall cfg,
      steps cfg cfg
  | steps_step : forall cfg1 cfg2 cfg3,
      step cfg1 cfg2 ->
      steps cfg2 cfg3 ->
      steps cfg1 cfg3.

(** ** Safety Predicates *)

(** Configuration is stuck (cannot reduce and is not a value) *)
Definition stuck (cfg : config) : Prop :=
  (forall cfg', ~ step cfg cfg') /\
  match cfg.(cfg_code) with
  | [] => False  (* Empty code is a final state, not stuck *)
  | ai_trap :: _ => False  (* Trap is a final state *)
  | _ => True
  end.

(** Configuration is safe (either can step or is a final value) *)
Definition safe (cfg : config) : Prop :=
  (exists cfg', step cfg cfg') \/
  match cfg.(cfg_code) with
  | [] => True  (* Completed successfully *)
  | _ => False
  end.

(** Configuration is well-typed *)
Definition config_typing (cfg : config) (C : context) : Prop :=
  (* Simplified: would need to check store, frame, and code consistency *)
  True.
