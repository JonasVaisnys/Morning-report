"""Savaitės suvestinė „kodėl iki šaknų“ – skaičiai skyriaus juodraščiui."""
import sys
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from load import load
from split import attribute
from nordic import prices, daily, near
import os

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
root = sys.argv[1]
mon = pd.Timestamp(sys.argv[2])                 # savaitės pirmadienis
sun = mon + pd.Timedelta(days=6)
TZ = "Europe/Vilnius"


def local_slice(idx_utc, a, b):
    loc = idx_utc.tz_localize("UTC").tz_convert(TZ).tz_localize(None)
    return (loc >= a) & (loc < b + pd.Timedelta(days=1))


# 1) LT kainos kilmė (kaip pirmame skaičiavime)
df = load(root)
out, fl = attribute(df, tol=0.02, se4="flow", nb_thr=0.95)
m = local_slice(df.index, mon, sun)
mp = local_slice(df.index, mon - pd.Timedelta(days=7), sun - pd.Timedelta(days=7))
print(f"Savaitė {mon.date()} – {sun.date()} (Vilniaus laiku), valandų {m.sum()}")
print("LT kainos kilmė, % val.:", (out[m].mean() * 100).round(0).to_dict())
print("  ankstesnė savaitė:", (out[mp].mean() * 100).round(0).to_dict())

# 2) Kainos
p = prices(root)
mm = local_slice(p.index, mon, sun); mmp = local_slice(p.index, mon - pd.Timedelta(days=7), sun - pd.Timedelta(days=7))
cols = ["LT", "LV", "EE", "FI", "SE4", "SE3", "SE2", "NO1", "NO2", "NO4", "DK2", "DE", "PL"]
t = pd.DataFrame({"savaitė": p.loc[mm, cols].mean(), "ankstesnė": p.loc[mmp, cols].mean()})
t["pokytis"] = t["savaitė"] - t["ankstesnė"]
print(t.round(0).T.to_string())
x = p.loc[mm]
print("SE4 sutampa (±2 %): DK2", round(near(x.SE4, x.DK2).mean() * 100), "DE", round(near(x.SE4, x.DE).mean() * 100),
      "SE3", round(near(x.SE4, x.SE3).mean() * 100), "PL", round(near(x.SE4, x.PL).mean() * 100),
      "LT", round(near(x.SE4, x.LT).mean() * 100), "| (±5 %): DK2", round(near(x.SE4, x.DK2, 0.05).mean() * 100),
      "DE", round(near(x.SE4, x.DE, 0.05).mean() * 100), "SE3", round(near(x.SE4, x.SE3, 0.05).mean() * 100))
print("SE3 sutampa (±2 %): SE2", round(near(x.SE3, x.SE2).mean() * 100), "NO1", round(near(x.SE3, x.NO1).mean() * 100),
      "FI", round(near(x.SE3, x.FI).mean() * 100), "| NO2 ~ DE (±5 %):", round(near(x.NO2, x.DE, 0.05).mean() * 100))

# 3) Šaknys: būsena ir norma (to paties metų laiko ±15 d., 2022–2025)
r = pd.read_pickle("/home/claude/work/roots.pkl")
w = r.loc[mon:sun]
wp = r.loc[mon - pd.Timedelta(days=7):sun - pd.Timedelta(days=7)]
doy = mon.dayofyear + 3
hist = r[(r.index < "2026-01-01")]
dd = np.abs(((hist.index.dayofyear - doy + 183) % 366) - 183)
season = hist[dd <= 15]
rows = []
for c, name, unit, k in [("ttf_eur_mwh", "Dujos TTF", "€/MWh", 1), ("eua_eur_t", "CO2 EUA", "€/t", 1), ("srmc", "Dujinės el. savikaina", "€/MWh", 1),
                         ("de_rl", "Vokietijos likutinė apkrova", "GW", 1e-3), ("de_res", "Vokietijos vėjas ir saulė", "GW", 1e-3),
                         ("nuc_SE", "Švedijos branduolinės", "GW", 1e-3), ("nuc_FI", "Suomijos branduolinės", "GW", 1e-3),
                         ("wind_n", "Skandinavijos vėjas", "GW", 1e-3), ("load_n", "Skandinavijos vartojimas", "GW", 1e-3),
                         ("hydro_n", "Skandinavijos hidro gamyba", "GW", 1e-3),
                         ("lt_rl", "LT likutinė apkrova", "MW", 1), ("lt_wind", "LT vėjas (prognozė)", "MW", 1), ("lt_load", "LT vartojimas (prognozė)", "MW", 1)]:
    s = season[c].dropna() * k
    rows.append((name, unit, w[c].mean() * k, wp[c].mean() * k, s.median(), s.quantile(.1), s.quantile(.9), (s < w[c].mean() * k).mean() * 100, w[c].notna().sum()))
