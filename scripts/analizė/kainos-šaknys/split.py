"""LT kainos „kilmės“ skaidymas pagal valandas: su kurios rinkos kaina LT kaina sutampa."""
import sys
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from load import load

pd.set_option("display.width", 250)
pd.set_option("display.max_rows", 300)


def near(a, b, tol, floor=0.5):
    return (a - b).abs() <= np.maximum(floor, tol * np.maximum(a.abs(), b.abs()))


def nb_load(d):
    exp_r = d.prekyba_LT_SE4 / d.siulomas_LT_SE4.where(d.siulomas_LT_SE4 > 0)
    imp_r = d.prekyba_SE4_LT / d.siulomas_SE4_LT.where(d.siulomas_SE4_LT > 0)
    return pd.Series(np.where(exp_r.fillna(0) >= imp_r.fillna(0), exp_r, -imp_r), index=d.index)


def attribute(d, tol=0.02, se4="price", nb_thr=0.95, scheme="hier"):
    eqLV = near(d.LT, d.LV, tol)
    eqPL = near(d.LT, d.PL, tol)
    if se4 == "price":
        eqSE = near(d.LT, d.SE4, tol)
    else:
        r = nb_load(d)
        cap0 = (d.siulomas_LT_SE4.fillna(0) <= 0) & (d.siulomas_SE4_LT.fillna(0) <= 0)
        eqSE = (r.abs() < nb_thr) & ~cap0
        eqSE = eqSE.where(r.notna(), near(d.LT, d.SE4, tol))
    eqEE = near(d.LV, d.EE, tol)
    eqFI = near(d.EE, d.FI, tol)
    out = pd.DataFrame(0.0, index=d.index, columns=["SE4", "PL", "FI_per_LV", "Baltija", "LT_viena"])
    if scheme == "hier":
        n_ext = eqSE.astype(int) + eqPL.astype(int)
        out.loc[eqSE, "SE4"] = 1 / n_ext[eqSE]
        out.loc[eqPL, "PL"] = 1 / n_ext[eqPL]
        rest = n_ext == 0
        fi = rest & eqLV & eqEE & eqFI
        out.loc[fi, "FI_per_LV"] = 1
        out.loc[rest & eqLV & ~fi, "Baltija"] = 1
        out.loc[rest & ~eqLV, "LT_viena"] = 1
    elif scheme == "lygiai":  # visos sutampančios kaimynės dalijasi po lygiai (SE4, PL, LV)
        n = eqSE.astype(int) + eqPL.astype(int) + eqLV.astype(int)
        out.loc[eqSE, "SE4"] = 1 / n[eqSE]
        out.loc[eqPL, "PL"] = 1 / n[eqPL]
        fi = eqLV & eqEE & eqFI
        out.loc[eqLV & fi, "FI_per_LV"] = 1 / n[eqLV & fi]
        out.loc[eqLV & ~fi, "Baltija"] = 1 / n[eqLV & ~fi]
        out.loc[n == 0, "LT_viena"] = 1
    flags = pd.DataFrame({"eqSE": eqSE, "eqPL": eqPL, "eqLV": eqLV, "eqEE": eqEE, "eqFI": eqFI})
    return out, flags


def summarize(out, d, periods, weight=None):
    rows = {}
    for name, sl in periods.items():
        o = out.loc[sl]
        if weight is None:
            rows[name] = o.mean() * 100
        else:
            w = d.loc[o.index, weight].clip(lower=0)
            rows[name] = o.mul(w, axis=0).sum() / w.sum() * 100
    t = pd.DataFrame(rows).T
    t["LV_iš_viso"] = t["FI_per_LV"] + t["Baltija"]
    return t.round(1)


if __name__ == "__main__":
    df = load(sys.argv[1])
    end = df.index.max()
    periods = {
        "2025": slice("2025-01-01", "2025-12-31 23:00"),
        "2026 (iki 12-19)": slice("2026-01-01", None),
        "pask. 12 mėn.": slice(end - pd.Timedelta(days=365), None),
        "2026 I pusm.": slice("2026-01-01", "2026-06-30 23:00"),
        "2026-07..10": slice("2026-07-01", "2026-10-31 23:00"),
        "pask. 90 d.": slice(end - pd.Timedelta(days=90), None),
        "pask. 30 d.": slice(end - pd.Timedelta(days=30), None),
        "nuo 2026-11-14": slice("2026-11-14", None),
    }
    for lab, kw in [
        ("A. kainų artumas ±2 %, išorinės rinkos pirmiau", dict(tol=0.02)),
        ("B. kainų artumas ±5 %, išorinės rinkos pirmiau", dict(tol=0.05)),
        ("C. NordBalt apkrova <95 %, kitoms ±2 %", dict(tol=0.02, se4="flow")),
        ("D. ±2 %, visos sutampančios kaimynės po lygiai", dict(tol=0.02, scheme="lygiai")),
        ("E. ±5 %, visos sutampančios kaimynės po lygiai", dict(tol=0.05, scheme="lygiai")),
    ]:
        out, fl = attribute(df, **kw)
        print("=" * 10, lab)
        print(summarize(out, df, periods).to_string())
        if lab.startswith("A") or lab.startswith("B"):
            print("  (svoriai pagal kainą, t. y. kainos dalis)")
            print(summarize(out, df, periods, weight="LT").to_string())
        print()
    # persidengimai (±2 %)
    out, fl = attribute(df, tol=0.02)
    for name in ["2025", "2026 (iki 12-19)", "pask. 90 d."]:
        f = fl.loc[periods[name]]
        combo = (f.eqSE.map({True: "SE4 ", False: ""}) + f.eqPL.map({True: "PL ", False: ""}) + f.eqLV.map({True: "LV", False: ""})).replace("", "nė viena")
        print(name); print((combo.value_counts(normalize=True) * 100).round(1).to_string()); print()
    # ketvirčiais (A)
    q = out.groupby(out.index.to_period("Q")).mean() * 100
    q["LV_iš_viso"] = q.FI_per_LV + q.Baltija
    print(q.round(0).to_string())
    m = out.loc["2026-06-01":].groupby(out.loc["2026-06-01":].index.to_period("M")).mean() * 100
    print(m.round(0).to_string())
