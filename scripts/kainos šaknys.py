#!/usr/bin/env python3
"""
Kainos šaknys — MB Enerconsult
===============================
Savaitės apžvalgos blokas „Kas lėmė kaimynų kainas“ (tik savaitinei ataskaitai, kasdienėje jo nėra):

  1. grandinė  – iš kurios rinkos „atėjo“ LT kaina (valandų dalys) ir su kuo sutapo Švedijos SE4 kaina;
  2. šaknys    – penki veiksniai už kaimynų kainų: reikšmė per savaitę, įprasta šiuo metų laiku, poveikio kryptis
                 (kelia / mažina / neutralu; €/MWh nerodomi – žr. claude/kaimynų-rinkų-įtaka.md);
  3. pastabos  – tik kai kas nors neįprasta (jungtis be srauto, kainų atotrūkis Švedijos šiaurėje, Pietų Norvegijos importas);
  4. išvada    – du trys sakiniai.

Duomenys:
  data/istorija/…                 LT ir kaimynų valandinės kainos, prekybos grafikai, pralaidumai (su kasdieniais papildymais)
  data/istorija/šiaurė/…          Šiaurės šalių ir žemyno kainos, gamyba, vartojimas, srautai, rezervuarai
  data/istorija/šiaurė/papildymai/…  savaitiniai papildymai („šiaurės rinkų istorija.py --papildymas“)

Rezultatas: data/savaitė/kainos-šaknys.json (laukas „data“ – apžvalgos pirmadienis; blokas rodomas tik jam sutapus).
Laiško blokas – funkcija mail_block(A, d) (A – modulis ataskaita.py; kalba pagal A.LANG).

Naudojimas:
  python "scripts/kainos šaknys.py"                      # šios savaitės pirmadienis (Vilniaus laiku) → praėjusi savaitė
  python "scripts/kainos šaknys.py" 2026-12-14 [--iki 2026-12-13] [--data kitas/aplankas] [--tekstas]
"""

import importlib.util
import json
import os
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
VLN = ZoneInfo("Europe/Vilnius")
NB = "\u00a0"
MINUS = "\u2212"

FULL = 0.95            # jungtis laikoma pilna, kai prekybos grafikas ≥ 95 % pralaidumo (kaip savaitės apžvalgoje)
TOL = 0.02             # kainos „sutampa“, kai skiriasi ne daugiau kaip 2 % (arba 0,5 €/MWh)
FLOOR = 0.5
SEASON = 15            # normos langas: to paties metų laiko ±15 d.
MIN_DAYS = 4           # mažiau dienų su duomenimis – veiksnys nerodomas
NORD = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI"]

TITLE = {"lt": "Kas lėmė kaimynų kainas", "en": "What drove neighbouring prices"}
CAPTION = {"lt": "kainos šaknys: žemynas ir Šiaurės šalys; savaitės vidurkiai, įprasta – šio metų laiko mediana",
           "en": "price roots: the continent and the Nordics; weekly averages, usual – the median for this time of year"}

FACTORS = [
    dict(key="de_res", unit="GW", lowers=True, d=1,
         lt="Vokietijos vėjas ir saulė", en="German wind and solar",
         chg_lt="Vokietijos vėjo ir saulės gamyba", chg_en="German wind and solar output",
         raise_lt="maža Vokietijos vėjo bei saulės gamyba", lower_lt="didelė Vokietijos vėjo bei saulės gamyba",
         raise_en="low German wind and solar output", lower_en="high German wind and solar output"),
    dict(key="rez_pN", unit="%", lowers=True, d=0,
         lt="Pietų Norvegijos rezervuarai", en="Southern Norway reservoirs",
         raise_lt="žemi Pietų Norvegijos rezervuarai", lower_lt="pilnesni nei įprasta Pietų Norvegijos rezervuarai",
         raise_en="low reservoirs in southern Norway", lower_en="fuller than usual reservoirs in southern Norway",
         record_lt="rekordiškai žemi Pietų Norvegijos rezervuarai", record_en="record-low reservoirs in southern Norway"),
    dict(key="nuc", unit="GW", lowers=True, d=1,
         lt="Branduolinės (Švedija, Suomija)", en="Nuclear (Sweden, Finland)",
         chg_lt="Švedijos ir Suomijos branduolinių elektrinių gamyba", chg_en="Swedish and Finnish nuclear output",
         raise_lt="mažesnė branduolinių elektrinių gamyba", lower_lt="didesnė branduolinių elektrinių gamyba",
         raise_en="lower nuclear output", lower_en="higher nuclear output"),
    dict(key="wind_n", unit="GW", lowers=True, d=1,
         lt="Šiaurės šalių vėjas", en="Nordic wind",
         chg_lt="Šiaurės šalių vėjo gamyba", chg_en="Nordic wind output",
         raise_lt="silpnas Šiaurės šalių vėjas", lower_lt="stiprus Šiaurės šalių vėjas",
         raise_en="weak Nordic wind", lower_en="strong Nordic wind"),
    dict(key="load_n", unit="GW", lowers=False, d=1,
         lt="Šiaurės šalių vartojimas", en="Nordic consumption",
         chg_lt="Šiaurės šalių vartojimas", chg_en="Nordic consumption",
         raise_lt="didesnis Šiaurės šalių vartojimas", lower_lt="mažesnis Šiaurės šalių vartojimas",
         raise_en="higher Nordic consumption", lower_en="lower Nordic consumption"),
]

