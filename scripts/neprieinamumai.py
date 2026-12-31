#!/usr/bin/env python3
"""
Elektrinių neprieinamumai Baltijos šalyse — MB Enerconsult
===========================================================
Kiek elektrinių galios (MW) šiandien neprieinama Lietuvoje, Latvijoje ir Estijoje, kokio tipo elektrinėse ir dėl ko
(remontai ar neplanuoti atsijungimai) bei kiek įprasta šiuo metų laiku. Ataskaitoje – be eurų: kainos modelis šių duomenų
nenaudoja (2026-12-29 vertinimas parodė, kad jo tikslumo jie nepagerina – projekto dokumentas
„neprieinamumų-veiksnio-vertinimas“). Skaidymas pagal tipą ir priežastį – Jono prašymas 2026-12-30.

Šaltinis – ENTSO-E Transparency Platform: A80 (generavimo blokai) ir A77 (visa elektrinė). Ten skelbiami 100 MW ir didesni
pokyčiai; vėjo ir saulės parkų pranešimų Baltijos šalims 2022–2026 m. nebuvo nė vieno. Nord Pool UMM juos turi, bet jo sąlygos
(REMIT UMM Services General Terms, 11 sk.; API General Terms, 9.2 p.) be raštiško sutikimo duomenų viešinti neleidžia.
Į saugyklą rašomos suvestinės – MW pagal šalį ir tipą. Pavadinimai (Jono sprendimas 2026-12-31) – tik agregatų iš sąrašo
„ištekliai/patvirtinti-neprieinamumai.json“: juos tvirtina Jonas, kai apie tą patį neprieinamumą yra vieša žinia. Kitų agregatų
ar elektrinių pavadinimų ir kodų nėra nei failuose, nei žurnale.

Skaičiavimas (toks pat kaip vertinime):
  1. imama paskutinė kiekvieno pranešimo versija; atšaukti (A09) ir atsiimti (A13) pranešimai išmetami;
  2. blokas kiekvieną valandą: neprieinama = įrengta − prieinama galia; keli to paties bloko pranešimai nesumuojami –
     imamas didžiausias; nepilna valanda sveriama pagal trukmę;
  3. elektrinė: blokų suma arba visos elektrinės pranešimas – kuris didesnis, bet ne daugiau nei elektrinės galia;
  4. tipai: kaupikliai (hidroakumuliacinės B10 ir baterijos B25), vėjas (B18, B19), saulė (B16), kitos (dujinės, skalūnų ir pan.);
  5. priežastis: planuota (A53) – remontai, neplanuota (A54) – atsijungimai ir užsitęsę remontai, todėl „avarija“ nevadinama;
  6. para – Vilniaus laiku, paros reikšmė – valandų vidurkis;
  7. įprastas lygis – tų pačių kalendorinių dienų ±15 d. reikšmės nuo 2022 m. iki praėjusių metų: vidurinis trečdalis (P33–P67,
     dešimčių tikslumu). Skaičiuojamas ir iš viso, ir kiekvienam tipui, ir priežasčiai (Jono prašymas 2026-12-30: matyti, ar
     padidėję, ar sumažėję). Ribos – kaip kitų sąlygų („rinkos situacija.py“ status: P10, P33, P67, P90); skirtumas iki 25 MW
     nuo įprasto lygio pokyčiu nelaikomas, o „gerokai“ rašoma tik nuo 100 MW skirtumo.
„Po aukciono“ – kiek neplanuotų MW paskelbta po D−1 12:00 CET: kitos paros aukciono dalyviai šių pranešimų dar negalėjo matyti.

Išvestis:
  data/neprieinamumai.json            šios dienos suvestinė; nepavykus – „klaida“, ataskaitoje jos tada nėra. „agregatai“ –
                                      šiandien neprieinami patvirtinti agregatai (pavadinimas, MW, nuoroda į žinią)
  data/istorija/neprieinamumai.csv    paros reikšmės nuo 2022-01-01; kas rytą perrašomos paskutinės 7 dienos ir šiandiena

Naudojimas:
  python scripts/neprieinamumai.py 2026-12-30 [--data data]
Aplinkos kintamasis: ENTSOE_TOKEN
"""

