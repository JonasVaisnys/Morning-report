#!/usr/bin/env python3
"""
Rinkos situacijos aprašas — MB Enerconsult (prototipas)
========================================================
Atsako į klausimą „kokia šiandien situacija elektros rinkoje": kaina ir jos
norma šiam laikotarpiui, kaimynų kainos, vartojimas, vėjo ir saulės gamyba,
dujos, tarpsisteminiai pralaidumai, importas/eksportas ir išvada, kas kainą
lėmė.

Normos („įprasta šiam laikotarpiui")
    • vėjas ir saulė – to paties metų laiko (±15 d.), to paties tipo dienos
      2022 m.–praėjusiais metais, perskaičiuotos į dabartinę įrengtąją galią
      (ENTSO-E A68); būsena – pagal vietą tame pasiskirstyme
      (<P10, P10–P33, P33–P67, P67–P90, >P90);
    • vartojimas – pastarųjų 6 savaičių to paties tipo dienos, perskaičiuotos
      pagal daugiametę sezono formą į šią datą (prognozės eilutės apibrėžimas
      per metus keitėsi, todėl lygis imamas iš naujausių duomenų);
    • dujos – TTF palyginti su pastarųjų 12 mėn. vidurkiu;
    • kaimynų rinkos – SE4, PL ir FI kainos santykiu su dujinės elektrinės
      kaštais, palyginti su to paties laikotarpio santykiais 2022 m.–pernai;
    • pralaidumai – palyginti su įprastu (365 d. mediana) lygiu;
    • kaina – modelio kaina esant įprastam vėjui, saulei, vartojimui ir
      kaimynų kainoms, neribotiems pralaidumams ir įprastoms dujoms.

Modelis
    kaina = SRMC × m(likutinė apkrova, pralaidumų ribojimas, SE4/SRMC, PL/SRMC,
    FI/SRMC, paros valanda, darbo d./savaitgalis); skaidymas – Shapley pagal
    grupes: vartojimas, vėjas, saulė, pralaidumai, kaimynai (esant įprastoms
    dujoms).
    Dujos (nuo 2026-11-21): įtaka šiandienos sąlygomis – kiek elektra būtų
    pigesnė, jei dujos ir CO2 būtų įprastos kainos: kaina × (1 − SRMC norma /
    SRMC šiandien). Kiti veiksniai ir „kita" įvertinti esant įprastai dujų kainai.
    Jungtys (nuo 2026-11-21): antras modelis papildomai žino, kurios jungtys
    valandą pilnai išnaudotos (prekybos grafikas ≥ 95 % pralaidumo). Jo ir
    pagrindinio modelio skirtumas – jungčių apkrovos įtaka (pvz. pilnai
    apkrauta NordBalt neperduoda brangios Švedijos kainos); ji priskiriama
    kaimynų rinkoms (kaimynų kainos ir tai, ar jungtys jas perduoda).
    Kainos kilmė (nuo 2026-12-29): valandą, kai Lietuvos kaina sutampa su
    Švedijos (SE4), Lenkijos ar Suomijos kaina (skirtumas ≤ 2 %, ne mažiau kaip
    0,5 €/MWh – ta pati taisyklė kaip savaitės kainos šaknų bloke), jungtys
    kainų neatskiria ir Lietuvos kaina yra tos rinkos kaina. Tokiomis
    valandomis imama kaimynės kaina, kitomis – antrojo modelio įvertis. Šio
    įverčio ir antrojo modelio skirtumas – kainų sutapimo įtaka; ji, kaip ir
    jungčių apkrova, priskiriama kaimynų rinkoms. Modelių apmokymas, norma ir
    kitų veiksnių skaidymas nesikeičia.
    „Kita" – faktinės kainos ir šio įverčio skirtumas (iki 2026-12-28 – faktinės
    kainos ir antrojo modelio skirtumas); kai ji ≥ 10 €/MWh, nurodomos
    valandos, kuriomis kaina labiausiai skyrėsi nuo modelio (tik tos, kuriomis
    kaina nesutapo su kaimynių), ir tų valandų rinkos duomenys.
    Šuoliai (nuo 2026-11-28): valanda (ar kelios iš eilės), kurios kaina bent
    100 €/MWh ir 1,5 karto didesnė už aplinkinių valandų lygį (didesnė iš 3
    ankstesnių ir 3 vėlesnių valandų medianų); tai valandai – kaimynų kainos,
    importo jungčių srautai ir pralaidumai, vartojimas ir AEI.

Naudojimas
    python "scripts/rinkos situacija.py" 2026-11-12 [--json]

Reikia: pandas, numpy, scikit-learn; duomenys – data/istorija/.
"""

import importlib.util
import itertools
import json
import math
import os
import sys
import warnings
from datetime import date, timedelta

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "..", "data", "istorija") + os.sep
_spec = importlib.util.spec_from_file_location("kv", os.path.join(HERE, "kainos veiksniai.py"))
kv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kv)


def rd(name):
    return kv._read(name)                                   # su kasdieniais papildymais
def hourly_all():
    L = rd("ilgoji.csv.gz"); a, g, k = rd("apkrova.csv.gz"), rd("gamyba.csv.gz"), rd("kainos.csv.gz")
    def other(df):
        cols = [c for c in df.columns if c.startswith("gamyba_LT_") and not c.endswith("_vart") and c not in ("gamyba_LT_B16", "gamyba_LT_B19")]
        return df[cols].sum(axis=1, min_count=3)
    def part(src_load, src_gen, src_p):
        o = pd.DataFrame(index=src_p.index)
        o["p"] = src_p["kaina_LT"]
        o["load_a"], o["load_f"] = src_load["apkrova_LT"], src_load["apkrova_progn_LT"]
        o["wind_a"], o["wind_f"] = src_gen["gamyba_LT_B19"], src_gen["progn_LT_B19"]
        o["sol_a"], o["sol_f"] = src_gen["gamyba_LT_B16"], src_gen["progn_LT_B16"]
        o["other_a"] = other(src_gen)
        return o
    old = part(L, L, L); new = part(a, g, k)
    N = rd("ilgoji-kaimynai.csv.gz")
    for z in ("SE4", "PL", "FI"):
        old[f"p_{z}"] = N[f"kaina_{z}"].reindex(old.index); new[f"p_{z}"] = k[f"kaina_{z}"]
    df = pd.concat([old[old.index < new.index.min()], new]).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    lt = df.index.tz_convert("Europe/Vilnius")
    df["date"] = lt.date; df["hour"] = lt.hour; df["wknd"] = (lt.dayofweek >= 5).astype(int)
    # dujinės elektrinės ribiniai kaštai (išvakarių TTF ir EUA) – visam laikotarpiui
    g5 = pd.read_csv(D + "dienos-ilga.csv", index_col=0, parse_dates=True)
    full = g5.reindex(pd.date_range(g5.index.min(), g5.index.max() + pd.Timedelta(days=5))).ffill().bfill()
    srmc = (full.ttf_eur_mwh / 0.55 + full.eua_eur_t * 0.202 / 0.55 + 3.0).shift(1)
    df["srmc"] = srmc.reindex(pd.to_datetime(df["date"])).to_numpy()
    for z in ("SE4", "PL", "FI"):
        df[f"r_{z.lower()}"] = df[f"p_{z}"] / df["srmc"]
    return df


