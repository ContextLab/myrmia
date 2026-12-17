-- Finite interval component of delivery. The host authenticates the manifest
-- and projects accepted source inputs to ordered intervals for each occurrence.
import Init

namespace Myrmia

abbrev Span := Nat × Nat

inductive Partition : Nat → Nat → List Span → Prop where
  | done (n : Nat) : Partition n n []
  | next {a b n : Nat} {tail : List Span} :
      a < b → Partition b n tail → Partition a n ((a,b) :: tail)

def checkFrom (a n : Nat) : List Span → Bool
  | [] => decide (a = n)
  | (x,y) :: tail => decide (x = a) && decide (x < y) && checkFrom y n tail

theorem soundFrom (xs : List Span) (a n : Nat) :
    checkFrom a n xs = true → Partition a n xs := by
  induction xs generalizing a with
  | nil =>
    simp [checkFrom]
    intro h
    subst a
    exact Partition.done _
  | cons pair tail ih =>
    cases pair with
    | mk x y =>
      simp only [checkFrom, Bool.and_eq_true, decide_eq_true_eq]
      intro h
      rcases h with ⟨⟨rfl, hlt⟩, ht⟩
      exact Partition.next hlt (ih y ht)

def checkFile (n : Nat) (xs : List Span) : Bool :=
  if n = 0 then decide (xs = [(0,0)]) else checkFrom 0 n xs

def Owns (n : Nat) (xs : List Span) : Prop :=
  (n = 0 ∧ xs = [(0,0)]) ∨ (n ≠ 0 ∧ Partition 0 n xs)

theorem soundFile (n : Nat) (xs : List Span) :
    checkFile n xs = true → Owns n xs := by
  by_cases h : n = 0
  · simp [checkFile, Owns, h]
  · intro ok
    exact Or.inr ⟨h, soundFrom xs 0 n (by simpa [checkFile, h] using ok)⟩

example : checkFile 0 [(0,0)] = true := by decide
example : checkFile 0 [] = false := by decide
example : checkFile 8 [(0,3),(3,8)] = true := by decide
example : checkFile 8 [(0,2),(3,8)] = false := by decide
example : checkFile 8 [(0,4),(3,8)] = false := by decide
example : checkFile 8 [(0,3)] = false := by decide

#print axioms soundFrom
#print axioms soundFile

end Myrmia

/-
The external decoder supplies two independent observations: frozen task,
manifest, plan, and candidate on one side; actual accepted input slots,
verdicts, challenge streams and writer records on the other. Nat digests are
opaque commitments. The decoder, policy translation and hash binding remain
trusted. In particular Lean has no authority to interpret a natural language
judgment or to authenticate a MAC.
-/
namespace Myrmia

structure Occurrence where
  index : Nat
  size : Nat
  ranges : List Span
  assignments : List Nat

structure Frame where
  turn : Nat
  leaf : Bool
  planned : List Nat
  consumed : List Nat
  expected : List Nat
  observed : List Nat
  positions : List Span

structure Attempt where
  id : Nat
  previous : Nat
  generation : Nat
  lease : Nat
  accepted : Bool
  expected : List Nat
  actual : List Nat
  logicalTurn : Nat

structure History where
  publication : Nat
  authorized : List Nat
  calls : Nat
  attempts : List Attempt

/-- Probes and discarded attempts do not discharge any positive turn. -/
def logicalTurns (h : History) : List Nat :=
  (h.attempts.filter fun a => a.accepted && a.logicalTurn != 0).map Attempt.logicalTurn

def Eligible (h : History) (a : Attempt) : Prop :=
  a.previous ≤ a.generation ∧ a.generation ∈ h.authorized ∧
  a.generation = a.lease ∧ a.generation ≤ h.publication ∧
  ((a.accepted = true ∧ a.expected ≠ [] ∧ a.expected = a.actual) ∨
   (a.accepted = false ∧ a.logicalTurn = 0 ∧ a.generation < h.publication ∧
    a.expected = [] ∧ a.actual = []))

def CompleteHistory (h : History) : Prop :=
  (h.publication ∈ h.authorized ∧ 0 < h.publication ∧ h.authorized.Nodup ∧
   h.attempts.map Attempt.previous = (0 :: h.attempts.map Attempt.generation).take h.calls) ∧
  h.attempts.map Attempt.id = List.range' 1 h.calls ∧
  (logicalTurns h).Nodup ∧
  (∀ t ∈ logicalTurns h, t ≤ (logicalTurns h).length) ∧
  ∀ a ∈ h.attempts, Eligible h a

