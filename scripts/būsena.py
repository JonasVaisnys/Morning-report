#!/usr/bin/env python3
"""
Rytinė būsenos suvestinė — MB Enerconsult
==========================================
Jono užduotis 2026-12-29: kas rytą gauti atskirą pranešimą, kas ataskaitoje pavyko, kas nesurinkta ir kodėl
(iki tol klaidos likdavo eigos žurnale ir rytinės užduoties sesijoje).

Skriptas nieko nerenka – tik perskaito tai, ką paliko kiti žingsniai, ir surašo vienoje vietoje:
  data/energijos-brifingas.json, data/elektros-rinka.json       kainos ir kainos analizė
  data/neprieinamumai.json                                      elektrinių neprieinamumai Baltijos šalyse
  data/naujienos.json, data/naujienų-šaltiniai.json             naujienos ir kiekvieno šaltinio būsena
  data/šaltiniai/tar.json, surinkimo-būsena.json, aktų-aprašai.json   rytinis surinkimas per Chrome (teisės aktai)
  data/paramos.json, data/šaltiniai/paramos-būsena.json         paramos
  data/modelis/peržiūra.json                                    pirmadieniais – savaitinė kainos modelio peržiūra
  data/pasaulio-rinkos.json, public/data.txt, public/en/data.txt, public/savaitė/data.txt
  data/siuntimo-žurnalas.jsonl                                  Brevo kampanijų rezultatai (brevo.py, be adresų)

Rezultatas: data/būsena.json (dalys, bendra būklė, laiško tema, tekstas ir HTML) ir data/būsena.txt.
El. pašto adresų čia nėra. Siuntimas – atskirai (brevo.py būsena), jei Jonas jį įjungė.

Naudojimas:
  python scripts/būsena.py 2026-12-30 [--data data] [--public public]
"""

import html
import json
import os
import re
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
VLN = ZoneInfo("Europe/Vilnius")
OK, WARN, BAD = "gerai", "įspėjimas", "klaida"
DOW = ["pirmadienis", "antradienis", "trečiadienis", "ketvirtadienis", "penktadienis", "šeštadienis", "sekmadienis"]


