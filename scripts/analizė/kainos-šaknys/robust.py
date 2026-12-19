"""Patikimumo patikros: ėjimas pirmyn (modelis mato tik praeitį), tiesinis LMG, veiksnių tarpusavio koreliacijos."""
import sys, itertools, math
sys.path.insert(0, "/home/claude/work")
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from model import GROUPS, feats, make

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
df = pd.read_pickle("/home/claude/work/roots.pkl")
df = df[df.index <= "2026-12-18"]

# 1) Ėjimas pirmyn: kas mėnesį mokoma iki mėnesio pradžios, prognozuojamas tas mėnuo (nuo 2025-01)
for target, groups in [("p_SE4", [g for g in GROUPS if g != "LT vietiniai"]), ("p_LT", list(GROUPS))]:
    fs = feats(groups)
    d = df.dropna(subset=fs + [target])
    preds = []
    for ms in pd.date_range("2025-01-01", "2026-12-01", freq="MS"):
        tr = d[d.index < ms]; te = d[(d.index >= ms) & (d.index < ms + pd.offsets.MonthBegin(1))]
        if len(te) == 0:
            continue
        m = make(fs).fit(tr[fs].values, tr[target].values)
        preds.append(pd.Series(m.predict(te[fs].values), index=te.index))
    pr = pd.concat(preds); y = d[target].reindex(pr.index)
    r2 = 1 - ((y - pr) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    print(f"{target}: ėjimas pirmyn 2025-01…2026-12: R² {r2:.2f}, MAE {np.abs(y - pr).mean():.1f}, vid. paklaida {(pr - y).mean():+.1f} €/MWh")
    e = pd.DataFrame({"faktas": y, "modelis": pr}).resample("QS").mean()
    e["skirt"] = e.modelis - e.faktas
    print(e.round(0).to_string())

# 2) Tiesinis LMG (R² dalys) pagal grupes
def r2_of(cols, d, target):
    if not cols:
        return 0.0
    m = LinearRegression().fit(d[cols].values, d[target].values)
    return m.score(d[cols].values, d[target].values)


def lmg(d, target, groups):
    G = len(groups); sh = dict.fromkeys(groups, 0.0)
    for g in groups:
        others = [x for x in groups if x != g]
        for k in range(G):
            for S in itertools.combinations(others, k):
                w = math.factorial(k) * math.factorial(G - k - 1) / math.factorial(G)
                a = [f for x in S for f in GROUPS[x]]
                sh[g] += w * (r2_of(a + GROUPS[g], d, target) - r2_of(a, d, target))
    return sh


print("\nTiesinis LMG – R² dalys (%) pagal grupes")
for target, groups in [("p_SE4", [g for g in GROUPS if g != "LT vietiniai"]), ("p_SE3", [g for g in GROUPS if g != "LT vietiniai"]),
                       ("p_NO2", [g for g in GROUPS if g != "LT vietiniai"]), ("p_LT", list(GROUPS))]:
    for name, sl in {"2022–2026": slice(None), "2025–2026": slice("2025-01-01", None)}.items():
        d = df.loc[sl].dropna(subset=feats(groups) + [target])
        s = lmg(d, target, groups); tot = sum(s.values())
        print(f"{target} {name}: R² {tot:.2f} | " + ", ".join(f"{k} {v / tot * 100:.0f}" for k, v in s.items()))

# 3) Koreliacijos tarp veiksnių
fs = ["srmc", "de_rl", "rez_pN", "rez_sN", "rez_SE", "nuc", "wind_north", "wind_south", "load_n", "lt_rl"]
print("\nKoreliacijos (2022–2026, paros)")
print(df[fs + ["p_SE4", "p_LT"]].corr().round(2).to_string())

# 4) Tiesinės regresijos koeficientai (SE4), kad būtų matyti dydžių eilė
d = df.dropna(subset=fs[:-1] + ["p_SE4"])
X = d[fs[:-1]]
m = LinearRegression().fit(X.values, d.p_SE4.values)
print("\nSE4 tiesinė: R²", round(m.score(X.values, d.p_SE4.values), 2))
for f, c in zip(fs[:-1], m.coef_):
    print(f"  {f:11s} {c:+.4f} €/MWh vienetui; ×std ({X[f].std():.1f}) = {c * X[f].std():+.1f} €/MWh")
