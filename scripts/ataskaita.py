#!/usr/bin/env python3
"""
Morning Report ataskaitos surinkimas — MB Enerconsult
======================================================
Iš eigos surinktų duomenų (aplankas data/) pagamina failus svetainei ir laiškui
(aplankas public/) pagal „Morning Report fragmento specifikaciją“:

  public/skiltis.html               šiandienos fragmentas svetainei
  public/archyvas/MMMM-MM-DD.html   tas pats fragmentas archyvui
  public/archyvas/index.json        archyvo sąrašas [{"data", "akcentas"}]
  public/laiskas.html               el. laiškas (be paveikslėlių; nuorodos – tik į Enerconsult svetainę)
  public/tema.txt                   laiško tema
  public/data.txt                   ataskaitos data MMMM-MM-DD – rašoma paskutinė

Blokai: Apžvalga, Šiandien (paramų terminai, įsigaliojantys teisės aktai), Elektros rinka, Naujienos,
Pasaulio rinkos. Teisės aktų ir paramų sąrašai – pirmadienio savaitės apžvalgoje („savaitės ataskaita.py“;
kasdieniame laiške juos grąžina DAILY_SLOW = True). Bloko, kurio duomenų tą dieną nėra, nėra ir ataskaitoje.

Be to, data/archyvas/MMMM-MM-DD.json – glaustas dienos duomenų įrašas savaitės apžvalgai.

Duomenys (visi nebūtini):
  data/elektros-rinka.json      „rinkos situacija.py“ (kainos, srautai, normos, veiksniai)
  data/energijos-brifingas.json „kainų brifingas.py“ (valandinės kainos; atsarginis variantas)
  data/neprieinamumai.json      „neprieinamumai.py“ (elektrinių neprieinamumai Baltijos šalyse; nesant – eilutės nėra)
  data/naujienos.json           „naujienų brifingas.py“
  data/pasaulio-rinkos.json     „pasaulio rinkos.py“
  data/teisės-aktai.json        „teisės aktai.py“
  data/paramos.json             paramų rinkimas (kai bus)

Angliška versija (--kalba en) rašoma į public/en/ (tie patys failai, be data/archyvas įrašo):
angliški sakiniai – „ataskaita anglų kalba.py“, naujienų ir pasaulio rinkų vertimai – „vertimai.py“
(laukai *_en ir data/vertimai.json). Lietuviškai ataskaita nesikeičia.

Naudojimas:
  python scripts/ataskaita.py                 # šiandien (Vilniaus laiku)
  python scripts/ataskaita.py 2026-11-16
  python scripts/ataskaita.py 2026-11-16 --kalba en
  python scripts/ataskaita.py 2026-11-12 --data kitas/data --out kitas/public
"""

import html
import importlib.util
import json
import math
import os
import re
import sys
import urllib.parse
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RES = os.path.join(HERE, "ištekliai")
VLN = ZoneInfo("Europe/Vilnius")

NB = "\u00a0"
MINUS = "−"
MONTHS = ["sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio", "liepos", "rugpjūčio",
          "rugsėjo", "spalio", "lapkričio", "gruodžio"]
WEEKDAYS = ["pirmadienis", "antradienis", "trečiadienis", "ketvirtadienis", "penktadienis", "šeštadienis", "sekmadienis"]
REGIONS = ["Lietuva", "Kaimynai", "Europa", "Pasaulis"]
REGIONS_ACC = {"Lietuva": "Lietuvą", "Kaimynai": "kaimynus", "Europa": "Europą", "Pasaulis": "pasaulį"}
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SEV = {"kritinė": "critical", "didelė": "high", "vidutinė": "medium", "maža": "low"}

# tamsios figūros (kaip galutiniame energijos dizaine)
D_BG, D_INK, D_MUTED = "#0B1B34", "#EAF0F8", "#A9B8CF"
# laiškas (brandbook, šviesus)
INK, INK2, INK3, LINE = "#16264C", "#3B4A68", "#56627A", "#D5D9DE"
RAISE_BAR, LOWER_BAR, OTHER_BAR = "#C55A11", "#3A6DB8", "#808080"     # ne mažiau kaip 3,5 : 1 ir su baltu, ir su juodu fonu
RAISE_TXT, LOWER_TXT = "#A84A0C", "#2B5797"
SEV_COLOR = {"kritinė": "#C00000", "didelė": "#C55A11", "vidutinė": "#BF8F00", "maža": "#808080"}
FONT = "'Segoe UI', Arial, Helvetica, sans-serif"
MONO = "'IBM Plex Mono', Consolas, Menlo, Monaco, 'Courier New', monospace"     # antraštėlės ir ašių skaičiai, kaip svetainėje
# svetainės (enerconsult.lt/morning-report) spalvos ir fonai – laiškas turi atrodyti kaip to puslapio dalis
PAPER, ACCENT, GREEN, STEEL, D_TEXT2, D_AXIS = "#F4F5F2", "#F2A93B", "#4CC38A", "#9DB2D2", "#C5D1E3", "#7F92B3"
D_RAISE, D_NEG, WEEK_BAR, WEEK_NOW = "#F0833A", "#7BA7E6", "#9AA8BF", "#E08600"      # tamsioje figūroje: virš įprastos, neigiama kaina; savaitės stulpeliai ir šiandiena
GRID_LIGHT = (" background-image:linear-gradient(rgba(22,38,76,.086) 1px, transparent 1px), linear-gradient(90deg, rgba(22,38,76,.086) 1px, transparent 1px),"
              " linear-gradient(rgba(22,38,76,.04) 1px, transparent 1px), linear-gradient(90deg, rgba(22,38,76,.04) 1px, transparent 1px);"
              " background-size:40px 40px, 40px 40px, 8px 8px, 8px 8px;")       # milimetrinis popierius, kaip svetainės fone
GRID_DARK = (" background-image:linear-gradient(rgba(255,255,255,.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.045) 1px, transparent 1px);"
             " background-size:40px 40px;")                                    # tinklelis tamsiose figūrose
WD_SHORT = ["pirm.", "antr.", "treč.", "ketv.", "penkt.", "šešt.", "sekm."]
WD_SHORT_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Laiško nuorodos (2026-11-19 sprendimas: laiške – nuorodos į svetainę, turinys lieka laiške)
SITE_URL = "https://enerconsult.lt/"
MR_URL = "https://enerconsult.lt/morning-report/"
MR_MAILBOX = "morningreport@enerconsult.lt"
PRIVACY_URL = "https://enerconsult.lt/privatumo-politika/"
# angliška svetainės dalis (enerconsult.lt/en/); puslapius sukuria svetainės pokalbis
SITE_URL_EN = "https://enerconsult.lt/en/"
MR_URL_EN = "https://enerconsult.lt/en/morning-report/"
PRIVACY_URL_EN = "https://enerconsult.lt/en/privacy-policy/"

LANG = "lt"             # „en“ – angliška versija (main(): --kalba en)


def tr(lt: str, en: str) -> str:
    """Tekstas ataskaitos kalba."""
    return en if LANG == "en" else lt


def site_url() -> str:
    return tr(SITE_URL, SITE_URL_EN)


def mr_url() -> str:
    return tr(MR_URL, MR_URL_EN)


def privacy_url() -> str:
    return tr(PRIVACY_URL, PRIVACY_URL_EN)


class _G:
    """Šio modulio globalai angliškų tekstų moduliui (veikia ir kai šis modulis įkeltas per importlib)."""
    def __getattr__(self, k):
        try:
            return globals()[k]
        except KeyError:
            raise AttributeError(k) from None


_EN = None


def en():
    """Angliški sakiniai („ataskaita anglų kalba.py“)."""
    global _EN
    if _EN is None:
        spec = importlib.util.spec_from_file_location("ataskaita_anglu", os.path.join(HERE, "ataskaita anglų kalba.py"))
        _EN = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_EN)
        _EN.A = _G()
    return _EN


_VERT = None
DATA_DIR = os.path.join(ROOT, "data")       # main() nustato pagal --data


def vertimas(text: str) -> str:
    """Angliškas vertimas iš data/vertimai.json (paramų, teisės aktų, institucijų pavadinimai); nėra – originalas."""
    global _VERT
    if LANG != "en" or not text:
        return text
    if _VERT is None:
        _VERT = load(os.path.join(DATA_DIR, "vertimai.json")) or {}
    return _VERT.get(text.strip()) or text


def nf(n: dict, key: str) -> str:
    """Naujienos laukas ataskaitos kalba (pavadinimas_en, santrauka_en; nėra – lietuviškas)."""
    if LANG == "en":
        return n.get(key + "_en") or vertimas(n.get(key) or "")
    return n.get(key) or ""


def news_en(nw: dict) -> dict | None:
    """Angliškai – tik išverstos naujienos (lietuviškų angliškoje ataskaitoje nerodome)."""
    items = nw["naujienos"]
    keep = [i for i, n in enumerate(items)
            if nf(n, "pavadinimas") != (n.get("pavadinimas") or "") and nf(n, "santrauka") != (n.get("santrauka") or "")]
    if not keep:
        return None
    top = nw.get("svarbiausia")
    return dict(nw, naujienos=[items[i] for i in keep], svarbiausia=keep.index(top) if top in keep else None)


def region_name(r: str) -> str:
    return en().REGION.get(r, r) if LANG == "en" else r


def st_txt(st) -> str:
    """Būsena („gerokai didesnė nei įprasta“) ataskaitos kalba."""
    return en().state(st) if LANG == "en" else (st or "")


def weekday_name(d: date) -> str:
    return tr(cap(WEEKDAYS[d.weekday()]), WEEKDAYS_EN[d.weekday()])


# ─── pagalbinės ──────────────────────────────────────────────────────────────

def num(x: float, d: int = 1) -> str:
    """Lietuviškas skaičius: tarpas tūkstančiams, dešimtainis kablelis, minuso ženklas (angliškai – 1,234.5)."""
    r = round(float(x), d)
    s = f"{abs(r):,.{d}f}"
    if LANG != "en":
        s = s.replace(",", " ").replace(".", ",").replace(" ", NB)
    return (MINUS if r < 0 else "") + s


def sgn(x: float, d: int = 0) -> str:
    r = round(float(x), d)
    if r == 0:
        return "0"
    return ("+" if r > 0 else MINUS) + num(abs(r), d)


def pct(x: float, d: int = 1) -> str:
    return sgn(x, d) + tr(NB, "") + "%"


def e(s) -> str:
    return html.escape(str(s), quote=False)


def ea(s) -> str:
    return html.escape(str(s), quote=True)


def day_short(d: date) -> str:
    return tr(f"{MONTHS[d.month - 1]} {d.day} d.", f"{d.day} {MONTHS_EN[d.month - 1]}")


def day_long(d: date) -> str:
    return tr(f"{d.year} m. {MONTHS[d.month - 1]} {d.day} d., {WEEKDAYS[d.weekday()]}",
              f"{WEEKDAYS_EN[d.weekday()]}, {d.day} {MONTHS_EN[d.month - 1]} {d.year}")


def cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def join_lt(items: list[str]) -> str:
    """„a, b ir c“ – prieš vienintelį „ir“ kablelio nėra."""
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " ir " + items[-1]


def plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 9 and not 12 <= n % 100 <= 19:
        return few
    return many


def hours_label(h: int) -> str:
    return tr(f"{h}–{h + 1}{NB}val.", f"{h:02d}:00–{h + 1:02d}:00")


def load(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            txt = f.read().strip()
        return json.loads(txt) if txt else None
    except Exception:
        return None


_GRANT_RULES = None


def grant_relevant(x: dict) -> bool:
    """Ar paramos kvietimas – elektros energetikos (Jono sprendimas 2026-12-19).
    Taisyklės – scripts/ištekliai/paramų-atranka.json; tikrinamas tik pavadinimas."""
    global _GRANT_RULES
    if _GRANT_RULES is None:
        _GRANT_RULES = load(os.path.join(HERE, "ištekliai", "paramų-atranka.json")) or {}
    inc = [w.lower() for w in _GRANT_RULES.get("įtraukti") or []]
    if not inc:
        return True
    t = (x.get("pavadinimas") or "").lower()
    return any(w in t for w in inc) and not any(w.lower() in t for w in _GRANT_RULES.get("neįtraukti") or [])


_ACT_RULES = None
_ACT_ABOUT: dict = {}


def act_hidden(a: dict, rules: dict) -> bool:
    """Ar aktas ataskaitose nerodomas pagal teisės-aktų-atranka.json: sritis („nerodyti_sričių“), pavadinimo žodžiai
    („nerodyti_pavadinime“) arba priėmusi institucija („nerodyti_institucijų“)."""
    t = str(a.get("pavadinimas") or "").lower()
    inst = str(a.get("priemusi_inst") or "").lower()
    return ((a.get("sritis") or "") in (rules.get("nerodyti_sričių") or [])
            or any(k in t for k in rules.get("nerodyti_pavadinime") or [])
            or any(k in inst for k in rules.get("nerodyti_institucijų") or []))


def act_relevant(a: dict) -> bool:
    """Ar teisės aktas rodomas ataskaitose (Jono sprendimai 2026-12-29 ir 12-30): šilumos ūkio ir dujų aktai be elektros,
    branduolinės bei radiacinės saugos aktai – ne. Taisyklės – scripts/ištekliai/teisės-aktų-atranka.json; surinkimas per Chrome lieka platus."""
    global _ACT_RULES
    if _ACT_RULES is None:
        _ACT_RULES = load(os.path.join(HERE, "ištekliai", "teisės-aktų-atranka.json")) or {}
    return not act_hidden(a, _ACT_RULES)


_GAS = re.compile(r"\b(?:duj|sgd|skgd)", re.I)
_ELECTRICITY = re.compile(r"\belektr(?!ėn|on)", re.I)          # „elektros“, „elektrinė“, bet ne „Elektrėnai“ ar „elektroninis“


def gas_tariff_news(title, text="") -> bool:
    """Ar naujiena tik apie dujų tarifus ar dujų kainas vartotojams. Tokios nerodomos, kaip ir dujų teisės aktai (Jono sprendimas
    2026-12-30); jei minima ir elektra – rodoma. Ta pati taisyklė prieš atranką – naujienų brifingas.py (gas_tariff_only)."""
    t = str(title or "")
    if not _GAS.search(t) or _ELECTRICITY.search(t + " " + str(text or "")):
        return False
    return bool(re.search(r"\btarif", t, re.I) or (re.search(r"\bkain", t, re.I) and re.search(r"buitin|skirstym|vartotoj|gyventoj", t, re.I)))


def news_shown(nw: dict) -> dict | None:
    """Dienos naujienos be tų, kurios ataskaitose nerodomos (gas_tariff_news); „svarbiausia“ perskaičiuojama."""
    items = [x for x in nw["naujienos"] if isinstance(x, dict)]
    keep = [i for i, x in enumerate(items) if not gas_tariff_news(x.get("pavadinimas"), x.get("santrauka"))]
    if len(keep) == len(nw["naujienos"]):
        return nw
    top = nw.get("svarbiausia")
    return dict(nw, naujienos=[items[i] for i in keep], svarbiausia=keep.index(top) if top in keep else None) if keep else None


def act_about(a: dict, data_dir: str | None = None) -> str:
    """Viena eilutė, apie ką aktas (data/šaltiniai/aktų-aprašai.json – „teisės aktų aprašai.py“); jei jos nėra – tuščia."""
    base = data_dir or DATA_DIR
    if base not in _ACT_ABOUT:
        d = load(os.path.join(base, "šaltiniai", "aktų-aprašai.json")) or {}
        _ACT_ABOUT[base] = d.get("aprašai") if isinstance(d, dict) and isinstance(d.get("aprašai"), dict) else {}
    x = _ACT_ABOUT[base].get(a.get("tar_kodas") or "")
    return re.sub(r"\s+", " ", str((x.get("apie") if isinstance(x, dict) else "") or a.get("apie") or "")).strip()


_ACT_TEXT: dict = {}
_LT_DATE = re.compile(r"(\d{4})\s*m\.\s*(" + "|".join(MONTHS) + r")\s*(\d{1,2})\s*d|(\d{4})-(\d{2})-(\d{2})")


def _iso_dates(text: str) -> list[str]:
    """Datos tekste („2026 m. gruodžio 31 d.“ arba „2026-12-31“) → ISO."""
    return [f"{m[1]}-{MONTHS.index(m[2]) + 1:02d}-{int(m[3]):02d}" if m[1] else f"{m[4]}-{m[5]}-{m[6]}" for m in _LT_DATE.finditer(text or "")]


def act_effective(a: dict, data_dir: str | None = None) -> str:
    """Įsigaliojimo data (ISO) arba tuščia. Registre vietoje jos kartais įrašoma galiojimo pabaiga (pvz. energetikos ministro
    2026-12-30 įsakymas Nr. 1-319: „šis įsakymas galioja iki 2027 m. spalio 31 d.“) – tada aktas įsigalioja kitą dieną po paskelbimo.
    Archyve tokia pataisyta data įrašyta lauke „įsigalioja_tikra“ (vėliau teksto ištraukos nebelieka)."""
    if a.get("įsigalioja_tikra"):
        return a["įsigalioja_tikra"][:10]
    d = (a.get("isigalioja") or "")[:10]
    pub = (a.get("paskelbta_tar") or "")[:10]
    if not d or not pub or d <= pub:
        return d
    base = data_dir or DATA_DIR
    if base not in _ACT_TEXT:
        x = load(os.path.join(base, "šaltiniai", "tar-tekstai.json")) or {}
        _ACT_TEXT[base] = x.get("tekstai") if isinstance(x, dict) and isinstance(x.get("tekstai"), dict) else {}
    t = str(_ACT_TEXT[base].get(a.get("tar_kodas") or "") or "")
    if any(d in _iso_dates(m[0]) for m in re.finditer(r"galioja\s+iki\s+[^.;]{0,12}\.?[^.;]{0,25}", t)):
        try:
            return date.fromordinal(date.fromisoformat(pub).toordinal() + 1).isoformat()
        except ValueError:
            return d
    return d


def act_partly(a: dict, iso: str) -> bool:
    """Ar tą dieną įsigalioja dalis akto nuostatų. Registro lauke po pagrindinės datos surašytos išimtys („3 straipsnio 6 dalis,
    6, 7 straipsniai įsigalioja 2026 m. gruodžio 31 d.; …“). Vienas straipsnis nesiskaito – tai pavedimai priimti įgyvendinamuosius aktus."""
    for seg in (a.get("isigalioja") or "")[10:].split(";"):
        i = seg.find("įsigalioja")
        if i < 0 or iso not in _iso_dates(seg[i:]):
            continue
        nums = {n for m in re.finditer(r"((?:\d+(?:-\d+)?(?:\s*,\s*|\s+ir\s+))*\d+(?:-\d+)?)\s*straipsn", seg[:i]) for n in re.findall(r"\d+(?:-\d+)?", m[1])}
        if len(nums) >= 2:
            return True
    return False


def act_law_name(a: dict) -> str:
    """„Lietuvos Respublikos elektros energetikos įstatymo Nr. … pakeitimo įstatymas“ → „elektros energetikos įstatymo“; kitiems aktams tuščia."""
    m = re.match(r"Lietuvos Respublikos (.{3,80}? įstatymo) Nr\. .*pakeitimo", a.get("pavadinimas") or "")
    return m[1] if m else ""


_ACT_KNOWN: dict = {}
_ACT_ORDER = {"AEI ir kaupimas": 0.1, "Elektra": 0.2}               # sąraše „Šiandien“ pirmiausia – šių sričių aktai


def acts_known(data_dir: str | None = None) -> list[dict]:
    """Aktai, kurių įsigaliojimą seka „Šiandien“ ir „Savaitė prieš akis“: rytinio surinkimo langas (tar.json – paskutinės
    7 dienos) ir anksčiau paskelbti – iš scripts/ištekliai/būsimi-aktai.json bei dienų archyvo (data/archyvas, „teisės_aktai“).
    Vien lango neužtenka: sausio 1 d. įsigaliojantys aktai paskelbiami spalį–gruodį."""
    base = data_dir or DATA_DIR
    if base in _ACT_KNOWN:
        return _ACT_KNOWN[base]
    fut = load(os.path.join(HERE, "ištekliai", "būsimi-aktai.json")) or {}
    skip = set(fut.get("nerodyti") or {}) if isinstance(fut, dict) else set()
    tar = load(os.path.join(base, "šaltiniai", "tar.json")) or {}
    own = {a["tar_kodas"]: a for a in (fut.get("aktai") or [] if isinstance(fut, dict) else []) if isinstance(a, dict) and a.get("tar_kodas")}
    out, seen = [], set()

    def add(a, extra=None):
        c = a.get("tar_kodas") if isinstance(a, dict) else None
        if isinstance(a, dict) and a.get("pavadinimas") and c not in skip and (not c or c not in seen):
            seen.add(c)
            out.append(dict(a, **(extra or {}), **{k: own[c][k] for k in ("apie", "apie_en") if c in own and own[c].get(k)}))

    for a in tar.get("aktai") or []:
        add(a)
    for a in own.values():
        add(a)
    arch = os.path.join(base, "archyvas")
    for f in sorted((f for f in os.listdir(arch) if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", f)), reverse=True)[:400] if os.path.isdir(arch) else []:
        for a in (load(os.path.join(arch, f)) or {}).get("teisės_aktai") or []:
            if isinstance(a, dict):
                add(a, {"nuoroda": a.get("nuoroda") or a.get("url")})
    _ACT_KNOWN[base] = out
    return out


def act_about_lang(a: dict, data_dir: str | None = None) -> str:
    """Eilutė „apie ką“ ataskaitos kalba. Angliškai – iš vertimų talpyklos; jei vertimo dar nėra, o akto pavadinimas išverstas,
    grąžinama tuščia – tada rodomas išverstas pavadinimas, ne lietuviška eilutė."""
    t = act_about(a, data_dir)
    if not t or LANG != "en":
        return t
    if a.get("apie_en"):
        return a["apie_en"]
    v = vertimas(t)
    if v != t:
        return v
    title = (a.get("pavadinimas") or "").strip()
    return "" if vertimas(title) != title or vertimas(title.rstrip(".")) != title.rstrip(".") else t


def https(url) -> bool:
    return isinstance(url, str) and url.startswith(("https://", "http://"))


def clean_url(url: str) -> str:
    """Nuoroda be sekimo parametrų (utm_*, fbclid, gclid) – laiške ir svetainėje rodomas švarus šaltinio adresas."""
    try:
        p = urllib.parse.urlsplit(url)
        q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
        return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), p.fragment))
    except ValueError:
        return url


# ─── duomenys ────────────────────────────────────────────────────────────────

class Inputs:
    outages = None          # elektrinių neprieinamumai (neprieinamumai.py); savaitės apžvalga Inputs kuria be __init__

    def __init__(self, data_dir: str, day: date):
        self.day = day
        self.data_dir = data_dir
        iso = day.isoformat()
        sit = load(os.path.join(data_dir, "elektros-rinka.json"))
        self.sit = sit if isinstance(sit, dict) and sit.get("data") == iso and "kaina" in sit else None
        eb = load(os.path.join(data_dir, "energijos-brifingas.json"))
        self.hours = None
        if isinstance(eb, dict) and eb.get("data") == iso:
            zones = eb.get("zonos") or {}
            vh = (zones.get("LT") or zones.get("LT/LV") or {}).get("valandinės") or {}   # sutapus kainoms zona vadinasi „LT/LV“
            hrs = [vh.get(f"{h:02d}:00") for h in range(24)]
            if all(isinstance(v, (int, float)) for v in hrs):
                self.hours = [float(v) for v in hrs]
        self.eb = eb if self.hours else None
        ou = load(os.path.join(data_dir, "neprieinamumai.json"))
        self.outages = ou if isinstance(ou, dict) and ou.get("data") == iso and not ou.get("klaida") and isinstance(ou.get("iš_viso"), dict) \
            and all(isinstance(ou.get(k), dict) for k in ("šalys", "tipai", "priežastys")) else None
        nw = load(os.path.join(data_dir, "naujienos.json"))
        self.news = nw if isinstance(nw, dict) and nw.get("data") == iso and nw.get("naujienos") else None
        if self.news:
            self.news = news_shown(self.news)
        if self.news and LANG == "en":
            self.news = news_en(self.news)
        pr = load(os.path.join(data_dir, "pasaulio-rinkos.json"))
        ok = isinstance(pr, dict) and pr.get("data") == iso and isinstance(pr.get("rodikliai"), dict) \
            and all(isinstance(pr["rodikliai"].get(k), dict) for k in ("brent", "ttf", "eua"))
        self.world = pr if ok else None
        ta = load(os.path.join(data_dir, "teisės-aktai.json"))
        if isinstance(ta, dict) and isinstance(ta.get("energy_relevant"), list):      # šilumos ūkio, dujų ir branduolinės saugos aktai nerodomi (act_relevant)
            ta = dict(ta, energy_relevant=[a for a in ta["energy_relevant"] if isinstance(a, dict) and act_relevant(a)])
        self.legal = ta if isinstance(ta, dict) and not ta.get("error") and ta.get("data") == iso and ta.get("energy_relevant") else None
        pa = load(os.path.join(data_dir, "paramos.json"))
        if isinstance(pa, dict) and isinstance(pa.get("kvietimai"), list):
            pa = dict(pa, kvietimai=[x for x in pa["kvietimai"] if isinstance(x, dict) and grant_relevant(x)])
        self.grants = pa if isinstance(pa, dict) and pa.get("data") == iso and pa.get("kvietimai") else None

    @property
    def price(self):
        if self.sit:
            return float(self.sit["kaina"]["lt"])
        if self.hours:
            return sum(self.hours) / 24
        return None


