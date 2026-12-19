#!/usr/bin/env python3
"""
Kainos šaknų schema — MB Enerconsult
=====================================
Savaitės apžvalgos svetainės dalies žemėlapis Morning Report žemėlapio stiliumi: Šiaurės Europos
kainų zonų savaitės kainos, vidutiniai srautai jungtimis, gintarinė kainų grandinė
Vokietija → Rytų Danija → SE4 → Lietuva ir penki veiksniai jų vietose.

Rezultatas – vienas <svg> (viewBox 1000 × 1031), tinkamas svetainės fragmento valymui:
id tik „mr-…“, nuorodos url(#mr-…), be <style>, šriftai – kaip kasdieniame žemėlapyje.

Duomenys:
  data/istorija/šiaurė/…              Skandinavijos kainos ir srautai (žr. „šiaurės rinkų istorija.py“)
  data/istorija/jungtys.csv.gz        Lietuvos jungčių kitos paros prekybos grafikai
  data/savaitė/kainos-šaknys.json     savaitės bloko duomenys (žr. „kainos šaknys.py“)
  scripts/ištekliai/šiaurės-kontūrai.json  šalių kontūrai (Natural Earth 1:50m, Mercator, kadras 1,9–29,9° r. ilg., 51,7–66,3° š. pl.)

Naudojimas (bandymui):
  python "scripts/kainos šaknų schema.py" 2026-12-14 [--kalba en] > schema.svg
"""

import html
import importlib.util
import json
import math
import os
import sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
GEO = os.path.join(HERE, "ištekliai", "šiaurės-kontūrai.json")

BG, INK, MUTED, SOFT, GREY = "#0B1B34", "#EAF0F8", "#A9B8CF", "#C5D1E3", "#7C8AA3"
AMBER, UP, DOWN, LTXT = "#F2A93B", "#C8841F", "#4C8FE6", "#3B4A68"
SANS, MONO = "Open Sans, sans-serif", "IBM Plex Mono, monospace"
NB = "\u00a0"
COL = {"kelia": UP, "mažina": DOWN, "neutralu": GREY}

_e = lambda s: html.escape(str(s), quote=True)
_my = lambda lat: math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) * 180 / math.pi


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _num(x, d=0, lang="lt"):
    s = f"{abs(round(x, d)):,.{d}f}"
    if lang != "en":
        s = s.replace(",", " ").replace(".", ",").replace(" ", NB)
    return ("\u2212" if round(x, d) < 0 else "") + s


def _mw(v, lang):
    v = abs(v)
    return f"{_num(v / 1000, 1, lang)}{NB}GW" if v >= 1000 else f"{_num(v, 0, lang)}{NB}MW"


# ─── savaitės duomenys žemėlapiui ───────────────────────────────────────────

ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI", "DK1", "DK2", "DE", "NL", "PL", "EE", "LV", "LT"]
PAIRS = [("NO2", "DE"), ("NO2", "NL"), ("NO2", "GB"), ("NO2", "DK1"), ("SE4", "DE"), ("SE4", "PL"), ("SE4", "DK2"), ("SE3", "DK1"),
         ("DK1", "DE"), ("DK2", "DE"), ("FI", "EE"), ("SE3", "FI"), ("SE1", "FI"), ("SE2", "SE3"), ("SE3", "SE4"), ("NO1", "SE3")]


def week_data(data_dir: str, monday: date) -> dict:
    """Savaitės (pirmadienis–sekmadienis prieš „monday“) zonų kainų vidurkiai, srautai ir LT prekybos grafikai."""
    ks = _load("kainos_šaknys", "kainos šaknys.py")
    kv = _load("kainos_veiksniai", "kainos veiksniai.py")
    D = ks.Data(data_dir)
    start = monday - timedelta(days=7)
    days = [start + timedelta(days=i) for i in range(7)]
    NP = D.P[D.P.date.isin(days)]
    prices = {z: (float(NP[z].mean()) if z in NP and NP[z].notna().sum() >= 24 * 4 else None) for z in ZONES}
    f = D.flows.loc[str(start):str(days[-1])]
    flows = {}
    for a, b in PAIRS:
        ca, cb = f"srautas_{a}_{b}", f"srautas_{b}_{a}"
        if ca in f and cb in f and f[ca].notna().sum() >= 4:
            flows[f"{a}-{b}"] = float(f[ca].mean() - f[cb].mean())
    j = kv._read("jungtys.csv.gz")
    j["date"] = j.index.tz_convert("Europe/Vilnius").date
    J = j[j.date.isin(days)]
    lt = {}
    for k, (a, b) in {"SE4-LT": ("prekyba_SE4_LT", "prekyba_LT_SE4"), "LT-PL": ("prekyba_LT_PL", "prekyba_PL_LT"),
                      "LV-LT": ("prekyba_LV_LT", "prekyba_LT_LV")}.items():
        if a in J and b in J and J[a].notna().sum() >= 24 * 4:
            lt[k] = float((J[a] - J[b]).mean())
    return {"kainos": prices, "srautai": flows, "lt_prekyba": lt}


