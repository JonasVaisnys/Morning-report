#!/usr/bin/env python3
"""
Savaitinė kainos modelio peržiūra — MB Enerconsult
===================================================
Jono prašymas 2026-12-24 („noriu, kad kas savaitę modelis visas save peržiūrėtų ir nuolat tikslintų“), pritarimas 2026-12-30.
Pirmadieniais, kai dienos ataskaita jau paruošta ir laiškai suplanuoti, patikrinama, ar kitas modelio variantas kainą būtų
paaiškinęs tiksliau. Geresnis įjungiamas pats, bet tik su įrodymu; galioja nuo kitos dienos ataskaitos.

Matas – „kita“, t. y. kainos dalis, kurios veiksniai nepaaiškina (paros vidurkis, €/MWh, su kainos kilmės taisykle).
Patikra slenkanti: paskutinės 26 savaitės, kiekvieną savaitę variantas apmokomas tik iš ankstesnių dienų ir vertinamas tomis,
kurių nematė.

Variantai (KANDIDATAI): laiko svoriai (visi duomenys vienodo svorio arba naujesni svaresni – pusamžis 90, 120, 180 d.) ir Estijos
jungčių žymos (EE–FI, EE–LV pilnai apkrautos). 60 d. pusamžio nėra tyčia: pusmečio tikslumas toks pat kaip 90–120 d., o
„įprasta kaina“ pasikeistų labiausiai (2026-12-30 patikra).

Variantas keičia galiojantį, kai kartu:
  • paskutinių 8 sav. vidutinė |kita| mažesnė bent 5 %;
  • geresnis bent 5 iš tų 8 savaičių;
  • per paskutines 2 sav. ir per visas 26 sav. ne blogesnis.
Jei tinka keli – imamas mažiausios 8 ir 26 sav. paklaidų (santykiu su galiojančiu) vidurkis. Imitacija 2026-07…12: „kita“
8,84 → 8,40 €/MWh, du pakeitimai per pusmetį.

Išvestis (data/modelis/):
  nustatymai.json      galiojantys nustatymai (skaito „rinkos situacija.py“); „užrakinta“: true – peržiūra jų nebekeičia
  peržiūra.json        paskutinės peržiūros rezultatas (rodomas būsenos suvestinėje)
  peržiūros.jsonl      visų peržiūrų žurnalas
Grąžinti ankstesnį variantą: nustatymai.json lauką „nustatymai“ pakeisti „ankstesni“ reikšme arba failą ištrinti (tada galioja
pagrindiniai – modelis iki 2026-12-30).

Naudojimas:
  python "scripts/modelio peržiūra.py" 2027-01-04 [--tik-tikrinti] [--modelis data/modelis]
"""

import importlib.util
import json
import os
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

os.environ.setdefault("OMP_NUM_THREADS", "1")          # lygiagretinama procesais, ne gijomis
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("rs", os.path.join(HERE, "rinkos situacija.py"))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)

SAVAITĖS, PAGRINDINĖS, NAUJAUSIOS = 26, 8, 2
RIBA, GERIAU_BENT = 0.05, 5
KANDIDATAI = [{"pusamžis_d": h, "estijos_jungtys": ee} for ee in (False, True) for h in (None, 90, 120, 180)]
RIBA_KITA = 10.0
_S = None


def pavadinimas(n: dict) -> str:
    h = n.get("pusamžis_d")
    t = f"naujesni duomenys svaresni (pusamžis {h:g} d.)" if h else "visi duomenys vienodo svorio"
    return t + (", su Estijos jungtimis" if n.get("estijos_jungtys") else "")


def sk(x: float, d: int = 1) -> str:
    return f"{abs(x):.{d}f}".replace(".", ",") if x >= 0 or round(abs(x), d) == 0 else "−" + f"{abs(x):.{d}f}".replace(".", ",")