def load(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            t = f.read().strip()
        return json.loads(t) if t else None
    except (OSError, ValueError):
        return None


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def vln_date(iso: str | None) -> str:
    """ISO laikas (UTC ar su zona) → data Vilniaus laiku; neatpažinus – tuščia."""
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return (t.astimezone(VLN) if t.tzinfo else t).date().isoformat()
    except (ValueError, TypeError):
        return ""


def vln_time(iso: str | None) -> str:
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return (t.astimezone(VLN) if t.tzinfo else t).strftime("%H:%M")
    except (ValueError, TypeError):
        return ""


def short(text, n: int = 160) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def act_hidden(a: dict, rules: dict) -> bool:
    """Ar aktas ataskaitose nerodomas (ta pati taisyklė kaip ataskaita.act_hidden): sritis, pavadinimo žodžiai, institucija."""
    t = str(a.get("pavadinimas") or "").lower()
    inst = str(a.get("priemusi_inst") or "").lower()
    return ((a.get("sritis") or "") in (rules.get("nerodyti_sričių") or [])
            or any(k in t for k in rules.get("nerodyti_pavadinime") or [])
            or any(k in inst for k in rules.get("nerodyti_institucijų") or []))


def build(day: str, data: str, public: str) -> dict:
    parts: list[dict] = []

    def add(name: str, state: str, text: str) -> None:
        parts.append({"dalis": name, "būklė": state, "tekstas": text})

    src = os.path.join(data, "šaltiniai")

    # ── kainos ir kainos analizė
    eb = load(os.path.join(data, "energijos-brifingas.json")) or {}
    if eb.get("data") == day and (eb.get("zonos") or {}):
        add("Kainos", OK, "kitos paros kainos gautos")
    else:
        add("Kainos", BAD, f"šios dienos kainų nėra (faile – {eb.get('data') or 'nieko'}); priežastis – eigos žurnale, žingsnis „Elektros kainos“")
    sit = load(os.path.join(data, "elektros-rinka.json")) or {}
    if sit.get("data") == day and "kaina" in sit:
        c = sit.get("indėliai") or {}
        kl = sit.get("kainos_kilmė") or {}
        extra = f"; kaina sutapo su kaimynių {kl.get('sutampa_val')} iš {kl.get('paros_val')} val." if kl else ""
        k = float(c.get("kita") or 0)
        lt = lambda v: f"{float(v):.1f}".replace(".", ",")
        add("Kainos analizė", OK if abs(k) < 20 else WARN,
            f"kaina {lt(sit['kaina'].get('lt') or 0)} €/MWh, nepaaiškinta dalis {'+' if k > 0 else '−' if k < 0 else ''}{lt(abs(k))} €/MWh{extra}")
    else:
        log = read(os.path.join(data, "elektros-rinka-debug.log"))
        add("Kainos analizė", BAD, "modelis kainos nepaaiškino – ataskaitoje tik kainos" + (f"; paskutinė žurnalo eilutė: {short(log.splitlines()[-1], 140)}" if log else ""))

    # ── elektrinių neprieinamumai (ENTSO-E; nepavykus ataskaitoje eilutės nėra)
    ou = load(os.path.join(data, "neprieinamumai.json")) or {}
    if ou.get("data") == day and isinstance(ou.get("iš_viso"), dict) and not ou.get("klaida"):
        c, tp = ou.get("šalys") or {}, ou.get("tipai") or {}
        mw = lambda x, k="mw": round(float((x or {}).get(k) or 0))
        kinds = ", ".join(f"{n} {mw(tp[k])}" for k, n in (("kitos", "elektrinės"), ("kaupikliai", "kaupikliai"), ("vėjas", "vėjas"), ("saulė", "saulė")) if tp.get(k))
        iv = ou["iš_viso"].get("intervalas") or []
        usual = f", įprasta {iv[0]}–{iv[1]}" if len(iv) == 2 else ""
        add("Elektrinių neprieinamumai", OK, f"Baltijos šalyse {mw(ou['iš_viso'])} MW{usual} (Lietuva {mw(c.get('LT'))}, Latvija {mw(c.get('LV'))}, Estija {mw(c.get('EE'))})"
            + (f": {kinds}; neplanuota {mw(ou['iš_viso'], 'neplanuota')}" if kinds else "")
            + (f"; su pavadinimu – {len(ou['agregatai'])}" if ou.get("agregatai") else ""))
        if ou.get("agregatai_tikrintini") or ou.get("agregatai_klaida"):
            add("Agregatų pavadinimai", WARN, f"patikrinti įrašą: {', '.join(ou['agregatai_tikrintini'])} – neprieinamumas kitas arba įrašas nebegalioja, todėl pavadinimas nerodomas"
                if ou.get("agregatai_tikrintini") else f"patvirtintų sąrašo perskaityti nepavyko ({ou['agregatai_klaida']}), blokas rodomas be pavadinimų")
    else:
        why = short(ou.get("klaida"), 140) if ou.get("data") == day and ou.get("klaida") else f"šios dienos duomenų nėra (faile – {ou.get('data') or 'nieko'})"
        add("Elektrinių neprieinamumai", WARN, f"nesurinkta, todėl ataskaitoje eilutės nėra: {why}")

    # ── naujienos
    nw = load(os.path.join(data, "naujienos.json")) or {}
    ns = load(os.path.join(data, "naujienų-šaltiniai.json")) or {}
    srcs = ns.get("šaltiniai") if ns.get("data") == day and isinstance(ns.get("šaltiniai"), list) else []
    failed = [f"{x.get('šaltinis')} ({short(x.get('klaida'), 60)})" for x in srcs if x.get("klaida")]
    picked = [f"{x.get('šaltinis')} {x.get('atrinkta')}" for x in srcs if x.get("atrinkta")]
    inst = [f"{x.get('šaltinis')} {x.get('šviežių')}" for x in srcs if "šviežių" in x]      # institucijų svetainės: nauji pranešimai
    if nw.get("data") == day and nw.get("naujienos"):
        t = f"atrinkta {len(nw['naujienos'])} iš {nw.get('kandidatų', '?')} kandidatų" + (f" ({', '.join(picked)})" if picked else "")
        if inst:
            t += f"; institucijų naujų pranešimų: {', '.join(inst)}"
        if failed:
            t += f"; neatsakė: {', '.join(failed)}"
        add("Naujienos", WARN if failed else OK, t)
    elif nw.get("data") == day:
        why = f"atranka nepavyko ({nw.get('klaida')})" if nw.get("klaida") else f"tinkamų naujienų nerasta tarp {nw.get('kandidatų', 0)} kandidatų"
        add("Naujienos", BAD if nw.get("klaida") else WARN, why + (f"; neatsakė: {', '.join(failed)}" if failed else ""))
    else:
        add("Naujienos", BAD, f"šios dienos naujienų failo nėra (faile – {nw.get('data') or 'nieko'}); priežastis – eigos žurnale, žingsnis „Naujienos“")

    # ── rytinis surinkimas per Chrome: teisės aktai ir paramos
    tar = load(os.path.join(src, "tar.json")) or {}
    sb = load(os.path.join(src, "surinkimo-būsena.json")) or {}
    sb = sb if sb.get("data") == day else {}
    rules = load(os.path.join(HERE, "ištekliai", "teisės-aktų-atranka.json")) or {}
    acts = [a for a in tar.get("aktai") or [] if isinstance(a, dict)]
    shown = [a for a in acts if not act_hidden(a, rules)]
    tar_today = tar.get("iki") == day and vln_date(tar.get("surinkta")) == day
    st = sb.get("teisės_aktai") if isinstance(sb.get("teisės_aktai"), dict) else {}
    if tar_today:
        about = (load(os.path.join(src, "aktų-aprašai.json")) or {}).get("aprašai") or {}
        no_about = [a.get("tar_kodas") for a in shown if not (about.get(a.get("tar_kodas") or "") or {}).get("apie")]
        t = (f"surinkta {vln_time(tar.get('surinkta'))} iš {tar.get('šaltinis') or '?'}: per 7 d. paskelbta aktų – {tar.get('viso', '?')}, energetikos – {len(acts)}, "
             f"rodomų (be šilumos ūkio, dujų ir branduolinės saugos) – {len(shown)}")
        if no_about:
            t += f"; be eilutės „apie ką“ – {len(no_about)}"
        add("Teisės aktai", WARN if no_about else OK, t)
    else:
        why = short(st.get("priežastis"), 200) if st.get("priežastis") else ""
        if not why:
            why = ("rytinė užduotis šiandien nieko neįkėlė – kompiuteris ar Chrome nepasiekiamas arba užduotis nepasileido; tiksli priežastis – jos sesijoje"
                   if not sb else "rytinė užduotis teisės aktų neįkėlė, priežasties nenurodė")
        add("Teisės aktai", BAD, f"šiandien nesurinkta (paskutinis surinkimas – {vln_date(tar.get('surinkta')) or 'nežinoma'}): {why}")
    pa = load(os.path.join(data, "paramos.json")) or {}
    sp = sb.get("paramos") if isinstance(sb.get("paramos"), dict) else {}
    if pa.get("data") == day:
        bad_src = [str(x) for x in (sp.get("nepavykę_šaltiniai") or [])]
        t = f"surinkta, patikrinta šaltinių: {len(pa.get('šaltiniai_patikrinti') or [])}, kvietimų su pokyčiais ar svarbių: {len(pa.get('kvietimai') or [])}"
        if bad_src:
            t += f"; nepavyko: {', '.join(bad_src)}" + (f" ({short(sp.get('priežastis'), 120)})" if sp.get("priežastis") else "")
        add("Paramos", WARN if bad_src else OK, t)
    else:
        why = short(sp.get("priežastis"), 200) if sp.get("priežastis") else ("rytinė užduotis šiandien nieko neįkėlė" if not sb else "rytinė užduotis paramų neįkėlė")
        add("Paramos", BAD, f"šiandien nesurinkta (faile – {pa.get('data') or 'nieko'}): {why}")

    # ── pasaulio rinkos
    pr = load(os.path.join(data, "pasaulio-rinkos.json")) or {}
    if pr.get("data") == day and isinstance(pr.get("rodikliai"), dict):
        add("Pasaulio rinkos", OK if pr.get("analizė_md") else WARN, "rodikliai gauti" + ("" if pr.get("analizė_md") else ", bet komentaro nėra"))
    else:
        add("Pasaulio rinkos", BAD, f"šios dienos duomenų nėra ({short(pr.get('klaida') or 'failas ne šios dienos', 100)})")

    # ── ataskaita, angliška versija, savaitės apžvalga
    made = read(os.path.join(public, "data.txt")) == day
    add("Ataskaita svetainei ir laiškui", OK if made else BAD, "pagaminta" if made else "nepagaminta – žr. eigos žurnalą, žingsnis „Ataskaita svetainei ir laiškui“")
    en = read(os.path.join(public, "en", "data.txt")) == day
    en_news = sum(1 for n in nw.get("naujienos") or [] if n.get("pavadinimas_en")) if nw.get("data") == day else 0
    if en:
        miss = len(nw.get("naujienos") or []) - en_news if nw.get("data") == day else 0
        add("Angliška versija", WARN if miss else OK, "pagaminta" + (f", bet {miss} naujienos neišverstos" if miss else ""))
    else:
        add("Angliška versija", BAD, "nepagaminta")
    try:
        monday = date.fromisoformat(day).weekday() == 0
    except ValueError:
        monday = False
    if monday:
        wk = read(os.path.join(public, "savaitė", "data.txt")) == day
        add("Savaitės apžvalga", OK if wk else BAD, "pagaminta" if wk else "nepagaminta – žr. eigos žurnalą, žingsnis „Savaitės apžvalga“")
        rv = load(os.path.join(data, "modelis", "peržiūra.json")) or {}
        if rv.get("data") == day and rv.get("tekstas"):
            add("Kainos modelio peržiūra", WARN if rv.get("sprendimas") == "neatlikta" else OK, short(rv["tekstas"], 600))
        else:
            add("Kainos modelio peržiūra", WARN, "šį pirmadienį neatlikta, modelis nekeistas; priežastis – eigos žurnale, žingsnis „Savaitinė modelio peržiūra“")

    # ── siuntimas per Brevo (brevo.py rašo po vieną eilutę kampanijai)
    sent = []
    for line in read(os.path.join(data, "siuntimo-žurnalas.jsonl")).splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("data") == day:
            sent.append(x)
    if sent:
        bits, state = [], OK
        for x in sent:
            r = x.get("rezultatas") or {}
            what = ("savaitės apžvalga" if x.get("savaitė") else "dienos laiškas") + (" EN" if x.get("kalba") == "en" else "")
            g = "a" if x.get("savaitė") else "as"            # giminė: apžvalga suplanuota, laiškas suplanuotas
            if r.get("klaida"):
                bits.append(f"{what} neišsiųst{g} ({short(r['klaida'], 120)})"); state = BAD
            elif r.get("praleista"):
                bits.append(f"{what} nesiųst{g} ({short(r['praleista'], 80)})")
            elif r.get("suplanuota"):
                bits.append(f"{what} suplanuot{g} {vln_time(r['suplanuota'])}")
            elif r.get("siųsta_iškart") in (200, 204):
                bits.append(f"{what} išsiųst{g} iš karto {x.get('laikas') or ''}".strip())
            elif r.get("jau_yra"):
                bits.append(f"{what} jau buvo sukurt{g} (Brevo būsena „{r.get('būsena')}“)")
            else:
                bits.append(f"{what}: rezultatas neaiškus"); state = WARN if state == OK else state
        add("Laiškai prenumeratoriams", state, "; ".join(bits))
    elif made:
        add("Laiškai prenumeratoriams", WARN, "siuntimo įrašo dar nėra (suvestinė parengta prieš siuntimą arba ne šios dienos paleidimas)")

    worst = BAD if any(p["būklė"] == BAD for p in parts) else WARN if any(p["būklė"] == WARN for p in parts) else OK
    bad = [p["dalis"].lower() for p in parts if p["būklė"] == BAD]
    warn = [p["dalis"].lower() for p in parts if p["būklė"] == WARN]
    try:
        d = date.fromisoformat(day)
        label = f"{day}, {DOW[d.weekday()]}"
    except ValueError:
        label = day
    if worst == OK:
        head = "Viskas pavyko."
        subject = f"Morning Report būsena {day[5:]}: viskas pavyko"
    elif worst == WARN:
        head = "Ataskaita pagaminta, yra pastabų: " + ", ".join(warn) + "."
        subject = f"Morning Report būsena {day[5:]}: yra pastabų ({len(warn)})"
    else:
        head = "Nepavyko: " + ", ".join(bad) + "." + (f" Pastabos: {', '.join(warn)}." if warn else "")
        subject = f"Morning Report būsena {day[5:]}: nepavyko – {', '.join(bad)}"
    mark = {OK: "✓", WARN: "!", BAD: "✗"}
    lines = [f"Morning Report būsena – {label}", head, ""] + [f"{mark[p['būklė']]} {p['dalis']}: {p['tekstas']}" for p in parts]
    color = {OK: "#2E7D32", WARN: "#B26A00", BAD: "#C62828"}
    rows = "".join(
        f'<tr><td style="padding:6px 10px 6px 0; vertical-align:top; white-space:nowrap; color:{color[p["būklė"]]}; font-weight:bold;">{mark[p["būklė"]]} {html.escape(p["dalis"])}</td>'
        f'<td style="padding:6px 0; vertical-align:top;">{html.escape(p["tekstas"])}</td></tr>' for p in parts)
    body = (f'<div style="font-family:Arial,Helvetica,sans-serif; font-size:14px; line-height:20px; color:#1A1A1A; max-width:640px;">'
            f'<p style="margin:0 0 4px; font-size:12px; color:#666;">Morning Report būsena · {html.escape(label)}</p>'
            f'<p style="margin:0 0 12px; font-size:16px; font-weight:bold; color:{color[worst]};">{html.escape(head)}</p>'
            f'<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse; font-size:14px; line-height:20px;">{rows}</table>'
            f'<p style="margin:14px 0 0; font-size:12px; color:#666;">Šis laiškas siunčiamas tik Jonui. Išsami eiga – GitHub eigos žurnale.</p></div>')
    return {"data": day, "sugeneruota": datetime.now(VLN).isoformat(timespec="seconds"), "bendra": worst, "santrauka": head,
            "tema": subject, "dalys": parts, "tekstas": "\n".join(lines), "html": body}


def main() -> None:
    args = sys.argv[1:]
    root = os.path.join(HERE, "..")
    data = args[args.index("--data") + 1] if "--data" in args else os.path.join(root, "data")
    public = args[args.index("--public") + 1] if "--public" in args else os.path.join(root, "public")
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--data", "--public"))]
    day = pos[0] if pos else datetime.now(VLN).date().isoformat()
    res = build(day, data, public)
    with open(os.path.join(data, "būsena.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(data, "būsena.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(res["tekstas"] + "\n")
    print(res["tekstas"])


if __name__ == "__main__":
    main()