# ─── elektros rinka: tekstai ─────────────────────────────────────────────────

DRIVERS = [("dujos", "Dujos ir CO2"), ("kaimynai", "Kaimynų rinkos"), ("vartojimas", "Vartojimas"),
           ("pralaidumai", "Pralaidumai"), ("saulė", "Saulė"), ("vėjas", "Vėjas")]
REASON = {("dujos", 1): "brangios dujos", ("dujos", -1): "pigesnės dujos",
          ("vartojimas", 1): "didelis vartojimas", ("vartojimas", -1): "mažesnis vartojimas",
          ("vėjas", 1): "silpnas vėjas", ("vėjas", -1): "stiprus vėjas",
          ("saulė", 1): "maža saulės gamyba", ("saulė", -1): "didelė saulės gamyba",
          ("pralaidumai", 1): "apriboti pralaidumai", ("pralaidumai", -1): "didesni pralaidumai",
          ("kaimynai", 1): "brangesnės kaimynų rinkos", ("kaimynai", -1): "pigesnės kaimynų rinkos"}
REASON_GEN = {("dujos", 1): "brangių dujų", ("dujos", -1): "pigesnių dujų",
              ("vartojimas", 1): "didelio vartojimo", ("vartojimas", -1): "mažesnio vartojimo",
              ("vėjas", 1): "silpno vėjo", ("vėjas", -1): "stipraus vėjo",
              ("saulė", 1): "mažos saulės gamybos", ("saulė", -1): "didelės saulės gamybos",
              ("pralaidumai", 1): "apribotų pralaidumų", ("pralaidumai", -1): "didesnių pralaidumų",
              ("kaimynai", 1): "brangesnių kaimynų rinkų", ("kaimynai", -1): "pigesnių kaimynų rinkų"}
PRICE_PHRASE = {"gerokai mažesnė nei įprasta": "gerokai pigiau nei įprasta", "mažesnė nei įprasta": "pigiau nei įprasta",
                "didesnė nei įprasta": "brangiau nei įprasta", "gerokai didesnė nei įprasta": "gerokai brangiau nei įprasta"}
# būsenos žodis, kuris atitinka veiksnio kryptį (pvz. vėjas mažina kainą, kai jo „didesnė nei įprasta“)
STATE_DIR = {"vėjas": {-1: "didesn", 1: "mažesn"}, "saulė": {-1: "didesn", 1: "mažesn"},
             "vartojimas": {1: "didesn", -1: "mažesn"}, "dujos": {1: "brangesn", -1: "pigesn"}}
# zonų linksniai: vardininkas, kilmininkas, galininkas, vietininkas
ZN = {"SE4": ("Švedija", "Švedijos", "Švediją", "Švedijoje"), "PL": ("Lenkija", "Lenkijos", "Lenkiją", "Lenkijoje"),
      "LV": ("Latvija", "Latvijos", "Latviją", "Latvijoje"), "EE": ("Estija", "Estijos", "Estiją", "Estijoje"),
      "FI": ("Suomija", "Suomijos", "Suomiją", "Suomijoje")}
# jungtys: pralaidumų rakto pavadinimas ir trumpas vardas (ne LINE – tai linijų spalva!)
IC_LINES = {"SE4": ("LT–SE4 (NordBalt)", "NordBalt"), "PL": ("LT–PL (LitPol)", "LitPol"), "LV": ("LT–LV", "jungtys su Latvija")}
KITA_RIBA = 10.0          # €/MWh: didesnė „kita“ paaiškinama tekste (Jono sprendimas 2026-11-21)
FULL_HOURS = 12           # jungtis „pilnai apkrauta“ tekste, kai pilna bent tiek valandų


def energy_headline(inp: Inputs) -> str:
    if LANG == "en":
        return en().energy_headline(inp)
    p = inp.price
    if inp.sit:
        st = inp.sit["kaina"]["būsena"]
        if st in PRICE_PHRASE:
            why = headline_reason(inp)
            return f"Elektra šiandien {num(p)}{NB}€/MWh – {PRICE_PHRASE[st]}" + (f" dėl {why}." if why else ".")
        return f"Elektra šiandien {num(p)}{NB}€/MWh – įprasta kaina šiam metų laikui."
    return f"Elektra šiandien vidutiniškai {num(p)}{NB}€/MWh."


def contributions(inp: Inputs) -> dict:
    c = {k: float(v) for k, v in (inp.sit or {}).get("indėliai", {}).items()}
    if "jungtys" in c:                      # suderinamumas, jei kada nors būtų rašoma „jungtys“
        c["pralaidumai"] = c.pop("jungtys")
    return c


def caps_known(inp: Inputs) -> bool:
    """Ar gauti bent vienos jungties importo pralaidumai (be jų ribojimo vertinti negalima)."""
    pr = (inp.sit or {}).get("pralaidumai") or {}
    return any(isinstance(v, dict) and (v.get("importas") or {}).get("mw") is not None for v in pr.values())


def drivers(inp: Inputs) -> list:
    """Veiksniai be pralaidumų, kai jų duomenų nėra (tada jų indėlis 0 nieko nereiškia)."""
    return [(k, tr(n, en().DRIVER_NAMES[k] if LANG == "en" else n)) for k, n in DRIVERS if k != "pralaidumai" or caps_known(inp)]


def other_name() -> str:
    return tr("Kita", "Other")


def _strong(inp: Inputs, key: str, sign: int) -> bool:
    st = ((inp.sit or {}).get(key) or {}).get("būsena") or ""
    return st.startswith("gerokai") and STATE_DIR.get(key, {}).get(sign, "§") in st


def reason(inp: Inputs, key: str, sign: int, gen: bool = False, intense: bool = True) -> str:
    if key == "kaimynai":
        return neighbours_reason(inp, sign, gen)
    base = (REASON_GEN if gen else REASON)[(key, sign)]
    return ("labai " + base) if intense and _strong(inp, key, sign) else base


def lines_full(inp: Inputs) -> tuple[list, list]:
    """Jungtys, kurios eksportui ar importui pilnai apkrautos bent FULL_HOURS valandų."""
    jb = (inp.sit or {}).get("jungtys_būsena") or {}
    exp = [z for z in ("SE4", "PL") if (jb.get(z) or {}).get("eksportas_pilnas_val", 0) >= FULL_HOURS]
    imp = [z for z in ("SE4", "PL", "LV") if (jb.get(z) or {}).get("importas_pilnas_val", 0) >= FULL_HOURS]
    return exp, imp


def neighbours_reason(inp: Inputs, sign: int, gen: bool = False) -> str:
    det = (inp.sit or {}).get("kaimynų_detalės") or {}
    apk, kain = float(det.get("jungčių_apkrova", 0)), float(det.get("kainos", 0))
    sut = float(det.get("kainų_sutapimas", 0))          # nuo 2026-12-29: valandos, kai kaina sutampa su kaimynės kaina
    exp, imp = lines_full(inp)
    if abs(apk) >= abs(kain) and abs(apk) >= abs(sut):
        if sign < 0 and exp:
            w = join_lt([ZN[z][2] for z in exp])
            return f"pilnai apkrautų jungčių į {w}" if gen else f"pilnai apkrautos jungtys į {w}"
        if sign > 0 and imp:
            w = join_lt([ZN[z][1] for z in imp])
            return f"pilnai apkrautų jungčių iš {w}" if gen else f"pilnai apkrautos jungtys iš {w}"
    return (REASON_GEN if gen else REASON)[("kaimynai", sign)]


def headline_reason(inp: Inputs) -> str | None:
    """Pagrindinė nuokrypio priežastis kilmininku – tik jei ji lemia bent pusę nuokrypio."""
    if LANG == "en":
        return en().headline_reason(inp)
    k = inp.sit["kaina"]
    diff = float(k["lt"]) - float(k["norma"])
    sign = 1 if diff >= 0 else -1
    c = {f: v for f, v in contributions(inp).items() if f in dict(drivers(inp))}
    if not c:
        return None
    f, v = max(c.items(), key=lambda t: t[1] * sign)
    if v * sign < max(10.0, 0.5 * abs(diff)):
        return None
    return reason(inp, f, sign, gen=True)


def fact(inp: Inputs, key: str, sign: int) -> str:
    """Fizinis veiksnio paaiškinimas skaičiais."""
    s = inp.sit
    if key == "vėjas":
        w, L, n = float(s["vėjas"]["mw"]), float(s["vartojimas"]["mw"]), float(s["vėjas"]["norma"])
        if sign < 0:
            q = w / L if L else 0
            rel = ("daugiau, nei Lietuva suvartoja" if q >= 1.05 else "beveik tiek, kiek Lietuva suvartoja" if q >= 0.85
                   else f"{round(100 * q)}{NB}% vartojimo")
            return (f"vėjo elektrinės gamina {num(w, 0)}{NB}MW – {rel} ({num(L, 0)}{NB}MW); "
                    f"įprastai šiuo metų laiku – apie {num(n, 0)}{NB}MW")
        return f"vėjo elektrinės gamina tik {num(w, 0)}{NB}MW, įprastai šiuo metų laiku – apie {num(n, 0)}{NB}MW"
    if key == "saulė":
        v = s["saulė"]
        return f"saulės elektrinės gamina {num(v['mw'], 0)}{NB}MW, įprastai – apie {num(v['norma'], 0)}{NB}MW"
    if key == "vartojimas":
        v = s["vartojimas"]
        return f"vartojimas – {num(v['mw'], 0)}{NB}MW, įprastai – apie {num(v['norma'], 0)}{NB}MW"
    if key == "dujos":
        g = s["dujos"]
        r = round(100 * (float(g["ttf"]) / float(g["norma_12mėn"]) - 1))
        return f"TTF – {num(g['ttf'])}{NB}€/MWh, {abs(r)}{NB}% {'brangiau' if r > 0 else 'pigiau'} nei 12 mėn. vidurkis"
    if key == "pralaidumai":
        lim = []
        for z in ("SE4", "PL"):
            x = (((s.get("pralaidumai") or {}).get(IC_LINES[z][0]) or {}).get("importas")) or {}
            if x.get("mw") is not None and x.get("nominalas") and float(x["mw"]) < 0.85 * float(x["nominalas"]):
                lim.append(f"{IC_LINES[z][1]} – {num(x['mw'], 0)} iš {num(x['nominalas'], 0)}{NB}MW")
        return ("importo pralaidumai apriboti: " + ", ".join(lim)) if lim else "importo pralaidumai mažesni nei įprasta"
    if key == "kaimynai":
        kn = s["kaimynai"]
        return f"Švedijoje (SE4) – {num(kn['SE4'])}, Lenkijoje – {num(kn['PL'])}, Suomijoje – {num(kn['FI'])}{NB}€/MWh"
    return ""


def lines_note(inp: Inputs) -> str:
    """Trumpai: kurios jungtys kiek valandų pilnai apkrautos (bent 6 val.), pvz. „LitPol eksportui 23 val., iš Latvijos 9 val.“."""
    if LANG == "en":
        return en().lines_note(inp)
    jb = (inp.sit or {}).get("jungtys_būsena") or {}
    parts = []
    for z in ("SE4", "PL", "LV"):
        x = jb.get(z) or {}
        for side, word in (("eksportas", "eksportui"), ("importas", "importui")):
            n = int(x.get(f"{side}_pilnas_val") or 0)
            if n >= 6:
                where = ("į Latviją" if side == "eksportas" else "iš Latvijos") if z == "LV" else f"{IC_LINES[z][1]} {word}"
                parts.append(f"{where} {n}{NB}val.")
    return cap(", ".join(parts))


def prices_text(inp: Inputs, zones: list) -> str:
    """„Švedijoje elektra kainuoja 141,0 €/MWh (19–20 val. – 192,8 €/MWh), Lenkijoje – 106,0 €/MWh“."""
    kn, kh = inp.sit.get("kaimynai") or {}, inp.sit.get("kaimynų_valandos") or {}
    parts = []
    for i, z in enumerate(zones):
        t = f"{ZN[z][3]} elektra kainuoja {num(kn[z])}{NB}€/MWh" if i == 0 else f"{ZN[z][3]} – {num(kn[z])}{NB}€/MWh"
        pk = kh.get(z) if i == 0 else None
        if pk and float(pk["max"]) > float(kn[z]) + 25:
            t += f" ({hours_label(int(pk['max_val']))} – {num(pk['max'])}{NB}€/MWh)"
        parts.append(t)
    return ", ".join(parts)


def trade_lines(inp: Inputs) -> tuple[list, list]:
    """Jungtys su Švedija ir Lenkija, kurios pilnai apkrautos eksportui ar importui (Latvija – atskirai per LT ir LV kainų skirtumą)."""
    exp, imp = lines_full(inp)
    return exp, [z for z in imp if z != "LV"]


def adverse_sentences(inp: Inputs) -> list[str]:
    """Srautai prieš kainų skirtumą (Jono pastaba 2026-12-08): eksportas į pigesnę kaimynę arba importas iš brangesnės."""
    out = []
    for z, d in ((inp.sit or {}).get("prieš_kainą") or {}).items():
        if z not in ZN:
            continue
        for kind, x in d.items():
            n = int(x["val"])
            when = f" ({x['nuo']}–{x['iki']}{NB}val.)" if x.get("nuo") is not None else ""
            hrs = f"{n} {plural(n, 'valandą', 'valandas', 'valandų')}{when}"
            prices = f"{ZN[z][3]} elektra kainavo vid. {num(x['kaimynė'])}, Lietuvoje – {num(x['lt'])}{NB}€/MWh"
            if kind == "eksportas":
                out.append(f"Į {ZN[z][2]} apie {num(x['mw'], 0)}{NB}MW eksportuojama ir tada, kai ten pigiau: {hrs} {prices}. "
                           "Toks eksportas Lietuvos kainą kelia.")
            else:
                out.append(f"Iš {ZN[z][1]} apie {num(x['mw'], 0)}{NB}MW importuojama ir tada, kai ten brangiau: {hrs} {prices}. "
                           "Toks importas Lietuvos kainą mažina.")
    return out


ORIGIN_MIN = 10.0         # €/MWh: sakinys apie kainos kilmę rodomas, kai kainų sutapimo dalis bent tokia (Jonui pritarus 2026-12-29)


def origin_zones(inp: Inputs) -> list[tuple[str, int, float]]:
    """Rinkos, su kuriomis Lietuvos kaina sutapo (rinkos situacija.py, laukas „kainos_kilmė“): [(zona, valandų, vid. kaina)],
    daugiausia dvi, pagal valandų skaičių. Tuščia, kai kainų sutapimo dalis mažesnė nei ORIGIN_MIN arba duomenų nėra."""
    s = inp.sit or {}
    if abs(float((s.get("kaimynų_detalės") or {}).get("kainų_sutapimas") or 0)) < ORIGIN_MIN:
        return []
    zs = [(z, int(x.get("val") or 0), float(x.get("kaina") or 0)) for z, x in ((s.get("kainos_kilmė") or {}).get("zonos") or {}).items()
          if z in ZN and isinstance(x, dict)]
    zs = sorted([z for z in zs if z[1] >= 3], key=lambda t: -t[1])
    return zs[:1] + [z for z in zs[1:2] if z[1] >= 6]          # antroji rinka minima tik tada, kai sutapo bent 6 val.


def origin_sentences(inp: Inputs) -> list[str]:
    """„23 valandas Lietuvos kaina sutapo su Suomijos (vidutiniškai 396 €/MWh).“ – kai kainą lėmė kaimynės rinkos kaina."""
    if LANG == "en":
        return en().origin_sentences(inp)
    zs = origin_zones(inp)
    if not zs:
        return []
    total = int(((inp.sit or {}).get("kainos_kilmė") or {}).get("paros_val") or 24)
    def hrs(n):
        return "visą parą" if n >= total else f"{n} {plural(n, 'valandą', 'valandas', 'valandų')}"
    z, n, p = zs[0]
    t = f"{cap(hrs(n))} Lietuvos kaina sutapo su {ZN[z][1]} (vidutiniškai {num(p, 0)}{NB}€/MWh)"
    if len(zs) > 1:
        z2, n2, p2 = zs[1]
        t += f", {hrs(n2)} – su {ZN[z2][1]} ({num(p2, 0)}{NB}€/MWh)"
    return [t + "."]


def neighbours_by_lines(inp: Inputs, v: float) -> bool:
    """Ar kaimynų rinkų įtaką labiausiai lemia pilnai apkrautos jungtys (ta pati taisyklė kaip neighbours_reason), o ne kaimynų kainos."""
    return neighbours_reason(inp, 1 if v > 0 else -1) != REASON[("kaimynai", 1 if v > 0 else -1)]


def neighbour_unusual(inp: Inputs, v: float) -> tuple[str, float] | None:
    """Kaimynė, kurios kaina įtakos kryptimi labiausiai skiriasi nuo įprastos šiuo metų laiku: (zona, įprasta kaina)."""
    det = {k: float(x) for k, x in ((inp.sit or {}).get("kaimynų_detalės") or {}).items() if float(x or 0) * v > 0}
    if not det or max(det, key=lambda k: abs(det[k])) != "kainos":          # įtaką lemia jungtys ar kainų sutapimas – kainų priežastimi nevadinti
        return None
    word = "didesnė" if v > 0 else "mažesnė"
    x = {z: b for z, b in ((inp.sit or {}).get("kaimynų_būsena") or {}).items() if z in ZN and word in (b.get("būsena") or "")}
    if not x:
        return None
    z = max(x, key=lambda z: abs(float(x[z]["kaina"]) - float(x[z]["norma_su_šiandienos_dujomis"])))
    return z, float(x[z]["norma_su_šiandienos_dujomis"])


def neighbours_effect(inp: Inputs, v: float) -> str:
    """„Kaimynų rinkos kainą mažina (−18 €/MWh), nes Lenkijoje elektra pigesnė nei įprastai šiuo metų laiku (apie 134 €/MWh).“"""
    u = neighbour_unusual(inp, v)
    return (f"Kaimynų rinkos kainą {'kelia' if v > 0 else 'mažina'} ({sgn(v)}{NB}€/MWh)"
            + (f", nes {ZN[u[0]][3]} elektra {'brangesnė' if v > 0 else 'pigesnė'} nei įprastai šiuo metų laiku (apie {num(u[1], 0)}{NB}€/MWh)" if u else "") + ".")


def trade_sentences(inp: Inputs, with_number: bool) -> list[str]:
    """Jungtys ir kaimynai: kur eksportuojama ar importuojama visa jungties galia, kiek tai lemia kainą."""
    s = inp.sit
    m, kn, caps = s.get("mainai") or {}, s.get("kaimynai") or {}, s.get("pralaidumai") or {}
    lt_p = float(s["kaina"]["lt"])
    v = contributions(inp).get("kaimynai", 0.0)
    exp, imp = trade_lines(inp)
    out, effect, told = [], "", False

    def flows(zones, side):
        parts, ratios = [], []
        for z in zones:
            fl = abs(float((m.get(z) or {}).get("mw") or 0))
            cp = (((caps.get(IC_LINES[z][0]) or {}).get(side)) or {}).get("mw")
            parts.append(f"{IC_LINES[z][1]} – {num(fl, 0)}" + (f" iš {num(cp, 0)}" if cp else "") + f"{NB}MW")
            if cp:
                ratios.append(fl / float(cp))
        how = "visa" if ratios and min(ratios) >= 0.99 else "beveik visa" if ratios and min(ratios) >= 0.9 else "didžiąją paros dalį visa"
        return how + (" jungties" if len(zones) == 1 else " jungčių") + " galia", ", ".join(parts)

    one = lambda zones, single, plural_: single if len(zones) == 1 else plural_
    if exp:
        how, fl = flows(exp, "eksportas")
        sent = f"Į {join_lt([ZN[z][2] for z in exp])} eksportuojama {how} ({fl})"
        dear = [z for z in exp if float(kn.get(z, 0)) > lt_p + 10]
        if dear:
            sent += ": " + prices_text(inp, dear)
            sent += ". " + one(dear, "Pilnai apkrauta jungtis šios kainos", "Pilnai apkrautos jungtys šių kainų") + " į Lietuvą neperduoda"
            if with_number and abs(v) >= 5:
                # „todėl“ – tik kai įtaką tikrai lemia pilnos jungtys; kitaip priežastis yra kaimynų kainos (2026-12-31 pataisa)
                if v < 0 and neighbours_by_lines(inp, v):
                    sent += f", todėl kaimynų rinkos kainą mažina ({sgn(v)}{NB}€/MWh)"
                    told = True
                else:
                    effect = neighbours_effect(inp, v)
        out.append(sent + ".")
    if imp:
        how, fl = flows(imp, "importas")
        sent = f"Iš {join_lt([ZN[z][1] for z in imp])} importuojama {how} ({fl})"
        cheap = [z for z in imp if z in kn and float(kn[z]) < lt_p - 10]
        if cheap:
            sent += ": " + prices_text(inp, cheap)
            sent += ". Daugiau pigesnės elektros " + one(cheap, "jungtis nepraleidžia", "jungtys nepraleidžia")
            if with_number and abs(v) >= 5:
                if v > 0 and neighbours_by_lines(inp, v):
                    sent += f", todėl kaimynų rinkos kainą kelia ({sgn(v)}{NB}€/MWh)"
                    told = True
                else:
                    effect = neighbours_effect(inp, v)
        out.append(sent + ".")
    if effect and not told:
        out.append(effect)
    out += adverse_sentences(inp)
    ll = s.get("lt_lv") or {}
    n_hi, n_lo, dlt = int(ll.get("brangiau_val") or 0), int(ll.get("pigiau_val") or 0), float(ll.get("skirtumas") or 0)
    net_export = float(((m.get("iš_viso") or {}).get("mw")) or 0) < 0
    if n_hi >= 3 and dlt >= 1:
        hrs = f"{n_hi} {plural(n_hi, 'valandą', 'valandas', 'valandų')}"
        if exp and net_export:
            out.append(f"Eksportas kainą {'šiek tiek ' if dlt < 8 else ''}kelia: {hrs} elektra Lietuvoje buvo brangesnė nei Latvijoje, "
                       f"per parą vidutiniškai {num(dlt)}{NB}€/MWh.")
        else:
            out.append(f"{cap(hrs)} jungtys iš Latvijos buvo pilnai apkrautos, todėl elektra Lietuvoje buvo brangesnė nei Latvijoje, "
                       f"per parą vidutiniškai {num(dlt)}{NB}€/MWh.")
    elif n_lo >= 3 and dlt <= -1:
        hrs = f"{n_lo} {plural(n_lo, 'valandą', 'valandas', 'valandų')}"
        out.append(f"{cap(hrs)} elektra Lietuvoje buvo pigesnė nei Latvijoje, per parą vidutiniškai {num(abs(dlt))}{NB}€/MWh.")
    return out


def kita_sentences(inp: Inputs) -> list[str]:
    """„Kita“ ≥ KITA_RIBA: kuriomis valandomis kaina labiausiai skyrėsi nuo modelio ir ką tada rodė rinka."""
    s = inp.sit
    v = contributions(inp).get("kita", 0.0)
    if abs(v) < KITA_RIBA:
        return []
    head = f"Likusios dalies („kita“, {sgn(v)}{NB}€/MWh) šie veiksniai nepaaiškina."
    x = s.get("kitos_aiškinimas")
    if not x:
        return [head, "Jos priežasties turimuose duomenyse nematyti."]
    n = int(x["valandų"])
    when = "Beveik visą parą" if n >= 16 else f"{x['nuo']}–{x['iki']}{NB}val."
    lead = f"{when} kaina buvo {'mažesnė' if v < 0 else 'didesnė'}, nei tikėjosi modelis"
    lt_p = float(x["kaina"])
    near = lambda z: z in x and abs(float(x[z]) - lt_p) <= max(3.0, 0.03 * lt_p)
    line_free = lambda z: x.get(f"x_{z.lower()}", 0) + x.get(f"i_{z.lower()}", 0) < 0.5 * n
    expl = None
    if v < 0:
        z = next((z for z in ("SE4", "PL") if near(z) and line_free(z)), None)
        if z:
            expl = (f"Lietuvos kaina buvo artima {ZN[z][1]} ({num(x[z], 0)}{NB}€/MWh), nes jungtis su {ZN[z][0]} daugumą valandų "
                    f"nebuvo pilnai apkrauta – kaina nepakilo virš {ZN[z][1]} kainos")
        elif x.get("lt_lygu_lv_val", 0) >= 0.6 * n and "LV" in x:
            expl = f"daugumą valandų Lietuvos kaina sutapo su Latvijos (vidutiniškai {num(x['LV'], 0)}{NB}€/MWh)"
            if "FI" in x and float(x["FI"]) < float(x["LV"]) - 10:
                expl += f", o Suomijoje elektra buvo dar pigesnė ({num(x['FI'], 0)}{NB}€/MWh)"
    else:
        if x.get("i_lv", 0) >= 0.3 * n and "LV" in x and lt_p > float(x["LV"]) + 3:
            k_ = int(x["i_lv"])
            expl = (f"{k_} {plural(k_, 'valandą', 'valandas', 'valandų')} jungtys iš Latvijos buvo pilnai apkrautos, todėl "
                    f"Lietuvoje elektra buvo brangesnė nei Latvijoje ({num(lt_p, 0)} ir {num(x['LV'], 0)}{NB}€/MWh)")
        else:
            z = next((z for z in ("SE4", "PL") if x.get(f"i_{z.lower()}", 0) >= 0.5 * n and z in x and float(x[z]) < lt_p - 10), None)
            if z:
                expl = (f"jungtis iš {ZN[z][1]} buvo pilnai apkrauta, todėl pigesnė {ZN[z][1]} elektra ({num(x[z], 0)}{NB}€/MWh) "
                        f"Lietuvos kainos daugiau nemažino")
            else:
                z = next((z for z in ("SE4", "PL", "LV") if near(z)), None)
                if z:
                    expl = f"Lietuvos kaina buvo artima {ZN[z][1]} ({num(x[z], 0)}{NB}€/MWh) – regione elektra brangesnė, nei rodo modelio veiksniai"
    return [head, f"{lead}: {expl or 'jungtys nebuvo pilnai apkrautos, kaimynų kainos neišsiskyrė, todėl aiškios priežasties duomenyse nematyti'}."]


