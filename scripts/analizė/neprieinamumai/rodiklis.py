#!/usr/bin/env python3
"""Neprieinamos galios rodiklis iš ENTSO-E A80/A77 pranešimų (vertinimui; žr. rinkimas.py).

Valymas: imama paskutinė pranešimo versija (arba paskutinė, paskelbta iki nurodyto laiko), atšaukti (A09) ir atsiimti (A13)
pranešimai išmetami; to paties bloko persidengiantys pranešimai nesumuojami (imama didžiausia neprieinama galia);
blokų (A80) ir visos elektrinės (A77) pranešimai tam pačiam laikui nesumuojami (imama didesnė reikšmė, ne daugiau nei elektrinės galia).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

FUEL = {"B01": "biomasė", "B02": "rusvoji anglis", "B03": "dujos", "B04": "dujos", "B05": "akmens anglis", "B06": "mazutas",
        "B07": "skalūnai", "B08": "durpės", "B09": "geoterminė", "B10": "HAE", "B11": "hidro", "B12": "hidro", "B14": "branduolinė",
        "B15": "kita", "B16": "saulė", "B17": "atliekos", "B18": "vėjas", "B19": "vėjas", "B20": "kita"}
DROP_FUEL = {"vėjas", "saulė"}


def load(paths: list[str]) -> pd.DataFrame:
    d = pd.concat([pd.read_csv(p, dtype=str) for p in paths], ignore_index=True)
    d = d.drop_duplicates(subset=[c for c in d.columns if c != "šaltinis"])
    for c in ("pradžia", "pabaiga", "sukurta", "pranešimo_pradžia", "pranešimo_pabaiga"):
        d[c] = pd.to_datetime(d[c], utc=True, errors="coerce")
    for c in ("nominali", "prieinama"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["versija"] = pd.to_numeric(d["versija"], errors="coerce").fillna(1).astype(int)
    d["kuras"] = d["psr"].map(FUEL).fillna("kita")
    d["būsena"] = d["būsena"].fillna("")
    d["elektrinė"] = d["ištekliaus_mrid"].fillna(d["išteklius"])
    d["vienetas"] = np.where(d["tipas"] == "A80", d["bloko_mrid"].fillna(d["blokas"]).fillna(d["elektrinė"]), "*")
    d["trūksta"] = (d["nominali"] - d["prieinama"]).clip(lower=0)
    return d


def pick_versions(d: pd.DataFrame, cutoff=None) -> pd.DataFrame:
    """Kiekvienam pranešimui – paskutinė versija (paskelbta iki cutoff, jei nurodytas); atšaukti ir atsiimti išmetami."""
    x = d if cutoff is None else d[d["sukurta"] <= cutoff]
    if x.empty:
        return x
    key = ["zona", "tipas", "mrid"]
    last = x.groupby(key)["versija"].transform("max")
    x = x[x["versija"] == last]
    return x[~x["būsena"].isin(["A09", "A13"])]


def hourly(x: pd.DataFrame, t0, t1) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Valandinė neprieinama galia [t0, t1) pagal elektrinę: (iš viso, planinė dalis). Grąžina ir dublių statistiką."""
    t0, t1 = pd.Timestamp(t0, tz="UTC") if pd.Timestamp(t0).tzinfo is None else pd.Timestamp(t0), pd.Timestamp(t1, tz="UTC") if pd.Timestamp(t1).tzinfo is None else pd.Timestamp(t1)
    idx = pd.date_range(t0, t1, freq="h", inclusive="left")
    n = len(idx)
    x = x[(x["pabaiga"] > t0) & (x["pradžia"] < t1) & x["trūksta"].notna() & x["pradžia"].notna() & x["pabaiga"].notna()]
    stats = {"blokų_valandų_su_persidengimu": 0, "elektrinių_valandų_A77_ir_A80": 0, "blokų_valandų": 0}
    tot, pln, meta = {}, {}, {}
    for (zona, el), g in x.groupby(["zona", "elektrinė"], sort=False):
        unit_sum_T, unit_sum_P = np.zeros(n), np.zeros(n)
        plant_T, plant_P = np.zeros(n), np.zeros(n)
        has80, has77 = np.zeros(n, bool), np.zeros(n, bool)
        cap77 = np.nan
        for un, gu in g.groupby("vienetas", sort=False):
            T, P, F, cnt = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
            for (mrid, bt), gd in gu.groupby(["mrid", "verslo_tipas"], sort=False):
                tmp = np.zeros(n)
                for s, e, v in zip(gd["pradžia"], gd["pabaiga"], gd["trūksta"]):
                    s, e = max(s, t0), min(e, t1)
                    if e <= s or v <= 0:
                        continue
                    a = (s - t0).total_seconds() / 3600.0
                    b = (e - t0).total_seconds() / 3600.0
                    i0, i1 = int(np.floor(a)), int(np.ceil(b))
                    w = np.ones(i1 - i0)
                    w[0] -= a - i0
                    w[-1] -= i1 - b
                    tmp[i0:i1] += v * w
                cnt += tmp > 0
                if bt == "A53":
                    P = np.maximum(P, tmp)
                else:
                    F = np.maximum(F, tmp)
            T = np.maximum(P, F)
            if un == "*":
                plant_T, plant_P = T, np.minimum(P, T)
                has77 = T > 0
                cap77 = gu["nominali"].max()
            else:
                unit_sum_T += T
                unit_sum_P += np.minimum(P, T)
                has80 |= T > 0
                stats["blokų_valandų"] += int((T > 0).sum())
                stats["blokų_valandų_su_persidengimu"] += int((cnt > 1).sum())
        both = has80 & has77
        stats["elektrinių_valandų_A77_ir_A80"] += int(both.sum())
        use77 = plant_T > unit_sum_T
        T = np.where(use77, plant_T, unit_sum_T)
        Pp = np.where(use77, plant_P, unit_sum_P)
        if not np.isnan(cap77):
            T = np.minimum(T, cap77); Pp = np.minimum(Pp, T)
        if T.max() > 0:
            k = (zona, el)
            tot[k], pln[k] = T, Pp
            meta[k] = (g["išteklius"].iloc[0], g["kuras"].mode().iloc[0])
    cols = pd.MultiIndex.from_tuples([(z, e, *meta[(z, e)]) for z, e in tot], names=["zona", "elektrinė", "pavadinimas", "kuras"])
    T = pd.DataFrame(np.column_stack(list(tot.values())) if tot else np.zeros((n, 0)), index=idx, columns=cols)
    P = pd.DataFrame(np.column_stack(list(pln.values())) if pln else np.zeros((n, 0)), index=idx, columns=cols)
    return T, P, stats


def by_group(T: pd.DataFrame) -> pd.DataFrame:
    """Suvestinė pagal zoną ir kurą (be vėjo ir saulės)."""
    keep = [c for c in T.columns if c[3] not in DROP_FUEL]
    return T[keep].T.groupby(level=["zona", "kuras"]).sum().T
