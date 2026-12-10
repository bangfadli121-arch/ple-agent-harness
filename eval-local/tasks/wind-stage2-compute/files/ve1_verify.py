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
        for b in range(2):