def spike_reduced(x: dict) -> bool:
    """Jungties pralaidumas šuolio valandą gerokai mažesnis nei gretimomis valandomis."""
    a = x.get("aplink")
    return a is not None and a - x["pralaidumas"] >= max(50, 0.1 * a)


def spike_sentences(inp: Inputs) -> list[str]:
    """Kainos šuolis (Jono pastaba 2026-11-28): valanda, gerokai brangesnė už aplinkines, ir ką tą valandą rodė rinka.
    Rašoma tik tai, ką rodo duomenys: kaimynų kainos, importo jungčių srautai ir pralaidumai, vartojimas ir vėjas."""
    if LANG == "en":
        return en().spike_sentences(inp)
    out = []
    for e in (inp.sit or {}).get("šuoliai") or []:
        p = float(e["kaina"])
        k = e.get("kartai")
        rel = (f"{num(k)}{NB}karto daugiau nei gretimomis valandomis" if k else "gerokai daugiau nei gretimomis valandomis") \
            + f" (apie {num(e['aplink'], 0)}{NB}€/MWh)"
        if int(e["iki"]) - int(e["nuo"]) > 1:
            out.append(f"{e['nuo']}–{e['iki']}{NB}val. kaina šoktelėjo: brangiausia {hours_label(int(e['val']))} – {num(p)}{NB}€/MWh, {rel}.")
        else:
            out.append(f"{hours_label(int(e['val']))} kaina šoktelėjo iki {num(p)}{NB}€/MWh – {rel}.")
        # vartojimas ir vėjas – tik kai tą valandą aiškiai kitokie nei gretimomis valandomis
        ld, wd = e.get("vartojimas") or {}, e.get("vėjas") or {}
        cond = []
        if ld.get("mw") and ld.get("aplink") and ld["mw"] >= 1.08 * ld["aplink"]:
            cond.append(f"išaugo vartojimas ({num(ld['mw'], 0)}{NB}MW, gretimomis valandomis apie {num(ld['aplink'], 0)}{NB}MW)")
        if wd.get("mw") is not None and wd.get("aplink") and wd["aplink"] - wd["mw"] >= 100 and wd["mw"] <= 0.6 * wd["aplink"]:
            cond.append(f"susilpnėjo vėjas ({num(wd['mw'], 0)}{NB}MW, gretimomis valandomis apie {num(wd['aplink'], 0)}{NB}MW)")
        if cond:
            out.append(f"Tą valandą {join_lt(cond)}.")
        lead = "Tuo metu" if cond else "Tą valandą"
        kn = e.get("kaimynai") or {}
        nb = [z for z in ("LV", "SE4", "PL") if z in kn]
        prices = ", ".join(f"{ZN[z][3]} {num(kn[z])}" for z in nb) + f"{NB}€/MWh"
        imp = e.get("importas") or {}
        live = [z for z in ("SE4", "PL", "LV") if z in imp and imp[z]["pralaidumas"] > 20]
        full = [z for z in live if imp[z]["pilna"]]
        regional = [z for z in (e.get("kaimynų_šuoliai") or []) if z in kn]
        same = next((z for z in ("LV", "SE4", "PL", "EE", "FI") if z in kn and abs(float(kn[z]) - p) <= 1), None)
        if regional:
            # šuolis ir kaimynėse: tos pačios kainos šalys – kartu
            eq = [z for z in regional if abs(float(kn[z]) - p) <= 1]
            grp = {}
            for z in regional:
                if z not in eq:
                    grp.setdefault(round(float(kn[z]), 1), []).append(z)
            parts = [f"{join_lt([ZN[z][3] for z in eq])} – taip pat {num(p)}{NB}€/MWh"] if eq else []
            oth = [f"{join_lt([ZN[z][3] for z in zs])} – {num(v)}" for v, zs in grp.items()]
            if oth:
                oth[-1] += f"{NB}€/MWh"
            out.append("Šuolis buvo ir kaimynėse: " + ", ".join(parts + oth) + ".")
        elif live and full == live and nb and p > max(float(kn[z]) for z in nb) + 20:
            # visos importo jungtys pilnos – Lietuvos kaina atsiskyrė nuo kaimynų
            plain = [f"iš {ZN[z][1]} {num(imp[z]['srautas'], 0)}{NB}MW" for z in full if not spike_reduced(imp[z])]
            bits = []
            for z in [z for z in full if spike_reduced(imp[z])]:
                x = imp[z]
                t = f"iš {ZN[z][1]} – tik {num(x['srautas'], 0)}{NB}MW" + (", mažiausiai per parą" if x.get("paros_min") else "")
                extra = [f"gretimomis valandomis apie {num(x['aplink'], 0)}{NB}MW"]
                nom = x.get("nominalas")
                if nom and float(nom) - x["pralaidumas"] >= 0.15 * float(nom):
                    extra.append(f"įprastai {num(nom, 0)}{NB}MW")
                bits.append(t + f" ({', '.join(extra)})")
            lines = (", ".join(plain) + ", o " + ", o ".join(bits)) if plain and bits else ", o ".join(bits) if bits else join_lt(plain)
            out.append(f"{lead} visos importo jungtys buvo pilnos: {lines}.")
            much = "gerokai " if max(float(kn[z]) for z in nb) <= 0.7 * p else ""
            out.append(f"Todėl kainą lėmė vietinės elektrinės, o kaimynėse elektra kainavo {much}mažiau: {prices}.")
        else:
            if full and full != live:
                t = f"{lead} pilna buvo tik jungtis {join_lt([f'iš {ZN[z][1]}' for z in full])}" if len(full) == 1 \
                    else f"{lead} pilnos buvo tik jungtys {join_lt([f'iš {ZN[z][1]}' for z in full])}"
            elif full:
                t = f"{lead} visos importo jungtys buvo pilnos"
            elif live:
                t = f"{lead} importo jungtys nebuvo pilnos"
            else:
                t = ""
            if nb:
                t = (t + ", o kaimynėse" if t else f"{lead} kaimynėse") + f" elektra kainavo: {prices}"
            if t:
                out.append(t + ".")
            out.append(f"Lietuvos kaina tą valandą sutapo su {ZN[same][1]}." if same else "Aiškios šuolio priežasties duomenyse nematyti.")
    return out


def energy_paragraphs(inp: Inputs) -> list[str]:
    """Kas kainą lemia: pagrindinis veiksnys (nuokrypio kryptimi) su skaičiais, priešingi veiksniai, jungtys, šuoliai, „kita“."""
    if LANG == "en":
        return en().energy_paragraphs(inp)
    if not inp.sit:
        h = inp.hours
        i_max, i_min = h.index(max(h)), h.index(min(h))
        return [f"Brangiausia {hours_label(i_max)} ({num(max(h))}{NB}€/MWh), pigiausia {hours_label(i_min)} ({num(min(h))}{NB}€/MWh)."]
    c = contributions(inp)
    k = inp.sit["kaina"]
    diff = float(k["lt"]) - float(k["norma"])
    sign = 1 if diff >= 0 else -1
    drv = {f: c.get(f, 0.0) for f, _ in drivers(inp)}
    thr = max(5.0, 0.06 * sum(abs(v) for v in c.values()))
    ranked = sorted(drv.items(), key=lambda t: -abs(t[1]))
    same = [(f, v) for f, v in ranked if v * sign >= thr]
    opp = [(f, v) for f, v in ranked if v * sign <= -thr]
    trade_known = bool(sum(trade_lines(inp), []))
    P, mentioned = [], set()
    st = k.get("būsena") or ""
    up = max(drv.items(), key=lambda t: t[1], default=None)
    dn = min(drv.items(), key=lambda t: t[1], default=None)
    if st not in PRICE_PHRASE and up and dn and up[1] >= 15 and dn[1] <= -15 and min(up[1], -dn[1]) >= 0.6 * max(up[1], -dn[1]):
        # įprasta kaina, bet stiprūs priešingi veiksniai beveik atsveria vienas kitą
        P.append(f"{cap(reason(inp, up[0], 1, intense=False))} ir {reason(inp, dn[0], -1, intense=False)} šiandien beveik atsveria vienas kitą.")
        P.append(f"Kainą kelia {reason(inp, up[0], 1)} ({sgn(up[1])}{NB}€/MWh): {fact(inp, up[0], 1)}.")
        P.append(f"Kainą mažina {reason(inp, dn[0], -1)} ({sgn(dn[1])}{NB}€/MWh): {fact(inp, dn[0], -1)}.")
        mentioned |= {up[0], dn[0]}
    elif not same:
        P.append("Kainą lemiantys veiksniai šiandien artimi įprastiems.")
    else:
        f0, v0 = same[0]
        verb = "kelia" if sign > 0 else "mažina"
        P.append(f"Kainą labiausiai {verb} {reason(inp, f0, sign)} ({sgn(v0)}{NB}€/MWh): {fact(inp, f0, sign)}.")
        mentioned.add(f0)
        for f, v in same[1:3]:
            if abs(v) >= 0.35 * abs(v0) and not (f == "kaimynai" and trade_known):
                P.append(f"Taip pat {verb} {reason(inp, f, sign, intense=False)} ({sgn(v)}{NB}€/MWh): {fact(inp, f, sign)}.")
                mentioned.add(f)
        for f, v in opp[:2]:
            if f == "kaimynai" and trade_known:
                continue
            bit = "šiek tiek " if abs(v) < 0.4 * abs(v0) else ""
            P.append(f"Kainą {bit}{'mažina' if sign > 0 else 'kelia'} {reason(inp, f, -sign, intense=False)} ({sgn(v)}{NB}€/MWh): {fact(inp, f, -sign)}.")
            mentioned.add(f)
    out = [" ".join(P)]
    t = origin_sentences(inp) + trade_sentences(inp, with_number="kaimynai" not in mentioned)
    if t:
        out.append(" ".join(t))
    sx = spike_sentences(inp)
    if sx:
        out.append(" ".join(sx))
    kx = kita_sentences(inp)
    if kx:
        out.append(" ".join(kx))
    return out


def drivers_note(inp: Inputs) -> str:
    if LANG == "en":
        return en().drivers_note(inp)
    t = "„Kita“ – kainos dalis, kurios šie veiksniai nepaaiškina."
    if (inp.sit or {}).get("dujų_metodas") == "šiandienos sąlygomis":
        t = ("Dujų įtaka – kiek elektra brangesnė dėl dujų ir CO2 kainos šiandienos sąlygomis; kiti veiksniai įvertinti esant įprastai dujų kainai. "
             "Kaimynų rinkos – kaimynų kainos ir tai, ar jungtys jas perduoda. " + t)
    return t


def energy_story(inp: Inputs) -> str:
    return " ".join(energy_paragraphs(inp))


def trade_highlight(inp: Inputs) -> str:
    """Vienas sakinys apžvalgai: jungtys, pilnai išnaudotos prekybai su gerokai brangesne ar pigesne kaimyne."""
    kn = inp.sit.get("kaimynai") or {}
    lt_p = float(inp.sit["kaina"]["lt"])
    exp, imp = trade_lines(inp)
    dear = [z for z in exp if float(kn.get(z, 0)) >= 1.3 * lt_p + 10]
    cheap = [z for z in imp if float(kn.get(z, 1e9)) <= 0.77 * lt_p - 10]
    names = lambda zs: " ir ".join(IC_LINES[z][1] for z in zs)
    if dear:
        one = len(dear) == 1
        return (f"{names(dear)} pilnai {'išnaudota' if one else 'išnaudotos'} eksportui į {'brangesnę' if one else 'brangesnes'} "
                + join_lt([f"{ZN[z][2]} ({num(kn[z], 0)}{NB}€/MWh)" for z in dear]) + ".")
    if cheap:
        one = len(cheap) == 1
        return (f"{names(cheap)} pilnai {'išnaudota' if one else 'išnaudotos'} importui iš {'pigesnės' if one else 'pigesnių'} "
                + join_lt([f"{ZN[z][1]} ({num(kn[z], 0)}{NB}€/MWh)" for z in cheap]) + ".")
    return ""


def energy_overview(inp: Inputs) -> str:
    if LANG == "en":
        return en().energy_overview(inp)
    p = inp.price
    if inp.sit:
        st = inp.sit["kaina"]["būsena"]
        head = f"<b>{num(p)}{NB}€/MWh</b> – " + (PRICE_PHRASE.get(st) or "įprasta kaina šiam metų laikui") + "."
        k = inp.sit["kaina"]
        sign = 1 if float(k["lt"]) - float(k["norma"]) >= 0 else -1
        c = {f: contributions(inp).get(f, 0.0) for f, _ in drivers(inp)}
        up = max(c.items(), key=lambda t: t[1], default=None)
        dn = min(c.items(), key=lambda t: t[1], default=None)
        if st not in PRICE_PHRASE and up and dn and up[1] >= 15 and dn[1] <= -15 and min(up[1], -dn[1]) >= 0.6 * max(up[1], -dn[1]):
            txt = (f" {cap(e(reason(inp, up[0], 1)))} ({sgn(up[1])}{NB}€/MWh) ir {e(reason(inp, dn[0], -1))} ({sgn(dn[1])}{NB}€/MWh) "
                   f"beveik atsveria vienas kitą.")
        else:
            main = up if sign > 0 else dn
            cnt = dn if sign > 0 else up
            parts = []
            if main and main[1] * sign >= 5:
                parts.append(f"labiausiai {'kelia' if sign > 0 else 'mažina'} {e(reason(inp, main[0], sign))} ({sgn(main[1])}{NB}€/MWh)")
            if cnt and -cnt[1] * sign >= 5:
                bit = "šiek tiek " if main and abs(cnt[1]) < 0.4 * abs(main[1]) else ""
                parts.append(f"{bit}{'mažina' if sign > 0 else 'kelia'} {e(reason(inp, cnt[0], -sign, intense=False))} ({sgn(cnt[1])}{NB}€/MWh)")
            txt = (" Kainą " + ", ".join(parts) + ".") if parts else ""
        th = trade_highlight(inp)
        return head + txt + (" " + e(th) if th else "")
    h = inp.hours
    return f"<b>{num(p)}{NB}€/MWh</b> paros vidurkis; brangiausia {hours_label(h.index(max(h)))} ({num(max(h))}{NB}€/MWh)."


# ─── kainos kreivė (tamsus fonas) ────────────────────────────────────────────

def nice_scale(lo: float, hi: float):
    top = max(hi, 1.0)
    step = 100 if top > 260 else 50 if top > 110 else 25 if top > 50 else 10
    vmax = math.ceil(top * 1.06 / step) * step
    vmin = 0 if lo >= 0 else math.floor(lo * 1.06 / step) * step
    return vmin, vmax, step


