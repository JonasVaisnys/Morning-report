#!/usr/bin/env python3
"""
Savaitės apžvalga — MB Enerconsult
===================================
Pirmadienio laiškas apie praėjusią savaitę (pirmadienis–sekmadienis): elektros rinka,
teisės aktai, paramos, savaitės naujienos ir kas laukia. Siunčiamas atskirai nuo
kasdienio Morning Report (Brevo sąrašas #11 „MR savaitės apžvalga“).

Duomenys:
  data/istorija/…                  valandinės kainos, prognozės, prekybos grafikai, pralaidumai, TTF ir EUA
  data/archyvas/MMMM-MM-DD.json    kasdienių ataskaitų duomenys (veiksnių skaidymas, naujienos, pasaulio rinkos)
  data/šaltiniai/tar.json          Teisės aktų registro surinkimas (Chrome)
  data/šaltiniai/paramos-būsena.json  paramų kvietimų būsena (Chrome)
  data/savaitė/papildomos-naujienos.json  rankiniai papildymai (naujienos, kurias kasdienė atranka praleido)

Rezultatas (aplankas public/savaitė/, angliškai – public/en/savaitė/):
  laiskas.html, laiskas-brevo.html, tema.txt – laiškas: šiandienos apžvalga ir atskirta savaitinė apžvalga
      (išvados ir nuorodos į svetainę);
  skiltis.html – svetainės dalis: schema, lentelės ir sąrašai su nuorodomis; ataskaita.py ją įterpia
      į pirmadienio puslapį (Jono sprendimas 2026-12-19: laiške – išvados, internete – detalės);
  data.txt (pirmadienio data – rašoma paskutinė)

Angliška versija (--kalba en): tekstai – čia (tr), skaičiai ir datos – ataskaita.py (A.LANG),
paramų ir teisės aktų pavadinimai bei praėjusių dienų naujienos – iš vertimų talpyklos (vertimai.py).

Naudojimas:
  python "scripts/savaitės ataskaita.py"                     # šios savaitės pirmadienis (Vilniaus laiku)
  python "scripts/savaitės ataskaita.py" 2026-11-23 [--iki 2026-11-21] [--out kitas/aplankas] [--kalba en]
"""

import importlib.util
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
VLN = ZoneInfo("Europe/Vilnius")


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("ataskaita", "ataskaita.py")          # laiško elementai ir tekstų taisyklės – tie patys kaip kasdieniame
kv = _load("kv", "kainos veiksniai.py")         # istorinių failų skaitymas su kasdieniais papildymais

num, sgn, e, cap, join_lt, plural = A.num, A.sgn, A.e, A.cap, A.join_lt, A.plural
m_tr, m_table, m_p, m_a, m_section, m_sub, m_th, m_td, m_bar = A.m_tr, A.m_table, A.m_p, A.m_a, A.m_section, A.m_sub, A.m_th, A.m_td, A.m_bar
INK, INK2, INK3, LINE, FONT, NB = A.INK, A.INK2, A.INK3, A.LINE, A.FONT, A.NB
MONTHS, WEEKDAYS = A.MONTHS, A.WEEKDAYS
WD_SHORT_LT = ["pirm.", "antr.", "treč.", "ketv.", "penkt.", "šešt.", "sekm."]
WD_LOC_LT = ["pirmadienį", "antradienį", "trečiadienį", "ketvirtadienį", "penktadienį", "šeštadienį", "sekmadienį"]
WD_SHORT_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FULL = 0.95
tr, vert = A.tr, A.vertimas


def wd_short(d: date) -> str:
    return WD_SHORT_EN[d.weekday()] if A.LANG == "en" else cap(WD_SHORT_LT[d.weekday()])


def wd_loc(d: date) -> str:
    """„pirmadienį“ / „Monday“."""
    return A.WEEKDAYS_EN[d.weekday()] if A.LANG == "en" else WD_LOC_LT[d.weekday()]


def word_n(n: int, lt: tuple[str, str, str], en: tuple[str, str]) -> str:
    """Skaičius su žodžiu: lietuviškai – pagal linksnį, angliškai – vienaskaita ar daugiskaita."""
    return f"{n} " + ((en[0] if n == 1 else en[1]) if A.LANG == "en" else plural(n, *lt))


# ─── pagalbinės ──────────────────────────────────────────────────────────────

def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def d_iso(x) -> date | None:
    try:
        return date.fromisoformat(str(x)[:10])
    except Exception:
        return None


def range_lt(a: date, b: date) -> str:
    """„lapkričio 16–22 d.“ arba „lapkričio 30 – gruodžio 6 d.“ (angliškai „16–22 November“)."""
    if A.LANG == "en":
        M = A.MONTHS_EN
        if a == b:
            return f"{a.day} {M[a.month - 1]}"
        if a.month == b.month:
            return f"{a.day}–{b.day} {M[a.month - 1]}"
        return f"{a.day} {M[a.month - 1]} – {b.day} {M[b.month - 1]}"
    if a == b:
        return f"{MONTHS[a.month - 1]} {a.day} d."
    if a.month == b.month:
        return f"{MONTHS[a.month - 1]} {a.day}–{b.day} d."
    return f"{MONTHS[a.month - 1]} {a.day} d. – {MONTHS[b.month - 1]} {b.day} d."


def dot(t: str) -> str:
    t = t.rstrip()
    return t if t.endswith(".") else t + "."


def sum_mln(x) -> float:
    m = re.match(r"\s*([\d\s]+)\s*Eur", x or "")
    return float(m.group(1).replace(" ", "")) / 1e6 if m else 0.0


def fmt_sum(x) -> str:
    """„286 930 000 Eur (likutis 8 114 600 Eur)“ → „286,9 mln. Eur (likutis 8,1 mln. Eur)“."""
    if not x:
        return "–"
    def one(m):
        v = float(m.group(1).replace(" ", "").replace("\u00a0", ""))
        if A.LANG == "en":
            return f"EUR{NB}{num(v / 1e6, 1)}{NB}million" if v >= 1e6 else f"EUR{NB}{num(v / 1e3, 0)}{NB}thousand" if v >= 1e4 else f"EUR{NB}{num(v, 0)}"
        return f"{num(v / 1e6, 1)}{NB}mln. Eur" if v >= 1e6 else f"{num(v / 1e3, 0)}{NB}tūkst. Eur" if v >= 1e4 else m.group(0)
    s = re.sub(r"(\d[\d\s\u00a0]*\d|\d)\s*Eur", one, x)
    return s.replace("likutis", "remaining") if A.LANG == "en" else s


def d_iso_lt(t: str) -> date:
    """„lapkričio 27 d. – …“ → data (rikiavimui)."""
    m = re.match(r"(\w+) (\d+) d\.", t)
    if not m or m.group(1) not in MONTHS:
        return date.max
    mon, day = MONTHS.index(m.group(1)) + 1, int(m.group(2))
    y = datetime.now(VLN).year
    return date(y, mon, day)


def pct_change(x, y) -> float | None:
    return (x / y - 1) * 100 if y else None


# ─── duomenys ────────────────────────────────────────────────────────────────

class Week:
    def __init__(self, data_dir: str, monday: date, iki: date | None):
        self.monday = monday
        self.start = monday - timedelta(days=7)
        self.end_full = monday - timedelta(days=1)
        self.data_dir = data_dir
        H = self._hourly()
        have = sorted(d for d, n in H.groupby("date").LT.count().items() if n >= 20)
        last = max([d for d in have if d <= self.end_full], default=None)
        if iki:
            last = min(last, iki) if last else None
        self.end = last or self.end_full
        self.complete = self.end >= self.end_full
        self.days = [self.start + timedelta(days=i) for i in range((self.end - self.start).days + 1)]
        self.prev_days = [d - timedelta(days=7) for d in self.days]
        self.H = H
        self.W = H[H.date.isin(self.days)]
        self.P = H[H.date.isin(self.prev_days)]
        self.arch = {d: load(os.path.join(data_dir, "archyvas", f"{d.isoformat()}.json")) for d in self.days}
        self.gas = pd.read_csv(os.path.join(data_dir, "istorija", "dienos.csv"), index_col=0, parse_dates=True)
        self.tar = load(os.path.join(data_dir, "šaltiniai", "tar.json"))
        self.grants = load(os.path.join(data_dir, "šaltiniai", "paramos-būsena.json"))
        self.extra_news = load(os.path.join(data_dir, "savaitė", "papildomos-naujienos.json")) or {}

    def _hourly(self) -> pd.DataFrame:
        k, a, g, j = kv._read("kainos.csv.gz"), kv._read("apkrova.csv.gz"), kv._read("gamyba.csv.gz"), kv._read("jungtys.csv.gz")
        H = pd.DataFrame(index=k.index)
        H["LT"] = k["kaina_LT"].fillna(k.get("elering_LT"))
        for z in ("LV", "EE", "FI", "SE4", "PL"):
            H[z] = k.get(f"kaina_{z}")
        H["load"] = a["apkrova_progn_LT"].reindex(H.index)
        H["wind"] = g["progn_LT_B19"].reindex(H.index)
        H["sol"] = g["progn_LT_B16"].reindex(H.index)
        for c in ("prekyba_LT_SE4", "prekyba_SE4_LT", "prekyba_LT_PL", "prekyba_PL_LT", "prekyba_LT_LV", "prekyba_LV_LT"):
            H[c] = j[c].reindex(H.index)
        for name, (fc, cc) in {"x_se4": ("prekyba_LT_SE4", "siulomas_LT_SE4"), "i_se4": ("prekyba_SE4_LT", "siulomas_SE4_LT"),
                               "x_pl": ("prekyba_LT_PL", "siulomas_LT_PL"), "i_pl": ("prekyba_PL_LT", "siulomas_PL_LT"),
                               "x_lv": ("prekyba_LT_LV", "siulomas_LT_LV"), "i_lv": ("prekyba_LV_LT", "siulomas_LV_LT")}.items():
            cap_ = j[cc].reindex(H.index).fillna(float(j[cc].median()))
            H[name] = ((H[fc] >= FULL * cap_) & (cap_ > 20)).astype(float).where(H[fc].notna())
        lt = H.index.tz_convert(VLN)
        H["date"], H["hour"] = lt.date, lt.hour
        return H

    # elektros rinka
    def daily(self) -> pd.DataFrame:
        d = self.W.groupby("date").agg(LT=("LT", "mean"), wind=("wind", "mean"), load=("load", "mean"),
                                       mn=("LT", "min"), mx=("LT", "max"))
        return d

    def sit(self, d: date) -> dict | None:
        r = self.arch.get(d) or {}
        s = r.get("elektros_rinka")
        return s if isinstance(s, dict) and s.get("data") == d.isoformat() else None

    def contributions(self) -> tuple[dict, float, float, int]:
        """Savaitės vidutiniai veiksnių indėliai (iš kasdienių skaidymų), vidutinė norma ir kaina, dienų skaičius."""
        rows = [self.sit(d) for d in self.days]
        rows = [s for s in rows if s and s.get("indėliai")]
        if not rows:
            return {}, None, None, 0
        keys = ["dujos", "vartojimas", "vėjas", "saulė", "pralaidumai", "kaimynai", "kita"]
        c = {k: float(np.mean([float(s["indėliai"].get(k, s["indėliai"].get("jungtys", 0) if k == "pralaidumai" else 0)) for s in rows])) for k in keys}
        norm = float(np.mean([float(s["kaina"]["norma"]) for s in rows]))
        price = float(np.mean([float(s["kaina"]["lt"]) for s in rows]))
        return c, norm, price, len(rows)

    def gas_week(self):
        g = self.gas
        cur = g.loc[pd.Timestamp(self.start - timedelta(days=1)):pd.Timestamp(self.end - timedelta(days=1))]
        prv = g.loc[pd.Timestamp(self.start - timedelta(days=8)):pd.Timestamp(self.end - timedelta(days=8))]
        return cur, prv


