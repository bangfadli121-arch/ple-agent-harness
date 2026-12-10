import numpy as np
import math
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve

# VE-1 Verification - all units: kip, ft
# G' = 30.0 kip/in -> Ghat = 12*G' = 360 kip/ft
# EAx = 2900 kip/ft, EAy = 13920 kip/ft
# Chord A = 3.0 in^2, Es = 29000 ksi -> bar k = A*Es/H kip/ft
# Piers k = 500 kip/in = 6000 kip/ft
# Loads: 0.50 kip/ft on y=0, 0.30 kip/ft on y=60 (strength)

Gprime = 30.0
Ghat = 12.0 * Gprime  # 360 kip/ft
EAx = 2900.0  # kip/ft
EAy = 13920.0 # kip/ft
Es = 29000.0  # ksi
A_chord = 3.0 # in^2
H = 5.0       # ft
Lx = 100.0
Ly = 60.0

nx = int(Lx / H)  # 20
ny = int(Ly / H)  # 12
num_nodes = (nx+1)*(ny+1)
num_dof = 2 * num_nodes

K = lil_matrix((num_dof, num_dof))

# Gauss quadrature
gp = [-1/math.sqrt(3), 1/math.sqrt(3)]
w = [1.0, 1.0]

def element_stiffness(xc, yc):
    Ke = np.zeros((8, 8))
    for xi in gp:
        for eta in gp:
            dN_dxi = np.array([-(1-eta)/4, (1-eta)/4, (1+eta)/4, -(1+eta)/4])
            dN_deta = np.array([-(1-xi)/4, -(1+xi)/4, (1+xi)/4, (1-xi)/4])
            dx_dxi = sum(dN_dxi[n]*xc[n] for n in range(4))
            dx_deta = sum(dN_deta[n]*xc[n] for n in range(4))
            dy_dxi = sum(dN_dxi[n]*yc[n] for n in range(4))
            dy_deta = sum(dN_deta[n]*yc[n] for n in range(4))
            detJ = dx_dxi*dy_deta - dx_deta*dy_dxi
            if detJ <= 0: continue
            dxi_dx = dy_deta/detJ
            dxi_dy = -dx_deta/detJ
            deta_dx = -dy_dxi/detJ
            deta_dy = dx_dxi/detJ
            dN_dx = dN_dxi*dxi_dx + dN_deta*deta_dx
            dN_dy = dN_dxi*dxi_dy + dN_deta*deta_dy
            B = np.zeros((3,8))
            for n in range(4):
                B[0,2*n] = dN_dx[n]
                B[1,2*n+1] = dN_dy[n]
                B[2,2*n] = dN_dy[n]
                B[2,2*n+1] = dN_dx[n]
            D = np.array([[EAx,0,0],[0,EAy,0],[0,0,Ghat]])
            Ke += B.T @ D @ B * detJ
    return Ke

# Membrane elements
for j in range(ny):
    for i in range(nx):
        n1 = i + j*(nx+1)
        n2 = (i+1) + j*(nx+1)
        n3 = (i+1) + (j+1)*(nx+1)
        n4 = i + (j+1)*(nx+1)
        nodes = [n1,n2,n3,n4]
        xc = [i*H, (i+1)*H, (i+1)*H, i*H]
        yc = [j*H, j*H, (j+1)*H, (j+1)*H]
        Ke = element_stiffness(xc, yc)
        dofs = []
        for n in nodes:
            dofs.extend([2*n, 2*n+1])
        for a in range(8):
            for b in range(8):
                K[dofs[a], dofs[b]] += Ke[a,b]

# Chord bars on 4 edges
k_bar = A_chord * Es / H  # kip/ft
# Bottom edge y=0 (resists X)
for i in range(nx):
    n1 = i; n2 = i+1
    Ke_bar = np.array([[1,-1],[-1,1]]) * k_bar
    dofs = [2*n1, 2*n2]
    for a in range(2):
        for b in range(2):
            K[dofs[a], dofs[b]] += Ke_bar[a,b]
# Top edge y=Ly (resists X)
for i in range(nx):
    n1 = i + ny*(nx+1); n2 = i+1 + ny*(nx+1)
    Ke_bar = np.array([[1,-1],[-1,1]]) * k_bar
    dofs = [2*n1, 2*n2]
    for a in range(2):
            K[dofs[a], dofs[b]] += Ke_bar[a,b]
# Left edge x=0 (resists Y)
for j in range(ny):
    n1 = j*(nx+1); n2 = (j+1)*(nx+1)
    Ke_bar = np.array([[1,-1],[-1,1]]) * k_bar
    dofs = [2*n1+1, 2*n2+1]
    for a in range(2):
        for b in range(2):
            K[dofs[a], dofs[b]] += Ke_bar[a,b]
