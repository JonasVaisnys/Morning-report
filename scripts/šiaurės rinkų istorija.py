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

Išvestis (data/istorija/šiaurė/): kainos.csv.gz, rezervuarai.csv, paros.csv.gz (gamyba ir vartojimas),
srautai.csv.gz, rinkimo-žurnalas-<dalis>.txt

Naudojimas:
    python "scripts/šiaurės rinkų istorija.py"                    # visos dalys
    python "scripts/šiaurės rinkų istorija.py" --dalis kainos     # viena dalis: kainos | rezervuarai | paros | srautai
    python "scripts/šiaurės rinkų istorija.py" --papildymas 21    # savaitinis papildymas: pastarosios 21 d. → šiaurė/papildymai/*.csv
    python "scripts/šiaurės rinkų istorija.py" --zondas           # tik patikra: po kelias dienas kiekvienai eilutei

Pradžia: kainos, gamyba ir vartojimas – nuo 2022-01-01, srautai – nuo 2024-01-01, rezervuarai – nuo 2015 m.
Papildymai (kainos.csv, paros.csv, srautai.csv, rezervuarai.csv) didžiųjų failų nekeičia; skaitant jų reikšmės
turi pirmenybę (žr. „kainos šaknys.py“).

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
    """(žyma, parametrai, skaidymas, dalis: 'kainos' – valandinės; 'paros' ir 'srautai' – paros vidurkiai)."""
    t: list[tuple[str, dict, str, str]] = []
    for z in PRICE_ZONES:
        t.append((f"kaina_{z}", {"documentType": "A44", "in_Domain": EIC[z], "out_Domain": EIC[z]}, "none", "kainos"))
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
                                              "out_Domain": EIC[frm]}, "none", "srautai"))
    return t


def to_daily(series: dict[datetime, float], min_hours: int = 20) -> dict[date, float]:
    acc: dict[date, list[float]] = defaultdict(list)
    for h, v in series.items():
        acc[h.date()].append(v)
    return {d: round(statistics.fmean(v), 2) for d, v in acc.items() if len(v) >= min_hours}


def run_task(label: str, params: dict, chunks, split: str, kind: str):
    res = R.fetch_series(label, params, chunks, split)
    if kind != "kainos":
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


START = {"kainos": datetime(2022, 1, 1), "paros": datetime(2022, 1, 1), "srautai": datetime(2024, 1, 1)}
PARTS = ["kainos", "rezervuarai", "paros", "srautai"]


def run_part(part: str, tasks, chunks) -> dict:
    out: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = {pool.submit(run_task, lbl, prm, chunks, split, kind): lbl
                for lbl, prm, split, kind in tasks if kind == part}
        for fut in as_completed(futs):
            try:
                _, res = fut.result()
                for k, v in res.items():
                    out.setdefault(k, {}).update(v)
            except Exception as exc:
                log(f"  ⚠ {futs[fut]}: {type(exc).__name__}: {clean(exc)[:200]}")
    return out


def run_reservoirs(years: list[int], now: datetime) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(fetch_reservoir, z, years, now): z for z in RES_ZONES}
        for fut in as_completed(futs):
            try:
                out[f"rez_{futs[fut]}"] = fut.result()
            except Exception as exc:
                log(f"  ⚠ rezervuarai {futs[fut]}: {type(exc).__name__}: {clean(exc)[:200]}")
    return out


def save_log(name: str) -> None:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write("\n".join(R.LOG) + "\n")


def merge_csv(path: str, key: str, new: dict) -> int:
    """Papildymų failas: esamos eilutės ir naujos reikšmės (naujos turi pirmenybę). Grąžina eilučių skaičių."""
    rows: dict[str, dict[str, str]] = {}
    cols: list[str] = []
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            cols = [c for c in (rd.fieldnames or []) if c != key]
            for r in rd:
                rows[r[key]] = {c: r[c] for c in cols if r.get(c) not in (None, "")}
    for col, series in new.items():
        if not series:
            continue
        if col not in cols:
            cols.append(col)
        for t, v in series.items():
            k = t.strftime("%Y-%m-%dT%H:%M") if isinstance(t, datetime) else t.isoformat()
            rows.setdefault(k, {})[col] = v
    cols = sorted(cols)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([key] + cols)
        for k in sorted(rows):
            w.writerow([k] + [rows[k].get(c, "") for c in cols])
    log(f"{os.path.basename(path)}: {len(cols)} stulp., {len(rows)} eil." + (f", {min(rows)} – {max(rows)}" if rows else ""))
    return len(rows)


