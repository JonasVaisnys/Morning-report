#!/usr/bin/env python3
"""
Elektrinių neprieinamumų pranešimai (ENTSO-E A80 – generavimo blokai, A77 – elektrinės) – bandomasis rinkimas.
Vertinimui, ar verta pridėti kainos veiksnį „Elektrinių neprieinamumai“ (Jono užduotis 2026-12-29).
Gamybinės eigos ir ataskaitos neliečia: veikia tik šakoje „neprieinamumai“.

    python scripts/analizė/neprieinamumai/rinkimas.py --nuo 2025-01-01 --iki 2027-01-12 --versijos-nuo 2026-11-01

Išvestis (aplankas --out, numatytasis /tmp/neprieinamumai): pranešimai.csv.gz (viena eilutė – vienas prieinamos galios
intervalas), žurnalas.txt, pavyzdžiai/*.xml. Pranešimai su elektrinių pavadinimais į viešą saugyklą nededami
(licencijos klausimas neišspręstas) – eiga juos išsaugo tik kaip trumpai laikomą artefaktą.
Aplinkos kintamasis: ENTSOE_TOKEN
"""
import csv
import gzip
import io
import os
import re
import sys
import threading
import time
import zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import requests

URL = "https://web-api.tp.entsoe.eu/api"
TOKEN = os.environ.get("ENTSOE_TOKEN", "")
EIC = {"LT": "10YLT-1001A0008Q", "LV": "10YLV-1001A00074", "EE": "10Y1001A1001A39I",
       "FI": "10YFI-1--------U", "SE4": "10Y1001A1001A47J", "PL": "10YPL-AREA-----S"}
TYPES = ["A80", "A77"]
STATUSES = [None, "A09", "A13"]      # numatytasis, atšaukti, atsiimti
PAGE = 200

_lock = threading.Lock()
LOG: list[str] = []
REQ = {"n": 0}


def log(msg: str) -> None:
    with _lock:
        LOG.append(msg)
        print(msg, file=sys.stderr, flush=True)


def clean(t) -> str:
    return re.sub(r"securityToken=[^&\s'\")]+", "securityToken=***", str(t))


def get(params: dict) -> tuple[bytes | None, str]:
    p = dict(params, securityToken=TOKEN)
    last = ""
    for attempt in range(4):
        with _lock:
            REQ["n"] += 1
        try:
            r = requests.get(URL, params=p, timeout=180)
        except requests.RequestException as exc:
            last = type(exc).__name__
            time.sleep(4 * (attempt + 1))
            continue
        if r.status_code == 200 and r.content[:2] == b"PK":
            return r.content, "ok"
        txt = r.text[:1500]
        if "No matching data" in txt or (r.status_code == 200 and "Acknowledgement_MarketDocument" in txt):
            return None, "tuščia"
        m = re.search(r"<text>(.*?)</text>", txt, re.S)
        last = f"HTTP {r.status_code} {clean((m.group(1) if m else txt)[:200])}"
        if r.status_code in (400, 401, 403):
            return None, "klaida:" + last
        time.sleep(6 * (attempt + 1))        # 429 ir 5xx – palaukti
    return None, "klaida:" + last


def L(el) -> str:
    return el.tag.split("}")[-1]


def kids(el, name):
    return [c for c in el if L(c) == name]


def txt(el, name) -> str:
    for c in el:
        if L(c) == name:
            return (c.text or "").strip()
    return ""


def interval(el) -> tuple[str, str]:
    for c in el:
        if L(c) == "timeInterval":
            return txt(c, "start"), txt(c, "end")
    return "", ""


def res_minutes(s: str) -> float:
    m = re.fullmatch(r"P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", s or "")
    if not m:
        return 0
    y, mo, d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
    return y * 525600 + mo * 43200 + d * 1440 + h * 60 + mi + sec / 60


def pdt(s: str):
    s = (s or "").strip().replace("Z", "")
    for f in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    return None


HEAD = ["tipas", "zona", "mrid", "versija", "sukurta", "būsena", "verslo_tipas", "ištekliaus_mrid", "išteklius", "vieta",
        "psr", "bloko_mrid", "blokas", "nominali", "pranešimo_pradžia", "pranešimo_pabaiga", "pradžia", "pabaiga",
        "prieinama", "raiška", "priežasties_kodas", "priežastis", "šaltinis"]


