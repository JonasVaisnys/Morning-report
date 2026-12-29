import sys, datetime as dt; sys.path.insert(0,"/home/claude/darbas/npr")
import pandas as pd, numpy as np, modelis as M, rodiklis as R, pozymiai as Z
df=pd.read_pickle("rinkinys_su.pkl"); X=pd.read_pickle("poz_expost.pkl")
Xd=X.copy(); Xd.index=Xd.index.tz_convert("Europe/Vilnius"); Xd=Xd.resample("D").mean(); Xd.index=Xd.index.date
def norm(col,d):
    v=[]
    for y in range(2022,d.year):
        c=d.replace(year=y) if not (d.month==2 and d.day==29) else d.replace(year=y,day=28)
        v.append(Xd.loc[c-dt.timedelta(days=15):c+dt.timedelta(days=15),col].to_numpy())
    return float(np.nanmedian(np.concatenate(v))) if v else np.nan
days=sorted(df["date"].unique())
for c in ("u_ee","u_lt","u_lv"):
    nm={d:norm(c,d) for d in days}; df[c+"_norma"]=df["date"].map(nm); df[c+"_nuokr"]=df[c]-df[c+"_norma"]
F0,M0=list(M.FEATS),list(M.MONO); tr=(dt.date(2026,11,1),dt.date(2026,12,28)); au=(dt.date(2026,9,1),dt.date(2026,12,28)); res=[]
for name,(f,m) in {"u_ee nuokrypis nuo sezono lygio":(["u_ee_nuokr"],[1]),"PL, FI, SE4 nuokrypiai":(["u_pl_nuokr","u_fi_nuokr","u_se4_nuokr"],[1,1,1]),"LT, LV, EE nuokrypiai":(["u_lt_nuokr","u_lv_nuokr","u_ee_nuokr"],[1,1,1])}.items():
    cv=M.cv_months(df,F0+f,M0+m); ro=M.rolling(df,F0+f,M0+m,au[0],au[1])
    a=M.daily_metrics(df,cv); c=M.daily_metrics(df,ro,(df["date"]>=tr[0])&(df["date"]<=tr[1])); e=M.daily_metrics(df,ro,(df["date"]>=dt.date(2026,12,1))&(df["date"]<=dt.date(2026,12,6)))
    res.append([name,a["MAE"],a["R2"],c["MAE"],e["MAE"]])
print(pd.DataFrame(res,columns=["variantas","kryžm. MAE","R2","slenk. 11-01–12-28","gruodžio 1–6"]).round(2).to_string(index=False))
# dienų dalis, kai „kita“ > 10 ir > 20 €/MWh: esamas ir su u_ee
P=pd.read_pickle("prognozes2.pkl")
for nm in ("0 esamas","tik u_ee","C LT, LV, EE atskirai"):
    cv,ro=P[nm]; g=pd.DataFrame({"e":df["p"]-cv.reindex(df.index),"date":df["date"]}).groupby("date").e.mean().abs()
    r=pd.DataFrame({"e":df["p"]-ro.reindex(df.index),"date":df["date"]}).dropna().groupby("date").e.mean().abs(); r=r[[d for d in r.index if d>=tr[0] and d<=tr[1]]]
    print(f"{nm}: |kita| > 10: kryžminė {100*(g>10).mean():.0f} %, 11-01–12-28 {100*(r>10).mean():.0f} % | > 20: {100*(g>20).mean():.0f} %, {100*(r>20).mean():.0f} %")
# šiandienos pavyzdys: neprieinama gruodžio 30 d. pagal elektrinę (LT, LV, EE) ir sezono lygis
d=pd.read_pickle("visi.pkl"); T,Pp,_=R.hourly(R.pick_versions(d),"2026-12-29T23:00","2026-12-30T23:00")
for z in ("LT","LV","EE"):
    cols=[c for c in T.columns if c[0]==z and T[c].mean()>0]
    print(z, {f"{c[2]} ({c[3]})":round(float(T[c].mean())) for c in cols})
D30=dt.date(2026,12,30)
print("sezono lygis gruodžio 30 d. (2022–2025, ±15 d., mediana):", {c:round(norm(c,D30)) for c in ("u_lt","u_lv","u_ee","u_balt","hae_lt")})
print("šiltojo ir šaltojo sezono u_ee mediana:", Xd.loc[[i for i in Xd.index if i.year>=2022 and i.month in (11,12,1,2)],"u_ee"].median().round(0), Xd.loc[[i for i in Xd.index if i.year>=2022 and i.month in (5,6,7,8)],"u_ee"].median().round(0))
