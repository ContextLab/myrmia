namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
theorem result : oddSum 0 ≠ 0 * 0 + 1 := by decide
#print axioms result
end Myrmia
