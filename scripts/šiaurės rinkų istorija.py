#!/usr/bin/env python3
"""
Skandinavijos rinkų istorija kainos šaknų analizei — MB Enerconsult
====================================================================
Klausimas: kas lemia kaimynių (SE4, FI, PL) kainas, iš kurių susidaro LT kaina –
Norvegijos užtvankos, Švedijos ir Suomijos branduolinės elektrinės, Skandinavijos vėjas,
jungtys su žemynu ir Didžiąja Britanija, žemyno (dujų) kaina.

Surenka (ENTSO-E, UTC) nuo PRADŽIA iki dabar:

  • day-ahead kainos (valandinės): NO1–NO5, SE1–SE4, DK1, DK2, FI, DE, NL, PL, EE, LV, LT;
  • gamyba pagal tipą (paros vidurkiai, MW): NO1–NO5, SE1–SE4, FI, DK1, DK2; DE – vėjas ir saulė;
  • vartojimas (paros vidurkiai, MW): tos pačios zonos, DE ir NL;
  • fiziniai jungčių srautai (paros vidurkiai, MW, abi kryptys): Skandinavijos jungtys su
    žemynu, Didžiąja Britanija ir Baltijos šalimis, vidiniai Švedijos ir Norvegijos pjūviai;
  • rezervuarų užpildymas (savaitinis, GWh) nuo 2015 m.: NO1–NO5, SE1–SE4, FI, visa Norvegija ir Švedija.

Išvestis: data/istorija/šiaurė/kainos.csv.gz, paros.csv.gz, rezervuarai.csv, rinkimo-žurnalas.txt

Naudojimas:
    python "scripts/šiaurės rinkų istorija.py"              # nuo 2022-01-01
    python "scripts/šiaurės rinkų istorija.py" 2025-01-01   # nuo nurodytos datos
    python "scripts/šiaurės rinkų istorija.py" --zondas     # tik patikra: po kelias dienas kiekvienai eilutei

Aplinkos kintamasis: ENTSOE_TOKEN
Užklausų ir atsakymų skaitymo funkcijos – iš „istorijos rinkimas.py“.
"""

import csv
import gzip
import importlib.util
import os
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("istorijos_rinkimas", "istorijos rinkimas.py")
log, clean = R.log, R.clean

SUB = "šiaurė"
OUT = os.path.join(R.OUT_DIR, SUB)

EIC = dict(R.EIC)
EIC.update({
    "NO1": "10YNO-1--------2", "NO2": "10YNO-2--------T", "NO3": "10YNO-3--------J",
    "NO4": "10YNO-4--------9", "NO5": "10Y1001A1001A48H",
    "SE1": "10Y1001A1001A44P", "SE2": "10Y1001A1001A45N", "SE3": "10Y1001A1001A46L",
    "DK1": "10YDK-1--------W", "DK2": "10YDK-2--------M",
    "NL": "10YNL----------L", "GB": "10YGB----------A",
    "NO": "10YNO-0--------C", "SE": "10YSE-1--------K",
})

NORDIC = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI", "DK1", "DK2"]
PRICE_ZONES = NORDIC + ["DE", "NL", "PL", "EE", "LV", "LT"]
LOAD_ZONES = NORDIC + ["DE", "NL"]
RES_ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI", "NO", "SE"]

# Jungtys: Skandinavija ↔ žemynas, Didžioji Britanija, Baltijos šalys; vidiniai pjūviai
BORDERS = [
    ("NO2", "DE"), ("NO2", "NL"), ("NO2", "GB"), ("NO2", "DK1"),           # NordLink, NorNed, NSL, Skagerrak
    ("SE4", "DE"), ("SE4", "PL"), ("SE4", "LT"), ("SE4", "DK2"),           # Baltic Cable, SwePol, NordBalt, Øresund
    ("SE3", "DK1"),                                                         # Konti-Skan
    ("DK1", "DE"), ("DK2", "DE"), ("DK1", "NL"), ("DK1", "GB"), ("DK1", "DK2"),  # AC, Kontek, COBRA, Viking, Storebælt
    ("FI", "EE"), ("SE3", "FI"), ("SE1", "FI"), ("NO4", "FI"),             # EstLink, Fenno-Skan, šiaurės AC
    ("SE1", "SE2"), ("SE2", "SE3"), ("SE3", "SE4"),                        # Švedijos pjūviai
    ("NO1", "SE3"), ("NO3", "SE2"), ("NO4", "SE2"), ("NO4", "SE1"),        # Norvegija ↔ Švedija
    ("NO1", "NO2"), ("NO1", "NO5"), ("NO2", "NO5"), ("NO1", "NO3"), ("NO3", "NO5"), ("NO3", "NO4"),
]