SOURCES = {       # LT kainos kilmė
    "SE4": dict(lt="Švedijos SE4 kaina", en="the Swedish SE4 price", zone="SE4"),
    "PL": dict(lt="Lenkijos kaina", en="the Polish price", zone="PL"),
    "FI": dict(lt="Suomijos kaina, atėjusi per Estiją bei Latviją", en="the Finnish price via Estonia and Latvia", zone="FI"),
    "Baltija": dict(lt="bendra Baltijos šalių kaina", en="the common Baltic price", zone=None),
    "LT": dict(lt="atskira Lietuvos kaina (visos jungtys pilnos)", en="a separate Lithuanian price (all interconnectors full)", zone=None),
}

LINKS = [        # jungtys, kurių dienos be srauto minimos pastabose (svarbiausios Lietuvai – pirmos)
    ("NordBalt", "SE4", "LT", "Švedija–Lietuva", "Sweden–Lithuania"),
    ("EstLink", "FI", "EE", "Suomija–Estija", "Finland–Estonia"),
    ("SwePol", "SE4", "PL", "Švedija–Lenkija", "Sweden–Poland"),
    ("Baltic Cable", "SE4", "DE", "Švedija–Vokietija", "Sweden–Germany"),
    ("NordLink", "NO2", "DE", "Norvegija–Vokietija", "Norway–Germany"),
    ("NSL", "NO2", "GB", "Norvegija–Didžioji Britanija", "Norway–Great Britain"),
    ("NorNed", "NO2", "NL", "Norvegija–Nyderlandai", "Norway–Netherlands"),
    ("Fenno-Skan", "SE3", "FI", "Švedija–Suomija", "Sweden–Finland"),
]


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ─── skaičiai ir tekstai ─────────────────────────────────────────────────────

def fmt(x: float, d: int = 1, lang: str = "lt") -> str:
    r = round(float(x), d)
    s = f"{abs(r):,.{d}f}"
    if lang != "en":
        s = s.replace(",", " ").replace(".", ",").replace(" ", NB)
    return (MINUS if r < 0 else "") + s


def join_lt(items: list[str]) -> str:
    """„a, b ir c“ – prieš vienintelį „ir“ kablelio nėra."""
    items = [i for i in items if i]
    return "".join(items) if len(items) <= 1 else ", ".join(items[:-1]) + " ir " + items[-1]


def join_en(items: list[str]) -> str:
    """“a, b and c” – be kablelio prieš „and“."""
    items = [i for i in items if i]
    return "".join(items) if len(items) <= 1 else ", ".join(items[:-1]) + " and " + items[-1]


def cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def near(a, b, tol: float = TOL):
    return (a - b).abs() <= np.maximum(FLOOR, tol * np.maximum(a.abs(), b.abs()))


# ─── duomenys ────────────────────────────────────────────────────────────────

def _read_north(data_dir: str, name: str, index: str) -> pd.DataFrame:
    """Šiaurės rinkų failas ir savaitiniai papildymai (papildymų reikšmės naujesnės – joms pirmenybė)."""
    base = os.path.join(data_dir, "istorija", "šiaurė")
    df = pd.read_csv(os.path.join(base, name), parse_dates=[index]).set_index(index)
    pap = os.path.join(base, "papildymai", name.replace(".csv.gz", ".csv"))
    if os.path.exists(pap):
        extra = pd.read_csv(pap, parse_dates=[index]).set_index(index)
        if len(extra):
            df = extra.combine_first(df)
    return df.sort_index()


class Data:
    def __init__(self, data_dir: str):
        self.dir = data_dir
        kv = _load("kv", "kainos veiksniai.py")
        kv.HIST_DIR = os.path.join(data_dir, "istorija")
        k, j = kv._read("kainos.csv.gz"), kv._read("jungtys.csv.gz")
        H = pd.DataFrame(index=k.index)
        for z in ("LT", "LV", "EE", "FI"):          # ENTSO-E spragos pildomos Elering reikšmėmis
            H[z] = k[f"kaina_{z}"].fillna(k[f"elering_{z}"]) if f"elering_{z}" in k else k[f"kaina_{z}"]
        H["SE4"], H["PL"] = k["kaina_SE4"], k["kaina_PL"]
        for c in ("prekyba_LT_SE4", "prekyba_SE4_LT", "siulomas_LT_SE4", "siulomas_SE4_LT"):
            H[c] = j[c].reindex(H.index) if c in j else np.nan
        H = H[~H.index.duplicated()]
        H["date"] = H.index.tz_convert(VLN).date
        self.H = H
        P = _read_north(data_dir, "kainos.csv.gz", "utc")
        P.columns = [c.replace("kaina_", "") for c in P.columns]
        P.index = P.index.tz_localize("UTC")
        P["date"] = P.index.tz_convert(VLN).date
        self.P = P
        self.par = _read_north(data_dir, "paros.csv.gz", "data")
        self.flows = _read_north(data_dir, "srautai.csv.gz", "data")
        self.rez = _read_north(data_dir, "rezervuarai.csv", "data")

    # paros eilutės veiksniams (MW)
    def series(self) -> pd.DataFrame:
        p = self.par
        f = pd.DataFrame(index=p.index)
        f["de_res"] = p[["gamyba_DE_B16", "gamyba_DE_B18", "gamyba_DE_B19"]].sum(axis=1, min_count=3)
        wc = [c for c in (f"gamyba_{z}_B19" for z in NORD) if c in p.columns]
        f["wind_n"] = p[wc].sum(axis=1, min_count=len(wc))
        lc = [f"apkrova_{z}" for z in NORD]
        f["load_n"] = p[lc].sum(axis=1, min_count=len(lc))
        f["nuc"] = p["gamyba_SE3_B14"] + p["gamyba_FI_B14"]
        f["de_load"] = p["apkrova_DE"]
        return f

    def srmc(self) -> pd.Series:
        """Dujinės elektrinės savikaina (€/MWh) pagal išvakarių TTF ir ATL – tik jautrumų skaičiavimui."""
        ist = os.path.join(self.dir, "istorija")
        g = pd.concat([pd.read_csv(os.path.join(ist, n), parse_dates=["data"]).set_index("data")
                       for n in ("dienos-ilga.csv", "dienos.csv") if os.path.exists(os.path.join(ist, n))])
        g = g[~g.index.duplicated(keep="last")].sort_index().resample("1D").last().ffill()
        return (g.ttf_eur_mwh / 0.55 + g.eua_eur_t * 0.202 / 0.55 + 3).shift(1)


