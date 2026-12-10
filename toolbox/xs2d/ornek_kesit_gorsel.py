"""ornek_kesit_gorsel.py -- xs2d ile uc kesitin alan gorseli (mikroserit / hibrit / CPWG), koordinator 2026-12-01.
Calistir: uv run --no-project --with scikit-fem --with scipy --with matplotlib python toolbox/xs2d/ornek_kesit_gorsel.py
Cikti yolu asagida savefig satirinda; gerekirse degistir."""

SKILL_VERSION = "3.0.0"
import sys, numpy as np, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.tri import Triangulation
import scipy.sparse.linalg as spla
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xs2d import graded, C0L, EPS0
from skfem import MeshTri, Basis, ElementTriP1, ElementTriP0, BilinearForm
from skfem.helpers import dot, grad
plt.rcParams['font.family']='DejaVu Sans'
w,s,h,gw,er=0.2,0.2,1.6,4.0,4.5; a=w/2; b=a+s; slab=(-4.8,4.8)
def field(conds, hot):
    ykeys=[slab[0],slab[1]]; zkeys=[0,h]
    for _,z,y0,y1 in conds: ykeys+=[y0,y1]; zkeys.append(z)
    y=graded(ykeys,-40,40,0.002,1.5); z=graded(zkeys,-30,40,0.002,1.5)
    m=MeshTri.init_tensor(y,z); B=Basis(m,ElementTriP1()); B0=Basis(m,ElementTriP0())
    cy,cz=m.p[:,m.t].mean(axis=1)
    def solve_eps(epsr):
        ev=np.where((cz>0)&(cz<h)&(cy>slab[0])&(cy<slab[1]),epsr,1.0)
        @BilinearForm
        def af(u,v,wf): return wf['ep']*dot(grad(u),grad(v))
        K=af.assemble(B,ep=B0.interpolate(ev))
        P=m.p; cn=[np.where((abs(P[1]-zc)<1e-9)&(P[0]>=y0-1e-9)&(P[0]<=y1+1e-9))[0] for _,zc,y0,y1 in conds]
        alld=np.concatenate(cn); free=np.setdiff1d(np.arange(P.shape[1]),alld)
        u=np.zeros(P.shape[1]); u[cn[hot]]=1.0
        u[free]=spla.spsolve(K[free][:,free].tocsc(),-K[free][:,alld]@u[alld])
        Q=EPS0*(K@u)[cn[hot]].sum()
        return u,Q
    u,C=solve_eps(er); _,C0=solve_eps(1.0)
    Z0=1/(C0L*np.sqrt(C*C0)); ee=C/C0
    # eleman |E|
    p=m.p; t=m.t
    x1,y1=p[:,t[0]]; x2,y2=p[:,t[1]]; x3,y3=p[:,t[2]]
    u1,u2,u3=u[t[0]],u[t[1]],u[t[2]]
    det=(x2-x1)*(y3-y1)-(x3-x1)*(y2-y1)
    gx=((u2-u1)*(y3-y1)-(u3-u1)*(y2-y1))/det; gz=((x2-x1)*(u3-u1)-(x3-x1)*(u2-u1))/det
    return m,u,np.hypot(gx,gz),Z0,ee
tr=('iz',h,-a,a); gL=('solY',h,-b-gw,-b); gR=('sagY',h,b,b+gw); bot=('alt',0.0,-b-gw-0.5,b+gw+0.5)
cases=[("Döküm yok\n(mikroşerit)",[tr,bot],[]),("Tek yanda döküm\n(hibrit)",[tr,gR,bot],[gR]),("İki yanda döküm\n(CPWG)",[tr,gL,gR,bot],[gL,gR])]
cmap=LinearSegmentedColormap.from_list('b',['#ffffff','#cce3fd','#84b9f3','#338ced','#1b64be','#0e3d7e'])
fig,axs=plt.subplots(1,3,figsize=(13,3.9),dpi=200)
fig.patch.set_facecolor('white')
res=[]
for ax,(title,conds,gnds) in zip(axs,cases):
    # topraklar bagli: tek "hot" iz, digerleri 0 -> ayni potansiyel
    m,u,E,Z0,ee=field(conds,0); res.append((Z0,ee))
    sel=(abs(m.p[0])<3)&(m.p[1]>-1)&(m.p[1]<3.5)
    tri=Triangulation(m.p[0],m.p[1],m.t.T)
    tc=ax.tripcolor(tri,facecolors=np.clip(E,1e-2,None),cmap=cmap,norm=LogNorm(vmin=0.03,vmax=20),shading='flat',rasterized=True)
    ax.tricontour(tri,u,levels=np.linspace(0.05,0.95,10),colors='#666666',linewidths=0.6)
    ax.axhspan(0,h,color='#191919',alpha=0.05,lw=0)
    for _,zc,y0,y1 in conds:
        ax.plot([max(y0,-1.6),min(y1,1.6)],[zc,zc],color='#f47230' if _=='iz' else '#191919',lw=3.2,solid_capstyle='butt')
    ax.set_xlim(-1.6,1.6); ax.set_ylim(-0.25,2.45); ax.set_aspect('equal')
    ax.set_title(title,fontsize=12,color='#191919',loc='left')
    ax.text(0.02,0.95,f"Z₀ ≈ {Z0:.0f} Ω   εeff ≈ {ee:.2f}",transform=ax.transAxes,fontsize=12.5,color='#191919',va='top',fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.3',fc='white',ec='none',alpha=0.85))
    ax.text(1.55,0.8,'FR4 εr 4.5',ha='right',va='center',fontsize=8.5,color='#666666')
    for sp in ax.spines.values(): sp.set_color('#cccccc')
    ax.tick_params(colors='#666666',labelsize=8); ax.set_xlabel('y [mm]',fontsize=8.5,color='#666666')
axs[0].set_ylabel('z [mm]',fontsize=8.5,color='#666666')
cb=fig.colorbar(tc,ax=axs,fraction=0.015,pad=0.01); cb.set_label('|E| (iz 1 V, log)',fontsize=8.5,color='#666666'); cb.ax.tick_params(labelsize=7,colors='#666666')
fig.suptitle('Aynı 0.2 mm iz, aynı 1.6 mm kart: yandaki GND dökümü empedansı 145 Ω’dan 88 Ω’a çekiyor',x=0.06,ha='left',fontsize=14,color='#191919',y=1.0)
fig.text(0.06,-0.02,'2B quasi-statik FEM (scikit-fem, açık kaynak). Döküm boşluğu 0.2 mm, döküm alt GND’ye bağlı varsayıldı. Turuncu: iz, siyah: GND. Gri çizgiler: eş potansiyel.',fontsize=8.5,color='#666666')
fig.savefig('kesit_empedans.png',bbox_inches='tight',facecolor='white')
print(res)
