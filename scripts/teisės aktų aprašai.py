#!/usr/bin/env python3
"""
Teisės aktų aprašai — viena eilutė, apie ką aktas
==================================================
Jono užduotis 2026-12-29: registro pavadinimai ilgi ir iš jų neaišku, ar aktas aktualus, todėl prie
kiekvieno ataskaitose rodomo akto pridedama viena trumpa eilutė „apie ką“.

Šaltiniai:
  data/šaltiniai/tar.json          rytinio surinkimo per Chrome aktai (pavadinimas, rūšis, institucija, datos)
  data/šaltiniai/tar-tekstai.json  aktų teksto ištraukos, jei rytinis surinkimas jas pateikė ({"tekstai": {tar_kodas: "…"}})
Rezultatas:
  data/šaltiniai/aktų-aprašai.json {"atnaujinta": D, "aprašai": {tar_kodas: {"apie": "…", "iš": "tekstas" | "pavadinimas", "data": D}}}

Aprašas kuriamas vieną kartą (Claude API) ir laikomas talpykloje pagal TAR kodą; jei vėliau atsiranda
teksto ištrauka, iš pavadinimo sukurtas aprašas perrašomas. Rankiniai įrašai ("iš": "rankinis") nekeičiami.
Aktai iš sričių, kurios ataskaitose nerodomos (teisės-aktų-atranka.json, „nerodyti_sričių“), praleidžiami.
Nepavykus (nėra rakto, API klaida) talpykla nekeičiama – ataskaita tada rodo akto pavadinimą.

Naudojimas:
  python "scripts/teisės aktų aprašai.py" 2026-12-30 [--data-dir data] [--tik-sąrašas]
"""

import json
import os
import re
import sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "claude-sonnet-5-5"
MODEL_FALLBACK = "claude-haiku-4-5"
MAX_LEN = 140            # ilgesnė eilutė atmetama (prašoma iki 110 simbolių)
KEEP_DAYS = 120          # tiek dienų talpykloje laikomi aktai, kurių surinkime nebėra
BATCH = 25               # tiek aktų vienoje užklausoje

TOOL = {
    "name": "pateikti_aprasus",
    "description": "Pateikti po vieną trumpą eilutę apie kiekvieną teisės aktą.",
    "input_schema": {
        "type": "object",
        "properties": {
            "aprasai": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "nr": {"type": "integer", "description": "Akto numeris iš sąrašo."},
                        "apie": {"type": "string", "description": "Viena eilutė iki 110 simbolių, be taško pabaigoje."},
                    },
                    "required": ["nr", "apie"],
                },
            },
        },
        "required": ["aprasai"],
    },
}


def log(msg: str) -> None:
    print(f"[aktų aprašai] {msg}", file=sys.stderr)


