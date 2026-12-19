"""Kainos šaknų schema Design drobei: žemėlapio pagrindas (SVG paveikslas be teksto) ir artboard'as
Main.dc.html, kuriame visi užrašai, žymos, juostos ir lentelė – atskiri redaguojami elementai.

Naudojimas:  python3 "kainos-šaknų-dc.py" <žemėlapio url arba kelias> [duomenys.json] [kontūrai.json] [išvesties aplankas]
Išvestis:    <aplankas>/žemėlapis.svg, <aplankas>/project/Main.dc.html, <aplankas>/project/canvas.json,
             <aplankas>/peržiūra.html (vietinė peržiūra be drobės aplinkos)."""
import html
import json
import math
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
MAP_URL = sys.argv[1] if len(sys.argv) > 1 else "žemėlapis.svg"
DATA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "schema-duomenys.json")
GEO = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "geo", "kontūrai.json")
OUT = sys.argv[4] if len(sys.argv) > 4 else os.path.join(ROOT, "dc")
os.makedirs(os.path.join(OUT, "project"), exist_ok=True)
G = json.load(open(GEO, encoding="utf-8"))
S = json.load(open(DATA, encoding="utf-8"))
W, MH, K, LON0, LAT1 = G["W"], G["H"], G["k"], G["LON0"], G["LAT1"]

BG, INK, MUTED, SOFT, GREY = "#0B1B34", "#EAF0F8", "#A9B8CF", "#C5D1E3", "#7C8AA3"
AMBER, UP, DOWN, LTXT = "#F2A93B", "#C8841F", "#4C8FE6", "#3B4A68"
SANS = "'Open Sans', 'Segoe UI', Arial, sans-serif"
HEADF = "Barlow, 'Open Sans', Arial, sans-serif"
MONO = "'IBM Plex Mono', Consolas, 'Courier New', monospace"
HALO = f"0 0 2px {BG}, 0 0 2px {BG}, 0 0 3px {BG}, 0 0 4px {BG}"
NB = "\u00a0"
MAP_Y, PAD = 124, 36

e = lambda s: html.escape(str(s), quote=True)
my = lambda lat: math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) * 180 / math.pi


def num(x, d=0):
    s = f"{abs(round(x, d)):,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", NB)
    return ("\u2212" if round(x, d) < 0 else "") + s


def mw(v):
    v = abs(v)
    return f"{num(v / 1000, 1)}{NB}GW" if v >= 1000 else f"{num(v)}{NB}MW"


try:
    from PIL import ImageFont
    _OS = ImageFont.truetype("/usr/share/fonts/truetype/google-fonts/ofl/opensans/OpenSans[wdth,wght].ttf", 100)
except Exception:
    _OS = None
_cache = {}


def tw(s, size, weight=400, mono=False):
    """Teksto plotis px (Open Sans matuojamas, mono – 0,6 em ženklui)."""
    if mono:
        return len(s) * 0.6 * size
    if _OS is None:
        return len(s) * size * (0.6 if weight >= 600 else 0.56)
    if (s, weight) not in _cache:
        _OS.set_variation_by_axes([weight, 100])
        _cache[(s, weight)] = _OS.getlength(s)
    return _cache[(s, weight)] * size / 100


# šriftų bazinės linijos padėtis eilutėje (line-height = 1,25 em): kiek px nuo eilutės viršaus
BASE = {"sans": 1.013, "mono": 1.0, "head": 1.025}

COL = {"kelia": UP, "mažina": DOWN, "neutralu": GREY}
pr, fl, ltp, blk = S["kainos"], S["srautai"], S["lt_prekyba"], S["blokas"]
rows = {r["raktas"]: r for r in blk["šaknys"] if r.get("rodyti")}
ORDER = [k for k in ("de_res", "rez_pN", "nuc", "wind_n", "load_n") if k in rows]
NUMBER = {k: i + 1 for i, k in enumerate(ORDER)}


def fval(r, key="reikšmė"):
    return f"{num(r[key], r['skaitmenys'])}{NB}{r['vnt']}"


def tri_svg(d, size=12):
    """Krypties ženklas kaip mažas inline SVG (▲ kelia, ▼ mažina, – neutralu)."""
    c = COL[d]
    if d == "kelia":
        shape = f'<path d="M6 1.5L11 10.5H1Z" fill="{c}"/>'
    elif d == "mažina":
        shape = f'<path d="M6 10.5L11 1.5H1Z" fill="{c}"/>'
    else:
        shape = f'<path d="M1 6H11" stroke="{c}" stroke-width="2.4"/>'
    return (f'<svg aria-hidden="true" width="{size}" height="{size}" viewBox="0 0 12 12" '
            f'style="flex: none; width: {size}px; height: {size}px">{shape}</svg>')