def parse(xml: bytes, zone: str, src: str) -> list[list]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    mrid, rev, typ, created = txt(root, "mRID"), txt(root, "revisionNumber"), txt(root, "type"), txt(root, "createdDateTime")
    status = ""
    for c in kids(root, "docStatus"):
        status = txt(c, "value")
    d0, d1 = "", ""
    for c in root:
        if L(c).endswith("Time_Period.timeInterval") or L(c) == "unavailability_Time_Period.timeInterval":
            d0, d1 = txt(c, "start"), txt(c, "end")
    rc, rt = [], []
    for c in kids(root, "Reason"):
        rc.append(txt(c, "code")); rt.append(txt(c, "text"))
    rows = []
    for ts in kids(root, "TimeSeries"):
        g = lambda n: txt(ts, n)
        trc, trt = list(rc), list(rt)
        for c in kids(ts, "Reason"):
            trc.append(g and txt(c, "code")); trt.append(txt(c, "text"))
        base = [typ, zone, mrid, rev, created, status, g("businessType"), g("production_RegisteredResource.mRID"),
                g("production_RegisteredResource.name"), g("production_RegisteredResource.location.name"),
                g("production_RegisteredResource.pSRType.psrType"),
                g("production_RegisteredResource.pSRType.powerSystemResources.mRID"),
                g("production_RegisteredResource.pSRType.powerSystemResources.name"),
                g("production_RegisteredResource.pSRType.powerSystemResources.nominalP"), d0, d1]
        tail = ["|".join(x for x in trc if x), " | ".join(x for x in trt if x)[:200], src]
        periods = kids(ts, "Available_Period")
        if not periods:
            rows.append(base + ["", "", "", ""] + tail)
        for per in periods:
            a, b = interval(per)
            res = txt(per, "resolution")
            step = res_minutes(res)
            ta, tb = pdt(a), pdt(b)
            pts = []
            for pt in kids(per, "Point"):
                try:
                    pts.append((int(txt(pt, "position")), float(txt(pt, "quantity"))))
                except ValueError:
                    pass
            pts.sort()
            if not pts or ta is None or tb is None or step <= 0:
                rows.append(base + [a, b, pts[0][1] if pts else "", res] + tail)
                continue
            for i, (pos, q) in enumerate(pts):
                s = ta + timedelta(minutes=(pos - 1) * step)
                e = ta + timedelta(minutes=(pts[i + 1][0] - 1) * step) if i + 1 < len(pts) else tb
                rows.append(base + [s.strftime("%Y-%m-%dT%H:%MZ"), min(e, tb).strftime("%Y-%m-%dT%H:%MZ"), q, res] + tail)
    return rows