def curve_svg(hours: list[float], band, avg: float, wide: bool, aria: str) -> str:
    if wide:
        W, H, x0, x1, yb, yt, fs, fl, ticks = 1000, 330, 62, 880, 292, 34, 13, 14, range(0, 25, 3)
    else:
        W, H, x0, x1, yb, yt, fs, fl, ticks = 360, 250, 36, 284, 214, 24, 11, 12, range(0, 25, 6)
    lo = min(hours + ([band[0]] if band else []))
    hi = max(hours + ([band[1]] if band else []))
    vmin, vmax, step = nice_scale(lo, hi)
    X = lambda h: x0 + h * (x1 - x0) / 24
    Y = lambda v: yb - (v - vmin) * (yb - yt) / (vmax - vmin)
    out = [f'<svg{" class=\"mr-wide\"" if wide else " class=\"mr-narrow\""} viewBox="0 0 {W} {H}" role="img" aria-label="{ea(aria)}">']
    out.append(f'<rect x="{x0}" y="{yt - 8}" width="{x1 - x0}" height="{yb - yt + 8}" fill="{D_BG}" fill-opacity="0.6"/>')
    if band:
        out.append(f'<rect x="{x0}" y="{Y(band[1]):.1f}" width="{x1 - x0}" height="{Y(band[0]) - Y(band[1]):.1f}" fill="#FFFFFF" fill-opacity="0.12"/>')
    v = vmin
    grid = []
    while v <= vmax + 1e-9:
        if v != 0:
            grid.append(f'<line x1="{x0}" y1="{Y(v):.1f}" x2="{x1}" y2="{Y(v):.1f}"/>')
        v += step
    out.append(f'<g stroke="#FFFFFF" stroke-opacity="0.12" stroke-width="1">{"".join(grid)}</g>')
    out.append(f'<line x1="{x0}" y1="{Y(0):.1f}" x2="{x1}" y2="{Y(0):.1f}" stroke="{D_MUTED}" stroke-opacity="0.7" stroke-width="1"/>')
    out.append(f'<line x1="{x0}" y1="{Y(avg):.1f}" x2="{x1}" y2="{Y(avg):.1f}" stroke="{D_MUTED}" stroke-width="1" stroke-dasharray="4 4"/>')
    d = f"M{X(0):.1f} {Y(hours[0]):.1f}"
    for h in range(24):
        d += f" H{X(h + 1):.1f}"
        if h < 23:
            d += f" V{Y(hours[h + 1]):.1f}"
    out.append(f'<path d="{d}" fill="none" stroke="{D_INK}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    i_max, i_min = hours.index(max(hours)), hours.index(min(hours))
    labs = []
    for i, above in ((i_max, True), (i_min, False)):
        cx, cy = X(i + 0.5), Y(hours[i])
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{D_INK}" stroke="{D_BG}" stroke-width="2"/>')
        ty = cy - 10 if above else (cy + fl + 8 if cy + fl + 8 < yb - 2 else cy - 10)
        anchor = "middle"
        if cx > x1 - 40:
            anchor, cx = "end", cx + 4
        elif cx < x0 + 40:
            anchor, cx = "start", cx - 4
        labs.append(f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="{anchor}">{num(hours[i])}</text>')
    lx = x1 + 8
    y_avg = Y(avg) + 4
    labs.append(f'<text x="{lx}" y="{y_avg:.1f}">{tr("vid.", "avg.")} {num(avg)}</text>')
    out.append(f'<g font-family="IBM Plex Mono, monospace" font-size="{fl}" font-weight="500" fill="{D_INK}">{"".join(labs)}</g>')
    side = []
    if band:
        yb1 = (Y(band[0]) + Y(band[1])) / 2 - 2
        if abs(yb1 - y_avg) < fs * 2.4:
            yb1 = y_avg + fs * 2.4 if yb1 >= y_avg else y_avg - fs * 3.4
        side.append(f'<text x="{lx}" y="{yb1:.1f}">{tr("įprasta", "normal")}</text><text x="{lx}" y="{yb1 + fs + 3:.1f}">{num(band[0], 0)}–{num(band[1], 0)}</text>')
    v = vmin
    while v <= vmax + 1e-9:
        side.append(f'<text x="{x0 - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{num(v, 0)}</text>')
        v += step
    for t in ticks:
        anchor = "start" if t == 0 else "end" if t == 24 else "middle"
        side.append(f'<text x="{X(t):.1f}" y="{yb + fs + 9}" text-anchor="{anchor}">{tr("0 val.", "0 h") if t == 0 else t}</text>')
    out.append(f'<g font-family="IBM Plex Mono, monospace" font-size="{fs}" fill="{D_MUTED}">{"".join(side)}</g>')
    out.append("</svg>")
    return "\n".join(out)


# ─── rinkos žemėlapis ────────────────────────────────────────────────────────

def _hit(ring, p, q):
    best = None
    for a, b in zip(ring, ring[1:] + ring[:1]):
        d = (q[0] - p[0]) * (b[1] - a[1]) - (q[1] - p[1]) * (b[0] - a[0])
        if abs(d) < 1e-9:
            continue
        t = ((a[0] - p[0]) * (b[1] - a[1]) - (a[1] - p[1]) * (b[0] - a[0])) / d
        u = ((a[0] - p[0]) * (q[1] - p[1]) - (a[1] - p[1]) * (q[0] - p[0])) / d
        if 0 <= t <= 1 and 0 <= u <= 1 and (best is None or t < best):
            best = t
    return [p[0] + best * (q[0] - p[0]), p[1] + best * (q[1] - p[1])]


def _back(p, q, px):
    L = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5
    return [p[0] + (q[0] - p[0]) * px / L, p[1] + (q[1] - p[1]) * px / L]


def _smooth(pts):
    f = lambda v: f"{v:.1f}"
    d = f"M{f(pts[0][0])} {f(pts[0][1])}"
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
        c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
        c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
        d += f"C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(p2[0])} {f(p2[1])}"
    return d


def map_svg(inp: Inputs, wide: bool) -> str:
    s = inp.sit
    geo = open(os.path.join(RES, "zemelapio-pagrindas.svg.txt"), encoding="utf-8").read().strip()
    G = json.load(open(os.path.join(RES, "trasos.json"), encoding="utf-8"))
    ring, P = G["ltRing"], G["pts"]
    suf = "w" if wide else "n"
    m = s["mainai"]
    se, pl, lv = m["SE4"]["mw"], m["PL"]["mw"], m["LV"]["mw"]
    tot, share = m["iš_viso"]["mw"], m["iš_viso"]["proc_vartojimo"]
    ar_big, ar_small = f"url(#mr-rod-{suf})", f"url(#mr-rodm-{suf})"
    mk = lambda v, small=False: f' marker-end="{ar_small if small else ar_big}"' if abs(v) >= 5 else ""

    nb = G["routes"]["nordbalt"]
    coast = _hit(ring, nb[0], nb[1])
    nb_pts = [_back(coast, nb[1], 2)] + nb[1:]
    if se > 0:
        nb_pts = nb_pts[::-1]
    lp = G["routes"]["litpol"]
    k = next(i for i in range(2, len(lp) - 1) if lp[i + 1][0] < 495)
    cross = _hit(ring, lp[k], lp[k + 1])
    lp_in = lp[: k + 1] + [cross]
    lp_out = [_back(cross, lp[k + 1], 1.5)] + lp[k + 1:]
    if pl > 0:
        lp_out = lp_out[::-1]
    hub = [548.0, 190.0]
    fan = []
    for lvp, ltp in (("grobina", "darbenai"), ("viskali", "musa"), ("aizkraukle", "panevezys"), ("liksna", "ignalina")):
        x = _hit(ring, P[lvp], P[ltp])
        end = _back(x, P[lvp], 3.5)
        if lv >= 0:
            fan.append(f'<path d="M{hub[0]:.1f} {hub[1]:.1f}Q{P[lvp][0]:.1f} {P[lvp][1]:.1f} {end[0]:.1f} {end[1]:.1f}"{mk(lv, True)}/>')
        else:
            tip = _back(P[lvp], end, 6)
            fan.append(f'<path d="M{end[0]:.1f} {end[1]:.1f}L{tip[0]:.1f} {tip[1]:.1f}"{mk(lv, True)}/>')
    vb = "0 0 760 570" if wide else "262 96 448 448"
    names = tr({"SE4": "Švedija (SE4)", "LV": "Latvija", "PL": "Lenkija"}, {"SE4": "Sweden (SE4)", "LV": "Latvia", "PL": "Poland"})
    lt_name = tr("Lietuva", "Lithuania")
    kn = s["kaimynai"]
    lt_price = float(s["kaina"]["lt"])

    def flow_words(code, v):
        if abs(v) < 5:
            return f"{names[code]} – " + tr("prekybos srauto beveik nėra", "almost no trade flow")
        if LANG == "en":
            z = {"SE4": "Sweden", "LV": "Latvia", "PL": "Poland"}[code]
            frm, to = (f"from {z}", "to Lithuania") if v > 0 else ("from Lithuania", f"to {z}")
        else:
            frm, to = ("iš " + {"SE4": "Švedijos", "LV": "Latvijos", "PL": "Lenkijos"}[code], "į Lietuvą") if v > 0 else \
                ("iš Lietuvos", "į " + {"SE4": "Švediją", "LV": "Latviją", "PL": "Lenkiją"}[code])
        return f"{frm} {to} {num(abs(v), 0)} MW"
    aria = (tr("Rinkos žemėlapis. Paros vidurkiai: ", "Market map. Daily averages: ")
            + f"{lt_name} {num(lt_price)} €/MWh, {names['SE4']} {num(kn['SE4'])}, "
            f"{names['LV']} {num(kn['LV'])}, {names['PL']} {num(kn['PL'])}. " + tr("Srautai: ", "Flows: ") +
            ", ".join(flow_words(c, v) for c, v in (("LV", lv), ("SE4", se), ("PL", pl))) + ".")
    o = [f'<svg class="{"mr-wide" if wide else "mr-narrow"}" viewBox="{vb}" role="img" aria-label="{ea(aria)}">', geo]
    o.append('<g fill="none" stroke-linecap="round" stroke-linejoin="round">')
    o.append(f'<defs><marker id="mr-rod-{suf}" orient="auto" markerUnits="userSpaceOnUse" markerWidth="13" markerHeight="13" refX="4" refY="6" overflow="visible"><path d="M0 0 L12 6 L0 12 Z" fill="{D_INK}" stroke="none"/></marker>'
             f'<marker id="mr-rodm-{suf}" orient="auto" markerUnits="userSpaceOnUse" markerWidth="9" markerHeight="9" refX="3" refY="4.5" overflow="visible"><path d="M0 0 L9 4.5 L0 9 Z" fill="{D_INK}" stroke="none"/></marker></defs>')
    o.append(f'<path d="{_smooth(nb_pts)}" stroke="{D_INK}" stroke-width="3"{mk(se)}/>')
    o.append(f'<path d="{_smooth(lp_in)}" stroke="{D_BG}" stroke-width="3"/>')
    o.append(f'<path d="{_smooth(lp_out)}" stroke="{D_INK}" stroke-width="3"{mk(pl)}/>')
    o.append(f'<g stroke="{D_INK}" stroke-width="2">{"".join(fan)}</g>')
    if lv >= 0:
        o.append(f'<circle cx="{hub[0]}" cy="{hub[1]}" r="4.5" fill="{D_INK}" stroke="{D_BG}" stroke-width="2"/>')
    o.append(f'<circle cx="{coast[0]:.1f}" cy="{coast[1]:.1f}" r="4" fill="{D_BG}" stroke="{D_INK}" stroke-width="2"/>')
    o.append(f'<circle cx="{lp[0][0]}" cy="{lp[0][1]}" r="4" fill="{D_INK}" stroke="{D_BG}" stroke-width="2"/>')
    o.append("</g>")
    if wide:
        pos = {"SE4": (16, 120), "LV": (612, 134), "PL": (250, 496)}
        o.append(f'<g font-family="IBM Plex Mono, monospace" font-size="13" fill="{D_MUTED}">' + "".join(
            f'<text x="{x}" y="{y}">{names[c]}</text><text x="{x}" y="{y + 25}"><tspan font-family="Barlow, sans-serif" font-size="21" font-weight="600" fill="{D_INK}">{num(kn[c])}</tspan><tspan dx="5">€/MWh</tspan></text>'
            for c, (x, y) in pos.items()) + "</g>")
        o.append(f'<g font-family="Barlow, sans-serif" font-size="17" font-weight="600" fill="{D_INK}">'
                 f'<text x="256" y="267" text-anchor="middle">{num(abs(se), 0)} MW</text>'
                 f'<text x="538" y="175" text-anchor="end">{num(abs(lv), 0)} MW</text>'
                 f'<text x="436" y="453" text-anchor="end">{num(abs(pl), 0)} MW</text></g>')
        lines = [f"{tr('vėjas', 'wind')} {num(s['vėjas']['mw'], 0)} MW · {tr('saulė', 'solar')} {num(s['saulė']['mw'], 0)} MW"]
        kg = s.get("kita_gamyba")
        if kg and _hours_span(kg.get("valandos")) >= 12:
            lines.append(f"{tr('kita gamyba', 'other generation')} {num(kg['mw'], 0)} MW")
        lines.append(f"{tr('importas', 'import') if tot >= 0 else tr('eksportas', 'export')} {num(abs(tot), 0)} MW · {abs(share)}{tr(NB, '')}%")
        o.append(f'<g text-anchor="middle" fill="{D_BG}"><text x="549" y="264" font-family="IBM Plex Mono, monospace" font-size="13" fill="#3B4A68">{lt_name}</text>'
                 f'<text x="549" y="300"><tspan font-family="Barlow, sans-serif" font-size="36" font-weight="600">{num(lt_price)}</tspan><tspan font-family="IBM Plex Mono, monospace" font-size="13" dx="6">€/MWh</tspan></text>'
                 f'<g font-family="Open Sans, sans-serif" font-size="13" font-weight="600">' +
                 "".join(f'<text x="549" y="{323 + 19 * i}">{t}</text>' for i, t in enumerate(lines)) + "</g></g>")
    else:
        pos = {"SE4": (272, 214), "LV": (590, 124), "PL": (272, 500)}
        o.append(f'<g font-family="IBM Plex Mono, monospace" font-size="17" fill="{D_MUTED}">' + "".join(
            f'<text x="{x}" y="{y}">{names[c]}</text><text x="{x}" y="{y + 32}"><tspan font-family="Barlow, sans-serif" font-size="28" font-weight="600" fill="{D_INK}">{num(kn[c])}</tspan></text>'
            for c, (x, y) in pos.items()) + "</g>")
        o.append(f'<g font-family="Barlow, sans-serif" font-size="22" font-weight="600" fill="{D_INK}">'
                 f'<text x="272" y="322" text-anchor="start">{num(abs(se), 0)} MW</text>'
                 f'<text x="538" y="170" text-anchor="end">{num(abs(lv), 0)} MW</text>'
                 f'<text x="436" y="450" text-anchor="end">{num(abs(pl), 0)} MW</text></g>')
        o.append(f'<g text-anchor="middle" fill="{D_BG}"><text x="549" y="264" font-family="IBM Plex Mono, monospace" font-size="17" fill="#3B4A68">{lt_name}</text>'
                 f'<text x="549" y="310"><tspan font-family="Barlow, sans-serif" font-size="46" font-weight="600">{num(lt_price)}</tspan><tspan font-family="IBM Plex Mono, monospace" font-size="17" dx="6">€/MWh</tspan></text>'
                 f'<g font-family="Open Sans, sans-serif" font-size="15" font-weight="600">'
                 f'<text x="549" y="335">{tr("vėjas", "wind")} {num(s["vėjas"]["mw"], 0)} MW · {tr("saulė", "solar")} {num(s["saulė"]["mw"], 0)} MW</text>'
                 f'<text x="549" y="357">{tr("importas", "import") if tot >= 0 else tr("eksportas", "export")} {num(abs(tot), 0)} MW · {abs(share)}{tr(NB, "")}%</text></g></g>')
    o.append("</svg>")
    return "\n".join(o)


def _hours_span(v) -> int:
    try:
        a, b = str(v).split("–")
        return int(b) - int(a)
    except Exception:
        return 0


# ─── fragmentas svetainei ────────────────────────────────────────────────────

def overview_rows(inp: Inputs) -> list[tuple[str, str]]:
    rows = []
    if inp.price is not None:
        rows.append((tr("Elektra", "Electricity"), energy_overview(inp)))
    if today_items(inp):
        rows.append((tr("Šiandien", "Today"), e(today_overview(inp))))
    if recap(inp):
        rows.append((e(recap(inp)["tema"]), e(recap(inp)["santrauka"] + ".")))
    if inp.grants and DAILY_SLOW:
        rows.append(("Paramos", e(grants_overview(inp))))
    if inp.legal and DAILY_SLOW:
        rows.append(("Teisės aktai", e(legal_overview(inp))))
    if inp.news:
        rows.append((tr("Naujienos", "News"), e(news_overview(inp))))
    return rows


def block_overview(inp: Inputs) -> str:
    rows = overview_rows(inp)
    if not rows:
        return ""
    li = "\n".join(f'<li class="mr-sip-row"><span class="mr-sip-topic">{t}</span><span class="mr-sip-text">{x}</span></li>' for t, x in rows)
    return f'<section class="mr-block mr-lead">\n<h2 class="mr-h">{tr("Apžvalga", "Overview")}</h2>\n<ul class="mr-sip">\n{li}\n</ul>\n</section>'


BESS_VAL = 2              # kaupiklio trukmė, val.: vienas įkrovimo ir iškrovimo ciklas per parą


def bess_cycle(h: list[float], n: int = BESS_VAL) -> tuple[float, int, int, float, float] | None:
    """Pelningiausias vienas ciklas per parą (pirma įkraunama, paskui iškraunama): (skirtumas, įkrovimo ir iškrovimo pradžios val.,
    pirkimo ir pardavimo kaina). Nuostoliai neįskaičiuoti."""
    m = [sum(h[i:i + n]) / n for i in range(len(h) - n + 1)]
    pairs = [(m[j] - m[i], i, j, m[i], m[j]) for i in range(len(m)) for j in range(i + n, len(m))]
    return max(pairs, default=None)


def owner_cards(inp: Inputs) -> list[tuple[str, str, str, str]]:
    """Kortelės gamintojams ir kaupikliams (pavadinimas, reikšmė, vienetai, pastaba) – skyriaus pradžioje (Jono pastaba 2026-12-31:
    perkelta iš „Pasaulio rinkų“ pabaigos). Skaičiuojama iš tų pačių valandinių kainų, kurios rodomos grafike."""
    if not inp.hours:
        return []
    h, avg = inp.hours, sum(inp.hours) / len(inp.hours)
    out = []
    lt = ((inp.world or {}).get("rodikliai") or {}).get("lt_elektra") or {}
    wk = lt.get("vidurkis_7d") if lt.get("data") == inp.day.isoformat() else None
    if wk is not None:
        dlt = avg - float(wk)
        out.append((tr("7 dienų vidurkis", "7-day average"), num(float(wk)), "€/MWh",
                    tr(f"šiandien {num(abs(dlt))}{NB}€/MWh {'daugiau' if dlt >= 0 else 'mažiau'}", f"today {num(abs(dlt))}{NB}€/MWh {'higher' if dlt >= 0 else 'lower'}")))
    got = (inp.sit or {}).get("gamintojų_kaina") or {}
    for key, name in (("vėjas", tr("Vėjo parkams", "Wind farms")), ("saulė", tr("Saulės parkams", "Solar farms"))):
        if got.get(key) is not None and avg > 0:
            out.append((name, num(float(got[key])), "€/MWh", tr(f"{num(100 * float(got[key]) / avg, 0)}{NB}% paros vidurkio", f"{num(100 * float(got[key]) / avg, 0)}% of the daily average")))
    c = bess_cycle(h)
    if c:
        gain, i, j, buy, sell = c
        span = lambda k: tr(f"{k}–{k + BESS_VAL}{NB}val.", f"{k:02d}:00–{k + BESS_VAL:02d}:00")
        note = (tr(f"įkrauti {span(i)} ({num(buy)}), iškrauti {span(j)} ({num(sell)})", f"charge {span(i)} ({num(buy)}), discharge {span(j)} ({num(sell)})")
                if gain >= 1 else tr("vienas ciklas šiandien neapsimoka", "one cycle does not pay off today"))
        out.append((tr(f"Kaupikliams ({BESS_VAL}{NB}val.)", f"Storage ({BESS_VAL}{NB}h)"), num(max(gain, 0.0)), "€/MWh", note))
    return out


def block_energy(inp: Inputs) -> str:
    d = inp.day
    o = ['<section class="mr-block" id="mr-elektra">', f'<h2 class="mr-h">{tr("Elektros rinka", "Electricity market")}</h2>',
         f'<p class="mr-sub">{weekday_name(d)}, {day_short(d)} · ' + tr("Lietuvos prekybos zona · kitos paros rinka",
                                                                        "Lithuanian bidding zone · day-ahead market") + '</p>',
         f'<p class="mr-headline">{e(energy_headline(inp))}</p>'] + [f'<p class="mr-text">{e(t)}</p>' for t in energy_paragraphs(inp)]
    own = owner_cards(inp)
    if own:
        o.append(f'<h3 class="mr-h3">{tr("Gamintojams ir kaupikliams", "For producers and storage")}</h3>')
        if any(l == tr("Vėjo parkams", "Wind farms") for l, *_ in own):
            o.append(f'<p class="mr-sub">{tr("parkams – vidutinė kaina pagal gamybos prognozę, kaupikliams – vieno ciklo kainų skirtumas", "farms – average price weighted by forecast output, storage – price spread of one cycle")}</p>')
        o.append('<div class="mr-kpis">\n' + "\n".join(_kpi(l, v, u, e(n)) for l, v, u, n in own) + "\n</div>")
    s = inp.sit
    if s:
        o.append('<div class="mr-pair">')
        o.append('<figure class="mr-fig mr-fig-map mr-fig-dark">\n<figcaption class="mr-cap">'
                 + tr("Rinkos žemėlapis: paros vidurkiai, €/MWh, ir prekybos srautai, MW",
                      "Market map: daily averages, €/MWh, and trade flows, MW") + '</figcaption>')
        o.append(map_svg(inp, True))
        o.append(map_svg(inp, False))
        o.append("</figure>")
        c = contributions(inp)
        items = sorted([(c.get(k, 0.0), k, name) for k, name in drivers(inp)], key=lambda t: -t[0]) + [(c.get("kita", 0.0), "kita", other_name())]
        li = []
        for v, key, name in items:
            r = round(v)
            cls = "mr-other" if key == "kita" or r == 0 else ("mr-raise" if r > 0 else "mr-lower")
            li.append(f'<li class="mr-driver {cls}" data-value="{r}"><span class="mr-driver-name">{name}</span><span class="mr-driver-val">{sgn(r)}</span></li>')
        k = s["kaina"]
        o.append('<div class="mr-drivers">\n<h3 class="mr-h3">' + tr("Kas lemia kainą", "What drives the price") + '</h3>\n<p class="mr-sub">'
                 + tr("nuokrypis nuo kainos įprastomis sąlygomis, €/MWh", "deviation from the price under normal conditions, €/MWh") + '</p>')
        o.append('<ul class="mr-driver-list">\n' + "\n".join(li) + "\n</ul>")
        o.append(f'<p class="mr-driver-total">{tr("įprastomis sąlygomis", "normal conditions")} <b>{num(k["norma"], 0)}</b> → {tr("šiandien", "today")} <b>{num(k["lt"])}</b> '
                 f'<span class="mr-delta">{sgn(float(k["lt"]) - float(k["norma"]))}</span></p>')
        o.append(f'<p class="mr-keys"><span class="mr-key mr-raise">{tr("kelia kainą", "raises the price")}</span><span class="mr-key mr-lower">{tr("mažina kainą", "lowers the price")}</span>'
                 f'<span class="mr-key mr-other">{tr("kita", "other")}</span></p>')
        o.append(f'<p class="mr-note">{e(drivers_note(inp))}</p>\n</div>\n</div>')
        o.append(f'<h3 class="mr-h3">{tr("Sąlygos šiandien", "Conditions today")}</h3>')
        kp = []
        for key, lbl, val, unit, norm, state in conditions(inp):
            if key == "jungtys":
                cd = float((s.get("sąlygos") or {}).get("cap_def") or 0)
                lbl_cap = tr("Pralaidumų ribojimas", "Capacity restriction")
                if caps_known(inp):
                    kp.append(_kpi(lbl_cap, num(cd, 0), "MW", lines_note(inp) or (tr("importo pralaidumai neriboti", "import capacity not restricted") if cd < 1
                                                                                  else tr("trūksta iki įprasto importo pralaidumo", "short of normal import capacity"))))
                else:
                    kp.append(_kpi(lbl_cap, "–", "", tr("pralaidumų duomenys negauti", "capacity data not received")))
            else:
                kp.append(_kpi(lbl, val, unit, f"{norm} · {state}"))
        o.append('<div class="mr-kpis">\n' + "\n".join(kp) + "\n</div>")
        if inp.outages:
            o.append(f'<h3 class="mr-h3">{tr("Elektrinių neprieinamumai", "Power plant unavailability")}</h3>')
            o.append(f'<p class="mr-sub">{tr("Baltijos šalys, paros vidurkis", "Baltic states, daily average")} · {e(outage_countries(inp))}{NB}MW</p>')
            o.append('<div class="mr-kpis">\n' + "\n".join(_kpi(l, num(v, 0), "MW", e(n)) for l, v, n in outage_cards(inp)) + "\n</div>")
            named = outage_names(inp, lambda u, t: f'<a href="{ea(clean_url(u))}">{t}</a>')
            if named:
                o.append(f'<p class="mr-text">{named}</p>')
    if inp.hours:
        h = inp.hours
        band = s["kaina"]["intervalas"] if s else None
        avg = sum(h) / 24
        aria = (tr(f"Valandinės elektros kainos Lietuvoje {day_short(d)}: nuo {num(min(h))} iki {num(max(h))} €/MWh, paros vidurkis {num(avg)} €/MWh",
                   f"Hourly electricity prices in Lithuania on {day_short(d)}: from {num(min(h))} to {num(max(h))} €/MWh, daily average {num(avg)} €/MWh")
                + (tr(f", įprasta {num(band[0], 0)}–{num(band[1], 0)} €/MWh", f", normal {num(band[0], 0)}–{num(band[1], 0)} €/MWh") if band else ""))
        o.append('<figure class="mr-fig mr-fig-curve mr-fig-dark">\n<figcaption class="mr-cap">'
                 + tr("Kaina per parą: valandinės kainos, €/MWh, Lietuvos laiku", "Price through the day: hourly prices, €/MWh, Lithuanian time")
                 + (tr(", pilka juosta – įprastas lygis", ", grey band – normal level") if band else "") + "</figcaption>")
        o.append(curve_svg(h, band, avg, True, aria))
        o.append(curve_svg(h, band, avg, False, aria))
        o.append("</figure>")
    note = (tr("Vėjas, saulė ir vartojimas – kitos paros prognozės; srautai – kitos paros prekybos grafikai; importo dalis – nuo vartojimo. ",
               "Wind, solar and consumption are day-ahead forecasts; flows are day-ahead trade schedules; the import share is relative to consumption. ")
            if s else tr("Veiksnių šiandien apskaičiuoti nepavyko, todėl rodomos tik kainos. ",
                         "The price drivers could not be calculated today, so only prices are shown. "))
    o.append(f'<p class="mr-note">{note}{outage_note(inp) if s and inp.outages else ""}{energy_sources()}</p>')
    o.append("</section>")
    return "\n".join(o)


def energy_sources() -> str:
    return tr("Šaltiniai: ENTSO-E, Elering, EEX, ICE (TTF). Skaičiavimai – MB Enerconsult.",
              "Sources: ENTSO-E, Elering, EEX, ICE (TTF). Calculations by MB Enerconsult.")


def _kpi(label, value, unit, note) -> str:
    v = f'<b class="mr-num">{value}</b>' + (f'<span class="mr-unit">{unit}</span>' if unit else "")
    return (f'<div class="mr-kpi"><span class="mr-kpi-label">{label}</span><span class="mr-kpi-value">{v}</span>'
            f'<span class="mr-kpi-note">{note}</span></div>')


def conditions(inp: Inputs) -> list[tuple[str, str, str, str, str, str]]:
    """(raktas, pavadinimas, reikšmė, vienetai, įprasta – su žodžiu „įprasta“ ar „12 mėn. vidurkis“, būsena)."""
    s = inp.sit
    nrm = lambda v: f"{tr('įprasta', 'normal')} {num(v, 0)}"
    out = [("vartojimas", tr("Vartojimas", "Consumption"), num(s["vartojimas"]["mw"], 0), "MW", nrm(s["vartojimas"]["norma"]), st_txt(s["vartojimas"]["būsena"])),
           ("vėjas", tr("Vėjas", "Wind"), num(s["vėjas"]["mw"], 0), "MW", nrm(s["vėjas"]["norma"]), st_txt(s["vėjas"]["būsena"])),
           ("saulė", tr("Saulė", "Solar"), num(s["saulė"]["mw"], 0), "MW", nrm(s["saulė"]["norma"]), st_txt(s["saulė"]["būsena"]))]
    kg = s.get("kita_gamyba")
    if kg and _hours_span(kg.get("valandos")) >= 12:
        out.append(("kita_gamyba", tr("Kita gamyba", "Other generation"), num(kg["mw"], 0), "MW", nrm(kg["norma"]), st_txt(kg["būsena"])))
    g = s["dujos"]
    out.append(("dujos", tr("Dujos (TTF)", "Gas (TTF)"), num(g["ttf"]), "€/MWh", f"{tr('12 mėn. vidurkis', '12-month average')} {num(g['norma_12mėn'])}",
                st_txt(g["būsena"])))
    cd = float((s.get("sąlygos") or {}).get("cap_def") or 0)
    lbl = tr("Jungtys", "Interconnectors")
    if not caps_known(inp):
        out.append(("jungtys", lbl, tr("nėra duomenų", "no data"), "", "", tr("pralaidumų duomenys negauti", "capacity data not received")))
    else:
        full = bool(sum(lines_full(inp), []))
        val = (tr(f"apribotos {num(cd, 0)}{NB}MW", f"restricted by {num(cd, 0)}{NB}MW") if cd >= 1
               else tr("pilnai apkrautos", "fully loaded") if full else tr("neribojamos", "not restricted"))
        out.append(("jungtys", lbl, val, "", "", lines_note(inp) or (tr("importo pralaidumai į Lietuvą", "import capacity into Lithuania") if cd < 1
                                                                     else tr("trūksta iki įprasto importo pralaidumo", "short of normal import capacity"))))
    return out


# ─── elektrinių neprieinamumai ──────────────────────────────────────────────
# Jono sprendimai 2026-12-30: MW ir įprastas lygis be eurų; skaidyti pagal tipą (kaupikliai, vėjas, saulė, kitos) ir priežastį
# (remontai, neplanuota); be elektrinių pavadinimų; glaustai. Vėjo ir saulės ENTSO-E Baltijos šalims neskelbia – atsiradus, rodoma savaime.

OUT_LV = {"LT": ("Lietuva", "Lithuania"), "LV": ("Latvija", "Latvia"), "EE": ("Estija", "Estonia")}
OUT_KIND = {"kitos": ("Elektrinės", "Power plants"), "kaupikliai": ("Kaupikliai", "Storage"), "vėjas": ("Vėjo parkai", "Wind farms"), "saulė": ("Saulės parkai", "Solar parks")}
OUT_FUEL = {"dujos": ("dujinės", "gas"), "skalūnai": ("skalūnų", "oil shale"), "hidro": ("hidroelektrinės", "hydro"), "anglis": ("anglinės", "coal"),
            "mazutas": ("mazuto", "oil"), "biomasė": ("biomasės", "biomass"), "atliekos": ("atliekų", "waste"), "branduolinės": ("branduolinės", "nuclear"),
            "hidroakumuliacinės": ("hidroakumuliacinės", "pumped storage"), "baterijos": ("baterijos", "batteries"), "kita": ("kitos", "other")}
OUT_LATE_MIN = 50        # MW – nuo tiek rašoma, kad pranešta jau po kitos paros aukciono
# būsena (neprieinamumai.py) → kaip rašoma; Jono prašymas 2026-12-30: prie kiekvieno skaičiaus – ar padidėję, ar sumažėję ir kas įprasta
OUT_STATE = {"gerokai didesnė nei įprasta": ("▲ gerokai padidėję", "▲ well above normal"), "didesnė nei įprasta": ("▲ padidėję", "▲ above normal"),
             "mažesnė nei įprasta": ("▼ sumažėję", "▼ below normal"), "gerokai mažesnė nei įprasta": ("▼ gerokai sumažėję", "▼ well below normal")}


def outage_level(x: dict) -> str:
    """„▲ padidėję (įprasta 300–720)“ arba „įprastas lygis (290–650)“; istorijos nėra – tuščia."""
    iv = x.get("intervalas")
    if not (isinstance(iv, list) and len(iv) == 2):
        return ""
    r = num(iv[0], 0) if iv[0] == iv[1] else f"{num(iv[0], 0)}–{num(iv[1], 0)}"
    if x.get("būsena") in OUT_STATE:
        lt, en = OUT_STATE[x["būsena"]]
        return tr(f"{lt} (įprasta {r})", f"{en} ({r})")
    return tr(f"įprastas lygis ({r})", f"normal ({r})") if x.get("būsena") == "įprasta" else tr(f"įprasta {r}", f"normal {r}")


def outage_countries(inp: Inputs) -> str:
    """„Lietuva 525, Latvija 0, Estija 0“."""
    return ", ".join(f"{tr(*OUT_LV[z])} {num(inp.outages['šalys'][z]['mw'], 0)}" for z in OUT_LV)


def outage_fuel(t: dict) -> str:
    """„dujinės“ arba „dujinės 745, skalūnų 434“."""
    f = [(tr(*OUT_FUEL.get(x, OUT_FUEL["kita"])), round(float(v))) for x, v in (t.get("kuras") or {}).items()]
    return f[0][0] if len(f) == 1 else ", ".join(f"{n} {num(v, 0)}" for n, v in f)


def outage_cards(inp: Inputs, with_total: bool = True) -> list[tuple[str, int, str]]:
    """Kortelės (pavadinimas, MW, „▲ padidėję (įprasta …) · hidroakumuliacinės“): iš viso (svetainėje), tipai, remontai, neplanuoti."""
    ou = inp.outages
    val = lambda x: round(float(x.get("mw") or 0))
    note = lambda *x: " · ".join(y for y in x if y)
    cards = [(tr("Iš viso", "Total"), val(ou["iš_viso"]), outage_level(ou["iš_viso"]))] if with_total else []
    for k, name in OUT_KIND.items():
        if k in ou["tipai"]:
            t = ou["tipai"][k]
            cards.append((tr(*name), val(t), note(outage_level(t), outage_fuel(t))))
    late = round(float(ou.get("po_aukciono") or 0))
    for k, name in (("remontai", ("Remontai", "Maintenance")), ("neplanuoti", ("Neplanuoti", "Unplanned"))):
        x = ou["priežastys"].get(k) or {}
        cards.append((tr(*name), val(x), note(outage_level(x), tr(f"{num(late, 0)}{NB}MW pranešta jau po aukciono", f"{num(late, 0)}{NB}MW announced after the auction")
                                              if k == "neplanuoti" and late >= OUT_LATE_MIN else "")))
    return cards


def outage_caption(inp: Inputs) -> str:
    """Laiško paantraštė: „Baltijos šalys, iš viso 777 MW: ▲ padidėję (įprasta 300–720)“."""
    x = inp.outages["iš_viso"]
    mw, lv = num(x["mw"], 0), outage_level(x)
    return tr(f"Baltijos šalys, iš viso {mw}{NB}MW", f"Baltic states, {mw}{NB}MW in total") + (f": {lv}" if lv else "")


def outage_names(inp: Inputs, link) -> str:
    """Agregatai, apie kurių neprieinamumą yra vieša žinia (HTML): „Iš 970 MW neprieinamos galios 225 MW – Kruonio HAE 4-asis agregatas:
    planinis remontas iki 2027 m. pavasario (LRT, gruodžio 23 d.).“ Kitų pavadinimų duomenyse nėra (neprieinamumai.py). link(adresas, tekstas)."""
    bits = []
    for x in inp.outages.get("agregatai") or []:
        try:
            name, why, end = (str(x.get(k + tr("", "_en")) or "") for k in ("pavadinimas", "priežastis", "pabaiga"))
            src = f"{x['šaltinis']}, {day_short(date.fromisoformat(x['žinios_data']))}"
            mw = round(float(x["mw"]))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if name and why and mw >= 1 and https(x.get("nuoroda")):
            shown = re.sub(r"\b(\d+-\w+)", r'<span style="white-space:nowrap;">\1</span>', e(name))          # „4-asis“ eilutės gale neskaidomas
            bits.append(f"{num(mw, 0)}{NB}MW " + tr("–", "is") + f" {shown}: {e(' '.join(y for y in (why, end) if y))} ({link(x['nuoroda'], e(src))})")
    if not bits:
        return ""
    t = num(inp.outages["iš_viso"]["mw"], 0)
    return tr(f"Iš {t}{NB}MW neprieinamos galios ", f"Of the {t}{NB}MW unavailable, ") + "; ".join(bits) + "."


def outage_note(inp: Inputs) -> str:
    """Kas įskaičiuota ir kas laikoma įprasta – į pastabą po skyriumi."""
    y = inp.outages.get("norma_metai")
    y = f"{y[0]}–{y[1]}" if isinstance(y, list) and len(y) == 2 else ""
    return (tr("Elektrinių neprieinamumai – ENTSO-E paskelbti 100 MW ir didesni pokyčiai", "Power plant unavailability covers changes of 100 MW or more published on ENTSO-E")
            + (tr(f", įprasta – tiek, kiek šiuo metų laiku buvo {y} m.", f"; normal is the level for the time of year in {y}.") if y else ".")
            + tr(" Vėjo ir saulės parkų ENTSO-E Baltijos šalims neskelbia. Poveikis kainai atskirai neskaičiuojamas. ",
                 " ENTSO-E publishes none for Baltic wind and solar parks. The effect on the price is not calculated separately. "))


def news_sorted(inp: Inputs) -> list[dict]:
    items = list(inp.news["naujienos"])
    top = inp.news.get("svarbiausia")
    first = [items[top]] if isinstance(top, int) and 0 <= top < len(items) else []
    rest = [n for i, n in enumerate(items) if not first or i != top]
    rest.sort(key=lambda n: REGIONS.index(n["regionas"]) if n.get("regionas") in REGIONS else 9)
    return first + rest


def news_overview(inp: Inputs) -> str:
    if LANG == "en":
        return en().news_overview(inp)
    items = news_sorted(inp)
    top, rest = items[0], items[1:]
    s = top["pavadinimas"].rstrip(".") + "."
    if rest:
        regs = []
        for n in rest:
            r = REGIONS_ACC.get(n.get("regionas"))
            if r and r not in regs:
                regs.append(r)
        s += f" Dar {len(rest)} {plural(len(rest), 'naujiena', 'naujienos', 'naujienų')}" + (f" apie {join_lt(regs)}." if regs else ".")
    return s


def block_news(inp: Inputs) -> str:
    items = news_sorted(inp)
    srcs = []
    for n in items:
        if n.get("šaltinis") and n["šaltinis"] not in srcs:
            srcs.append(n["šaltinis"])
    cnt = len(items)
    count = tr(f"{cnt} {plural(cnt, 'naujiena', 'naujienos', 'naujienų')} per parą", f"{cnt} {'item' if cnt == 1 else 'items'} in the past 24 hours")
    o = ['<section class="mr-block" id="mr-naujienos">', f'<h2 class="mr-h">{tr("Naujienos", "News")}</h2>',
         f'<p class="mr-sub">{count} · {e(", ".join(srcs))}</p>',
         '<div class="mr-news-list">']
    for n in items:
        sev = SEV.get(n.get("svarba"))
        cls = "mr-news" + (f" mr-sev-{sev}" if sev else "")
        title = e(nf(n, "pavadinimas"))
        if https(n.get("nuoroda")):
            title = f'<a href="{ea(clean_url(n["nuoroda"]))}">{title}</a>'
        o.append(f'<article class="{cls}"><p class="mr-news-meta"><span class="mr-region">{e(region_name(n["regionas"]))}</span>'
                 f'<span class="mr-source">{e(n.get("šaltinis") or "")}</span></p>'
                 f'<h3 class="mr-news-topic">{title}</h3><p class="mr-news-text">{e(nf(n, "santrauka"))}</p></article>')
    o += ["</div>", "</section>"]
    return "\n".join(o)


def world_sections(pr: dict) -> dict:
    """Analizės tekstas pagal antraštes (be jaustukų); angliškai – analizė_md_en."""
    out, cur = {}, None
    for line in (pr.get(tr("analizė_md", "analizė_md_en")) or "").splitlines():
        if line.startswith("### "):
            cur = re.sub(r"[^\w\s,.–-]", "", line[4:]).strip()
            out[cur] = []
        elif cur and line.strip():
            out[cur].append(line.strip())
    return out


def _md_inline(t: str) -> str:
    t = e(t)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def world_chain_svg(pr: dict) -> str | None:
    c = ((pr.get("grandinė") or {}).get("srmc") or {})
    ccgt, old = c.get("ccgt"), c.get("senas")
    lt_el = ((pr.get("rodikliai") or {}).get("lt_elektra") or {}).get("šiandien") or {}
    avg, eve = lt_el.get("vidurkis"), lt_el.get("vakaro_pikas_18_21")
    if not ccgt or not old or avg is None:
        return None
    top = max(old["iš_viso"], avg, eve or 0)
    vmax = math.ceil(top * 1.1 / 50) * 50
    X0, X1 = 250.0, 900.0
    sx = lambda v: X0 + v / vmax * (X1 - X0)
    aria = tr(f"Dujinių elektrinių kintamieji kaštai: nauja {num(ccgt['iš_viso'])}, senesnė {num(old['iš_viso'])} €/MWh; Lietuvos paros vidurkis {num(avg)} €/MWh",
              f"Variable costs of gas-fired plants: new {num(ccgt['iš_viso'])}, older {num(old['iš_viso'])} €/MWh; Lithuanian daily average {num(avg)} €/MWh")
    o = [f'<svg viewBox="0 0 1000 190" role="img" aria-label="{ea(aria)}">']
    grid, labs = [], []
    v = 0
    while v <= vmax + 1e-9:
        grid.append(f'<line x1="{sx(v):.1f}" y1="34" x2="{sx(v):.1f}" y2="148"/>')
        labs.append(f'<text x="{sx(v):.1f}" y="170" text-anchor="middle">{v}</text>')
        v += 50
    o.append(f'<g stroke="#FFFFFF" stroke-opacity="0.1" stroke-width="1">{"".join(grid)}</g>')
    o.append(f'<line x1="{X0}" y1="148" x2="{X1}" y2="148" stroke="{D_MUTED}" stroke-opacity="0.7" stroke-width="1"/>')
    for (name, sub, dd, y) in ((tr("Nauja dujinė elektrinė", "New gas-fired plant"), tr("naudingumas 55 %", "efficiency 55%"), ccgt, 46),
                               (tr("Senesnė dujinė elektrinė", "Older gas-fired plant"), tr("naudingumas 40 %", "efficiency 40%"), old, 100)):
        a, b, cc, dd2 = sx(0), sx(dd["kuras"]), sx(dd["kuras"] + dd["co2"]), sx(dd["kuras"] + dd["co2"] + dd["vom"])
        o.append(f'<rect x="{a:.1f}" y="{y}" width="{b - a:.1f}" height="30" fill="#C5D1E3"/>'
                 f'<rect x="{b:.1f}" y="{y}" width="{cc - b:.1f}" height="30" fill="#7C8AA3"/>'
                 f'<rect x="{cc:.1f}" y="{y}" width="{dd2 - cc:.1f}" height="30" fill="#3B4A68"/>')
        o.append(f'<g font-family="IBM Plex Mono, monospace" font-size="13" font-weight="500" fill="{D_BG}">'
                 f'<text x="{a + 10:.1f}" y="{y + 20}">{tr("kuras", "fuel")} {num(dd["kuras"])}</text>'
                 + (f'<text x="{b + 8:.1f}" y="{y + 20}">CO2 {num(dd["co2"])}</text>' if cc - b > 80 else "") + "</g>")
        o.append(f'<text x="0" y="{y + 13}" font-family="Open Sans, sans-serif" font-size="15" font-weight="600" fill="{D_INK}">{name}</text>'
                 f'<text x="0" y="{y + 30}" font-family="IBM Plex Mono, monospace" font-size="13" fill="{D_MUTED}">{sub}</text>'
                 f'<text x="1000" y="{y + 21}" text-anchor="end" font-family="Barlow, sans-serif" font-size="18" font-weight="600" fill="{D_INK}">{num(dd["iš_viso"])}</text>')
    # Žymeklių užrašai: dedami į išorę nuo linijų, kad nesusidurtų tarpusavyje ir su „iš viso“;
    # jei vienoje eilutėje netelpa, vakaro piko užrašas keliamas į antrą eilutę virš grafiko.
    marks = [(sx(avg), f'{tr("paros vidurkis", "daily average")} {num(avg)}', D_INK)]
    if eve is not None:
        marks.append((sx(eve), f'{tr("vakaro pikas", "evening peak")} {num(eve)}', "#F2A93B"))
    CH, LIM = 8.0, 935.0   # apytikris ženklo plotis (13 px lygiaplotis šriftas) ir dešinė riba iki „iš viso“
    def span(x, text, anchor):
        w = len(text) * CH
        return (x - 6 - w, x - 6) if anchor == "end" else (x + 6, x + 6 + w)
    def fits(sp):
        return sp[0] >= 0 and sp[1] <= LIM
    rows = [22] * len(marks)
    if len(marks) == 1:
        anchors = ["end" if fits(span(marks[0][0], marks[0][1], "end")) else "start"]
    else:
        lo, hi = (0, 1) if marks[0][0] <= marks[1][0] else (1, 0)
        anchors = None
        for a_lo, a_hi in (("end", "start"), ("end", "end"), ("start", "start"), ("start", "end")):
            s_lo, s_hi = span(marks[lo][0], marks[lo][1], a_lo), span(marks[hi][0], marks[hi][1], a_hi)
            if fits(s_lo) and fits(s_hi) and (s_lo[1] + 10 <= s_hi[0] or s_hi[1] + 10 <= s_lo[0]):
                anchors = [None, None]
                anchors[lo], anchors[hi] = a_lo, a_hi
                break
        if anchors is None:
            anchors = ["end" if fits(span(x, t, "end")) else "start" for x, t, _ in marks]
            rows[1] = 6
            o[0] = o[0].replace('viewBox="0 0 1000 190"', 'viewBox="0 -12 1000 202"')
    for (x, text, col), anchor, row in zip(marks, anchors, rows):
        tx = x - 6 if anchor == "end" else x + 6
        o.append(f'<line x1="{x:.1f}" y1="{30 if row == 22 else 12}" x2="{x:.1f}" y2="148" stroke="{col}" stroke-width="1.5" stroke-dasharray="4 3"/>'
                 f'<text x="{tx:.1f}" y="{row}" text-anchor="{anchor}" font-family="IBM Plex Mono, monospace" font-size="13" font-weight="500" fill="{col}">{text}</text>')
    o.append(f'<g font-family="IBM Plex Mono, monospace" font-size="13" fill="{D_MUTED}">{"".join(labs)}<text x="1000" y="22" text-anchor="end">{tr("iš viso", "total")}</text></g>')
    o.append("</svg>")
    return "\n".join(o)


def world_kpis(pr: dict) -> list[tuple]:
    R = pr["rodikliai"]
    rows = []
    for key, label in (("brent", tr("Nafta (Brent)", "Oil (Brent)")), ("ttf", tr("Dujos (TTF)", "Gas (TTF)")),
                       ("eua", tr("Taršos leidimai (ATL)", "Emission allowances (EUA)"))):
        r = R[key]
        rows.append((label, r["reikšmė"], r.get("vienetai", ""), r.get("pokytis_d_proc"), r.get("pokytis_7d_proc"), r.get("pokytis_30d_proc")))
    return rows


def block_world(inp: Inputs) -> str:
    pr = inp.world
    R = pr["rodikliai"]
    t = R["brent"].get("kotiruotės_laikas") or R["ttf"].get("kotiruotės_laikas") or ""
    when = ""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)", t)
    if m:
        dq = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        when = f"{tr('kotiruotės', 'quotes as of')} {day_short(dq)} {m.group(4)} · "
    o = ['<section class="mr-block" id="mr-pasaulio-rinkos">', f'<h2 class="mr-h">{tr("Pasaulio rinkos", "Global markets")}</h2>',
         f'<p class="mr-sub">{when}' + tr("nafta, dujos ir taršos leidimai · poveikis Lietuvos elektros kainai",
                                         "oil, gas and emission allowances · impact on the Lithuanian electricity price") + '</p>', '<div class="mr-kpis">']
    for label, val, unit, d1, d7, d30 in world_kpis(pr):
        note = []
        if d1 is not None:
            note.append(f'<span class="mr-delta">{pct(d1)}</span> ' + tr("per dieną", "on the day"))
        if d7 is not None:
            note.append(f"{pct(d7)} " + tr("per 7 d.", "over 7 days"))
        o.append(_kpi(label, num(val, 2), e(unit), ", ".join(note)))
    o.append("</div>")
    sec = world_sections(pr)
    summary = tr("Santrauka", "Summary")
    if sec.get(summary):
        o.append(f'<p class="mr-text">{_md_inline(" ".join(sec[summary]))}</p>')
    ch = world_chain_svg(pr)
    if ch:
        o.append('<figure class="mr-fig mr-fig-dark">\n<figcaption class="mr-cap">'
                 + tr("Nuo dujų iki elektros kainos: dujinių elektrinių kintamieji kaštai ir Lietuvos kaina, €/MWh",
                      "From gas to the electricity price: variable costs of gas-fired plants and the Lithuanian price, €/MWh") + '</figcaption>')
        o.append(ch)
        o.append("</figure>")
        o.append('<p class="mr-note">' + tr("Šviesi juostos dalis – kuras (TTF kaina, padalyta iš naudingumo), pilka – CO2 (ATL kaina pagal išmetimus), tamsi – kiti kintamieji kaštai.",
                                           "Light part of the bar – fuel (TTF price divided by efficiency), grey – CO2 (EUA price by emissions), dark – other variable costs.") + '</p>')
    # Atskirų pastraipų apie naftą, dujas ir SGD, poveikį Lietuvai ir „ką stebėti“ nebėra (Jono pastaba 2026-12-31: per daug teksto,
    # nekartoti): skaičiai – kortelėse ir grafike, išvada – santraukoje, kas svarbu gamintojams ir kaupikliams – elektros skyriaus pradžioje.
    o.append("</section>")
    return "\n".join(o)


def inst_short(x: str | None) -> str:
    """„Lietuvos Respublikos energetikos ministerija“ → „Energetikos ministerija“."""
    x = (x or "").strip()
    if x.startswith("Lietuvos Respublikos "):
        x = x[len("Lietuvos Respublikos "):]
        x = x[:1].upper() + x[1:]
    return x


def legal_overview(inp: Inputs) -> str:
    acts = inp.legal["energy_relevant"]
    n = len(acts)
    return f"{n} {plural(n, 'naujas energetikos teisės aktas', 'nauji energetikos teisės aktai', 'naujų energetikos teisės aktų')}: {acts[0].get('pavadinimas', '').rstrip('.')}."


def block_legal(inp: Inputs) -> str:
    acts = inp.legal["energy_relevant"]
    o = ['<section class="mr-block">', '<h2 class="mr-h">Teisės aktai</h2>',
         '<p class="mr-sub">Teisės aktų registre paskelbti energetikai aktualūs aktai · e-tar.lt</p>',
         '<table class="mr-table">', '<thead><tr><th>Sritis</th><th>Apie ką</th><th>Aktas</th><th>Institucija, paskelbta</th><th>Įsigalioja</th></tr></thead>', "<tbody>"]
    for a in acts:
        title = e(a.get("pavadinimas") or "")
        if https(a.get("url")):
            title = f'<a href="{ea(a["url"])}">{title}</a>'
        pub = a.get("paskelbta_tar") or a.get("priimtas") or ""
        eff = act_effective(a, inp.data_dir)
        o.append(f'<tr><td><span class="mr-status mr-sev-medium">{e(a.get("sritis") or "Paskelbta")}</span></td><td>{e(act_about(a, inp.data_dir) or "–")}</td><td>{title}</td>'
                 f'<td>{e(inst_short(a.get("priemusi_inst")))}{", " if pub else ""}{f"<time datetime={chr(34)}{ea(pub[:10])}{chr(34)}>{e(pub[:10])}</time>" if pub else ""}</td>'
                 f'<td>{f"<time datetime={chr(34)}{ea(eff[:10])}{chr(34)}>{e(eff[:10])}</time>" if eff else "–"}</td></tr>')
    o += ["</tbody>", "</table>", "</section>"]
    return "\n".join(o)


def grants_overview(inp: Inputs) -> str:
    k = inp.grants["kvietimai"]
    ch = [x for x in k if x.get("būsena") in ("nauja", "pasikeitė", "baigiasi", "pasibaigė")]
    n = len(ch)
    return f"{n} {plural(n, 'kvietimo pokytis', 'kvietimų pokyčiai', 'kvietimų pokyčių')}: {ch[0].get('pavadinimas', '').rstrip('.')} ({ch[0].get('būsena')})." if n else f"Stebimi {len(k)} kvietimai, pokyčių nėra."


def block_grants(inp: Inputs) -> str:
    k = inp.grants["kvietimai"]
    o = ['<section class="mr-block">', '<h2 class="mr-h">Paramos</h2>',
         '<p class="mr-sub">Kvietimai ir jų pokyčiai · APVA, LEA, ES investicijos, Inovacijų agentūra, ILTE, EnMin</p>',
         '<table class="mr-table">', '<thead><tr><th>Būsena</th><th>Kvietimas</th><th>Institucija</th><th>Esmė</th><th>Terminas</th></tr></thead>', "<tbody>"]
    for x in k:
        sev = SEV.get(x.get("svarba"), "low")
        name = e(x.get("pavadinimas") or "")
        if https(x.get("nuoroda")):
            name = f'<a href="{ea(x["nuoroda"])}">{name}</a>'
        end = x.get("pabaiga") or ""
        o.append(f'<tr><td><span class="mr-status mr-sev-{sev}">{e(cap(x.get("būsena") or ""))}</span></td><td>{name}</td>'
                 f'<td>{e(x.get("institucija") or "–")}</td><td>{e(x.get("esmė") or x.get("pokytis") or "")}</td>'
                 f'<td>{f"<time datetime={chr(34)}{ea(end[:10])}{chr(34)}>{e(end[:10])}</time>" if end else "–"}</td></tr>')
    o += ["</tbody>", "</table>", "</section>"]
    return "\n".join(o)


# ─── šiandien: terminai ir įsigaliojimai (lėti procesai – savaitės apžvalgoje) ──

NEWS_MAX = 8            # tiek naujienų kasdieniame laiške; jei jų daugiau – nuoroda į visas svetainėje
DAILY_SLOW = False      # teisės aktų ir paramų sąrašai kasdieniame laiške (2026-11-20 sprendimas: jie – savaitės apžvalgoje)
# Pastaba: nuo 2026-12-20 data/šaltiniai/tar.json apima paskutines 7 dienas (žr. rytinis-surinkimas.md), todėl įjungus DAILY_SLOW
# teisės aktų sąraše reikėtų palikti tik naujus (pagal paskelbta_tar), kitaip kasdien kartotųsi visos savaitės aktai.


NEW_CALLS_MAX = 4        # jei „naujų“ kvietimų tą dieną daugiau – būsenos failas greičiausiai perrašytas iš naujo, ne tikros naujienos


def new_call(x: dict, iso: str) -> bool:
    """Kvietimas ar priemonė, rytinio surinkimo pirmą kartą pamatyta šiandien (paramos-būsena.json, laukas „pirmą_kartą“)."""
    return (x.get("pirmą_kartą") or "")[:10] == iso and x.get("būklė") in ("paskelbtas", "planuojamas")


def new_calls_ok(g: dict, iso: str) -> bool:
    """Ar šiandien pirmą kartą pamatytus kvietimus skelbti kaip naujus (Jono pastaba 2026-12-29: apie naują ILTE priemonę
    ataskaitoje nebuvo nė žodžio – iki tol nauji kvietimai būdavo tik pirmadienio savaitės apžvalgoje)."""
    n = sum(1 for x in (g.get("kvietimai") or []) if isinstance(x, dict) and new_call(x, iso))
    return 0 < n <= NEW_CALLS_MAX and (g.get("atnaujinta") or "")[:10] == iso


def today_entries(inp: Inputs) -> list[dict]:
    """Kas vyksta šiandien ar rytoj: paramų terminai ir pradžios, nauji kvietimai, teisės aktų įsigaliojimas.
    Įrašas: rūšis („parama“ / „aktas“), įvadas, pavadinimas, institucija, nuoroda (kvietimas ar e-TAR)."""
    if getattr(inp, "_today", None) is not None:
        return inp._today
    if LANG == "en":
        inp._today = en().today_entries(inp)
        return inp._today
    d = inp.day
    iso, tom = d.isoformat(), date.fromordinal(d.toordinal() + 1).isoformat()
    base = getattr(inp, "data_dir", None) or os.path.join(ROOT, "data")
    g = load(os.path.join(base, "šaltiniai", "paramos-būsena.json")) or {}
    out = []
    announce = new_calls_ok(g, iso)
    for x in g.get("kvietimai") or []:
        if not grant_relevant(x):
            continue
        it = {"rūšis": "parama", "pavadinimas": re.sub(r"\s+\d{4}-\d{2}$", "", x.get("pavadinimas") or "").strip(),
              "institucija": x.get("institucija") or "", "nuoroda": x.get("nuoroda") if https(x.get("nuoroda")) else None}
        end, start = (x.get("pabaiga") or "")[:10], (x.get("pradžia") or "")[:10]
        if x.get("būklė") == "paskelbtas" and end == iso:
            out.append(dict(it, įvadas="Šiandien baigiasi paraiškų priėmimas", eilė=0))
        elif x.get("būklė") == "paskelbtas" and end == tom:
            out.append(dict(it, įvadas="Rytoj baigiasi paraiškų priėmimas", eilė=3))
        if start == iso:
            out.append(dict(it, įvadas="Šiandien prasideda paraiškų priėmimas", eilė=2))
        elif announce and new_call(x, iso) and end not in (iso, tom):
            out.append(dict(it, įvadas="Naujas kvietimas" if x.get("būklė") == "paskelbtas" else "Naujas planuojamas kvietimas", eilė=1))
    for a in acts_known(base):
        if not act_relevant(a):
            continue
        it = {"rūšis": "aktas", "kodas": a.get("tar_kodas"), "pavadinimas": (a.get("pavadinimas") or "").rstrip("."), "institucija": "", "eilė": 5 + _ACT_ORDER.get(a.get("sritis") or "", 0.5),
              "nuoroda": a.get("nuoroda") if https(a.get("nuoroda")) else None}
        if act_effective(a, base) == iso:
            out.append(dict(it, įvadas="Šiandien įsigalioja", apie=act_about(a, base)))       # viena eilutė, apie ką aktas – vietoje ilgo pavadinimo
        elif act_partly(a, iso):
            # eilutė „apie ką“ aprašo visą aktą, o šiandien galioja tik dalis – todėl rašomas įstatymas ir pagrindinės dalies data
            law = act_law_name(a)
            out.append(dict(it, įvadas="Šiandien įsigalioja dalis nuostatų",
                            apie=(cap(law) + " pakeitimai" if law else act_about(a, base) or it["pavadinimas"]) + f", pagrindinė dalis – nuo {a['isigalioja'][:10]}"))
    # tvarka: šiandien besibaigiantys kvietimai, nauji kvietimai, šiandien prasidedantys, rytoj besibaigiantys, teisės aktai
    out.sort(key=lambda x: x.get("eilė", 5))
    inp._today = out
    return out


def extended_day(inp: Inputs) -> dict | None:
    """Diena, kai įsigalioja daug aktų (pvz. sausio 1 d.): sąrašas rodomas grupėmis (būsimi-aktai.json, „išplėstiniai“; Jono
    pasiūlymas 2026-12-31). Grąžina santrauką, paantraštę ir grupes su tos dienos įrašais; grupėse nesantys aktai – grupėje „Kita“."""
    cfg = _extended_cfg().get(inp.day.isoformat())
    if not isinstance(cfg, dict):
        return None
    acts = [x for x in today_entries(inp) if x["rūšis"] == "aktas"]
    groups = _act_groups(cfg, acts)
    f = "_en" if LANG == "en" else ""
    return {"santrauka": (cfg.get("santrauka" + f) or "").replace("{n}", _changes(len(acts))), "paantraštė": cfg.get("paantraštė" + f) or "",
            "grupės": groups} if groups else None


def _extended_cfg() -> dict:
    x = (load(os.path.join(HERE, "ištekliai", "būsimi-aktai.json")) or {}).get("išplėstiniai")
    return x if isinstance(x, dict) else {}


def _changes(n: int) -> str:
    return tr(f"{n} {plural(n, 'pakeitimas', 'pakeitimai', 'pakeitimų')}", f"{n} {'change' if n == 1 else 'changes'}")


def _act_groups(cfg: dict, acts: list[dict]) -> list[tuple[str, list[dict]]]:
    """Aktai pagal „išplėstinių“ grupes; grupėse nesantys – grupėje „Kita“. Jei grupių mažiau nei dvi – tuščia (rodoma įprastai)."""
    left, groups = list(acts), []
    for g in cfg.get("grupės") or []:
        rows = [x for c in g.get("kodai") or [] for x in acts if x.get("kodas") == c]
        left = [x for x in left if x not in rows]
        if rows:
            groups.append((g.get("pavadinimas" + ("_en" if LANG == "en" else "")) or "", rows))
    if len(groups) < 2:
        return []
    return groups + ([(tr("Kita", "Other"), left)] if left else [])


def recap(inp: Inputs) -> dict | None:
    """Pirmą darbo dieną po šventės – kas įsigaliojo nuo išplėstinės dienos, pvz. nuo sausio 1 d. (būsimi-aktai.json, „priminimas“;
    Jono prašymas 2027-01-01: šventinės dienos sąrašą pakartoti pirmadienį kartu su savaitės apžvalga). Įrašai renkami iš naujo, todėl
    patenka ir vėliau paskelbti aktai bei įsigalioję kitomis dienomis iki šios ataskaitos (prie jų nurodoma data)."""
    if getattr(inp, "_recap", None) is None:
        inp._recap = {}
        for iso, cfg in _extended_cfg().items():
            p = cfg.get("priminimas") if isinstance(cfg, dict) else None
            if not isinstance(p, dict) or p.get("diena") != inp.day.isoformat():
                continue
            acts, seen, d0 = [], set(), date.fromisoformat(iso)
            for o in range(d0.toordinal(), inp.day.toordinal()):
                d = date.fromordinal(o)
                for x in today_entries(SimpleNamespace(day=d, data_dir=getattr(inp, "data_dir", None))):
                    key = x.get("kodas") or x["pavadinimas"]
                    if x["rūšis"] != "aktas" or key in seen:
                        continue
                    seen.add(key)
                    partly = x["įvadas"] in ("Šiandien įsigalioja dalis nuostatų", "Partly taking effect today")
                    name = today_name(x).replace(tr(f" nuo {iso}", f" from {day_short(d0)} {d0.year}"), "")        # šią datą sako antraštė
                    acts.append(dict(x, apie=(tr("dalis nuostatų – ", "part of the provisions – ") if partly else "") + name,
                                     kada=tr(f"nuo {day_short(d)}", f"from {day_short(d)}") if d != d0 else None))
            groups, f = _act_groups(cfg, acts), "_en" if LANG == "en" else ""
            if groups:
                inp._recap = {"antraštė": p.get("antraštė" + f) or "", "tema": p.get("tema" + f) or "", "grupės": groups, "n": len(acts),
                              "santrauka": (p.get("santrauka" + f) or "").replace("{n}", _changes(len(acts)))}
    return inp._recap or None


_UNIT_SPACE = re.compile(r"(?<=\d) (?=(?:MWh?|kWh|ct|Eur|km|ha|val|proc|tūkst|hours?)\b)")


def recap_html(x: dict, link_style: str = "") -> str:
    name, when = today_name(x), f" ({e(x['kada'])})" if x.get("kada") else ""
    name = _UNIT_SPACE.sub(NB, name).replace(" – ", f"{NB}– ")          # „484 MW“ ir brūkšnys nelieka eilutės pradžioje
    t = e(name)
    if x.get("nuoroda"):
        t = f'<a href="{ea(clean_url(x["nuoroda"]))}"' + (f' style="{link_style}"' if link_style else "") + f">{t}</a>"
    return t + when + ("" if name.endswith(".") and not when else ".")


def recap_caption() -> str:
    return tr("Energetikai aktualūs teisės aktai ir kainos · eilutė atveria šaltinį", "Energy-related legislation and prices · each line opens the source")


def block_recap(inp: Inputs) -> str:
    r = recap(inp)
    if not r:
        return ""
    body = "".join(f'\n<h3 class="mr-h3">{e(name)}</h3>\n' + "\n".join(f'<p class="mr-text">– {recap_html(x)}</p>' for x in rows) for name, rows in r["grupės"])
    return f'<section class="mr-block" id="mr-isigaliojo">\n<h2 class="mr-h">{e(r["antraštė"])}</h2>\n<p class="mr-sub">{e(recap_caption())}</p>{body}\n</section>'


def today_name(x: dict) -> str:
    """Teisės aktui – eilutė „apie ką“ (jei ji yra), kitaip pavadinimas."""
    return x.get("apie") or x["pavadinimas"]


def today_text(x: dict) -> str:
    inst = f" ({x['institucija']})" if x.get("institucija") else ""
    t = f"{x['įvadas']}: {today_name(x)}{inst}"
    return t if t.endswith(".") else t + "."             # aprašas gali baigtis santrumpa („2022 m.“)


def shorten(text: str, limit: int) -> str:
    """Tekstas, sutrumpintas ties žodžio riba, su daugtaškiu."""
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–-„\"")
    return cut + "…"