# ─── tekstai ─────────────────────────────────────────────────────────────────

REASON_PAST = {("dujos", 1): "brangios dujos", ("dujos", -1): "pigesnės dujos",
               ("vartojimas", 1): "didelis vartojimas", ("vartojimas", -1): "mažesnis vartojimas",
               ("vėjas", 1): "silpnas vėjas", ("vėjas", -1): "stiprus vėjas",
               ("saulė", 1): "maža saulės gamyba", ("saulė", -1): "didelė saulės gamyba",
               ("pralaidumai", 1): "apriboti pralaidumai", ("pralaidumai", -1): "didesni pralaidumai",
               ("kaimynai", 1): "brangesnės kaimynų rinkos", ("kaimynai", -1): "pigesnės kaimynų rinkos ir pilnos eksporto jungtys"}
REASON_PAST_EN = {("dujos", 1): "expensive gas", ("dujos", -1): "cheaper gas",
                  ("vartojimas", 1): "high consumption", ("vartojimas", -1): "lower consumption",
                  ("vėjas", 1): "weak wind", ("vėjas", -1): "strong wind",
                  ("saulė", 1): "low solar output", ("saulė", -1): "high solar output",
                  ("pralaidumai", 1): "restricted interconnector capacity", ("pralaidumai", -1): "higher interconnector capacity",
                  ("kaimynai", 1): "more expensive neighbouring markets",
                  ("kaimynai", -1): "cheaper neighbouring markets and full export interconnectors"}
PRICE_WORD_EN = {"gerokai mažesnė nei įprasta": "much cheaper", "mažesnė nei įprasta": "cheaper",
                 "didesnė nei įprasta": "more expensive", "gerokai didesnė nei įprasta": "much more expensive"}


def reason_past(key: str, sign: int) -> str:
    return (REASON_PAST_EN if A.LANG == "en" else REASON_PAST)[(key, sign)]


def fake_inputs(d: date, s: dict):
    inp = A.Inputs.__new__(A.Inputs)
    inp.day, inp.sit, inp.hours, inp.news, inp.world, inp.legal, inp.grants, inp.eb = d, s, None, None, None, None, None, None
    return inp


def day_reason(w: Week, d: date) -> str:
    """Dienos kaina ir pagrindinė jos priežastis – pagal tą pačią taisyklę kaip kasdienio laiško antraštė."""
    s = w.sit(d)
    if not s:
        return "–"
    inp = fake_inputs(d, s)
    st = s["kaina"].get("būsena") or ""
    if st not in A.PRICE_PHRASE:
        return tr("įprasta kaina", "normal price")
    word = PRICE_WORD_EN[st] if A.LANG == "en" else A.PRICE_PHRASE[st].replace(" nei įprasta", "")
    diff = float(s["kaina"]["lt"]) - float(s["kaina"]["norma"])
    sign = 1 if diff >= 0 else -1
    c = {f: v for f, v in A.contributions(inp).items() if f in dict(A.drivers(inp))}
    if not c:
        return word
    f, v = max(c.items(), key=lambda t: t[1] * sign)
    if v * sign < max(10.0, 0.5 * abs(diff)):
        return word
    reason = A.en().reason if A.LANG == "en" else A.reason
    return f"{word}: {reason(inp, f, sign, intense=False)}"


def electricity_summary(w: Week) -> tuple[str, list[str]]:
    """Antraštinis sakinys ir pastraipos apie savaitės elektros rinką."""
    W, P = w.W, w.P
    avg, prev = float(W.LT.mean()), float(P.LT.mean()) if len(P) else None
    ch = pct_change(avg, prev)
    dd = w.daily()
    hi_d, lo_d = dd.LT.idxmax(), dd.LT.idxmin()
    d_max, d_min = W.loc[W.LT.idxmax(), "date"], W.loc[W.LT.idxmin(), "date"]
    h_max, h_min = A.hours_label(int(W.loc[W.LT.idxmax(), "hour"])), A.hours_label(int(W.loc[W.LT.idxmin(), "hour"]))
    if A.LANG == "en":
        head = f"Electricity cost {num(avg)}{NB}€/MWh on average over the week"
        if ch is not None:
            head += f" – {abs(round(ch))}% {'higher' if ch > 0 else 'lower'} than the previous week ({num(prev)}{NB}€/MWh)"
        paras = [f"The most expensive day was {wd_loc(hi_d)} ({num(dd.LT[hi_d])}{NB}€/MWh), the cheapest {wd_loc(lo_d)} ({num(dd.LT[lo_d])}{NB}€/MWh). "
                 f"The most expensive hour was {num(W.LT.max())}{NB}€/MWh ({wd_loc(d_max)} {h_max}), "
                 f"the cheapest {num(W.LT.min())}{NB}€/MWh ({wd_loc(d_min)} {h_min})."]
    else:
        head = f"Elektra per savaitę vidutiniškai kainavo {num(avg)}{NB}€/MWh"
        if ch is not None:
            head += f" – {abs(round(ch))}{NB}% {'brangiau' if ch > 0 else 'pigiau'} nei ankstesnę savaitę ({num(prev)}{NB}€/MWh)"
        paras = [f"Brangiausia diena – {wd_loc(hi_d)} ({num(dd.LT[hi_d])}{NB}€/MWh), pigiausia – {wd_loc(lo_d)} ({num(dd.LT[lo_d])}{NB}€/MWh). "
                 f"Brangiausia valanda – {num(W.LT.max())}{NB}€/MWh ({wd_loc(d_max)} {h_max}), "
                 f"pigiausia – {num(W.LT.min())}{NB}€/MWh ({wd_loc(d_min)} {h_min})."]
    head += "."
    c, norm, price, n = w.contributions()
    if c:
        drv = {k: v for k, v in c.items() if k != "kita"}
        sign = 1 if price >= norm else -1
        up = max(drv.items(), key=lambda t: t[1])
        dn = min(drv.items(), key=lambda t: t[1])
        t = []
        if up[1] >= 5:
            t.append(tr(f"Kainą labiausiai kėlė {reason_past(up[0], 1)} (vidutiniškai {sgn(up[1])}{NB}€/MWh per dieną)",
                        f"The price was pushed up most by {reason_past(up[0], 1)} ({sgn(up[1])}{NB}€/MWh per day on average)") + _fact_week(w, up[0], 1))
        if dn[1] <= -5:
            lead = (tr("Labiausiai mažino", "The price was pushed down most by") if not t else tr("Mažino", "It was pushed down by"))
            t.append(f"{lead} {reason_past(dn[0], -1)} ({sgn(dn[1])}{NB}€/MWh)" + _fact_week(w, dn[0], -1))
        if t:
            paras.append(". ".join(t) + ".")
    trade = trade_week(w)
    if trade:
        paras.append(trade)
    return head, paras


def _fact_week(w: Week, key: str, sign: int) -> str:
    W, P = w.W, w.P
    if A.LANG == "en":
        if key == "vėjas":
            return (f": wind farms generated {num(W.wind.mean(), 0)}{NB}MW on average"
                    + (f", against {num(P.wind.mean(), 0)}{NB}MW the previous week" if len(P) else ""))
        if key == "dujos":
            cur, prv = w.gas_week()
            if len(cur):
                return f": TTF ranged from {num(cur.ttf_eur_mwh.min())} to {num(cur.ttf_eur_mwh.max())}{NB}€/MWh during the week"
        if key == "vartojimas":
            return (f": average consumption was {num(W.load.mean(), 0)}{NB}MW"
                    + (f", against {num(P.load.mean(), 0)}{NB}MW the previous week" if len(P) else ""))
        if key == "kaimynai":
            return f": Sweden averaged {num(W.SE4.mean())}, Poland {num(W.PL.mean())} and Finland {num(W.FI.mean())}{NB}€/MWh"
        return ""
    if key == "vėjas":
        return (f": vėjo elektrinės vidutiniškai gamino {num(W.wind.mean(), 0)}{NB}MW"
                + (f", ankstesnę savaitę – {num(P.wind.mean(), 0)}{NB}MW" if len(P) else ""))
    if key == "dujos":
        cur, prv = w.gas_week()
        if len(cur):
            t = f": TTF per savaitę – {num(cur.ttf_eur_mwh.min())}–{num(cur.ttf_eur_mwh.max())}{NB}€/MWh"
            return t
    if key == "vartojimas":
        return f": vidutinis vartojimas – {num(W.load.mean(), 0)}{NB}MW" + (f", ankstesnę savaitę – {num(P.load.mean(), 0)}{NB}MW" if len(P) else "")
    if key == "kaimynai":
        return (f": Švedijoje vidutiniškai {num(W.SE4.mean())}, Lenkijoje – {num(W.PL.mean())}, Suomijoje – {num(W.FI.mean())}{NB}€/MWh")
    return ""


