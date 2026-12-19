"""Bendras duomenų įkėlimas: valandinės kainos ir jungtys (istorija + papildymai)."""
import sys
import pandas as pd
import numpy as np


def load(root):
    ist = f"{root}/data/istorija"
    k1 = pd.read_csv(f"{ist}/kainos.csv.gz", parse_dates=["utc"]).set_index("utc")
    k2 = pd.read_csv(f"{ist}/papildymai/kainos.csv", parse_dates=["utc"]).set_index("utc")
    k = k1.combine_first(k2)
    # ENTSO-E spragos LT/LV/EE/FI – pildomos Elering reikšmėmis
    for z in ["LT", "LV", "EE", "FI"]:
        k[z] = k[f"kaina_{z}"].where(k[f"kaina_{z}"].notna(), k[f"elering_{z}"])
    k["SE4"] = k["kaina_SE4"]
    k["PL"] = k["kaina_PL"]
    k["DE"] = k.get("kaina_DE")
    kainos = k[["LT", "LV", "EE", "FI", "SE4", "PL", "DE"]].copy()

    j1 = pd.read_csv(f"{ist}/jungtys.csv.gz", parse_dates=["utc"]).set_index("utc")
    j2 = pd.read_csv(f"{ist}/papildymai/jungtys.csv", parse_dates=["utc"]).set_index("utc")
    j = j1.combine_first(j2)

    # Litgrid kitos paros pralaidumai (15 min., Lietuvos laiku) -> UTC valandos vidurkis
    lg = pd.read_csv(f"{ist}/litgrid-pralaidumai.csv")
    t = pd.to_datetime(lg["laikas"])
    t = t.dt.tz_localize("Europe/Vilnius", ambiguous="NaT", nonexistent="NaT")
    lg = lg[t.notna().values].copy()
    lg.index = t[t.notna()].dt.tz_convert("UTC").dt.tz_localize(None)
    lg = lg.drop(columns=["laikas"]).apply(pd.to_numeric, errors="coerce")
    lgh = lg.resample("1h").mean()
    lgh_min = lg.resample("1h").min()
    ren = {"LT>LV": "LT_LV", "LV>LT": "LV_LT", "LT>PL": "LT_PL", "PL>LT": "PL_LT",
           "LT>SE4": "LT_SE4", "SE4>LT": "SE4_LT"}
    for a, b in ren.items():
        col = f"siulomas_{b}"
        if col not in j:
            j[col] = np.nan
        j[col] = j[col].where(j[col].notna(), lgh[a].reindex(j.index))
    df = kainos.join(j, how="left")
    df = df[df.index >= "2025-01-01"]
    return df


if __name__ == "__main__":
    df = load(sys.argv[1])
    print(df.shape, df.index.min(), df.index.max())
    print(df[["LT", "LV", "EE", "FI", "SE4", "PL"]].isna().sum())
    print(df[[c for c in df.columns if c.startswith("siulomas") or c.startswith("prekyba")]].isna().sum())
    m = df[["LT", "LV", "EE", "FI", "SE4", "PL"]].resample("MS").agg(["mean", "count"])
    pd.set_option("display.width", 250)
    print(m.round(1).to_string())