def months(a: datetime, b: datetime):
    cur = a
    while cur < b:
        nxt = (cur.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield cur, min(nxt, b)
        cur = nxt


SAMPLES: dict[str, int] = {}


def fetch_window(zone: str, typ: str, a: datetime, b: datetime, status, out_dir: str) -> list[list]:
    rows, off, docs = [], 0, 0
    while off <= 4800:
        prm = {"documentType": typ, "biddingZone_Domain": EIC[zone], "periodStart": a.strftime("%Y%m%d%H%M"),
               "periodEnd": b.strftime("%Y%m%d%H%M"), "offset": off}
        if status:
            prm["docStatus"] = status
        content, st = get(prm)
        if content is None:
            if st.startswith("klaida"):
                log(f"{typ} {zone} {a:%Y-%m} {status or '-'} off={off}: {st}")
            break
        try:
            z = zipfile.ZipFile(io.BytesIO(content))
        except zipfile.BadZipFile:
            log(f"{typ} {zone} {a:%Y-%m} {status or '-'} off={off}: sugadintas zip")
            break
        names = z.namelist()
        for n in names:
            data = z.read(n)
            key = f"{typ}-{zone}"
            with _lock:
                k = SAMPLES.get(key, 0)
                SAMPLES[key] = k + 1
            if k < 2:
                with open(os.path.join(out_dir, "pavyzdžiai", f"{key}-{k + 1}.xml"), "wb") as f:
                    f.write(data)
            rows += parse(data, zone, f"langas:{status or 'numatyta'}")
        docs += len(names)
        if len(names) < PAGE:
            break
        off += PAGE
    if off > 4800:
        log(f"{typ} {zone} {a:%Y-%m} {status or '-'}: pasiekta offset riba 4800 – dalis pranešimų galėjo likti nesurinkta")
    return rows


VSTAT = {"n": 0}


def fetch_versions(zone: str, typ: str, mrid: str, p0: datetime, p1: datetime) -> tuple[list[list], str]:
    # API reikalauja laikotarpio ir su mRID; imamas pranešimo laikotarpis (ne ilgesnis nei 360 d.)
    a = p0.replace(minute=0)
    b = min(p1 + timedelta(hours=1), a + timedelta(days=360)).replace(minute=0)
    content, st = get({"documentType": typ, "biddingZone_Domain": EIC[zone], "mRID": mrid,
                       "periodStart": a.strftime("%Y%m%d%H%M"), "periodEnd": b.strftime("%Y%m%d%H%M")})
    if content is None:
        return [], st
    try:
        z = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        return [], "klaida:zip"
    rows = []
    for n in z.namelist():
        rows += parse(z.read(n), zone, "versijos")
    with _lock:
        VSTAT["n"] += 1
        k = VSTAT["n"]
    if k <= 8:
        log(f"  versijų užklausa {typ} {zone}: failų {len(z.namelist())}, versijos {sorted({r[3] for r in rows})}, mrid sutampa {all(r[2] == mrid for r in rows)}")
    return [r for r in rows if r[2] == mrid], "ok"


def arg(name: str, default: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main() -> None:
    if not TOKEN:
        sys.exit("Nėra ENTSOE_TOKEN")
    a = datetime.strptime(arg("--nuo", "2026-11-01"), "%Y-%m-%d")
    b = datetime.strptime(arg("--iki", "2026-12-29"), "%Y-%m-%d")
    v_from = datetime.strptime(arg("--versijos-nuo", "2026-11-01"), "%Y-%m-%d")
    v_to = datetime.strptime(arg("--versijos-iki", "2026-12-29"), "%Y-%m-%d")
    zones = arg("--zonos", ",".join(EIC)).split(",")
    out_dir = arg("--out", "/tmp/neprieinamumai")
    os.makedirs(os.path.join(out_dir, "pavyzdžiai"), exist_ok=True)
    t0 = time.time()
    jobs = [(z, t, x, y, s) for z in zones for t in TYPES for x, y in months(a, b) for s in STATUSES]
    rows: list[list] = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for z, t, x, s, got in ex.map(lambda j: (j[0], j[1], j[2], j[4], fetch_window(*j, out_dir)), jobs):
            rows += got
    # tas pats pranešimas grįžta keliuose mėnesių languose – paliekama po vieną (mrid, versija, būsenos šaltinis nesvarbus)
    seen, uniq = set(), []
    for r in rows:
        k = tuple(r[:22])
        if k not in seen:
            seen.add(k); uniq.append(r)
    rows = uniq
    docs = {(r[0], r[1], r[2], r[3]) for r in rows}
    log(f"Langai: užklausų {REQ['n']}, pranešimų (mrid+versija) {len(docs)}, eilučių {len(rows)}, {time.time() - t0:.0f} s")
    for z in zones:
        for t in TYPES:
            d = {(r[2], r[3]) for r in rows if r[1] == z and r[0] == t}
            st = {}
            for r in rows:
                if r[1] == z and r[0] == t:
                    st.setdefault(r[5] or "aktyvus", set()).add(r[2])
            log(f"  {t} {z}: pranešimų {len({m for m, _ in d})}, būsenos " + ", ".join(f"{k} {len(v)}" for k, v in sorted(st.items())))
    # visos versijos – tik bandomojo laikotarpio pranešimams, kurių paskutinė versija > 1
    need = {}
    for r in rows:
        try:
            rev = int(r[3] or 1)
        except ValueError:
            rev = 1
        p0, p1 = pdt(r[14]), pdt(r[15])
        if rev > 1 and p0 and p1 and p1 > v_from and p0 < v_to:
            need[(r[1], r[0], r[2])] = (p0, p1)
    need_l = sorted(need)[:8000]
    log(f"Versijų istorija: pranešimų {len(need)} (imama {len(need_l)})")
    t1, okc, bad = time.time(), 0, {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for (z, t, m), (got, st) in zip(need_l, ex.map(lambda k: fetch_versions(*k, *need[k]), need_l)):
            if st == "ok":
                okc += 1
                rows += got
            else:
                bad[st[:60]] = bad.get(st[:60], 0) + 1
    log(f"Versijų istorija: pavyko {okc}, nepavyko {sum(bad.values())} {dict(list(bad.items())[:4])}, {time.time() - t1:.0f} s, iš viso užklausų {REQ['n']}")
    seen, uniq = set(), []
    for r in rows:
        k = tuple(r[:22])
        if k not in seen:
            seen.add(k); uniq.append(r)
    with gzip.open(os.path.join(out_dir, "pranešimai.csv.gz"), "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(sorted(uniq, key=lambda r: (r[1], r[0], r[2], r[3], r[16])))
    log(f"Įrašyta eilučių {len(uniq)}; pranešimų versijų {len({(r[0], r[1], r[2], r[3]) for r in uniq})}")
    with open(os.path.join(out_dir, "žurnalas.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(clean(x) for x in LOG) + "\n")


if __name__ == "__main__":
    main()