def checkHistory (h : History) : Bool :=
  decide ((h.publication ∈ h.authorized ∧ 0 < h.publication ∧ h.authorized.Nodup ∧
   h.attempts.map Attempt.previous = (0 :: h.attempts.map Attempt.generation).take h.calls) ∧
  h.attempts.map Attempt.id = List.range' 1 h.calls ∧
    (logicalTurns h).Nodup) &&
  (logicalTurns h).all (fun t => decide (t ≤ (logicalTurns h).length)) &&
  h.attempts.all fun a => decide (
    a.previous ≤ a.generation ∧ a.generation ∈ h.authorized ∧
    a.generation = a.lease ∧ a.generation ≤ h.publication ∧
    ((a.accepted = true ∧ a.expected ≠ [] ∧ a.expected = a.actual) ∨
     (a.accepted = false ∧ a.logicalTurn = 0 ∧ a.generation < h.publication ∧
      a.expected = [] ∧ a.actual = [])))

theorem soundHistory (h : History) (ok : checkHistory h = true) : CompleteHistory h := by
  simp only [checkHistory,Bool.and_eq_true,List.all_eq_true,decide_eq_true_eq] at ok
  exact ⟨ok.1.1.1,ok.1.1.2.1,ok.1.1.2.2,ok.1.2,ok.2⟩

structure Transfer where
  controllerSeal : Nat
  anchor : Nat
  snapshot : Nat
  candidate : Nat
  rendered : Nat
  manifest : List Span
  files : List Occurrence
  root : Nat
  frames : List Frame
  inventory : List Nat
  history : History

def units (j : Transfer) : List Nat := j.files.flatMap Occurrence.assignments

def ExactOwnership (j : Transfer) : Prop :=
  j.files ≠ [] ∧ j.manifest = j.files.map (fun f => (f.index, f.size)) ∧
  units j = List.range' 1 (units j).length ∧
  ∀ f ∈ j.files, Owns f.size f.ranges ∧ f.ranges.length = f.assignments.length

inductive Separated : Nat → List Span → Prop where
  | done (i : Nat) : Separated i []
  | step {i a b : Nat} {xs : List Span} :
      i ≤ a → a < b → Separated b xs → Separated i ((a,b) :: xs)

def Delivered (f : Frame) : Prop :=
  f.planned ≠ [] ∧ f.planned = f.consumed ∧ f.expected = f.observed ∧
  f.expected.length = f.planned.length ∧ f.positions.length = f.planned.length ∧
  Separated 0 f.positions ∧
  (f.leaf = false → ∀ p ∈ f.consumed, 0 < p ∧ p < f.turn)

/-- A traversal must exhaust both the open child stack and all assignments.
    The leaf rule consumes assignment ids; no other edge can discharge them. -/
inductive Walk : List Nat → List Frame → List Nat → Prop where
  | done : Walk [] [] []
  | read {f : Frame} {stack leaves : List Nat} {more : List Frame} :
      Delivered f → f.leaf = true → Walk stack more leaves →
      Walk (f.turn :: stack) (f :: more) (f.consumed ++ leaves)
  | merge {f : Frame} {stack leaves : List Nat} {more : List Frame} :
      Delivered f → f.leaf = false → Walk (f.consumed ++ stack) more leaves →
      Walk (f.turn :: stack) (f :: more) leaves

def CompleteHandoffs (j : Transfer) : Prop :=
  Walk [j.root] j.frames (units j) ∧ (j.inventory = j.frames.map Frame.turn ∧ j.inventory.Nodup) ∧
  CompleteHistory j.history ∧ (∀ t ∈ j.inventory, t ∈ logicalTurns j.history)

def BoundOutput (j : Transfer) : Prop :=
  j.anchor = j.snapshot ∧ j.candidate = j.rendered