print(pd.DataFrame(rows, columns=["veiksnys", "vnt", "savaitė", "ankstesnė", "sezono mediana 2022–25", "P10", "P90", "procentilis", "dienų"]).round(1).to_string(index=False))
rez = pd.read_csv(f"{root}/data/istorija/šiaurė/rezervuarai.csv", parse_dates=["data"]).set_index("data")
print("Rezervuarai (paskutinė savaitė iki", w.index.max().date(), "):")
for c, name in [("pN", "Pietų Norvegija (NO1+NO2+NO5)"), ("sN", "Šiaurės Norvegija (NO3+NO4)"), ("SE", "Švedija"), ("FI", "Suomija")]:
    a = w.iloc[-1]
    print(f"  {name}: {a[f'rezTWh_{c}']:.1f} TWh = {a[f'rezproc_{c}']:.0f} % (mediana {a[f'rezmed_{c}']:.0f} %), nuokrypis {a[f'rez_{c}']:+.1f} TWh")
print("  paskutinis rezervuarų įrašas:", rez.index.max().date())
# rekordai: ar Pietų Norvegija žemiau visų ankstesnių tos savaitės reikšmių
rr = rez.copy(); rr["pN"] = rr[["rez_NO1", "rez_NO2", "rez_NO5"]].sum(axis=1, min_count=3)
wk = rr.index.isocalendar().week.astype(int)
last = rr["pN"].dropna().index.max()
same = rr["pN"][(wk == wk.loc[last]) & (rr.index < last)]
print("  Pietų Norvegija", last.date(), round(rr.loc[last, "pN"] / 1000, 1), "TWh; tos savaitės ankstesnių metų min", round(same.min() / 1000, 1), "max", round(same.max() / 1000, 1),
      "metai su min:", same.idxmin().year)

# 4) Srautai (jei jau surinkti)
fp = f"{root}/data/istorija/šiaurė/srautai.csv.gz"
if os.path.exists(fp):
    f = pd.read_csv(fp, parse_dates=["data"]).set_index("data")
    fw = f.loc[mon:sun].mean(); n = f.loc[mon:sun].notna().sum()
    def net(a, b):
        return fw.get(f"srautas_{a}_{b}", np.nan) - fw.get(f"srautas_{b}_{a}", np.nan)
    print("Grynieji srautai, MW (+ iš pirmos zonos į antrą), dienų su duomenimis:", int(n.max()))
    for a, b, name in [("NO2", "DE", "NordLink"), ("NO2", "NL", "NorNed"), ("NO2", "GB", "NSL"), ("NO2", "DK1", "Skagerrak"),
                       ("SE4", "DE", "Baltic Cable"), ("SE4", "PL", "SwePol"), ("SE4", "LT", "NordBalt"), ("SE4", "DK2", "Øresund"),
                       ("SE3", "DK1", "Konti-Skan"), ("DK1", "DE", "DK1–DE"), ("DK2", "DE", "Kontek"), ("DK1", "GB", "Viking"), ("DK1", "NL", "COBRA"),
                       ("FI", "EE", "EstLink"), ("SE3", "FI", "Fenno-Skan"), ("SE1", "FI", "SE1–FI"),
                       ("SE1", "SE2", "SE1→SE2"), ("SE2", "SE3", "SE2→SE3"), ("SE3", "SE4", "SE3→SE4"), ("NO1", "SE3", "NO1→SE3"),
                       ("NO3", "SE2", "NO3–SE2"), ("NO4", "SE2", "NO4–SE2"), ("NO4", "SE1", "NO4–SE1")]:
        print(f"  {name:14s} {a}→{b}: {net(a, b):+8.0f}")
    hist_f = f[f.index < mon - pd.Timedelta(days=7)]
    print("  didžiausi paros vidurkiai istorijoje (talpos orientyras): NordLink", round(hist_f[["srautas_NO2_DE", "srautas_DE_NO2"]].max().max()),
          "NSL", round(hist_f[["srautas_NO2_GB", "srautas_GB_NO2"]].max().max()), "SE2→SE3", round(hist_f["srautas_SE2_SE3"].max()),
          "SE3→SE4", round(hist_f["srautas_SE3_SE4"].max()))
else:
    print("Srautų dar nėra")

# 5) Modelio indėliai savaitei (apytiksliai)
res = pd.read_pickle("/home/claude/work/model_res.pkl")
for tg in ("p_SE4", "p_LT"):
    phi, base, y, pred = res[tg]
    a = phi.loc[mon:sun]
    print(f"{tg}: faktas {y.loc[mon:sun].mean():.0f}, vid. sąlygų lygis {base.loc[mon:sun].mean():.0f}, indėliai:",
          a.mean().round(0).to_dict(), "| suma", round(a.sum(axis=1).mean() + base.loc[mon:sun].mean()))
