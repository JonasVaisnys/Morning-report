import sys, datetime as dt; sys.path.insert(0,"/home/claude/darbas/npr")
import pandas as pd, numpy as np, modelis as M
df=pd.read_pickle("rinkinys_su.pkl"); V=pd.read_pickle("poz_vint.pkl")
F0,M0=list(M.FEATS),list(M.MONO); FE,ME=F0+["u_ee"],M0+[1]
pd.set_option("display.width",230)
# 1) liekanų regresija: esamo modelio kryžminės patikros paros liekana prieš rodiklius
P=pd.read_pickle("prognozes2.pkl"); cv0=P["0 esamas"][0]
g=pd.DataFrame({"lik":df["p"]-cv0,"date":df["date"]}).groupby("date").lik.mean()
D=df.groupby("date")[["u_ee","u_lt","u_lv","u_balt","hae_lt","u_pl","u_fi","u_se4","u_fi_brand","p"]].mean()
def slope(x,y):
    x,y=np.asarray(x,float),np.asarray(y,float); ok=~np.isnan(x)&~np.isnan(y); x,y=x[ok],y[ok]
    b=np.cov(x,y)[0,1]/np.var(x,ddof=1); r=np.corrcoef(x,y)[0,1]
    # blokinis (savaitinis) savirankos intervalas
    n=len(x); k=7; nb=n//k; rng=np.random.default_rng(0); bs=[]
    for _ in range(600):
        idx=np.concatenate([np.arange(s*k,s*k+k) for s in rng.integers(0,nb,nb)])
        xx,yy=x[idx],y[idx]
        if np.var(xx)>0: bs.append(np.cov(xx,yy)[0,1]/np.var(xx,ddof=1))
    return b*100,r,np.percentile(bs,2.5)*100,np.percentile(bs,97.5)*100
print("Esamo modelio paros liekana (faktas − modelis) prieš neprieinamą galią: €/MWh šimtui MW [95 % intervalas], koreliacija")
for c in ("u_ee","u_lt","u_lv","u_balt","hae_lt","u_pl","u_fi","u_se4","u_fi_brand"):
    b,r,lo,hi=slope(D[c],g.reindex(D.index)); w=[d for d in D.index if d.month in (10,11,12,1,2,3)]
    bw,rw,low,hiw=slope(D.loc[w,c],g.reindex(w))
    print(f"  {c:11s} visos dienos {b:6.2f} [{lo:6.2f}; {hi:6.2f}] r={r:5.2f} | spalis–kovas {bw:6.2f} [{low:6.2f}; {hiw:6.2f}] r={rw:5.2f} | vid. {D[c].mean():6.0f} MW, st. nuokr. {D[c].std():5.0f}")
# 2) u_ee poveikio kryptis be ribojimo ir dydis
mu=M.fit(df,F0+["u_ee"],M0+[0]); mm=M.fit(df,FE,ME)
base=df[df["date"]>=dt.date(2026,1,1)]
for nm,m in (("be krypties ribojimo",mu),("su ribojimu (daugiau neprieinama – ne pigiau)",mm)):
    out=[]
    for v in (0,150,300,450,600):
        x=base[FE].copy(); x["u_ee"]=v; out.append(float((m.predict(x)*base["srmc"]).mean()))
    print(f"\nu_ee dalinė priklausomybė ({nm}), vid. modelio kaina 2026 m., kai Estijoje neprieinama 0/150/300/450/600 MW:", [round(o,1) for o in out])
print("u_ee pasiskirstymas 2025–2026 (paros): ", D["u_ee"].describe().round(0).to_dict())
# 3) gruodžio 1–6 d.: esamas ir naujas modelis, mokyti iš duomenų iki lapkričio 30 d.
tr=df[df["date"]<dt.date(2026,12,1)]; te=df[(df["date"]>=dt.date(2026,11,28))&(df["date"]<=dt.date(2026,12,8))].copy()
m0=M.fit(tr,F0,M0); m1=M.fit(tr,FE,ME)
te["f0"]=m0.predict(te[F0])*te["srmc"]; te["f1"]=m1.predict(te[FE])*te["srmc"]
x=te[FE].copy(); x["u_ee"]=df.loc[df["date"]<dt.date(2026,12,1),"u_ee"].median(); te["f1_norm"]=m1.predict(x)*te["srmc"]
te["u_ee_tikslus"]=V["u_ee"].reindex(te.index); x=te[FE].copy(); x["u_ee"]=te["u_ee_tikslus"].fillna(te["u_ee"]); te["f1_tikslus"]=m1.predict(x)*te["srmc"]
T=te.groupby("date").agg(kaina=("p","mean"),esamas=("f0","mean"),su_EE=("f1","mean"),su_EE_tikslus=("f1_tikslus","mean"),EE_MW=("u_ee","mean"),EE_MW_tikslus=("u_ee_tikslus","mean"),EE_indėlis=("f1","mean"))
T["EE_indėlis"]=te.groupby("date").apply(lambda q:(q.f1-q.f1_norm).mean()); T["kita_esamas"]=T.kaina-T.esamas; T["kita_su_EE"]=T.kaina-T.su_EE
print("\nGruodžio pradžia (modeliai mokyti iki 11-30; u_ee mediana iki tol:", round(float(df.loc[df["date"]<dt.date(2026,12,1),"u_ee"].median())), "MW)\n", T.round(1).to_string())
# 4) kitų veiksnių dalys: po vieną grupę keičiant į mokymo medianą, gruodžio 1–6 d. vidurkis
w=te[(te["date"]>=dt.date(2026,12,1))&(te["date"]<=dt.date(2026,12,6))]
med=tr.median(numeric_only=True)
groups={"likutinė apkrova (vartojimas, vėjas, saulė)":["rl"],"kaimynų kainos":["r_se4","r_pl","r_fi"],"pralaidumai ir jungčių apkrova":["cap_def"]+M.RS.CONG,"Estijos neprieinamumai":["u_ee"]}
rows=[]
for nm,cols in groups.items():
    r=[nm]
    for m,F in ((m0,F0),(m1,FE)):
        if any(c not in F for c in cols): r.append(np.nan); continue
        x=w[F].copy()
        for c in cols: x[c]=med[c]
        r.append(float(((m.predict(w[F])-m.predict(x))*w["srmc"]).mean()))
    rows.append(r)
print("\nGruodžio 1–6 d. vid. indėlis, €/MWh (veiksnys vietoje įprastos reikšmės):\n", pd.DataFrame(rows,columns=["veiksnys","esamas modelis","su Estijos rodikliu"]).round(1).to_string(index=False))
print("vid. kaina", round(w.p.mean(),1), "| esamas", round(w.f0.mean(),1), "| su EE", round(w.f1.mean(),1))