# ─── LT kainos kilmė ─────────────────────────────────────────────────────────

def origin(H: pd.DataFrame) -> pd.DataFrame:
    """Kiekvienai valandai – iš kurios rinkos „atėjo“ LT kaina (dalys sumuojasi į 1).
    Pirmenybė išorinėms rinkoms: SE4 (NordBalt nepilna) ir Lenkijai (kainos sutampa); tada Suomija per
    Estiją ir Latviją, bendra Baltijos kaina, atskira LT kaina."""
    exp_c, imp_c = H.siulomas_LT_SE4.where(H.siulomas_LT_SE4 > 0), H.siulomas_SE4_LT.where(H.siulomas_SE4_LT > 0)
    load = pd.concat([H.prekyba_LT_SE4 / exp_c, H.prekyba_SE4_LT / imp_c], axis=1).max(axis=1)
    off = (H.siulomas_LT_SE4.fillna(0) <= 0) & (H.siulomas_SE4_LT.fillna(0) <= 0) & H.siulomas_SE4_LT.notna()
    eq_se = ((load < FULL) & ~off).where(load.notna() | off, near(H.LT, H.SE4)).astype(bool)
    eq_pl, eq_lv = near(H.LT, H.PL), near(H.LT, H.LV)
    eq_ee, eq_fi = near(H.LV, H.EE), near(H.EE, H.FI)
    out = pd.DataFrame(0.0, index=H.index, columns=list(SOURCES))
    n_ext = eq_se.astype(int) + eq_pl.astype(int)
    out.loc[eq_se, "SE4"] = 1 / n_ext[eq_se]
    out.loc[eq_pl, "PL"] = 1 / n_ext[eq_pl]
    rest = n_ext == 0
    fi = rest & eq_lv & eq_ee & eq_fi
    out.loc[fi, "FI"] = 1.0
    out.loc[rest & eq_lv & ~fi, "Baltija"] = 1.0
    out.loc[rest & ~eq_lv, "LT"] = 1.0
    return out[H.LT.notna()]


# ─── normos ──────────────────────────────────────────────────────────────────

def _scale(x: pd.Series, kind: str) -> pd.Series:
    """Mastelis, kad skirtingų metų reikšmės būtų palyginamos augant įrengtajai galiai:
    ankstesniems metams – tų metų vidurkis, einamiesiems – slenkantis 365 d. vidurkis;
    branduolinėms elektrinėms – didžiausia 730 d. paros gamyba (veikianti galia)."""
    if kind == "max":
        return x.rolling(730, min_periods=30).max()
    yr = x.groupby(x.index.year).transform("mean")
    tr = x.rolling(365, min_periods=300).mean().shift(1)
    return yr.where(x.index.year < x.index.year.max(), tr)


def factor_norm(x: pd.Series, kind: str, start: date, end: date) -> dict | None:
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    cur = x.loc[a:b].dropna()
    if len(cur) < MIN_DAYS:
        return None
    sc = _scale(x, kind)
    idx = x / sc
    roll = idx.rolling(7, min_periods=6).mean()
    ref = roll[(roll.index.year < a.year) & (roll.index < a)].dropna()
    dd = np.abs(((ref.index.dayofyear - b.dayofyear + 183) % 366) - 183)
    ref = ref[dd <= SEASON]
    s_now = sc.loc[:b].dropna()
    if len(ref) < 20 or not len(s_now):
        return None
    k = float(s_now.iloc[-1])
    q = ref.quantile([.10, .33, .50, .67, .90]) * k
    prev = x.loc[a - pd.Timedelta(days=7):b - pd.Timedelta(days=7)].dropna()
    wk = (idx.rolling(7, min_periods=6).mean() * k)
    step = (wk - wk.shift(7)).dropna()
    return dict(val=float(cur.mean()), prev=float(prev.mean()) if len(prev) >= MIN_DAYS else None, norm=float(q[.50]),
                p10=float(q[.10]), p33=float(q[.33]), p67=float(q[.67]), p90=float(q[.90]),
                days=int(len(cur)), sd_step=float(step.std()) if len(step) > 50 else None)


