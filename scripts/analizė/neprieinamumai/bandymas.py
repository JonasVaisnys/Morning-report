import sys, time, datetime as dt; sys.path.insert(0,"/home/claude/darbas/npr")
import pandas as pd, numpy as np, modelis as M
df=pd.read_pickle("rinkinys.pkl")
A=pd.read_pickle("poz_approx.pkl"); X=pd.read_pickle("poz_expost.pkl"); V=pd.read_pickle("poz_vint.pkl")
cols=["u_balt","u_balt_plan","u_balt_avar","u_lt","u_lv","u_ee","hae_lt","u_pl","u_fi","u_se4","u_fi_brand"]
for c in cols:
    df[c]=A[c].reindex(df.index); df[c+"_x"]=X[c].reindex(df.index)
print("požymių trūksta eilučių:", int(df["u_balt"].isna().sum()), "iš", len(df))
df=df.dropna(subset=["u_balt"]).copy()
# sezono lygis: tos pačios kalendorinės dienos ±15 d. ankstesniais metais (2022–pernai), galutinės žinios, paros vidurkiai
Xd=X.copy(); Xd.index=Xd.index.tz_convert("Europe/Vilnius"); Xd=Xd.resample("D").mean(); Xd.index=Xd.index.date
def norm(col, d):
    v=[]
    for y in range(2022, d.year):
        try: c=d.replace(year=y)
        except ValueError: c=d.replace(year=y, day=28)
        w=Xd.loc[c-dt.timedelta(days=15):c+dt.timedelta(days=15), col]
        v.append(w.to_numpy())
    v=np.concatenate(v) if v else np.array([np.nan])
    return float(np.nanmedian(v))
days=sorted(df["date"].unique())
for c in ("u_balt","u_pl","u_fi","u_se4","hae_lt"):
    nm={d:norm(c,d) for d in days}; df[c+"_norma"]=df["date"].map(nm); df[c+"_nuokr"]=df[c]-df[c+"_norma"]
rng=np.random.default_rng(1); perm=dict(zip(days, rng.permutation(days)))
dm=df.groupby("date")["u_balt"].mean(); df["placebas"]=df["date"].map(lambda d: dm[perm[d]])
df.to_pickle("rinkinys_su.pkl")
F0,M0=list(M.FEATS),list(M.MONO)
variants={
 "0 esamas modelis":([],[]),
 "A +Baltijos šiluminės (LT+LV+EE)":(["u_balt"],[1]),
 "A0 tas pats be krypties ribojimo":(["u_balt"],[0]),
 "B +Baltijos šiluminės +Kruonio HAE":(["u_balt","hae_lt"],[1,1]),
 "C +LT, LV, EE atskirai":(["u_lt","u_lv","u_ee"],[1,1,1]),
 "D +Baltijos nuokrypis nuo sezono lygio":(["u_balt_nuokr"],[1]),
 "E +planiniai ir avariniai atskirai":(["u_balt_plan","u_balt_avar"],[1,1]),
 "F +PL, FI, SE4 (dubliuoja kaimynų kainas)":(["u_pl","u_fi","u_se4"],[1,1,1]),
 "G +visos zonos":(["u_balt","u_pl","u_fi","u_se4"],[1,1,1,1]),
 "H +Baltijos, galutinės žinios (žvilgsnis atgal)":(["u_balt_x"],[1]),
 "P placebas (sumaišytos dienos)":(["placebas"],[1]),
}
res=[]; preds={}
tr=(dt.date(2026,11,1),dt.date(2026,12,28)); au=(dt.date(2026,9,1),dt.date(2026,12,28))
for name,(f,m) in variants.items():
    t=time.time()
    feats,mono=F0+f,M0+m
    cv=M.cv_months(df,feats,mono); ro=M.rolling(df,feats,mono,au[0],au[1])
    preds[name]=(cv,ro)
    a=M.daily_metrics(df,cv); b=M.daily_metrics(df,ro,(df["date"]>=au[0])&(df["date"]<=au[1]))
    c=M.daily_metrics(df,ro,(df["date"]>=tr[0])&(df["date"]<=tr[1])); e=M.daily_metrics(df,ro,(df["date"]>=dt.date(2026,12,1))&(df["date"]<=dt.date(2026,12,6)))
    w=M.daily_metrics(df,cv,df["date"].map(lambda d:d.month in (11,12,1,2)))
    res.append([name,a["MAE"],a["R2"],a["poslinkis"],w["MAE"],b["MAE"],c["MAE"],c["poslinkis"],e["MAE"],e["poslinkis"]])
    print(f"{name}: {time.time()-t:.0f}s", flush=True)
R=pd.DataFrame(res,columns=["variantas","kryžm. MAE","kryžm. R2","kryžm. posl.","kryžm. žiema MAE","slenk. 09–12 MAE","slenk. 11-01–12-28 MAE","posl.","gruodžio 1–6 MAE","posl. 1–6"]).set_index("variantas")
pd.set_option("display.width",260); pd.set_option("display.max_columns",30)
print(R.round(2).to_string()); R.to_pickle("rezultatai.pkl"); pd.to_pickle(preds,"prognozes.pkl")