WINDOW = 15            # ± dienų aplink tą pačią kalendorinę datą ankstesniais metais
GROUPS = {"dujos": ["srmc"], "vartojimas": ["load_f"], "vėjas": ["wind_f"], "saulė": ["sol_f"], "pralaidumai": ["cap_def"], "kaimynai": ["r_se4", "r_pl", "r_fi"]}
NAMES = list(GROUPS)
RAW = [c for cs in GROUPS.values() for c in cs]
OWNER = {c: g for g, cs in GROUPS.items() for c in cs}
FEATS_N = ["rl", "cap_def", "r_se4", "r_pl", "r_fi", "hour", "wknd"]
MONO_N = [1, 1, 1, 1, 1, 0, 0]

# Modelio nustatymai (nuo 2026-12-30): juos renkasi savaitinė peržiūra („modelio peržiūra.py“) ir įrašo į data/modelis/nustatymai.json.
# Failo nesant ar jam sugedus – pagrindiniai, t. y. modelis iki 2026-12-30.
NUST_FAILAS = os.path.join(HERE, "..", "data", "modelis", "nustatymai.json")
NUST_PAGR = {"pusamžis_d": None,             # laiko svoriai: per tiek dienų duomenų svoris sumažėja perpus; None – visi vienodi
             "estijos_jungtys": False,       # ar antrasis modelis žino, kurios Estijos jungtys (su FI ir LV) pilnai apkrautos
             "medžių": 300, "lapų": 15}

def nustatymai(failas=None):
    """Galiojantys modelio nustatymai; netinkamos reikšmės keičiamos pagrindinėmis."""
    n = dict(NUST_PAGR)
    try:
        with open(failas or NUST_FAILAS, encoding="utf-8") as f:
            x = json.load(f)["nustatymai"]
    except (OSError, ValueError, KeyError, TypeError):
        return n
    if not isinstance(x, dict):
        return n
    h = x.get("pusamžis_d")
    if isinstance(h, (int, float)) and not isinstance(h, bool) and 30 <= h <= 1000: n["pusamžis_d"] = h
    if isinstance(x.get("estijos_jungtys"), bool): n["estijos_jungtys"] = x["estijos_jungtys"]
    for k_, lo, hi in (("medžių", 100, 1000), ("lapų", 7, 63)):
        if isinstance(x.get(k_), int) and not isinstance(x.get(k_), bool) and lo <= x[k_] <= hi: n[k_] = x[k_]
    return n

def laiko_svoriai(dates, pusamžis):
    """Svoris pagal amžių (naujausia diena – 1); be pusamžio – visi 1."""
    if not pusamžis:
        return np.ones(len(dates))
    o = pd.to_datetime(pd.Series(dates).reset_index(drop=True))
    return (0.5 ** ((o.max() - o).dt.days.to_numpy(float) / pusamžis))

def fit_n(train, feats=FEATS_N, mono=MONO_N, nust=None):
    from sklearn.ensemble import HistGradientBoostingRegressor
    nust = nust or NUST_PAGR
    m = HistGradientBoostingRegressor(max_iter=nust["medžių"], learning_rate=0.06, max_leaf_nodes=nust["lapų"], min_samples_leaf=40, l2_regularization=1.0, monotonic_cst=mono, random_state=0)
    return m.fit(train[feats], train["p"] / train["srmc"], sample_weight=train["srmc"].to_numpy() ** 2 * laiko_svoriai(train["date"], nust["pusamžis_d"]))

# jungčių apkrova: valanda, kai kitos paros prekybos grafikas ≥ 95 % rinkai skirto pralaidumo
FULL = 0.95
CONG_PAIRS = {"x_se4": ("prekyba_LT_SE4", "siulomas_LT_SE4"), "i_se4": ("prekyba_SE4_LT", "siulomas_SE4_LT"),
              "x_pl": ("prekyba_LT_PL", "siulomas_LT_PL"), "i_pl": ("prekyba_PL_LT", "siulomas_PL_LT"),
              "x_lv": ("prekyba_LT_LV", "siulomas_LT_LV"), "i_lv": ("prekyba_LV_LT", "siulomas_LV_LT")}
CONG = list(CONG_PAIRS)
FEATS_C = FEATS_N + CONG
MONO_C = MONO_N + [0] * len(CONG)
# Estijos jungtys (nuo 2026-12-30): kai jos pilnos, Baltijos kaina atsiskiria nuo Suomijos. Tekstai jų nemini, jas mato tik antrasis modelis.
EE_PAIRS = {"e_fi_ee": ("prekyba_FI_EE", "siulomas_FI_EE"), "e_ee_fi": ("prekyba_EE_FI", "siulomas_EE_FI"),
            "e_ee_lv": ("prekyba_EE_LV", "siulomas_EE_LV"), "e_lv_ee": ("prekyba_LV_EE", "siulomas_LV_EE")}

def feats_c(nust):
    """Antrojo modelio požymiai pagal nustatymus."""
    ee = list(EE_PAIRS) if nust["estijos_jungtys"] else []
    return FEATS_C + ee, MONO_C + [0] * len(ee)
GAS_METHOD = "šiandienos sąlygomis"          # „shapley“ – dujos kaip viena iš Shapley grupių (iki 2026-11-20)
KITA_RIBA = 10.0                             # €/MWh: didesnę „kitą“ ataskaita paaiškina

# kainos kilmė (nuo 2026-12-29): valandą, kai Lietuvos kaina sutampa su vienos iš šių rinkų kaina, imama tos rinkos kaina
KILME_ZONOS = ("SE4", "PL", "FI")
KILME_TOL, KILME_MIN = 0.02, 0.5             # sutampa, kai skirtumas ≤ 2 % (ne mažiau kaip 0,5 €/MWh) – kaip „kainos šaknys.py“
KILME = True                                 # False – „kita“ skaičiuojama kaip iki 2026-12-28 (be kainos kilmės)

