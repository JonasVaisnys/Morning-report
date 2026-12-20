#!/usr/bin/env python3
"""Rytinio TAR surinkimo įrašymas su patikra.

  python3 "scripts/ištekliai/tar-įrašymas.py" <puslapio teksto failas> '<kvitas>' [--i data/šaltiniai/tar.json]

<puslapio teksto failas> – get_page_text grąžintas tekstas (jame – tar-surinkimas.js į puslapį įrašytas JSON).
<kvitas> – tar-surinkimas.js grąžinta eilutė: {"nuo","iki","viso","aktu","baitai","sha":[8 skaičiai]}.
Failas data/šaltiniai/tar.json perrašomas tik tada, kai perskaityto JSON kontrolinė suma sutampa su kvitu.
Kitaip failas nekeičiamas ir grąžinamas klaidos kodas 1.
"""
import hashlib
import json
import os
import struct
import sys

LAUKAI = ("pavadinimas", "sritis", "rusis", "priemusi_inst", "priimtas", "paskelbta_tar", "isigalioja", "tar_kodas", "atv_dok_nr", "nuoroda")


def klaida(t: str) -> None:
    print(f"[tar-įrašymas] Neįrašyta: {t}", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--i"]
    out = "data/šaltiniai/tar.json"
    if "--i" in sys.argv:
        out = sys.argv[sys.argv.index("--i") + 1]
        args.remove(out)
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
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        klaida("tekste nerasta JSON")
    try:
        obj = json.loads(text[a:b + 1])
    except ValueError as e:
        klaida(f"JSON sugadintas: {e}")
    if not isinstance(obj, dict) or not isinstance(obj.get("aktai"), list):
        klaida("JSON be lauko „aktai“")
    for k in ("nuo", "iki", "viso"):
        if obj.get(k) != kv.get(k):
            klaida(f"laukas „{k}“ ({obj.get(k)!r}) nesutampa su kvitu ({kv.get(k)!r})")
    if len(obj["aktai"]) != kv.get("aktu"):
        klaida(f"aktų skaičius {len(obj['aktai'])} nesutampa su kvitu ({kv.get('aktu')})")
    for i, x in enumerate(obj["aktai"], 1):
        if not isinstance(x, dict) or tuple(x) != LAUKAI:
            klaida(f"{i}-ojo akto laukai ne tokie, kokių tikimasi")
        if not str(x.get("nuoroda") or "").startswith("https://"):
            klaida(f"{i}-ojo akto nuoroda ne https")
    canon = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    got = list(struct.unpack(">8I", hashlib.sha256(canon).digest()))
    if got != sha:
        klaida(f"kontrolinė suma nesutampa (baitų {len(canon)}, kvite {kv.get('baitai')}) – tekstas perskaitytas ar perrašytas netiksliai")
    tmp = out + ".naujas"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, out)
    print(f"[tar-įrašymas] Įrašyta {out}: {obj['nuo']} – {obj['iki']}, viso {obj['viso']}, energetikos aktų {len(obj['aktai'])}")


if __name__ == "__main__":
    main()
