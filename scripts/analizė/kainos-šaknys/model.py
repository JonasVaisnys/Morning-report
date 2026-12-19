"""Šaknų veiksnių modelis paros kainoms: tikslumas (kryžminė patikra mėnesių blokais) ir grupių Shapley."""
import sys, itertools, math
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)

GROUPS = {
    "dujos ir CO2": ["srmc"],
    "žemyno vėjas, saulė, vartojimas": ["de_rl"],
    "rezervuarai": ["rez_pN", "rez_sN", "rez_SE"],
    "branduolinės": ["nuc"],
    "Skandinavijos vėjas": ["wind_north", "wind_south"],
    "Skandinavijos vartojimas": ["load_n"],
    "LT vietiniai": ["lt_rl"],
}
MONO = {"srmc": 1, "de_rl": 1, "rez_pN": -1, "rez_sN": -1, "rez_SE": -1, "nuc": -1, "wind_north": -1,
        "wind_south": -1, "load_n": 1, "lt_rl": 1, "wknd": 0}


def feats(groups):
    return [f for g in groups for f in GROUPS[g]] + ["wknd"]


def make(fs):
    return HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, max_depth=4, min_samples_leaf=20,
                                         l2_regularization=1.0, monotonic_cst=[MONO[f] for f in fs], random_state=0)


def cv_r2(df, target, fs, lin=False):
    d = df.dropna(subset=fs + [target])
    blocks = (d.index.year * 12 + d.index.month).values
    ub = np.unique(blocks)
    fold = {b: i % 6 for i, b in enumerate(ub)}
    f = np.array([fold[b] for b in blocks])
    pred = np.zeros(len(d))
    for k in range(6):
        tr, te = f != k, f == k
        m = LinearRegression() if lin else make(fs)
        m.fit(d.loc[tr, fs].values, d.loc[tr, target].values)
        pred[te] = m.predict(d.loc[te, fs].values)
    y = d[target].values
    r2 = 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    mae = np.abs(y - pred).mean()
    return r2, mae, pd.Series(pred, index=d.index)


def group_shapley(m, d, fs, groups, K=24, seed=0):
    """Tikslus grupių Shapley: kiekviena diena lyginama su K atsitiktinių fono dienų."""
    rng = np.random.default_rng(seed)
    X = d[fs].values
    n = len(X)
    G = len(groups)
    gi = [[fs.index(f) for f in GROUPS[g]] for g in groups]
    extra = [fs.index("wknd")]                       # kalendorius – visada iš aiškinamos dienos
    bg = rng.integers(0, n, size=(n, K))
    # visų koalicijų prognozės
    coal = list(itertools.product([0, 1], repeat=G))
    val = {}
    for c in coal:
        acc = np.zeros(n)
        for k in range(K):
            Z = X[bg[:, k]].copy()
            for j, on in enumerate(c):
                if on:
                    Z[:, gi[j]] = X[:, gi[j]]
            Z[:, extra] = X[:, extra]
            acc += m.predict(Z)
        val[c] = acc / K
    phi = np.zeros((n, G))
    for j in range(G):
        for c in coal:
            if c[j]:
                continue
            s = sum(c)
            w = math.factorial(s) * math.factorial(G - s - 1) / math.factorial(G)
            c1 = tuple(1 if i == j else v for i, v in enumerate(c))
            phi[:, j] += w * (val[c1] - val[c])
    base = val[tuple([0] * G)]
    return pd.DataFrame(phi, index=d.index, columns=groups), pd.Series(base, index=d.index)


if __name__ == "__main__":
    df = pd.read_pickle("/home/claude/work/roots.pkl")
    df = df[df.index <= "2026-12-18"]
    end = df.index.max()
    res = {}
    for target, groups in [("p_SE4", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_SE3", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_NO2", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_FI", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_DE", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_PL", [g for g in GROUPS if g != "LT vietiniai"]),
                           ("p_LT", list(GROUPS))]:
        fs = feats(groups)
        d = df.dropna(subset=fs + [target])
        r2, mae, pred = cv_r2(df, target, fs)
        r2l, mael, _ = cv_r2(df, target, fs, lin=True)
        # be Skandinavijos šaknų / be žemyno
        cont = [g for g in groups if g in ("dujos ir CO2", "žemyno vėjas, saulė, vartojimas")]
        nord = [g for g in groups if g in ("rezervuarai", "branduolinės", "Skandinavijos vėjas", "Skandinavijos vartojimas")]
        loc = [g for g in groups if g == "LT vietiniai"]
        r2_c, _, _ = cv_r2(df, target, feats(cont))
        r2_n, _, _ = cv_r2(df, target, feats(nord))
        r2_nc, _, _ = cv_r2(df, target, feats(cont + nord)) if loc else (r2, None, None)
        m = make(fs).fit(d[fs].values, d[target].values)
        phi, base = group_shapley(m, d, fs, groups)
        res[target] = (phi, base, d[target], pred)
        print("=" * 110)
        print(f"{target}: dienų {len(d)}; kryžminė patikra R² {r2:.2f} (MAE {mae:.1f} €/MWh); tiesinis R² {r2l:.2f}; "
              f"tik žemynas R² {r2_c:.2f}; tik Skandinavija R² {r2_n:.2f}" + (f"; be LT vietinių R² {r2_nc:.2f}" if loc else ""))
        per = {"2022–2026": slice(None), "2025–2026": slice("2025-01-01", None),
               "pask. 12 mėn.": slice(end - pd.Timedelta(days=365), None), "nuo 2026-11-01": slice("2026-11-01", None)}
        t = pd.DataFrame({k: phi.loc[sl].abs().mean() for k, sl in per.items()})
        print("Vidutinis |indėlis|, €/MWh"); print(t.round(1).to_string())
        print("Dalys, %"); print((t / t.sum() * 100).round(0).astype(int).to_string())
        s = pd.DataFrame({k: phi.loc[sl].mean() for k, sl in per.items()})
        s.loc["(fonas – vidutinės sąlygos)"] = [base.loc[sl].mean() for sl in per.values()]
        s.loc["(faktinė kaina)"] = [d[target].loc[sl].mean() for sl in per.values()]
        s.loc["(modelio kaina)"] = [(phi.loc[sl].sum(axis=1) + base.loc[sl]).mean() for sl in per.values()]
        print("Vidutinis indėlis su ženklu, €/MWh (palyginti su vidutinėmis 2022–2026 m. sąlygomis)"); print(s.round(1).to_string())
    pd.to_pickle(res, "/home/claude/work/model_res.pkl")