import csv
import io
import json
import math
import os
import re
import statistics
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://web-api.tp.entsoe.eu/api"
EIC = {"LT": "10YLT-1001A0008Q", "LV": "10YLV-1001A00074", "EE": "10Y1001A1001A39I"}
TYPES = ("A80", "A77")                      # blokai, visa elektrinė
CANCELLED = ("A09", "A13")                  # atšaukta, atsiimta
GROUP = {"B10": "kaupikliai", "B25": "kaupikliai", "B16": "saulė", "B18": "vėjas", "B19": "vėjas"}      # visa kita – „kitos“
KINDS = ("kitos", "kaupikliai", "vėjas", "saulė")
FUEL = {"B01": "biomasė", "B02": "anglis", "B03": "dujos", "B04": "dujos", "B05": "anglis", "B06": "mazutas", "B07": "skalūnai",
        "B10": "hidroakumuliacinės", "B25": "baterijos", "B11": "hidro", "B12": "hidro", "B14": "branduolinės", "B17": "atliekos"}
PLANNED = "A53"                             # A54 – neplanuotas
PAGE = 200
VLN, CET, UTC = ZoneInfo("Europe/Vilnius"), ZoneInfo("Europe/Brussels"), timezone.utc
FIRST_YEAR, HALF_WINDOW, REWRITE = 2022, 15, 7
TOLERANCE, FAR = 25, 100                    # MW – mažesnis skirtumas nuo įprasto lygio pokyčiu nelaikomas; „gerokai“ – tik nuo tokio skirtumo
WORDS = ("gerokai mažesnė nei įprasta", "mažesnė nei įprasta", "įprasta", "didesnė nei įprasta", "gerokai didesnė nei įprasta")
HEAD = ["data", "iš_viso", "lt", "lv", "ee", "planuota", "neplanuota", "kitos", "kaupikliai", "vėjas", "saulė"]
BUDGET = 170                                # s – po tiek laiko versijų istorijos nebeklausiama
APPROVED = os.path.join(HERE, "ištekliai", "patvirtinti-neprieinamumai.json")
NEEDED = ("kodas", "pavadinimas", "pavadinimas_en", "priežastis", "priežastis_en", "šaltinis", "nuoroda", "žinios_data", "įvykio_pradžia", "galioja_iki", "patvirtinta")
SHOWN = ("pavadinimas", "pavadinimas_en", "priežastis", "priežastis_en", "pabaiga", "pabaiga_en", "šaltinis", "nuoroda", "žinios_data")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def clean(t) -> str:
    return re.sub(r"securityToken=[^&\s'\")]+", "securityToken=***", str(t))


# ─── ENTSO-E užklausos ───────────────────────────────────────────────────────

def get(params: dict, token: str, tries: int = 3) -> list[bytes]:
    """Vienos užklausos XML failai; „nėra duomenų“ – tuščias sąrašas. Nepavykus – RuntimeError."""
    import requests
    last = ""
    for k in range(tries):
        if k:
            time.sleep(4 * k)
        try:
            r = requests.get(URL, params=dict(params, securityToken=token), timeout=50)
        except requests.RequestException as exc:
            last = type(exc).__name__
            continue
        if r.status_code == 200 and r.content[:2] == b"PK":
            try:
                z = zipfile.ZipFile(io.BytesIO(r.content))
                return [z.read(n) for n in z.namelist()]
            except zipfile.BadZipFile:
                last = "sugadintas zip"
                continue
        txt = r.text[:1500]
        if "No matching data" in txt:
            return []
        m = re.search(r"<text>(.*?)</text>", txt, re.S)
        last = f"HTTP {r.status_code} {clean((m.group(1) if m else txt)[:160])}".strip()
        if r.status_code in (400, 401, 403):
            break
    raise RuntimeError(last or "nežinoma klaida")