def trade_week(w: Week) -> str:
    W = w.W
    parts = []
    names = tr((("x_se4", "NordBalt eksportui į Švediją"), ("i_se4", "NordBalt importui iš Švedijos"), ("x_pl", "LitPol eksportui į Lenkiją"),
                ("i_pl", "LitPol importui iš Lenkijos"), ("i_lv", "jungtys importui iš Latvijos")),
               (("x_se4", "NordBalt export to Sweden"), ("i_se4", "NordBalt import from Sweden"), ("x_pl", "LitPol export to Poland"),
                ("i_pl", "LitPol import from Poland"), ("i_lv", "interconnectors importing from Latvia")))
    h = tr(f"{NB}val.", f"{NB}h")
    for col, txt in names:
        n = int(np.nansum(W[col]))
        if n >= 12:
            parts.append(f"{txt} – {n}{h}")
    hi = int(((W.LT - W.LV) > 0.5).sum())
    t = ""
    if parts:
        t = tr("Jungtys buvo pilnai apkrautos: ", "The interconnectors were fully loaded: ") + ", ".join(parts) + tr(f" (iš {len(W)}{h}).", f" (out of {len(W)}{h}).")
    if hi >= 6:
        dlt = num(float((W.LT - W.LV).mean()))
        t += (" " if t else "") + tr(f"Lietuvoje elektra brangesnė nei Latvijoje buvo {hi}{h}, vidutiniškai {dlt}{NB}€/MWh per savaitę.",
                                     f"Electricity in Lithuania was more expensive than in Latvia for {hi}{h}, by {dlt}{NB}€/MWh on average over the week.")
    return t


# ─── teisės aktai, paramos, naujienos ───────────────────────────────────────

def legal_acts(w: Week) -> tuple[list, str]:
    t = w.tar
    if not isinstance(t, dict):
        return [], tr("Teisės aktų registro duomenų šiai savaitei negauta.", "No data from the Register of Legal Acts was received for this week.")
    nuo, iki = d_iso(t.get("nuo")), d_iso(t.get("iki"))
    acts = [a for a in t.get("aktai") or [] if (d := d_iso(a.get("paskelbta_tar"))) and w.start <= d <= w.end
            and A.act_relevant(a)]                        # šilumos ūkio aktai nerodomi (Jono sprendimas 2026-12-29)
    note = ""
    if not nuo or not iki or nuo > w.start or iki <= w.end:
        span = f"{range_lt(nuo, iki - timedelta(days=1))}" if nuo and iki and iki > nuo else "–"
        note = tr(f"Teisės aktų registras šiai apžvalgai patikrintas tik už {span.rstrip('.')}",
                  f"The Register of Legal Acts was checked for this review only for {span.rstrip('.')}")
    else:
        # data.gov.lt aktus įkelia su kelių dienų vėlavimu (2026-12-20 vakare naujausi buvo 12-17 paskelbti aktai):
        # jei surinktuose duomenyse nėra aktų, paskelbtų paskutinę savaitės darbo dieną, tai pasakoma atvirai
        days = [d for d in (d_iso(k) for k in (t.get("pagal_dieną") or {})) if d and d <= w.end]
        last_wd = w.end
        while last_wd.weekday() >= 5:
            last_wd -= timedelta(days=1)
        newest = max(days, default=None)
        if isinstance(t.get("pagal_dieną"), dict) and (newest is None or newest < last_wd):
            if newest:
                note = tr(f"Teisės aktų registro surinktuose duomenyse naujausi aktai – {range_lt(newest, newest)} paskelbti; vėlesni į šią apžvalgą nepateko",
                          f"The newest acts in the Register data collected were published on {range_lt(newest, newest)} – later ones are not included in this review")
            else:
                note = tr("Teisės aktų registro surinktuose duomenyse šios savaitės aktų dar nėra",
                          "The Register data collected do not yet contain acts for this week")
    return acts, note


GRANT_ORDER = {"didelė": 0, "vidutinė": 1, "maža": 2}


def grants(w: Week) -> dict:
    g = w.grants
    out = {"nauji": [], "baigiasi": [], "planuojami": [], "atviri": 0, "atnaujinta": None}
    if not isinstance(g, dict):
        return out
    out["atnaujinta"] = g.get("atnaujinta")
    first_state = d_iso(g.get("atnaujinta"))
    today = w.monday
    for x in g.get("kvietimai") or []:
        if not A.grant_relevant(x):            # tik elektros energetika (scripts/ištekliai/paramų-atranka.json)
            continue
        st, start, end, seen = x.get("būklė"), d_iso(x.get("pradžia")), d_iso(x.get("pabaiga")), d_iso(x.get("pirmą_kartą"))
        if st == "planuojamas":
            out["planuojami"].append(x)
            continue
        if end and end < today:
            continue
        out["atviri"] += 1
        new = (start and w.start <= start <= today + timedelta(days=7))
        if new:
            out["nauji"].append(x)
        if end and today <= end <= today + timedelta(days=14):
            out["baigiasi"].append(x)
    out["baigiasi"].sort(key=lambda x: x.get("pabaiga") or "")
    return out


def week_news(w: Week) -> list[dict]:
    items, seen = [], set()
    for x in (w.extra_news.get("naujienos") or []):
        if (d := d_iso(x.get("data") or x.get("paskelbta"))) and w.start <= d <= w.end:
            items.append(dict(x, rankinė=True))
    for d in w.days:
        n = (w.arch.get(d) or {}).get("naujienos") or {}
        for x in n.get("naujienos") or []:
            if not A.gas_tariff_news(x.get("pavadinimas"), x.get("santrauka")):      # dujų tarifų naujienos nerodomos (Jono sprendimas 2026-12-30)
                items.append(x)
    if A.LANG == "en":                  # angliškai – tik išverstos (naujienų laukai *_en arba vertimų talpykla)
        items = [x for x in items if A.nf(x, "pavadinimas") != (x.get("pavadinimas") or "") and A.nf(x, "santrauka") != (x.get("santrauka") or "")]
    out = []
    for x in items:
        key = (x.get("nuoroda") or "") or re.sub(r"\W+", " ", (x.get("pavadinimas") or "").lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        out.append(x)
    out.sort(key=lambda x: (GRANT_ORDER.get(x.get("svarba"), 3), 0 if x.get("rankinė") else 1, -(datetime.fromisoformat(x["paskelbta"]).timestamp() if x.get("paskelbta") else 0)))
    return out[:6]


# ─── bendros dalys ───────────────────────────────────────────────────────────

def join_and(items: list[str]) -> str:
    return A.en().join(items) if A.LANG == "en" else join_lt(items)


def md(x) -> str:
    d = d_iso(x)
    if not d:
        return "–"
    return f"{d.day} {A.MONTHS_EN[d.month - 1]}" if A.LANG == "en" else f"{MONTHS[d.month - 1]} {d.day} d."


def mmdd(x) -> str:
    d = d_iso(x)
    return f"{d.month:02d}-{d.day:02d}" if d else "–"


def short_grant(x) -> str:
    t = re.sub(r"\s+\d{4}-\d{2}$", "", x.get("pavadinimas") or "").strip()
    return vert(t)


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}


def start_txt(v) -> str:
    """Kvietimo pradžia: „nuo 12-01“; planuojamo – kaip paskelbta („2026 m. IV ketv.“, angliškai „Q4 2026“)."""
    d = d_iso(v)
    if d:
        return tr("nuo ", "from ") + f"{d.month:02d}-{d.day:02d}"
    v = (v or "").strip()
    if not v:
        return "–"
    if A.LANG == "en":
        v = re.sub(r"(\d{4}) m\. (IV|I{1,3}) ketv\.", lambda m: f"Q{ROMAN[m.group(2)]} {m.group(1)}", v)
    return v


def period(w: Week) -> str:
    return tr(f"{w.start.year} m. {range_lt(w.start, w.end)}", f"{range_lt(w.start, w.end)} {w.start.year}")


def week_url(w: Week, anchor: str | None = "mr-savaite") -> str:
    """Pirmadienio Morning Report puslapis svetainėje: jame – ir savaitės apžvalgos dalis (žr. web_fragment)."""
    return A.mr_day_url(w.monday) + (f"#{anchor}" if anchor else "")