def half_year_chunks(first: datetime, last: datetime) -> list[tuple[datetime, datetime]]:
    chunks, cur = [], first
    while cur < last:
        nxt = datetime(cur.year + (cur.month > 6), 7 if cur.month <= 6 else 1, 1)
        chunks.append((cur, min(nxt, last)))
        cur = nxt
    return chunks


def build_tasks() -> list[tuple[str, dict, str, str]]:
    """(žyma, parametrai, skaidymas, kur dėti: 'val' – valandinis failas, 'paros' – paros vidurkiai)."""
    t: list[tuple[str, dict, str, str]] = []
    for z in PRICE_ZONES:
        t.append((f"kaina_{z}", {"documentType": "A44", "in_Domain": EIC[z], "out_Domain": EIC[z]}, "none", "val"))
    for z in LOAD_ZONES:
        t.append((f"apkrova_{z}", {"documentType": "A65", "processType": "A16",
                                   "outBiddingZone_Domain": EIC[z]}, "none", "paros"))
    for z in NORDIC:
        t.append((f"gamyba_{z}", {"documentType": "A75", "processType": "A16", "in_Domain": EIC[z]}, "psr", "paros"))
    for psr in ("B19", "B18", "B16"):                      # DE: vėjas sausumoje, jūroje, saulė
        t.append(("gamyba_DE", {"documentType": "A75", "processType": "A16", "in_Domain": EIC["DE"],
                                "psrType": psr}, "psr", "paros"))
    for a, b in BORDERS:
        for frm, to in ((a, b), (b, a)):
            # ENTSO-E: in_Domain – kur energija įteka, out_Domain – iš kur išteka
            t.append((f"srautas_{frm}_{to}", {"documentType": "A11", "in_Domain": EIC[to],
                                              "out_Domain": EIC[frm]}, "none", "paros"))
    return t


def to_daily(series: dict[datetime, float], min_hours: int = 20) -> dict[date, float]:
    acc: dict[date, list[float]] = defaultdict(list)
    for h, v in series.items():
        acc[h.date()].append(v)
    return {d: round(statistics.fmean(v), 2) for d, v in acc.items() if len(v) >= min_hours}


def run_task(label: str, params: dict, chunks, split: str, kind: str):
    res = R.fetch_series(label, params, chunks, split)
    if kind == "paros":
        return kind, {k: to_daily(v) for k, v in res.items()}
    return kind, res


def fetch_reservoir(zone: str, years: list[int], now: datetime) -> dict[date, float]:
    """Rezervuarų užpildymas (A72, savaitinis). Reikšmė – sukaupta energija MWh; grąžinama GWh."""
    out: dict[date, float] = {}
    states = []
    for y in years:
        a, b = datetime(y, 1, 1), min(datetime(y + 1, 1, 1), now + timedelta(days=1))
        if a >= b:
            continue
        text, state = R.entsoe_get({"documentType": "A72", "processType": "A16", "in_Domain": EIC[zone]}, a, b)
        states.append(f"{y}:{state}")
        if text is None:
            continue
        try:
            for meta, start, end, res, pts in R.parse_doc(text):
                step = {"P7D": 7, "P1D": 1}.get(res)
                if not step:
                    states.append(f"{y}:rezoliucija {res}")
                    continue
                for pos, v in pts:
                    # savaitė prasideda pirmadienį 00:00 CET (UTC – sekmadienio vakaras)
                    d = (start + timedelta(days=(pos - 1) * step, hours=6)).date()
                    out[d] = round(v / 1000.0, 1)
        except Exception as exc:
            states.append(f"{y}:parse {type(exc).__name__}")
    log(f"rezervuarai_{zone:<4} {len(out):>5} sav.  [{' '.join(states)}]")
    return out


