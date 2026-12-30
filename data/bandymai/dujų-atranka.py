#!/usr/bin/env python3
"""Bandymas (tik šakoje): ką atrenka pakeista užklausa, kai sąraše daug dujų naujienų. Dujų naujienos – visos iš archyvo,
kitos – to paties laikotarpio archyvo naujienos. Kviečiamas tikras Claude API; rezultatas – data/bandymai/rezultatas/dujų-atranka.json."""
import glob, importlib.util, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")
spec = importlib.util.spec_from_file_location("nb", os.path.join(ROOT, "scripts", "naujienų brifingas.py"))
nb = importlib.util.module_from_spec(spec); spec.loader.exec_module(nb)
seen, gas, other = set(), [], []
for f in sorted(glob.glob(os.path.join(ROOT, "data", "archyvas", "*.json"))):
    for x in ((json.load(open(f, encoding="utf-8")).get("naujienos") or {}).get("naujienos") or []):
        k = x.get("nuoroda") or x["pavadinimas"]
        if k in seen: continue
        seen.add(k)
        it = {"source": x["šaltinis"], "title": x["pavadinimas"], "desc": x.get("santrauka") or "", "date": x.get("paskelbta") or "", "link": x.get("nuoroda") or ""}
        (gas if re.search(r"duj|sgd|skgd|KN Energies|Amber Grid", it["title"] + " " + it["desc"], re.I) else other).append(it)
out = []
for name, rest in (("lapkritis – gruodžio pradžia", other[:14]), ("gruodžio antra pusė", other[-14:])):
    cand = [it for it in gas + rest if not nb.gas_tariff_only(it["title"], it["desc"])]
    res = nb.generate_json(cand, "2026-12-30")
    links = {it["link"] or it["title"]: it for it in gas}
    out.append({"rinkinys": name, "kandidatų": len(cand), "iš jų mini dujas": len([1 for it in cand if (it["link"] or it["title"]) in links]),
                "atrinkta": [{"dujos": (n.get("nuoroda") or "") in links, "šaltinis": n["šaltinis"], "pavadinimas": n["pavadinimas"], "santrauka": n["santrauka"]} for n in res["naujienos"]]})
json.dump(out, open(os.path.join(HERE, "rezultatas", "dujų-atranka.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
