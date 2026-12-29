import sys, time; sys.path.insert(0,"/home/claude/darbas/npr")
import pandas as pd, numpy as np, rodiklis as R, pozymiai as Z
d=pd.read_pickle("visi.pkl")
t=time.time(); Te,Pe,st=R.hourly(R.pick_versions(d),"2022-01-01","2027-01-12"); print("galutinės 2022–2026", Te.shape, st, f"{time.time()-t:.0f}s")
E_=Z.zone_series(Te,Pe); E_.to_pickle("poz_expost.pkl")
t=time.time(); Ta,Pa=Z.approx_known(d,"2025-01-01","2026-12-31"); A=Z.zone_series(Ta,Pa); A.to_pickle("poz_approx.pkl"); print("apytiksliai žinoma 2025–2026", Ta.shape, f"{time.time()-t:.0f}s")
Tv,Pv=pd.read_pickle("T_vint_trial.pkl"),pd.read_pickle("P_vint_trial.pkl"); V=Z.zone_series(Tv,Pv); V.to_pickle("poz_vint.pkl")
# apytikslio ir tikslaus pjūvio palyginimas bandomuoju laikotarpiu (paros vidurkiai)
def dl(x): 
    y=x.copy(); y.index=y.index.tz_convert("Europe/Berlin"); return y.resample("D").mean()
a,v,e=dl(A).loc["2026-11-01":"2026-12-28"],dl(V).loc["2026-11-01":"2026-12-28"],dl(E_).loc["2026-11-01":"2026-12-28"]
for c in ("u_balt","u_lt","u_ee","u_lv","hae_lt","u_pl","u_fi","u_se4","u_fi_brand"):
    print(f"{c:11s} tikslus vid. {v[c].mean():7.0f} | apytikslis − tikslus: vid. {(a[c]-v[c]).mean():7.1f}, vid. abs {(a[c]-v[c]).abs().mean():6.1f}, kor. {a[c].corr(v[c]):.3f} | galutinės − tikslus: vid. {(e[c]-v[c]).mean():7.1f}, vid. abs {(e[c]-v[c]).abs().mean():6.1f}, kor. {e[c].corr(v[c]):.3f}")
# metiniai vidurkiai (ataskaitų tankio pokytis)
y=E_.loc["2022-01-01":"2026-12-28"].groupby(lambda i:i.year)[["u_lt","u_lv","u_ee","u_balt","hae_lt","u_fi","u_fi_brand","u_se4","u_pl"]].mean().round(0)
print("\nMetiniai vidurkiai, MW (galutinės žinios):\n", y.to_string())
