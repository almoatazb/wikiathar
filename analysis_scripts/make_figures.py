import pandas as pd, numpy as np, json, matplotlib
import os
from pathlib import Path
# The dataset record is expected next to this software folder (WIKIATHAR_dataset);
# set the environment variable WIKIATHAR_DATA to use another location.
DATA = Path(os.environ.get("WIKIATHAR_DATA") or Path(__file__).resolve().parent.parent.parent / "WIKIATHAR_dataset")
OFF  = DATA / "official_output" / "out_jwl_outward"
MED  = DATA / "source_relation_analysis" / "mediation_by_recipient.csv"
VAL  = DATA / "validation_120"
RES  = DATA / "results"          # created on first run
RES.mkdir(parents=True, exist_ok=True)
(RES / "figures").mkdir(parents=True, exist_ok=True)
matplotlib.use("Agg")
import matplotlib.pyplot as plt
B=str(OFF)+"/"
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,"axes.edgecolor":"#444","axes.linewidth":.8})
L=pd.read_csv(B+"paper/languages_all.csv",encoding="utf-8-sig")
L=L[L.is_arabic_variety.astype(str)=="False"]
A=L[L.tier=="A"].copy()
# Fig1
print(len(A), A.family.value_counts().to_dict())
top=["Indo-European","Turkic","Afroasiatic","Niger-Congo","Austronesian"]
pal={"Indo-European":"#0072B2","Turkic":"#D55E00","Afroasiatic":"#009E73","Niger-Congo":"#CC79A7","Austronesian":"#E69F00","Other":"#7f7f7f"}
mk={"Indo-European":"o","Turkic":"s","Afroasiatic":"^","Niger-Congo":"D","Austronesian":"v","Other":"P"}
A["fg"]=A.family.where(A.family.isin(top),"Other")
fig,ax=plt.subplots(figsize=(6.4,6.2),dpi=300)
n=len(A);ax.plot([.5,n+.5],[.5,n+.5],color="#999",lw=.8,ls="--",zorder=1)
for g,d in A.groupby("fg"):
    ax.scatter(d.volume_rank_tierA,d.density_rank_tierA,s=34,c=pal[g],marker=mk[g],edgecolor="white",linewidth=.6,label=f"{g} ({len(d)})",zorder=3)
A["dv"]=A.density_rank_tierA-A.volume_rank_tierA
lab=pd.concat([A.nsmallest(5,"dv"),A.nlargest(5,"dv"),A[A.volume_rank_tierA<=2]]).drop_duplicates("language")
for _,r in lab.iterrows():
    ax.annotate(r.language,(r.volume_rank_tierA,r.density_rank_tierA),xytext=((4,-11) if r.language=="Swahili" else (4,3)),textcoords="offset points",fontsize=7,color="#222")