def today_html(x: dict, link_style: str = "", limit: int | None = None, lead: bool = True) -> str:
    """Kaip today_text, bet pavadinimas – nuoroda į kvietimą ar e-TAR (jei ji žinoma); limit – ilgiausias rodomas pavadinimas."""
    full = today_name(x)
    name = e(shorten(full, limit) if limit else full)
    if x.get("nuoroda"):
        name = f'<a href="{ea(clean_url(x["nuoroda"]))}"' + (f' style="{link_style}"' if link_style else "") + f">{name}</a>"
    inst = f" ({e(x['institucija'])})" if x.get("institucija") else ""
    cut = (bool(limit) and len(full) > limit and not inst) or (full.endswith(".") and not inst)       # po daugtaškio ar santrumpos taško nebereikia
    return (f"{e(x['įvadas'])}: " if lead or x["įvadas"] in ("Šiandien įsigalioja dalis nuostatų", "Partly taking effect today") else "") + f"{name}{inst}" + ("" if cut else ".")


def today_items(inp: Inputs) -> list[str]:
    return [today_text(x) for x in today_entries(inp)]


def today_overview(inp: Inputs) -> str:
    x = extended_day(inp)
    if x and today_entries(inp)[0]["rūšis"] == "aktas":
        return x["santrauka"] + "."
    if LANG == "en":
        return en().today_overview(inp)
    it = today_items(inp)
    n = len(it) - 1
    # „įrašas“, ne „terminas“: tarp jų – ir įsigaliojantys teisės aktai, ir nauji kvietimai
    return it[0] + (f" Dar {n} {plural(n, 'įrašas', 'įrašai', 'įrašų')} – žemiau." if n > 0 else "")


