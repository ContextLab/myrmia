/-
A standalone design witness for positive relational questions.
Nodes, predicate labels and scopes are already grounded, opaque IDs.
No parser, model, database, proof of extraction, or claim about English.
-/
namespace TaskGraph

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
  | edge (label : Nat)
  | via (first second : Task)
  | both (first second : Task)

-- Denotation over the whole original object.
def means (fs : List Fact) (s : Nat) : Task → Nat → Nat → Prop
  | .edge k, x, y => Fact.mk s x k y ∈ fs
  | .via a b, x, y => ∃ z, means fs s a x z ∧ means fs s b z y
  | .both a b, x, y => means fs s a x y ∧ means fs s b x y

-- A decomposition. Each child retains a reference to the whole object.
-- In the via case the right subtask uses the left subtask's actual witness.
def plan (p : Pages) (s : Nat) : Task → Nat → Nat → Prop
  | .edge k, x, y => findFact ⟨s,x,k,y⟩ p
  | .via a b, x, y => ∃ z, plan p s a x z ∧ plan p s b z y
  | .both a b, x, y => plan p s a x y ∧ plan p s b x y

theorem decomposition (p : Pages) (s : Nat) (q : Task) (x y : Nat) :
    plan p s q x y ↔ means (flatten p) s q x y := by
  induction q generalizing x y with
  | edge k => exact exactLookup ⟨s,x,k,y⟩ p
  | via a b l r => simp only [plan, means, l, r]
  | both a b l r => simp only [plan, means, l, r]

-- Executable reference evaluator. This materializes potentially large lists.
-- Equality is set membership only. Duplicate witnesses and ordering are immaterial.
def scan (s k x : Nat) : Pages → List Nat
  | .leaf fs => (fs.filter (fun f => f.scope == s && f.relation == k && f.subject == x)).map Fact.target
  | .split l r => scan s k x l ++ scan s k x r

theorem scanCorrect (s k x y : Nat) (p : Pages) :
    y ∈ scan s k x p ↔ findFact ⟨s,x,k,y⟩ p := by
  induction p with
  | split l r hl hr => simp only [scan, findFact, List.mem_append, hl, hr]
  | leaf fs =>
    simp only [scan, findFact, List.mem_map, List.mem_filter, Bool.and_eq_true, beq_iff_eq]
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

def run (p : Pages) (s : Nat) : Task → Nat → List Nat
  | .edge k, x => scan s k x p
  | .via a b, x => (run p s a x).flatMap (run p s b)
  | .both a b, x => (run p s a x).filter (fun y => (run p s b x).contains y)

theorem runPlan (p : Pages) (s : Nat) (q : Task) (x y : Nat) :
    y ∈ run p s q x ↔ plan p s q x y := by
  induction q generalizing x y with
  | edge k => exact scanCorrect s k x y p
  | via a b l r => simp only [run, List.mem_flatMap, l, r, plan]
  | both a b l r => simp [run, l, r, plan]

theorem correct (p : Pages) (s : Nat) (q : Task) (x y : Nat) :
    y ∈ run p s q x ↔ means (flatten p) s q x y :=
  (runPlan p s q x y).trans (decomposition p s q x y)

theorem boundToOriginal (original : List Fact) (p : Pages)
    (cover : flatten p = original) (s : Nat) (q : Task) (x y : Nat) :
    y ∈ run p s q x ↔ means original s q x y := by
  rw [correct, cover]

-- A separate parent specification with three mandatory roles and a shared scope.
def requested (fs : List Fact) (s x y : Nat) : Prop :=
  ∃ a b, Fact.mk s x 1 a ∈ fs ∧ Fact.mk s a 2 b ∈ fs ∧ Fact.mk s b 3 y ∈ fs

def chain := Task.via (.via (.edge 1) (.edge 2)) (.edge 3)

theorem taskMatch (p : Pages) (s x y : Nat) :
    plan p s chain x y ↔ requested (flatten p) s x y := by
  rw [decomposition]
  simp only [chain, means, requested]
  constructor
  · rintro ⟨b, ⟨a, ha, hb⟩, hc⟩
    exact ⟨a,b,ha,hb,hc⟩
  · rintro ⟨a,b,ha,hb,hc⟩
    exact ⟨b,⟨a,ha,hb⟩,hc⟩

-- Four leaves. The essential facts are on three different pages.
def left := Pages.split (.leaf [⟨0,10,1,20⟩]) (.leaf [])
def right := Pages.split (.leaf [⟨0,30,3,11⟩]) (.leaf [⟨0,20,2,30⟩])
def corpus := Pages.split left right
def original := [Fact.mk 0 10 1 20, Fact.mk 0 30 3 11, Fact.mk 0 20 2 30]

theorem exampleCover : flatten corpus = original := by rfl

theorem endToEnd (y : Nat) : y ∈ run corpus 0 chain 10 ↔ requested original 0 10 y := by
  rw [← exampleCover, runPlan, taskMatch]

theorem answer (y : Nat) : plan corpus 0 chain 10 y ↔ y = 11 := by
  rw [taskMatch]
  simp [requested, corpus, left, right, flatten]

-- "Solve the whole question on each half, then union the answers" loses this answer.
theorem lostAnswer :
    requested (flatten corpus) 0 10 11 ∧
    ¬ (requested (flatten left) 0 10 11 ∨ requested (flatten right) 0 10 11) := by
  constructor
  · exact (taskMatch corpus 0 10 11).mp ((answer 11).mpr rfl)
  · simp [requested, left, right, flatten]

-- A worker can find both endpoints and the wrong scope's connector.
def mixed := [Fact.mk 0 10 1 20, Fact.mk 0 30 3 11, Fact.mk 1 20 2 30]

theorem fabricatedAnswer :
    (∃ s, Fact.mk s 10 1 20 ∈ mixed) ∧
    (∃ s, Fact.mk s 20 2 30 ∈ mixed) ∧
    (∃ s, Fact.mk s 30 3 11 ∈ mixed) ∧
    ¬ (∃ s, requested mixed s 10 11) := by
  simp [mixed, requested]

-- A bad decomposition can agree on every candidate answer on one example.
-- Changing only the connector's scope distinguishes it from the specification.
def endpointsOnly (fs : List Fact) (y : Nat) : Prop :=
  (∃ a, Fact.mk 0 10 1 a ∈ fs) ∧ (∃ b, Fact.mk 0 b 3 y ∈ fs)

theorem luckyPlan :
    (∀ y, endpointsOnly (flatten corpus) y ↔ requested (flatten corpus) 0 10 y) ∧
    (endpointsOnly mixed 11 ∧ ¬requested mixed 0 10 11) := by
  simp [endpointsOnly, requested, corpus, left, right, flatten, mixed]

#eval run corpus 0 chain 10
#eval run left 0 chain 10 ++ run right 0 chain 10
#eval run (.leaf mixed) 0 chain 10
#print axioms correct
#print axioms boundToOriginal
#print axioms endToEnd
#print axioms decomposition
#print axioms taskMatch
#print axioms answer
#print axioms lostAnswer
#print axioms fabricatedAnswer
#print axioms luckyPlan
end TaskGraph