def reservoir_norm(rez: pd.DataFrame, cols: list[str], end: date) -> dict | None:
    s = rez[cols].sum(axis=1, min_count=len(cols)).dropna()
    cur = s.loc[:pd.Timestamp(end)]
    if not len(cur) or (pd.Timestamp(end) - cur.index.max()).days > 20:
        return None
    last, v, capacity = cur.index.max(), float(cur.iloc[-1]), float(s.max())
    wk = pd.Series(s.index.isocalendar().week.astype(int).clip(upper=52).values, index=s.index)
    w0 = int(min(last.isocalendar().week, 52))
    dw = np.abs(((wk - w0 + 26) % 52) - 26)
    old = s.index.year < last.year
    ref, same = s[(dw <= 1) & old], s[(wk == w0) & old]
    if len(same) < 5:
        return None
    pc = lambda t: float(t) / capacity * 100
    return dict(val=pc(v), norm=pc(same.median()), p10=pc(ref.quantile(.10)), p33=pc(ref.quantile(.33)), p67=pc(ref.quantile(.67)),
                p90=pc(ref.quantile(.90)), twh=v / 1000, norm_twh=float(same.median()) / 1000, date=last.date().isoformat(),
                record_low=bool(v < same.min()), record_high=bool(v > same.max()), since=int((s.index.min() + pd.Timedelta(days=6)).year), prev=None, days=7, sd_step=None)


def direction(v: dict, lowers: bool) -> tuple[str, bool]:
    """Poveikio kryptis pagal vietą to paties metų laiko pasiskirstyme: už P33–P67 ribų – kelia arba mažina; už P10–P90 – stipriai."""
    if v["val"] > v["p67"]:
        d = "mažina" if lowers else "kelia"
    elif v["val"] < v["p33"]:
        d = "kelia" if lowers else "mažina"
    else:
        return "neutralu", False
    return d, bool(v["val"] > v["p90"] or v["val"] < v["p10"])


def sensitivities(D: "Data", S: pd.DataFrame, before: date) -> dict:
    """SE4 savaitės kainos pokyčio jautrumas veiksnių pokyčiams (€/MWh vienam MW) – iš visų ankstesnių pilnų savaičių
    (pirmadienis–sekmadienis). Naudojama tik pagrindiniam savaitės pokyčiui parinkti; €/MWh ataskaitoje nerodomi.
    Netikėto ženklo koeficientas laikomas nežinomu (0)."""
    keys = ["de_res", "nuc", "wind_n", "load_n"]
    sign = {"de_res": -1, "nuc": -1, "wind_n": -1, "load_n": 1}
    p = D.P.groupby("date").SE4.agg(["mean", "count"])
    p = p["mean"].where(p["count"] >= 20)
    p.index = pd.to_datetime(p.index)
    X = S[keys + ["de_load"]].join(D.srmc().rename("srmc"), how="left").join(p.rename("p"), how="inner")
    X = X[X.index < pd.Timestamp(before)]
    w = X.resample("W-SUN").mean()[X.p.resample("W-SUN").count() >= 6]
    d = w.diff().dropna()
    if len(d) < 60:
        return {}
    A_ = np.column_stack([d[keys + ["de_load", "srmc"]].values, np.ones(len(d))])
    b, *_ = np.linalg.lstsq(A_, d.p.values, rcond=None)
    return {k: (float(v) if v * sign[k] > 0 else 0.0) for k, v in zip(keys, b)}


# ─── savaitė ─────────────────────────────────────────────────────────────────

