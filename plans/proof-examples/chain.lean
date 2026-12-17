namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
theorem step0 (a b : Nat) (h0 : a + 200000 + 700100 ≤ b + 199990 + 700100) : a + 10 ≤ b := by
  omega
theorem step1 (a b : Nat) (h0 : a + 200013 + 700121 < b + 200002 + 700121) : a + 12 ≤ b := by
  omega
theorem step2 (a b c : Nat) (h0 : a + 10 ≤ b) (h1 : b + 12 ≤ c) : a + 22 ≤ c := by
  omega
theorem step3 (a b : Nat) (h0 : a + 200026 + 700142 ≤ b + 200014 + 700142) : a + 12 ≤ b := by
  omega
theorem step4 (a b : Nat) (h0 : a + 200039 + 700163 < b + 200026 + 700163) : a + 14 ≤ b := by
  omega
theorem step5 (a b : Nat) (h0 : a + 200052 + 700184 ≤ b + 200038 + 700184) : a + 14 ≤ b := by
  omega
theorem step6 (a b c : Nat) (h0 : a + 14 ≤ b) (h1 : b + 14 ≤ c) : a + 28 ≤ c := by
  omega
theorem step7 (a b c : Nat) (h0 : a + 12 ≤ b) (h1 : b + 28 ≤ c) : a + 40 ≤ c := by
  omega
theorem step8 (a b c : Nat) (h0 : a + 22 ≤ b) (h1 : b + 40 ≤ c) : a + 62 ≤ c := by
  omega
theorem step9 (a b : Nat) (h0 : a + 200065 + 700205 < b + 200050 + 700205) : a + 16 ≤ b := by
  omega
theorem step10 (a b : Nat) (h0 : a + 200078 + 700226 ≤ b + 200062 + 700226) : a + 16 ≤ b := by
  omega
theorem step11 (a b c : Nat) (h0 : a + 16 ≤ b) (h1 : b + 16 ≤ c) : a + 32 ≤ c := by
  omega
theorem step12 (a b : Nat) (h0 : a + 200091 + 700247 < b + 200074 + 700247) : a + 18 ≤ b := by
  omega
theorem step13 (a b : Nat) (h0 : a + 200104 + 700268 ≤ b + 200086 + 700268) : a + 18 ≤ b := by
  omega
theorem step14 (a b : Nat) (h0 : a + 200117 + 700289 < b + 200098 + 700289) : a + 20 ≤ b := by
  omega
theorem step15 (a b c : Nat) (h0 : a + 18 ≤ b) (h1 : b + 20 ≤ c) : a + 38 ≤ c := by
  omega
theorem step16 (a b c : Nat) (h0 : a + 18 ≤ b) (h1 : b + 38 ≤ c) : a + 56 ≤ c := by
  omega
theorem step17 (a b c : Nat) (h0 : a + 32 ≤ b) (h1 : b + 56 ≤ c) : a + 88 ≤ c := by
  omega
theorem step18 (a b c : Nat) (h0 : a + 62 ≤ b) (h1 : b + 88 ≤ c) : a + 150 ≤ c := by
  omega
theorem step19 (a b : Nat) (h0 : a + 200130 + 700310 ≤ b + 200110 + 700310) : a + 20 ≤ b := by
  omega
theorem step20 (a b : Nat) (h0 : a + 200143 + 700331 < b + 200122 + 700331) : a + 22 ≤ b := by
  omega
theorem step21 (a b c : Nat) (h0 : a + 20 ≤ b) (h1 : b + 22 ≤ c) : a + 42 ≤ c := by
  omega
theorem step22 (a b : Nat) (h0 : a + 200156 + 700352 ≤ b + 200134 + 700352) : a + 22 ≤ b := by
  omega
theorem step23 (a b : Nat) (h0 : a + 200169 + 700373 < b + 200146 + 700373) : a + 24 ≤ b := by
  omega
theorem step24 (a b : Nat) (h0 : a + 200182 + 700394 ≤ b + 200158 + 700394) : a + 24 ≤ b := by
  omega
theorem step25 (a b c : Nat) (h0 : a + 24 ≤ b) (h1 : b + 24 ≤ c) : a + 48 ≤ c := by
  omega
