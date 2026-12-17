namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
set_option linter.unusedVariables false in
theorem result (a b c d e f g h i j k : Nat) (h0 : g ≤ i) (h1 : d ≤ f) (h2 : a ≤ c) (h3 : c ≤ e) (h4 : b ≤ d) (h5 : f ≤ g) (h6 : i ≤ k) (h7 : a ≤ b) (h8 : g ≤ j) (h9 : f ≤ h) (h10 : d ≤ e) (h11 : c ≤ h) : a ≤ k := by
  apply Nat.le_trans h7
  apply Nat.le_trans h4
  apply Nat.le_trans h1
  apply Nat.le_trans h5
  apply Nat.le_trans h0
  exact h6
#print axioms result
end Myrmia