ax.set_xlim(0.5,n+.5);ax.set_ylim(n+.5,0.5)
ax.set_xlabel("Volume rank among Tier A languages (1 = most pages)");ax.set_ylabel("Density rank among Tier A languages (1 = highest BD)")
ax.legend(frameon=False,fontsize=7.5,title="Family (n)",title_fontsize=8,loc="lower left")
fig.tight_layout();fig.savefig(str(RES/"figures")+"/Figure2_rank_scatter.png");plt.close()
print(A.dv.min(),A.dv.max(),A.divergence_tierA.min(),A.divergence_tierA.max())
# Fig2 Lorenz
x=np.sort(L[L.pages>0].pages.values.astype(float));c=np.insert(np.cumsum(x),0,0)/x.sum();p=np.linspace(0,1,len(c))
g=1-2*np.trapezoid(c,p)
D=json.load(open(B+"analysis/distribution.json"))["excluding_arabic_varieties"]
print(len(x),g,D["gini"],D["hhi"],[k for k in D if "ent" in k])
fig,ax=plt.subplots(figsize=(5.2,5.2),dpi=300)
ax.plot([0,1],[0,1],color="#999",lw=.8,ls="--",label="Equality")
ax.plot(p,c,color="#0072B2",lw=2,label="Lorenz curve");ax.fill_between(p,c,p,color="#0072B2",alpha=.12)
ax.set_xlim(0,1);ax.set_ylim(0,1);ax.set_aspect("equal")
ax.set_xlabel("Cumulative share of recipient languages (ascending by pages)");ax.set_ylabel("Cumulative share of Arabic-origin pages")
ent=[v for k,v in D.items() if "entropy" in k]
txt=f"Gini = {D['gini']:.3f}\nHHI = {D['hhi']:.3f}\nNormalised H = {[v for k,v in D.items() if 'norm' in k and 'ent' in k][0]:.3f}" if any('norm' in k and 'ent' in k for k in D) else f"Gini = {D['gini']:.3f}\nHHI = {D['hhi']:.3f}"
ax.text(.05,.88,txt+f"\nn = {len(x)} recipients",fontsize=8,va="top")
ax.legend(frameon=False,loc="lower right",fontsize=8)
fig.tight_layout();fig.savefig(str(RES/"figures")+"/Figure1_lorenz.png");plt.close()
# Fig3
F=pd.read_csv(B+"paper/table4_family_tier_A.csv",encoding="utf-8-sig").query("languages_included>0").sort_values("mean_bd")
fig,ax=plt.subplots(figsize=(6.8,3.6+.28*len(F)),dpi=300)
for i,(_,r) in enumerate(F.iterrows()):
    ok=pd.notna(r.mean_bd_ci_low)
    ax.scatter(r.mean_bd,i,s=40,color="#D55E00" if ok else "white",edgecolor="#D55E00",zorder=3)
    if ok: ax.plot([r.mean_bd_ci_low,r.mean_bd_ci_high],[i,i],color="#D55E00",lw=1.6,zorder=2)
ax.set_yticks(range(len(F)));ax.set_yticklabels([f"{g}  (n = {int(k)})" for g,k in zip(F.group,F.languages_included)])
ax.set_xlabel("Mean borrowing density (BD) across included Tier A languages");ax.set_xlim(left=0);
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([],[],marker="o",color="#D55E00",lw=1.6,label="Mean with 95% bootstrap CI (n ≥ 5)"),Line2D([],[],marker="o",mfc="white",mec="#D55E00",color="none",label="Descriptive only (n < 5)")],frameon=False,fontsize=8,loc="lower right")
ax.grid(axis="x",color="#e5e5e5",lw=.6)
fig.tight_layout();fig.savefig(str(RES/"figures")+"/Figure3_family_means.png");plt.close();print(F[["group","languages_included","mean_bd"]])
# Fig4
import collections
_rec=collections.defaultdict(set)
for _l in open(B+"data/borrowed_from_arabic_dialects.jsonl",encoding="utf-8"):
    _d=json.loads(_l); _rec[_d["extracted_dialect"]].add(_d["extracted_language"])
Dd=pd.read_csv(B+"paper/table5_dialects.csv",encoding="utf-8-sig")
Dd["recipient_languages"]=Dd.dialect.map(lambda k:len([x for x in _rec[k] if "Arabic" not in x]))
Dd=Dd.sort_values("pages")
fig,(a1,a2)=plt.subplots(1,2,figsize=(7.4,5.2),dpi=300,sharey=True,gridspec_kw={"width_ratios":[1.5,1]})
a1.barh(Dd.dialect,Dd.pages,color="#0072B2",height=.7);a1.set_xscale("log");a1.set_xlabel("Recipient–page records (log scale)")
for y,(v) in enumerate(Dd.pages): a1.text(v*1.08,y,f"{v:,}",va="center",fontsize=7)
a1.set_xlim(right=Dd.pages.max()*3)
a2.barh(Dd.dialect,Dd.recipient_languages,color="#E69F00",height=.7);a2.set_xlabel("Recipient languages\n(Arabic varieties excluded)")
for y,v in enumerate(Dd.recipient_languages): a2.text(v+.3,y,str(v),va="center",fontsize=7)
fig.tight_layout();fig.savefig(str(RES/"figures")+"/Figure4_dialects.png");plt.close();print(Dd.pages.sum(),Dd.pages.max()/Dd.pages.min())
