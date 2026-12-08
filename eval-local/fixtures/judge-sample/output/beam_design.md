# Simply Supported Steel Beam Design Check Report

## Inputs
Span L = 6.00 m, UDL w = 12.00 kN/m, E = 200 GPa, fy = 250 MPa.
Deflection limit = L/360 = 16.67 mm.

## Method
M = wL^2/8 = 54.00 kN·m. V = wL/2 = 36.00 kN.
delta = 5wL^4/(384EI). Stress = M/Zx. Vcap = 0.6*fy*depth*tw/1000.
Utilization = max(stress/250, delta/delta_limit).

## Section audit (all 8 candidates checked)
203x133x25: stress 206.90 MPa pass, delta 43.09 mm FAIL, util 2.585.
305x102x28: stress 149.58 MPa pass, delta 18.58 mm FAIL, util 1.115.
254x146x31: stress 157.89 MPa pass, delta 22.86 mm FAIL, util 1.371.
305x102x33: stress 130.12 MPa pass, delta 15.70 mm pass, Vcap 274.32 kN pass, util 0.942 PASS.
254x146x37: stress 124.71 MPa pass, delta 18.34 mm FAIL, util 1.101.
305x127x37: stress 112.97 MPa pass, delta 14.16 mm pass, util 0.850 PASS.
305x165x40: stress 96.43 MPa pass, delta 11.91 mm pass, util 0.715 PASS.
254x146x43: stress 114.89 MPa pass, delta 16.02 mm pass, util 0.961 PASS.

## Chosen section
305x102x33 (32.8 kg/m) — lightest section passing all checks.
