#!/usr/bin/env python3
"""Rytinio TAR surinkimo įrašymas su patikra.

  python3 "scripts/ištekliai/tar-įrašymas.py" <puslapio teksto failas> '<kvitas>' [--i data/šaltiniai/tar.json]

<puslapio teksto failas> – get_page_text grąžintas tekstas (jame – tar-surinkimas.js į puslapį įrašytas JSON).
<kvitas> – tar-surinkimas.js grąžinta eilutė: {"nuo","iki","viso","aktu","baitai","sha":[8 skaičiai]}.
Failas data/šaltiniai/tar.json perrašomas tik tada, kai perskaityto JSON kontrolinė suma sutampa su kvitu.
Kitaip failas nekeičiamas ir grąžinamas klaidos kodas 1.

Nuo 2026-12-29 po JSON tekste gali būti žymė =====TEKSTAI===== ir aktų teksto ištraukos („<TAR kodas> >>> <ištrauka>“).
Jos įrašomos į data/šaltiniai/tar-tekstai.json (šalia tar.json) be kontrolinės sumos: tai tik medžiaga eilutei „apie ką“
(„teisės aktų aprašai.py“), todėl netikslumas ar klaida čia tar.json įrašymo nestabdo.

  python3 "scripts/ištekliai/tar-įrašymas.py" --turi [data/šaltiniai/aktų-aprašai.json]
išspausdina eilutę `const TURI = [...];` – aktų kodus, kuriems eilutė „apie ką“ jau sukurta iš teksto (ne vien iš pavadinimo).
Ji dedama į surinkimo skriptą, kad tų aktų ištraukos nebūtų renkamos ir perrašinėjamos iš naujo.
"""
import hashlib
import json
import os
import re
import struct
import sys

ZYME = "=====TEKSTAI====="

LAUKAI = ("pavadinimas", "sritis", "rusis", "priemusi_inst", "priimtas", "paskelbta_tar", "isigalioja", "tar_kodas", "atv_dok_nr", "nuoroda")


def klaida(t: str) -> None:
    print(f"[tar-įrašymas] Neįrašyta: {t}", file=sys.stderr)
    sys.exit(1)


def tekstai(extra: str, obj: dict, out: str) -> None:
    """Aktų teksto ištraukos → tar-tekstai.json šalia tar.json. Paliekamos ir ankstesnės ištraukos aktų, kurie dar yra surinkime."""
    try:
        path = os.path.join(os.path.dirname(out) or ".", "tar-tekstai.json")
        kodai = {str(x.get("tar_kodas")) for x in obj["aktai"] if x.get("tar_kodas")}
        try:
            old = json.load(open(path, encoding="utf-8")).get("tekstai") or {}
        except (OSError, ValueError, AttributeError):
            old = {}
        new = {k: v for k, v in old.items() if k in kodai and isinstance(v, str)}
        found = 0
        extra = extra.split("\nTab Context:")[0]          # įrankio prierašas po puslapio teksto
        for m in re.finditer(r"(\d{4}-\d{3,6}) >>> (.*?)(?=\s+\d{4}-\d{3,6} >>> |\Z)", extra, re.S):
            k, t = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()
            if k in kodai and len(t) >= 40:
                new[k] = t[:600]
                found += 1
        with open(path + ".naujas", "w", encoding="utf-8") as f:
            json.dump({"surinkta": obj.get("surinkta"), "tekstai": dict(sorted(new.items()))}, f, ensure_ascii=False, indent=1)
        os.replace(path + ".naujas", path)
        print(f"[tar-įrašymas] Teksto ištraukų: naujų {found}, iš viso {len(new)} ({path})")
    except Exception as e:  # noqa: BLE001 – neprivaloma dalis
        print(f"[tar-įrašymas] Teksto ištraukos neįrašytos: {e}", file=sys.stderr)


def turi(path: str) -> None:
    try:
        ap = json.load(open(path, encoding="utf-8")).get("aprašai") or {}
        kodai = sorted(k for k, v in ap.items() if isinstance(v, dict) and v.get("apie") and v.get("iš") != "pavadinimas")
    except (OSError, ValueError, AttributeError):
        kodai = []
    print("const TURI = " + json.dumps(kodai) + ";")


def main() -> None:
    if "--turi" in sys.argv:
        rest = [a for a in sys.argv[1:] if a != "--turi"]
        turi(rest[0] if rest else "data/šaltiniai/aktų-aprašai.json")
        return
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
    text, _, extra = text.partition(ZYME)          # po žymės – neprivalomos aktų teksto ištraukos
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        klaida("tekste nerasta JSON")
    try:
        # pirmas pilnas JSON objektas; kas po jo (ištraukos be žymės, įrankio prierašai) – JSON nebepriklauso
        obj, end = json.JSONDecoder().raw_decode(text, a)
        extra = extra or text[end:]
    except ValueError:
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
    tekstai(extra, obj, out)


if __name__ == "__main__":
    main()