theorem step26 (a b c : Nat) (h0 : a + 22 ≤ b) (h1 : b + 48 ≤ c) : a + 70 ≤ c := by
  omega
theorem step27 (a b c : Nat) (h0 : a + 42 ≤ b) (h1 : b + 70 ≤ c) : a + 112 ≤ c := by
  omega
theorem step28 (a b : Nat) (h0 : a + 200195 + 700415 < b + 200170 + 700415) : a + 26 ≤ b := by
  omega
theorem step29 (a b : Nat) (h0 : a + 200208 + 700436 ≤ b + 200182 + 700436) : a + 26 ≤ b := by
  omega
theorem step30 (a b c : Nat) (h0 : a + 26 ≤ b) (h1 : b + 26 ≤ c) : a + 52 ≤ c := by
  omega
theorem step31 (a b : Nat) (h0 : a + 200221 + 700457 < b + 200194 + 700457) : a + 28 ≤ b := by
  omega
theorem step32 (a b : Nat) (h0 : a + 200234 + 700478 ≤ b + 200206 + 700478) : a + 28 ≤ b := by
  omega
theorem step33 (a b : Nat) (h0 : a + 200247 + 700499 < b + 200218 + 700499) : a + 30 ≤ b := by
  omega
theorem step34 (a b c : Nat) (h0 : a + 28 ≤ b) (h1 : b + 30 ≤ c) : a + 58 ≤ c := by
  omega
theorem step35 (a b c : Nat) (h0 : a + 28 ≤ b) (h1 : b + 58 ≤ c) : a + 86 ≤ c := by
  omega
theorem step36 (a b c : Nat) (h0 : a + 52 ≤ b) (h1 : b + 86 ≤ c) : a + 138 ≤ c := by
  omega
theorem step37 (a b c : Nat) (h0 : a + 112 ≤ b) (h1 : b + 138 ≤ c) : a + 250 ≤ c := by
  omega
theorem step38 (a b c : Nat) (h0 : a + 150 ≤ b) (h1 : b + 250 ≤ c) : a + 400 ≤ c := by
  omega
theorem step39 (a b : Nat) (h0 : a + 200260 + 700520 ≤ b + 200230 + 700520) : a + 30 ≤ b := by
  omega
theorem step40 (a b : Nat) (h0 : a + 200273 + 700541 < b + 200242 + 700541) : a + 32 ≤ b := by
  omega
theorem step41 (a b c : Nat) (h0 : a + 30 ≤ b) (h1 : b + 32 ≤ c) : a + 62 ≤ c := by
  omega
theorem step42 (a b : Nat) (h0 : a + 200286 + 700562 ≤ b + 200254 + 700562) : a + 32 ≤ b := by
  omega
theorem step43 (a b : Nat) (h0 : a + 200299 + 700583 < b + 200266 + 700583) : a + 34 ≤ b := by
  omega
theorem step44 (a b : Nat) (h0 : a + 200312 + 700604 ≤ b + 200278 + 700604) : a + 34 ≤ b := by
  omega
theorem step45 (a b c : Nat) (h0 : a + 34 ≤ b) (h1 : b + 34 ≤ c) : a + 68 ≤ c := by
  omega
theorem step46 (a b c : Nat) (h0 : a + 32 ≤ b) (h1 : b + 68 ≤ c) : a + 100 ≤ c := by
  omega
theorem step47 (a b c : Nat) (h0 : a + 62 ≤ b) (h1 : b + 100 ≤ c) : a + 162 ≤ c := by
  omega
theorem step48 (a b : Nat) (h0 : a + 200325 + 700625 < b + 200290 + 700625) : a + 36 ≤ b := by
  omega
theorem step49 (a b : Nat) (h0 : a + 200338 + 700646 ≤ b + 200302 + 700646) : a + 36 ≤ b := by
  omega
theorem step50 (a b c : Nat) (h0 : a + 36 ≤ b) (h1 : b + 36 ≤ c) : a + 72 ≤ c := by
  omega
theorem step51 (a b : Nat) (h0 : a + 200351 + 700667 < b + 200314 + 700667) : a + 38 ≤ b := by
  omega