def build(data_dir: str, monday: date, iki: date | None = None) -> dict:
    D = Data(data_dir)
    start, end_full = monday - timedelta(days=7), monday - timedelta(days=1)
    have = sorted(d for d, n in D.H.groupby("date").LT.count().items() if n >= 20)
    last = max([d for d in have if d <= end_full], default=None)
    if iki and last:
        last = min(last, iki)
    end = last or end_full
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    prev_days = [d - timedelta(days=7) for d in days]
    W, Pv = D.H[D.H.date.isin(days)], D.H[D.H.date.isin(prev_days)]
    out = dict(data=monday.isoformat(), savaitė=dict(nuo=start.isoformat(), iki=end.isoformat(), pilna=bool(end >= end_full)),
               pavadinimas_lt=TITLE["lt"], pavadinimas_en=TITLE["en"], paantraštė_lt=CAPTION["lt"], paantraštė_en=CAPTION["en"])
    if len(W) < 24 * MIN_DAYS:
        out["klaida"] = "per mažai LT kainų duomenų"
        return out

    # 1) grandinė
    o, op = origin(W), origin(Pv)
    share = (o.mean() * 100).round(0)
    lt_now, lt_prev = float(W.LT.mean()), float(Pv.LT.mean()) if len(Pv) else None
    NP, NPp = D.P[D.P.date.isin(days)], D.P[D.P.date.isin(prev_days)]
    zp = {z: (float(NP[z].mean()) if z in NP and NP[z].notna().sum() >= 24 * MIN_DAYS else None)
          for z in ("SE4", "SE3", "SE2", "DK2", "DE", "NO2", "PL", "FI")}
    zpp = {z: (float(NPp[z].mean()) if z in NPp and NPp[z].notna().sum() >= 24 * MIN_DAYS else None) for z in zp}
    x = NP.dropna(subset=["SE4", "DK2", "DE", "SE3"])
    coup = None
    if len(x) >= 24 * MIN_DAYS:
        cont, mid = near(x.SE4, x.DK2) | near(x.SE4, x.DE), near(x.SE4, x.SE3)
        coup = dict(žemynas=round(float(cont.mean() * 100)), DK2=round(float(near(x.SE4, x.DK2).mean() * 100)),
                    DE=round(float(near(x.SE4, x.DE).mean() * 100)), SE3=round(float(mid.mean() * 100)),
                    tik_SE3=round(float((mid & ~cont).mean() * 100)))
        # trys dalys be persidengimo: žemynas (ir valandos, kai sutampa viskas), tik SE3, atskira SE4 kaina
        coup["tik_SE3"] = min(coup["tik_SE3"], 100 - coup["žemynas"])
        coup["atskira"] = 100 - coup["žemynas"] - coup["tik_SE3"]
    chain = dict(lt=dict(kaina=round(lt_now, 1), ankstesnė=round(lt_prev, 1) if lt_prev is not None else None),
                 kilmė={k: int(share[k]) for k in SOURCES}, kilmė_ankstesnė={k: int(round(v)) for k, v in (op.mean() * 100).items()} if len(op) else None,
                 kainos={z: (round(v, 1) if v is not None else None) for z, v in zp.items()},
                 kainos_ankstesnės={z: (round(v, 1) if v is not None else None) for z, v in zpp.items()}, se4_sutampa=coup)
    for lang in ("lt", "en"):
        chain[f"tekstas_{lang}"] = chain_text(chain, W, lang)
    out["grandinė"] = chain

    # 2) šaknys
    S = D.series()
    beta = sensitivities(D, S, start)
    rows = []
    for F in FACTORS:
        if F["key"] == "rez_pN":
            v = reservoir_norm(D.rez, ["rez_NO1", "rez_NO2", "rez_NO5"], end)
            k = 1.0
        else:
            v = factor_norm(S[F["key"]], "max" if F["key"] == "nuc" else "mean", start, end)
            k = 1e-3
        if v is None:
            rows.append(dict(raktas=F["key"], pavadinimas_lt=F["lt"], pavadinimas_en=F["en"], rodyti=False))
            continue
        d, strong = direction(v, F["lowers"])
        r = dict(raktas=F["key"], pavadinimas_lt=F["lt"], pavadinimas_en=F["en"], vnt=F["unit"], skaitmenys=F["d"], rodyti=True,
                 reikšmė=round(v["val"] * k, 3), ankstesnė=round(v["prev"] * k, 3) if v.get("prev") is not None else None,
                 įprasta=round(v["norm"] * k, 3), p10=round(v["p10"] * k, 3), p33=round(v["p33"] * k, 3), p67=round(v["p67"] * k, 3),
                 p90=round(v["p90"] * k, 3), dienų=v["days"], poveikis=d, stipru=strong)
        if F["key"] == "rez_pN":
            r.update(twh=round(v["twh"], 1), įprasta_twh=round(v["norm_twh"], 1), duomenų_data=v["date"], rekordas=v["record_low"], nuo_metų=v["since"])
        elif v.get("prev") is not None and beta.get(F["key"]):
            # apytikslis savaitės pokyčio poveikis SE4 kainai, €/MWh – tik veiksniui parinkti, ataskaitoje nerodomas
            r["pokyčio_įvertis"] = round(beta[F["key"]] * (v["val"] - v["prev"]), 1)
        rows.append(r)
    out["šaknys"] = rows

    # 3) pastabos
    notes = build_notes(D, start, end, zp)
    out["pastabos_lt"], out["pastabos_en"] = [n[0] for n in notes], [n[1] for n in notes]

    # 4) išvada (savaitės pokytis) ir lygio sakiniai (laiške nerodomi – tą patį rodo lentelė)
    for lang in ("lt", "en"):
        out[f"išvada_{lang}"], out[f"lygis_{lang}"] = conclusion(out, zp, zpp, lang)
    rz = next((r for r in rows if r["raktas"] == "rez_pN" and r.get("rodyti")), None)
    out["išnašos_lt"], out["išnašos_en"] = [], []
    if rz and date.fromisoformat(rz["duomenų_data"]) < start:
        dd_ = date.fromisoformat(rz["duomenų_data"])
        out["išnašos_lt"].append(f"Rezervuarų lygis – {dd_.month:02d}-{dd_.day:02d} prasidėjusios savaitės (naujesnių duomenų nėra).")
        out["išnašos_en"].append(f"Reservoir level is for the week starting {dd_.day:02d}.{dd_.month:02d} (no newer data).")
    out["duomenys"] = dict(lt_kainos_iki=end.isoformat(),
                           šiaurės_kainos_iki=str(max(NP.date)) if len(NP) else None,
                           paros_iki=str(D.par.index.max().date()), srautai_iki=str(D.flows.index.max().date()),
                           rezervuarai_iki=str(D.rez.index.max().date()))
    return out