def savaitė(arg) -> list[tuple[int, str, float, float]]:
    """Vienas variantas, viena savaitė: apmokoma iš dienų iki jos, grąžinama kiekvienos dienos „kita“ ir kaina."""
    global _S
    if _S is None:
        _S = rs.Situation()
    i, nust, a, b = arg
    df = _S.df
    tr, te = df[df.date < a], df[(df.date >= a) & (df.date < b)]
    if len(te) < 20 or len(tr) < 5000:
        return []
    f, mono = rs.feats_c(nust)
    pc = rs.fit_n(tr, f, mono, nust=nust).predict(te[f]) * te.srmc.to_numpy()
    p = te.p.to_numpy(float)
    nb = np.column_stack([te[f"p_{z}"].to_numpy(float) for z in rs.KILME_ZONOS])
    eq = rs.same_price(p[:, None], nb)
    ps = np.where(eq.any(axis=1), np.where(eq, nb, 0.0).sum(axis=1) / np.maximum(eq.sum(axis=1), 1), pc)
    g = pd.DataFrame({"d": te.date.to_numpy(), "p": p, "ps": ps}).groupby("d").agg(p=("p", "mean"), ps=("ps", "mean"), n=("p", "size"))
    g = g[g.n >= 20]
    return [(i, d.isoformat(), float(r.p - r.ps), float(r.p)) for d, r in g.iterrows()]