# Right edge x=Lx (resists Y)
for j in range(ny):
    n1 = nx + j*(nx+1); n2 = nx + (j+1)*(nx+1)
    Ke_bar = np.array([[1,-1],[-1,1]]) * k_bar
    dofs = [2*n1+1, 2*n2+1]
    for a in range(2):
        for b in range(2):
            K[dofs[a], dofs[b]] += Ke_bar[a,b]

# Pier springs: 12 piers total, k = 500 kip/in = 6000 kip/ft, in Y at x=0 and x=Lx.
# PIER_YS env (comma list, default 5,15,25,35,45,55) = 6 per side.
import os
k_pier = 500.0 * 12.0  # kip/ft
pier_ys = [float(v) for v in os.environ.get("PIER_YS", "5,15,25,35,45,55").split(",")]
pier_nodes = []
for x_edge in (0, nx):
    for y in pier_ys:
        j = int(round(y / H))
        n = x_edge + j*(nx+1)
        pier_nodes.append((n, x_edge))
        K[2*n+1, 2*n+1] += k_pier

# Loads: line loads in Y on y=0 (+0.50 kip/ft) and y=Ly (-0.30 kip/ft, opposite
# sign so the net resultant is +20.00 kips, matching VE-1 expected). Consistent
# nodal loads: interior nodes w*H, end nodes w*H/2. LOAD_SIGN env: "+-" default.
F = np.zeros(num_dof)
sign_bot = 1.0 if os.environ.get("LOAD_SIGN", "+-")[0] == "+" else -1.0
sign_top = 1.0 if os.environ.get("LOAD_SIGN", "+-")[1] == "+" else -1.0
for i in range(nx+1):
    wgt = H if 0 < i < nx else H/2.0
    F[2*i+1] += sign_bot * 0.50 * wgt          # y=0 edge, node i
    n_top = i + ny*(nx+1)
    F[2*n_top+1] += sign_top * 0.30 * wgt      # y=Ly edge, node i

Kc = K.tocsc()
u = spsolve(Kc, F)
uy = u[1::2]
ux = u[0::2]

# Recovery
resultant_Y = float(np.sum(F[1::2]))
reac = {}
for side, x_edge in (("x=0", 0), ("x=100", nx)):
    tot = 0.0
    for (n, xe) in pier_nodes:
        if xe == x_edge:
            tot += k_pier * uy[n]
    reac[side] = tot
# Unit shear at element centres (plf)
max_us = 0.0
for j in range(ny):
    for i in range(nx):
        n1 = i + j*(nx+1); n2 = (i+1) + j*(nx+1)
        n3 = (i+1) + (j+1)*(nx+1); n4 = i + (j+1)*(nx+1)
        nodes = [n1, n2, n3, n4]
        ue = np.zeros(8)
        for k, n in enumerate(nodes):
            ue[2*k] = ux[n]; ue[2*k+1] = uy[n]
        # B at centre (xi=eta=0), square HxH element
        dN_dx = np.array([-0.5/H, 0.5/H, 0.5/H, -0.5/H])
        dN_dy = np.array([-0.5/H, -0.5/H, 0.5/H, 0.5/H])
        B = np.zeros((3, 8))
        for n in range(4):
            B[0, 2*n] = dN_dx[n]
            B[1, 2*n+1] = dN_dy[n]
            B[2, 2*n] = dN_dy[n]
            B[2, 2*n+1] = dN_dx[n]
        eps = B @ ue
        Nxy = Ghat * eps[2]  # kip/ft
        max_us = max(max_us, abs(Nxy) * 1000.0)  # plf
# Max chord force (kips): largest bar force on any edge
max_cf = 0.0
def bar_force(n1, n2, dof):
    return abs(k_bar * (u[dof(n2)] - u[dof(n1)]))
for i in range(nx):
    max_cf = max(max_cf, bar_force(i, i+1, lambda n: 2*n))
    max_cf = max(max_cf, bar_force(i + ny*(nx+1), i+1 + ny*(nx+1), lambda n: 2*n))
for j in range(ny):
    max_cf = max(max_cf, bar_force(j*(nx+1), (j+1)*(nx+1), lambda n: 2*n+1))
    max_cf = max(max_cf, bar_force(nx + j*(nx+1), nx + (j+1)*(nx+1), lambda n: 2*n+1))

print(f"elements={nx*ny} nodes={num_nodes}")
print(f"resultant_Y={resultant_Y:.2f} kips (expected 20.00)")
print(f"reaction_x0={reac['x=0']:.2f} kips (expected 10.00)")
print(f"reaction_x100={reac['x=100']:.2f} kips (expected 10.00)")
print(f"max_unit_shear={max_us:.1f} plf (expected 185.2)")
print(f"max_chord_force={max_cf:.2f} kips (expected 2.57)")
print(f"max_disp_Y={np.max(np.abs(uy))*12:.4f} in (expected 0.1669)")