def essence_rows(w: Week, acts, acts_note, gr, news) -> list[tuple[str, str, str]]:
    """Savaitės esmė: (tema, tekstas HTML, inkaras svetainėje)."""
    rows = []
    avg, prev = float(w.W.LT.mean()), (float(w.P.LT.mean()) if len(w.P) else None)
    ch = pct_change(avg, prev)
    dd = w.daily()
    hi_d, lo_d = dd.LT.idxmax(), dd.LT.idxmin()
    if A.LANG == "en":
        el = (f"<b>{num(avg)}{NB}€/MWh</b> on average" + (f" – {abs(round(ch))}% {'higher' if ch > 0 else 'lower'} than the previous week" if ch is not None else "")
              + f". The most expensive day was {wd_loc(hi_d)} ({num(dd.LT[hi_d], 0)}), the cheapest {wd_loc(lo_d)} ({num(dd.LT[lo_d], 0)}{NB}€/MWh).")
    else:
        el = (f"<b>{num(avg)}{NB}€/MWh</b> vidutiniškai" + (f" – {abs(round(ch))}{NB}% {'brangiau' if ch > 0 else 'pigiau'} nei ankstesnę savaitę" if ch is not None else "")
              + f". Brangiausia – {wd_loc(hi_d)} ({num(dd.LT[hi_d], 0)}), pigiausia – {wd_loc(lo_d)} ({num(dd.LT[lo_d], 0)}{NB}€/MWh).")
    rows.append((tr("Elektra", "Electricity"), el, "mr-savaites-elektra"))
    if acts:
        n = len(acts)
        rows.append((tr("Teisės aktai", "Legislation"), e(word_n(n, ("energetikai aktualus aktas", "energetikai aktualūs aktai", "energetikai aktualių aktų"),
                                                                 ("energy-related act", "energy-related acts"))
                                                          + f": {A.act_about_lang(acts[0], w.data_dir) or vert(acts[0].get('pavadinimas', '').rstrip('.'))}."),
                     "mr-savaites-aktai"))
    elif acts_note:
        rows.append((tr("Teisės aktai", "Legislation"), e(dot(acts_note)), "mr-savaites-aktai"))
    gtxt = []
    if gr["nauji"]:
        gtxt.append(tr("nauji: ", "new: ") + join_and([short_grant(x) for x in gr["nauji"][:2]]))
    if gr["baigiasi"]:
        gtxt.append(tr("baigiasi: ", "closing: ") + join_and([f"{short_grant(x)} ({md(x.get('pabaiga'))})" for x in gr["baigiasi"][:2]]))
    if gtxt:
        rows.append((tr("Paramos", "Grants"), e(cap("; ".join(gtxt)) + "."), "mr-savaites-paramos"))
    if news:
        more = (" " + tr("Dar ", "") + word_n(len(news) - 1, ("naujiena", "naujienos", "naujienų"), ("more item", "more items")) + ".") if len(news) > 1 else ""
        rows.append((tr("Naujienos", "News"), e(tr("Svarbiausia: ", "Top story: ") + A.nf(news[0], "pavadinimas").rstrip(".") + "." + more),
                     "mr-savaites-naujienos"))
    return rows


def ahead_items(w: Week, gr, acts) -> list[dict]:
    """Kas laukia šią savaitę: paraiškų terminai ir pradžios, teisės aktų įsigaliojimas (rikiuota pagal datą).
    Įrašas: data, įvadas, pavadinimas, pabaiga ir nuoroda į kvietimą ar e-TAR."""
    today = w.monday
    items = []
    for x in sorted(gr["baigiasi"], key=lambda x: x.get("pabaiga") or ""):
        if (d := d_iso(x.get("pabaiga"))) and d <= today + timedelta(days=7):
            items.append({"d": d, "įvadas": f"{md(x['pabaiga'])} – " + tr("baigiasi paraiškų priėmimas", "applications close"),
                          "pavadinimas": short_grant(x), "pabaiga": f" ({vert(x.get('institucija') or '') or '–'}).", "nuoroda": x.get("nuoroda")})
    for x in gr["nauji"]:
        if (d := d_iso(x.get("pradžia"))) and today <= d <= today + timedelta(days=7):
            items.append({"d": d, "įvadas": f"{md(x['pradžia'])} – " + tr("prasideda paraiškų priėmimas", "applications open"),
                          "pavadinimas": short_grant(x), "pabaiga": f" ({vert(x.get('institucija') or '') or '–'}).", "nuoroda": x.get("nuoroda")})
    # ne tik praėjusią savaitę paskelbti aktai: sausio ar liepos 1 d. įsigaliojantys paskelbiami prieš mėnesį ir anksčiau
    for a in A.acts_known(w.data_dir):
        if A.act_relevant(a) and (d := d_iso(eff := A.act_effective(a, w.data_dir))) and today <= d <= today + timedelta(days=7):
            items.append({"d": d, "įvadas": f"{md(eff)} – " + tr("įsigalioja", "taking effect"),
                          "pavadinimas": (act_about(w, a) or vert(a.get("pavadinimas", ""))).rstrip("."), "pabaiga": ".", "nuoroda": a.get("nuoroda")})
    items.sort(key=lambda t: t["d"])
    return items


def ahead_html(x: dict, mail: bool) -> str:
    name = e(x["pavadinimas"])
    if A.https(x.get("nuoroda")):
        name = A.m_src(x["nuoroda"], name) if mail else w_link(x["nuoroda"], name)
    return f"{e(x['įvadas'])}: {name}{e(x['pabaiga'])}"


# ─── kainos šaknys (kas lėmė kaimynų kainas) ────────────────────────────────

_SCH = None


def schema_module():
    global _SCH
    if _SCH is None:
        _SCH = _load("kainos_šaknų_schema", "kainos šaknų schema.py")
    return _SCH


def ks_block(w: Week) -> dict | None:
    """data/savaitė/kainos-šaknys.json (žr. „kainos šaknys.py“) – tik šios apžvalgos pirmadieniui."""
    d = load(os.path.join(w.data_dir, "savaitė", "kainos-šaknys.json"))
    return d if isinstance(d, dict) and d.get("data") == w.monday.isoformat() and d.get("šaknys") else None


def ks_lang() -> str:
    return "en" if A.LANG == "en" else "lt"


def roots_texts(ks: dict) -> tuple[str | None, list[str]]:
    """Pirmas sakinys – kas lėmė kainų lygį (jei kryptis aiški), toliau – mažinę veiksniai ir savaitės pokytis."""
    L = ks_lang()
    lyg, isv = list(ks.get(f"lygis_{L}") or []), list(ks.get(f"išvada_{L}") or [])
    if lyg:
        return lyg[0], lyg[1:] + ([" ".join(isv)] if isv else [])
    if isv:
        return isv[0], ([" ".join(isv[1:])] if len(isv) > 1 else [])
    return None, []


def chain_sentence(ks: dict) -> str | None:
    ch = ks.get("grandinė") or {}
    k, c = ch.get("kilmė") or {}, ch.get("se4_sutampa") or {}
    if not k.get("SE4"):
        return None
    if A.LANG == "en":
        s = f"The Lithuanian price followed the Swedish SE4 price for {k['SE4']}% of hours"
        if c.get("žemynas"):
            s += f", and the SE4 price matched the eastern Danish or German price for {c['žemynas']}% of hours"
    else:
        s = f"Lietuvos kainą {k['SE4']}{NB}% valandų lėmė Švedijos SE4 kaina"
        if c.get("žemynas"):
            s += f", o ši {c['žemynas']}{NB}% valandų sutapo su Rytų Danijos arba Vokietijos kaina"
    return s + "."


# ─── laiškas ─────────────────────────────────────────────────────────────────
# Laiške – šiandienos apžvalga ir savaitės išvados; schema, lentelės ir visi sąrašai su nuorodomis –
# svetainėje, pirmadienio Morning Report puslapyje (Jono sprendimas 2026-12-19).

def more_link(url: str, text: str) -> str:
    """Kvietimas į svetainę skyriaus pabaigoje – ta pati juosta kaip kasdieniame laiške."""
    return A.m_more(url, text)


def ml(url, html_text: str) -> str:
    """Pavadinimas laiške: nuoroda į šaltinį (e-TAR, kvietimas, naujiena), jei ji žinoma (Jono užduotis 2026-12-20)."""
    return A.m_src(url, html_text, INK, True) if A.https(url) else f'<b style="color:{INK};">{html_text}</b>'


def bullets(items: list[str]) -> str:
    return m_table("".join(f'<tr><td width="14" valign="top" style="padding:4px 0; font-family:{FONT}; font-size:13px; line-height:19px; color:{INK};">–</td>'
                           f'<td style="padding:4px 0; font-family:{FONT}; font-size:13px; line-height:19px; color:{INK2};">{x}</td></tr>' for x in items))


def topic_rows(rows: list[tuple[str, str, str]], url: str) -> str:
    """Temų lentelė (kaip kasdienio laiško apžvalga); tema – nuoroda į tą svetainės skyrių."""
    return m_table("".join(
        f'<tr><td width="28%" valign="top" style="padding:9px 8px 9px 0; border-top:1px solid {LINE}; font-family:{FONT}; font-size:14px; line-height:20px; font-weight:bold; color:{INK};">'
        f'{m_a(url + "#" + a, t, INK) if a else t}</td>'
        f'<td valign="top" style="padding:9px 0; border-top:1px solid {LINE}; font-family:{FONT}; font-size:14px; line-height:20px; color:{INK2};">{x}</td></tr>'
        for t, x, a in rows))


def today_inputs(w: Week):
    """Pirmadienio (šiandienos) kasdienės ataskaitos duomenys; jei dienos failai kitos datos – iš dienos archyvo (peržiūrai)."""
    inp = A.Inputs(w.data_dir, w.monday)
    iso = w.monday.isoformat()
    if inp.price is None:
        r = load(os.path.join(w.data_dir, "archyvas", f"{iso}.json")) or {}
        s = r.get("elektros_rinka")
        if isinstance(s, dict) and s.get("data") == iso and "kaina" in s:
            inp.sit = s
        h = r.get("valandos")
        if isinstance(h, list) and len(h) == 24 and all(isinstance(v, (int, float)) for v in h):
            inp.hours = [float(v) for v in h]
        n = r.get("naujienos")
        if not inp.news and isinstance(n, dict) and n.get("data") == iso and n.get("naujienos"):
            inp.news = A.news_en(n) if A.LANG == "en" else n
    return inp


def mail_today_overview(w: Week, inp) -> str:
    rows = A.overview_rows(inp)
    if not rows:
        return ""
    anchor = {tr("Elektra", "Electricity"): "mr-elektra", tr("Šiandien", "Today"): "mr-siandien", tr("Naujienos", "News"): "mr-naujienos",
              e((A.recap(inp) or {}).get("tema") or ""): "mr-isigaliojo"}
    url = A.mr_day_url(w.monday)
    inner = topic_rows([(t, x, anchor.get(t)) for t, x in rows], url) + more_link(url, tr("Visa šiandienos ataskaita su žemėlapiu ir grafikais – svetainėje",
                                                                                     "Today's full report with the map and charts – on the website"))
    return m_section(tr("Šiandienos apžvalga", "Today's overview"), f"{A.weekday_name(w.monday)}, {A.day_short(w.monday)}", inner, first=True)