# ─── SVG ────────────────────────────────────────────────────────────────────

T = {
    "lt": {"NO4": "Norvegija (NO4)", "NO3": "Norvegija (NO3)", "NOs": "Norvegija (NO1, NO2, NO5)", "SEn": "Švedija (SE1, SE2)",
           "SE3": "Švedija (SE3)", "SE4": "Švedija (SE4)", "FI": "Suomija", "EE": "Estija", "LV": "Latvija", "LT": "Lietuva",
           "PL": "Lenkija", "DE": "Vokietija", "NL": "Nyderlandai", "GB": "į D. Britaniją", "nord": "Norvegija, Švedija ir Suomija",
           "de_res": "Vėjas ir saulė", "rez_pN": "Rezervuarai", "nuc": "Branduolinės", "wind_n": "Vėjas", "load_n": "Vartojimas",
           "aria": "Kainų žemėlapis"},
    "en": {"NO4": "Norway (NO4)", "NO3": "Norway (NO3)", "NOs": "Norway (NO1, NO2, NO5)", "SEn": "Sweden (SE1, SE2)",
           "SE3": "Sweden (SE3)", "SE4": "Sweden (SE4)", "FI": "Finland", "EE": "Estonia", "LV": "Latvia", "LT": "Lithuania",
           "PL": "Poland", "DE": "Germany", "NL": "Netherlands", "GB": "to Great Britain", "nord": "Norway, Sweden and Finland",
           "de_res": "Wind and solar", "rez_pN": "Reservoirs", "nuc": "Nuclear", "wind_n": "Wind", "load_n": "Consumption",
           "aria": "Price map"},
}