# ═════════════════════════════════════════════════════════════════════════════
# 1. žemėlapio pagrindas – SVG paveikslas be teksto
# ═════════════════════════════════════════════════════════════════════════════
def P(lat, lon):
    return ((lon - LON0) * K, (my(LAT1) - my(lat)) * K)


C = G["countries"]
MARKET = ["Norway", "Sweden", "Finland", "Denmark", "Germany", "Poland", "Latvia", "Estonia", "Netherlands", "Åland"]
base = [f'<rect width="{W}" height="{MH}" fill="{BG}"/>']
other = "".join(f'<path d="{c["d"]}"/>' for n, c in C.items() if n not in MARKET and n not in ("Lithuania", "United Kingdom"))
market = "".join(f'<path d="{C[n]["d"]}"/>' for n in MARKET if n in C)
base.append(f'<g fill="#FFFFFF" fill-opacity="0.04" stroke="{INK}" stroke-opacity="0.20" stroke-width="0.75" stroke-linejoin="round">{other}</g>')
base.append(f'<g fill="#FFFFFF" fill-opacity="0.11" stroke="{INK}" stroke-opacity="0.42" stroke-width="0.75" stroke-linejoin="round">{market}</g>')
base.append(f'<path d="{C["Lithuania"]["d"]}" fill="{INK}" stroke="{INK}" stroke-width="0.75" stroke-linejoin="round"/>')
base.append(f'<defs><clipPath id="ks-se"><path d="{C["Sweden"]["d"]}"/></clipPath><clipPath id="ks-no"><path d="{C["Norway"]["d"]}"/></clipPath></defs>')
CUTS = {"ks-se": [((61.75, 11.6), (60.55, 17.9)), ((57.05, 11.6), (57.65, 17.3))],
        "ks-no": [((65.1, 11.0), (65.1, 15.0)), ((61.95, 4.6), (62.35, 12.6))]}
for clip, segs in CUTS.items():
    d = "".join(f"M{P(*a)[0]:.1f} {P(*a)[1]:.1f}L{P(*b)[0]:.1f} {P(*b)[1]:.1f}" for a, b in segs)
    base.append(f'<path d="{d}" clip-path="url(#{clip})" fill="none" stroke="{INK}" stroke-opacity="0.5" stroke-width="1.2" stroke-dasharray="2 5" stroke-linecap="round"/>')

CHAIN = "M330 930L364 884L366 826L380 800L414 786L470 752L514 722Q589.2 777.8 682 790"
base.append(f'<path d="{CHAIN}" fill="none" stroke="{AMBER}" stroke-opacity="0.13" stroke-width="20" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{CHAIN}" fill="none" stroke="{AMBER}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>')

labels = []      # (x, y_bazinė, tekstas, dydis, inkaras) – srautų užrašai žemėlapio koordinatėmis


def width_for(v):
    v = abs(v)
    return 2.4 if v < 500 else (3.2 if v < 1500 else (4.6 if v < 4000 else 6.2))