def _l(el) -> str:
    return el.tag.split("}")[-1]


def _kids(el, name: str) -> list:
    return [c for c in el if _l(c) == name]


def _txt(el, name: str) -> str:
    for c in el:
        if _l(c) == name:
            return (c.text or "").strip()
    return ""


def _time(s: str) -> datetime | None:
    s = (s or "").strip().replace("Z", "")
    for f in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, f).replace(tzinfo=UTC)
        except ValueError:
            pass
    return None


def _minutes(s: str) -> float:
    m = re.fullmatch(r"P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", s or "")
    if not m:
        return 0
    y, mo, d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
    return y * 525600 + mo * 43200 + d * 1440 + h * 60 + mi + sec / 60


def parse(xml: bytes, zone: str) -> list[dict]:
    """Pranešimas → eilutės: vienas prieinamos galios intervalas – viena eilutė."""
    root = ET.fromstring(xml)
    status = next((_txt(c, "value") for c in _kids(root, "docStatus")), "")
    try:
        rev = int(_txt(root, "revisionNumber") or 1)
    except ValueError:
        rev = 1
    base = {"zona": zone, "tipas": _txt(root, "type"), "mrid": _txt(root, "mRID"), "versija": rev,
            "sukurta": _time(_txt(root, "createdDateTime")), "būsena": status}
    rows = []
    for ts in _kids(root, "TimeSeries"):
        g = lambda n: _txt(ts, "production_RegisteredResource." + n)
        plant = g("mRID") or g("name")
        unit = g("pSRType.powerSystemResources.mRID") or g("pSRType.powerSystemResources.name") or plant
        try:
            cap = float(g("pSRType.powerSystemResources.nominalP"))
        except ValueError:
            cap = None
        one = dict(base, planuota=_txt(ts, "businessType") == PLANNED, elektrinė=plant,
                   vienetas="*" if base["tipas"] == "A77" else unit, kuras=g("pSRType.psrType"), galia=cap)
        for per in _kids(ts, "Available_Period"):
            iv = next(iter(_kids(per, "timeInterval")), None)
            a, b = (_time(_txt(iv, "start")), _time(_txt(iv, "end"))) if iv is not None else (None, None)
            step = _minutes(_txt(per, "resolution"))
            pts = []
            for p in _kids(per, "Point"):
                try:
                    pts.append((int(_txt(p, "position")), float(_txt(p, "quantity"))))
                except ValueError:
                    pass
            pts.sort()
            if not pts or a is None or b is None or step <= 0 or cap is None:
                rows.append(dict(one, nuo=None, iki=None, trūksta=None))        # nepilnas pranešimas – suskaičiuojamas žurnale
                continue
            for i, (pos, q) in enumerate(pts):
                s = a + timedelta(minutes=(pos - 1) * step)
                e = a + timedelta(minutes=(pts[i + 1][0] - 1) * step) if i + 1 < len(pts) else b
                rows.append(dict(one, nuo=s, iki=min(e, b), trūksta=max(0.0, cap - q)))
    return rows


def fetch(zone: str, typ: str, a: datetime, b: datetime, token: str, mrid: str | None = None) -> list[dict]:
    rows, off = [], 0
    while True:
        p = {"documentType": typ, "biddingZone_Domain": EIC[zone],
             "periodStart": a.astimezone(UTC).strftime("%Y%m%d%H%M"), "periodEnd": b.astimezone(UTC).strftime("%Y%m%d%H%M")}
        p.update({"mRID": mrid} if mrid else {"offset": off})
        files = get(p, token)
        for x in files:
            rows += parse(x, zone)
        if mrid or len(files) < PAGE:
            return rows
        off += PAGE


# ─── skaičiavimas ────────────────────────────────────────────────────────────

