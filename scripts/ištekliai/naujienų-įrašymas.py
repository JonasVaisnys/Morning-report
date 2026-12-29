#!/usr/bin/env python3
"""Rytinio institucijų naujienų surinkimo įrašymas su patikra (ESO, VERT, Energetikos ministerija, APVA).

  python3 "scripts/ištekliai/naujienų-įrašymas.py" <puslapio teksto failas> '<kvitas>' [--i data/šaltiniai/institucijų-naujienos.json]
  python3 "scripts/ištekliai/naujienų-įrašymas.py" --nepavyko "<šaltinis>" "<tiksli klaida>" [--i …]

<puslapio teksto failas> – get_page_text grąžintas tekstas (jame – naujienų-surinkimas.js į puslapį įrašytas JSON).
<kvitas> – naujienų-surinkimas.js grąžinta eilutė: {"šaltinis","rasta","nauju","baitai","sha":[8 skaičiai]}.
Šaltinio naujienos įrašomos tik tada, kai perskaityto JSON kontrolinė suma sutampa su kvitu ir visos nuorodos veda į
to šaltinio tinklalapį. Kitaip failas nekeičiamas ir grąžinamas klaidos kodas 1.

Failas data/šaltiniai/institucijų-naujienos.json – vienos dienos (Vilniaus laiku):
  {"data": D, "šaltiniai": {"ESO": {"surinkta", "rasta", "naujų", "klaida"}, …}, "naujienos": [{"šaltinis", "data", "pavadinimas", "nuoroda", "įžanga"}]}
Kiekvienas kvietimas pakeičia tik savo šaltinio dalį; naujos dienos pirmas kvietimas failą pradeda iš naujo.
Jį skaito „naujienų brifingas.py“ (fetch_collected); šaltinis, kurio šiandien faile nėra, būsenos suvestinėje rodomas kaip nesurinktas.
"""
import hashlib
import json
import os
import re
import struct
import sys
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

VLN = ZoneInfo("Europe/Vilnius")
SALTINIAI = {"ESO": "eso.lt", "VERT": "vert.lt", "Energetikos ministerija": "enmin.lrv.lt", "APVA": "apva.lrv.lt"}
LAUKAI = ("data", "pavadinimas", "nuoroda", "įžanga")
ISVESTIS = "data/šaltiniai/institucijų-naujienos.json"


def klaida(t: str) -> None:
    print(f"[naujienų-įrašymas] Neįrašyta: {t}", file=sys.stderr)
    sys.exit(1)


def esamas(out: str, day: str) -> dict:
    try:
        d = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict) or d.get("data") != day or not isinstance(d.get("šaltiniai"), dict) or not isinstance(d.get("naujienos"), list):
        d = {"data": day, "šaltiniai": {}, "naujienos": []}
    return d


def irasyti(out: str, d: dict) -> None:
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = out + ".naujas"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, out)


def main() -> None:
    args = sys.argv[1:]
    out = ISVESTIS
    if "--i" in args:
        i = args.index("--i")
        out = args[i + 1]
        args = args[:i] + args[i + 2:]
    day = datetime.now(VLN).date().isoformat()

    if args and args[0] == "--nepavyko":
        if len(args) != 3 or args[1] not in SALTINIAI:
            klaida("naudojimas: --nepavyko \"<šaltinis>\" \"<klaida>\"; šaltiniai: " + ", ".join(SALTINIAI))
        d = esamas(out, day)
        d["naujienos"] = [n for n in d["naujienos"] if n.get("šaltinis") != args[1]]
        d["šaltiniai"][args[1]] = {"surinkta": datetime.now(VLN).isoformat(timespec="seconds"), "rasta": 0, "naujų": 0,
                                   "klaida": re.sub(r"\s+", " ", args[2]).strip()[:200] or "nepavyko"}
        irasyti(out, d)
        print(f"[naujienų-įrašymas] Pažymėta: {args[1]} nesurinkta ({d['šaltiniai'][args[1]]['klaida']})")
        return

    if len(args) != 2:
        klaida("reikia dviejų argumentų: puslapio teksto failo ir kvito")
    try:
        text = open(args[0], encoding="utf-8").read()
    except OSError as e:
        klaida(f"nepavyko perskaityti {args[0]}: {e}")
    try:
        kv = json.loads(args[1])
        sha = [int(x) for x in kv["sha"]]
        assert len(sha) == 8
    except Exception as e:  # noqa: BLE001
        klaida(f"netinkamas kvitas: {e}")
    a = text.find("{")
    if a < 0:
        klaida("tekste nerasta JSON")
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, a)      # pirmas pilnas JSON objektas; kas po jo – nesvarbu
    except ValueError as e:
        klaida(f"JSON sugadintas: {e}")
    if not isinstance(obj, dict) or not isinstance(obj.get("naujienos"), list):
        klaida("JSON be lauko „naujienos“")
    name = obj.get("šaltinis")
    if name not in SALTINIAI or name != kv.get("šaltinis"):
        klaida(f"šaltinis {name!r} nežinomas arba nesutampa su kvitu ({kv.get('šaltinis')!r})")
    if obj.get("rasta") != kv.get("rasta") or len(obj["naujienos"]) != kv.get("nauju"):
        klaida("naujienų skaičius nesutampa su kvitu")
    for i, x in enumerate(obj["naujienos"], 1):
        if not isinstance(x, dict) or tuple(x) != LAUKAI or not all(isinstance(x[k], str) for k in LAUKAI):
            klaida(f"{i}-osios naujienos laukai ne tokie, kokių tikimasi")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["data"]) or len(x["pavadinimas"].strip()) < 10:
            klaida(f"{i}-osios naujienos data ar pavadinimas netinkami")
        u = urlsplit(x["nuoroda"])
        host = (u.hostname or "").lower()
        if u.scheme != "https" or not (host == SALTINIAI[name] or host.endswith("." + SALTINIAI[name])):
            klaida(f"{i}-osios naujienos nuoroda veda ne į {SALTINIAI[name]}")
    canon = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    got = list(struct.unpack(">8I", hashlib.sha256(canon).digest()))
    if got != sha:
        klaida(f"kontrolinė suma nesutampa (baitų {len(canon)}, kvite {kv.get('baitai')}) – tekstas perskaitytas ar perrašytas netiksliai")

    d = esamas(out, day)
    d["naujienos"] = [n for n in d["naujienos"] if n.get("šaltinis") != name]
    for x in obj["naujienos"][:8]:
        d["naujienos"].append({"šaltinis": name, "data": x["data"], "pavadinimas": re.sub(r"\s+", " ", x["pavadinimas"]).strip(),
                               "nuoroda": x["nuoroda"], "įžanga": re.sub(r"\s+", " ", x["įžanga"]).strip()[:400]})
    rasta = int(obj.get("rasta") or 0)
    d["šaltiniai"][name] = {"surinkta": obj.get("surinkta"), "rasta": rasta, "naujų": len(obj["naujienos"]),
                            "klaida": None if rasta else "puslapio struktūra neatpažinta (0 naujienų sąraše)"}
    irasyti(out, d)
    print(f"[naujienų-įrašymas] Įrašyta {out}: {name} – sąraše {rasta}, naujų {len(obj['naujienos'])}")


if __name__ == "__main__":
    main()