def chain_text(chain: dict, W: pd.DataFrame, lang: str) -> list[str]:
    L = lang
    eur = "€/MWh"
    sh = sorted(((v, k) for k, v in chain["kilmė"].items() if v >= 5), reverse=True)
    parts = []
    for i, (v, k) in enumerate(sh):
        name = SOURCES[k][L]
        z = SOURCES[k]["zone"]
        price = f" ({fmt(W[z].mean(), 0, L)}{NB}{eur})" if z and z in W and W[z].notna().any() else ""
        if i == 0:
            parts.append((f"LT kainą {v}{NB}% valandų lėmė {name}{price}" if L == "lt"
                          else f"For {v}% of hours the Lithuanian price was set by {name}{price}"))
        else:
            parts.append(f"{v}{NB}% – {name}{price}" if L == "lt" else f"{v}% – {name}{price}")
    s1 = ", ".join(parts) + "."
    out = [s1]
    c, kz = chain.get("se4_sutampa"), chain["kainos"]
    if c and kz.get("DK2") is not None and kz.get("DE") is not None and kz.get("SE3") is not None:
        # dalys nepersidengia: valandos, kai SE4 sutapo ir su žemynu, ir su SE3, priskiriamos žemynui
        only, own, se3 = c.get("tik_SE3", 0), c.get("atskira", 0), f"{fmt(kz['SE3'], 0, L)}{NB}{eur}"
        if L == "lt":
            s = (f"SE4 kaina {c['žemynas']}{NB}% valandų sutapo su Rytų Danijos arba Vokietijos kaina "
                 f"({fmt(kz['DK2'], 0)} ir {fmt(kz['DE'], 0)}{NB}{eur})")
            if only >= 1:
                s += f", {only}{NB}% – tik su vidurio Švedijos SE3 kaina ({se3})" + (f", {own}{NB}% valandų buvo atskira" if own >= 1 else "")
            elif own >= 1:
                s += f", likusias {own}{NB}% valandų buvo atskira – nesutapo nei su jomis, nei su vidurio Švedijos SE3 kaina ({se3})"
        else:
            s = (f"The SE4 price matched the eastern Danish or German price for {c['žemynas']}% of hours "
                 f"({fmt(kz['DK2'], 0, L)} and {fmt(kz['DE'], 0, L)}{NB}{eur})")
            if only >= 1:
                s += f", the central Swedish SE3 price alone for {only}% ({se3})" + (f" and stood apart for {own}%" if own >= 1 else "")
            elif own >= 1:
                s += f" and stood apart for the remaining {own}%, matching neither them nor the central Swedish SE3 price ({se3})"
        out.append(s + ".")
    return out


GAP_SE = 60.0          # €/MWh: tokio SE3 ir SE2 savaitės kainų skirtumo nuo 2024 m. būta ~8 % savaičių
LT_LINKS = ("NordBalt", "EstLink")


def build_notes(D: Data, start: date, end: date, zp: dict) -> list[tuple[str, str]]:
    """Pastabos – tik kai kas nors neįprasta; ne daugiau kaip dvi. Eilė: Lietuvai svarbiausios jungtys,
    kainų atotrūkis Švedijoje, Pietų Norvegijos importas, kitų jungčių naujai prasidėję laikotarpiai be srauto."""
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    f, fp = D.flows.loc[a:b], D.flows.loc[a - pd.Timedelta(days=7):a - pd.Timedelta(days=1)]

    def idle(frame, x, y) -> int:
        cx, cy = f"srautas_{x}_{y}", f"srautas_{y}_{x}"
        if cx not in frame or cy not in frame:
            return 0
        return int(((frame[cx].abs() + frame[cy].abs()).dropna() < 10).sum())

    first, later = [], []
    for name, x, y, lt, en in LINKS:
        n = idle(f, x, y)
        note = (f"Jungtimi {name} ({lt}) elektra netekėjo {n}{NB}d.", f"No power flowed over {name} ({en}) on {n} days.")
        if name in LT_LINKS:
            if n >= 2:
                first.append(note)
        elif n >= 3 and idle(fp, x, y) < 3:          # kitos jungtys – tik pirmą savaitę
            later.append(note)
    notes = first
    # kainų atotrūkis Švedijoje: šiaurės energija nepasiekia pietų
    if zp.get("SE2") is not None and zp.get("SE3") is not None and zp["SE3"] - zp["SE2"] >= GAP_SE and zp["SE3"] >= 1.5 * max(zp["SE2"], 1):
        notes.append((f"Šiaurės Švedijoje (SE2) elektra kainavo {fmt(zp['SE2'], 0)}{NB}€/MWh, vidurio Švedijoje (SE3) – {fmt(zp['SE3'], 0)}: pigi šiaurės energija pietų nepasiekė.",
                      f"Power cost {fmt(zp['SE2'], 0, 'en')}{NB}€/MWh in northern Sweden (SE2) against {fmt(zp['SE3'], 0, 'en')} in central Sweden (SE3): cheap northern energy did not reach the south."))
    # Pietų Norvegija importuoja
    cols = [("NO2", "DE"), ("NO2", "NL"), ("NO2", "GB"), ("NO2", "DK1")]
    if all(f"srautas_{x}_{y}" in f and f"srautas_{y}_{x}" in f for x, y in cols) and len(f.dropna(subset=["srautas_NO2_DE"])) >= MIN_DAYS:
        net = sum((f[f"srautas_{x}_{y}"] - f[f"srautas_{y}_{x}"]).mean() for x, y in cols)
        allw = sum(D.flows[f"srautas_{x}_{y}"] - D.flows[f"srautas_{y}_{x}"] for x, y in cols).loc[:a].resample("W-SUN").mean().dropna()
        if net < -200 and len(allw) > 50:
            share = round(float((allw > 0).mean() * 100))
            notes.append((f"Pietų Norvegija elektrą importavo (vidutiniškai {fmt(-net, 0)}{NB}MW); nuo {allw.index.min().year}{NB}m. ji eksportavo {share}{NB}% savaičių.",
                          f"Southern Norway was a net importer ({fmt(-net, 0, 'en')}{NB}MW on average); since {allw.index.min().year} it has been a net exporter in {share}% of weeks."))
    return (notes + later)[:2]