def latest(rows: list[dict], cutoff: datetime | None = None) -> list[dict]:
    """Paskutinė kiekvieno pranešimo versija (paskelbta iki cutoff, jei nurodyta); atšaukti ir atsiimti išmetami."""
    if cutoff is not None:
        rows = [r for r in rows if r["sukurta"] and r["sukurta"] <= cutoff]
    top: dict = {}
    for r in rows:
        k = (r["zona"], r["tipas"], r["mrid"])
        top[k] = max(top.get(k, 0), r["versija"])
    return [r for r in rows if r["versija"] == top[(r["zona"], r["tipas"], r["mrid"])] and r["būsena"] not in CANCELLED]


def day_bounds(d: date, tz=VLN) -> tuple[datetime, datetime]:
    n = d + timedelta(days=1)
    return datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(UTC), datetime(n.year, n.month, n.day, tzinfo=tz).astimezone(UTC)


def day_values(rows: list[dict], t0: datetime, t1: datetime) -> list[tuple[str, str, str, float, float]]:
    """Paros vidurkiai MW pagal elektrinę: (šalis, tipas, kuras, iš viso, planuota). rows – jau atrinktos versijos."""
    n = round((t1 - t0).total_seconds() / 3600)
    plants: dict = {}
    for r in rows:
        if r["trūksta"] is None or r["iki"] <= t0 or r["nuo"] >= t1:
            continue
        plants.setdefault((r["zona"], r["elektrinė"]), []).append(r)
    out = []
    for (zone, _), rs in plants.items():
        units: dict = {}
        for r in rs:
            units.setdefault(r["vienetas"], {}).setdefault((r["mrid"], r["planuota"]), []).append(r)
        sumT, sumP, plantT, plantP, cap = [0.0] * n, [0.0] * n, [0.0] * n, [0.0] * n, None
        for unit, msgs in units.items():
            P, F = [0.0] * n, [0.0] * n
            for (_, planned), xs in msgs.items():
                h = [0.0] * n
                for r in xs:
                    a = (max(r["nuo"], t0) - t0).total_seconds() / 3600
                    b = (min(r["iki"], t1) - t0).total_seconds() / 3600
                    for i in range(int(math.floor(a)), int(math.ceil(b))):
                        h[i] += r["trūksta"] * (min(b, i + 1) - max(a, i))
                tgt = P if planned else F
                for i in range(n):
                    tgt[i] = max(tgt[i], h[i])
            T = [max(p, f) for p, f in zip(P, F)]
            if unit == "*":
                plantT, plantP = T, P
                caps = [r["galia"] for xs in msgs.values() for r in xs if r["galia"]]
                cap = max(caps) if caps else None
            else:
                sumT = [s + t for s, t in zip(sumT, T)]
                sumP = [s + p for s, p in zip(sumP, P)]
        T = [max(a, b) for a, b in zip(plantT, sumT)]
        P = [pp if pt > st else sp for pt, st, pp, sp in zip(plantT, sumT, plantP, sumP)]
        if cap is not None:
            T = [min(t, cap) for t in T]
        P = [min(p, t) for p, t in zip(P, T)]
        fuels = [r["kuras"] for r in rs]
        psr = max(sorted(set(fuels)), key=fuels.count)
        if sum(T) > 0:
            out.append((zone, GROUP.get(psr, "kitos"), FUEL.get(psr, "kita"), sum(T) / n, sum(P) / n))
    return out


def total(v, zone: str | None = None, kind: str | None = None, planned: bool = False) -> float:
    return sum(x[4 if planned else 3] for x in v if (zone is None or x[0] == zone) and (kind is None or x[1] == kind))


def record(d: date, v) -> dict:
    t, p = total(v), total(v, planned=True)
    return {"data": d.isoformat(), "iš_viso": t, "lt": total(v, "LT"), "lv": total(v, "LV"), "ee": total(v, "EE"), "planuota": p, "neplanuota": t - p,
            **{k: total(v, kind=k) for k in KINDS}}


# ─── istorija ir įprastas lygis ──────────────────────────────────────────────

def read_history(path: str) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {r["data"]: {k: float(r[k]) for k in HEAD[1:]} | {"data": r["data"]} for r in csv.DictReader(f)}


