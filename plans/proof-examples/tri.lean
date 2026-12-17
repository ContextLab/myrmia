namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
theorem result (n : Nat) : 2 * tri n = n * ( n + 1 ) := by
  induction n <;> simp_all [tri, Nat.mul_add, Nat.add_mul] <;> omega
#print axioms result
end Myrmia
