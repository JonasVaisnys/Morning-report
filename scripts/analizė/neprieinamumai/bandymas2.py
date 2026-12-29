import sys, time, datetime as dt; sys.path.insert(0,"/home/claude/darbas/npr")
import pandas as pd, numpy as np, modelis as M
df=pd.read_pickle("rinkinys_su.pkl")
F0,M0=list(M.FEATS),list(M.MONO)
days=sorted(df["date"].unique())
dm=df.groupby("date")[["u_lt","u_lv","u_ee","u_balt"]].mean()
def shifted(k):
    # tos pačios eilutės, pastumtos k dienų ratu: išlaiko trukmę ir laiptus, bet nebesutampa su tikrosiomis dienomis
    idx=np.roll(np.arange(len(days)),k); m={days[i]:dm.iloc[idx[i]] for i in range(len(days))}
    out=pd.DataFrame([m[d] for d in df["date"]],index=df.index); return out
variants={"0 esamas":([],[]),"tik u_lt":(["u_lt"],[1]),"tik u_lv":(["u_lv"],[1]),"tik u_ee":(["u_ee"],[1]),"u_lt+u_ee":(["u_lt","u_ee"],[1,1]),"u_lv+u_ee":(["u_lv","u_ee"],[1,1]),
          "C LT, LV, EE atskirai":(["u_lt","u_lv","u_ee"],[1,1,1]),"C be krypties ribojimo":(["u_lt","u_lv","u_ee"],[0,0,0])}
for k in (90,180,270,365,450):
    s=shifted(k)
    for c in ("u_lt","u_lv","u_ee"): df[f"{c}_p{k}"]=s[c].to_numpy()
    variants[f"placebas: pastumta {k} d."]=([f"u_lt_p{k}",f"u_lv_p{k}",f"u_ee_p{k}"],[1,1,1])
tr=(dt.date(2026,11,1),dt.date(2026,12,28)); au=(dt.date(2026,9,1),dt.date(2026,12,28)); res=[]; preds={}
for name,(f,m) in variants.items():
    feats,mono=F0+f,M0+m
    cv=M.cv_months(df,feats,mono); ro=M.rolling(df,feats,mono,au[0],au[1]); preds[name]=(cv,ro)
    a=M.daily_metrics(df,cv); b=M.daily_metrics(df,ro,(df["date"]>=au[0])&(df["date"]<=au[1])); c=M.daily_metrics(df,ro,(df["date"]>=tr[0])&(df["date"]<=tr[1]))
    e=M.daily_metrics(df,ro,(df["date"]>=dt.date(2026,12,1))&(df["date"]<=dt.date(2026,12,6))); s=M.daily_metrics(df,ro,(df["date"]>=dt.date(2026,9,1))&(df["date"]<=dt.date(2026,10,21)))
    res.append([name,a["MAE"],a["R2"],b["MAE"],s["MAE"],c["MAE"],c["poslinkis"],e["MAE"]]); print(name, flush=True)
R=pd.DataFrame(res,columns=["variantas","kryžm. MAE","R2","slenk. 09–12","slenk. 09-01–10-21","slenk. 11-01–12-28","posl.","gruodžio 1–6"]).set_index("variantas")
pd.set_option("display.width",220); print(R.round(2).to_string()); R.to_pickle("rezultatai2.pkl"); pd.to_pickle(preds,"prognozes2.pkl"); df.to_pickle("rinkinys_su2.pkl")