def mail_band(w: Week) -> str:
    """Ryški juosta, kuri atskiria savaitės apžvalgą nuo šiandienos apžvalgos."""
    # tamsi figūra su tinkleliu, kaip kasdienio laiško pirmasis ekranas; tinklelis – atskirame langelyje be paraščių
    return (f'<tr><td style="height:30px; line-height:30px; font-size:0;">&nbsp;</td></tr>'
            f'<tr><td bgcolor="{A.D_BG}" style="background-color:{A.D_BG};{A.GRID_DARK}">'
            + m_table('<tr><td class="mr-px" style="padding:16px 36px 15px;">'
                      + m_p(tr("Savaitinė apžvalga", "Weekly review"), 20, 26, "#FFFFFF", " font-weight:bold;")
                      + m_p(e(period(w) + " · " + tr("kas lėmė kainas ir kas laukia šią savaitę", "what drove prices and what lies ahead this week")),
                            13, 19, A.D_TEXT2, " padding-top:3px;")
                      + "</td></tr>")
            + "</td></tr>")


def mail_essence(w: Week, rows) -> str:
    return m_section(tr("Savaitės esmė", "The week in brief"), None, topic_rows(rows, week_url(w, None)), first=True)


def mail_roots(w: Week, ks: dict) -> str:
    lead, rest = roots_texts(ks)
    inner = m_p(e(lead), 16, 22, INK, " font-weight:bold;") if lead else ""
    inner += "".join(m_p(e(x), 14, 21, INK2, " padding-top:6px;") for x in rest)
    cs = chain_sentence(ks)
    if cs:
        inner += m_p(e(cs), 14, 21, INK2, " padding-top:6px;")
    inner += ('<div style="height:14px; line-height:14px; font-size:0;">&nbsp;</div>'
              + A.m_button(week_url(w, "mr-kaimynu-kainos"), tr("Žiūrėti schemą ir veiksnius svetainėje →", "See the map and drivers on the website →")))
    return m_section(ks.get(f"pavadinimas_{ks_lang()}") or tr("Kas lėmė kaimynų kainas", "What drove neighbouring prices"),
                     tr("Kodėl tokios buvo kaimynų rinkų kainos – iki šaknų", "Why neighbouring markets were priced as they were – down to the roots"), inner)


def mail_electricity(w: Week, head: str, paras: list[str]) -> str:
    inner = m_p(e(head), 16, 22, INK, " font-weight:bold;") + "".join(m_p(e(t), 14, 21, INK2, " padding-top:6px;") for t in paras)
    inner += more_link(week_url(w, "mr-savaites-elektra"), tr("Kaina pagal dienas, veiksniai, kaimynai ir sąlygos – svetainėje",
                                                               "Price by day, drivers, neighbours and conditions – on the website"))
    cap_ = f"{range_lt(w.start, w.end)} · " + tr("kitos paros rinka", "day-ahead market") + ("" if w.complete else tr(" · savaitė dar nesibaigė", " · the week is not over yet"))
    return m_section(tr("Elektros rinka per savaitę", "Electricity market over the week"), cap_, inner)


def act_inst(a) -> str:
    return vert(a.get("priemusi_inst") or "") if A.LANG == "en" else A.inst_short(a.get("priemusi_inst"))


def act_about(w: Week, a) -> str:
    """Viena eilutė, apie ką aktas (data/šaltiniai/aktų-aprašai.json); angliškai – iš vertimų talpyklos (žr. A.act_about_lang)."""
    return A.act_about_lang(a, w.data_dir)


def mail_legal(w: Week, acts, note) -> str:
    if acts:
        # nuorodos tekstas – eilutė „apie ką“ (jei jos nėra – pavadinimas)
        inner = bullets([ml(a.get("url") or a.get("nuoroda"), e(act_about(w, a) or vert((a.get("pavadinimas") or "").strip())))
                         + (f' <span style="color:{INK3};">({e(act_inst(a))})</span>' if act_inst(a) else "") for a in acts[:3]])
        if len(acts) > 3:
            n = len(acts) - 3
            inner += m_p(e(tr("Dar ", "") + word_n(n, ("aktas", "aktai", "aktų"), ("more act", "more acts")) + "."), 12, 18, INK3, " padding-top:4px;")
        inner += more_link(week_url(w, "mr-savaites-aktai"), tr("Visi aktai su nuorodomis į Teisės aktų registrą – svetainėje",
                                                                "All acts with links to the Register of Legal Acts – on the website"))
    else:
        inner = m_p(e(tr("Šią savaitę energetikai aktualių teisės aktų Teisės aktų registre nepaskelbta.",
                         "No energy-related legal acts were published in the Register of Legal Acts this week.") if not note
                      else tr("Energetikai aktualių teisės aktų nerasta.", "No energy-related legal acts were found.")), 14, 21, INK2)
    if note:
        inner += m_p(e(dot(note)), 12, 18, INK3, " font-style:italic; padding-top:8px;")
    return m_section(tr("Teisės aktai", "Legislation"), tr("Teisės aktų registre paskelbti energetikai aktualūs aktai · pavadinimas atveria e-TAR",
                                                        "Energy-related acts published in the Register of Legal Acts · the title opens e-TAR"), inner)


def mail_grants(w: Week, gr) -> str:
    items = []
    for x in gr["nauji"][:3]:
        items.append(tr("Naujas: ", "New: ") + f'{ml(x.get("nuoroda"), e(short_grant(x)))} ({e(vert(x.get("institucija") or "") or "–")}, {e(start_txt(x.get("pradžia")))})')
    for x in gr["baigiasi"][:3]:
        items.append(tr(f"Baigiasi {md(x.get('pabaiga'))}: ", f"Closes {md(x.get('pabaiga'))}: ")
                     + f'{ml(x.get("nuoroda"), e(short_grant(x)))} ({e(vert(x.get("institucija") or "") or "–")})')
    if gr["planuojami"]:
        items.append(e(tr("Planuojami: ", "Planned: ") + word_n(len(gr["planuojami"]), ("kvietimas", "kvietimai", "kvietimų"), ("call", "calls")) + "."))
    inner = bullets(items) if items else m_p(tr("Paramų pokyčių šią savaitę nėra.", "No changes in grants this week."), 14, 21, INK2)
    inner += more_link(week_url(w, "mr-savaites-paramos"), tr("Visi kvietimai su sumomis, terminais ir nuorodomis – svetainėje",
                                                              "All calls with amounts, deadlines and links – on the website"))
    return m_section(tr("Paramos ir finansavimas", "Grants and funding"), tr("Elektros energetikos kvietimai: nauji, besibaigiantys ir planuojami · pavadinimas atveria kvietimą",
                                                                          "Electricity-sector calls: new, closing and planned · the title opens the call"), inner)


def mail_news(w: Week, news) -> str:
    top, rest = news[0], news[1:4]
    when = lambda x: (x.get("paskelbta") or "")[:10]
    inner = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr><td bgcolor="#F4F5F2" style="padding:12px 14px; background:#F4F5F2;">'
             + m_p(tr("Svarbiausia", "Top story"), 11, 16, INK3, " font-weight:bold;")
             + m_p(ml(top.get("nuoroda"), e(A.nf(top, "pavadinimas"))), 15, 21, INK, " font-weight:bold; padding-top:2px;")
             + m_p(e(A.nf(top, "santrauka")), 13, 19, INK2, " padding-top:4px;")
             + m_p(e(f"{vert(top.get('šaltinis') or '')} · {md(when(top))}"), 11, 16, INK3, " font-style:italic; padding-top:4px;")
             + "</td></tr></table>")
    if rest:
        inner += '<div style="height:6px; line-height:6px; font-size:0;">&nbsp;</div>' + bullets(
            [f'{ml(n.get("nuoroda"), e(A.nf(n, "pavadinimas")))} <span style="color:{INK3};">({e(vert(n.get("šaltinis") or ""))})</span>' for n in rest])
    inner += more_link(week_url(w, "mr-savaites-naujienos"), tr("Visos savaitės naujienos su nuorodomis į šaltinius – svetainėje",
                                                                "All the week's news with links to the sources – on the website"))
    return m_section(tr("Savaitės naujienos", "News of the week"), tr("Svarbiausios savaitės energetikos naujienos · antraštė atveria šaltinį",
                                                                     "The week's most important energy news · the headline opens the source"), inner)


def mail_ahead(w: Week, items) -> str:
    if not items:
        return ""
    today = w.monday
    return m_section(tr("Savaitė prieš akis", "The week ahead"), f"{range_lt(today, today + timedelta(days=6))} · "
                     + tr("terminai ir įsigaliojimai", "deadlines and legislation taking effect"), bullets([ahead_html(x, True) for x in items]))