theorem step52 (a b : Nat) (h0 : a + 200364 + 700688 ≤ b + 200326 + 700688) : a + 38 ≤ b := by
  omega
theorem step53 (a b : Nat) (h0 : a + 200377 + 700709 < b + 200338 + 700709) : a + 40 ≤ b := by
  omega
theorem step54 (a b c : Nat) (h0 : a + 38 ≤ b) (h1 : b + 40 ≤ c) : a + 78 ≤ c := by
  omega
theorem step55 (a b c : Nat) (h0 : a + 38 ≤ b) (h1 : b + 78 ≤ c) : a + 116 ≤ c := by
  omega
theorem step56 (a b c : Nat) (h0 : a + 72 ≤ b) (h1 : b + 116 ≤ c) : a + 188 ≤ c := by
  omega
theorem step57 (a b c : Nat) (h0 : a + 162 ≤ b) (h1 : b + 188 ≤ c) : a + 350 ≤ c := by
  omega
theorem step58 (a b : Nat) (h0 : a + 200390 + 700730 ≤ b + 200350 + 700730) : a + 40 ≤ b := by
  omega
theorem step59 (a b : Nat) (h0 : a + 200403 + 700751 < b + 200362 + 700751) : a + 42 ≤ b := by
  omega
theorem step60 (a b c : Nat) (h0 : a + 40 ≤ b) (h1 : b + 42 ≤ c) : a + 82 ≤ c := by
  omega
theorem step61 (a b : Nat) (h0 : a + 200416 + 700772 ≤ b + 200374 + 700772) : a + 42 ≤ b := by
  omega
theorem step62 (a b : Nat) (h0 : a + 200429 + 700793 < b + 200386 + 700793) : a + 44 ≤ b := by
  omega
theorem step63 (a b : Nat) (h0 : a + 200442 + 700814 ≤ b + 200398 + 700814) : a + 44 ≤ b := by
  omega
theorem step64 (a b c : Nat) (h0 : a + 44 ≤ b) (h1 : b + 44 ≤ c) : a + 88 ≤ c := by
  omega
theorem step65 (a b c : Nat) (h0 : a + 42 ≤ b) (h1 : b + 88 ≤ c) : a + 130 ≤ c := by
  omega
theorem step66 (a b c : Nat) (h0 : a + 82 ≤ b) (h1 : b + 130 ≤ c) : a + 212 ≤ c := by
  omega
theorem step67 (a b : Nat) (h0 : a + 200455 + 700835 < b + 200410 + 700835) : a + 46 ≤ b := by
  omega
theorem step68 (a b : Nat) (h0 : a + 200468 + 700856 ≤ b + 200422 + 700856) : a + 46 ≤ b := by
  omega
theorem step69 (a b c : Nat) (h0 : a + 46 ≤ b) (h1 : b + 46 ≤ c) : a + 92 ≤ c := by
  omega
theorem step70 (a b : Nat) (h0 : a + 200481 + 700877 < b + 200434 + 700877) : a + 48 ≤ b := by
  omega
theorem step71 (a b : Nat) (h0 : a + 200494 + 700898 ≤ b + 200446 + 700898) : a + 48 ≤ b := by
  omega
theorem step72 (a b : Nat) (h0 : a + 200507 + 700919 < b + 200458 + 700919) : a + 50 ≤ b := by
  omega
theorem step73 (a b c : Nat) (h0 : a + 48 ≤ b) (h1 : b + 50 ≤ c) : a + 98 ≤ c := by
  omega
theorem step74 (a b c : Nat) (h0 : a + 48 ≤ b) (h1 : b + 98 ≤ c) : a + 146 ≤ c := by
  omega
theorem step75 (a b c : Nat) (h0 : a + 92 ≤ b) (h1 : b + 146 ≤ c) : a + 238 ≤ c := by
  omega
theorem step76 (a b c : Nat) (h0 : a + 212 ≤ b) (h1 : b + 238 ≤ c) : a + 450 ≤ c := by
  omega
theorem step77 (a b c : Nat) (h0 : a + 350 ≤ b) (h1 : b + 450 ≤ c) : a + 800 ≤ c := by
  omega