def praėjusi_savaitė(day: date, data: str) -> dict:
    """Kaip sekėsi ataskaitose: „kita“ iš dienų archyvo."""
    v = {}
    for k in range(7, 0, -1):
        d = (day - timedelta(days=k)).isoformat()
        try:
            with open(os.path.join(data, "archyvas", f"{d}.json"), encoding="utf-8") as f:
                v[d] = float(json.load(f)["elektros_rinka"]["indėliai"]["kita"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if not v:
        return {}
    top = max(v, key=lambda d: abs(v[d]))
    return {"dienų": len(v), "vidutinė": round(sum(abs(x) for x in v.values()) / len(v), 1), "virš_ribos": sum(abs(x) >= RIBA_KITA for x in v.values()),
            "poslinkis": round(sum(v.values()) / len(v), 1), "didžiausia": {"data": top, "kita": round(v[top], 1)}}


def main() -> None:
    args = sys.argv[1:]
    kat = args[args.index("--modelis") + 1] if "--modelis" in args else os.path.join(HERE, "..", "data", "modelis")
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--modelis")]
    vln = ZoneInfo("Europe/Vilnius")
    day = date.fromisoformat(pos[0]) if pos else datetime.now(vln).date()
    os.makedirs(kat, exist_ok=True)
    nf = os.path.join(kat, "nustatymai.json")
    t0 = time.time()
    dabar = rs.nustatymai(nf)
    try:
        with open(nf, encoding="utf-8") as f:
            užrakinta = bool(json.load(f).get("užrakinta"))
    except (OSError, ValueError, AttributeError):
        užrakinta = False
    var = [dict(dabar)] + [v for v in ({**dabar, **k} for k in KANDIDATAI) if v != dabar]      # pirmas – galiojantis
    res = {"data": day.isoformat(), "atlikta": datetime.now(vln).isoformat(timespec="seconds"), "galiojo": dabar, "galiojo_pavadinimas": pavadinimas(dabar),
           "praėjusi_savaitė": praėjusi_savaitė(day, os.path.join(kat, ".."))}
    jobs = [(i, v, day - timedelta(days=7 * (k + 1)), day - timedelta(days=7 * k)) for i, v in enumerate(var) for k in range(SAVAITĖS)]
    with ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 1)) as ex:
        rows = [r for x in ex.map(savaitė, jobs, chunksize=2) for r in x]
    E = pd.DataFrame(rows, columns=["i", "d", "kita", "p"]).pivot(index="d", columns="i", values="kita").dropna()
    E.index = pd.to_datetime(E.index)
    since = lambda w: E[E.index >= pd.Timestamp(day - timedelta(days=7 * w))].abs()
    a26, a8, a2 = since(SAVAITĖS), since(PAGRINDINĖS), since(NAUJAUSIOS)
    if len(a8) < 50 or len(a2) < 12 or len(a26) < 150:
        res |= {"sprendimas": "neatlikta", "priežastis": f"nepakanka dienų: 8 sav. – {len(a8)}, 26 sav. – {len(a26)}"}
    else:
        wk = lambda i: sum(float(a8[i][(a8.index >= pd.Timestamp(day - timedelta(days=7 * (k + 1)))) & (a8.index < pd.Timestamp(day - timedelta(days=7 * k)))].mean())
                           < float(a8[0][(a8.index >= pd.Timestamp(day - timedelta(days=7 * (k + 1)))) & (a8.index < pd.Timestamp(day - timedelta(days=7 * k)))].mean())
                           for k in range(PAGRINDINĖS))
        tab = []
        for i, v in enumerate(var):
            m8, m2, m26 = float(a8[i].mean()), float(a2[i].mean()), float(a26[i].mean())
            b8, b2, b26 = float(a8[0].mean()), float(a2[0].mean()), float(a26[0].mean())
            n = wk(i) if i else 0
            tab.append({"nustatymai": v, "pavadinimas": pavadinimas(v), "8_sav": round(m8, 2), "2_sav": round(m2, 2), "26_sav": round(m26, 2), "savaičių_geriau": n,
                        "tinka": bool(i and m8 <= (1 - RIBA) * b8 and n >= GERIAU_BENT and m2 <= b2 and m26 <= b26), "balas": round(0.5 * m8 / b8 + 0.5 * m26 / b26, 4)})
        ok = sorted((x for x in tab if x["tinka"]), key=lambda x: x["balas"])
        best = ok[0] if ok else min(tab, key=lambda x: x["8_sav"])
        res |= {"variantai": tab, "sprendimas": "pakeista" if ok and not užrakinta else "užrakinta" if ok else "nekeista",
                "geriausias": {k: best[k] for k in ("pavadinimas", "8_sav", "2_sav", "26_sav", "savaičių_geriau")}, "galiojančio_8_sav": tab[0]["8_sav"]}
        if ok:
            S = rs.Situation()                                       # kaip pasikeistų šios dienos „įprasta kaina“
            n = {}
            for key, v in (("buvo", dabar), ("bus", best["nustatymai"])):
                S.nust = v
                r = S.explain(day)
                if r:
                    n[key] = {"norma": r["kaina"]["norma"], "būsena": r["kaina"]["būsena"], "kita": r["indėliai"]["kita"]}
            res["norma"] = n
            res["naujas"] = best["nustatymai"]
    p, L = res["praėjusi_savaitė"], []
    if p:
        L.append(f"praėjusią savaitę nepaaiškinta vid. {sk(p['vidutinė'])} €/MWh, virš 10 – {p['virš_ribos']} d. iš {p['dienų']} (daugiausia {p['didžiausia']['data'][5:]}: {sk(p['didžiausia']['kita'])})")
    if res["sprendimas"] == "neatlikta":
        L.append(f"variantų palyginti nepavyko: {res['priežastis']}")
    else:
        g = res["geriausias"]
        if res["sprendimas"] == "pakeista":
            L.append(f"nuo rytojaus įjungtas tikslesnis variantas – {g['pavadinimas']}: 8 sav. paklaida {sk(res['galiojančio_8_sav'])} → {sk(g['8_sav'])} €/MWh")
            if len(res.get("norma") or {}) == 2:
                L.append(f"„įprasta kaina“ šiai dienai būtų {sk(res['norma']['bus']['norma'], 0)} vietoj {sk(res['norma']['buvo']['norma'], 0)} €/MWh")
        elif res["sprendimas"] == "užrakinta":
            L.append(f"tikslesnis variantas yra ({g['pavadinimas']}: {sk(res['galiojančio_8_sav'])} → {sk(g['8_sav'])} €/MWh), bet nustatymai užrakinti")
        else:
            L.append(f"modelis nekeistas ({res['galiojo_pavadinimas']}; 8 sav. paklaida {sk(res['galiojančio_8_sav'])} €/MWh), aiškiai geresnio varianto nėra")
    res["tekstas"] = "; ".join(L)
    res["trukmė_s"] = round(time.time() - t0)
    print(res["tekstas"])
    for x in res.get("variantai") or []:
        print(f"  {'✓' if x['tinka'] else ' '} {x['pavadinimas']:70s} 8 sav. {x['8_sav']:6.2f} | 2 sav. {x['2_sav']:6.2f} | 26 sav. {x['26_sav']:6.2f} | geriau {x['savaičių_geriau']} iš 8")
    print(f"Trukmė {res['trukmė_s']} s")
    if "--tik-tikrinti" in args:
        return
    if res["sprendimas"] == "pakeista":
        with open(nf + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump({"nustatymai": res["naujas"], "pavadinimas": pavadinimas(res["naujas"]), "įjungta": day.isoformat(), "kas": "savaitinė peržiūra",
                       "ankstesni": dabar, "užrakinta": False}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(nf + ".tmp", nf)
    with open(os.path.join(kat, "peržiūra.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(kat, "peržiūros.jsonl"), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({k: res[k] for k in ("data", "sprendimas", "galiojo", "naujas", "galiojančio_8_sav", "geriausias", "norma", "praėjusi_savaitė") if k in res}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
