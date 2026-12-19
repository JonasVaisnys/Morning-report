"""Kainų grandinė: su kuriomis zonomis LT (ir SE4, SE3, NO2, FI) kaina sutampa kiekvieną valandą."""
import sys
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from nordic import prices, near

pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200)
root = sys.argv[1]
p = prices(root).dropna()
end = p.index.max()
PER = {
    "2024": slice("2024-01-01", "2024-12-31 23:00"),
    "2025": slice("2025-01-01", "2025-12-31 23:00"),
    "pask. 12 mėn.": slice(end - pd.Timedelta(days=365), None),
    "2026-01..06": slice("2026-01-01", "2026-06-30 23:00"),
    "2026-07..10": slice("2026-07-01", "2026-10-31 23:00"),
    "nuo 2026-11-01": slice("2026-11-01", None),
    "pask. 30 d.": slice(end - pd.Timedelta(days=30), None),
}

EDGES = [("LT", "SE4"), ("LT", "PL"), ("LT", "LV"), ("LV", "EE"), ("EE", "FI"), ("FI", "SE3"), ("FI", "SE1"),
         ("SE1", "SE2"), ("SE2", "SE3"), ("SE3", "SE4"), ("SE4", "DK2"), ("SE4", "DE"), ("SE4", "PL"), ("SE3", "DK1"),
         ("SE3", "NO1"), ("SE2", "NO3"), ("SE2", "NO4"), ("SE1", "NO4"), ("NO1", "NO2"), ("NO1", "NO5"), ("NO2", "NO5"),
         ("NO1", "NO3"), ("NO3", "NO5"), ("NO3", "NO4"), ("NO2", "DE"), ("NO2", "NL"), ("NO2", "DK1"), ("DK1", "DE"),
         ("DK1", "DK2"), ("DK2", "DE"), ("DK1", "NL"), ("DE", "NL"), ("DE", "PL")]
Z = list(p.columns)
idx = {z: i for i, z in enumerate(Z)}


def components(P, tol):
    """Kiekvienai valandai – zonų grupės, sujungtos gretimų zonų kainų sutapimu. Grąžina žymų matricą."""
    n, m = P.shape
    lab = np.tile(np.arange(m), (n, 1))
    E = [(idx[a], idx[b]) for a, b in EDGES]
    eq = np.zeros((n, len(E)), dtype=bool)
    for k, (i, j) in enumerate(E):
        a, b = P[:, i], P[:, j]
        eq[:, k] = np.abs(a - b) <= np.maximum(0.5, tol * np.maximum(np.abs(a), np.abs(b)))
    for _ in range(m):                      # žymų sklaida iki stabilumo
        changed = False
        for k, (i, j) in enumerate(E):
            lo = np.minimum(lab[:, i], lab[:, j])
            upd = eq[:, k] & ((lab[:, i] != lo) | (lab[:, j] != lo))
            if upd.any():
                lab[upd, i] = lo[upd]; lab[upd, j] = lo[upd]; changed = True
        if not changed:
            break
    return lab


def same_as(lab, z):
    return pd.DataFrame(lab == lab[:, [idx[z]]], index=p.index, columns=Z)


for tol in (0.02, 0.05):
    lab = components(p.values, tol)
    print("=" * 100); print(f"Kainų sritys, riba ±{int(tol * 100)} % (grandine per gretimas zonas)")
    for z in ("LT", "SE4", "SE3", "NO2", "FI", "PL"):
        s = same_as(lab, z)
        t = pd.DataFrame({k: s.loc[sl].mean() * 100 for k, sl in PER.items()}).T.drop(columns=[z])
        print(f"\n--- Valandų dalis (%), kai zona yra toje pačioje kainų srityje kaip {z}")
        print(t.round(0).astype(int).to_string())

    # LT kainos kilmė iki šaknų: kurias „šeimas“ apima LT kainų sritis
    s = same_as(lab, "LT")
    fam = pd.DataFrame({
        "žemynas (DE/NL)": s[["DE", "NL"]].any(axis=1),
        "P. Norvegija (NO1/2/5)": s[["NO1", "NO2", "NO5"]].any(axis=1),
        "SE3": s["SE3"],
        "šiaurė (SE1/SE2/NO3/NO4)": s[["SE1", "SE2", "NO3", "NO4"]].any(axis=1),
        "FI": s["FI"], "SE4": s["SE4"], "DK2": s["DK2"], "DK1": s["DK1"], "PL": s["PL"], "LV": s["LV"], "EE": s["EE"],
    })
    cls = pd.Series("LT atskirai", index=p.index)
    cls[fam["LV"]] = "tik Baltija (LT+LV+EE)"
    cls[fam["PL"]] = "tik Lenkija"
    cls[fam["FI"]] = "Suomija"
    cls[fam["SE4"]] = "tik SE4 (+DK2)"
    cls[fam["šiaurė (SE1/SE2/NO3/NO4)"]] = "šiaurės hidro ir vėjas (SE1/SE2/NO3/NO4)"
    cls[fam["SE3"]] = "SE3 (be P. Norvegijos ir žemyno)"
    cls[fam["P. Norvegija (NO1/2/5)"] & ~fam["žemynas (DE/NL)"]] = "P. Norvegija (be žemyno)"
    cls[fam["žemynas (DE/NL)"] & ~fam["P. Norvegija (NO1/2/5)"]] = "žemynas (be P. Norvegijos)"
    cls[fam["žemynas (DE/NL)"] & fam["P. Norvegija (NO1/2/5)"]] = "žemynas ir P. Norvegija kartu"
    t = pd.DataFrame({k: cls.loc[sl].value_counts(normalize=True) * 100 for k, sl in PER.items()}).fillna(0)
    print("\n--- LT kainų srities „tolimiausia“ šeima, % valandų")
    print(t.round(1).to_string())
    if tol == 0.02:
        cls.to_frame("klase").to_csv("/home/claude/work/lt_klase_2pct.csv")

# Vidutinės kainos ir skirtumai
for k in ("2025", "pask. 12 mėn.", "nuo 2026-11-01", "pask. 30 d."):
    x = p.loc[PER[k]]
    print(k, x[["LT", "SE4", "SE3", "NO1", "NO2", "SE2", "FI", "DK2", "DE", "PL"]].mean().round(0).astype(int).to_dict())