def link(a, b, value, bend=0.0, label=None, small=False, thin_below=100):
    if value < 0:
        a, b, bend = b, a, -bend
    (x1, y1), (x2, y2) = a, b
    L = math.hypot(x2 - x1, y2 - y1)
    nx, ny = (y2 - y1) / L, -(x2 - x1) / L
    cx, cy = (x1 + x2) / 2 + nx * bend * L, (y1 + y2) / 2 + ny * bend * L
    if abs(value) < thin_below:
        base.append(f'<path d="M{x1:.1f} {y1:.1f}Q{cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{INK}" stroke-opacity="0.75" '
                    f'stroke-width="1.5" stroke-dasharray="1 5" stroke-linecap="round"/>'
                    f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="2.4" fill="{INK}"/><circle cx="{x2:.1f}" cy="{y2:.1f}" r="2.4" fill="{INK}"/>')
        return
    w = width_for(value)
    hl, hw = 6.5 + w * 2.2, 3.6 + w * 1.35
    tx, ty = x2 - cx, y2 - cy
    tl = math.hypot(tx, ty)
    ux, uy = tx / tl, ty / tl
    bx, by = x2 - ux * hl, y2 - uy * hl
    head = f"{x2:.1f},{y2:.1f} {bx - uy * hw:.1f},{by + ux * hw:.1f} {bx + uy * hw:.1f},{by - ux * hw:.1f}"
    base.append(f'<path d="M{x1:.1f} {y1:.1f}Q{cx:.1f} {cy:.1f} {bx + ux:.1f} {by + uy:.1f}" fill="none" stroke="{INK}" stroke-width="{w}" stroke-linecap="round"/>'
                f'<polygon points="{head}" fill="{INK}"/>'
                f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="{2.2 + w * 0.55:.1f}" fill="{BG}" stroke="{INK}" stroke-width="2"/>')
    if label:
        labels.append((label[0], label[1], mw(value), 14.5 if small else 16, label[2]))


link((514, 722), (682, 790), ltp["SE4→LT"], bend=-0.13, label=(604, 741, "middle"))                 # NordBalt
link((761, 889), (716, 917), ltp["LT→PL"], label=(708, 902, "end"))                                 # LitPol Link
link((812, 705), (806, 741), ltp["LV→LT"], label=(798, 728, "end"))                                 # Latvija–Lietuva
link((812, 489), (815, 537), fl["FI-EE"], label=(827, 520, "start"))                                # EstLink
link((463, 760), (534, 857), fl["SE4-PL"], bend=0.08, label=(512, 815, "start"))                    # SwePol Link
link((402, 811), (323, 894), fl["SE4-DE"], bend=-0.1)                                                # Baltic Cable
link((414, 785), (374, 792), fl["SE4-DK2"], label=(396, 776, "middle"), small=True)                 # Øresund
link((366, 826), (364, 886), fl["DK2-DE"], label=(376, 862, "start"), small=True)                   # Kontek
link((252, 828), (250, 868), fl["DK1-DE"], label=(262, 854, "start"), small=True)                   # Jutlandija–Vokietija
link((222, 631), (291, 668), fl["NO2-DK1"], bend=-0.08, label=(266, 637, "middle"), small=True)     # Skagerrak
link((359, 661), (307, 677), fl["SE3-DK1"])                                                          # Konti-Skan
link((192, 638), (249, 886), fl["NO2-DE"], bend=0.03, label=(210, 684, "start"), small=True)        # NordLink
link((150, 609), (176, 927), fl["NO2-NL"], bend=-0.09, label=(128, 784, "end"), small=True)         # NorNed
link((126, 546), (16, 604), fl["NO2-GB"], label=(64, 556, "middle"), small=True)                    # North Sea Link
link((352, 474), (426, 470), fl["NO1-SE3"], label=(390, 459, "middle"), small=True)                 # Norvegija–Švedija
link((758, 40), (834, 40), fl["SE1-FI"], label=(796, 67, "middle"))                                 # Švedija–Suomija (šiaurė)
link((581, 473), (698, 418), fl["SE3-FI"], bend=0.1)                                                 # Fenno-Skan
link((508, 390), (500, 464), fl["SE2-SE3"], label=(490, 426, "end"))                                # Švedija SE2 → SE3
link((492, 632), (494, 696), fl["SE3-SE4"], label=(506, 668, "start"))                              # Švedija SE3 → SE4

svg_base = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{MH}" viewBox="0 0 {W} {MH}">'
            + "".join(base) + "</svg>")
open(os.path.join(OUT, "žemėlapis.svg"), "w", encoding="utf-8").write(svg_base)

# ═════════════════════════════════════════════════════════════════════════════
# 2. artboard'o elementai (lapo koordinatėmis)
# ═════════════════════════════════════════════════════════════════════════════
el = []          # žemėlapio užrašai ir žymos (eilės tvarka = piešimo tvarka)


def placed_text(x, y, s, size, weight, color, anchor="start", kind="sans", extra="", pad=6):
    """Viena teksto eilutė, padėta taip, kad jos bazinė linija būtų y (lapo koordinatės)."""
    mono = kind == "mono"
    w = math.ceil(tw(s, size, weight, mono) + pad)
    left = x if anchor == "start" else (x - w if anchor == "end" else x - w / 2)
    top = y - BASE[kind] * size
    fam = {"sans": SANS, "mono": MONO, "head": HEADF}[kind]
    align = {"start": "left", "end": "right", "middle": "center"}[anchor]
    return (f'<div style="position: absolute; left: {left:.0f}px; top: {top:.0f}px; width: {w}px; text-align: {align}; '
            f'font-family: {fam}; font-size: {size}px; font-weight: {weight}; line-height: 1.25; color: {color}; white-space: nowrap{extra}">{e(s)}</div>')


# zonų kainos
def zone(x, y, name, price, dark=False, unit=False, size=27, halo=False):
    c1, c2 = (LTXT, BG) if dark else (SOFT, INK)
    ptxt = price if isinstance(price, str) else num(price)
    wn = tw(name, 14, mono=True) + 0.3 * len(name)
    wp = tw(ptxt, size, 700) + (tw(" €/MWh", 13.5, mono=True) if unit else 0)
    w = math.ceil(max(wn, wp) + 10)
    top = y + MAP_Y - 14.25                                     # pavadinimo bazinė linija – y
    sh = f"; text-shadow: {HALO}" if halo else ""
    unit_html = (f'<span style="font-family: {MONO}; font-size: 13.5px; font-weight: 400; color: {c1}">{NB}€/MWh</span>' if unit else "")
    el.append(f'<div style="position: absolute; left: {x - w / 2:.0f}px; top: {top:.0f}px; width: {w}px; text-align: center; white-space: nowrap{sh}">'
              f'<span style="display: block; font-family: {MONO}; font-size: 14px; line-height: 18px; letter-spacing: 0.3px; color: {c1}">{e(name)}</span>'
              f'<span style="display: block; font-family: {SANS}; font-size: {size}px; line-height: {size + 5}px; font-weight: 700; color: {c2}">{e(ptxt)}{unit_html}</span></div>')


def rng(*zs):
    v = sorted(round(pr[z]) for z in zs)
    return num(v[0]) if v[0] == v[-1] else f"{num(v[0])}–{num(v[-1])}"


zone(410, 42, "Norvegija (NO4)", pr["NO4"], halo=True)
zone(300, 214, "Norvegija (NO3)", pr["NO3"], halo=True)
zone(246, 428, "Norvegija (NO1, NO2, NO5)", rng("NO1", "NO2", "NO5"))
zone(566, 186, "Švedija (SE1, SE2)", rng("SE1", "SE2"))
zone(486, 536, "Švedija (SE3)", pr["SE3"])
zone(432, 720, "Švedija (SE4)", pr["SE4"])
zone(882, 296, "Suomija", pr["FI"])
zone(856, 578, "Estija", pr["EE"])
zone(872, 668, "Latvija", pr["LV"])
zone(790, 798, "Lietuva", pr["LT"], dark=True, unit=True, size=30)
zone(630, 926, "Lenkija", pr["PL"])
zone(262, 944, "Vokietija", pr["DE"])
zone(122, 976, "Nyderlandai", pr["NL"])
zone(262, 738, "DK1", pr["DK1"])
zone(338, 730, "DK2", pr["DK2"], halo=True)

# srautų užrašai
for x, y, s, size, anc in labels:
    el.append(placed_text(x, y + MAP_Y, s, size, 700, INK, anc, extra=f"; text-shadow: {HALO}"))
el.append(placed_text(8, 632 + MAP_Y, "į D. Britaniją", 12.5, 400, MUTED, kind="mono"))


# veiksnių žymos
def pill(key, x, y, short, anchor="middle"):
    if key not in rows:
        return
    r = rows[key]
    c, v = COL[r["poveikis"]], fval(r)
    w = math.ceil(5 + 24 + 8 + tw(short, 15, 600) + 6 + tw(v, 15, 700) + 8 + 12 + 12)
    x0 = x - w / 2 if anchor == "middle" else (x if anchor == "start" else x - w)
    el.append(f'<div style="position: absolute; left: {x0:.0f}px; top: {y + MAP_Y - 17:.0f}px; width: {w}px; height: 34px; box-sizing: border-box; '
              f'display: flex; align-items: center; gap: 8px; padding: 0 11px 0 4px; background: {BG}; border: 1.8px solid {c}; border-radius: 17px; '
              f'font-family: {SANS}; font-size: 15px; font-weight: 600; color: {INK}; white-space: nowrap">'
              f'<span style="flex: none; width: 24px; height: 24px; border-radius: 12px; background: {c}; color: {BG}; font-size: 14px; font-weight: 700; '
              f'line-height: 24px; text-align: center">{NUMBER[key]}</span>'
              f'<span style="flex: 1 1 auto">{e(short)} <b style="font-weight: 700">{e(v)}</b></span>{tri_svg(r["poveikis"])}</div>')


pill("de_res", 300, 1004, "Vėjas ir saulė")
pill("rez_pN", 250, 506, "Rezervuarai")
pill("nuc", 642, 380, "Branduolinės")
el.append(placed_text(30, 52 + MAP_Y, "Norvegija, Švedija ir Suomija", 13, 400, MUTED, kind="mono"))
pill("wind_n", 28, 84, "Vėjas", anchor="start")
pill("load_n", 28, 126, "Vartojimas", anchor="start")

# ── antraštė ─────────────────────────────────────────────────────────────────
MON = ["sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio", "liepos", "rugpjūčio", "rugsėjo", "spalio", "lapkričio", "gruodžio"]
a_, b_ = blk["savaitė"]["nuo"].split("-"), blk["savaitė"]["iki"].split("-")
period = (f"{a_[0]} m. {MON[int(a_[1]) - 1]} {int(a_[2])}–{int(b_[2])} d." if a_[1] == b_[1]
          else f"{a_[0]} m. {MON[int(a_[1]) - 1]} {int(a_[2])} – {MON[int(b_[1]) - 1]} {int(b_[2])} d.")
title = blk["pavadinimas_lt"]
head = (f'<div aria-hidden="true" style="position: absolute; left: {PAD}px; top: 32px; width: 48px; height: 4px; background: {AMBER}"></div>'
        f'<h1 style="position: absolute; left: {PAD}px; top: {78 - 1.025 * 40 - 5:.0f}px; margin: 0; font-family: {HEADF}; font-size: 40px; line-height: 50px; '
        f'font-weight: 600; color: {INK}; white-space: nowrap">{e(title)}</h1>'
        + placed_text(PAD, 104, f"{period} · savaitės vidurkiai · kainos €/MWh", 14.5, 400, MUTED, kind="mono"))

# ── žemėlapis ────────────────────────────────────────────────────────────────
alt = ("Šiaurės Europos žemėlapis: kainų zonos, vidutiniai srautai jungtimis ir gintarinė kainų grandinė "
       "iš Vokietijos per Rytų Daniją ir pietų Švediją iki Lietuvos.")
mapimg = f'<img src="{e(MAP_URL)}" alt="{e(alt)}" style="position: absolute; left: 0px; top: {MAP_Y}px; width: {W}px; height: {MH}px; display: block">'

# ── sutartiniai ženklai po žemėlapiu ─────────────────────────────────────────
y = MAP_Y + MH
LEG = [("grandinė", "kainų grandinė iki Lietuvos"), ("srautas", "vidutinis srautas"), ("mažas", "mažiau nei 100 MW"), ("riba", "zonos riba (apytikslė)")]
SAMPLE = {
    "grandinė": f'<path d="M6 6H28" stroke="{AMBER}" stroke-opacity="0.13" stroke-width="14" stroke-linecap="round"/><path d="M6 6H28" stroke="{AMBER}" stroke-width="5" stroke-linecap="round"/>',
    "srautas": f'<path d="M1 6H22" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/><path d="M34 6L21 0V12Z" fill="{INK}"/>',
    "mažas": f'<path d="M1 6H33" stroke="{INK}" stroke-opacity="0.75" stroke-width="1.5" stroke-dasharray="1 5" stroke-linecap="round"/>',
    "riba": f'<path d="M1 6H33" stroke="{INK}" stroke-opacity="0.5" stroke-width="1.2" stroke-dasharray="2 5" stroke-linecap="round"/>',
}
legend = (f'<div style="position: absolute; left: {PAD}px; top: {y + 20}px; width: {W - 2 * PAD}px; display: flex; flex-wrap: wrap; align-items: center; '
          f'column-gap: 30px; row-gap: 8px; font-family: {MONO}; font-size: 12.5px; line-height: 16px; color: {MUTED}">'
          + "".join(f'<span style="display: inline-flex; align-items: center; gap: 10px"><svg aria-hidden="true" width="34" height="12" viewBox="0 0 34 12" '
                    f'style="flex: none; width: 34px; height: 12px; overflow: visible">{SAMPLE[k]}</svg>{e(t)}</span>' for k, t in LEG)
          + "</div>")
y += 40

# ── kainos kelias: juostos ───────────────────────────────────────────────────
X0, X1 = PAD, W - PAD
BW = X1 - X0
ch = blk["grandinė"]
SHADE = ["#4E6390", "#425683", "#384B75", "#2E4066"]   # baltas tekstas ant visų ≥ 5:1
GAP = 2


def bar(top, segs, h=48):
    """Sudėtinė juosta (flex eilutė). Grąžina HTML, grandinės segmento ribas ir netilpusius užrašus."""
    segs = [s for s in segs if s[0] > 0]
    tot = sum(s[0] for s in segs) or 1
    avail = BW - GAP * (len(segs) - 1)
    out, x, chain, k, left = [], X0, None, 0, []
    for share, label, is_chain in segs:
        w = avail * share / tot
        fill, ink, ink2 = (INK, BG, LTXT) if is_chain else (SHADE[min(k, len(SHADE) - 1)], INK, INK)
        if not is_chain:
            k += 1
        pct = f"{share}{NB}%"
        fits = tw(pct, 15, 700) + 20 <= w and tw(label, 12.5) + 20 <= w
        inner = (f'<span style="display: block; font-size: 15px; line-height: 20px; font-weight: 700; color: {ink}">{e(pct)}</span>'
                 f'<span style="display: block; font-size: 12.5px; line-height: 17px; color: {ink2}">{e(label)}</span>') if fits else ""
        if not fits:
            left.append(f"{pct} – {label}")
        out.append(f'<div style="flex: {share} 1 0px; min-width: 0; box-sizing: border-box; padding: 5px 10px; background: {fill}; '
                   f'white-space: nowrap; overflow: hidden">{inner}</div>')
        if is_chain:
            chain = (x, x + w)
        x += w + GAP
    html_ = (f'<div style="position: absolute; left: {X0}px; top: {top}px; width: {BW}px; height: {h}px; display: flex; gap: {GAP}px; '
             f'font-family: {SANS}">' + "".join(out) + "</div>")
    return html_, chain, left


def stage_head(base_y, left, right):
    return (f'<div style="position: absolute; left: {X0}px; top: {base_y - 18:.0f}px; width: {BW}px; display: flex; justify-content: space-between; '
            f'align-items: baseline; gap: 16px; white-space: nowrap">'
            f'<span style="font-family: {SANS}; font-size: 17px; line-height: 22px; font-weight: 700; color: {INK}">{e(left)}</span>'
            f'<span style="font-family: {MONO}; font-size: 13px; line-height: 22px; color: {MUTED}">{e(right)}</span></div>')


def funnel(y0, y1, a):
    h = y1 - y0
    return (f'<svg aria-hidden="true" width="{BW}" height="{h}" viewBox="0 0 {BW} {h}" style="position: absolute; left: {X0}px; top: {y0}px; '
            f'width: {BW}px; height: {h}px; overflow: visible">'
            f'<path d="M{a[0] - X0:.1f} 0L{a[1] - X0:.1f} 0L{BW} {h}L0 {h}Z" fill="{INK}" fill-opacity="0.07"/>'
            f'<path d="M{a[0] - X0:.1f} 0L0 {h}M{a[1] - X0:.1f} 0L{BW} {h}" stroke="{INK}" stroke-opacity="0.35" stroke-width="1" fill="none"/></svg>')


panel = []
panel.append(f'<h2 style="position: absolute; left: {X0}px; top: {y + 52 - 26.4:.0f}px; margin: 0; font-family: {HEADF}; font-size: 26px; line-height: 32px; '
             f'font-weight: 600; color: {INK}; white-space: nowrap">Lietuvos kaina iki šaknų</h2>')
kk = ch["kilmė"]
KN = {"SE4": "Švedija (SE4)", "LT": "atskira LT kaina", "PL": "Lenkija", "Baltija": "Baltijos šalys", "FI": "Suomija"}
segs1 = [(kk.get("SE4", 0), KN["SE4"], True)] + sorted(((v, KN[z], False) for z, v in kk.items() if z != "SE4" and v > 0), reverse=True)
y1 = y + 96
panel.append(stage_head(y1, f"Lietuvos kaina – {num(ch['lt']['kaina'])}{NB}€/MWh", "iš kur ji atėjo, % savaitės valandų"))
b1, c1, left1 = bar(y1 + 12, segs1)
y2 = y1 + 140
c = ch.get("se4_sutampa")
if c and c1:
    panel.append(funnel(y1 + 60, y2 - 24, c1))
panel.append(b1)
if left1:
    panel.append(placed_text(X1, y1 + 80, "; ".join(left1), 12.5, 400, MUTED, "end", kind="mono"))
if c and c1:
    segs2 = [(c["žemynas"], "Rytų Danija arba Vokietija", True), (c.get("tik_SE3", 0), "tik vidurio Švedija (SE3)", False),
             (c.get("atskira", 0), "atskira SE4 kaina", False)]
    panel.append(stage_head(y2, f"Švedijos SE4 kaina – {num(ch['kainos']['SE4'])}{NB}€/MWh", "su kuo ji sutapo, % savaitės valandų"))
    b2, c2, left2 = bar(y2 + 12, segs2)
    panel.append(b2)
    if left2:
        panel.append(placed_text(X1, y2 + 80, "; ".join(left2), 12.5, 400, MUTED, "end", kind="mono"))
    y3 = y2 + 124
else:
    y3 = y2

# ── veiksnių lentelė ─────────────────────────────────────────────────────────
panel.append(f'<div style="position: absolute; left: {X0}px; top: {y3 - 18}px; font-family: {SANS}; font-size: 17px; line-height: 22px; font-weight: 700; '
             f'color: {INK}; white-space: nowrap">Kas lėmė žemyno ir Šiaurės šalių kainas</div>')
TH = (f"padding: 0 0 8px; border-bottom: 1px solid rgba(234, 240, 248, 0.28); font-family: {MONO}; font-size: 12.5px; line-height: 16px; "
      f"font-weight: 400; color: {MUTED}")
TD = "height: 46px; padding: 0; border-bottom: 1px solid rgba(234, 240, 248, 0.14); vertical-align: middle"
trs = []
for i, key in enumerate(ORDER):
    r = rows[key]
    col = COL[r["poveikis"]]
    lo, hi = min(r["p10"], r["reikšmė"]), max(r["p90"], r["reikšmė"])
    span = (hi - lo) or 1
    lo, hi = lo - span * 0.07, hi + span * 0.07
    gx = lambda v: 100 * (v - lo) / (hi - lo)
    word = {"kelia": "kelia kainą", "mažina": "mažina kainą", "neutralu": "neutralu"}[r["poveikis"]]
    if r.get("stipru") and r["poveikis"] != "neutralu":
        word = "stipriai " + word
    rangebox = (f'<div role="img" aria-label="Šią savaitę {e(fval(r))}, įprastai {e(fval(r, "įprasta"))}" '
                f'style="position: relative; width: 150px; height: 18px">'
                f'<div style="position: absolute; left: 0px; right: 0px; top: 8px; height: 1px; background: rgba(234, 240, 248, 0.18)"></div>'
                f'<div style="position: absolute; left: {gx(r["p10"]):.1f}%; width: {gx(r["p90"]) - gx(r["p10"]):.1f}%; top: 4px; height: 10px; '
                f'border-radius: 2px; background: rgba(234, 240, 248, 0.16)"></div>'
                f'<div style="position: absolute; left: {gx(r["p33"]):.1f}%; width: {gx(r["p67"]) - gx(r["p33"]):.1f}%; top: 4px; height: 10px; '
                f'background: rgba(234, 240, 248, 0.26)"></div>'
                f'<div style="position: absolute; left: calc({gx(r["įprasta"]):.1f}% - 1px); width: 2px; top: 0px; height: 18px; background: {INK}"></div>'
                f'<div style="position: absolute; left: calc({gx(r["reikšmė"]):.1f}% - 6.5px); top: 2.5px; width: 13px; height: 13px; box-sizing: border-box; '
                f'border-radius: 7px; background: {col}; border: 2px solid {BG}"></div></div>')
    trs.append(
        f'<tr><th scope="row" style="{TD}; text-align: left; font-weight: 600">'
        f'<div style="display: flex; align-items: center; gap: 12px"><span style="flex: none; width: 24px; height: 24px; border-radius: 12px; '
        f'background: {col}; color: {BG}; font-size: 14px; font-weight: 700; line-height: 24px; text-align: center">{i + 1}</span>'
        f'<span style="font-size: 16px; color: {INK}">{e(r["pavadinimas_lt"])}</span></div></th>'
        f'<td style="{TD}; text-align: right; padding-right: 22px; font-size: 19px; font-weight: 700; color: {INK}; white-space: nowrap">{e(fval(r))}</td>'
        f'<td style="{TD}">{rangebox}</td>'
        f'<td style="{TD}; padding-left: 18px; font-family: {MONO}; font-size: 13px; color: {MUTED}; white-space: nowrap">{e(fval(r, "įprasta"))}</td>'
        f'<td style="{TD}; text-align: right; white-space: nowrap"><div style="display: inline-flex; align-items: center; gap: 8px; '
        f'font-size: 15px; font-weight: 700; color: {col}">{tri_svg(r["poveikis"])}<span>{e(word)}</span></div></td></tr>')
ttop = y3 + 12
table = (f'<table class="t" style="position: absolute; left: {X0}px; top: {ttop}px; width: {BW}px; font-family: {SANS}; color: {INK}">'
         f'<thead><tr><th scope="col" style="{TH}; width: 39%; text-align: left">veiksnys</th>'
         f'<th scope="col" style="{TH}; width: 13%; text-align: right; padding-right: 22px">šią savaitę</th>'
         f'<th scope="col" style="{TH}; width: 18%; text-align: left">palyginti su įprastu</th>'
         f'<th scope="col" style="{TH}; width: 12%; text-align: left; padding-left: 18px">įprastai</th>'
         f'<th scope="col" style="{TH}; width: 18%; text-align: right">poveikis kainai</th></tr></thead>'
         f'<tbody>{"".join(trs)}</tbody></table>')
panel.append(table)
tbottom = ttop + 25 + len(ORDER) * 47
gy = tbottom + 36
panel.append(f'<div style="position: absolute; left: {X0}px; top: {gy - 13}px; width: {BW}px; display: flex; align-items: center; gap: 12px; '
             f'font-family: {MONO}; font-size: 12.5px; line-height: 16px; color: {MUTED}">'
             f'<svg aria-hidden="true" width="44" height="18" viewBox="0 0 44 18" style="flex: none; width: 44px; height: 18px">'
             f'<rect x="0" y="4" width="44" height="10" rx="2" fill="{INK}" fill-opacity="0.16"/><rect x="13" y="4" width="16" height="10" fill="{INK}" fill-opacity="0.26"/>'
             f'<rect x="20" y="0" width="2" height="18" fill="{INK}"/><circle cx="38" cy="9" r="5.5" fill="{GREY}" stroke="{BG}" stroke-width="2"/></svg>'
             f'<span>juosta – įprastas šio metų laiko diapazonas (10–90 %), brūkšnys – mediana, taškas – ši savaitė</span></div>')
notes = []
rz = rows.get("rez_pN")
if rz and rz.get("rekordas"):
    notes.append(f"Pietų Norvegijos rezervuarai – žemiausi šiai savaitei nuo {rz['nuo_metų']} m.: {num(rz['twh'], 1)} TWh, įprastai {num(rz['įprasta_twh'], 1)} TWh.")
fy = gy + 26
for n in notes:
    panel.append(placed_text(X0, fy, n, 12.5, 400, MUTED, kind="mono"))
    fy += 20
panel.append(placed_text(X0, fy, "Duomenys: ENTSO-E. Lietuvos jungtys – kitos paros prekybos grafikai, kitos – fiziniai srautai.", 12.5, 400, GREY, kind="mono"))
H = int(fy + 34)

# ═════════════════════════════════════════════════════════════════════════════
# 3. failai
# ═════════════════════════════════════════════════════════════════════════════
body = (f'<div style="position: relative; width: {W}px; height: {H}px; overflow: hidden; background: {BG}; font-family: {SANS}; color: {INK}">'
        + head + mapimg + "".join(el) + legend + "".join(panel) + "</div>")
helmet = ("<helmet>\n"
          '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
          '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin="">\n'
          '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@600&amp;family=IBM+Plex+Mono:wght@400&amp;'
          'family=Open+Sans:wght@400;600;700&amp;display=swap">\n'
          "<style>\n"
          f"body{{margin:0;background:{BG}}}\n"
          f"a{{color:{AMBER}}}a:hover{{color:{INK}}}\n"
          ".t{border-collapse:separate;border-spacing:0;overflow:clip}\n"
          "</style>\n</helmet>")
props = json.dumps({"$preview": {"width": W, "height": H}}, ensure_ascii=False)
dc = (f'<!doctype html>\n<html lang="lt">\n<head>\n<meta charset="utf-8">\n<title>{e(title)}</title>\n<script src="./support.js"></script>\n</head>\n<body>\n'
      f"<x-dc>\n{helmet}\n{body}\n</x-dc>\n"
      f"<script type=\"text/x-dc\" data-dc-script data-props='{props}'>\n"
      "class Component extends DCLogic {\n  renderVals() {\n    return {};\n  }\n}\n</script>\n</body>\n</html>\n")
open(os.path.join(OUT, "project", "Main.dc.html"), "w", encoding="utf-8").write(dc)

canvas = {"v": 3, "createdOnFiles": {"v": 1, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
          "title": "Kainos šaknų schema", "launch": {"view": "canvas"}, "pages": [],
          "boards": {"Main.dc.html": {"x": 0, "y": 0, "w": W, "h": H, "title": f"Kas lėmė kaimynų kainas, {period}"}},
          "order": ["Main.dc.html"], "notes": {}, "designSystems": []}
json.dump(canvas, open(os.path.join(OUT, "project", "canvas.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# vietinė peržiūra: tas pats turinys be drobės aplinkos, su vietiniais šriftais
FONTS = os.path.join(ROOT, "geo", "node_modules", "@fontsource")
faces = ""
for fam, pkg, weights in (("Barlow", "barlow", (600,)), ("IBM Plex Mono", "ibm-plex-mono", (400,)), ("Open Sans", "open-sans", (400, 600, 700))):
    for wgt in weights:
        for sub, ur in (("latin-ext", "U+0100-02AF,U+1E00-1EFF,U+2020,U+20A0-20AB,U+20AD-20CF,U+2113"),
                        ("latin", "U+0000-00FF,U+0131,U+2000-206F,U+2190-2193,U+2212,U+2215,U+20AC")):
            faces += (f"@font-face{{font-family:'{fam}';font-weight:{wgt};src:url('file://{FONTS}/{pkg}/files/{pkg}-{sub}-{wgt}-normal.woff2') format('woff2');"
                      f"unicode-range:{ur}}}")
prev = body.replace(f'src="{e(MAP_URL)}"', f'src="file://{os.path.join(OUT, "žemėlapis.svg")}"')
open(os.path.join(OUT, "peržiūra.html"), "w", encoding="utf-8").write(
    f'<!DOCTYPE html><html lang="lt"><head><meta charset="utf-8"><style>{faces}body{{margin:0;background:{BG}}}'
    f'.t{{border-collapse:separate;border-spacing:0;overflow:clip}}</style></head><body>{prev}</body></html>')
print(f"artboard {W} x {H}; Main.dc.html {len(dc) // 1024} kB; žemėlapis.svg {len(svg_base) // 1024} kB; elementų žemėlapyje {len(el)}")