def write_history(path: str, hist: dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEAD)
        for k in sorted(hist):
            w.writerow([k] + [f"{hist[k][c]:.1f}" for c in HEAD[1:]])
    os.replace(tmp, path)


def percentile(v: list[float], p: float) -> float:
    s = sorted(v)
    i = (len(s) - 1) * p / 100
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def normal(d: date, hist: dict[str, dict], col: str = "iš_viso") -> list[float]:
    """Tų pačių kalendorinių dienų ±15 d. reikšmės nuo 2022 m. iki praėjusių metų."""
    out = []
    for y in range(FIRST_YEAR, d.year):
        c = date(y, d.month, 28 if (d.month, d.day) == (2, 29) else d.day)
        for k in range(-HALF_WINDOW, HALF_WINDOW + 1):
            r = hist.get((c + timedelta(days=k)).isoformat())
            if r is not None:
                out.append(r[col])
    return out


def level(d: date, hist: dict[str, dict], col: str, x: float) -> dict:
    """Įprastas lygis ir būsena: {„norma“, „intervalas“, „būsena“}; per mažai istorijos – tuščia."""
    ref = normal(d, hist, col)
    if len(ref) < 60:
        return {}
    p10, p33, p67, p90 = (percentile(ref, p) for p in (10, 33.3, 66.7, 90))
    med = statistics.median(ref)
    if p67 - p33 < 10:
        lo = hi = round(med)                                      # beveik visada tiek pat (pvz. 0 arba 225) – rodomas vienas skaičius
    else:
        lo, hi = int(math.floor(p33 / 10) * 10), int(math.ceil(p67 / 10) * 10)
    if x < lo - TOLERANCE:
        k = 0 if x < p10 - TOLERANCE and lo - x >= FAR else 1
    elif x > hi + TOLERANCE:
        k = 4 if x > p90 + TOLERANCE and x - hi >= FAR else 3
    else:
        k = 2
    return {"norma": round(med), "intervalas": [lo, hi], "būsena": WORDS[k]}


def summary(d: date, v, hist: dict[str, dict]) -> dict:
    mw = lambda **k: {"mw": round(total(v, **k)), "planuota": round(total(v, planned=True, **k)), "neplanuota": round(total(v, **k) - total(v, planned=True, **k))}
    r = record(d, v)
    types = {}
    for k in KINDS:
        t = mw(kind=k)
        if t["mw"] >= 1 or k in ("kitos", "kaupikliai"):          # elektrinės ir kaupikliai – visada, kad matytųsi ir sumažėjimas iki nulio
            fuels: dict = {}
            for _, kind, fuel, m, _p in v:
                if kind == k:
                    fuels[fuel] = fuels.get(fuel, 0.0) + m
            types[k] = t | ({"kuras": {f: round(m) for f, m in sorted(fuels.items(), key=lambda q: -q[1]) if round(m) >= 1}} if k in ("kitos", "kaupikliai") else {}) \
                | (level(d, hist, k, r[k]) if k in ("kitos", "kaupikliai") else {})
    return {"iš_viso": mw() | level(d, hist, "iš_viso", r["iš_viso"]), "šalys": {z: mw(zone=z) for z in EIC}, "tipai": types,
            "priežastys": {k: {"mw": round(r[c])} | level(d, hist, c, r[c]) for k, c in (("remontai", "planuota"), ("neplanuoti", "neplanuota"))},
            "norma_metai": [FIRST_YEAR, d.year - 1]}


# ─── patvirtinti agregatai: pavadinimas rodomas, kai apie tą patį įvykį yra vieša žinia ──

