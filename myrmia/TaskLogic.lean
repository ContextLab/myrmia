namespace Myrmia

structure Fact where
  scope : Nat
  subject : Nat
  relation : Nat
  target : Nat
  deriving DecidableEq

inductive Pages where
  | leaf (facts : List Fact)
  | split (left right : Pages)

def flatten : Pages → List Fact
  | .leaf fs => fs
  | .split l r => flatten l ++ flatten r

def findFact (f : Fact) : Pages → Prop
  | .leaf fs => f ∈ fs
  | .split l r => findFact f l ∨ findFact f r

theorem exactLookup (f : Fact) (p : Pages) : findFact f p ↔ f ∈ flatten p := by
  induction p with
  | leaf => exact Iff.rfl
  | split l r ihl ihr => simp only [findFact, flatten, List.mem_append, ihl, ihr]

inductive Task where
  | edge (scope label : Nat)
  | via (first second : Task)
  | both (first second : Task)

  | union (first second : Task)
  | keep (allowed : List Nat) (source : Task)

def means (fs : List Fact) : Task → Nat → Nat → Prop
  | .edge s k, x, y => Fact.mk s x k y ∈ fs
  | .via a b, x, y => ∃ z, means fs a x z ∧ means fs b z y
  | .both a b, x, y => means fs a x y ∧ means fs b x y
  | .union a b, x, y => means fs a x y ∨ means fs b x y
  | .keep vs a, x, y => means fs a x y ∧ y ∈ vs

abbrev Relation := Nat → List Nat

def compose (f g : Relation) : Relation := fun x => (f x).flatMap g

theorem assoc (f g h : Relation) : compose (compose f g) h = compose f (compose g h) := by
  funext x
  simp only [compose, List.flatMap_assoc]
  rfl

def run (fs : List Fact) : Task → Relation
  | .edge s k => fun x =>
    (fs.filter (fun f => f.scope == s && f.relation == k && f.subject == x)).map Fact.target
  | .via a b => compose (run fs a) (run fs b)
  | .both a b => fun x => (run fs a x).filter (fun y => (run fs b x).contains y)
  | .union a b => fun x => run fs a x ++ run fs b x
  | .keep vs a => fun x => (run fs a x).filter (fun y => vs.contains y)

theorem decomposition (fs : List Fact) (q : Task) (x y : Nat) :
    y ∈ run fs q x ↔ means fs q x y := by
  induction q generalizing x y with
  | via a b l r => simp only [run, compose, List.mem_flatMap, l, r, means]
  | both a b l r => simp [run, l, r, means]
  | union a b l r => simp [run, l, r, means]
  | keep vs a h => simp [run, h, means]
  | edge s k =>
    simp only [run, means, List.mem_map, List.mem_filter, Bool.and_eq_true, beq_iff_eq]
    constructor
    · rintro ⟨⟨a,b,c,d⟩, ⟨hm, ⟨⟨ha,hc⟩,hb⟩⟩, hd⟩
      change a = s at ha
      change b = x at hb
      change c = k at hc
      change d = y at hd
      subst a b c d
      exact hm
    · intro hm
      exact ⟨⟨s,x,k,y⟩, ⟨hm, ⟨⟨rfl,rfl⟩,rfl⟩⟩,rfl⟩

theorem boundToOriginal (original : List Fact) (p : Pages)
    (cover : flatten p = original) (q t : Task)
    (equiv : ∀ fs, run fs t = run fs q) (x y : Nat) :
    y ∈ run (flatten p) t x ↔ means original q x y := by
  rw [cover, equiv, decomposition]

inductive Mode where
  | all | ordered | count | everySome | someEvery | maximum | rank

inductive Value where
  | ids (xs : List Nat)
  | size (n : Nat)
  | truth (b : Bool)
  | missing
  | best (score : Int) (xs : List Nat)
  deriving DecidableEq

structure Contract where
  root : Task
  start : Nat
  mode : Mode
  binder : Nat
  unit : Nat
  domain : List Nat
  scores : List (Nat × Int)
  binding : Nat

def insertId (le : Nat → Nat → Bool) (v : Nat) : List Nat → List Nat
  | [] => [v]
  | x :: xs => if v == x then x :: xs else
    if le v x then v :: x :: xs else x :: insertId le v xs

def present (c : Contract) (r : Relation) : Option Value :=
  let xs := r c.start
  let vs := xs.foldr (insertId (fun a b => decide (a ≤ b))) []
  let score := fun x => (c.scores.lookup x).getD 0
  let ranked := vs.foldr (insertId (fun a b =>
    decide (score a > score b ∨ (score a = score b ∧ a ≤ b)))) []
  let covered := vs.all (fun v => (c.scores.lookup v).isSome)
  match c.mode with
  | .all => some (.ids vs)
  | .ordered => some (.ids xs)
  | .count => some (.size xs.length)
  | .everySome => some (.truth (c.domain.all (fun x => !(r x).isEmpty)))
  | .someEvery => some (.truth ((r (c.domain.headD c.start)).any
      (fun y => c.domain.all (fun x => (r x).contains y))))
  | .maximum => if covered then
      match ranked with
      | [] => some .missing
      | v :: _ => some (.best (score v) (vs.filter (fun x => score x == score v)))
    else none
  | .rank => if covered then some (.ids ranked) else none

def Solves (c : Contract) (original : List Fact) (p : Pages) (t : Task) (v : Value) : Prop :=
  flatten p = original ∧
  (∀ fs, run fs t = run fs c.root) ∧
  (∀ x y, y ∈ run (flatten p) t x ↔ means original c.root x y) ∧
  present c (run original c.root) = some v

theorem solves (c : Contract) (original : List Fact) (p : Pages) (t : Task) (v : Value)
    (cover : flatten p = original) (equiv : ∀ fs, run fs t = run fs c.root)
    (computed : present c (run (flatten p) t) = some v) : Solves c original p t v := by
  refine ⟨cover, equiv, boundToOriginal original p cover c.root t equiv, ?_⟩
  rwa [cover, equiv] at computed

end Myrmia
