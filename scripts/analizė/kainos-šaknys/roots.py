"""Paros duomenų rinkinys šaknų veiksniams ir kainoms (2022–2026)."""
import sys
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from nordic import prices, daily, reservoirs, cet_daily

NO_S, NO_N = ["NO1", "NO2", "NO5"], ["NO3", "NO4"]
NORD = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI"]


def lt_local(root):
    ist = f"{root}/data/istorija"
    a = pd.read_csv(f"{ist}/ilgoji.csv.gz", parse_dates=["utc"]).set_index("utc")
    b = pd.read_csv(f"{ist}/gamyba.csv.gz", parse_dates=["utc"]).set_index("utc")
    c = pd.read_csv(f"{ist}/apkrova.csv.gz", parse_dates=["utc"]).set_index("utc")
    b2 = pd.read_csv(f"{ist}/papildymai/gamyba.csv", parse_dates=["utc"]).set_index("utc")
    c2 = pd.read_csv(f"{ist}/papildymai/apkrova.csv", parse_dates=["utc"]).set_index("utc")
    cols = ["apkrova_progn_LT", "progn_LT_B16", "progn_LT_B19"]
    new = b.combine_first(b2).join(c.combine_first(c2), how="outer")
    x = pd.concat([a[cols][a.index < "2025-01-01"], new[cols][new.index >= "2025-01-01"]]).sort_index()
    x = x[~x.index.duplicated()]
    x["lt_rl"] = x.apkrova_progn_LT - x.progn_LT_B16.fillna(0) - x.progn_LT_B19
    d = x.resample("1D").mean()
    n = x.lt_rl.resample("1D").count()
    d.loc[n < 20] = np.nan
    return d.rename(columns={"apkrova_progn_LT": "lt_load", "progn_LT_B16": "lt_solar", "progn_LT_B19": "lt_wind"})


def gas(root):
    ist = f"{root}/data/istorija"
    g = pd.concat([pd.read_csv(f"{ist}/dienos-ilga.csv", parse_dates=["data"]).set_index("data"),
                   pd.read_csv(f"{ist}/dienos.csv", parse_dates=["data"]).set_index("data")])
    g = g[~g.index.duplicated(keep="last")].sort_index()
    g = g.resample("1D").last().ffill()
    g["srmc"] = g.ttf_eur_mwh / 0.55 + g.eua_eur_t * 0.202 / 0.55 + 3
    return g.shift(1)        # išvakarių reikšmės


def res_dev(root):
    """Rezervuarų nuokrypis nuo tos savaitės medianos (2015–2025), TWh; ir užpildymas % nuo didžiausio stebėto."""
    r = reservoirs(root)
    r["pN"] = r[["rez_NO1", "rez_NO2", "rez_NO5"]].sum(axis=1, min_count=3)      # Pietų Norvegija
    r["sN"] = r[["rez_NO3", "rez_NO4"]].sum(axis=1, min_count=2)                 # Šiaurės Norvegija
    r["SE"] = r["rez_SE"]
    r["FI"] = r["rez_FI"]
    wk = pd.Series(r.index.isocalendar().week.astype(int).clip(upper=52).values, index=r.index)
    out = {}
    for c in ["pN", "sN", "SE", "FI"]:
        hist = r[c][r.index < "2026-01-01"]
        med = hist.groupby(wk[hist.index]).median()
        out[f"rez_{c}"] = (r[c] - med.reindex(wk.values).values) / 1000.0
        out[f"rezproc_{c}"] = r[c] / r[c].max() * 100
        out[f"rezmed_{c}"] = pd.Series(med.reindex(wk.values).values, index=r.index) / r[c].max() * 100
        out[f"rezTWh_{c}"] = r[c] / 1000.0
    w = pd.DataFrame(out)
    return w.resample("1D").ffill().ffill(limit=20)


def build(root):
    p = prices(root)
    dp = cet_daily(p)
    dp.columns = [f"p_{c}" for c in dp.columns]
    par = daily(root)
    f = pd.DataFrame(index=par.index)
    f["nuc_SE"] = par["gamyba_SE3_B14"]
    f["nuc_FI"] = par["gamyba_FI_B14"]
    f["nuc"] = f.nuc_SE + f.nuc_FI
    f["wind_n"] = sum(par.get(f"gamyba_{z}_B19", 0) for z in NORD)
    f["wind_north"] = sum(par.get(f"gamyba_{z}_B19", 0) for z in ["SE1", "SE2", "NO3", "NO4", "FI"])
    f["wind_south"] = sum(par.get(f"gamyba_{z}_B19", 0) for z in ["SE3", "SE4", "NO1", "NO2"])
    f["load_n"] = sum(par[f"apkrova_{z}"] for z in NORD)
    f["hydro_n"] = sum(par.get(f"gamyba_{z}_{t}", 0) for z in NORD for t in ("B11", "B12") if f"gamyba_{z}_{t}" in par)
    f["hydro_NOs"] = sum(par[f"gamyba_{z}_{t}"] for z in NO_S for t in ("B11", "B12"))
    f["de_res"] = par["gamyba_DE_B16"] + par["gamyba_DE_B18"] + par["gamyba_DE_B19"]
    f["de_load"] = par["apkrova_DE"]
    f["de_rl"] = f.de_load - f.de_res
    rd = res_dev(root)
    df = dp.join(f, how="left").join(rd, how="left").join(gas(root)[["ttf_eur_mwh", "eua_eur_t", "srmc"]], how="left")
    df[rd.columns] = df[rd.columns].ffill(limit=14)        # savaitinė reikšmė galioja iki kito paskelbimo
    df = df.join(lt_local(root), how="left")
    df["wknd"] = (df.index.dayofweek >= 5).astype(int)
    df["doy"] = df.index.dayofyear
    df = df[df.index >= "2022-01-01"]
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
    df = build(sys.argv[1])
    print(df.shape, df.index.min(), df.index.max())
    print(df.notna().sum().to_string())
    print(df.resample("YS").mean().round(1).T.to_string())
    print(df.loc["2026-09-01":].resample("MS").mean().round(1).T.to_string())
    df.to_pickle("/home/claude/work/roots.pkl")