def email(w: Week, parts: dict) -> tuple[str, str]:
    head, paras = parts["head"], parts["paras"]
    acts, acts_note, gr, news, ks = parts["acts"], parts["acts_note"], parts["gr"], parts["news"], parts["ks"]
    # antraštė – bendra su kasdieniu laišku (gintaro linija, „Enerconsult · …“, pavadinimas, laikotarpis ir nuoroda į svetainę)
    rows = A.mail_masthead(e(tr(f"Savaitės apžvalga · {period(w)}", f"Weekly review · {period(w)}")),
                           (week_url(w), tr("Atidaryti svetainėje", "Open on the website")),
                           tr("Šiandienos apžvalga ir praėjusios savaitės išvados. Schema, lentelės ir visi sąrašai su nuorodomis – svetainėje.",
                              "Today's overview and last week's conclusions. The map, tables and full lists with links are on the website."))
    if not w.complete:
        rows.append(m_tr(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#FFF4DC" style="padding:10px 12px; background:#FFF4DC; border-left:4px solid #F2A93B;">'
                         + m_p(e(dot(tr(f"Peržiūra: duomenys iki {md(w.end.isoformat())}", f"Preview: data up to {md(w.end.isoformat())}"))), 13, 19, INK) + "</td></tr></table>", "16px 36px 0"))
    today = mail_today_overview(w, parts["today"]) if parts.get("today") is not None else ""
    if today:
        rows.append(today)
    # pirmą darbo dieną po šventės – kas įsigaliojo nuo sausio 1 d. (Jono prašymas 2027-01-01); svetainėje šį skyrių įdeda ataskaita.py
    ri = parts.get("today") or SimpleNamespace(day=w.monday, data_dir=w.data_dir)
    rc = A.mail_recap(ri)
    if rc:
        rows.append(m_section(e(A.recap(ri)["antraštė"]), rc[0], rc[1], first=not today))
    rows.append(mail_band(w))
    rows.append(mail_essence(w, parts["essence"]))
    if ks:
        rows.append(mail_roots(w, ks))
    rows.append(mail_electricity(w, head, paras))
    rows.append(mail_legal(w, acts, acts_note))
    rows.append(mail_grants(w, gr))
    if news:
        rows.append(mail_news(w, news))
    ah = mail_ahead(w, parts["ahead"])
    if ah:
        rows.append(ah)
    rows.append(m_tr(A.m_button(week_url(w), tr("Visa savaitės apžvalga svetainėje →", "The full weekly review on the website →")), "26px 36px 0"))
    if A.LANG == "en":
        foot = (m_p("See you next Monday.", 16, 22, INK, " font-weight:bold;")
                + m_p(f'The daily Morning Report with the market map and archive – {m_a(A.MR_URL_EN, "enerconsult.lt/en/morning-report")}.', 12, 18, INK2, " padding-top:8px;")
                + m_p(f'Was this forwarded to you? {m_a(A.MR_URL_EN + "#subscribe", "Subscribe")}.', 12, 18, INK2, " padding-top:6px;"))
    else:
        foot = (m_p("Iki kito pirmadienio.", 16, 22, INK, " font-weight:bold;")
                + m_p(f'Kasdienė Morning Report ataskaita su rinkos žemėlapiu ir archyvu – {m_a(A.MR_URL, "enerconsult.lt/morning-report")}.', 12, 18, INK2, " padding-top:8px;")
                + m_p(f'Gavote persiųstą laišką? {m_a(A.MR_URL + "#prenumerata", "Užsiprenumeruokite")}.', 12, 18, INK2, " padding-top:6px;"))
    rows.append(m_tr(f'<div style="border-top:1px solid {LINE}; padding-top:18px;">' + foot
                     + m_p(A.unsub_line(), 12, 18, INK2, " padding-top:6px;")
                     + f'<p style="margin:14px 0 0; padding-top:12px; border-top:1px solid #A6A6A6; font-family:{FONT}; font-size:11px; line-height:16px; text-align:center; color:{INK3};">Morning Report · {m_a(A.site_url(), "MB Enerconsult", INK3)} · {m_a(A.privacy_url(), tr("Privatumo politika", "Privacy policy"), INK3)}</p></div>',
                     "26px 36px 28px"))
    body = "\n".join(rows)
    pre = (roots_texts(ks)[0] if ks and roots_texts(ks)[0] else head)
    html_ = A.mail_document(f"Morning Report · {tr('savaitės apžvalga', 'weekly review')} · {range_lt(w.start, w.end)}", pre, body)
    subject = f"Morning Report · {tr('savaitės apžvalga', 'weekly review')} · {range_lt(w.start, w.end)} · LT {num(float(w.W.LT.mean()), 0)} €/MWh".replace(NB, " ")
    return html_, subject


# ─── svetainė: savaitės apžvalgos dalis pirmadienio puslapyje ──────────────
# Fragmentą (public/savaitė/skiltis.html) ataskaita.py pirmadienį įterpia į dienos puslapį po apžvalgos.
# Svetainės valymas leidžia tik „mr-“ klases ir id, nuorodas http(s), stilius – tik SVG elementuose.

WORD_DIR = {"kelia": ("▲ kelia kainą", "▲ raises the price"), "mažina": ("▼ mažina kainą", "▼ lowers the price"), "neutralu": ("– neutralu", "– neutral")}
SEV_WEB = {"kritinė": "high", "didelė": "high", "vidutinė": "medium", "maža": "low"}


def w_section(sid: str, title: str, sub: str | None, body: list[str]) -> str:
    o = [f'<section class="mr-block" id="{sid}">', f'<h2 class="mr-h">{e(title)}</h2>']
    if sub:
        o.append(f'<p class="mr-sub">{e(sub)}</p>')
    return "\n".join(o + [b for b in body if b] + ["</section>"])


def w_h3(title: str, sub: str | None = None) -> str:
    return f'<h3 class="mr-h3">{e(title)}</h3>' + (f'\n<p class="mr-sub">{e(sub)}</p>' if sub else "")