def conclusion(out: dict, zp: dict, zpp: dict, lang: str) -> tuple[list[str], list[str]]:
    """(išvada – savaitės pokytis ir jo pagrindinis veiksnys; lygio sakiniai – kas kėlė ir kas mažino kainų lygį)."""
    L = lang
    rows = [r for r in out["šaknys"] if r.get("rodyti")]
    F = {f["key"]: f for f in FACTORS}
    sents: list[str] = []
    if zp.get("SE4") is not None and zpp.get("SE4") is not None:
        d = zp["SE4"] - zpp["SE4"]
        if abs(d) < max(3.0, 0.03 * zpp["SE4"]):
            sents.append(f"SE4 kaina per savaitę beveik nepakito ({fmt(zp['SE4'], 0)}{NB}€/MWh)." if L == "lt"
                         else f"The SE4 price was almost unchanged over the week ({fmt(zp['SE4'], 0, L)}{NB}€/MWh).")
        else:
            verb = (("pakilo" if d > 0 else "nukrito"), ("rose" if d > 0 else "fell"))
            sents.append(f"SE4 kaina per savaitę {verb[0]} {fmt(abs(d), 0)}{NB}€/MWh (iki {fmt(zp['SE4'], 0)})." if L == "lt"
                         else f"The SE4 price {verb[1]} by {fmt(abs(d), 0, L)}{NB}€/MWh over the week (to {fmt(zp['SE4'], 0, L)}).")
            lim = max(5.0, 0.15 * abs(d))
            cand = sorted((r for r in rows if r.get("pokyčio_įvertis") is not None and r["pokyčio_įvertis"] * d > 0 and abs(r["pokyčio_įvertis"]) >= lim),
                          key=lambda t: -abs(t["pokyčio_įvertis"]))
            cand = cand[:1] + [r for r in cand[1:2] if abs(r["pokyčio_įvertis"]) >= 0.6 * abs(cand[0]["pokyčio_įvertis"])]
            for n_, r in enumerate(cand):
                f = F[r["raktas"]]
                up = r["reikšmė"] > r["ankstesnė"]
                a_, b_ = fmt(r["ankstesnė"], f["d"], L), fmt(r["reikšmė"], f["d"], L)
                if L == "lt":
                    lead = f"Labiausiai ją {'kėlė' if d > 0 else 'mažino'} tai, kad" if n_ == 0 else "Antras pagal svarbą pokytis:"
                    sents.append(f"{lead} {f['chg_lt']} {'išaugo' if up else 'sumažėjo'} nuo {a_} iki {b_}{NB}{f['unit']}.")
                else:
                    lead = f"The main {'upward' if d > 0 else 'downward'} push came from" if n_ == 0 else "The second largest change was in"
                    sents.append(f"{lead} {f['chg_en']}, which {'rose' if up else 'fell'} from {a_} to {b_}{NB}{f['unit']}.")

    def phrase(r, kind):
        f = F[r["raktas"]]
        if kind == "raise" and r.get("rekordas") and f.get(f"record_{L}"):
            return f[f"record_{L}"]
        return f[f"{kind}_{L}"]
    order = lambda r: (not r.get("stipru"), [f["key"] for f in FACTORS].index(r["raktas"]))
    up = [phrase(r, "raise") for r in sorted((r for r in rows if r["poveikis"] == "kelia"), key=order)]
    dn = [phrase(r, "lower") for r in sorted((r for r in rows if r["poveikis"] == "mažina"), key=order)]
    level: list[str] = []
    if L == "lt":
        if up:
            level.append(f"Kainų lygį kėlė {join_lt(up)}.")
        if dn:
            level.append(f"{'Mažino' if up else 'Kainų lygį mažino'} {join_lt(dn)}.")
    else:
        if up:
            level.append(f"Price levels were pushed up by {join_en(up)}.")
        if dn:
            level.append(f"{'They were held down by' if up else 'Price levels were held down by'} {join_en(dn)}.")
    if not up and not dn:
        level.append("Visi penki veiksniai buvo arti įprasto lygio." if L == "lt" else "All five factors were close to their usual levels.")
    return sents, level