def block_today(inp: Inputs) -> str:
    it = today_entries(inp)
    if not it:
        return ""
    # paprastos pastraipos (kaip „Ką stebėti“): mr-sip – apžvalgos dviejų stulpelių išdėstymas,
    # be temos stulpelio tekstas svetainėje suspaudžiamas į siaurą pirmą stulpelį (2026-11-23)
    # kvietimo ar teisės akto pavadinimas – nuoroda į šaltinį (Jono užduotis 2026-12-20)
    ext = extended_day(inp)
    if ext:
        it = [x for x in it if x["rūšis"] != "aktas"]
    li = "\n".join(f'<p class="mr-text">{"– " if len(it) > 1 or ext else ""}{today_html(x)}</p>' for x in it)
    if ext:
        li += f'\n<p class="mr-text"><strong>{e(ext["paantraštė"])}:</strong></p>'
        for name, rows in ext["grupės"]:
            li += f'\n<h3 class="mr-h3">{e(name)}</h3>\n' + "\n".join(f'<p class="mr-text">– {today_html(x, lead=False)}</p>' for x in rows)
    return (f'<section class="mr-block" id="mr-siandien">\n<h2 class="mr-h">{tr("Šiandien", "Today")}</h2>\n<p class="mr-sub">'
            + tr("Paramų terminai, nauji kvietimai ir teisės aktų įsigaliojimas", "Grant deadlines, new calls and legislation taking effect")
            + f'</p>\n{li}\n</section>')


def weekly_part(out_dir: str, day: date) -> str:
    """Pirmadienį – savaitės apžvalgos svetainės dalis (savaitė/skiltis.html, žr. „savaitės ataskaita.py“),
    jei ji pagaminta šiai dienai. Laiške – išvados, internete – schema ir detalės (Jono sprendimas 2026-12-19)."""
    base = os.path.join(out_dir, "savaitė")
    try:
        with open(os.path.join(base, "data.txt"), encoding="utf-8") as f:
            if f.read().strip() != day.isoformat():
                return ""
        with open(os.path.join(base, "skiltis.html"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def fragment(inp: Inputs, alerts: list[str], weekly: str = "") -> str:
    parts = [f'<article class="mr-report" data-date="{inp.day.isoformat()}"' + (' lang="en"' if LANG == "en" else "") + ">"]
    for a in alerts:
        parts.append(f'<p class="mr-alert">{e(a)}</p>')
    for b in (block_overview(inp),
              block_today(inp),
              block_recap(inp),
              weekly,
              block_energy(inp) if inp.price is not None else "",
              block_grants(inp) if inp.grants and DAILY_SLOW else "",
              block_legal(inp) if inp.legal and DAILY_SLOW else "",
              block_news(inp) if inp.news else "",
              block_world(inp) if inp.world else ""):
        if b:
            parts.append(b)
    src = []
    if inp.price is not None:
        src += ["ENTSO-E", "Elering", "EEX", "ICE (TTF)"]
    if inp.world:
        src += ["Yahoo Finance", "ECB", "EIA"]
    now = datetime.now(VLN)
    news_src = tr("; naujienų šaltiniai nurodyti prie kiekvienos naujienos", "; news sources are given with each item") if inp.news else ""
    parts.append(f'<footer class="mr-foot">\n<p class="mr-note">{tr("Šaltiniai", "Sources")}: {e(", ".join(dict.fromkeys(src)) or "–")}{news_src}. '
                 + tr(f"Skaičiavimai – MB Enerconsult. Parengta automatiškai {now:%Y-%m-%d %H:%M}.",
                      f"Calculations by MB Enerconsult. Prepared automatically {now:%Y-%m-%d %H:%M}.") + '</p>\n</footer>')
    parts.append("</article>")
    return "\n\n".join(parts) + "\n"


# ─── laiškas (B variantas: be paveikslėlių; nuorodos – tik į Enerconsult svetainę) ─

def m_tr(inner: str, pad: str = "22px 36px 0") -> str:
    # mr-px: telefone šonų paraštės 16 px vietoj 36 px (žr. <style> laiško antraštėje)
    return f'<tr><td class="mr-px" style="padding:{pad};">{inner}</td></tr>'


def m_table(rows: str, extra: str = "") -> str:
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;{extra}">{rows}</table>'


def m_p(text: str, size=14, lh=21, color=INK2, extra="") -> str:
    return f'<p style="margin:0; font-family:{FONT}; font-size:{size}px; line-height:{lh}px; color:{color};{extra}">{text}</p>'


def mr_day_url(d: date, anchor: str | None = None) -> str:
    """Tos dienos ataskaita svetainėje (archyvo adresas – tinka ir šiandienai); anchor – skyriaus id („mr-elektra“)."""
    return f"{mr_url()}?data={d.isoformat()}" + (f"#{anchor}" if anchor else "")


def m_gap(h: int) -> str:
    return f'<div style="height:{h}px; line-height:{h}px; font-size:0;">&nbsp;</div>'


def m_more(url: str, text: str) -> str:
    """Kvietimas į svetainę skyriaus pabaigoje: juosta popieriaus fone su gintaro kraštu ir rodykle."""
    return m_gap(14) + m_table(
        f'<tr><td bgcolor="{PAPER}" style="padding:10px 14px; background:{PAPER}; border-left:3px solid {ACCENT}; font-family:{FONT}; font-size:13px; '
        f'line-height:19px; font-weight:bold; color:{INK};"><a href="{ea(url)}" style="color:{INK}; text-decoration:none;">{e(text)}{NB}→</a></td></tr>')


def m_a(url: str, text: str, color: str = INK, underline: bool = True) -> str:
    deco = "underline" if underline else "none"
    return f'<a href="{ea(url)}" style="color:{color}; text-decoration:{deco};">{text}</a>'


def m_button(url: str, text: str, dark: bool = False) -> str:
    # spalva ir paraštės – langelyje, kad mygtukas atrodytų vienodai ir Outlook kompiuteryje; kampai statūs, kaip svetainėje;
    # dark – baltas mygtukas tamsioje figūroje
    bg, fg = ("#FFFFFF", INK) if dark else (INK, "#FFFFFF")
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;"><tr>'
            f'<td bgcolor="{bg}" style="padding:10px 18px; background:{bg};">'
            f'<a href="{ea(url)}" style="font-family:{FONT}; font-size:13px; line-height:18px; font-weight:bold; color:{fg}; text-decoration:none;">{text}</a>'
            f'</td></tr></table>')


def unsub_line() -> str:
    if LANG == "en":
        return ("You are receiving this email because you subscribed to Morning Report. To unsubscribe, reply with the word “Unsubscribe” or "
                + m_a(f"mailto:{MR_MAILBOX}?subject=Unsubscribe", "write to us", INK2) + ".")
    mailto = f"mailto:{MR_MAILBOX}?subject=Atsisakyti"
    return ("Gaunate šį laišką, nes užsiprenumeravote Morning Report. Norėdami atsisakyti, atsakykite į šį laišką žodžiu „Atsisakyti“ arba "
            + m_a(mailto, "parašykite mums", INK2) + ".")


def brevo_footer_lines() -> str:
    """Brevo laiško atsisakymo ir kontakto eilutės (vietoj unsub_line). {{ unsubscribe }} – Brevo asmeninė nuoroda."""
    mailto = f"mailto:{MR_MAILBOX}"
    return (tr("Gaunate šį laišką, nes užsiprenumeravote Morning Report. ", "You are receiving this email because you subscribed to Morning Report. ")
            + m_a("{{ unsubscribe }}", tr("Atsisakyti prenumeratos", "Unsubscribe"), INK2) + ".</p>"
            + f'<p style="margin:0; padding-top:6px; font-family:{FONT}; font-size:12px; line-height:18px; color:{INK2};">'
            + tr("Pastebėjote klaidą, kas nors neveikia ar norite ką nors pasakyti? Parašykite ",
                 "Spotted an error, something not working or want to tell us something? Write to ")
            + m_a(mailto, MR_MAILBOX, INK2) + ".")


def m_section(title: str, caption: str | None, inner: str, first=False, strong=False) -> str:
    """Laiško skyrius. strong – pagrindinis numeruotas skyrius: virš jo stora tamsi linija (lentelės langeliu – matoma ir Outlook)."""
    cap_html = m_p(caption, 12, 18, INK3, " font-style:italic;") if caption else ""
    if strong:
        rule = m_table(f'<tr><td height="2" bgcolor="{INK}" style="height:2px; background:{INK}; font-size:1px; line-height:1px; mso-line-height-rule:exactly;">&nbsp;</td></tr>')
        return m_tr(rule + m_gap(14) + m_p(title, 20, 26, INK, " font-weight:bold;") + cap_html + m_gap(12) + inner, "30px 36px 0")
    top = "" if first else f"border-top:1px solid {LINE}; padding-top:18px;"
    return m_tr(f'<div style="{top}">' + m_p(title, 18, 24, INK, " font-weight:bold;") + cap_html + m_gap(12) + f'{inner}</div>')


def m_sub(title: str, caption: str | None = None, link: tuple[str, str] | None = None, first: bool = False) -> str:
    """Skyriaus dalies antraštė; link – (adresas, tekstas): maža nuoroda į svetainę antraštės dešinėje."""
    c = m_p(caption, 11, 16, INK3) if caption else ""
    t = m_p(title, 14, 20, INK, " font-weight:bold;")
    if link:
        t = m_table(f'<tr><td valign="bottom" style="padding:0;">{t}</td><td align="right" valign="bottom" style="padding:0 0 0 8px; font-family:{FONT}; '
                    f'font-size:12px; line-height:20px; font-weight:bold; text-align:right; white-space:nowrap;">{m_a(link[0], e(link[1]) + f"{NB}→", INK)}</td></tr>')
    return ("" if first else m_gap(18)) + t + c + m_gap(6)


def m_th(cells: list[tuple[str, str, str]]) -> str:
    return "<tr>" + "".join(
        f'<th align="{a}" style="{("width:" + w + ";") if w else ""} padding:6px 8px; border-bottom:1px solid #A6A6A6; background:#F2F2F2; '
        f'font-family:{FONT}; font-size:11px; line-height:16px; font-weight:bold; color:{INK2}; text-align:{a};">{c}</th>' for c, w, a in cells) + "</tr>"


def m_td(content: str, align="left", bold=False, color=INK2, extra="") -> str:
    return (f'<td align="{align}" valign="top" style="padding:8px; border-bottom:1px solid {LINE}; font-family:{FONT}; font-size:13px; '
            f'line-height:19px; color:{color}; text-align:{align};{" font-weight:bold;" if bold else ""}{extra}">{content}</td>')


def m_solid(px: int, color: str) -> str:
    """Spalvoto grafiko langelio turinys: tas pats plotas užpildomas dar ir rėmeliu. Tamsiuoju režimu Outlook telefone visus
    langelių fonus perdažo į vienodą ryškumą (L* ≈ 30) ir pašalina foninius perėjimus, todėl stulpeliai susiliejo su fonu
    (Jono pastabos 2026-12-24 ir 2027-01-01; jo nuotraukoje kontrastas 1,0). Rėmelių spalvų ta programa nekeičia.
    Outlook kompiuteryje (Word) rėmelis paslėptas (mso-hide), nes storesnio kaip 8 px Word nenupiešia, o Gmail jis
    panaikinamas stiliumi .mr-f: abiem atvejais lieka langelio fonas, kaip ir buvo. Sąlyginiu komentaru „[if !mso]“
    nesiremiama: Outlook.com tokius blokus yra šalinęs su visu turiniu."""
    return (f'<!--[if mso]>&nbsp;<![endif]--><div class="mr-f" style="mso-hide:all;border-top:{px}px solid {color};font-size:0;line-height:0">&nbsp;</div>')


def m_bar(width_pct: float, color: str, align="left") -> str:
    w = max(1, min(100, round(width_pct)))
    return (f'<table role="presentation" align="{align}" width="{w}%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
            f'<tr><td height="12" bgcolor="{color}" style="height:12px; background:{color}; font-size:0; line-height:0;">{m_solid(12, color)}</td></tr></table>')


# ─── laiškas: pirmasis ekranas, kainos, priežastys, aktualijos (Jono užduotis 2026-12-20) ──
# Tikslai: 1) aiškiai ir tiksliai įvardyti šiandienos situaciją – kainas, priežastis, aktualijas;
#          2) vesti į svetainę – kiekviena išvada turi nuorodą ten, kur žemėlapis, grafikai ir visos detalės.
# Išvaizda – kaip svetainės Morning Report puslapio: popieriaus fonas su tinkleliu, tamsios figūros, gintaro
# akcentas, statūs kampai. Tinklelis – CSS gradientas: pašto programose, kurios jo nerodo (Outlook kompiuteryje),
# lieka lygus fonas. Prie naujienų, paramų ir teisės aktų – nuorodos į šaltinius (↗), prie elektros ir rinkų
# išvadų – kvietimai į svetainę (→). Grafikai – lentelės langeliais: SVG ir paveikslėlių pašto programos patikimai nerodo.

def m_go(url: str, text: str, color: str = INK) -> str:
    """Kvietimas į Morning Report svetainę: „Kodėl? →“."""
    keep = " white-space:nowrap;" if len(text) <= 20 else ""       # ilga nuoroda turi lūžti, kitaip laiškas telefone platesnis už ekraną
    return f'<a href="{ea(url)}" style="color:{color}; text-decoration:underline; font-weight:bold;{keep}">{e(text)}{NB}→</a>'


def m_src(url: str, html_text: str, color: str = INK, bold: bool = False) -> str:
    """Nuoroda į šaltinį (naujiena, kvietimas, e-TAR); nuoroda – pats pavadinimas."""
    return (f'<a href="{ea(clean_url(url))}" style="color:{color}; text-decoration:underline;{" font-weight:bold;" if bold else ""}">'
            f'{html_text}</a>')


def m_dark(inner: str, pad: str = "20px 20px 22px") -> str:
    """Tamsi figūra kaip svetainėje. Tinklelis – atskirame langelyje be paraščių: jei pašto programa gradiento
    nerodo ar pašalina visą to langelio stilių, lieka lygus tamsus fonas (bgcolor), o turinio paraštės nenukenčia."""
    return m_table(f'<tr><td bgcolor="{D_BG}" style="background-color:{D_BG};{GRID_DARK}">'
                   + m_table(f'<tr><td style="padding:{pad};">{inner}</td></tr>') + "</td></tr>")


def m_tiles(cells: list[tuple[str, str, str, str]]) -> str:
    """Rodiklių juosta popieriaus fone: (pavadinimas, reikšmė, vienetai, pastaba – HTML)."""
    w = 100 // len(cells)
    tds = ""
    for i, (label, value, unit, note) in enumerate(cells):
        u = f'<span style="font-size:11px; line-height:14px; font-weight:normal; color:{INK3};">{NB}{e(unit)}</span>' if unit else ""
        if i:
            tds += '<td width="3" bgcolor="#FFFFFF" style="width:3px; background:#FFFFFF; font-size:0; line-height:0;">&nbsp;</td>'
        tds += (f'<td width="{w}%" valign="top" bgcolor="{PAPER}" style="padding:9px 8px 10px 10px; background:{PAPER};">'
                + m_p(e(label), 11, 15, INK3, " font-weight:bold;")
                + f'<p style="margin:0; padding-top:3px; font-family:{FONT}; font-size:18px; line-height:24px; font-weight:bold; color:{INK}; white-space:nowrap;">{value}{u}</p>'
                + (m_p(note, 11, 15, INK3, " padding-top:2px;") if note else "") + "</td>")
    return m_table(f"<tr>{tds}</tr>")


def _px_bar(px: int, color: str) -> str:
    """Vienas grafiko stulpelis: lentelės langelis nurodyto aukščio (veikia ir Outlook kompiuteryje)."""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td height="{px}" bgcolor="{color}" style="font-size:1px;line-height:1px;mso-line-height-rule:exactly">{m_solid(px, color)}</td></tr></table>')


def hero_parts(inp: Inputs) -> tuple[str, str]:
    """Pirmojo ekrano antraštė (kainos įvertinimas) ir sakinys apie veiksnius, kurie kainą labiausiai lėmė (iki trijų, su €/MWh)."""
    if LANG == "en":
        return en().hero_parts(inp)
    if not inp.sit:
        return "Paros vidurkis", ""
    k = inp.sit["kaina"]
    st = k.get("būsena") or ""
    c = {f: contributions(inp).get(f, 0.0) for f, _ in drivers(inp)}
    up = max(c.items(), key=lambda t: t[1], default=None)
    dn = min(c.items(), key=lambda t: t[1], default=None)
    head = cap(PRICE_PHRASE.get(st) or "įprasta kaina šiam metų laikui")
    if st not in PRICE_PHRASE and up and dn and up[1] >= 15 and dn[1] <= -15 and min(up[1], -dn[1]) >= 0.6 * max(up[1], -dn[1]):
        return head, (f"{cap(e(reason(inp, up[0], 1)))} ({sgn(up[1])}{NB}€/MWh) ir {e(reason(inp, dn[0], -1))} "
                      f"({sgn(dn[1])}{NB}€/MWh) beveik atsveria vienas kitą.")
    sign = 1 if float(k["lt"]) - float(k["norma"]) >= 0 else -1
    same = sorted([(f, v) for f, v in c.items() if v * sign >= 5], key=lambda t: -abs(t[1]))[:3]
    opp = sorted([(f, v) for f, v in c.items() if v * sign <= -5], key=lambda t: -abs(t[1]))[:1]
    txt = ""
    if same:
        f0, v0 = same[0]
        txt = f"Kainą labiausiai {'kelia' if sign > 0 else 'mažina'} {e(reason(inp, f0, sign))} ({sgn(v0)}{NB}€/MWh)"
        rest = [f"{e(reason(inp, f, sign, intense=False))} ({sgn(v)})" for f, v in same[1:] if abs(v) >= 0.3 * abs(v0)]
        txt += (", taip pat " + join_lt(rest) if rest else "") + "."
    if opp:
        f, v = opp[0]
        bit = "šiek tiek " if same and abs(v) < 0.4 * abs(same[0][1]) else ""
        txt += (" " if txt else "") + f"{cap(bit + ('mažina' if sign > 0 else 'kelia'))} {e(reason(inp, f, -sign, intense=False))} ({sgn(v)}{NB}€/MWh)."
    return head, txt


def hooks(inp: Inputs) -> list[tuple[str, str]]:
    """Įdomiausi dienos elektros rinkos faktai vienu sakiniu (žyma, sakinys): šuolis, srautai prieš kainą,
    brangesnė nei Latvijoje kaina. Paaiškinimas – svetainėje („Kodėl? →“)."""
    if LANG == "en":
        return en().hooks(inp)
    s, out = inp.sit or {}, []
    for x in (s.get("šuoliai") or [])[:1]:
        out.append(("Šuolis", f"{hours_label(int(x['val']))} kaina šoktelėjo iki {num(x['kaina'])}{NB}€/MWh"
                    + (f" – {num(x['kartai'])}{NB}karto daugiau nei gretimomis valandomis." if x.get("kartai") else ".")))
    for z, d in (s.get("prieš_kainą") or {}).items():
        if z not in ZN:
            continue
        for kind, x in d.items():
            n = int(x["val"])
            hrs = f"{n}{NB}{plural(n, 'valandą', 'valandas', 'valandų')} per parą"
            out.append(("Jungtys", f"Į {ZN[z][2]} eksportuojama ir tada, kai ten pigiau ({hrs}) – tai Lietuvos kainą kelia." if kind == "eksportas"
                        else f"Iš {ZN[z][1]} importuojama ir tada, kai ten brangiau ({hrs}) – tai Lietuvos kainą mažina."))
    ll = s.get("lt_lv") or {}
    n_hi, dlt = int(ll.get("brangiau_val") or 0), float(ll.get("skirtumas") or 0)
    if n_hi >= 6 and dlt >= 10:
        out.append(("Latvija", f"{n_hi}{NB}{plural(n_hi, 'valandą', 'valandas', 'valandų')} elektra Lietuvoje brangesnė nei Latvijoje – "
                               f"per parą vidutiniškai {num(dlt)}{NB}€/MWh."))
    return out[:2]


def _px_stack(segs: list[tuple[int, str]]) -> str:
    """Stulpelis iš kelių dalių (iš viršaus žemyn): lentelė su po vieną nurodyto aukščio langelį kiekvienai daliai;
    dalis be spalvos – tarpas (matosi figūros fonas)."""
    rows = "".join(f'<tr><td height="{px}"' + (f' bgcolor="{col}"' if col else "") + f' style="font-size:1px;line-height:1px;mso-line-height-rule:exactly">{m_solid(px, col) if col else "&nbsp;"}</td></tr>'
                   for px, col in segs if px > 0)
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>' if rows else "&nbsp;"


def m_hours_chart(h: list[float], norma: float | None = None, height: int = 72) -> str:
    """Valandinių kainų stulpeliai tamsioje figūroje. Ašis nuo nulio (kaip svetainės grafike); neigiamos kainos – stulpeliai žemyn.
    Jei žinoma kaina įprastomis sąlygomis (norma), per visą grafiką eina jos lygio linija, o stulpelio dalis virš jos – oranžinė.
    Pigiausios valandos stulpelis ir žyma po ašimi – žali, brangiausios – gintariniai; po grafiku – jų laikas, kaina ir skirtumas."""
    n, hi, lo = len(h), max(h), min(h)
    ref = float(norma) if isinstance(norma, (int, float)) and norma > 0 else None
    top, neg = max(hi, ref or 0.0, 0.0), max(-lo, 0.0)
    if n < 2 or top + neg <= 0:
        return ""
    hn = max(8, round(height * neg / (top + neg))) if neg else 0
    hp = max(8, height - hn) if top else 0
    i_lo, i_hi = h.index(lo), h.index(hi)
    w = f"{100 / n:.2f}%"
    px = lambda v: max(0, round(hp * v / top)) if top else 0
    above = False
    r = px(ref) if ref else 0                      # įprastos kainos lygis taškais nuo ašies
    cols = ""
    for i, v in enumerate(h):
        col = (GREEN if i == i_lo else ACCENT if i == i_hi else STEEL) if hi > lo else STEEL
        if not ref or r < 3:
            segs = [(max(2, px(v)), col)] if v > 0 else []
        elif v >= ref:                             # virš įprastos: oranžinė dalis, lygio linija, stulpelis iki įprastos kainos
            segs = [(px(v) - r, D_RAISE), (1, D_INK), (r - 1, col)]
            above = above or px(v) - r > 0
        else:                                      # žemiau įprastos: lygio linija, tarpas, stulpelis
            base = min(max(2, px(v)), r - 1) if v > 0 else 0
            segs = [(1, D_INK), (r - 1 - base, None), (base, col)]
        cols += f'<td width="{w}" height="{hp}" valign="bottom" style="padding:0 1px;font-size:1px;line-height:1px">{_px_stack(segs)}</td>'
    line = 'style="font-size:1px;line-height:1px;mso-line-height-rule:exactly"'
    rows = (f"<tr>{cols}</tr>" if hp else "") + f'<tr><td colspan="{n}" height="1" bgcolor="{D_AXIS}" {line}>{m_solid(1, D_AXIS)}</td></tr>'
    if hn:
        rows += "<tr>" + "".join(
            f'<td width="{w}" height="{hn}" valign="top" style="padding:0 1px;font-size:1px;line-height:1px">'
            + _px_stack([(max(2, round(hn * -v / neg)), GREEN if i == i_lo else D_NEG)] if v < 0 else []) + "</td>" for i, v in enumerate(h)) + "</tr>"
    if hi > lo:                                   # žymos po ašimi: pigiausia ir brangiausia valanda
        marks, at = "", 0
        for i, col in sorted(((i_lo, GREEN), (i_hi, ACCENT))):
            if i > at:
                marks += f'<td colspan="{i - at}" height="6" {line}>&nbsp;</td>'
            marks += f'<td height="6" style="padding:2px 1px 0;font-size:1px;line-height:1px">{_px_stack([(4, col)])}</td>'
            at = i + 1
        if at < n:
            marks += f'<td colspan="{n - at}" height="6" {line}>&nbsp;</td>'
        rows += f"<tr>{marks}</tr>"
    ticks = ""
    for t in range(0, n, 6):
        ticks += (f'<td colspan="{min(6, n - t)}" align="left" style="padding:2px 0 0 1px; font-family:{MONO}; font-size:10px; line-height:13px; color:{D_MUTED}; text-align:left;">'
                  + (tr(f"0{NB}val.", f"0{NB}h") if t == 0 else str(t)) + "</td>")
    chart = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse; table-layout:fixed;">'
             f'{rows}<tr>{ticks}</tr></table>')
    key = ""
    if ref and r >= 3:
        bits = [f'<span style="color:{D_INK};">–{NB}–</span>{NB}' + tr("įprasta", "normal") + f"{NB}({num(ref, 0)})"] \
            + ([f'<span style="color:{D_RAISE};">■</span>{NB}' + tr(f"virš{NB}jos", f"above{NB}it")] if above else [])
        key = (f'<td align="right" valign="bottom" style="padding:0 0 0 8px; font-family:{FONT}; font-size:11px; line-height:15px; color:{D_MUTED}; text-align:right;">'
               + f"{NB}{NB} ".join(bits) + "</td>")
    head = m_table(f'<tr><td valign="bottom" style="padding:0; font-family:{MONO}; font-size:11px; line-height:15px; color:{D_MUTED}; white-space:nowrap;">'
                   + tr("Kaina per parą, €/MWh", "Price by hour, €/MWh") + f"</td>{key}</tr>")
    cells = ((GREEN, tr("Pigiausia", "Cheapest"), hours_label(i_lo), num(lo)), (ACCENT, tr("Brangiausia", "Most expensive"), hours_label(i_hi), num(hi)),
             (None, tr("Skirtumas", "Spread"), "€/MWh", num(round(hi, 1) - round(lo, 1))))
    leg = ""
    for i, (col, a, b, v) in enumerate(cells):
        mark = f'<span style="color:{col};">■</span>{NB}' if col else ""
        leg += (f'<td width="{(34, 37, 29)[i]}%" valign="top" style="padding:10px 6px 0 0;">'
                + m_p(mark + e(a), 11, 15, D_MUTED, " font-weight:bold; white-space:nowrap;") + m_p(e(b), 11, 15, D_MUTED, " white-space:nowrap;")
                + m_p(v, 18, 24, "#FFFFFF", " font-weight:bold; padding-top:2px;") + "</td>")
    return head + m_gap(8) + chart + m_table(f"<tr>{leg}</tr>")


