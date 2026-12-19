"""Duomenys kainos šaknų schemai: savaitės zonų kainos, vidutiniai srautai jungtimis, Lietuvos jungčių
prekybos grafikai ir savaitės bloko „Kas lėmė kaimynų kainas“ JSON.

Naudojimas:  python3 schemos-duomenys.py <repozitorija> [savaitės pirmadienis, YYYY-MM-DD] [išvestis.json]
Pirmadienis – savaitės apžvalgos data (schema rodo ankstesnę pirmadienio–sekmadienio savaitę)."""
import importlib.util
import json
import os
import sys
from datetime import date, timedelta

REPO = sys.argv[1]
MON = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema-duomenys.json")


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, "scripts", file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ks = _load("kainos_šaknys", "kainos šaknys.py")
kv = _load("kainos_veiksniai", "kainos veiksniai.py")
data_dir = os.path.join(REPO, "data")
if MON is None:
    blk = json.load(open(os.path.join(data_dir, "savaitė", "kainos-šaknys.json"), encoding="utf-8"))
    MON = date.fromisoformat(blk["data"])
else:
    blk = ks.build(data_dir, MON)
D = ks.Data(data_dir)
start = MON - timedelta(days=7)
days = [start + timedelta(days=i) for i in range(7)]

NP = D.P[D.P.date.isin(days)]
ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI", "DK1", "DK2", "DE", "NL", "PL", "EE", "LV", "LT"]
prices = {z: round(float(NP[z].mean()), 1) for z in ZONES}

f = D.flows.loc[str(start):str(days[-1])].mean()
net = lambda a, b: round(float(f[f"srautas_{a}_{b}"] - f[f"srautas_{b}_{a}"]))
PAIRS = [("NO2", "DE"), ("NO2", "NL"), ("NO2", "GB"), ("NO2", "DK1"), ("SE4", "DE"), ("SE4", "PL"), ("SE4", "LT"), ("SE4", "DK2"),
         ("SE3", "DK1"), ("DK1", "DE"), ("DK2", "DE"), ("DK1", "DK2"), ("FI", "EE"), ("SE3", "FI"), ("SE1", "FI"), ("SE1", "SE2"),
         ("SE2", "SE3"), ("SE3", "SE4"), ("NO1", "SE3"), ("NO1", "NO2"), ("NO3", "SE2"), ("NO4", "SE2"), ("NO3", "NO1"), ("NO5", "NO1"), ("NO5", "NO2")]
flows = {f"{a}-{b}": net(a, b) for a, b in PAIRS}

# Lietuvos jungtys – kitos paros prekybos grafikai, kaip savaitės apžvalgos lentelėje „Kaimynai“
j = kv._read("jungtys.csv.gz")
j["date"] = j.index.tz_convert("Europe/Vilnius").date
J = j[j.date.isin(days)]
lt = {"LV→LT": round(float((J.prekyba_LV_LT - J.prekyba_LT_LV).mean())),
      "SE4→LT": round(float((J.prekyba_SE4_LT - J.prekyba_LT_SE4).mean())),
      "LT→PL": round(float((J.prekyba_LT_PL - J.prekyba_PL_LT).mean()))}

json.dump({"kainos": prices, "srautai": flows, "lt_prekyba": lt, "blokas": blk}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{start} – {days[-1]}: {OUT}")