def read_approved(path: str | None = None) -> list[dict]:
    """Patvirtintų agregatų sąrašas. Netinkami įrašai praleidžiami (žurnale – tik jų numeris), sugadintas failas – klaida."""
    with open(path or APPROVED, encoding="utf-8") as f:
        items = json.load(f)["agregatai"]
    good = []
    for i, e in enumerate(items, 1):
        try:
            if any(not isinstance(e.get(k), str) or not e[k].strip() for k in NEEDED) or not isinstance(e.get("planuota"), bool) or not e["nuoroda"].startswith("https://"):
                raise ValueError
            days = {k: date.fromisoformat(e[k]) for k in ("įvykio_pradžia", "galioja_iki", "žinios_data", "patvirtinta")}
        except (AttributeError, TypeError, ValueError):
            log(f"Patvirtintų agregatų sąrašo įrašas Nr. {i} netinkamas – praleistas")
            continue
        good.append(e | {k: days[k] for k in ("įvykio_pradžia", "galioja_iki")})
    return good


def approved_units(live: list[dict], d: date, items: list[dict]) -> tuple[list[dict], list[str]]:
    """Patvirtinti agregatai, neprieinami tą parą: (rodomi, tikrintini). live – paskutinės galiojančios pranešimų versijos.
    Rodomas tik tas pats įvykis – sutampa pradžia (±1 d.) ir tai, ar planuotas – ir tik iki įrašo galiojimo ribos. Visos elektrinės
    pranešimas (A77) agregato nepatvirtina. Tikrintini – patvirtinto agregato neprieinamumas kitas arba įrašas nebegalioja."""
    t0, t1 = day_bounds(d)
    shown, check = [], []
    for e in items:
        msgs: dict = {}
        for r in live:
            if r["tipas"] == "A80" and r["vienetas"] == e["kodas"] and r["trūksta"] is not None:
                msgs.setdefault(r["mrid"], []).append(r)
        same, other = [], False
        for rs in msgs.values():
            if not any(r["trūksta"] > 0 and r["iki"] > t0 and r["nuo"] < t1 for r in rs):
                continue
            start = min(r["nuo"] for r in rs if r["trūksta"] > 0).astimezone(VLN).date()
            if abs((start - e["įvykio_pradžia"]).days) <= 1 and rs[0]["planuota"] == e["planuota"] and d <= e["galioja_iki"]:
                same += rs
            else:
                other = True
        v = day_values(same, t0, t1) if same else []
        if v and round(v[0][3]) >= 1:
            shown.append({"mw": round(v[0][3]), "tipas": v[0][1]} | {k: e[k] for k in SHOWN if e.get(k)})
        elif other:
            check.append(e["pavadinimas"])
    return sorted(shown, key=lambda x: -x["mw"]), check


# ─── kas paskelbta po aukciono ───────────────────────────────────────────────

def after_auction(rows: list[dict], d: date, token: str, started: float) -> float | None:
    """Kiek šios paros neplanuotų MW paskelbta po D−1 12:00 CET. None – nustatyti nepavyko."""
    y = d - timedelta(days=1)
    cutoff = datetime(y.year, y.month, y.day, 12, tzinfo=CET).astimezone(UTC)
    t0, t1 = day_bounds(d)
    late: dict = {}
    for r in rows:
        if r["sukurta"] and r["sukurta"] > cutoff and r["versija"] > 1 and r["nuo"] and r["iki"] > t0 and r["nuo"] < t1:
            late.setdefault((r["zona"], r["tipas"], r["mrid"]), []).append(r)
    extra: list[dict] = []
    if late:
        if time.time() - started > BUDGET:
            log(f"Po aukciono keistų pranešimų {len(late)}, versijų istorijai laiko neliko")
            return None

        def one(item):
            (zone, typ, mrid), rs = item
            a = min(r["nuo"] for r in rs).replace(minute=0)
            b = min(max(r["iki"] for r in rs) + timedelta(hours=1), a + timedelta(days=360))
            return [r for r in fetch(zone, typ, a, b, token, mrid) if r["mrid"] == mrid]

        try:
            with ThreadPoolExecutor(max_workers=6) as ex:
                for got in ex.map(one, sorted(late.items(), key=lambda t: t[0])):
                    extra += got
        except (RuntimeError, ET.ParseError) as exc:
            log(f"Versijų istorijos gauti nepavyko: {exc}")
            return None
    key = lambda r: (r["zona"], r["tipas"], r["mrid"])
    have = {key(r) + (r["versija"],) for r in extra}
    pool = extra + [r for r in rows if key(r) + (r["versija"],) not in have]
    # Dalies pranešimų platforma grąžina tik vėlesnes versijas (vertinime – 11 %). Kai neaišku, ar pirmoji paskelbta iki aukciono,
    # laikoma, kad paskelbta: geriau nutylėti nei be pagrindo teigti, kad rinka to nežinojo.
    unclear = {k for k in late if not any(key(r) == k and (r["versija"] == 1 or (r["sukurta"] and r["sukurta"] <= cutoff)) for r in pool)}
    now = latest(pool)
    known = [r for r in latest(pool, cutoff) if key(r) not in unclear] + [r for r in now if key(r) in unclear]
    a, b = day_values(now, t0, t1), day_values(known, t0, t1)
    log(f"Po aukciono keistų pranešimų {len(late)}, iš jų neaiškių {len(unclear)}; žinota iki aukciono {total(b):.0f} MW, dabar {total(a):.0f} MW")
    un = lambda v, z, k: total(v, z, k) - total(v, z, k, planned=True)
    return sum(max(0.0, un(a, z, k) - un(b, z, k)) for z in EIC for k in KINDS)