# ─── laiško blokas (savaitės apžvalgai) ──────────────────────────────────────

def mail_block(A, d: dict) -> str:
    """HTML blokas savaitės apžvalgos elektros skyriui (dėti po „Kas lėmė kainą per savaitę“).
    A – modulis ataskaita.py (tie patys laiško elementai ir kalba A.LANG)."""
    if not d or d.get("klaida") or not d.get("šaknys"):
        return ""
    L = "en" if A.LANG == "en" else "lt"
    e, tr = A.e, A.tr
    inner = A.m_sub(d[f"pavadinimas_{L}"], d[f"paantraštė_{L}"])
    for i, t in enumerate(d["grandinė"][f"tekstas_{L}"]):
        inner += A.m_p(e(t), 13, 19, A.INK2, "" if i == 0 else " padding-top:4px;")
    inner += '<div style="height:8px; line-height:8px; font-size:0;">&nbsp;</div>'
    rows = A.m_th([(tr("Veiksnys", "Factor"), "", "left"), (tr("Per savaitę", "This week"), "21%", "right"),
                   (tr("Įprasta", "Usual"), "19%", "right"), (tr("Poveikis kainai", "Effect on price"), "22%", "right")])
    word = {"kelia": tr("▲ kelia", "▲ raises"), "mažina": tr("▼ mažina", "▼ lowers"), "neutralu": tr("– neutralu", "– neutral")}
    colour = {"kelia": A.RAISE_TXT, "mažina": A.LOWER_TXT, "neutralu": A.INK3}
    n = 0
    for r in d["šaknys"]:
        if not r.get("rodyti"):
            continue
        n += 1
        u = tr(f"{A.NB}%", "%") if r["vnt"] == "%" else f"{A.NB}{r['vnt']}"
        rows += ("<tr>" + A.m_td(e(r[f"pavadinimas_{L}"]), bold=True, color=A.INK)
                 + A.m_td(f"{A.num(r['reikšmė'], r['skaitmenys'])}{u}", "right", True, A.INK)
                 + A.m_td(f"{A.num(r['įprasta'], r['skaitmenys'])}{u}", "right")
                 + A.m_td(word[r["poveikis"]], "right", True, colour[r["poveikis"]], " white-space:nowrap;") + "</tr>")
    if not n:
        return ""
    inner += A.m_table(rows)
    for t in [" ".join(d.get(f"išvada_{L}") or [])] + list(d.get(f"pastabos_{L}") or []):
        if t:
            inner += A.m_p(e(t), 13, 19, A.INK2, " padding-top:8px;")
    for t in d.get(f"išnašos_{L}") or []:
        inner += A.m_p(e(t), 11, 16, A.INK3, " padding-top:6px;")
    return inner


def plain(d: dict, lang: str = "lt") -> str:
    if d.get("klaida"):
        return f"Klaida: {d['klaida']}"
    L = lang
    t = [d[f"pavadinimas_{L}"] + f"  [{d['savaitė']['nuo']} – {d['savaitė']['iki']}{'' if d['savaitė']['pilna'] else ', dalinė'}]", d[f"paantraštė_{L}"], ""]
    t += d["grandinė"][f"tekstas_{L}"] + [""]
    for r in d["šaknys"]:
        if r.get("rodyti"):
            u = r["vnt"]
            t.append(f"  {r[f'pavadinimas_{L}']:<46} {fmt(r['reikšmė'], r['skaitmenys'], L):>6} {u:<3} | {fmt(r['įprasta'], r['skaitmenys'], L):>6} | {r['poveikis']}{' (stipriai)' if r['stipru'] else ''}")
        else:
            t.append(f"  {r[f'pavadinimas_{L}']:<46} – nėra duomenų")
    t += ["", " ".join(d[f"išvada_{L}"])] + d[f"pastabos_{L}"] + d[f"išnašos_{L}"] + ["", "(lygis, laiške nerodoma) " + " ".join(d[f"lygis_{L}"])]
    return "\n".join(t)


def main() -> None:
    args = sys.argv[1:]
    data_dir = os.path.join(ROOT, "data")
    iki = None
    if "--data" in args:
        data_dir = args[args.index("--data") + 1]
    if "--iki" in args:
        iki = date.fromisoformat(args[args.index("--iki") + 1])
    out_path = args[args.index("--json") + 1] if "--json" in args else os.path.join(data_dir, "savaitė", "kainos-šaknys.json")
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--data", "--iki", "--json"))]
    today = date.fromisoformat(pos[0]) if pos else datetime.now(VLN).date()
    monday = today - timedelta(days=today.weekday())
    d = build(data_dir, monday, iki)
    if "--tekstas" in args:
        print(plain(d, "lt"))
        print()
        print(plain(d, "en"))
    if "--be-failo" not in args:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.write("\n")
    s = d["savaitė"]
    print(f"Kainos šaknys {s['nuo']}–{s['iki']} ({'pilna' if s['pilna'] else 'dalinė'}): "
          f"{d.get('klaida') or str(sum(1 for r in d['šaknys'] if r.get('rodyti'))) + ' veiksniai'} → {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