def checkOwnership (j : Transfer) : Bool :=
  decide (j.files.length ≠ 0) &&
  decide (j.manifest = j.files.map (fun f => (f.index, f.size))) &&
  decide (units j = List.range' 1 (units j).length) &&
  j.files.all fun f => checkFile f.size f.ranges &&
    decide (f.ranges.length = f.assignments.length)

theorem soundOwnership (j : Transfer) (h : checkOwnership j = true) :
    ExactOwnership j := by
  simp only [checkOwnership, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at h
  obtain ⟨⟨⟨hne, hm⟩, hu⟩, hf⟩ := h
  refine ⟨by simpa using hne, hm, hu, ?_⟩
  intro f mem
  exact ⟨soundFile _ _ (hf f mem).1, (hf f mem).2⟩

def checkPositions (i : Nat) : List Span → Bool
  | [] => true
  | (a,b) :: xs => decide (i ≤ a) && decide (a < b) && checkPositions b xs

theorem soundPositions (i : Nat) (xs : List Span) :
    checkPositions i xs = true → Separated i xs := by
  induction xs generalizing i with
  | nil => exact fun _ => .done _
  | cons head tail ih =>
    obtain ⟨a,b⟩ := head
    simp only [checkPositions, Bool.and_eq_true, decide_eq_true_eq]
    exact fun h => .step h.1.1 h.1.2 (ih b h.2)

def checkFrame (f : Frame) : Bool :=
  decide (f.planned ≠ []) && decide (f.planned = f.consumed) &&
  decide (f.expected = f.observed) && decide (f.expected.length = f.planned.length) &&
  decide (f.positions.length = f.planned.length) && checkPositions 0 f.positions &&
  (f.leaf || f.consumed.all fun p => decide (0 < p ∧ p < f.turn))

theorem soundFrame (f : Frame) (h : checkFrame f = true) : Delivered f := by
  simp only [checkFrame, Bool.and_eq_true, Bool.or_eq_true, decide_eq_true_eq,
    List.all_eq_true] at h
  obtain ⟨⟨⟨⟨⟨⟨h1,h2⟩,h3⟩,h4⟩,h5⟩,h6⟩,h7⟩ := h
  refine ⟨h1,h2,h3,h4,h5,soundPositions _ _ h6,?_⟩
  intro hf
  exact h7.resolve_left (by simp [hf])

def trace (stack : List Nat) : List Frame → Option (List Nat)
  | [] => if stack = [] then some [] else none
  | f :: rest => match stack with
    | [] => none
    | t :: todo =>
      if t = f.turn ∧ checkFrame f = true then
        if f.leaf then (trace todo rest).map (f.consumed ++ ·)
        else trace (f.consumed ++ todo) rest
      else none

theorem soundTrace (stack : List Nat) (fs : List Frame) (leaves : List Nat) :
    trace stack fs = some leaves → Walk stack fs leaves := by
  induction fs generalizing stack leaves with
  | nil =>
    cases stack with
    | nil => simp [trace]; exact fun h => h ▸ Walk.done
    | cons => simp [trace]
  | cons f rest ih =>
    cases stack with
    | nil => simp [trace]
    | cons t todo =>
      simp only [trace]
      split
      · rename_i h
        obtain ⟨rfl, ok⟩ := h
        split
        · rename_i leaf
          cases he : trace todo rest with
          | none => simp
          | some tail =>
            simp only [Option.map, Option.some.injEq]
            intro eq
            subst leaves
            exact Walk.read (soundFrame _ ok) leaf (ih _ _ he)
        · rename_i branch
          exact fun h => Walk.merge (soundFrame _ ok) (by simpa using branch) (ih _ _ h)
      · simp

def checkTransfer (j : Transfer) : Bool :=
  checkOwnership j && decide (trace [j.root] j.frames = some (units j)) &&
  decide ((j.inventory = j.frames.map Frame.turn ∧ j.inventory.Nodup)) && (checkHistory j.history && j.inventory.all (fun t => decide (t ∈ logicalTurns j.history))) &&
  decide (j.anchor = j.snapshot) && decide (j.candidate = j.rendered)

theorem soundTransfer (j : Transfer) (h : checkTransfer j = true) :
    ExactOwnership j ∧ CompleteHandoffs j ∧ BoundOutput j := by
  simp only [checkTransfer, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at h
  obtain ⟨⟨⟨⟨⟨ho,ht⟩,hi⟩,hh⟩,ha⟩,hr⟩ := h
  exact ⟨soundOwnership _ ho, ⟨soundTrace _ _ _ ht, hi, soundHistory _ hh.1, hh.2⟩, ha, hr⟩

structure Assertion where
  turn : Nat
  goal : Nat
  parent : Nat
  content : Nat
  body : Nat
  words : Nat
  citations : List Nat

structure Answer where
  journal : Transfer
  required : List Nat
  writers : List Nat
  assertions : List Assertion

def Rooted (history : History) (root : Nat) (a : Assertion) : Prop :=
  a.turn ∈ logicalTurns history ∧
  a.parent = root ∧ root < a.turn ∧ 0 < a.words ∧ a.content = a.body ∧
  a.citations ≠ []

def AnswerDelivery (o : Answer) : Prop :=
  ExactOwnership o.journal ∧ CompleteHandoffs o.journal ∧ BoundOutput o.journal ∧
  o.assertions ≠ [] ∧ o.required = o.assertions.map Assertion.goal ∧
  o.writers = o.assertions.map Assertion.turn ∧
  ∀ a ∈ o.assertions, Rooted o.journal.history o.journal.root a

def checkDelivery (o : Answer) : Bool :=
  checkTransfer o.journal && decide (o.assertions.length ≠ 0) &&
  decide (o.required = o.assertions.map Assertion.goal) &&
  decide (o.writers = o.assertions.map Assertion.turn) &&
  o.assertions.all fun a => decide (a.turn ∈ logicalTurns o.journal.history ∧
    a.parent = o.journal.root ∧ o.journal.root < a.turn ∧
    0 < a.words ∧ a.content = a.body ∧ a.citations ≠ [])

theorem soundDelivery (o : Answer) (h : checkDelivery o = true) : AnswerDelivery o := by
  simp only [checkDelivery, Bool.and_eq_true, List.all_eq_true, decide_eq_true_eq] at h
  obtain ⟨⟨⟨⟨hj,hn⟩,hg⟩,hw⟩,ha⟩ := h
  obtain ⟨ho,ht,hb⟩ := soundTransfer _ hj
  exact ⟨ho,ht,hb,by simpa using hn,hg,hw,ha⟩

end Myrmia

namespace Myrmia

structure Derivation where
  turn : Nat
  verdict : Nat
  positive : Bool
  selected : List Nat
  inspected : List Nat
  premises : List Nat
  reviewed : List Nat
  citations : List Nat

structure Challenge where
  target : Nat
  scan : List Nat
  rivals : List Nat
  dismissed : List Nat

structure Support where
  answer : Answer
  proposals : List Nat
  dispositions : List Nat
  accepted : List Derivation
  challenges : List Challenge
  review : List Nat
  passed : Bool
  partitioned : Bool
  pending : List Nat
  obsolete : List Nat

def premiseCitations (s : Support) (d : Derivation) : List Nat :=
  (d.premises.flatMap fun t =>
    (s.accepted.filter fun a => a.turn == t).flatMap Derivation.citations).eraseDups

/-- Every positive vertex has the complete checked conjunction of its
    predecessors. Strictly decreasing turn numbers prevent support cycles. -/
def Current (s : Support) (d : Derivation) : Prop :=
  d.turn ∈ logicalTurns s.answer.journal.history ∧ d.verdict ∈ logicalTurns s.answer.journal.history ∧
  d.turn ≤ d.verdict ∧ d.positive = true ∧ d.selected = d.inspected ∧
  d.premises = d.reviewed ∧ d.citations ≠ [] ∧
  ((d.premises = [] ∧ d.selected = d.citations) ∨
   (d.premises ≠ [] ∧ d.selected = [] ∧ d.citations = premiseCitations s d)) ∧
  (∀ id ∈ d.citations, id ∈ units s.answer.journal) ∧
  (∀ p ∈ d.premises, p < d.turn ∧ p ∈ s.accepted.map Derivation.turn)

def ReviewedScope (s : Support) : Prop :=
  if s.partitioned then s.challenges.flatMap Challenge.scan = units s.answer.journal
  else ∀ c ∈ s.challenges, c.scan = units s.answer.journal

def checkScope (s : Support) : Bool :=
  if s.partitioned then decide (s.challenges.flatMap Challenge.scan = units s.answer.journal)
  else s.challenges.all fun c => decide (c.scan = units s.answer.journal)

theorem soundScope (s : Support) (h : checkScope s = true) : ReviewedScope s := by
  cases hp : s.partitioned <;> simp [checkScope, ReviewedScope, hp] at h ⊢ <;> exact h

def RequiredClosure (s : Support) : Prop :=
  s.pending = [] ∧ s.obsolete = [] ∧ s.passed = true ∧
  (s.proposals = s.dispositions ∧ s.proposals.Nodup ∧ s.answer.writers.Nodup ∧
    (s.accepted.map Derivation.turn).Nodup ∧ s.answer.writers ⊆ s.proposals) ∧ s.answer.writers = s.review ∧
  s.answer.writers = s.challenges.map Challenge.target ∧
  (∀ t ∈ s.proposals ++ s.challenges.flatMap Challenge.rivals, t ∈ logicalTurns s.answer.journal.history) ∧
  ReviewedScope s ∧ (∀ c ∈ s.challenges, c.rivals = c.dismissed) ∧
  (∀ d ∈ s.accepted, Current s d)

def ClosedSupport (s : Support) (a : Assertion) : Prop :=
  ∃ d ∈ s.accepted, d.turn = a.turn ∧ d.citations = a.citations ∧ d.turn < d.verdict ∧ Current s d

def checkVertex (s : Support) (d : Derivation) : Bool :=
  decide (d.turn ∈ logicalTurns s.answer.journal.history ∧ d.verdict ∈ logicalTurns s.answer.journal.history ∧
  d.turn ≤ d.verdict ∧ d.positive = true ∧ d.selected = d.inspected ∧
    d.premises = d.reviewed ∧ d.citations ≠ [] ∧
    ((d.premises = [] ∧ d.selected = d.citations) ∨
     (d.premises ≠ [] ∧ d.selected = [] ∧ d.citations = premiseCitations s d))) &&
  d.citations.all (fun id => decide (id ∈ units s.answer.journal)) &&
  d.premises.all fun p => decide (p < d.turn ∧ p ∈ s.accepted.map Derivation.turn)

theorem soundVertex (s : Support) (d : Derivation) (h : checkVertex s d = true) :
    Current s d := by
  simp only [checkVertex, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at h
  obtain ⟨⟨⟨ht,hv,h1,h2,h3,h4,h5,h6⟩,hs⟩,hp⟩ := h
  exact ⟨ht,hv,h1,h2,h3,h4,h5,h6,hs,hp⟩

def checkClosure (s : Support) : Bool :=
  checkDelivery s.answer &&
  decide (s.pending = [] ∧ s.obsolete = [] ∧ s.passed = true ∧
    (s.proposals = s.dispositions ∧ s.proposals.Nodup ∧ s.answer.writers.Nodup ∧
    (s.accepted.map Derivation.turn).Nodup ∧ s.answer.writers ⊆ s.proposals) ∧ s.answer.writers = s.review ∧
    s.answer.writers = s.challenges.map Challenge.target) &&
  (s.proposals ++ s.challenges.flatMap Challenge.rivals).all
    (fun t => decide (t ∈ logicalTurns s.answer.journal.history)) &&
  checkScope s && s.challenges.all (fun c => decide (c.rivals = c.dismissed)) &&
  s.accepted.all (checkVertex s) &&
  s.answer.assertions.all fun a =>
    s.accepted.any fun d => decide (d.turn = a.turn ∧ d.citations = a.citations ∧ d.turn < d.verdict)

def Closure (s : Support) : Prop :=
  AnswerDelivery s.answer ∧ RequiredClosure s ∧
  ∀ a ∈ s.answer.assertions, ClosedSupport s a

theorem soundClosure (s : Support) (h : checkClosure s = true) : Closure s := by
  simp only [checkClosure, Bool.and_eq_true, decide_eq_true_eq,
    List.all_eq_true, List.any_eq_true] at h
  obtain ⟨⟨⟨⟨⟨⟨hd,⟨h1,h2,h3,h4,h5,h6⟩⟩,hturns⟩,hs⟩,hc⟩,hv⟩,ha⟩ := h
  have currents := fun d mem => soundVertex s d (hv d mem)
  refine ⟨soundDelivery _ hd, ⟨h1,h2,h3,h4,h5,h6,hturns,soundScope _ hs,hc,currents⟩, ?_⟩
  intro a mem
  obtain ⟨d,hd,ht,hc,hv⟩ := ha a mem
  exact ⟨d,hd,ht,hc,hv,currents d hd⟩

/-- The output type is disjoint from Answer. No arbitrary strings, claims or
    attachment channel. Code 1 is an absent dependency; 2 is a conflict. -/
structure Blocker where
  code : Nat
  goal : Nat
  binding : Nat
  refs : List Nat
  checks : List Nat
  deriving DecidableEq

structure Diagnostic where
  journal : Transfer
  required : List Nat
  closed : List Nat
  pending : List Nat
  rootInput : Nat
  scan : List Nat
  dependencies : List Nat
  found : List Nat
  incompatible : List Nat
  supported : List Nat
  live : Blocker
  output : Blocker

def CheckedBlocker (d : Diagnostic) : Prop :=
  d.live.goal ∈ d.required ∧ d.live.goal ∉ d.closed ∧ d.pending = [] ∧
  d.rootInput = d.journal.root ∧ d.scan = units d.journal ∧
  d.live.refs ≠ [] ∧ d.live.checks ≠ [] ∧
  (∀ t ∈ d.live.checks, t ∈ logicalTurns d.journal.history) ∧
  (∀ u ∈ d.live.refs, u ∈ units d.journal) ∧
  ((d.live.code = 1 ∧ d.live.binding ∈ d.dependencies ∧
    d.live.binding ∉ d.found ∧ d.live.checks = d.supported) ∨
   (d.live.code = 2 ∧ d.live.binding ∈ d.dependencies ∧ 2 ≤ d.live.checks.eraseDups.length ∧
    d.live.checks = d.incompatible ∧ d.live.checks = d.supported))

def DiagnosticOnly (d : Diagnostic) : Prop :=
  d.output = d.live ∧ (d.output.code = 1 ∨ d.output.code = 2)

def checkDiagnostic (d : Diagnostic) : Bool :=
  checkTransfer d.journal &&
  decide (d.live.goal ∈ d.required ∧ d.live.goal ∉ d.closed ∧ d.pending = [] ∧
    d.rootInput = d.journal.root ∧ d.scan = units d.journal ∧
    d.live.refs ≠ [] ∧ d.live.checks ≠ []) &&
  d.live.checks.all (fun t => decide (t ∈ logicalTurns d.journal.history)) &&
  d.live.refs.all (fun u => decide (u ∈ units d.journal)) &&
  decide ((d.live.code = 1 ∧ d.live.binding ∈ d.dependencies ∧
           d.live.binding ∉ d.found ∧ d.live.checks = d.supported) ∨
          (d.live.code = 2 ∧ d.live.binding ∈ d.dependencies ∧ 2 ≤ d.live.checks.eraseDups.length ∧
           d.live.checks = d.incompatible ∧ d.live.checks = d.supported)) &&
  decide (d.output = d.live)

def DiagnosticDelivery (d : Diagnostic) : Prop :=
  ExactOwnership d.journal ∧ CompleteHandoffs d.journal ∧ BoundOutput d.journal ∧
  CheckedBlocker d ∧ DiagnosticOnly d

theorem soundDiagnostic (d : Diagnostic) (h : checkDiagnostic d = true) :
    DiagnosticDelivery d := by
  simp only [checkDiagnostic, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at h
  obtain ⟨⟨⟨⟨⟨ht,⟨hg,hn,hp,hr,hs,hrefs,hchecks⟩⟩,hturns⟩,hu⟩,hc⟩,he⟩ := h
  obtain ⟨ho,hh,hb⟩ := soundTransfer _ ht
  refine ⟨ho,hh,hb,⟨hg,hn,hp,hr,hs,hrefs,hchecks,hturns,hu,hc⟩,he,?_⟩
  rw [he]
  exact hc.elim (fun h => Or.inl h.1) (fun h => Or.inr h.1)

/-- Applies to any deterministic fold, including rejecting states. Equality
    of the concatenated event stream is separately checked against the anchor.
    Refinement of the storage operations remains a host assumption. -/
theorem pagesRefine {S E : Type} (step : S → E → S) (s : S) (pages : List (List E)) :
    pages.foldl (fun acc page => page.foldl step acc) s = pages.flatten.foldl step s := by
  induction pages generalizing s with
  | nil => rfl
  | cons page rest ih => simp only [List.foldl_cons, ih, List.flatten_cons, List.foldl_append]

theorem restartRefines {S E : Type} (step : S → E → S) (s : S)
    (before after : List (List E)) :
    after.foldl (fun acc page => page.foldl step acc)
      (before.foldl (fun acc page => page.foldl step acc) s) =
    (before ++ after).flatten.foldl step s := by
  rw [← List.foldl_append, pagesRefine]

#print axioms soundDelivery
#print axioms soundClosure
#print axioms soundDiagnostic
#print axioms pagesRefine
#print axioms restartRefines

end Myrmia