# ─── pagrindinis ─────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]
    data = args[args.index("--data") + 1] if "--data" in args else os.path.join(HERE, "..", "data")
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--data")]
    d = date.fromisoformat(pos[0]) if pos else datetime.now(VLN).date()
    token = os.environ.get("ENTSOE_TOKEN", "")
    out: dict = {"data": d.isoformat(), "surinkta": datetime.now(VLN).isoformat(timespec="seconds"), "šaltinis": "ENTSO-E (A80, A77)"}
    started = time.time()
    try:
        if not token:
            raise RuntimeError("nėra ENTSOE_TOKEN")
        a, b = day_bounds(d - timedelta(days=REWRITE))[0], day_bounds(d)[1]
        jobs = [(z, t) for z in EIC for t in TYPES]
        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            got = list(ex.map(lambda j: fetch(j[0], j[1], a, b, token), jobs))     # bent vienai nepavykus – klaida, ne mažesnis skaičius
        rows = [r for x in got for r in x]
        broken = sum(1 for r in rows if r["trūksta"] is None)
        log("Pranešimų: " + ", ".join(f"{z} {t} – {len({r['mrid'] for r in x})}" for (z, t), x in zip(jobs, got))
            + f"; nepilnų eilučių {broken}; {time.time() - started:.0f} s")
        if not rows:
            raise RuntimeError("ENTSO-E negrąžino nė vieno pranešimo – tikėtina, kad duomenų nėra dėl jų platformos sutrikimo")
        live = latest(rows)
        path = os.path.join(data, "istorija", "neprieinamumai.csv")
        hist = read_history(path)
        for k in range(REWRITE, -1, -1):
            x = d - timedelta(days=k)
            hist[x.isoformat()] = record(x, day_values(live, *day_bounds(x)))
        out |= summary(d, day_values(live, *day_bounds(d)), hist)
        late = after_auction(rows, d, token, started)
        if late is not None:
            out["po_aukciono"] = round(late)
        write_history(path, hist)
        try:                                                  # sąrašo klaida bloko nestabdo – jis rodomas be pavadinimų
            names, check = approved_units(live, d, read_approved())
            if names:
                out["agregatai"] = names
            if check:
                out["agregatai_tikrintini"] = check
        except Exception as exc:
            out["agregatai_klaida"] = type(exc).__name__
            log(f"Patvirtintų agregatų sąrašo perskaityti nepavyko: {type(exc).__name__}")
    except Exception as exc:                                  # bet kokia klaida – eilutės ataskaitoje nėra, kita eiga nesustoja
        out["klaida"] = clean(exc)[:200]
        log(f"NEPAVYKO: {type(exc).__name__}: {out['klaida']}")
    with open(os.path.join(data, "neprieinamumai.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    log(json.dumps(out, ensure_ascii=False))
    log(f"Trukmė {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