def same_price(a, b):
    """Ar kainos sutampa (KILME_TOL, KILME_MIN); tuščios reikšmės nesutampa."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    with np.errstate(invalid="ignore"):
        return np.abs(a - b) <= np.maximum(KILME_MIN, KILME_TOL * np.maximum(np.abs(a), np.abs(b)))

def add_congestion(df, j):
    """Kurios jungtys valandą pilnai išnaudotos. Pralaidumo spragos užpildomos tos krypties mediana."""
    for k_, (fc, cc) in {**CONG_PAIRS, **EE_PAIRS}.items():
        if fc not in j.columns or cc not in j.columns:
            df[k_] = np.nan
            continue
        flow = j[fc].reindex(df.index)
        cap = j[cc].reindex(df.index).fillna(float(j[cc].median()))
        df[k_] = np.where(flow.isna(), np.nan, ((flow >= FULL * cap) & (cap > 20)).astype(float))
    return df

SUOLIS_ABS, SUOLIS_REL = 100.0, 1.5         # €/MWh ir kartai: valanda tiek brangesnė už aplinkines (Jono pastaba 2026-11-28)
IMP_COLS = {"SE4": ("prekyba_SE4_LT", "siulomas_SE4_LT", "LT–SE4 (NordBalt)"), "PL": ("prekyba_PL_LT", "siulomas_PL_LT", "LT–PL (LitPol)"),
            "LV": ("prekyba_LV_LT", "siulomas_LV_LT", "LT–LV")}

def around(v, i, n=3):
    """Aplinkinės valandos: iki n ankstesnių ir n vėlesnių (be pačios i), be tuščių."""
    a = np.r_[v[max(0, i - n):i], v[i + 1:i + 1 + n]]
    return a[~np.isnan(a)]

def spike_base(p, i):
    """Aplinkinių valandų kainos lygis: didesnė iš 3 ankstesnių ir 3 vėlesnių valandų medianų; kraštinėms valandoms – None."""
    L, R = p[max(0, i - 3):i], p[i + 1:i + 4]
    L, R = L[~np.isnan(L)], R[~np.isnan(R)]
    if not len(L) or not len(R):
        return None
    return max(float(np.median(L)), float(np.median(R)))

def is_spike(p, i):
    b = spike_base(p, i)
    ok = b is not None and not np.isnan(p[i]) and p[i] - b >= SUOLIS_ABS and (b <= 0 or p[i] >= SUOLIS_REL * b)
    return ok, b

def spikes(H24, T, jj, caps):
    """Kainos šuoliai: valandos (ar kelios iš eilės), kurių kaina ≥ SUOLIS_ABS €/MWh ir ≥ SUOLIS_REL karto didesnė už aplinkinių
    valandų lygį. Kiekvienam (pagal brangiausią valandą) – kaimynų kainos ir jų šuoliai, importo jungčių srautai ir pralaidumai,
    vartojimas, vėjas ir saulė tą valandą bei gretimomis valandomis."""
    P = H24.LT.to_numpy(float)
    flags = [is_spike(P, i) for i in range(len(P))]
    groups = []
    for i, (ok, _) in enumerate(flags):
        if ok:
            if groups and groups[-1][-1] == i - 1:
                groups[-1].append(i)
            else:
                groups.append([i])
    J, TT = jj.reindex(H24.index), T.reindex(H24.index)
    out = []
    for g in groups:
        pk = max(g, key=lambda i: P[i]); base = flags[pk][1]
        e = {"nuo": int(H24.hour.iloc[g[0]]), "iki": int(H24.hour.iloc[g[-1]]) + 1, "val": int(H24.hour.iloc[pk]),
             "kaina": round(float(P[pk]), 1), "aplink": round(base, 1), "kartai": round(float(P[pk]) / base, 2) if base > 0 else None}
        e["kaimynai"] = {z: round(float(H24[z].iloc[pk]), 1) for z in ("LV", "EE", "FI", "SE4", "PL") if pd.notna(H24[z].iloc[pk])}
        e["kaimynų_šuoliai"] = [z for z in ("LV", "EE", "FI", "SE4", "PL") if is_spike(H24[z].to_numpy(float), pk)[0]]
        imp = {}
        for z, (fc, cc, name) in IMP_COLS.items():
            if fc not in J.columns or cc not in J.columns:
                continue
            cp = J[cc].to_numpy(float)
            if np.isnan(cp[pk]):
                continue
            fl = float(np.nan_to_num(J[fc].to_numpy(float)[pk]))
            a = around(cp, pk)
            imp[z] = {"srautas": round(fl), "pralaidumas": round(float(cp[pk])), "pilna": bool(cp[pk] > 20 and fl >= FULL * cp[pk]),
                      "aplink": round(float(np.median(a))) if len(a) else None, "paros_min": bool(cp[pk] <= np.nanmin(cp) + 1),
                      "nominalas": ((caps.get(name) or {}).get("importas") or {}).get("nominalas")}
        e["importas"] = imp
        for key, col in (("vartojimas", "load_f"), ("vėjas", "wind_f"), ("saulė", "sol_f")):
            v = TT[col].to_numpy(float); a = around(v, pk)
            e[key] = {"mw": None if np.isnan(v[pk]) else round(float(v[pk])), "aplink": round(float(np.median(a))) if len(a) else None}
        out.append(e)
    return sorted(out, key=lambda e: -(e["kaina"] - e["aplink"]))[:2]

ADV_COLS = {"PL": ("prekyba_LT_PL", "prekyba_PL_LT"), "SE4": ("prekyba_LT_SE4", "prekyba_SE4_LT"), "LV": ("prekyba_LT_LV", "prekyba_LV_LT")}

def adverse_flows(H24, jj):
    """Srautai prieš kainų skirtumą (Jono pastaba 2026-12-08): eksportas į kaimynę, kurioje tą valandą pigiau
    (≥ 5 €/MWh), arba importas iš brangesnės. Nuo 2026 m. vidurio tai dažna LT–PL jungtyje. Rodoma, kai ≥ 3 val."""
    J = jj.reindex(H24.index)
    out = {}
    for z, (ex, im) in ADV_COLS.items():
        if ex not in J.columns or im not in J.columns or z not in H24.columns:
            continue
        net = (J[ex].fillna(0) - J[im].fillna(0)).to_numpy(float)          # + eksportas iš Lietuvos
        lt, pz = H24.LT.to_numpy(float), H24[z].to_numpy(float)
        for kind, m in (("eksportas", (net > 20) & (pz < lt - 5)), ("importas", (net < -20) & (pz > lt + 5))):
            m = m & ~np.isnan(pz) & ~np.isnan(lt)
            if m.sum() < 3:
                continue
            hrs = H24.hour.to_numpy()[m]
            whole = int(hrs[-1]) - int(hrs[0]) + 1 == len(hrs)
            out.setdefault(z, {})[kind] = {"val": int(m.sum()), "mw": round(float(np.abs(net[m]).mean())),
                                           "lt": round(float(lt[m].mean()), 1), "kaimynė": round(float(pz[m].mean()), 1),
                                           "nuo": int(hrs[0]) if whole else None, "iki": int(hrs[-1]) + 1 if whole else None}
    return out

def max_window(res, sign):
    """Ištisinis valandų intervalas, kuriame faktinės kainos ir modelio skirtumas (nurodyta kryptimi) didžiausias."""
    best, cur, start = (0.0, 0, -1), 0.0, 0
    for i, v in enumerate(sign * np.asarray(res, float)):
        if cur <= 0:
            cur, start = v, i
        else:
            cur += v
        if cur > best[0]:
            best = (cur, start, i)
    return best

def capacity_series():
    cap = pd.read_csv(D + "galios.csv")
    out = {}
    for psr, name in (("B19", "wind"), ("B16", "sol")):
        c = cap[cap.psr == psr].sort_values("metai")
        xs = [pd.Timestamp(f"{int(y)}-01-01").toordinal() for y in c.metai]
        out[name] = (np.array(xs, float), c.mw.to_numpy(float))
    return out
CAPS = capacity_series()
def cap_at(name, d):            # tiesinė interpoliacija tarp metų pradžių; po paskutinės – pastovi
    xs, ys = CAPS[name]; return float(np.interp(pd.Timestamp(d).toordinal(), xs, ys))

def ref_days(d, all_days):
    """To paties metų laiko (±WINDOW d.) ir to paties tipo dienos ankstesniais metais."""
    out = []
    for y in range(2022, d.year):
        try: c = date(y, d.month, d.day)
        except ValueError: c = date(y, d.month, 28)
        for k in range(-WINDOW, WINDOW + 1):
            r = c + timedelta(days=k)
            if r in all_days and (r.weekday() >= 5) == (d.weekday() >= 5): out.append(r)
    return out

def status(x, ref, words):
    p10, p33, p67, p90 = np.percentile(ref, [10, 33.3, 66.7, 90])
    i = 0 if x < p10 else 1 if x < p33 else 2 if x <= p67 else 3 if x <= p90 else 4
    return words[i], round(float((np.asarray(ref) < x).mean() * 100))
W_F = ["gerokai mažesnė nei įprasta", "mažesnė nei įprasta", "įprasta", "didesnė nei įprasta", "gerokai didesnė nei įprasta"]
W_M = ["gerokai mažesnis nei įprasta", "mažesnis nei įprasta", "įprastas", "didesnis nei įprasta", "gerokai didesnis nei įprasta"]

class Situation:
    def __init__(self):
        self.H = hourly_all()                                   # 2022+
        self.df = kv.load_dataset()                             # 2025+ modelio rinkinys
        j = kv._read("jungtys.csv.gz"); k = kv._read("kainos.csv.gz")
        self.df["p_FI"] = k["kaina_FI"].reindex(self.df.index)
        for z in ("SE4", "PL", "FI"):
            self.df[f"r_{z.lower()}"] = self.df[f"p_{z}"] / self.df["srmc"]
        self.df = self.df.dropna(subset=["r_se4", "r_pl", "r_fi"]).copy(); self.df["pos"] = np.arange(len(self.df))
        self.df = add_congestion(self.df, j)
        self.j, self.k = j, k
        lt = j.index.tz_convert("Europe/Vilnius"); self.jdate = pd.Series(lt.date, index=j.index)
        self.kdate = pd.Series(k.index.tz_convert("Europe/Vilnius").date, index=k.index)
        H = self.H
        self.days = set(H.date.unique())
        dl = H.groupby("date").load_f.agg(["mean", "count"]); dl = dl[dl["count"] >= 22]["mean"]
        dl.index = pd.to_datetime(dl.index); self.dload = dl
        sm = dl.rolling(7, center=True, min_periods=5).mean()            # be savaitės dienos efekto
        rel = sm / sm.groupby(sm.index.year).transform("mean")
        rel = rel[rel.index.year <= 2025]
        S = rel.groupby(rel.index.dayofyear).mean().reindex(range(1, 367)).interpolate(limit_direction="both")
        ext = pd.concat([S.iloc[-20:], S, S.iloc[:20]]).rolling(21, center=True, min_periods=10).mean().iloc[20:-20]
        self.S = ext                                                       # sezono indeksas pagal metų dieną
        self._thr = None
        d = pd.read_csv(D + "dienos-ilga.csv", index_col=0, parse_dates=True)
        full = d.reindex(pd.date_range(d.index.min(), d.index.max() + pd.Timedelta(days=5))).ffill().bfill()
        full["srmc"] = full.ttf_eur_mwh / kv.ETA + full.eua_eur_t * kv.GAS_EF / kv.ETA + kv.VOM
        self.gas = full
        try:
            np_ = pd.read_csv(D + "nordpool-pralaidumai.csv", parse_dates=["utc_pradžia"])
            np_["date"] = np_["utc_pradžia"].dt.tz_convert("Europe/Vilnius").dt.date
            self.np = np_
        except Exception:
                self.np = None
        self.nust = nustatymai()                                          # modelio nustatymai (savaitinė peržiūra)

    def recent_days(self, d, n=42):
        dl = self.dload; t = pd.Timestamp(d)
        r = dl[(dl.index < t) & (dl.index >= t - pd.Timedelta(days=n))]
        return r[(r.index.dayofweek >= 5) == (t.dayofweek >= 5)]
    def load_ref(self, d):
        """Vartojimo norma: pastarųjų 6 savaičių to paties tipo dienos, perskaičiuotos pagal sezono formą į šią datą."""
        r = self.recent_days(d); f = self.S[pd.Timestamp(d).dayofyear] / self.S.reindex(r.index.dayofyear).to_numpy()
        return r * f, pd.Series(f, index=r.index)
    def load_thresholds(self):
        if self._thr is None:
            dev = []
            for t in self.dload.index[self.dload.index >= "2025-03-01"]:
                ref, _ = self.load_ref(t.date())
                if len(ref) >= 5: dev.append(self.dload[t] / ref.mean() - 1)
            self._thr = np.percentile(dev, [10, 33.3, 66.7, 90])
        return self._thr

    def scaled_refs(self, d):
        """Normos valandos: ankstesnių metų to paties laikotarpio valandos, perskaičiuotos į dabartinę galią."""
        H = self.H; rd = ref_days(d, self.days)
        R = H[H.date.isin(rd)].copy()
        cw, cs = cap_at("wind", d), cap_at("sol", d)
        R["wind_f"] = R.wind_f * (cw / R.date.map(lambda r: cap_at("wind", r)))
        R["sol_f"] = R.sol_f * (cs / R.date.map(lambda r: cap_at("sol", r)))
        # vartojimas normos valandoms – iš pastarųjų 6 savaičių (ta pati valanda, to paties tipo diena), perskaičiuotas pagal sezoną
        ref, fac = self.load_ref(d)
        rec = H[H.date.isin([t.date() for t in ref.index])][["date", "hour", "load_f"]].copy()
        rec["load_f"] = rec.load_f * rec.date.map({t.date(): fac[t] for t in fac.index})
        pool = {h: g.load_f.dropna().to_numpy() for h, g in rec.groupby("hour")}
        rng = np.random.default_rng(0)
        R = R.dropna(subset=["wind_f", "sol_f", "r_se4", "r_pl", "r_fi"])
        R["load_f"] = [pool[h][rng.integers(len(pool[h]))] if h in pool and len(pool[h]) else np.nan for h in R.hour]
        return R.dropna(subset=["load_f", "wind_f", "sol_f"])

    def explain(self, d, hours_actual=None):
        H, df = self.H, self.df
        T = df[df.date == d]
        if len(T) < 20: return None
        R = self.scaled_refs(d)
        Rd = R.groupby("date")[["load_f", "wind_f", "sol_f", "other_a"]].mean()
        x = T[["load_f", "wind_f", "sol_f"]].mean()
        out = {"data": d.isoformat(), "ref_dienų": int(len(Rd)), "galia": {"vėjas": round(cap_at("wind", d)), "saulė": round(cap_at("sol", d))}}
        lref, _ = self.load_ref(d); ln = float(lref.mean()); th = self.load_thresholds(); dv = float(x["load_f"]) / ln - 1
        i = 0 if dv < th[0] else 1 if dv < th[1] else 2 if dv <= th[2] else 3 if dv <= th[3] else 4
        out["vartojimas"] = {"mw": round(float(x["load_f"])), "norma": round(ln), "intervalas": [round(ln * (1 + th[1])), round(ln * (1 + th[2]))], "būsena": W_M[i], "nuokrypis_proc": round(100 * dv, 1), "procentilis": None}
        for key, col, words in (("vėjas", "wind_f", W_F), ("saulė", "sol_f", W_F)):
            st, pct = status(x[col], Rd[col], words)
            p33, p50, p67 = np.percentile(Rd[col], [33.3, 50, 66.7])
            out[key] = {"mw": round(float(x[col])), "norma": round(float(p50)), "intervalas": [round(float(p33)), round(float(p67))], "būsena": st, "procentilis": pct}
        # kita gamyba – faktas (tik turimos valandos), norma toms pačioms valandoms
        Ha = H[(H.date == d) & H.other_a.notna()]
        if hours_actual is not None: Ha = Ha[Ha.hour < hours_actual]
        if len(Ha):
            hrs = sorted(Ha.hour.unique()); Ro = R[R.hour.isin(hrs)].groupby("date").other_a.mean().dropna()
            st, pct = status(Ha.other_a.mean(), Ro, W_F)
            out["kita_gamyba"] = {"mw": round(float(Ha.other_a.mean())), "norma": round(float(Ro.median())), "būsena": st, "valandos": f"{hrs[0]:02d}–{hrs[-1] + 1:02d}",
                                  "vėjas_faktas": round(float(Ha.wind_a.mean())), "saulė_faktas": round(float(Ha.sol_a.mean())), "vartojimas_faktas": round(float(Ha.load_a.mean()))}
        # dujos
        g = self.gas; prev = pd.Timestamp(d) - pd.Timedelta(days=1)
        ttf, srmc = float(g.ttf_eur_mwh.asof(prev)), float(g.srmc.asof(prev))
        yr = g.loc[prev - pd.Timedelta(days=365):prev]
        ttf_n, srmc_n = float(yr.ttf_eur_mwh.mean()), float(yr.srmc.mean())
        r = ttf / ttf_n
        gs = "gerokai pigesnės nei įprasta" if r < 0.75 else "pigesnės nei įprasta" if r < 0.9 else "įprastos" if r <= 1.1 else "brangesnės nei įprasta" if r <= 1.33 else "gerokai brangesnės nei įprasta"
        out["dujos"] = {"ttf": round(ttf, 1), "norma_12mėn": round(ttf_n, 1), "santykis": round(r, 2), "būsena": gs, "prieš_metus": round(float(g.ttf_eur_mwh.asof(prev - pd.Timedelta(days=365))), 1)}
        # modelis (mato tik praeitį) ir Shapley prieš sezoninę normą
        m = fit_n(df[df.date < d], nust=self.nust)
        tt = T.reset_index(drop=True); B = R.reset_index(drop=True)
        ti, bi = [], []
        byh = {h: np.flatnonzero(B.hour.to_numpy() == h) for h in range(24)}
        for i, h in enumerate(tt.hour):
            for q in byh.get(h, []): ti.append(i); bi.append(q)
        ti, bi = np.array(ti), np.array(bi)
        tv = {c: tt[c].to_numpy(float) for c in RAW}
        bv = {c: B[c].to_numpy(float) for c in RAW if c not in ("srmc", "cap_def")}
        bv["srmc"] = np.full(len(B), srmc_n); bv["cap_def"] = np.zeros(len(B))
        hour, wk = tt.hour.to_numpy(float)[ti], tt.wknd.to_numpy(float)[ti]
        def f(mask):
            on = dict(zip(NAMES, mask))
            v = {c: np.where(on[OWNER[c]], tv[c][ti], bv[c][bi]) for c in RAW}
            X = np.column_stack([v["load_f"] - v["wind_f"] - v["sol_f"], v["cap_def"], v["r_se4"], v["r_pl"], v["r_fi"], hour, wk])
            return m.predict(X) * v["srmc"]
        n = len(NAMES); masks = list(itertools.product([0, 1], repeat=n)); val = {mk: f(mk) for mk in masks}
        phi = np.zeros((len(ti), n))
        for kk in range(n):
            for mk in masks:
                if mk[kk] == 0:
                    on = tuple(1 if i == kk else b_ for i, b_ in enumerate(mk)); s_ = sum(mk)
                    phi[:, kk] += math.factorial(s_) * math.factorial(n - s_ - 1) / math.factorial(n) * (val[on] - val[mk])
        def per_target(a):                      # vidurkis per normos valandas kiekvienai tikslo valandai, tada per parą
            return float(pd.Series(a).groupby(ti).mean().mean())
        contrib6 = {NAMES[i]: per_target(phi[:, i]) for i in range(n)}
        p_norm = per_target(val[tuple([0] * n)]); p_model = per_target(val[tuple([1] * n)])
        gas_only = tuple(1 if nm == "dujos" else 0 for nm in NAMES)
        p_norm_gas_today = per_target(val[gas_only])
        price = float(T.p.mean())
        # antrasis modelis papildomai žino, kurios jungtys pilnai išnaudotos
        f_c, m_c = feats_c(self.nust)
        mc = fit_n(df[df.date < d], f_c, m_c, nust=self.nust)
        pc_h = mc.predict(T[f_c]) * T.srmc.to_numpy()
        p_c = float(pc_h.mean())
        # kainos kilmė: valandomis, kai LT kaina sutampa su SE4, PL ar FI kaina, imama kaimynės kaina, kitomis – antrojo modelio įvertis
        lt_h = T.p.to_numpy(float)
        nb_h = np.column_stack([T[f"p_{z}"].to_numpy(float) for z in KILME_ZONOS])
        eq = same_price(lt_h[:, None], nb_h) if KILME else np.zeros(nb_h.shape, bool)
        susieta = eq.any(axis=1)
        ps_h = np.where(susieta, np.where(eq, nb_h, 0.0).sum(axis=1) / np.maximum(eq.sum(axis=1), 1), pc_h)
        p_s = float(ps_h.mean())
        if GAS_METHOD == "shapley":
            contrib, scale = dict(contrib6), 1.0
        else:
            # dujos – šiandienos sąlygomis; kiti veiksniai – Shapley esant įprastoms dujoms
            gi = NAMES.index("dujos"); oth = [i for i in range(n) if i != gi]; n5 = len(oth)
            def full_mask(m5):
                z = [0] * n
                for i_, b_ in zip(oth, m5): z[i_] = b_
                return tuple(z)
            phi5 = np.zeros((len(ti), n5))
            for a_ in range(n5):
                for m5 in itertools.product([0, 1], repeat=n5):
                    if m5[a_] == 0:
                        on = list(m5); on[a_] = 1; s_ = sum(m5)
                        phi5[:, a_] += math.factorial(s_) * math.factorial(n5 - s_ - 1) / math.factorial(n5) * (val[full_mask(tuple(on))] - val[full_mask(m5)])
            contrib = {NAMES[oth[a_]]: per_target(phi5[:, a_]) for a_ in range(n5)}
            scale = srmc_n / float(T.srmc.mean())
            contrib["dujos"] = price * (1 - scale)
        apkrova = (p_c - p_model) * scale
        sutapimas = (p_s - p_c) * scale
        kain = contrib["kaimynai"]
        contrib["kaimynai"] = kain + apkrova + sutapimas          # kaimynų kainos ir tai, ar jungtys jas perduoda
        contrib["kita"] = (price - p_s) * scale
        contrib = {k_: contrib[k_] for k_ in ("dujos", "vartojimas", "vėjas", "saulė", "pralaidumai", "kaimynai", "kita")}
        # įprastas kainų intervalas: normos dienų kainos pagal modelį (normalios dujos, neriboti pralaidumai)
        base = pd.DataFrame({"t": ti, "b": bi, "v": val[tuple([0] * n)]})
        base["rdate"] = B.date.to_numpy()[bi]
        sim = base.groupby("rdate").v.mean()
        tr = df[df.date < d]
        e_d = ((tr.p - m.predict(tr[FEATS_N]) * tr.srmc) / tr.srmc).groupby(tr.date).mean()
        e, rng_e = e_d.to_numpy(), np.random.default_rng(0)
        if self.nust["pusamžis_d"]:                                       # naujesnių dienų likučiai sveria tiek pat daugiau, kiek ir mokant modelį
            w_e = laiko_svoriai(e_d.index, self.nust["pusamžis_d"])
            e = e[rng_e.choice(len(e), size=min(300, len(e)), p=w_e / w_e.sum())]
        else:
            e = e[rng_e.integers(len(e), size=min(300, len(e)))]
        sim = pd.Series((sim.to_numpy()[:, None] + e[None, :] * srmc_n).ravel())      # modelio kaina + įprasta likučių sklaida
        st, pct = status(price, sim, W_F)
        out["kaina"] = {"lt": round(price, 1), "norma": round(p_norm, 1), "intervalas": [round(float(np.percentile(sim, 33.3))), round(float(np.percentile(sim, 66.7)))],
                        "norma_su_šiandienos_dujomis": round(p_norm_gas_today, 1), "būsena": st, "min": round(float(T.p.min()), 1), "max": round(float(T.p.max()), 1),
                        "min_val": int(T.hour[T.p.idxmin()]), "max_val": int(T.hour[T.p.idxmax()]), "modelis": round(p_model, 1),
                        "modelis_su_jungtimis": round(p_c, 1), "modelis_su_kilme": round(p_s, 1)}
        out["indėliai"] = {k_: round(v_, 1) for k_, v_ in contrib.items()}
        # kiek šiandien vidutiniškai gauna vėjo ir saulės parkai: valandinė kaina, pasverta pagal gamybos prognozę
        out["gamintojų_kaina"] = {nm: round(float((T.p * T[c_]).sum() / T[c_].sum()), 1) for nm, c_ in (("vėjas", "wind_f"), ("saulė", "sol_f")) if T[c_].sum() > 0}
        out["dujų_metodas"] = GAS_METHOD
        out["modelio_nustatymai"] = self.nust
        out["kaimynų_detalės"] = {"kainos": round(kain, 1), "jungčių_apkrova": round(apkrova, 1), "kainų_sutapimas": round(sutapimas, 1)}
        # kaimynai
        kk_ = self.k[self.kdate == d]
        out["kaimynai"] = {z: round(float(kk_[f"kaina_{z}"].mean()), 1) for z in ("LV", "SE4", "PL", "EE", "FI")}
        out["lt_lv_skiriasi_val"] = int(((kk_.kaina_LT - kk_.kaina_LV).abs() > 0.01).sum())
        Rr = R.groupby("date")[["r_se4", "r_pl", "r_fi"]].mean()
        out["kaimynų_būsena"] = {}
        for z in ("SE4", "PL", "FI"):
            c = f"r_{z.lower()}"; today = float(T[c].mean()); st_, pc_ = status(today, Rr[c], W_F)
            out["kaimynų_būsena"][z] = {"kaina": round(float(T[f"p_{z}"].mean()), 1), "norma_su_šiandienos_dujomis": round(float(Rr[c].median()) * srmc, 1), "būsena": st_, "procentilis": pc_}
        # prekybos grafikai (kitos paros rinka): grynasis importas pagal sieną
        jj = self.j[self.jdate == d]; load = float(x["load_f"])
        imp = {"SE4": float((jj.prekyba_SE4_LT - jj.prekyba_LT_SE4).mean()), "PL": float((jj.prekyba_PL_LT - jj.prekyba_LT_PL).mean()), "LV": float((jj.prekyba_LV_LT - jj.prekyba_LT_LV).mean())}
        out["mainai"] = {z: {"mw": round(v), "proc_vartojimo": round(100 * v / load)} for z, v in imp.items()}
        out["mainai"]["iš_viso"] = {"mw": round(sum(imp.values())), "proc_vartojimo": round(100 * sum(imp.values()) / load)}
        out["mainai"]["maks"] = {"SE4_imp": round(float(jj.prekyba_SE4_LT.max())), "SE4_eksp": round(float(jj.prekyba_LT_SE4.max())), "PL_imp": round(float(jj.prekyba_PL_LT.max())), "PL_eksp": round(float(jj.prekyba_LT_PL.max())), "LV_imp": round(float(jj.prekyba_LV_LT.max())), "LV_eksp": round(float(jj.prekyba_LT_LV.max()))}
        # pralaidumai: Litgrid (nuo 2026-10-08), anksčiau ENTSO-E (siūlomi rinkai); nominalas – 365 d. mediana
        caps = {}
        hist = self.j[(self.jdate < d) & (self.jdate >= d - timedelta(days=365))]
        for name, a, b in (("LT–SE4 (NordBalt)", "SE4", "LT"), ("LT–PL (LitPol)", "PL", "LT"), ("LT–LV", "LV", "LT")):
            e = {}
            for lab, col in (("importas", f"siulomas_{a}_{b}"), ("eksportas", f"siulomas_{b}_{a}")):
                today = jj[col].dropna()
                e[lab] = {"mw": round(float(today.mean())) if len(today) >= 12 else None, "min": round(float(today.min())) if len(today) >= 12 else None,
                          "nominalas": round(float(hist[col].median())), "pask_data": str(self.jdate[self.j[col].notna()].max())}
            caps[name] = e
        if self.np is not None:
            t = self.np[self.np.date == d]
            out["nordpool"] = {f"{r.kryptis} {r.jungtis}": [round(r.mw_mean), round(r.mw_min)] for r in t.groupby(["kryptis", "jungtis"]).mw.agg(mw_mean="mean", mw_min="min").reset_index().itertuples()}
        out["pralaidumai"] = caps
        out["sąlygos"] = {"srmc": round(srmc, 1), "srmc_norma": round(srmc_n, 1), "cap_def": round(float(T.cap_def.mean()))}
        # valandų duomenys jungtims ir „kitai“ paaiškinti
        H24 = pd.DataFrame({"hour": T.hour.to_numpy(), "LT": T.p.to_numpy(), "modelis": ps_h, "sutampa": susieta}, index=T.index)
        for z in ("LV", "EE", "FI", "SE4", "PL"):
            H24[z] = self.k[f"kaina_{z}"].reindex(T.index).to_numpy()
        # kainos kilmė: kiek valandų kaina sutapo su kuria rinka ir kiek valandų ji buvo atskira
        kil = {"paros_val": int(len(T)), "sutampa_val": int(susieta.sum()), "atskira_val": int((~susieta).sum()), "zonos": {}}
        for i_, z in enumerate(KILME_ZONOS):
            if eq[:, i_].any():
                kil["zonos"][z] = {"val": int(eq[:, i_].sum()), "kaina": round(float(nb_h[eq[:, i_], i_].mean()), 1), "lt": round(float(lt_h[eq[:, i_]].mean()), 1)}
        if susieta.any():
            kil["sutampa_kaina"] = round(float(lt_h[susieta].mean()), 1)
        if (~susieta).any():
            kil["atskira_kaina"] = round(float(lt_h[~susieta].mean()), 1)
            kil["atskira_modelis"] = round(float(pc_h[~susieta].mean()), 1)
            kil["atskira_lygu_lv_val"] = int(same_price(lt_h[~susieta], H24.LV.to_numpy(float)[~susieta]).sum())
        out["kainos_kilmė"] = kil
        for c_ in CONG:
            H24[c_] = T[c_].to_numpy()
        out["jungtys_būsena"] = {z: {"eksportas_pilnas_val": int(np.nansum(H24[f"x_{z.lower()}"])), "importas_pilnas_val": int(np.nansum(H24[f"i_{z.lower()}"]))}
                                 for z in ("SE4", "PL", "LV")}
        dlv = (H24.LT - H24.LV).dropna()
        out["lt_lv"] = {"brangiau_val": int((dlv > 0.5).sum()), "pigiau_val": int((dlv < -0.5).sum()), "skirtumas": round(float(dlv.mean()), 1) if len(dlv) else None}
        out["kaimynų_valandos"] = {}
        for z in ("SE4", "PL", "LV", "FI"):
            s_ = H24[z].dropna()
            if len(s_):
                out["kaimynų_valandos"][z] = {"min": round(float(s_.min()), 1), "max": round(float(s_.max()), 1), "max_val": int(H24.hour[s_.idxmax()])}
        kita_v = contrib["kita"]
        if abs(kita_v) >= KITA_RIBA:
            res = np.where(H24.sutampa.to_numpy(), 0.0, (H24.LT - H24.modelis).to_numpy())      # sutapusių valandų skirtumas (≤ 2 %) lango neplečia
            sign = 1 if kita_v > 0 else -1
            tot, a_, b_ = max_window(res, sign)
            day_res = float(np.nansum(res))
            if b_ >= a_ >= 0:
                W = H24.iloc[a_:b_ + 1]
                ex = {"nuo": int(W.hour.iloc[0]), "iki": int(W.hour.iloc[-1]) + 1, "valandų": int(len(W)),
                      "kryptimi_val": int((sign * res > 0).sum()), "paros_val": int(len(res)),
                      "dalis": round(float(tot / abs(day_res)), 2) if day_res else None,
                      "kaina": round(float(W.LT.mean()), 1), "modelis": round(float(W.modelis.mean()), 1)}
                for z in ("LV", "EE", "FI", "SE4", "PL"):
                    if W[z].notna().any():
                        ex[z] = round(float(W[z].mean()), 1)
                ex["lt_lygu_lv_val"] = int(((W.LT - W.LV).abs() <= 0.5).sum())
                for c_ in CONG:
                    ex[c_] = int(np.nansum(W[c_]))
                out["kitos_aiškinimas"] = ex
        # kainos šuoliai (Jono pastaba 2026-11-28): valanda, gerokai brangesnė už aplinkines, ir ką tada rodė rinka
        sp = spikes(H24.sort_index(), T, jj, caps)
        if sp:
            out["šuoliai"] = sp
        # srautai prieš kainų skirtumą (Jono pastaba 2026-12-08)
        af = adverse_flows(H24.sort_index(), jj)
        if af:
            out["prieš_kainą"] = af
        return out


DOW = ["pirmadienis", "antradienis", "trečiadienis", "ketvirtadienis", "penktadienis", "šeštadienis", "sekmadienis"]
def lt(x, nd=0): return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")
REASON = {("dujos", 1): "brangios dujos", ("dujos", -1): "pigesnės dujos", ("vartojimas", 1): "didesnis vartojimas", ("vartojimas", -1): "mažesnis vartojimas",
          ("vėjas", 1): "maža vėjo gamyba", ("vėjas", -1): "didelė vėjo gamyba", ("saulė", 1): "maža saulės gamyba", ("saulė", -1): "didelė saulės gamyba",
          ("pralaidumai", 1): "apriboti tarpsisteminiai pralaidumai", ("pralaidumai", -1): "pralaidumai", ("kita", 1): "kiti veiksniai", ("kita", -1): "kiti veiksniai", ("kaimynai", 1): "brangesnės nei įprasta kaimynų rinkos", ("kaimynai", -1): "pigesnės nei įprasta kaimynų rinkos"}
def cap_status(mw, nominal):
    if mw is None: return "nėra duomenų"
    r = mw / nominal if nominal else 1
    return "atjungta" if r <= 0.05 else "stipriai apribota" if r < 0.5 else "apribota" if r < 0.85 else "neribojama"
def render(S, r):
    d = date.fromisoformat(r["data"]); k = r["kaina"]; c = r["indėliai"]; L = []
    L.append(f"{r['data']}, {DOW[d.weekday()]}")
    L.append(f"KAINA: LT vidutinė {lt(k['lt'],1)} €/MWh (min {lt(k['min'],1)} {k['min_val']} val., max {lt(k['max'],1)} {k['max_val']} val.) – {k['būsena']} šiam laikotarpiui; norma {lt(k['norma'])} €/MWh (įprastai {k['intervalas'][0]}–{k['intervalas'][1]}); su šiandienos dujomis norma būtų {lt(k['norma_su_šiandienos_dujomis'])}")
    n = r["kaimynai"]; L.append(f"KAIMYNAI: LV {lt(n['LV'],1)}, SE4 {lt(n['SE4'],1)}, PL {lt(n['PL'],1)}, EE {lt(n['EE'],1)}, FI {lt(n['FI'],1)}; LT≠LV {r['lt_lv_skiriasi_val']} val.")
    kb = r.get("kaimynų_būsena", {}); L.append("   kaimynai pagal sezoną ir dujas: " + "; ".join(f"{z} {lt(v['kaina'],1)} – {v['būsena']} (norma {lt(v['norma_su_šiandienos_dujomis'])})" for z, v in kb.items()))
    for key, lab in (("vartojimas", "VARTOJIMAS"), ("vėjas", "VĖJAS"), ("saulė", "SAULĖ")):
        v = r[key]; extra = f"{v['procentilis']} procentilis" if v.get("procentilis") is not None else f"{v['nuokrypis_proc']:+.1f} % nuo normos"
        L.append(f"{lab}: {lt(v['mw'])} MW – {v['būsena']} (norma {lt(v['norma'])} MW, įprastai {v['intervalas'][0]}–{v['intervalas'][1]}; {extra})")
    if "kita_gamyba" in r:
        o = r["kita_gamyba"]; L.append(f"KITA GAMYBA (faktas {o['valandos']} val.): {lt(o['mw'])} MW – {o['būsena']} (norma {lt(o['norma'])})")
    g = r["dujos"]; L.append(f"DUJOS: TTF {lt(g['ttf'],1)} €/MWh – {g['būsena']} (12 mėn. vidurkis {lt(g['norma_12mėn'],1)}, prieš metus {lt(g['prieš_metus'],1)})")
    # pralaidumai
    np_ = r.get("nordpool") or {}
    parts = []
    for name, key, nom in (("LT–SE4", "SE4_NB", (700, 700)), ("LT–PL", "PL_LP", (r["pralaidumai"]["LT–PL (LitPol)"]["importas"]["nominalas"], r["pralaidumai"]["LT–PL (LitPol)"]["eksportas"]["nominalas"])), ("LT–LV", "LV", (r["pralaidumai"]["LT–LV"]["importas"]["nominalas"], r["pralaidumai"]["LT–LV"]["eksportas"]["nominalas"]))):
        full = {"LT–SE4": "LT–SE4 (NordBalt)", "LT–PL": "LT–PL (LitPol)", "LT–LV": "LT–LV"}[name]
        imp = np_.get(f"importas {key}", [r["pralaidumai"][full]["importas"]["mw"], r["pralaidumai"][full]["importas"]["min"]])
        exp = np_.get(f"eksportas {key}", [r["pralaidumai"][full]["eksportas"]["mw"], r["pralaidumai"][full]["eksportas"]["min"]])
        st_i, st_e = cap_status(imp[0], nom[0]), cap_status(exp[0], nom[1])
        st = st_i if st_i == st_e else f"importas – {st_i}, eksportas – {st_e}"
        parts.append(f"{name} {imp[0]}/{exp[0]} MW (min {imp[1]}/{exp[1]}; įprastai {nom[0]}/{nom[1]}) – {st}")
    L.append("PRALAIDUMAI (importas/eksportas): " + "; ".join(parts))
    m = r["mainai"]
    def flow(z, name): 
        v = m[z]; return f"{name} {'importas' if v['mw'] >= 0 else 'eksportas'} {lt(abs(v['mw']))} MW ({abs(v['proc_vartojimo'])} % vartojimo)"
    t = m["iš_viso"]; L.append(f"MAINAI (prekybos grafikas): grynasis {'importas' if t['mw'] >= 0 else 'eksportas'} {lt(abs(t['mw']))} MW = {abs(t['proc_vartojimo'])} % vartojimo; " + "; ".join(flow(z, nm) for z, nm in (("LV", "Latvija"), ("SE4", "Švedija"), ("PL", "Lenkija"))))
    # išvada
    tot = sum(abs(v) for v in c.values()); thr = max(8, 0.12 * tot)
    up = sorted([(v, f) for f, v in c.items() if v >= thr], reverse=True); dn = sorted([(v, f) for f, v in c.items() if v <= -thr])
    def ph(lst): return ", ".join(f"{REASON[(f, 1 if v > 0 else -1)]} ({v:+.0f} €/MWh)" for v, f in lst)
    diff = k["lt"] - k["norma"]
    s = f"IŠVADA: kaina {lt(k['lt'])} €/MWh, {k['būsena']} ({diff:+.0f} €/MWh nuo normos {lt(k['norma'])})."
    if up: s += f" Kainą kelia: {ph(up)}."
    if dn: s += f" Kainą mažina: {ph(dn)}."
    L.append(s)
    L.append("   indėliai: " + ", ".join(f"{f} {v:+.1f}" for f, v in c.items()) + f" | modelis {k['modelis']}, ref. dienų {r['ref_dienų']}")
    kd, kl = r.get("kaimynų_detalės") or {}, r.get("kainos_kilmė")
    if kl:
        zs = "; ".join(f"{z} {x['val']} val. ({lt(x['kaina'],1)} €/MWh)" for z, x in kl["zonos"].items()) or "–"
        sep = f"; atskira kaina {kl['atskira_val']} val.: {lt(kl['atskira_kaina'],1)} €/MWh, modelis {lt(kl['atskira_modelis'],1)}, LT=LV {kl['atskira_lygu_lv_val']} val." if kl["atskira_val"] else ""
        L.append(f"KAINOS KILMĖ: kaina sutapo su kaimynės kaina {kl['sutampa_val']} iš {kl['paros_val']} val. – {zs}{sep}")
        L.append(f"   kaimynų rinkos: kainos {kd.get('kainos', 0):+.1f}, jungčių apkrova {kd.get('jungčių_apkrova', 0):+.1f}, kainų sutapimas {kd.get('kainų_sutapimas', 0):+.1f}"
                 f" | modelis su jungtimis {k['modelis_su_jungtimis']}, su kainos kilme {k.get('modelis_su_kilme')}")
    for e in r.get("šuoliai") or []:
        imp = "; ".join(f"{z} {x['srautas']}/{x['pralaidumas']} MW{' pilna' if x['pilna'] else ''} (aplink {x['aplink']}, nom. {x['nominalas']})" for z, x in e["importas"].items())
        L.append(f"ŠUOLIS {e['nuo']}–{e['iki']} val.: {lt(e['kaina'],1)} €/MWh {e['val']} val. (aplink {lt(e['aplink'],1)}, ×{e['kartai']}); "
                 f"kaimynai {e['kaimynai']}, jų šuoliai {e['kaimynų_šuoliai'] or '–'}; importas: {imp}; "
                 f"vartojimas {e['vartojimas']}, vėjas {e['vėjas']}, saulė {e['saulė']}")
    return "\n".join(L)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    S = Situation()
    for ds in args or [max(S.df["date"]).isoformat()]:
        r = S.explain(date.fromisoformat(ds))
        if r is None:
            print(f"{ds}: nepakanka duomenų", file=sys.stderr)
            continue
        print(json.dumps(r, ensure_ascii=False, indent=1) if "--json" in sys.argv else render(S, r))
        print()


if __name__ == "__main__":
    main()
