namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
set_option linter.unusedVariables false in
theorem result (a b c : Nat) (h0 : a + 1 ≤ b) (h1 : 2 * b < c) : 2 * a + 3 ≤ c := by
  omega
#print axioms result
end Myrmia