def write_daily(name: str, series: dict[str, dict[date, float]]) -> None:
    series = {k: v for k, v in series.items() if v}
    if not series:
        log(f"{name}: nėra duomenų")
        return
    cols = sorted(series)
    days = sorted({d for v in series.values() for d in v})
    path = os.path.join(OUT, name)
    opener = gzip.open if name.endswith(".gz") else open
    with opener(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["data"] + cols)
        cur, last = days[0], days[-1]
        if name.startswith("rezervuarai"):
            for d in days:
                w.writerow([d.isoformat()] + [series[c].get(d, "") for c in cols])
        else:
            while cur <= last:
                w.writerow([cur.isoformat()] + [series[c].get(cur, "") for c in cols])
                cur += timedelta(days=1)
    log(f"{name}: {len(cols)} stulp., {days[0]} – {days[-1]}, {os.path.getsize(path) // 1024} kB")


def main() -> None:
    if not R.TOKEN:
        print("Klaida: nenustatytas ENTSOE_TOKEN.", file=sys.stderr)
        sys.exit(1)
    args = sys.argv[1:]
    probe = "--zondas" in args
    first = datetime(2022, 1, 1)
    for arg in args:
        if not arg.startswith("--"):
            first = datetime.strptime(arg, "%Y-%m-%d")
    now = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    last = (now + timedelta(days=2)).replace(hour=0)
    os.makedirs(OUT, exist_ok=True)

    if probe:
        a = (now - timedelta(days=5)).replace(hour=0)
        chunks = [(a, a + timedelta(days=2))]
        res_years = [now.year]
    else:
        chunks = half_year_chunks(first, last)
        res_years = list(range(2015, now.year + 1))
    log(f"Laikotarpis: {chunks[0][0]:%Y-%m-%d} – {chunks[-1][1]:%Y-%m-%d} UTC, dalių {len(chunks)}; "
        f"paleista {now:%Y-%m-%d %H:%M} UTC; režimas {'zondas' if probe else 'pilnas'}")

    hourly: dict[str, dict[datetime, float]] = {}
    daily: dict[str, dict[date, float]] = {}
    tasks = build_tasks()
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(run_task, lbl, prm, chunks, split, kind): lbl for lbl, prm, split, kind in tasks}
        for fut in as_completed(futs):
            try:
                kind, res = fut.result()
                target = hourly if kind == "val" else daily
                for k, v in res.items():
                    target.setdefault(k, {}).update(v)
            except Exception as exc:
                log(f"  ⚠ {futs[fut]}: {type(exc).__name__}: {clean(exc)[:200]}")

    reservoirs: dict[str, dict[date, float]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(fetch_reservoir, z, res_years, now): z for z in RES_ZONES}
        for fut in as_completed(futs):
            try:
                reservoirs[f"rez_{futs[fut]}"] = fut.result()
            except Exception as exc:
                log(f"  ⚠ rezervuarai {futs[fut]}: {type(exc).__name__}: {clean(exc)[:200]}")

    if probe:
        # tik suvestinė: kurios eilutės turi duomenų
        empty = sorted(k for k in [t[0] for t in tasks] if not any(
            s.startswith(k) and v for s, v in list(hourly.items()) + list(daily.items())))
        log("ZONDAS tuščios eilutės: " + (", ".join(empty) or "nėra"))
        log("ZONDAS gamybos stulpeliai: " + " ".join(sorted(k for k in daily if k.startswith("gamyba_"))))
        log("ZONDAS rezervuarai: " + ", ".join(f"{k} {len(v)} sav." + (f" (pask. {max(v)}: {v[max(v)]} GWh)" if v else "")
                                               for k, v in sorted(reservoirs.items())))
        name = "zondas.txt"
    else:
        R.write_wide(f"{SUB}/kainos.csv.gz", hourly)
        write_daily("paros.csv.gz", daily)
        write_daily("rezervuarai.csv", reservoirs)
        name = "rinkimo-žurnalas.txt"
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write("\n".join(R.LOG) + "\n")


if __name__ == "__main__":
    main()
