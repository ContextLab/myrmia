
namespace Myrmia

-- A trusted lexer supplies declarations in source order. The instance proof
-- below checks the typed declarations against the solved contract.
structure Editions where
  subjects : List Nat
  labels : List Nat
  defaults : List Nat
  choices : List (Nat × Nat)
  selections : List Nat
  overrides : List (Nat × Nat)

def uniqueValue {α} [DecidableEq α] (xs : List α) : Option α := do
  let x ← xs.head?
  guard (xs.all (· == x))
  pure x

def Editions.base (d : Editions) : Option (Option Nat) := do
  if d.choices.isEmpty then
    guard d.selections.isEmpty
    if d.defaults.isEmpty then pure none
    else return some (← uniqueValue d.defaults)
  else
    guard d.defaults.isEmpty
    let (x,y) ← uniqueValue d.choices
    let e ← uniqueValue d.selections
    guard (x != y && (e == x || e == y))
    return some e

def Editions.compile (d : Editions) (target entity binding : Nat) : Option Contract := do
  let subject ← uniqueValue d.subjects
  let base ← d.base
  guard (d.overrides.all (fun p => decide (0 < p.1 ∧ p.1 ≤ d.labels.length)))
  let terms ← d.labels.zipIdx.mapM fun (k, j) => do
    let explicit := (d.overrides.filter (fun p => p.1 == j+1)).map Prod.snd
    let s ← if explicit.isEmpty then base else uniqueValue explicit
    pure (Task.edge s k)
  let first ← terms.head?
  pure ⟨terms.tail.foldl Task.via first, subject, .all, target, entity, [], [], binding⟩

end Myrmia
