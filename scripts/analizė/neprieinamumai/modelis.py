"""Kasdienio modelio duomenų rinkinys ir patikros (kopija iš „rinkos situacija.py“ – gamybinis kodas nekeičiamas)."""
import importlib.util, os, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = "/home/claude/darbas/mr-main"
def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", file))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
RS = _load("rs", "rinkos situacija.py")
kv = RS.kv
def dataset():
    df = kv.load_dataset()
    j = kv._read("jungtys.csv.gz"); k = kv._read("kainos.csv.gz")
    df["p_FI"] = k["kaina_FI"].reindex(df.index)
    for z in ("SE4", "PL", "FI"):
        df[f"r_{z.lower()}"] = df[f"p_{z}"] / df["srmc"]
    df = df.dropna(subset=["r_se4", "r_pl", "r_fi"]).copy()
    df = RS.add_congestion(df, j)
    return df
FEATS, MONO = RS.FEATS_C, RS.MONO_C
def fit(train, feats, mono):
    return RS.fit_n(train, feats, mono)
def cv_months(df, feats, mono):
    """Kryžminė patikra mėnesių blokais: kiekvienas mėnuo prognozuojamas modeliu, mokytu iš kitų mėnesių."""
    ym = pd.Series(pd.to_datetime(df["date"]).dt.to_period("M").to_numpy(), index=df.index)
    pred = pd.Series(np.nan, index=df.index)
    for m in ym.unique():
        te = ym == m
        mdl = fit(df[~te], feats, mono)
        pred[te] = mdl.predict(df.loc[te, feats]) * df.loc[te, "srmc"]
    return pred
def rolling(df, feats, mono, start, end, step=7):
    """Slenkanti patikra: modelis mato tik praeitį; permokomas kas `step` dienų."""
    days = sorted(d for d in df["date"].unique() if start <= d <= end)
    pred = pd.Series(np.nan, index=df.index); mdl = None
    for i, d in enumerate(days):
        if i % step == 0:
            mdl = fit(df[df["date"] < d], feats, mono)
        te = df["date"] == d
        pred[te] = mdl.predict(df.loc[te, feats]) * df.loc[te, "srmc"]
    return pred
def daily_metrics(df, pred, mask=None):
    x = pd.DataFrame({"p": df["p"], "f": pred, "date": df["date"]}).dropna()
    if mask is not None:
        x = x[mask.reindex(x.index).fillna(False)]
    g = x.groupby("date")[["p", "f"]].mean()
    e = g["f"] - g["p"]
    ss = ((g["p"] - g["p"].mean()) ** 2).sum()
    return {"dienų": len(g), "MAE": float(e.abs().mean()), "poslinkis": float(e.mean()), "R2": float(1 - (e ** 2).sum() / ss) if ss > 0 else float("nan"),
            "val_MAE": float((x["f"] - x["p"]).abs().mean())}