theorem step78 (a b c : Nat) (h0 : a + 400 ≤ b) (h1 : b + 800 ≤ c) : a + 1200 ≤ c := by
  omega
theorem result (x0 x1 x2 x3 x4 x5 x6 x7 x8 x9 x10 x11 x12 x13 x14 x15 x16 x17 x18 x19 x20 x21 x22 x23 x24 x25 x26 x27 x28 x29 x30 x31 x32 x33 x34 x35 x36 x37 x38 x39 x40 : Nat)
    (h0 : x0 + 200000 + 700100 ≤ x1 + 199990 + 700100)
    (h1 : x1 + 200013 + 700121 < x2 + 200002 + 700121)
    (h2 : x2 + 200026 + 700142 ≤ x3 + 200014 + 700142)
    (h3 : x3 + 200039 + 700163 < x4 + 200026 + 700163)
    (h4 : x4 + 200052 + 700184 ≤ x5 + 200038 + 700184)
    (h5 : x5 + 200065 + 700205 < x6 + 200050 + 700205)
    (h6 : x6 + 200078 + 700226 ≤ x7 + 200062 + 700226)
    (h7 : x7 + 200091 + 700247 < x8 + 200074 + 700247)
    (h8 : x8 + 200104 + 700268 ≤ x9 + 200086 + 700268)
    (h9 : x9 + 200117 + 700289 < x10 + 200098 + 700289)
    (h10 : x10 + 200130 + 700310 ≤ x11 + 200110 + 700310)
    (h11 : x11 + 200143 + 700331 < x12 + 200122 + 700331)
    (h12 : x12 + 200156 + 700352 ≤ x13 + 200134 + 700352)
    (h13 : x13 + 200169 + 700373 < x14 + 200146 + 700373)
    (h14 : x14 + 200182 + 700394 ≤ x15 + 200158 + 700394)
    (h15 : x15 + 200195 + 700415 < x16 + 200170 + 700415)
    (h16 : x16 + 200208 + 700436 ≤ x17 + 200182 + 700436)
    (h17 : x17 + 200221 + 700457 < x18 + 200194 + 700457)
    (h18 : x18 + 200234 + 700478 ≤ x19 + 200206 + 700478)
    (h19 : x19 + 200247 + 700499 < x20 + 200218 + 700499)
    (h20 : x20 + 200260 + 700520 ≤ x21 + 200230 + 700520)
    (h21 : x21 + 200273 + 700541 < x22 + 200242 + 700541)
    (h22 : x22 + 200286 + 700562 ≤ x23 + 200254 + 700562)
    (h23 : x23 + 200299 + 700583 < x24 + 200266 + 700583)
    (h24 : x24 + 200312 + 700604 ≤ x25 + 200278 + 700604)
    (h25 : x25 + 200325 + 700625 < x26 + 200290 + 700625)
    (h26 : x26 + 200338 + 700646 ≤ x27 + 200302 + 700646)
    (h27 : x27 + 200351 + 700667 < x28 + 200314 + 700667)
    (h28 : x28 + 200364 + 700688 ≤ x29 + 200326 + 700688)
    (h29 : x29 + 200377 + 700709 < x30 + 200338 + 700709)
    (h30 : x30 + 200390 + 700730 ≤ x31 + 200350 + 700730)
    (h31 : x31 + 200403 + 700751 < x32 + 200362 + 700751)
    (h32 : x32 + 200416 + 700772 ≤ x33 + 200374 + 700772)
    (h33 : x33 + 200429 + 700793 < x34 + 200386 + 700793)
    (h34 : x34 + 200442 + 700814 ≤ x35 + 200398 + 700814)
    (h35 : x35 + 200455 + 700835 < x36 + 200410 + 700835)
    (h36 : x36 + 200468 + 700856 ≤ x37 + 200422 + 700856)
    (h37 : x37 + 200481 + 700877 < x38 + 200434 + 700877)
    (h38 : x38 + 200494 + 700898 ≤ x39 + 200446 + 700898)
    (h39 : x39 + 200507 + 700919 < x40 + 200458 + 700919)
    : x0 + 1200 ≤ x40 := by
  have p0 := step0 x0 x1 h0
  have p1 := step1 x1 x2 h1
  have p2 := step2 x0 x1 x2 p0 p1
  have p3 := step3 x2 x3 h2
  have p4 := step4 x3 x4 h3
  have p5 := step5 x4 x5 h4
  have p6 := step6 x3 x4 x5 p4 p5
  have p7 := step7 x2 x3 x5 p3 p6
  have p8 := step8 x0 x2 x5 p2 p7
  have p9 := step9 x5 x6 h5
  have p10 := step10 x6 x7 h6
  have p11 := step11 x5 x6 x7 p9 p10
  have p12 := step12 x7 x8 h7
  have p13 := step13 x8 x9 h8
  have p14 := step14 x9 x10 h9
  have p15 := step15 x8 x9 x10 p13 p14
  have p16 := step16 x7 x8 x10 p12 p15
  have p17 := step17 x5 x7 x10 p11 p16
  have p18 := step18 x0 x5 x10 p8 p17
  have p19 := step19 x10 x11 h10
  have p20 := step20 x11 x12 h11
  have p21 := step21 x10 x11 x12 p19 p20
  have p22 := step22 x12 x13 h12
  have p23 := step23 x13 x14 h13
  have p24 := step24 x14 x15 h14
  have p25 := step25 x13 x14 x15 p23 p24
  have p26 := step26 x12 x13 x15 p22 p25
  have p27 := step27 x10 x12 x15 p21 p26
  have p28 := step28 x15 x16 h15
  have p29 := step29 x16 x17 h16
  have p30 := step30 x15 x16 x17 p28 p29
  have p31 := step31 x17 x18 h17
  have p32 := step32 x18 x19 h18
  have p33 := step33 x19 x20 h19
  have p34 := step34 x18 x19 x20 p32 p33
  have p35 := step35 x17 x18 x20 p31 p34
  have p36 := step36 x15 x17 x20 p30 p35
  have p37 := step37 x10 x15 x20 p27 p36
  have p38 := step38 x0 x10 x20 p18 p37
  have p39 := step39 x20 x21 h20
  have p40 := step40 x21 x22 h21
  have p41 := step41 x20 x21 x22 p39 p40
  have p42 := step42 x22 x23 h22
  have p43 := step43 x23 x24 h23
  have p44 := step44 x24 x25 h24
  have p45 := step45 x23 x24 x25 p43 p44
  have p46 := step46 x22 x23 x25 p42 p45
  have p47 := step47 x20 x22 x25 p41 p46
  have p48 := step48 x25 x26 h25
  have p49 := step49 x26 x27 h26
  have p50 := step50 x25 x26 x27 p48 p49
  have p51 := step51 x27 x28 h27
  have p52 := step52 x28 x29 h28
  have p53 := step53 x29 x30 h29
  have p54 := step54 x28 x29 x30 p52 p53
  have p55 := step55 x27 x28 x30 p51 p54
  have p56 := step56 x25 x27 x30 p50 p55
  have p57 := step57 x20 x25 x30 p47 p56
  have p58 := step58 x30 x31 h30
  have p59 := step59 x31 x32 h31
  have p60 := step60 x30 x31 x32 p58 p59
  have p61 := step61 x32 x33 h32
  have p62 := step62 x33 x34 h33
  have p63 := step63 x34 x35 h34
  have p64 := step64 x33 x34 x35 p62 p63
  have p65 := step65 x32 x33 x35 p61 p64
  have p66 := step66 x30 x32 x35 p60 p65
  have p67 := step67 x35 x36 h35
  have p68 := step68 x36 x37 h36
  have p69 := step69 x35 x36 x37 p67 p68
  have p70 := step70 x37 x38 h37
  have p71 := step71 x38 x39 h38
  have p72 := step72 x39 x40 h39
  have p73 := step73 x38 x39 x40 p71 p72
  have p74 := step74 x37 x38 x40 p70 p73
  have p75 := step75 x35 x37 x40 p69 p74
  have p76 := step76 x30 x35 x40 p66 p75
  have p77 := step77 x20 x30 x40 p57 p76
  have p78 := step78 x0 x20 x40 p38 p77
  exact p78
#print axioms result
end Myrmia