def svg(wd: dict, block: dict, lang: str = "lt", prefix: str = "mr-ks") -> str:
    """Žemėlapis su užrašais. wd – week_data(), block – kainos-šaknys.json turinys."""
    G = json.load(open(GEO, encoding="utf-8"))
    W, MH, K, LON0, LAT1 = G["W"], G["H"], G["k"], G["LON0"], G["LAT1"]
    t = T["en" if lang == "en" else "lt"]
    num = lambda x, d=0: _num(x, d, lang)
    pr, fl, ltp = wd["kainos"], wd["srautai"], wd["lt_prekyba"]
    rows = {r["raktas"]: r for r in block.get("šaknys") or [] if r.get("rodyti")}
    order = [k for k in ("de_res", "rez_pN", "nuc", "wind_n", "load_n") if k in rows]
    number = {k: i + 1 for i, k in enumerate(order)}

    def P(lat, lon):
        return ((lon - LON0) * K, (_my(LAT1) - _my(lat)) * K)

    out = [f'<rect width="{W}" height="{MH}" fill="{BG}"/>']
    C = G["countries"]
    market = ["Norway", "Sweden", "Finland", "Denmark", "Germany", "Poland", "Latvia", "Estonia", "Netherlands", "Åland"]
    other = "".join(f'<path d="{c["d"]}"/>' for n, c in C.items() if n not in market and n not in ("Lithuania", "United Kingdom"))
    mk = "".join(f'<path d="{C[n]["d"]}"/>' for n in market if n in C)
    out.append(f'<g fill="#FFFFFF" fill-opacity="0.04" stroke="{INK}" stroke-opacity="0.2" stroke-width="0.75" stroke-linejoin="round">{other}</g>')
    out.append(f'<g fill="#FFFFFF" fill-opacity="0.11" stroke="{INK}" stroke-opacity="0.42" stroke-width="0.75" stroke-linejoin="round">{mk}</g>')
    out.append(f'<path d="{C["Lithuania"]["d"]}" fill="{INK}" stroke="{INK}" stroke-width="0.75" stroke-linejoin="round"/>')
    # apytikslės kainų zonų ribos Švedijoje ir Norvegijoje
    out.append(f'<defs><clipPath id="{prefix}-se"><path d="{C["Sweden"]["d"]}"/></clipPath>'
               f'<clipPath id="{prefix}-no"><path d="{C["Norway"]["d"]}"/></clipPath></defs>')
    cuts = {"se": [((61.75, 11.6), (60.55, 17.9)), ((57.05, 11.6), (57.65, 17.3))],
            "no": [((65.1, 11.0), (65.1, 15.0)), ((61.95, 4.6), (62.35, 12.6))]}
    for clip, segs in cuts.items():
        d = "".join(f"M{P(*a)[0]:.1f} {P(*a)[1]:.1f}L{P(*b)[0]:.1f} {P(*b)[1]:.1f}" for a, b in segs)
        out.append(f'<path d="{d}" clip-path="url(#{prefix}-{clip})" fill="none" stroke="{INK}" stroke-opacity="0.5" stroke-width="1.2" '
                   f'stroke-dasharray="2 5" stroke-linecap="round"/>')
    # kainų grandinė: Vokietija → Kontek → Zelandija → Øresund → Skonė → NordBalt → Klaipėda
    chain = "M330 930L364 884L366 826L380 800L414 786L470 752L514 722Q589.2 777.8 682 790"
    out.append(f'<path d="{chain}" fill="none" stroke="{AMBER}" stroke-opacity="0.13" stroke-width="20" stroke-linecap="round" stroke-linejoin="round"/>'
               f'<path d="{chain}" fill="none" stroke="{AMBER}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>')

    labels = []

    def text(x, y, s, size, weight=400, fill=INK, anchor="middle", font=SANS, halo=True, ls=None):
        h = f' stroke="{BG}" stroke-width="4" stroke-linejoin="round" paint-order="stroke"' if halo else ""
        l_ = f' letter-spacing="{ls}"' if ls else ""
        return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-family="{font}" font-size="{size}" '
                f'font-weight="{weight}" fill="{fill}"{l_}{h}>{_e(s)}</text>')

    def link(a, b, key, bend=0.0, label=None, small=False, thin_below=100.0):
        """Jungtis tarp taškų a ir b (žemėlapio taškais); srautas > 0 – iš a į b. Nėra duomenų – nebraižoma."""
        value = (ltp if key in ("SE4-LT", "LT-PL", "LV-LT") else fl).get(key)
        if value is None or math.isnan(value):
            return
        if value < 0:
            a, b, bend = b, a, -bend
        (x1, y1), (x2, y2) = a, b
        L = math.hypot(x2 - x1, y2 - y1)
        nx, ny = (y2 - y1) / L, -(x2 - x1) / L
        cx, cy = (x1 + x2) / 2 + nx * bend * L, (y1 + y2) / 2 + ny * bend * L
        if abs(value) < thin_below:                # beveik nulinis srautas – taškinė linija be rodyklės
            out.append(f'<path d="M{x1:.1f} {y1:.1f}Q{cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{INK}" stroke-opacity="0.75" '
                       f'stroke-width="1.5" stroke-dasharray="1 5" stroke-linecap="round"/>'
                       f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="2.4" fill="{INK}"/><circle cx="{x2:.1f}" cy="{y2:.1f}" r="2.4" fill="{INK}"/>')
            return
        v = abs(value)
        w = 2.4 if v < 500 else (3.2 if v < 1500 else (4.6 if v < 4000 else 6.2))
        hl, hw = 6.5 + w * 2.2, 3.6 + w * 1.35
        tx, ty = x2 - cx, y2 - cy
        tl = math.hypot(tx, ty)
        ux, uy = tx / tl, ty / tl
        bx, by = x2 - ux * hl, y2 - uy * hl
        head = f"{x2:.1f},{y2:.1f} {bx - uy * hw:.1f},{by + ux * hw:.1f} {bx + uy * hw:.1f},{by - ux * hw:.1f}"
        out.append(f'<path d="M{x1:.1f} {y1:.1f}Q{cx:.1f} {cy:.1f} {bx + ux:.1f} {by + uy:.1f}" fill="none" stroke="{INK}" stroke-width="{w}" '
                   f'stroke-linecap="round"/><polygon points="{head}" fill="{INK}"/>'
                   f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="{2.2 + w * 0.55:.1f}" fill="{BG}" stroke="{INK}" stroke-width="2"/>')
        if label:
            labels.append(text(label[0], label[1], _mw(value, lang), 14.5 if small else 16, 700, INK, label[2]))

    link((514, 722), (682, 790), "SE4-LT", bend=-0.13, label=(604, 741, "middle"))                # NordBalt
    link((761, 889), (716, 917), "LT-PL", label=(708, 902, "end"))                                 # LitPol Link
    link((812, 705), (806, 741), "LV-LT", label=(798, 728, "end"))                                 # Latvija–Lietuva
    link((812, 489), (815, 537), "FI-EE", label=(827, 520, "start"))                               # EstLink
    link((463, 760), (534, 857), "SE4-PL", bend=0.08, label=(512, 815, "start"))                   # SwePol Link
    link((402, 811), (323, 894), "SE4-DE", bend=-0.1)                                               # Baltic Cable
    link((414, 785), (374, 792), "SE4-DK2", label=(396, 776, "middle"), small=True)                # Øresund
    link((366, 826), (364, 886), "DK2-DE", label=(376, 862, "start"), small=True)                  # Kontek
    link((252, 828), (250, 868), "DK1-DE", label=(262, 854, "start"), small=True)                  # Jutlandija–Vokietija
    link((222, 631), (291, 668), "NO2-DK1", bend=-0.08, label=(266, 637, "middle"), small=True)    # Skagerrak
    link((359, 661), (307, 677), "SE3-DK1")                                                         # Konti-Skan
    link((192, 638), (249, 886), "NO2-DE", bend=0.03, label=(210, 684, "start"), small=True)       # NordLink
    link((150, 609), (176, 927), "NO2-NL", bend=-0.09, label=(128, 784, "end"), small=True)        # NorNed
    link((126, 546), (16, 604), "NO2-GB", label=(64, 556, "middle"), small=True)                   # North Sea Link
    link((352, 474), (426, 470), "NO1-SE3", label=(390, 459, "middle"), small=True)                # Norvegija–Švedija
    link((758, 40), (834, 40), "SE1-FI", label=(796, 67, "middle"))                                # Švedija–Suomija (šiaurė)
    link((581, 473), (698, 418), "SE3-FI", bend=0.1)                                                # Fenno-Skan
    link((508, 390), (500, 464), "SE2-SE3", label=(490, 426, "end"))                               # pjūvis SE2 → SE3
    link((492, 632), (494, 696), "SE3-SE4", label=(506, 668, "start"))                             # pjūvis SE3 → SE4
    if "NO2-GB" in fl:
        labels.append(text(8, 632, t["GB"], 12.5, 400, MUTED, "start", MONO, halo=False))

    # zonų kainos
    def zone(x, y, name, price, dark=False, unit=False, size=27, halo=False):
        c1, c2 = (LTXT, BG) if dark else (SOFT, INK)
        if price is None:
            return
        p = price if isinstance(price, str) else num(price)
        h = f' stroke="{BG}" stroke-width="4" stroke-linejoin="round" paint-order="stroke"' if halo else ""
        u = f'<tspan font-family="{MONO}" font-size="13.5" font-weight="400" fill="{c1}"> €/MWh</tspan>' if unit else ""
        labels.append(f'<text x="{x}" y="{y}" text-anchor="middle" font-family="{MONO}" font-size="14" letter-spacing="0.3" fill="{c1}"{h}>{_e(name)}</text>'
                      f'<text x="{x}" y="{y + size * 1.06:.1f}" text-anchor="middle" font-family="{SANS}" font-size="{size}" font-weight="700" fill="{c2}"{h}>'
                      f'{_e(p)}{u}</text>')

    def rng(*zs):
        v = sorted(round(pr[z]) for z in zs if pr.get(z) is not None)
        if not v:
            return None
        return num(v[0]) if v[0] == v[-1] else f"{num(v[0])}–{num(v[-1])}"

    zone(410, 42, t["NO4"], pr.get("NO4"), halo=True)
    zone(300, 214, t["NO3"], pr.get("NO3"), halo=True)
    zone(246, 428, t["NOs"], rng("NO1", "NO2", "NO5"))
    zone(566, 186, t["SEn"], rng("SE1", "SE2"))
    zone(486, 536, t["SE3"], pr.get("SE3"))
    zone(432, 720, t["SE4"], pr.get("SE4"))
    zone(882, 296, t["FI"], pr.get("FI"))
    zone(856, 578, t["EE"], pr.get("EE"))
    zone(872, 668, t["LV"], pr.get("LV"))
    zone(790, 798, t["LT"], pr.get("LT"), dark=True, unit=True, size=30)
    zone(630, 926, t["PL"], pr.get("PL"))
    zone(262, 944, t["DE"], pr.get("DE"))
    zone(122, 976, t["NL"], pr.get("NL"))
    zone(262, 738, "DK1", pr.get("DK1"))
    zone(338, 730, "DK2", pr.get("DK2"), halo=True)

    # veiksnių žymos
    def width(s, size, bold):
        return len(s) * size * (0.6 if bold else 0.56)

    def mark(cx, cy, d, s=5.6):
        hgt = s * 0.9
        if d == "kelia":
            pts = [(cx, cy - hgt), (cx + s, cy + hgt * 0.75), (cx - s, cy + hgt * 0.75)]
        elif d == "mažina":
            pts = [(cx, cy + hgt), (cx + s, cy - hgt * 0.75), (cx - s, cy - hgt * 0.75)]
        else:
            return f'<rect x="{cx - s:.1f}" y="{cy - 1.2:.1f}" width="{2 * s:.1f}" height="2.4" fill="{GREY}"/>'
        return '<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) + f'" fill="{COL[d]}"/>'

    pills = []

    def pill(key, x, y, anchor="middle"):
        if key not in rows:
            return
        r = rows[key]
        c = COL.get(r["poveikis"], GREY)
        v = f"{num(r['reikšmė'], r['skaitmenys'])}{NB}{r['vnt']}"
        short = t[key]
        w = 38 + width(short, 15, True) + 8 + width(v, 15, True) + 36
        x0 = x - w / 2 if anchor == "middle" else x
        pills.append(f'<rect x="{x0:.1f}" y="{y - 17}" width="{w:.1f}" height="34" rx="17" fill="{BG}" stroke="{c}" stroke-width="1.8"/>'
                     f'<circle cx="{x0 + 18:.1f}" cy="{y}" r="12" fill="{c}"/>'
                     f'<text x="{x0 + 18:.1f}" y="{y + 5}" text-anchor="middle" font-family="{SANS}" font-size="14" font-weight="700" fill="{BG}">{number[key]}</text>'
                     f'<text x="{x0 + 38:.1f}" y="{y + 5.3}" font-family="{SANS}" font-size="15" font-weight="600" fill="{INK}">{_e(short)}'
                     f'<tspan dx="8" font-weight="700">{_e(v)}</tspan></text>' + mark(x0 + w - 19, y + 0.5, r["poveikis"]))

    pill("de_res", 300, 1004)
    pill("rez_pN", 250, 506)
    pill("nuc", 642, 380)
    if "wind_n" in rows or "load_n" in rows:
        pills.append(text(30, 52, t["nord"], 13, 400, MUTED, "start", MONO, halo=False))
    pill("wind_n", 28, 84, "start")
    pill("load_n", 28, 126, "start")

    # aprašymas ekrano skaitytuvui
    parts = []
    for z in ("LT", "SE4", "DK2", "DE", "PL", "LV"):
        if pr.get(z) is not None:
            parts.append(f"{t[z] if z in t else z} {num(pr[z])}")
    fac = []
    for k in order:
        r = rows[k]
        word = {"kelia": "raises the price", "mažina": "lowers the price", "neutralu": "neutral"}.get(r["poveikis"], r["poveikis"]) \
            if lang == "en" else {"kelia": "kelia kainą", "mažina": "mažina kainą"}.get(r["poveikis"], r["poveikis"])
        fac.append(f"{t[k]} {num(r['reikšmė'], r['skaitmenys'])} {r['vnt']} ({word})")
    aria = f"{t['aria']}, €/MWh: " + ", ".join(parts) + ". " + "; ".join(fac) + "."
    return (f'<svg viewBox="0 0 {W} {MH}" role="img" aria-label="{_e(aria)}">'
            + "".join(out) + "".join(labels) + "".join(pills) + "</svg>")


def main() -> None:
    args = sys.argv[1:]
    lang = args[args.index("--kalba") + 1] if "--kalba" in args else "lt"
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--kalba")]
    monday = date.fromisoformat(pos[0])
    data_dir = os.path.join(ROOT, "data")
    block = json.load(open(os.path.join(data_dir, "savaitė", "kainos-šaknys.json"), encoding="utf-8"))
    sys.stdout.write(svg(week_data(data_dir, monday), block, lang) + "\n")


if __name__ == "__main__":
    main()