def w_table(head: list[str], rows: list[list[str]]) -> str:
    return ('<table class="mr-table">\n<thead><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead>\n<tbody>\n"
            + "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "\n</tbody>\n</table>")


def w_link(url, text: str) -> str:
    return f'<a href="{A.ea(A.clean_url(url))}">{text}</a>' if A.https(url) else text


def w_overview(w: Week, rows) -> str:
    li = "\n".join(f'<li class="mr-sip-row"><span class="mr-sip-topic">{t}</span><span class="mr-sip-text">{x}</span></li>' for t, x, _ in rows)
    return w_section("mr-savaite", tr("Savaitinė apžvalga", "Weekly review"),
                     period(w) + " · " + tr("praėjusios savaitės kainos ir jų šaknys, teisės aktai, paramos ir naujienos",
                                            "last week's prices and their roots, legislation, grants and news"),
                     ['<ul class="mr-sip">', li, "</ul>"])


def w_roots(w: Week, ks: dict) -> str:
    L = ks_lang()
    lead, rest = roots_texts(ks)
    body = [f'<p class="mr-headline">{e(lead)}</p>' if lead else ""] + [f'<p class="mr-text">{e(x)}</p>' for x in rest]
    try:
        S = schema_module()
        svg = S.svg(S.week_data(w.data_dir, w.monday), ks, L)
        body.append('<figure class="mr-fig mr-fig-map mr-fig-dark">\n<figcaption class="mr-cap">'
                    + e(tr("Kainų žemėlapis: savaitės vidurkiai, €/MWh; rodyklės – vidutiniai srautai; gintarinė linija – kainų grandinė iki Lietuvos",
                           "Price map: weekly averages, €/MWh; arrows – average flows; amber line – the price chain to Lithuania"))
                    + "</figcaption>\n" + svg + "\n</figure>")
        body.append(f'<p class="mr-note">{e(tr("Lietuvos jungtys – kitos paros prekybos grafikai, kitos – fiziniai srautai; taškinė linija – mažiau nei 100 MW; zonų ribos Švedijoje ir Norvegijoje – apytikslės. Skaičiai žymose – veiksnių numeriai žemiau.", "Lithuanian interconnectors show day-ahead trade schedules, the others physical flows; dotted line – under 100 MW; zone borders in Sweden and Norway are approximate. Numbers in the tags refer to the drivers below."))}</p>')
    except Exception as exc:                          # be žemėlapio blokas vis tiek rodomas
        print(f"Kainos šaknų žemėlapio nubraižyti nepavyko: {exc!r}", file=sys.stderr)
    ch = ks.get("grandinė") or {}
    kz = ch.get("kainos") or {}
    eur = f"{NB}€/MWh"
    k = ch.get("kilmė") or {}
    if k:
        names = {"SE4": tr("Švedija (SE4)", "Sweden (SE4)"), "PL": tr("Lenkija", "Poland"), "FI": tr("Suomija per Estiją ir Latviją", "Finland via Estonia and Latvia"),
                 "Baltija": tr("Baltijos šalių kaina", "Common Baltic price"), "LT": tr("Atskira Lietuvos kaina", "Separate Lithuanian price")}
        notes = {"SE4": f"{num(kz['SE4'], 0)}{eur}" if kz.get("SE4") else "", "PL": f"{num(kz['PL'], 0)}{eur}" if kz.get("PL") else "",
                 "FI": f"{num(kz['FI'], 0)}{eur}" if kz.get("FI") else "", "Baltija": tr("LT, LV ir EE elektrinės", "LT, LV and EE power plants"),
                 "LT": tr("visos jungtys pilnos", "all interconnectors full")}
        kp = [A._kpi(names.get(z, z), str(v), "%", e(notes.get(z, ""))) for z, v in sorted(k.items(), key=lambda t: -t[1]) if v > 0]
        body.append(w_h3(tr("Iš kur atėjo Lietuvos kaina", "Where the Lithuanian price came from"), tr("savaitės valandų dalis", "share of the week's hours")))
        body.append('<div class="mr-kpis">\n' + "\n".join(kp) + "\n</div>")
    c = ch.get("se4_sutampa") or {}
    if c:
        kp = [A._kpi(tr("Rytų Danija arba Vokietija", "Eastern Denmark or Germany"), str(c.get("žemynas", 0)), "%",
                     e(f"DK2 {num(kz['DK2'], 0)}, DE {num(kz['DE'], 0)}{eur}" if kz.get("DK2") and kz.get("DE") else ""))]
        if c.get("tik_SE3"):
            kp.append(A._kpi(tr("Tik vidurio Švedija (SE3)", "Central Sweden (SE3) only"), str(c["tik_SE3"]), "%", e(f"{num(kz['SE3'], 0)}{eur}" if kz.get("SE3") else "")))
        if c.get("atskira"):
            kp.append(A._kpi(tr("Atskira SE4 kaina", "Separate SE4 price"), str(c["atskira"]), "%", e(tr("nesutapo su kaimynais", "matched no neighbour"))))
        body.append(w_h3(tr("Su kuo sutapo Švedijos SE4 kaina", "What the Swedish SE4 price matched"), tr("savaitės valandų dalis", "share of the week's hours")))
        body.append('<div class="mr-kpis">\n' + "\n".join(kp) + "\n</div>")
    kp = []
    rows = [r for r in ks.get("šaknys") or [] if r.get("rodyti")]
    for i, r in enumerate(rows, 1):
        d_ = r.get("skaitmenys", 1)
        word = WORD_DIR.get(r.get("poveikis"), ("", ""))[1 if L == "en" else 0]
        if r.get("stipru") and r.get("poveikis") in ("kelia", "mažina"):
            word = word.replace("kelia", "stipriai kelia").replace("mažina", "stipriai mažina").replace("raises", "strongly raises").replace("lowers", "strongly lowers")
        note = tr(f"įprastai {num(r['įprasta'], d_)}{NB}{r['vnt']}", f"usually {num(r['įprasta'], d_)}{NB}{r['vnt']}") + f" · {word}"
        if r.get("raktas") == "rez_pN" and r.get("rekordas") and r.get("nuo_metų"):
            note += tr(f" · mažiausia nuo {r['nuo_metų']} m.", f" · lowest since {r['nuo_metų']}")
        kp.append(A._kpi(e(f"{i}. {r.get(f'pavadinimas_{L}') or r.get('raktas')}"), num(r["reikšmė"], d_), e(r["vnt"]), e(note)))
    if kp:
        body.append(w_h3(tr("Veiksniai", "Drivers"), tr("savaitės vidurkis ir įprastas šio metų laiko lygis", "weekly average and the usual level for this time of year")))
        body.append('<div class="mr-kpis">\n' + "\n".join(kp) + "\n</div>")
    extra = list(ks.get(f"pastabos_{L}") or []) + list(ks.get(f"išnašos_{L}") or [])
    if extra:
        body.append(f'<p class="mr-text">{e(" ".join(extra))}</p>')
    body.append(f'<p class="mr-note">{e(tr("Duomenys: ENTSO-E (kainos, gamyba, vartojimas, srautai, rezervuarai), Litgrid. Įprastas lygis – to paties metų laiko ankstesnių metų mediana, perskaičiuota pagal dabartinę įrengtąją galią; rezervuarams – tos savaitės 2015 m. ir vėlesnių metų mediana. Skaičiavimai – MB Enerconsult.", "Data: ENTSO-E (prices, generation, consumption, flows, reservoirs), Litgrid. The usual level is the median for the same time of year in earlier years, rescaled to today’s installed capacity; for reservoirs, the median for the same week since 2015. Calculations by MB Enerconsult."))}</p>')
    return w_section("mr-kaimynu-kainos", ks.get(f"pavadinimas_{L}") or tr("Kas lėmė kaimynų kainas", "What drove neighbouring prices"),
                     tr("Kodėl tokios buvo kaimynų rinkų kainos – iki šaknų", "Why neighbouring markets were priced as they were – down to the roots"), body)


def w_electricity(w: Week, head: str, paras: list[str]) -> str:
    body = [f'<p class="mr-headline">{e(head)}</p>'] + [f'<p class="mr-text">{e(t)}</p>' for t in paras]
    dd = w.daily()
    body.append(w_h3(tr("Kaina pagal dienas", "Price by day"), tr("paros vidurkiai, €/MWh; priežastis – pagrindinis dienos veiksnys",
                                                                   "daily averages, €/MWh; reason – the main driver of the day")))
    body.append(w_table([tr("Diena", "Day"), tr("Kaina, €/MWh", "Price, €/MWh"), tr("Priežastis", "Reason")],
                        [[f"{wd_short(d)} {d.month:02d}-{d.day:02d}", f"<b>{num(r.LT)}</b>", e(day_reason(w, d))] for d, r in dd.iterrows()]))
    c, norm, price, n = w.contributions()
    if c:
        names = A.en().DRIVER_NAMES if A.LANG == "en" else dict(A.DRIVERS)
        items = sorted([(v, k, names.get(k, k)) for k, v in c.items() if k != "kita"], key=lambda t: -t[0]) + [(c.get("kita", 0.0), "kita", A.other_name())]
        li = []
        for v, key, name in items:
            r_ = round(v)
            cls = "mr-other" if key == "kita" or r_ == 0 else ("mr-raise" if r_ > 0 else "mr-lower")
            li.append(f'<li class="mr-driver {cls}" data-value="{r_}"><span class="mr-driver-name">{name}</span><span class="mr-driver-val">{sgn(r_)}</span></li>')
        body.append('<div class="mr-drivers">\n' + w_h3(tr("Kas lėmė kainą per savaitę", "What drove the price over the week"),
                                                         tr("dienų nuokrypių nuo įprastos kainos vidurkis, €/MWh", "average of daily deviations from the normal price, €/MWh")
                                                         + f" ({word_n(n, ('diena', 'dienos', 'dienų'), ('day', 'days'))})")
                    + '\n<ul class="mr-driver-list">\n' + "\n".join(li) + "\n</ul>"
                    + f'\n<p class="mr-driver-total">{tr("įprastomis sąlygomis", "normal conditions")} <b>{num(norm, 0)}</b> → {tr("per savaitę", "this week")} <b>{num(price)}</b> '
                    f'<span class="mr-delta">{sgn(price - norm)}</span></p>'
                    + f'\n<p class="mr-keys"><span class="mr-key mr-raise">{tr("kelia kainą", "raises the price")}</span><span class="mr-key mr-lower">{tr("mažina kainą", "lowers the price")}</span>'
                    f'<span class="mr-key mr-other">{tr("kita", "other")}</span></p>\n</div>')
    W, P = w.W, w.P

    def flow(a, b):
        v = float((W[a] - W[b]).mean()) if a in W and b in W else None
        if v is None or np.isnan(v) or abs(v) < 5:
            return "–"
        return tr(f"į LT {num(v, 0)}", f"to LT {num(v, 0)}") if v > 0 else tr(f"iš LT {num(-v, 0)}", f"from LT {num(-v, 0)}")
    zn = tr({"LT": "Lietuva", "LV": "Latvija", "SE4": "Švedija (SE4)", "PL": "Lenkija", "FI": "Suomija", "EE": "Estija"},
            {"LT": "Lithuania", "LV": "Latvia", "SE4": "Sweden (SE4)", "PL": "Poland", "FI": "Finland", "EE": "Estonia"})
    rows = []
    for z, fl in (("LT", None), ("LV", ("prekyba_LV_LT", "prekyba_LT_LV")), ("SE4", ("prekyba_SE4_LT", "prekyba_LT_SE4")),
                  ("PL", ("prekyba_PL_LT", "prekyba_LT_PL")), ("FI", None), ("EE", None)):
        prv = float(P[z].mean()) if len(P) else None
        rows.append([f"<b>{zn[z]}</b>", f"<b>{num(float(W[z].mean()))}</b>", num(prv) if prv is not None else "–", flow(*fl) if fl else "–"])
    body.append(w_h3(tr("Kaimynai", "Neighbours"), tr("savaitės vidurkiai; srautas – kitos paros prekybos grafikų vidurkis, MW",
                                                       "weekly averages; flow – average of day-ahead trade schedules, MW")))
    body.append(w_table([tr("Zona", "Zone"), tr("Kaina, €/MWh", "Price, €/MWh"), tr("Ankstesnė sav.", "Previous week"), tr("Srautas, MW", "Flow, MW")], rows))
    cur_g, prv_g = w.gas_week()
    rows = []
    for lbl, a_, b_, unit_ in ((tr("Vartojimas", "Consumption"), W.load.mean(), P.load.mean() if len(P) else None, "MW"),
                               (tr("Vėjas", "Wind"), W.wind.mean(), P.wind.mean() if len(P) else None, "MW"),
                               (tr("Saulė", "Solar"), W.sol.mean(), P.sol.mean() if len(P) else None, "MW"),
                               (tr("Dujos (TTF)", "Gas (TTF)"), cur_g.ttf_eur_mwh.mean() if len(cur_g) else None, prv_g.ttf_eur_mwh.mean() if len(prv_g) else None, "€/MWh"),
                               (tr("Taršos leidimai (ATL)", "Emission allowances (EUA)"), cur_g.eua_eur_t.mean() if len(cur_g) else None,
                                prv_g.eua_eur_t.mean() if len(prv_g) else None, "€/t")):
        d_ = 0 if unit_ == "MW" else 1
        rows.append([f"<b>{lbl}</b>", f"<b>{num(a_, d_)}{NB}{unit_}</b>" if a_ is not None and not pd.isna(a_) else "–",
                     f"{num(b_, d_)}{NB}{unit_}" if b_ is not None and not pd.isna(b_) else "–"])
    body.append(w_h3(tr("Sąlygos", "Conditions"), tr("savaitės vidurkiai; vėjas, saulė ir vartojimas – kitos paros prognozės",
                                                     "weekly averages; wind, solar and consumption are day-ahead forecasts")))
    body.append(w_table([tr("Rodiklis", "Indicator"), tr("Per savaitę", "This week"), tr("Ankstesnė sav.", "Previous week")], rows))
    body.append(f'<p class="mr-note">{e(tr("Šaltiniai: ENTSO-E, Elering, Litgrid, EEX, ICE (TTF). Skaičiavimai – MB Enerconsult.", "Sources: ENTSO-E, Elering, Litgrid, EEX, ICE (TTF). Calculations by MB Enerconsult."))}</p>')
    sub = f"{range_lt(w.start, w.end)} · " + tr("kitos paros rinka", "day-ahead market") + ("" if w.complete else tr(" · savaitė dar nesibaigė", " · the week is not over yet"))
    return w_section("mr-savaites-elektra", tr("Elektros rinka per savaitę", "Electricity market over the week"), sub, body)


def w_legal(w: Week, acts, note) -> str:
    if acts:
        rows = []
        for a in acts:
            title = w_link(a.get("url") or a.get("nuoroda"), e(vert((a.get("pavadinimas") or "").strip())))
            area = vert(a.get("sritis") or "")
            pub = (a.get("paskelbta_tar") or "")[:10]
            rows.append([e(act_about(w, a) or "–"), title + (f"<br>{e(area)}" if area else ""), e(f"{act_inst(a)}, {pub}".strip(", ")), e(A.act_effective(a, w.data_dir) or "–")])
        body = [w_table([tr("Apie ką", "What it is about"), tr("Aktas", "Act"), tr("Institucija, paskelbta", "Institution, published"), tr("Įsigalioja", "In force from")], rows)]
    else:
        body = [f'<p class="mr-text">{e(tr("Šią savaitę energetikai aktualių teisės aktų Teisės aktų registre nepaskelbta.", "No energy-related legal acts were published in the Register of Legal Acts this week.") if not note else tr("Energetikai aktualių teisės aktų nerasta.", "No energy-related legal acts were found."))}</p>']
    if note:
        body.append(f'<p class="mr-note">{e(dot(note))}</p>')
    return w_section("mr-savaites-aktai", tr("Teisės aktai", "Legislation"), tr("Teisės aktų registre paskelbti energetikai aktualūs aktai · e-tar.lt",
                                                                               "Energy-related acts published in the Register of Legal Acts · e-tar.lt"), body)


def w_grants(w: Week, gr) -> str:
    def table(xs, show_end=True):
        rows = []
        for x in xs:
            name = w_link(x.get("nuoroda"), e(short_grant(x)))
            who = vert(x.get("institucija") or "") or "–"
            if x.get("pareiškėjai"):
                who += f" · {vert(x['pareiškėjai'])}"
            when = mmdd(x.get("pabaiga")) if show_end and x.get("pabaiga") else start_txt(x.get("pradžia"))
            rows.append([f"{name}<br>{e(who)}", e(fmt_sum(x.get("suma"))), e(when)])
        return w_table([tr("Kvietimas", "Call"), tr("Suma", "Amount"), tr("Terminas", "Deadline") if show_end else tr("Pradžia", "Opens")], rows)
    body = []
    if gr["nauji"]:
        body += [w_h3(tr("Nauji ir prasideda", "New and opening")), table(gr["nauji"], show_end=False)]
    if gr["baigiasi"]:
        body += [w_h3(tr("Baigiasi per 14 dienų", "Closing within 14 days")), table(gr["baigiasi"])]
    if gr["planuojami"]:
        pl = sorted(gr["planuojami"], key=lambda x: (0 if d_iso(x.get("pradžia")) else 1, x.get("pradžia") or "", -sum_mln(x.get("suma"))))
        body += [w_h3(tr("Planuojami", "Planned"), tr("pirmiausia – su žinoma pradžios data", "those with a known start date first")), table(pl, show_end=False)]
    if not body:
        body = [f'<p class="mr-text">{e(tr("Paramų pokyčių šią savaitę nėra.", "No changes in grants this week."))}</p>']
    note = tr(f"Iš viso stebima atvirų kvietimų: {gr['atviri']}", f"Open calls monitored in total: {gr['atviri']}")
    if gr.get("atnaujinta"):
        note += tr(f"; būsena – {md(gr['atnaujinta']).rstrip('.')}", f"; status as of {md(gr['atnaujinta'])}")
    body.append(f'<p class="mr-note">{e(dot(note) + tr(" Šaltiniai: APVA, ES investicijos, LEA, ILTE, Inovacijų agentūra, Energetikos ministerija.", " Sources: APVA, ES investicijos, LEA, ILTE, Innovation Agency Lithuania, Ministry of Energy."))}</p>')
    return w_section("mr-savaites-paramos", tr("Paramos ir finansavimas", "Grants and funding"), tr("Elektros energetikos kvietimai: nauji, besibaigiantys ir planuojami",
                                                                                                "Electricity-sector calls: new, closing and planned"), body)


def w_news(w: Week, news) -> str:
    o = ['<div class="mr-news-list">']
    for n in news:
        sev = SEV_WEB.get(n.get("svarba"))
        cls = "mr-news" + (f" mr-sev-{sev}" if sev else "")
        title = w_link(n.get("nuoroda"), e(A.nf(n, "pavadinimas")))
        reg = A.region_name(n["regionas"]) if n.get("regionas") in A.REGIONS else ""
        src = f"{vert(n.get('šaltinis') or '')} · {md((n.get('paskelbta') or '')[:10])}"
        o.append(f'<article class="{cls}"><p class="mr-news-meta"><span class="mr-region">{e(reg)}</span><span class="mr-source">{e(src)}</span></p>'
                 f'<h3 class="mr-news-topic">{title}</h3><p class="mr-news-text">{e(A.nf(n, "santrauka"))}</p></article>')
    o.append("</div>")
    return w_section("mr-savaites-naujienos", tr("Savaitės naujienos", "News of the week"),
                     tr("Svarbiausios savaitės energetikos naujienos · šaltinis – prie kiekvienos naujienos", "The week's most important energy news · source given with each item"), o)


def w_ahead(w: Week, items) -> str:
    if not items:
        return ""
    today = w.monday
    return w_section("mr-savaite-pries-akis", tr("Savaitė prieš akis", "The week ahead"),
                     f"{range_lt(today, today + timedelta(days=6))} · " + tr("terminai ir įsigaliojimai", "deadlines and legislation taking effect"),
                     [f'<p class="mr-text">– {ahead_html(x, False)}</p>' for x in items])


def web_fragment(w: Week, parts: dict) -> str:
    ks = parts["ks"]
    blocks = [w_overview(w, parts["essence"]),
              w_roots(w, ks) if ks else "",
              w_electricity(w, parts["head"], parts["paras"]),
              w_legal(w, parts["acts"], parts["acts_note"]),
              w_grants(w, parts["gr"]),
              w_news(w, parts["news"]) if parts["news"] else "",
              w_ahead(w, parts["ahead"])]
    return "\n\n".join(b for b in blocks if b) + "\n"


def site_ok(frag: str) -> list[str]:
    """Patikra pagal svetainės valymo taisykles: ko svetainė neparodytų."""
    bad = []
    bad += [f"klasė {c}" for cl in re.findall(r'class="([^"]*)"', frag) for c in cl.split() if not c.startswith("mr-")]
    bad += [f"id {i}" for i in re.findall(r'\bid="([^"]*)"', frag) if not re.fullmatch(r"mr-[\w-]+", i)]
    bad += [f"url({u})" for u in re.findall(r"url\(([^)]*)\)", frag) if not u.startswith("#mr-")]
    html_only = re.sub(r"<svg\b.*?</svg>", "", frag, flags=re.S)
    if "style=" in html_only:
        bad.append("style ne SVG elemente")
    bad += [f"nuoroda {h}" for h in re.findall(r'href="([^"]*)"', html_only) if not re.match(r"(https?://|mailto:)", h)]
    return bad


def main() -> None:
    args = sys.argv[1:]
    data_dir = os.path.join(ROOT, "data")
    out_dir = os.path.join(ROOT, "public", "savaitė")
    iki = None
    if "--data" in args:
        data_dir = args[args.index("--data") + 1]
    if "--out" in args:
        out_dir = args[args.index("--out") + 1]
    if "--iki" in args:
        iki = date.fromisoformat(args[args.index("--iki") + 1])
    if "--kalba" in args:
        A.LANG = args[args.index("--kalba") + 1]
        if A.LANG not in ("lt", "en"):
            sys.exit(f"Nežinoma kalba: {A.LANG}")
        if A.LANG == "en" and "--out" not in args:
            out_dir = os.path.join(ROOT, "public", "en", "savaitė")
    A.DATA_DIR = data_dir
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--data", "--out", "--iki", "--kalba"))]
    today = date.fromisoformat(pos[0]) if pos else datetime.now(VLN).date()
    monday = today - timedelta(days=today.weekday())
    w = Week(data_dir, monday, iki)
    head, paras = electricity_summary(w)
    acts, acts_note = legal_acts(w)
    gr = grants(w)
    news = week_news(w)
    parts = {"head": head, "paras": paras, "acts": acts, "acts_note": acts_note, "gr": gr, "news": news, "ks": ks_block(w),
             "essence": essence_rows(w, acts, acts_note, gr, news), "ahead": ahead_items(w, gr, acts), "today": None}
    try:
        parts["today"] = today_inputs(w)
    except Exception as exc:                          # be šiandienos apžvalgos laiškas vis tiek siunčiamas
        print(f"Šiandienos apžvalgos duomenų nėra: {exc!r}", file=sys.stderr)
    if not parts["ks"]:
        print("Kainos šaknų bloko šiam pirmadieniui nėra (data/savaitė/kainos-šaknys.json) – apžvalga be jo.", file=sys.stderr)
    mail, subject = email(w, parts)
    frag = None
    try:
        frag = web_fragment(w, parts)
        bad = site_ok(frag)
        if bad:
            print(f"Svetainės daliai netinka: {bad[:5]} – svetainėje savaitės apžvalgos nebus.", file=sys.stderr)
            frag = None
    except Exception as exc:                          # be svetainės dalies laiškas vis tiek siunčiamas
        print(f"Svetainės dalies pagaminti nepavyko: {exc!r}", file=sys.stderr)
    os.makedirs(out_dir, exist_ok=True)

    def write(rel, text):
        with open(os.path.join(out_dir, rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    bad = re.findall(r'style="[^"]*[{}\[\]][^"]*"', mail)
    if bad or not re.fullmatch(r"#[0-9A-Fa-f]{6}", LINE):
        sys.exit(f"Sugadinti stiliai savaitės apžvalgoje ({len(bad)}), pvz. {bad[:1]} – nesiunčiama")
    write("laiskas.html", mail)
    assert A.unsub_line() in mail
    write("laiskas-brevo.html", mail.replace(A.unsub_line(), A.brevo_footer_lines()))
    write("tema.txt", subject + "\n")
    # svetainės dalis pirmadienio puslapiui (ataskaita.py ją įterpia, kai data.txt sutampa su ataskaitos data)
    if frag:
        write("skiltis.html", frag)
    elif os.path.exists(os.path.join(out_dir, "skiltis.html")):
        os.remove(os.path.join(out_dir, "skiltis.html"))      # kad neliktų praėjusios savaitės
    write("data.txt", monday.isoformat())
    print(f"Savaitės apžvalga {w.start}–{w.end} ({'pilna' if w.complete else 'dalinė'}, {A.LANG}): laiškas {len(mail)} B, "
          f"svetainė {len(frag) if frag else 0} B → {out_dir}", file=sys.stderr)


if __name__ == "__main__":
    main()