def mail_hero(inp: Inputs) -> str:
    """Pirmasis ekranas – tamsi figūra kaip svetainėje: kaina, nuokrypis nuo įprastos, įvertinimas ir priežastys,
    valandinių kainų stulpeliai ir kvietimas į analizę svetainėje."""
    s, d = inp.sit, inp.day
    head, body = hero_parts(inp)
    chip = ""
    if s:
        k = s["kaina"]
        diff = float(k["lt"]) - float(k["norma"])
        col = RAISE_BAR if round(diff) > 0 else LOWER_BAR if round(diff) < 0 else INK3
        note = tr(f"nuo kainos įprastomis<br>sąlygomis ({num(k['norma'], 0)}{NB}€/MWh)", f"vs. the price under<br>normal conditions ({num(k['norma'], 0)}{NB}€/MWh)")
        # žyma ir paaiškinimas – atskirose tos pačios lentelės eilutėse, kad paaiškinimas visur būtų po žyma, o ne šalia
        chip = (f'<td align="right" valign="top" style="padding:6px 0 0 10px;">'
                f'<table role="presentation" align="right" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
                f'<tr><td align="right" style="padding:0;"><table role="presentation" align="right" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
                f'<td bgcolor="{col}" style="padding:4px 9px; background:{col}; font-family:{FONT}; font-size:15px; line-height:20px; font-weight:bold; color:#FFFFFF; white-space:nowrap;">'
                f'{sgn(diff)}{NB}€/MWh</td></tr></table></td></tr>'
                f'<tr><td align="right" style="padding:6px 0 0; font-family:{FONT}; font-size:11px; line-height:15px; color:{D_MUTED}; text-align:right;">{note}</td></tr>'
                f'</table></td>')
    price = (f'<td valign="top" style="padding:0;">'
             f'<p style="margin:0; font-family:{FONT}; font-size:40px; line-height:46px; font-weight:bold; color:#FFFFFF; white-space:nowrap;">'
             f'{num(inp.price)}<span style="font-size:16px; line-height:20px; font-weight:normal; color:{D_MUTED};">{NB}€/MWh</span></p></td>')
    inner = (f'<p style="margin:0; font-family:{MONO}; font-size:11px; line-height:16px; color:{D_MUTED};">'
             + tr("Elektra šiandien · Lietuva, kitos paros rinka", "Electricity today · Lithuania, day-ahead market") + "</p>"
             + m_gap(4) + m_table(f"<tr>{price}{chip}</tr>")
             + m_p(e(head), 20, 26, "#FFFFFF", " font-weight:bold; padding-top:12px;"))
    if body:
        inner += m_p(body, 14, 21, D_TEXT2, " padding-top:4px;")
    if inp.hours:
        ch = m_hours_chart(inp.hours, (s or {}).get("kaina", {}).get("norma") if s else None)
        inner += (m_gap(18) + ch) if ch else ""
    cta = (tr("Kodėl? Analizė ir rinkos žemėlapis", "Why? The analysis and the market map") if s
           else tr("Valandinių kainų grafikas svetainėje", "The hourly price chart on the website"))
    inner += m_gap(18) + m_button(mr_day_url(d, "mr-elektra"), e(cta) + f"{NB}→", dark=True)
    return m_tr(m_dark(inner), "12px 36px 0")


def brief_rows(inp: Inputs) -> list[tuple[str, str]]:
    """Po pirmuoju ekranu: dienos faktai su „Kodėl? →“, šiandienos terminai ir svarbiausia naujiena – kiekvienas su nuoroda."""
    d, rows = inp.day, []
    if inp.sit:
        for lab, txt in hooks(inp):
            rows.append((lab, e(txt) + " " + m_go(mr_day_url(d, "mr-elektra"), tr("Kodėl?", "Why?"))))
    # šiandienos terminai ir įsigaliojimai: iki dviejų (pirmiausia paramos), visas sąrašas – svetainėje
    td = sorted(today_entries(inp), key=lambda x: x["rūšis"] != "parama")
    ext = extended_day(inp)
    if ext:                                             # sausio 1 d. ir pan.: viena eilutė apie aktus, visas sąrašas – svetainėje
        grants = [x for x in td if x["rūšis"] == "parama"]
        for x in grants[:2]:
            rows.append((tr("Parama", "Grant"), today_html(x, f"color:{INK}; text-decoration:underline;", limit=130)))
        rows.append((tr("Teisės aktai", "Legislation"), e(ext["santrauka"]) + ". " + m_go(mr_day_url(d, "mr-siandien"), tr("Visas sąrašas", "Full list"))))
        td = []
    for x in td[:2]:
        lab = tr("Parama", "Grant") if x["rūšis"] == "parama" else tr("Teisės aktas", "Legislation")
        rows.append((lab, today_html(x, f"color:{INK}; text-decoration:underline;", limit=130)))
    if len(td) > 2:
        rows.append(("", m_go(mr_day_url(d, "mr-siandien"), tr(f"Visas šiandienos sąrašas ({len(td)}) – svetainėje", f"Today's full list ({len(td)}) on the website"))))
    if recap(inp):
        rows.append((recap(inp)["tema"], e(recap(inp)["santrauka"] + tr(". Sąrašas – žemiau.", ". The list is below."))))
    if inp.news:
        items = news_sorted(inp)
        top = items[0]
        t = e(nf(top, "pavadinimas").rstrip(".")) + "."
        if https(top.get("nuoroda")):
            t = m_src(top["nuoroda"], t)
        src = f' <span style="color:{INK3};">({e(top.get("šaltinis") or "")})</span>' if top.get("šaltinis") else ""
        n = len(items) - 1
        more = (f'<br><span style="font-size:12px; line-height:18px; color:{INK3};">'
                + e(tr(f"Dar {n} {plural(n, 'naujiena', 'naujienos', 'naujienų')} – žemiau.", f"{n} more {'item' if n == 1 else 'items'} below.")) + "</span>") if n > 0 else ""
        rows.append((tr("Naujiena", "Top story"), t + src + more))
    return rows


def mail_brief(inp: Inputs) -> str:
    """„Per 30 sekundžių“: pirmasis ekranas ir trumpos eilutės po juo."""
    hero = mail_hero(inp) if inp.price is not None else ""
    rows = brief_rows(inp)
    if not hero and not rows:
        return ""
    title = m_tr(m_p(tr("Per 30 sekundžių", "In 30 seconds"), 18, 24, INK, " font-weight:bold;"), "20px 36px 0")
    body = ""
    if rows:
        body = m_tr(m_table("".join(
            f'<tr><td width="22%" valign="top" style="padding:10px 10px 10px 0; border-bottom:1px solid {LINE}; font-family:{FONT}; font-size:13px; line-height:20px; '
            f'font-weight:bold; color:{INK};">{e(t)}</td>'
            f'<td valign="top" style="padding:10px 0; border-bottom:1px solid {LINE}; font-family:{FONT}; font-size:14px; line-height:20px; color:{INK2};">{x}</td></tr>'
            for t, x in rows)), "8px 36px 0")
    return "\n".join(x for x in (title, hero, body) if x)


def recent_prices(inp: Inputs, n: int = 6) -> list[tuple[date, float]]:
    """Ankstesnių dienų (iki n) Lietuvos paros kainos iš dienos archyvo data/archyvas/ – savaitės kontekstui laiške."""
    out = []
    base = os.path.join(getattr(inp, "data_dir", None) or DATA_DIR, "archyvas")
    for k in range(n, 0, -1):
        dd = date.fromordinal(inp.day.toordinal() - k)
        r = load(os.path.join(base, f"{dd.isoformat()}.json"))
        if not isinstance(r, dict):
            continue
        s, hrs, p = r.get("elektros_rinka"), r.get("valandos"), None
        if isinstance(s, dict) and s.get("data") == dd.isoformat() and isinstance((s.get("kaina") or {}).get("lt"), (int, float)):
            p = float(s["kaina"]["lt"])
        elif isinstance(hrs, list) and hrs and all(isinstance(v, (int, float)) for v in hrs):
            p = sum(hrs) / len(hrs)
        if p is not None:
            out.append((dd, p))
    return out


def m_week_bars(inp: Inputs, rp: list[tuple[date, float]], height: int = 44) -> str:
    """Paskutinių dienų paros kainos stulpeliais (šiandien – gintarinis stulpelis): ar šiandienos kaina išskirtinė savaitės fone.
    Vienas langelis vienai dienai: reikšmė virš stulpelio, po juo – savaitės diena."""
    days = rp + [(inp.day, float(inp.price))]
    top = max(max(p for _, p in days), 1.0)
    w = f"{100 / len(days):.2f}%"
    tds = ""
    for dd, p in days:
        now = dd == inp.day
        px = max(2, round(height * max(p, 0.0) / top))
        lab = tr("šiandien", "today") if now else (WD_SHORT_EN if LANG == "en" else WD_SHORT)[dd.weekday()]
        tds += (f'<td width="{w}" align="center" valign="bottom" style="padding:0 8px; font-family:{FONT}; font-size:11px; line-height:16px; '
                f'font-weight:{"bold" if now else "normal"}; color:{INK if now else INK3}; text-align:center; white-space:nowrap;">'
                f'{num(p, 0)}{_px_bar(px, WEEK_NOW if now else WEEK_BAR)}{lab}</td>')
    chart = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse; table-layout:fixed;">'
             f'<tr>{tds}</tr></table>')
    return m_table(f'<tr><td bgcolor="{PAPER}" style="padding:10px 8px 8px; background:{PAPER};">{chart}</td></tr>')


def mail_prices(inp: Inputs) -> tuple[str, str] | None:
    """Kainos: savaitės kontekstas, Lietuva ir kaimynės (kainos ir prekybos srautai), pasaulio rinkos – trumpai.
    Žemėlapis, valandinis grafikas ir dujų kainos grandinė – svetainėje. Grąžina (paantraštė, turinys)."""
    s, d = inp.sit, inp.day
    inner = ""
    rp = recent_prices(inp) if inp.price is not None else []
    if len(rp) >= 3:
        capt = tr("Lietuvos paros kaina, €/MWh", "Lithuanian daily price, €/MWh")
        if rp[-1][0].toordinal() == d.toordinal() - 1:
            diff = float(inp.price) - rp[-1][1]
            capt += tr(f" · nuo vakar {sgn(diff, 1)}", f" · {sgn(diff, 1)} since yesterday")
        n = len(rp) + 1
        inner += m_sub(tr(f"Paskutinės {n} dienos", f"The last {n} days"), capt, (mr_url() + tr("#archyvas", "#archive"), tr("Archyvas", "Archive")), first=True) \
            + m_week_bars(inp, rp)
    if s:
        m, kn = s["mainai"], s["kaimynai"]

        def flow(v):
            if abs(v) < 5:
                return "–"
            return (tr("į Lietuvą", "to Lithuania") if v > 0 else tr("iš Lietuvos", "from Lithuania")) + f" {num(abs(v), 0)}{NB}MW"
        rows = m_th([(tr("Zona", "Zone"), "", "left"), (tr("Kaina, €/MWh", "Price, €/MWh"), "23%", "right"), (tr("Prekybos srautas", "Trade flow"), "42%", "left")])
        hl = f" background:{PAPER};"
        rows += ("<tr>" + m_td(tr("Lietuva", "Lithuania"), bold=True, color=INK, extra=hl) + m_td(num(s["kaina"]["lt"]), "right", True, INK, hl)
                 + m_td("–", extra=hl) + "</tr>")
        for code, name in tr((("LV", "Latvija"), ("SE4", "Švedija (SE4)"), ("PL", "Lenkija")), (("LV", "Latvia"), ("SE4", "Sweden (SE4)"), ("PL", "Poland"))):
            rows += "<tr>" + m_td(name, bold=True, color=INK) + m_td(num(kn[code]), "right", True, INK) + m_td(flow(m[code]["mw"])) + "</tr>"
        tot = m["iš_viso"]
        if LANG == "en":
            net = f"Net {'import' if tot['mw'] >= 0 else 'export'} – {num(abs(tot['mw']), 0)}{NB}MW, {abs(tot['proc_vartojimo'])}% of Lithuania's consumption."
        else:
            net = f"Grynasis {'importas' if tot['mw'] >= 0 else 'eksportas'} – {num(abs(tot['mw']), 0)}{NB}MW, {abs(tot['proc_vartojimo'])}{NB}% Lietuvos vartojimo."
        inner += m_sub(tr("Lietuva ir kaimynės", "Lithuania and its neighbours"), tr("paros vidurkiai", "daily averages"),
                       (mr_day_url(d, "mr-elektra"), tr("Rinkos žemėlapis", "Market map")), first=not inner) \
            + m_table(rows) + m_p(net, 12, 18, INK2, " padding-top:6px;")
    if inp.world:
        pr = inp.world
        labels = tr(("Nafta · Brent", "Dujos · TTF", "CO2 · ATL"), ("Oil · Brent", "Gas · TTF", "CO2 · EUA"))
        cells = []
        for i, (label, val, unit, d1, d7, d30) in enumerate(world_kpis(pr)):
            chg = ""
            if d7 is not None:
                chg = (f'<span style="color:{RAISE_TXT if d7 > 0 else LOWER_TXT if d7 < 0 else INK3}; font-weight:bold;">{pct(d7)}</span> '
                       + tr("per 7 d.", "in 7 days"))
            cells.append((labels[i] if i < len(labels) else label, num(val, 2), unit, chg))
        mm = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)", pr["rodikliai"]["brent"].get("kotiruotės_laikas") or "")
        capt = tr("nafta, dujos ir taršos leidimai", "oil, gas and emission allowances")
        if mm:
            capt += " · " + tr("kotiruotės", "quotes as of") + f" {day_short(date(int(mm.group(1)), int(mm.group(2)), int(mm.group(3))))} {mm.group(4)}"
        inner += m_sub(tr("Pasaulio rinkos", "Global markets"), capt,
                       (mr_day_url(d, "mr-pasaulio-rinkos"), tr("Grafikas svetainėje", "Chart on the website")), first=not inner) + m_tiles(cells)
    if not inner:
        return None
    visuals = [name for name, ok in ((tr("rinkos žemėlapis", "the market map"), bool(s)),
                                     (tr("valandinių kainų grafikas su įprastų kainų juosta", "the hourly price chart with the normal price band") if s
                                      else tr("valandinių kainų grafikas", "the hourly price chart"), bool(inp.hours)),
                                     (tr("grafikas „Nuo dujų iki elektros kainos“", "the “From gas to the electricity price” chart"),
                                      bool(inp.world and world_chain_svg(inp.world)))) if ok]
    if visuals:
        joined = cap(en().join(visuals) if LANG == "en" else join_lt(visuals))
        inner += m_more(mr_day_url(d, "mr-elektra"), joined + tr(" – svetainėje", " – on the website"))
    return f"{weekday_name(d)}, {day_short(d)} · " + tr("kitos paros rinka", "day-ahead market"), inner


def mail_causes(inp: Inputs) -> tuple[str, str] | None:
    """Priežastys: kas kainą kelia ir kas mažina (€/MWh nuo kainos įprastomis sąlygomis) ir sąlygos, palyginti su įprastomis.
    Tekstinė analizė, jungčių apkrova ir žemėlapis – svetainėje. Grąžina (paantraštė, turinys)."""
    s, d = inp.sit, inp.day
    if not s:
        return None
    c = contributions(inp)
    items = sorted([(c.get(k, 0.0), k, name) for k, name in drivers(inp)], key=lambda t: -t[0]) + [(c.get("kita", 0.0), "kita", other_name())]
    maxpos = max([v for v, _, _ in items if v > 0] + [1])
    maxneg = max([-v for v, _, _ in items if v < 0] + [1])
    unit = min(40 / maxpos, 20 / maxneg)          # procentai lentelės pločio vienam €/MWh
    bars = ""
    for v, key, name in items:
        r = round(v)
        col = OTHER_BAR if key == "kita" else (RAISE_BAR if v > 0 else LOWER_BAR)
        neg = m_bar(abs(v) * unit / 20 * 100, col, "right") if r < 0 else "&nbsp;"
        pos = m_bar(abs(v) * unit / 40 * 100, col, "left") if r > 0 else "&nbsp;"
        bars += (f'<tr><td width="34%" style="padding:4px 8px 4px 0; font-family:{FONT}; font-size:13px; line-height:18px; color:{INK};">{name}</td>'
                 f'<td width="20%" valign="middle" style="padding:4px 0;">{neg}</td>'
                 f'<td width="40%" valign="middle" style="padding:4px 0; border-left:1px solid {INK3};">{pos}</td>'
                 f'<td align="right" style="padding:4px 0; font-family:{FONT}; font-size:14px; line-height:18px; font-weight:bold; color:{INK}; text-align:right;">{sgn(r)}</td></tr>')
    k = s["kaina"]
    bars += (f'<tr><td colspan="3" style="padding:8px 0 0; border-top:1px solid {INK3}; font-family:{FONT}; font-size:13px; line-height:20px; color:{INK2};">'
             f'{tr("įprastomis sąlygomis", "normal conditions")} <b style="color:{INK};">{num(k["norma"], 0)}</b> → {tr("šiandien", "today")} <b style="color:{INK};">{num(k["lt"])}</b></td>'
             f'<td align="right" style="padding:8px 0 0; border-top:1px solid {INK3}; font-family:{FONT}; font-size:16px; line-height:20px; font-weight:bold; color:{INK}; text-align:right;">{sgn(float(k["lt"]) - float(k["norma"]))}</td></tr>')
    legend = "".join(f'<td style="padding:0 14px 0 0; font-family:{FONT}; font-size:11px; line-height:16px; color:{INK3};"><span style="color:{col}; font-size:13px;">■</span>{NB}{t}</td>'
                     for col, t in ((RAISE_BAR, tr("kelia kainą", "raises the price")), (LOWER_BAR, tr("mažina kainą", "lowers the price")),
                                    (OTHER_BAR, tr("kita – veiksniai jos nepaaiškina", "other – not explained by the drivers"))))
    inner = (m_table(bars)
             + f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse; margin-top:8px;"><tr>{legend}</tr></table>'
             + m_p(e(drivers_note(inp)), 11, 16, INK3, " padding-top:6px;"))
    nrm = lambda x: e(f"{tr('įprasta', 'normal')} {num(x['norma'], 0)}")
    cells = [(name, num(s[key]["mw"], 0), "MW", nrm(s[key])) for key, name in (("vėjas", tr("Vėjas", "Wind")), ("saulė", tr("Saulė", "Solar")),
                                                                                 ("vartojimas", tr("Vartojimas", "Consumption")))
             if isinstance(s.get(key), dict) and "mw" in s[key] and "norma" in s[key]]
    if cells:
        inner += m_sub(tr("Sąlygos šiandien", "Conditions today"), tr("paros vidurkiai ir kas įprasta šiuo metų laiku", "daily averages and what is normal for the time of year")) \
            + m_tiles(cells)
        if inp.outages:
            tiles = [(l, num(v, 0), "MW", e(n)) for l, v, n in outage_cards(inp, with_total=False)]
            inner += m_sub(tr("Elektrinių neprieinamumai", "Power plant unavailability"), outage_caption(inp))
            for i in range(0, len(tiles), 2):                  # po du eilutėje: tipai, tada priežastys; telefone palyginimas telpa
                inner += ('<div style="height:3px; line-height:3px; font-size:0;">&nbsp;</div>' if i else "") + m_tiles(tiles[i:i + 2])
            named = outage_names(inp, lambda u, t: m_src(u, t, INK2))
            if named:
                inner += m_p(named, 12, 18, INK2, " padding-top:8px;")
    inner += m_more(mr_day_url(d, "mr-elektra"), tr("Visa analizė: kaimynų kainos, jungčių apkrova ir sąlygos – svetainėje",
                                                     "The full analysis: neighbouring prices, interconnector loading and conditions – on the website"))
    return tr("Kas kelia ir kas mažina kainą: nuokrypis nuo kainos įprastomis sąlygomis, €/MWh",
              "What raises and what lowers the price: deviation from the price under normal conditions, €/MWh"), inner