def main_supplement(days: int) -> None:
    """Savaitinis papildymas: pastarosios `days` dienų (ir rytojaus kainos) → data/istorija/šiaurė/papildymai/."""
    now = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    first, last = (now - timedelta(days=days)).replace(hour=0), (now + timedelta(days=2)).replace(hour=0)
    pap = os.path.join(OUT, "papildymai")
    os.makedirs(pap, exist_ok=True)
    tasks = build_tasks()
    chunks = [(first, last)]
    log(f"Papildymas: {first:%Y-%m-%d} – {last:%Y-%m-%d} UTC; paleista {now:%Y-%m-%d %H:%M} UTC")
    merge_csv(os.path.join(pap, "kainos.csv"), "utc", run_part("kainos", tasks, chunks))
    merge_csv(os.path.join(pap, "paros.csv"), "data", run_part("paros", tasks, chunks))
    merge_csv(os.path.join(pap, "srautai.csv"), "data", run_part("srautai", tasks, chunks))
    years = ([now.year - 1] if now.month == 1 else []) + [now.year]
    merge_csv(os.path.join(pap, "rezervuarai.csv"), "data", run_reservoirs(years, now))
    with open(os.path.join(pap, "žurnalas.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(R.LOG) + "\n")


def main() -> None:
    if not R.TOKEN:
        print("Klaida: nenustatytas ENTSOE_TOKEN.", file=sys.stderr)
        sys.exit(1)
    args = sys.argv[1:]
    if "--papildymas" in args:
        i = args.index("--papildymas")
        main_supplement(int(args[i + 1]) if i + 1 < len(args) and args[i + 1].isdigit() else 21)
        return
    probe = "--zondas" in args
    parts = [args[args.index("--dalis") + 1]] if "--dalis" in args else PARTS
    now = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    last = (now + timedelta(days=2)).replace(hour=0)
    os.makedirs(OUT, exist_ok=True)
    tasks = build_tasks()
    log(f"Paleista {now:%Y-%m-%d %H:%M} UTC; dalys: {', '.join(parts)}; režimas {'zondas' if probe else 'pilnas'}")

    if probe:
        a = (now - timedelta(days=5)).replace(hour=0)
        chunks = [(a, a + timedelta(days=2))]
        found: dict[str, dict] = {}
        for part in ("kainos", "paros", "srautai"):
            found.update(run_part(part, tasks, chunks))
        reservoirs = run_reservoirs([now.year], now)
        empty = sorted({t[0] for t in tasks if not any(s.startswith(t[0]) and v for s, v in found.items())})
        log("ZONDAS tuščios eilutės: " + (", ".join(empty) or "nėra"))
        log("ZONDAS gamybos stulpeliai: " + " ".join(sorted(k for k in found if k.startswith("gamyba_"))))
        log("ZONDAS rezervuarai: " + ", ".join(
            f"{k} {len(v)} sav." + (f" (pask. {max(v)}: {v[max(v)]} GWh)" if v else "") for k, v in sorted(reservoirs.items())))
        save_log("zondas.txt")
        return

    for part in parts:
        if part == "rezervuarai":
            write_daily("rezervuarai.csv", run_reservoirs(list(range(2015, now.year + 1)), now))
        elif part in START:
            chunks = half_year_chunks(START[part], last)
            log(f"Dalis „{part}“: {chunks[0][0]:%Y-%m-%d} – {chunks[-1][1]:%Y-%m-%d} UTC, dalių {len(chunks)}")
            res = run_part(part, tasks, chunks)
            if part == "kainos":
                R.write_wide(f"{SUB}/kainos.csv.gz", res)
            else:
                write_daily(f"{part}.csv.gz", res)
        else:
            log(f"Nežinoma dalis: {part}")
            continue
        save_log(f"rinkimo-žurnalas-{part}.txt" if len(parts) == 1 else "rinkimo-žurnalas.txt")


if __name__ == "__main__":
    main()