def load(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def clean(text: str) -> str:
    """Viena eilutė be kabučių aplink visą tekstą ir be taško pabaigoje."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) > 1 and t[0] in "„\"“" and t[-1] in "“\"”" and t.count(t[0]) == 1:
        t = t[1:-1].strip()
    if t.endswith(".") and not re.search(r"(?:^|[\s(])(?:m|d|str|p|d\.d|kt|pan|mln|mlrd|tūkst|proc|val|pvz|Nr|r)\.$", t):
        t = t.rstrip(".").strip()                       # taškas po santrumpos („2022 m.“) paliekamas
    return t


def hidden(a: dict, rules: dict) -> bool:
    """Ar aktas ataskaitose nerodomas (ta pati taisyklė kaip ataskaita.act_hidden): sritis, pavadinimo žodžiai, institucija."""
    t = str(a.get("pavadinimas") or "").lower()
    inst = str(a.get("priemusi_inst") or "").lower()
    return ((a.get("sritis") or "") in (rules.get("nerodyti_sričių") or [])
            or any(k in t for k in rules.get("nerodyti_pavadinime") or [])
            or any(k in inst for k in rules.get("nerodyti_institucijų") or []))


def prompt_for(acts: list[dict], texts: dict) -> str:
    rows = []
    for i, a in enumerate(acts, 1):
        head = " | ".join(x for x in (f"Rūšis: {a.get('rusis') or '–'}", f"Priėmė: {a.get('priemusi_inst') or '–'}",
                                      f"Sritis: {a.get('sritis') or '–'}", f"Įsigalioja: {str(a.get('isigalioja') or '–')[:400]}") if x)
        row = f"[{i}] {head}\nPavadinimas: {a.get('pavadinimas') or ''}"
        t = texts.get(a.get("tar_kodas") or "")
        if t:
            row += f"\nTeksto ištrauka: {t}"
        rows.append(row)
    return f"""Tu esi MB Enerconsult teisės aktų redaktorius. Skaitytojas – atsinaujinančios energetikos, kaupiklių ir elektros tinklų specialistas.
Kiekvienam aktui iš sąrašo parašyk vieną trumpą eilutę (iki 110 simbolių), iš kurios jis per kelias sekundes supras, apie ką aktas ir ar jis jam aktualus.

Taisyklės:
- Rašyk tik tai, kas yra pateiktame pavadinime, laukuose ar teksto ištraukoje. Nieko nespėliok ir nepridėk žinių iš kitur.
- Pasakyk esmę: kas nustatoma, keičiama, tvirtinama ar skiriama ir kam tai taikoma. Ilgo pavadinimo neperrašinėk – iš jo paimk tai, kas svarbiausia (vietovę, objektą, sritį).
- Jei iš turimos informacijos esmės nustatyti negalima, parašyk tik tiek, kiek žinoma (pvz. „Keičiamas Energetikos įstatymo 19-3 straipsnis“).
- Rašyk paprasta kalba, kaip trumpai pasakytum kolegai. Straipsnių, dalių ir punktų numerių, įsakymų numerių ir jų datų nerašyk; keičiamo dokumento pavadinimą (įstatymo, taisyklių, reglamento, plano) palik.
- Įsigaliojimo datos nerašyk – ji ataskaitoje rodoma atskirai. Kitas datas ir skaičius (kainas, sumas, terminus) rašyk tik tada, kai jie yra esmė.
- Be įvadinių žodžių („Šis aktas…“, „Dėl…“), be vertinimų, be taško pabaigoje. Pirmoji raidė didžioji, toliau – įprasta rašyba; jokio teksto vien didžiosiomis raidėmis.
- Įmonių ir institucijų pavadinimų į kabutes nedėk. Lietuviški skaičiai: dešimtainis kablelis, tarpas prieš %.
- Prieš vienintelį jungtuką „ir“ kablelio nedėk.

Rezultatą pateik vieną kartą iškviesdamas įrankį pateikti_aprasus (laukas „nr“ – akto numeris iš sąrašo).

AKTAI:
{chr(10).join(rows)}"""


def ask(prompt: str) -> list[dict]:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    last = None
    for model in (MODEL, MODEL_FALLBACK):
        try:
            msg = client.messages.create(model=model, max_tokens=6000, tools=[TOOL], messages=[{"role": "user", "content": prompt}])
            for b in msg.content:
                if getattr(b, "type", "") == "tool_use" and b.name == TOOL["name"] and isinstance(b.input, dict):
                    log(f"modelis: {model}")
                    return b.input.get("aprasai") or []
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            m = re.search(r"\{.*\}", text, re.S)
            if m:
                return json.loads(m.group(0)).get("aprasai") or []
            log(f"{model}: atsakyme nėra įrankio kvietimo (stop_reason={msg.stop_reason})")
        except Exception as exc:                           # noqa: BLE001 – bandomas atsarginis modelis
            last = exc
            log(f"{model}: {type(exc).__name__}: {str(exc)[:200]}")
    raise last or RuntimeError("modelis aprašų nepateikė")


def main() -> None:
    args = sys.argv[1:]
    data_dir = os.path.join(HERE, "..", "data")
    if "--data-dir" in args:
        data_dir = args[args.index("--data-dir") + 1]
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--data-dir")]
    day = pos[0] if pos else date.today().isoformat()
    src = os.path.join(data_dir, "šaltiniai")
    out_path = os.path.join(src, "aktų-aprašai.json")

    rules = load(os.path.join(HERE, "ištekliai", "teisės-aktų-atranka.json")) or {}
    tar = load(os.path.join(src, "tar.json")) or {}
    acts = [a for a in tar.get("aktai") or [] if isinstance(a, dict) and a.get("tar_kodas") and not hidden(a, rules)]
    tx = load(os.path.join(src, "tar-tekstai.json")) or {}
    texts = {k: re.sub(r"\s+", " ", str(v)).strip()[:1500] for k, v in (tx.get("tekstai") or {}).items() if v} if isinstance(tx, dict) else {}
    cache = load(out_path) or {}
    known = cache.get("aprašai") if isinstance(cache.get("aprašai"), dict) else {}

    todo = []
    for a in acts:
        k = a["tar_kodas"]
        old = known.get(k) if isinstance(known.get(k), dict) else None
        if not old or not old.get("apie") or (old.get("iš") == "pavadinimas" and k in texts):
            todo.append(a)
    log(f"{day}: rodomų aktų {len(acts)}, su teksto ištrauka {sum(1 for a in acts if a['tar_kodas'] in texts)}, naujų aprašų reikia {len(todo)}")
    if "--tik-sąrašas" in args:
        for a in todo:
            print(a["tar_kodas"], "|", a.get("sritis"), "|", (a.get("pavadinimas") or "")[:120])
        return
    made = 0
    if todo and not os.environ.get("ANTHROPIC_API_KEY"):
        log("ANTHROPIC_API_KEY nenustatytas – aprašai nekuriami")
        todo = []
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        try:
            rows = ask(prompt_for(part, texts))
        except Exception as exc:                           # noqa: BLE001 – ataskaita gaminama ir be aprašų
            log(f"aprašų sukurti nepavyko: {type(exc).__name__}: {str(exc)[:200]}")
            break
        for r in rows:
            try:
                a = part[int(r["nr"]) - 1]
            except (KeyError, ValueError, IndexError, TypeError):
                continue
            t = clean(r.get("apie"))
            if not (10 <= len(t) <= MAX_LEN) or t.isupper():
                log(f"atmesta ({a['tar_kodas']}): {t[:80]!r}")
                continue
            known[a["tar_kodas"]] = {"apie": t, "iš": "tekstas" if a["tar_kodas"] in texts else "pavadinimas", "data": day}
            made += 1
    # talpykla: palikti šio surinkimo aktus ir neseniai kurtus aprašus
    try:
        limit = (date.fromisoformat(day) - timedelta(days=KEEP_DAYS)).isoformat()
    except ValueError:
        limit = ""
    now = {a["tar_kodas"] for a in acts}
    known = {k: v for k, v in known.items() if isinstance(v, dict) and (k in now or str(v.get("data") or "") >= limit)}
    if made or known != (cache.get("aprašai") or {}):
        os.makedirs(src, exist_ok=True)
        with open(out_path + ".naujas", "w", encoding="utf-8", newline="\n") as f:
            json.dump({"atnaujinta": day, "aprašai": dict(sorted(known.items()))}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(out_path + ".naujas", out_path)
    missing = [a["tar_kodas"] for a in acts if a["tar_kodas"] not in known]
    log(f"sukurta {made}, talpykloje {len(known)}, be aprašo liko {len(missing)}" + (f": {', '.join(missing[:8])}" if missing else ""))


if __name__ == "__main__":
    main()