def mail_news(inp: Inputs) -> tuple[str, str] | None:
    """Aktualijos: naujienos per parą. Antraštė – nuoroda į šaltinį, kvadratėlis – svarba (kaip svetainėje),
    po santrauka – šaltinio pavadinimas (irgi nuoroda). Grąžina (paantraštė, turinys)."""
    if not inp.news:
        return None
    items = news_sorted(inp)
    extra = max(0, len(items) - NEWS_MAX)          # laiške – svarbiausios; visos – svetainėje (ir laiškas netampa per didelis)
    items = items[:NEWS_MAX]
    top, rest = items[0], items[1:]
    sev_col = lambda n: SEV_COLOR.get(n.get("svarba"))

    def head(n):
        t = e(nf(n, "pavadinimas"))
        mark = f'<span style="color:{sev_col(n)};">■</span>{NB}' if sev_col(n) else ""
        return mark + (m_src(n["nuoroda"], t, INK, True) if https(n.get("nuoroda")) else f"<b>{t}</b>")

    def meta(n, region=False):
        return " · ".join(x for x in (e(n.get("šaltinis") or ""), e(region_name(n["regionas"])) if region and n.get("regionas") else "") if x)

    present = [k for k in SEV_COLOR if any(n.get("svarba") == k for n in items)]
    legend = ""
    if present:
        legend = m_p(tr("Svarba: ", "Importance: ") + f"{NB}{NB} ".join(f'<span style="color:{SEV_COLOR[k]};">■</span>{NB}{e(tr(k, SEV[k]))}' for k in present),
                     11, 16, INK3, " padding-bottom:10px;")
    lead = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
            f'<td bgcolor="{PAPER}" style="padding:12px 14px; background:{PAPER}; border-left:4px solid {sev_col(top) or INK};">'
            + m_p(tr("Svarbiausia", "Top story"), 11, 16, INK3, " font-weight:bold;")
            + m_p(head(top), 15, 21, INK, " padding-top:2px;")
            + m_p(e(nf(top, "santrauka")), 13, 19, INK2, " padding-top:4px;")
            + m_p(meta(top, True), 11, 16, INK3, " font-style:italic; padding-top:4px;")
            + "</td></tr></table>")
    body = ""
    for reg in REGIONS:
        rows = [n for n in rest if n.get("regionas") == reg]
        if not rows:
            continue
        body += m_p(region_name(reg), 13, 18, INK, f" font-weight:bold; padding-top:16px; padding-bottom:2px; border-bottom:1px solid {INK};")
        for n in rows:
            body += (f'<div style="padding:8px 0; border-bottom:1px solid {LINE};">' + m_p(head(n), 13, 19, INK)
                     + m_p(e(nf(n, "santrauka")), 13, 19, INK2) + m_p(meta(n), 11, 16, INK3, " font-style:italic;") + "</div>")
    if extra:
        body += m_more(mr_day_url(inp.day, "mr-naujienos"),
                       tr(f"Dar {extra} {plural(extra, 'naujiena', 'naujienos', 'naujienų')} – svetainėje", f"{extra} more news {'item' if extra == 1 else 'items'} – on the website"))
    return tr("Naujienos per parą · antraštė atveria šaltinį", "News of the past 24 hours · the headline opens the source"), legend + lead + body


def mail_legal(inp: Inputs) -> str:
    rows = m_th([("Aktas", "", "left"), ("Institucija, data", "34%", "left")])
    for a in inp.legal["energy_relevant"]:
        pub = (a.get("paskelbta_tar") or a.get("priimtas") or "")[:10]
        title = e(a.get("pavadinimas") or "")
        url = a.get("url") or a.get("nuoroda")
        rows += "<tr>" + m_td(m_src(url, title) if https(url) else title, bold=True, color=INK) \
            + m_td(e(f"{inst_short(a.get('priemusi_inst'))}, {pub}".strip(", "))) + "</tr>"
    return m_section("Teisės aktai", "Teisės aktų registre paskelbti energetikai aktualūs aktai · pavadinimas atveria e-TAR", m_table(rows))


def mail_grants(inp: Inputs) -> str:
    rows = m_th([("Būsena", "22%", "left"), ("Kvietimas", "", "left"), ("Terminas", "22%", "right")])
    for x in inp.grants["kvietimai"]:
        col = SEV_COLOR.get(x.get("svarba"), "#808080")
        st = (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td width="9" height="9" bgcolor="{col}" style="width:9px; height:9px; background:{col}; font-size:0; line-height:0;">&nbsp;</td>'
              f'<td style="padding-left:6px; font-family:{FONT}; font-size:12px; line-height:16px; font-weight:bold; color:{INK};">{e(cap(x.get("būsena") or ""))}</td></tr></table>')
        name = e(x.get("pavadinimas") or "")
        if https(x.get("nuoroda")):
            name = m_src(x["nuoroda"], name)
        rows += "<tr>" + m_td(st) + m_td(f"{name} ({e(x.get('institucija') or '–')})", bold=True, color=INK) + m_td(e(x.get("pabaiga") or "–"), "right") + "</tr>"
    return m_section("Paramos", "Kvietimai ir jų pokyčiai · pavadinimas atveria kvietimą", m_table(rows))


def mail_recap(inp: Inputs) -> tuple[str, str] | None:
    """Kas įsigaliojo nuo šventinės dienos – visas sąrašas grupėmis (dienos ir savaitės laiškuose). Grąžina (paantraštė, turinys)."""
    r = recap(inp)
    if not r:
        return None
    body, font = "", f"font-family:{FONT}; font-size:13px; line-height:19px;"
    for i, (name, rows) in enumerate(r["grupės"]):
        body += m_p(e(name), 13, 18, INK, f" font-weight:bold;{' padding-top:16px;' if i else ''} padding-bottom:3px; border-bottom:1px solid {LINE};") + m_gap(4)
        body += m_table("".join(f'<tr><td width="14" valign="top" style="padding:4px 0; {font} color:{INK};">–</td>'
                                f'<td style="padding:4px 0; {font} color:{INK2};">{recap_html(x, f"color:{INK}; text-decoration:underline;")}</td></tr>' for x in rows))
    return recap_caption(), body


def mail_week_teaser(d: date) -> str:
    """Pirmadienį kasdienio laiško skaitytojams: savaitės apžvalga – svetainėje (jos laiško jie negauna)."""
    return m_tr(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
                f'<td bgcolor="{PAPER}" style="padding:12px 14px; background:{PAPER}; border-left:4px solid {ACCENT};">'
                + m_p(tr("Šiandien svetainėje – savaitės apžvalga", "Today on the website – the weekly review"), 14, 20, INK, " font-weight:bold;")
                + m_p(e(tr("Kas lėmė kaimynų rinkų kainas praėjusią savaitę: schema, veiksniai, teisės aktai, paramos ir naujienos.",
                           "What drove neighbouring market prices last week: the map, the drivers, legislation, grants and news.")), 13, 19, INK2, " padding-top:2px;")
                + m_p(m_a(mr_day_url(d, "mr-savaite"), tr("Skaityti svetainėje", "Read on the website") + f"{NB}→", INK), 13, 19, INK2, " padding-top:6px; font-weight:bold;")
                + "</td></tr></table>", "20px 36px 0")


def mail_site_teaser(inp: Inputs, weekly: bool) -> str:
    """Laiško pabaigoje – tamsi figūra: ką skaitytojas ras svetainėje, ko laiške nėra, ir vienas aiškus mygtukas."""
    items = []
    if weekly:
        items.append(tr("Savaitės apžvalga: kas lėmė kaimynų rinkų kainas – schema ir veiksniai",
                        "The weekly review: what drove neighbouring market prices – the map and the drivers"))
    if inp.sit:
        items.append(tr("Rinkos žemėlapis: kainos ir srautai tarp Lietuvos ir kaimynių", "The market map: prices and flows between Lithuania and its neighbours"))
    if inp.hours:
        items.append(tr("Valandinių kainų grafikas su įprastų kainų juosta", "The hourly price chart with the normal price band") if inp.sit
                     else tr("Valandinių kainų grafikas", "The hourly price chart"))
    if inp.sit:
        items.append(tr("Kainos analizė: kodėl tokia kaina, kas vyksta kaimynėse ir jungtyse",
                        "The price analysis: why the price is what it is, what is happening next door and on the interconnectors"))
    if inp.world and world_chain_svg(inp.world):
        items.append(tr("Grafikas „Nuo dujų iki elektros kainos“ ir ką stebėti rinkose", "The “From gas to the electricity price” chart and what to watch in the markets"))
    items.append(tr("Ankstesnių dienų ataskaitų archyvas", "The archive of previous reports"))
    lis = "".join(f'<tr><td width="16" valign="top" style="padding:3px 0; font-family:{FONT}; font-size:13px; line-height:19px; font-weight:bold; color:{ACCENT};">–</td>'
                  f'<td style="padding:3px 0; font-family:{FONT}; font-size:13px; line-height:19px; color:{D_TEXT2};">{e(x)}</td></tr>' for x in items)
    inner = (m_p(tr("Svetainėje – daugiau nei laiške", "More on the website than in the email"), 18, 24, "#FFFFFF", " font-weight:bold;")
             + m_gap(8) + m_table(lis) + m_gap(16)
             + m_button(mr_day_url(inp.day), tr("Atidaryti visą ataskaitą →", "Open the full report →"), dark=True))
    return m_tr(m_dark(inner, "20px 20px 22px"), "28px 36px 0")


def preheader(inp: Inputs) -> str:
    """Tekstas, kurį pašto programa rodo šalia temos. Temoje – kaina ir jos įvertinimas, todėl čia – priežastys ir svarbiausia naujiena."""
    parts = []
    if inp.price is not None:
        body = html.unescape(re.sub(r"<[^>]+>", "", hero_parts(inp)[1])) if inp.sit else ""
        if not body and inp.hours:
            h = inp.hours
            i_lo, i_hi = h.index(min(h)), h.index(max(h))
            body = tr(f"Pigiausia {hours_label(i_lo)} – {num(min(h))}, brangiausia {hours_label(i_hi)} – {num(max(h))}{NB}€/MWh.",
                      f"Cheapest at {hours_label(i_lo)} – {num(min(h))}, most expensive at {hours_label(i_hi)} – {num(max(h))}{NB}€/MWh.")
        parts.append(body or energy_headline(inp))
    if inp.news:
        parts.append((tr("Svarbiausia naujiena: ", "Top story: ") if parts else "") + nf(news_sorted(inp)[0], "pavadinimas").rstrip(".") + ".")
    return " ".join(parts) or "Morning Report"


def mail_subject(inp: Inputs) -> str:
    """Laiško tema: pirmiausia kaina ir jos įvertinimas, tada data. Siuntėjo vardas – „Morning Report“, todėl temoje jo nekartojame."""
    d = day_short(inp.day)
    if inp.price is None:
        return f"Morning Report · {d}"
    lead = f"{tr('Elektra', 'Electricity')} {num(inp.price)} €/MWh"
    if inp.sit:
        st = inp.sit["kaina"].get("būsena") or ""
        phrase = (en().PRICE_PHRASE.get(st) or en().NORMAL_PRICE) if LANG == "en" else (PRICE_PHRASE.get(st) or "įprasta kaina šiam metų laikui")
        lead += f" – {phrase}"
    return f"{lead} · {d}".replace(NB, " ")


def mail_masthead(sub: str, link: tuple[str, str], note: str | None = None) -> list[str]:
    """Laiško antraštė kaip svetainės puslapio: gintaro linija, „Enerconsult · Lietuvos energetikos rinkos apžvalga“, pavadinimas,
    po juo – data (ar savaitės laikotarpis) ir nuoroda į svetainę. Bendra kasdieniam ir savaitės laiškui."""
    bar = (f'<tr><td height="4" bgcolor="{ACCENT}" style="height:4px; background:{ACCENT}; font-size:1px; line-height:1px; mso-line-height-rule:exactly;">&nbsp;</td></tr>')
    kicker = (f'<p style="margin:0; font-family:{MONO}; font-size:11px; line-height:16px; color:{INK3};">'
              + m_a(site_url(), "Enerconsult", INK3, False) + " · " + tr("Lietuvos energetikos rinkos apžvalga", "Lithuanian energy market report") + "</p>")
    row = m_table(f'<tr><td valign="bottom" style="padding:0; font-family:{FONT}; font-size:14px; line-height:20px; color:{INK2};">{sub}</td>'
                  f'<td align="right" valign="bottom" style="padding:0 0 0 8px; font-family:{FONT}; font-size:13px; line-height:20px; font-weight:bold; text-align:right; white-space:nowrap;">'
                  f'{m_a(link[0], e(link[1]) + f"{NB}→", INK)}</td></tr>')
    inner = (kicker + m_p("Morning Report", 30, 36, INK, " font-weight:bold; padding-top:4px;") + m_gap(2) + row
             + (m_p(note, 12, 18, INK3, " font-style:italic; padding-top:4px;") if note else ""))
    return [bar, m_tr(inner, "22px 36px 0")]


def mail_document(title: str, pre: str, body: str) -> str:
    """Visas laiško HTML: popieriaus fonas su tinkleliu (kaip svetainėje), balta kortelė su plonu rėmeliu.
    Tinklelis – atskirame langelyje be paraščių (kaip m_dark). Bendras kasdieniam ir savaitės laiškui."""
    # po įžangos – tarpai, kad pašto programa šalia temos nerodytų laiško pradžios teksto
    spacer = "&#847;&zwnj;&nbsp;" * 60
    return f'''<!doctype html>
<html lang="{LANG}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="x-apple-disable-message-reformatting">
<meta name="format-detection" content="telephone=no, date=no, address=no">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<style>
@media only screen and (max-width: 480px) {{
  .mr-px {{ padding-left: 16px !important; padding-right: 16px !important; }}
  .mr-outer {{ padding: 8px 0 !important; }}
}}
u + .body .mr-f {{ border-top-width: 0 !important; }}
</style>
<title>{e(title)}</title>
</head>
<body class="body" style="margin:0; padding:0; background-color:{PAPER};">
<div style="display:none; max-height:0; overflow:hidden; mso-hide:all;">{e(pre)}{spacer}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{PAPER}" style="background-color:{PAPER};">
<tr><td bgcolor="{PAPER}" style="background-color:{PAPER};{GRID_LIGHT}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
<tr><td class="mr-outer" align="center" style="padding:24px 10px;">
<!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#FFFFFF" style="max-width:600px; background-color:#FFFFFF; border:1px solid {LINE}; border-collapse:collapse;">
{body}
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
'''


def email(inp: Inputs, alerts: list[str], weekly: bool = False) -> str:
    d = inp.day
    rows = mail_masthead(e(f"{weekday_name(d)}, {day_short(d)}"), (mr_day_url(d), tr("Atidaryti svetainėje", "Open on the website")))
    for a in alerts:
        rows.append(m_tr(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#FFF4DC" style="padding:10px 12px; background:#FFF4DC; border-left:4px solid {ACCENT};">'
                         + m_p(e(a), 13, 19, INK) + "</td></tr></table>", "16px 36px 0"))
    br = mail_brief(inp)
    if br:
        rows.append(br)
    if weekly:
        rows.append(mail_week_teaser(d))
    # trys numeruoti skyriai – kaip Jonas apibrėžė ataskaitos tikslą: kainos, priežastys, aktualijos; pirmą darbo dieną po šventės prieš
    # aktualijas – kas įsigaliojo (recap)
    parts = [(tr("Kainos", "Prices"), mail_prices(inp)), (tr("Priežastys", "Drivers"), mail_causes(inp)),
             (e((recap(inp) or {}).get("antraštė") or ""), mail_recap(inp)), (tr("Aktualijos", "News"), mail_news(inp))]
    for i, (title, part) in enumerate([p for p in parts if p[1]], 1):
        rows.append(m_section(f"{i}. {title}", part[0], part[1], strong=True))
    if inp.grants and DAILY_SLOW:
        rows.append(mail_grants(inp))
    if inp.legal and DAILY_SLOW:
        rows.append(mail_legal(inp))
    rows.append(mail_site_teaser(inp, weekly))
    if LANG == "en":
        foot = (m_p("See you tomorrow at 7:00.", 16, 22, INK, " font-weight:bold;")
                + m_p("Useful? Forward this email to a colleague.", 12, 18, INK2, " padding-top:8px;")
                + m_p(f'Was this forwarded to you? {m_a(MR_URL_EN + "#subscribe", "Subscribe")}.', 12, 18, INK2, " padding-top:6px;")
                + m_p(f'The visual version with the market map, charts and the archive of previous days – {m_a(MR_URL_EN, "enerconsult.lt/en/morning-report")}.', 12, 18, INK2, " padding-top:6px;"))
    else:
        foot = (m_p("Iki rytojaus, 7:00.", 16, 22, INK, " font-weight:bold;")
                + m_p("Naudinga? Persiųskite šį laišką kolegai.", 12, 18, INK2, " padding-top:8px;")
                + m_p(f'Gavote persiųstą laišką? {m_a(MR_URL + "#prenumerata", "Užsiprenumeruokite")}.', 12, 18, INK2, " padding-top:6px;")
                + m_p(f'Vaizdinė versija su rinkos žemėlapiu, grafikais ir ankstesnių dienų archyvu – {m_a(MR_URL, "enerconsult.lt/morning-report")}.', 12, 18, INK2, " padding-top:6px;"))
    rows.append(m_tr(foot + m_p(unsub_line(), 12, 18, INK2, " padding-top:6px;")
                     + f'<p style="margin:14px 0 0; padding-top:12px; border-top:1px solid #A6A6A6; font-family:{FONT}; font-size:11px; line-height:16px; text-align:center; color:{INK3};">Morning Report · {m_a(site_url(), "MB Enerconsult", INK3)} · {m_a(privacy_url(), tr("Privatumo politika", "Privacy policy"), INK3)}</p>',
                     "24px 36px 28px"))
    return mail_document(f"Morning Report · {day_short(d)}", preheader(inp), "\n".join(rows))


# ─── dienos duomenų archyvas savaitės apžvalgai ─────────────────────────────

def archive_act(a: dict, data_dir: str | None = None) -> dict:
    """Aktas archyvui: pridedama eilutė „apie ką“ ir tikroji įsigaliojimo data, jei ji skiriasi nuo registro – sąrašui „Šiandien“,
    kai aktas įsigalios vėliau (acts_known)."""
    about, eff = act_about(a, data_dir), act_effective(a, data_dir)
    out = dict(a)
    if about:
        out["apie"] = about
    if eff and eff != (a.get("isigalioja") or "")[:10]:
        out["įsigalioja_tikra"] = eff
    return out


def archive_record(inp: Inputs) -> dict:
    """Glaustas dienos įrašas data/archyvas/MMMM-MM-DD.json: iš jų savaitės apžvalga (žr. „savaitės ataskaita.py“)."""
    pr = inp.world
    world = None
    if pr:
        world = {"kotiruotės_laikas": (pr["rodikliai"].get("brent") or {}).get("kotiruotės_laikas"),
                 "rodikliai": [{"pavadinimas": l, "reikšmė": v, "vienetai": u, "per_dieną": d1, "per_7d": d7, "per_30d": d30}
                               for l, v, u, d1, d7, d30 in world_kpis(pr)]}
    return {"data": inp.day.isoformat(), "elektros_rinka": inp.sit, "valandos": inp.hours, "neprieinamumai": inp.outages,
            "naujienos": inp.news, "pasaulio_rinkos": world,
            "teisės_aktai": [archive_act(a, inp.data_dir) for a in inp.legal.get("energy_relevant") or [] if isinstance(a, dict)] if inp.legal else None,
            "paramos": (inp.grants or {}).get("kvietimai") if inp.grants else None}


# ─── pagrindinis ─────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]
    data_dir = os.path.join(ROOT, "data")
    out_dir = os.path.join(ROOT, "public")
    if "--data" in args:
        data_dir = args[args.index("--data") + 1]
    global LANG, DATA_DIR
    DATA_DIR = data_dir
    if "--kalba" in args:
        LANG = args[args.index("--kalba") + 1]
        if LANG not in ("lt", "en"):
            sys.exit(f"Nežinoma kalba: {LANG}")
        if LANG == "en":
            out_dir = os.path.join(out_dir, "en")
    if "--out" in args:
        out_dir = args[args.index("--out") + 1]
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--data", "--out", "--kalba"))]
    day = date.fromisoformat(pos[0]) if pos else datetime.now(VLN).date()

    inp = Inputs(data_dir, day)
    alerts = []
    if inp.price is None:
        others = any((inp.news, inp.world, inp.legal, inp.grants))
        alerts.append(tr("Šiandienos elektros kainų duomenų gauti nepavyko.", "Today's electricity price data could not be obtained.")
                      + (tr(" Kitos ataskaitos dalys – žemiau.", " The other parts of the report are below.") if others else ""))
    elif not inp.sit:
        alerts.append(tr("Šiandien nepavyko apskaičiuoti, kas lemia elektros kainą, todėl rodomos tik kainos.",
                         "Today it was not possible to calculate what drives the electricity price, so only prices are shown."))
    status = {"kainos": inp.hours is not None, "modelis": inp.sit is not None, "naujienos": inp.news is not None,
              "pasaulio_rinkos": inp.world is not None, "teisės_aktai": inp.legal is not None, "paramos": inp.grants is not None}
    print("Ataskaita", day, LANG, json.dumps(status, ensure_ascii=False), file=sys.stderr)

    weekly = weekly_part(out_dir, day) if day.weekday() == 0 else ""
    if weekly:
        print(f"Pirmadienis: svetainės puslapyje – savaitės apžvalgos dalis ({len(weekly)} B)", file=sys.stderr)
    frag = fragment(inp, alerts, weekly)
    mail = email(inp, alerts, bool(weekly))
    subject = mail_subject(inp)
    akcentas = (energy_headline(inp) if inp.price is not None else "Morning Report").replace(NB, " ")

    os.makedirs(os.path.join(out_dir, "archyvas"), exist_ok=True)

    def write(rel, text):
        with open(os.path.join(out_dir, rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    write("skiltis.html", frag)
    write(f"archyvas/{day.isoformat()}.html", frag)
    idx_path = os.path.join(out_dir, "archyvas", "index.json")
    idx = load(idx_path) or []
    idx = [x for x in idx if isinstance(x, dict) and x.get("data") != day.isoformat()]
    idx.append({"data": day.isoformat(), "akcentas": akcentas})
    idx.sort(key=lambda x: x["data"], reverse=True)
    write("archyvas/index.json", json.dumps(idx, ensure_ascii=False, indent=2) + "\n")
    bad = re.findall(r'style="[^"]*[{}\[\]][^"]*"', mail + frag)
    if bad or not re.fullmatch(r"#[0-9A-Fa-f]{6}", LINE):
        sys.exit(f"Sugadinti stiliai laiške ar fragmente ({len(bad)}), pvz. {bad[:1]} – laiškas nesiunčiamas")
    write("laiskas.html", mail)
    kb = len(mail.encode("utf-8")) / 1024
    if kb > 90:                              # Gmail kerpa laiškus nuo ~102 kB (Brevo dar pailgina nuorodas)
        print(f"Įspėjimas: laiškas {kb:.0f} kB – Gmail gali jį nukirpti (riba ~102 kB)", file=sys.stderr)
    # Brevo variantas: atsisakymas – Brevo nuoroda, kontaktas – tik pastaboms
    assert unsub_line() in mail
    write("laiskas-brevo.html", mail.replace(unsub_line(), brevo_footer_lines()))
    write("tema.txt", subject + "\n")
    if LANG == "lt":                         # dienos duomenų archyvas – vienas abiem kalboms
        arch = os.path.join(data_dir, "archyvas")
        os.makedirs(arch, exist_ok=True)
        with open(os.path.join(arch, f"{day.isoformat()}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(archive_record(inp), f, ensure_ascii=False, indent=1)
            f.write("\n")
    write("data.txt", day.isoformat())          # paskutinis: pagal jį Power Automate supranta, kad ataskaita paruošta
    print(f"Įrašyta: {out_dir} (fragmentas {len(frag)} B, laiškas {len(mail)} B)", file=sys.stderr)


if __name__ == "__main__":
    main()
