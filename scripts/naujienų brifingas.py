#!/usr/bin/env python3
"""
Rytinis naujienų brifingas — MB Enerconsult
Nuskaito RSS srautus, institucijų svetaines (Litgrid, EPSO-G, ILTE) ir Montel News, atrenka ir apibendrina su Claude API.
Rezultatas: data/naujienos.json (Morning Report ataskaitai: regionas, pavadinimas,
santrauka, šaltinis, nuoroda), data/naujienų-brifingas.md (skaityti žmogui) ir
data/naujienų-šaltiniai.json (kiek kuris šaltinis pateikė ir kuris neatsakė – rytinei būsenos suvestinei).
"""

import html
import json
import os
import re
import sys
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from urllib.request import urlopen, Request

import anthropic

# ── Laiko zona ───────────────────────────────────────────────────────────────
LT_TZ = ZoneInfo("Europe/Vilnius")
FRESH_HOURS = 36                         # RSS įrašai ne senesni nei tiek valandų iki paleidimo
MODEL = "claude-sonnet-5-5"
MODEL_FALLBACK = "claude-haiku-4-5"
REGIONS = ("Lietuva", "Kaimynai", "Europa", "Pasaulis")

# ── RSS šaltiniai ────────────────────────────────────────────────────────────
# Tvarka: specializuoti energetikos pirmiausia, tada bendri verslo/ekonomikos.
# URL'ai patikrinti 2026-10-10; jei neveikia – grąžinamas tuščias sąrašas.
RSS_FEEDS = [
    # Delfi ekonomika ir verslas (dažnai skirtingi, kartais tie patys – deduplikuojama pagal URL)
    ("Delfi ekonomika",  "https://www.delfi.lt/rss/feeds/ekonomika.xml"),
    ("Delfi verslas",    "https://www.delfi.lt/rss/feeds/verslas.xml"),
    # 15min – bendras srautas turi tik 20 naujausių įrašų (apima kelias valandas), todėl
    # papildomai imamas verslo srautas (2026-11-21: be jo praleista žinia apie „Ignitis grupės“ vadovą)
    ("15min",            "https://www.15min.lt/rss"),
    ("15min verslas",    "https://www.15min.lt/rss/verslas"),
    # Verslo žinios – geriausias energetikos padengimas
    ("Verslo žinios",    "https://www.vz.lt/rss/"),
    # LRT verslas – ELTA ir BNS pranešimai (pvz. „Litgrid“ savaitės apžvalgos); veikia nuo 2026-12-29 patikros
    ("LRT verslas",      "https://www.lrt.lt/naujienos/verslas?rss"),
    # Baltpool (Baltijos energijos birža) – dažniausiai tuščias, bet vertingas
    ("Baltpool",         "https://www.baltpool.eu/lt/rss/"),
    # Nebeveikia (2026-12-29 patikra): energetika.lt /feed/ – 404; „Litgrid“ RSS nėra – žr. SITES
]

# ── Institucijų svetainės (be RSS) ───────────────────────────────────────────
# Pirminiai šaltiniai (Jono pastaba 2026-12-29: į ataskaitą nepateko nė vienas iš šešių paskutinių „Litgrid“ pranešimų –
# iki tol šaltiniai buvo tik portalų RSS). Naujienų sąrašo puslapis skaitomas kaip HTML; „lead“ – šviežių pranešimų
# puslapiuose papildomai imama įžanga (og:description) ir tikslus paskelbimo laikas.
# Pasiekiami iš GitHub serverių (patikrinta 2026-12-29). ESO, VERT, Energetikos ministerija ir APVA – ne (Cloudflare tikrinimas).
SITES = [
    {"name": "Litgrid", "url": "https://www.litgrid.eu/naujienos", "kind": "cards", "lead": True, "all": True},
    {"name": "EPSO-G",  "url": "https://epsog.lt/naujienos",       "kind": "cards", "lead": True, "all": True},
    {"name": "ILTE",    "url": "https://ilte.lt/naujienos/47",     "kind": "ilte",  "lead": False, "all": True},
]
# Institucijų pranešimai: paskelbti šiandien, vakar ar užvakar (sąraše yra tik data, be laiko). Dvi dienos, ne viena:
# institucijos skelbia retai, o pranešimas, kurio vakar ataskaita neparodė (eiga nepavyko ar jis nebuvo atrinktas), dar gali
# būti parodytas šiandien. Kartojimosi nėra – jau rodytos nuorodos atmetamos (shown_before).
SITE_DAYS = 2
SITE_LEADS = 4           # daugiausia tiek pranešimų puslapių vienam šaltiniui
MONTHS_LT = {m: i for i, m in enumerate(("sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio", "liepos", "rugpjūčio",
                                          "rugsėjo", "spalio", "lapkričio", "gruodžio"), 1)}
SOURCE_STATUS: list[dict] = []          # kiekvieno šaltinio rezultatas šiam paleidimui

# ── Montel News ──────────────────────────────────────────────────────────────
# Montel neturi RSS, bet paieškos puslapis generuojamas serveryje (HTML),
# todėl straipsnių sąrašą galima nuskaityti tiesiai. Tekstas už nemokamos
# registracijos sienos – imame pavadinimą, datą ir įžangą.
MONTEL_QUERIES = ["Lithuania", "Lithuanian", "Litgrid", "Ignitis", "Baltics", "Baltic"]
# 2026-12-29: Montel paieškos puslapis nebeveikia (visos užklausos grąžina 404 arba kitos struktūros puslapį; nė vienos naujienos
# iš jo nebuvo jau kelis mėnesius). Išjungta, kad rytinė būsenos suvestinė kasdien nerodytų tos pačios klaidos; kodas paliktas,
# jei bus rastas veikiantis adresas.
MONTEL_ON = False
MONTEL_DAYS    = 3   # pirmadienį apima ir savaitgalį

# Atranka pagal žodžių kamienus (tinka visiems linksniams: „energetika“, „energetikos“…)
# ir energetikos bendrovių bei institucijų pavadinimus. Galutinai atrenka Claude.
KEYWORDS = [
    "energet", "energij", "elektr", "dujų", "dujos", "dujom", "dujotiek", "suskystint",
    "naft", "degal", "biodujų", "biometan", "vandenil", "branduolin", "atomin",
    "vėjo", "saulės", "kaupikl", "baterij", "akumuliator", "tinkl", "prijungim", "sinchroniz",
    "aukcion", "tarif", "emisij", "taršos leidim", "atsinaujinanči", "renovacij", "efektyvum",
    # bendrovės, operatoriai, rinkos
    "ignit", "ignič", "litgrid", "epso", "amber grid", "kn energies", "klaipėdos naft", "orlen",
    "achema", "lietuvos energ", "baltpool", "getbaltic", "conexus", "elering", "augstsprieguma",
    "latvenergo", "eesti energia", "enefit", "fortum", "vattenfall", "nord pool", "nordpool",
    "nordbalt", "litpol", "estlink", "harmony link", "kruon", "elektrėn", "visagin", "ignalin",
    "apva", "energetikos ministr", "reguliavimo taryb",
]
KEYWORD_WORDS = re.compile(r"\b(eso|vert|lea|ast|bess|sgd|skgd|co2|ppa|aei)\b", re.I)

# ── RSS nuskaitymas ───────────────────────────────────────────────────────────

def fetch_rss(name: str, url: str) -> list[dict]:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; EnerconsultBot/1.0; +https://enerconsult.lt)",
        "Accept":     "application/rss+xml, application/xml, application/atom+xml, text/xml;q=0.9, text/html;q=0.8, */*;q=0.5",
        "Accept-Language": "lt,en;q=0.8",
    }
    try:
        req  = Request(url, headers=headers)
        resp = urlopen(req, timeout=15)
        raw  = resp.read()
    except Exception as exc:
        print(f"  ⚠  {name}: {exc}", file=sys.stderr)
        SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": f"{type(exc).__name__}: {str(exc)[:120]}"})
        return []

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        preview = raw[:200].decode("utf-8", errors="replace").replace("\n", " ")
        print(f"  ⚠  {name}: XML klaida ({exc}); pradžia: {preview}", file=sys.stderr)
        SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": f"XML klaida: {str(exc)[:100]}"})
        return []

    ns    = {"atom": "http://www.w3.org/2005/Atom"}
    items = root.findall(".//item")
    if not items:
        items = root.findall(".//atom:entry", ns)

    if not items:
        preview = raw[:300].decode("utf-8", errors="replace").replace("\n", " ")
        print(f"  ⚠  {name}: 0 elementų – pradžia: {preview[:200]}", file=sys.stderr)

    out = []
    for item in items:
        def t(tag: str) -> str:
            el = item.find(tag)
            if el is None:
                el = item.find(f"atom:{tag}", ns)
            if el is None:
                return ""
            return (el.text or "").strip()

        title = t("title")
        link  = t("link") or t("guid")
        desc  = t("description") or t("summary") or t("content")
        pub   = t("pubDate") or t("published") or t("updated")

        if title:
            out.append({"source": name, "title": title,
                        "link": link, "desc": desc[:400], "date": pub[:30]})

    print(f"  ✓ {name}: {len(out)}", file=sys.stderr)
    SOURCE_STATUS.append({"šaltinis": name, "rasta": len(out), "klaida": None})
    return out


# ── Institucijų svetainės ────────────────────────────────────────────────────

def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _get(url: str, timeout: int = 20) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; EnerconsultBot/1.0; +https://enerconsult.lt)",
               "Accept": "text/html,application/xhtml+xml", "Accept-Language": "lt,en;q=0.8"}
    return urlopen(Request(url, headers=headers), timeout=timeout).read().decode("utf-8", "replace")


def site_date(s: str):
    """„2026-12-28“ arba „2026 m. gruodžio 28 d.“ → data; neatpažinus – None."""
    s = _txt(s).lower()
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", s)
    if m:
        y, mo, d = (int(x) for x in m.groups())
    else:
        m = re.search(r"(20\d\d) m\. ([a-ząčęėįšųūž]+) (\d{1,2}) d", s)
        if not m or m.group(2) not in MONTHS_LT:
            return None
        y, mo, d = int(m.group(1)), MONTHS_LT[m.group(2)], int(m.group(3))
    try:
        return datetime(y, mo, d).date()
    except ValueError:
        return None


def parse_site(kind: str, base: str, page: str) -> list[dict]:
    """Naujienų sąrašas iš HTML: [{title, link, date (data arba None), desc}]."""
    out = []
    if kind == "cards":
        # „Litgrid“: <article class=article-card><a href=…>…<p class=article-card__date>2026 m. gruodžio 28 d.</p>…<h3 …>Pavadinimas</h3>
        # „EPSO-G“:  <a class="article-card" href="…">…<time class="article-card__date">2026-12-28</time>…<h3 class="article-card__title">…</h3></a>
        for blk in re.split(r"<(?:article|a)\s[^>]*class=[\"']?article-card[\"'\s>]", page)[1:]:
            blk = blk[:12000]
            h = re.search(r"<h3[^>]*>(.*?)</h3>", blk, re.S)
            l = re.search(r"href=[\"']?(https?://[^\"'\s>]+/naujienos/[^\"'\s>]+)", blk)
            if not l:                                       # nuoroda gali būti pačioje <a class="article-card" href=…> žymoje
                l = re.search(r"^[^>]*href=[\"']?(https?://[^\"'\s>]+)", blk)
            d = re.search(r"article-card__date[\"']?[^>]*>(.*?)<", blk, re.S)
            if h and l and _txt(h.group(1)):
                out.append({"title": _txt(h.group(1)), "link": html.unescape(l.group(1)), "date": site_date(d.group(1)) if d else None, "desc": ""})
    elif kind == "ilte":
        # <a class="one_new list_item" href="/naujienos/47/…:2202">…<div class="date">2026-12-22</div>…<div class="h6" role="heading">Pavadinimas</div>…<div class="short">Įžanga…</div>
        for m in re.finditer(r'<a class="one_new[^"]*" href="([^"]+)">(.*?)</a>', page, re.S):
            blk = m.group(2)
            h = re.search(r'role="heading"[^>]*>(.*?)</div>', blk, re.S)
            d = re.search(r'class="date"[^>]*>(.*?)</div>', blk, re.S)
            sh = re.search(r'class="short"[^>]*>(.*?)</div>', blk, re.S)
            if h and _txt(h.group(1)):
                link = html.unescape(m.group(1))
                if link.startswith("/"):
                    link = re.match(r"https?://[^/]+", base).group(0) + link
                out.append({"title": _txt(h.group(1)), "link": link, "date": site_date(d.group(1)) if d else None,
                            "desc": _txt(sh.group(1))[:400] if sh else ""})
    seen, uniq = set(), []
    for it in out:
        if it["link"] not in seen:
            seen.add(it["link"]); uniq.append(it)
    return uniq


def fetch_sites(today) -> list[dict]:
    """Institucijų svetainių pranešimai, paskelbti per paskutines SITE_DAYS d."""
    import time
    items = []
    for site in SITES:
        name = site["name"]
        try:
            rows = parse_site(site["kind"], site["url"], _get(site["url"]))
        except Exception as exc:                          # šaltinis neatsakė – tęsiama su kitais
            print(f"  ⚠  {name}: {exc}", file=sys.stderr)
            SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": f"{type(exc).__name__}: {str(exc)[:120]}"})
            continue
        if not rows:
            print(f"  ⚠  {name}: puslapio struktūra neatpažinta (0 pranešimų)", file=sys.stderr)
            SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": "puslapio struktūra neatpažinta"})
            continue
        fresh = [r for r in rows if r["date"] and 0 <= (today - r["date"]).days <= SITE_DAYS]
        for r in fresh[:SITE_LEADS] if site.get("lead") else []:
            try:
                time.sleep(2)                              # „Litgrid“ riboja dažnas užklausas
                art = _get(r["link"])
                m = re.search(r'<meta[^>]+property=["\']?og:description["\']?[^>]*content="([^"]*)"', art)
                if m:
                    r["desc"] = _txt(m.group(1))[:500]
                m = re.search(r'<meta[^>]+property=["\']?article:published_time["\']?[^>]*content="([^"]+)"', art)
                if m:
                    r["time"] = datetime.fromisoformat(m.group(1).replace("Z", "+00:00")).astimezone(LT_TZ).strftime("%Y-%m-%d %H:%M")
            except Exception as exc:                      # įžanga neprivaloma
                print(f"  ⚠  {name}: įžangos nepavyko paimti ({str(exc)[:80]})", file=sys.stderr)
        for r in fresh:
            items.append({"source": name, "title": r["title"], "link": r["link"], "desc": r.get("desc", ""),
                          "date": r.get("time") or r["date"].isoformat(), "site": True})
        newest = max((r["date"] for r in rows if r["date"]), default=None)
        print(f"  ✓ {name}: {len(rows)} sąraše, šviežių {len(fresh)}, naujausias {newest}", file=sys.stderr)
        SOURCE_STATUS.append({"šaltinis": name, "rasta": len(rows), "šviežių": len(fresh), "naujausias": newest.isoformat() if newest else None, "klaida": None})
    return items


# ── Institucijų naujienos, surinktos per Jono Chrome ─────────────────────────
# ESO, VERT, Energetikos ministerijos ir APVA svetainių GitHub serveriai nepasiekia (Cloudflare tikrinimas), todėl jų naujienas
# kas rytą paima suplanuota užduotis per Chrome (Jono sprendimas 2026-12-29; rytinis-surinkimas.md, 5 skyrius) ir įrašo į
# data/šaltiniai/institucijų-naujienos.json. Šaltinis, kurio šiandien faile nėra, būsenos suvestinėje rodomas kaip nesurinktas.
COLLECTED = ("ESO", "VERT", "Energetikos ministerija", "APVA")


def fetch_collected(day) -> list[dict]:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "šaltiniai", "institucijų-naujienos.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    ok = isinstance(d, dict) and d.get("data") == day.isoformat()
    src = d.get("šaltiniai") if ok and isinstance(d.get("šaltiniai"), dict) else {}
    items = []
    for name in COLLECTED:
        st = src.get(name)
        if not isinstance(st, dict):
            print(f"  ⚠  {name}: rytinė Chrome užduotis šiandien nesurinko", file=sys.stderr)
            SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": "rytinė Chrome užduotis šiandien nesurinko"})
            continue
        if st.get("klaida"):
            print(f"  ⚠  {name}: {st['klaida']}", file=sys.stderr)
            SOURCE_STATUS.append({"šaltinis": name, "rasta": 0, "klaida": str(st["klaida"])[:120]})
            continue
        fresh, newest = [], None
        for n in d.get("naujienos") or []:
            if not isinstance(n, dict) or n.get("šaltinis") != name:
                continue
            dt = site_date(str(n.get("data") or ""))
            title, link = str(n.get("pavadinimas") or "").strip(), str(n.get("nuoroda") or "")
            if not dt or not title or not link.startswith("https://"):
                continue
            newest = max(newest, dt) if newest else dt
            if 0 <= (day - dt).days <= SITE_DAYS:
                fresh.append({"source": name, "title": title, "link": link, "desc": str(n.get("įžanga") or "")[:500],
                              "date": dt.isoformat(), "site": True})
        print(f"  ✓ {name} (per Chrome): {st.get('rasta', 0)} sąraše, šviežių {len(fresh)}", file=sys.stderr)
        SOURCE_STATUS.append({"šaltinis": name, "rasta": int(st.get("rasta") or 0), "šviežių": len(fresh),
                              "naujausias": newest.isoformat() if newest else None, "klaida": None})
        items += fresh
    return items


_QUOTED = re.compile(r"[„\"]([^„“”\"]{2,48})[“”\"]")


def unquote_names(text: str) -> str:
    """Kabutės nuo įmonių, institucijų ir projektų pavadinimų nuimamos (Jono sprendimas 2026-12-29: Litgrid, ne „Litgrid“).
    Pavadinimu laikomas trumpas (iki 4 žodžių) didžiąja raide ar skaitmeniu prasidedantis tekstas kabutėse be skyrybos ženklų;
    ilgesnės citatos ir dokumentų pavadinimai paliekami su kabutėmis."""
    def rep(m):
        t = m.group(1).strip()
        if t and len(t.split()) <= 4 and (t[0].isupper() or t[0].isdigit()) and not re.search(r"[,.;:!?]", t):
            return t
        return m.group(0)
    return _QUOTED.sub(rep, text or "")


MONTEL_ITEM_RE = re.compile(
    r'<li class="search-results__item">.*?'
    r'href="(?P<href>/news/[^"]+)".*?'
    r'search-results__title">(?P<title>.*?)</div>.*?'
    r'datetime="(?P<dt>[^"]+)".*?'
    r'search-results__excerpt">(?P<excerpt>.*?)</span>',
    re.S,
)


def fetch_montel() -> list[dict]:
    """Montel News straipsniai apie Lietuvą/Baltijos šalis per paskutines MONTEL_DAYS d."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-GB,en;q=0.9",
    }
    cutoff = datetime.now(timezone.utc) - timedelta(days=MONTEL_DAYS)
    found: dict[str, dict] = {}
    answered, errors = 0, []

    for q in MONTEL_QUERIES:
        url = f"https://montelnews.com/search?q={quote(q)}"
        try:
            html_text = urlopen(Request(url, headers=headers), timeout=20).read().decode("utf-8", "replace")
        except Exception as exc:
            print(f"  ⚠  Montel ({q}): {exc}", file=sys.stderr)
            errors.append(str(exc)[:60])
            continue

        matches = list(MONTEL_ITEM_RE.finditer(html_text))
        if not matches:
            print(f"  ⚠  Montel ({q}): paieškos rezultatų struktūra neatpažinta", file=sys.stderr)
            errors.append("struktūra neatpažinta")
            continue
        answered += 1

        fresh = 0
        for m in matches:
            try:
                published = datetime.fromisoformat(m["dt"].replace("Z", "+00:00"))
            except ValueError:
                continue
            if published < cutoff:
                continue
            link = "https://montelnews.com" + m["href"]
            if link in found:
                continue
            clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
            found[link] = {
                "source": "Montel News",
                "title":  clean(m["title"]),
                "link":   link,
                "desc":   clean(m["excerpt"])[:400],
                "date":   published.astimezone(LT_TZ).strftime("%Y-%m-%d %H:%M"),
                "montel": True,
            }
            fresh += 1
        print(f"  ✓ Montel ({q}): {len(matches)} rezultatų, naujų per {MONTEL_DAYS} d.: {fresh}",
              file=sys.stderr)

    items = sorted(found.values(), key=lambda it: it["date"], reverse=True)
    print(f"  ✓ Montel iš viso: {len(items)}", file=sys.stderr)
    SOURCE_STATUS.append({"šaltinis": "Montel News", "rasta": len(items),
                          "klaida": None if answered else "paieška neatsako: " + ", ".join(sorted(set(errors)))[:100]})
    return items


def filter_energy(items: list[dict]) -> list[dict]:
    kw = [k.lower() for k in KEYWORDS]
    def hit(it):
        t = (it["title"] + " " + it["desc"]).lower()
        return any(k in t for k in kw) or bool(KEYWORD_WORDS.search(t))
    return [it for it in items if hit(it)]


_GAS = re.compile(r"\b(?:duj|sgd|skgd)", re.I)
_ELECTRICITY = re.compile(r"\belektr(?!ėn|on)", re.I)          # „elektros“, „elektrinė“, bet ne „Elektrėnai“ ar „elektroninis“


def gas_tariff_only(title, text="") -> bool:
    """Ar naujiena tik apie dujų tarifus ar dujų kainas vartotojams (be elektros). Tokios atmetamos dar prieš atranką, kad tai
    nepriklausytų nuo modelio (Jono sprendimas 2026-12-30). Ta pati taisyklė – ataskaita.gas_tariff_news."""
    t = str(title or "")
    if not _GAS.search(t) or _ELECTRICITY.search(t + " " + str(text or "")):
        return False
    return bool(re.search(r"\btarif", t, re.I) or (re.search(r"\bkain", t, re.I) and re.search(r"buitin|skirstym|vartotoj|gyventoj", t, re.I)))


def shown_before(day, days: int = 3) -> set[str]:
    """Nuorodos, kurios jau buvo ankstesnių dienų ataskaitose (data/archyvas) – kad ta pati naujiena nesikartotų."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "archyvas")
    out: set[str] = set()
    for k in range(1, days + 1):
        try:
            with open(os.path.join(base, f"{(day - timedelta(days=k)).isoformat()}.json"), encoding="utf-8") as f:
                a = json.load(f)
        except (OSError, ValueError):
            continue
        for n in ((a.get("naujienos") or {}).get("naujienos") or []):
            if n.get("nuoroda"):
                out.add(n["nuoroda"])
    return out


def collect(day=None) -> list[dict]:
    day = day or datetime.now(LT_TZ).date()
    raw_items: list[dict] = []
    for name, url in RSS_FEEDS:
        raw_items.extend(fetch_rss(name, url))

    # Deduplikacija pagal nuorodą (tas pats straipsnis keliuose šaltiniuose)
    seen: set[str] = set()
    all_items: list[dict] = []
    for it in raw_items:
        key = it["link"] or it["title"]
        if key and key not in seen:
            seen.add(key)
            all_items.append(it)

    # tik šviežios naujienos (jei data neatpažinta – paliekama)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=FRESH_HOURS)
    fresh = []
    for it in all_items:
        try:
            pub = parsedate_to_datetime(it["date"]) if it.get("date") else None
            if pub is not None and pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pub = None
        if pub is None or pub >= cutoff:
            if pub is not None:
                it["date"] = pub.astimezone(LT_TZ).strftime("%Y-%m-%d %H:%M")
            fresh.append(it)
    print(f"  Šviežių (≤ {FRESH_HOURS} val.): {len(fresh)} iš {len(all_items)}", file=sys.stderr)
    all_items = fresh

    energy = filter_energy(all_items)
    total_dupes = len(raw_items) - len(all_items)
    print(
        f"\n  Iš viso straipsnių: {len(raw_items)} "
        f"(dublikatai: {total_dupes}, unikalūs: {len(all_items)}), "
        f"energetikos: {len(energy)}",
        file=sys.stderr,
    )

    # Montel – jau atrinkta pagal paiešką (angliškai), todėl lietuviškų
    # raktažodžių filtras netaikomas; dedama pirmiau, kad nebūtų nukirpta.
    montel = fetch_montel() if MONTEL_ON else []
    # Institucijų svetainės – taip pat be raktažodžių filtro (atrenka Claude); pirmos, kad nebūtų nukirptos.
    sites = fetch_sites(day) + fetch_collected(day)
    old = shown_before(day)
    out, seen2 = [], set()
    for it in sites + montel + energy:
        key = it.get("link") or it["title"]
        if key in seen2 or (it.get("link") and it["link"] in old):
            continue
        seen2.add(key)
        out.append(it)
    if len(out) < len(sites) + len(montel) + len(energy):
        print(f"  Praleista jau rodytų ar pasikartojančių: {len(sites) + len(montel) + len(energy) - len(out)}", file=sys.stderr)
    kept = [it for it in out if not gas_tariff_only(it.get("title"), it.get("desc"))]
    if len(kept) < len(out):
        print(f"  Praleista dujų tarifų naujienų: {len(out) - len(kept)}", file=sys.stderr)
    return kept


# ── Claude API ────────────────────────────────────────────────────────────────

# Atsakymas imamas per įrankį: API grąžina jau išnagrinėtą JSON, todėl kabutės tekste
# jo nesugadina. Jei modelis įrankio nepanaudoja, bandomas JSON iš teksto.
NEWS_TOOL = {
    "name": "pateikti_naujienas",
    "description": "Pateikti rytinei ataskaitai atrinktas energetikos naujienas.",
    "input_schema": {
        "type": "object",
        "properties": {
            "svarbiausia": {"type": "integer", "description": "Svarbiausios naujienos numeris iš sąrašo."},
            "naujienos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "nr": {"type": "integer", "description": "Numeris iš sąrašo."},
                        "regionas": {"type": "string", "enum": list(REGIONS)},
                        "pavadinimas": {"type": "string"},
                        "santrauka": {"type": "string"},
                        "svarba": {"type": "string", "enum": ["didelė", "vidutinė", "maža"]},
                    },
                    "required": ["nr", "regionas", "pavadinimas", "santrauka", "svarba"],
                },
            },
        },
        "required": ["svarbiausia", "naujienos"],
    },
}


def ask_claude_json(prompt: str, max_tokens: int = 8000) -> dict:
    """Pirmas modelis, kurio atsakymą pavyksta perskaityti; kitaip – atsarginis modelis.
    Naujesni modeliai prieš atsakymą „galvoja“, tie žetonai įskaičiuojami į max_tokens."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    last = None
    for model in (MODEL, MODEL_FALLBACK):
        try:
            msg = client.messages.create(model=model, max_tokens=max_tokens, tools=[NEWS_TOOL],
                                         messages=[{"role": "user", "content": prompt}])
            for b in msg.content:
                if getattr(b, "type", "") == "tool_use" and b.name == NEWS_TOOL["name"] and isinstance(b.input, dict):
                    print(f"  ✓ Claude modelis: {model} (įrankis)", file=sys.stderr)
                    return b.input
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            m = re.search(r"\{.*\}", text, re.S)
            if m:
                data = json.loads(m.group(0))
                print(f"  ✓ Claude modelis: {model} (tekstas)", file=sys.stderr)
                return data
            print(f"  ⚠ Claude ({model}): atsakyme nėra JSON, stop_reason={msg.stop_reason}, "
                  f"blokai={[getattr(b, 'type', '?') for b in msg.content]}", file=sys.stderr)
        except Exception as exc:          # pvz. modelis nepasiekiamas ar JSON sugadintas – bandomas atsarginis
            last = exc
            print(f"  ⚠ Claude ({model}): {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
    raise last or RuntimeError("Claude negrąžino naujienų sąrašo")


def generate_json(news: list[dict], date_lt: str) -> dict:
    """Atrinktos naujienos su regionu ir santrauka. Nuorodos ir šaltiniai imami iš RSS, ne iš modelio."""
    out = {"data": date_lt, "sugeneruota": datetime.now(LT_TZ).isoformat(timespec="seconds"),
           "svarbiausia": None, "naujienos": [], "kandidatų": len(news)}
    if not news:
        return out
    cand = news[:150]
    block = "\n".join(
        # institucijų pranešimų įžanga ilgesnė (iki 500 simbolių) – joje būna rinkos apžvalgos skaičiai
        f"[{i+1}] [{it['source']} · {it.get('date', '')}] {it['title']}\n    {it['desc'][:500 if it.get('site') else 300]}"
        for i, it in enumerate(cand)
    )
    prompt = f"""Tu esi MB Enerconsult energetikos rinkos analitikas. Šiandien {date_lt}.
Pateikiu naujienų sąrašą iš Lietuvos portalų RSS srautų ir institucijų svetainių (šaltiniai Litgrid, EPSO-G, ILTE, ESO, VERT,
Energetikos ministerija, APVA).

Atrink iki 8 svarbiausių energetikos naujienų rytinei ataskaitai Lietuvos energetikos verslui
(elektra, saulė, vėjas, kaupikliai, tinklai, reguliavimas, elektros kainos). Skaitytojai daugiausia dirba su
atsinaujinančia energetika ir kaupikliais.
Nesusijusias naujienas praleisk. Šilumos ūkio naujienų (centralizuotas šildymas, šilumos kainos, katilinės,
biokuras šilumai, pastatų šildymas) neįtrauk, nebent jos tiesiogiai susijusios su elektra (kogeneracija,
šilumos siurbliai, elektrodiniai katilai, kaupimas).
Dujų naujienų (dujų tarifai ir skirstymo kainos, dujų tinklai ir saugyklos, tiekimo sutartys, telkiniai, SGD terminalai,
dujų bendrovių projektai ir rezultatai) taip pat neįtrauk. Išimtys – tik tada, kai naujiena tiesiogiai susijusi su elektra:
dujinės elektrinės arba didmeninės dujų kainos ar tiekimo pokytis, galintis keisti elektros kainą Lietuvoje.
Svarbios ir energetikos bendrovių bei institucijų naujienos: vadovų
pasikeitimai, strateginiai sprendimai, finansiniai rezultatai, investicijos (Ignitis grupė, ESO, Litgrid,
EPSO-G, VERT, Energetikos ministerija ir pan.).
Pirminių šaltinių pranešimai skaitytojui ypač svarbūs: perdavimo tinklo plėtra ir rekonstrukcijos, lankstumo ir
balansavimo rinka, pralaidumai, prijungimo sąlygos ir metodikos, viešosios konsultacijos, suderintos tinklų investicijos,
įstatymų pakeitimai, rinkos apžvalgos. Litgrid savaitės rinkos apžvalgą (kaip per
savaitę keitėsi elektros kaina, poreikis ir gamyba) įtrauk visada, kai ji yra sąraše, ir santraukoje pasakyk, kiek
keitėsi kaina ir dėl ko. Jei ta pati žinia yra ir portale, ir institucijos svetainėje, rinkis institucijos pranešimą.
VERT ir APVA skelbia ir vandens, šilumos, atliekų bei aplinkos naujienas – jų neįtrauk; buitiniams vartotojams skirtų
priminimų ir patarimų (deklaruoti rodmenis, taupyti elektrą ir pan.) taip pat neįtrauk.
Finansavimo naujienas (ILTE ir pan.) įtrauk tik tada, kai jos apie energetikos ar infrastruktūros projektų ir
investicinių fondų finansavimą; žemės ūkio, būsto ir kitų sričių – ne.
Pageidaujama apimtis: apie 70 % Lietuva, 15 % kaimynai, 10 % Europa, 5 % pasaulis;
energetikoje – daugiausia elektra, iškastiniam kurui (nafta, dujos) – ne daugiau kaip viena naujiena ir tik tada, kai ji
svarbi. Jei tinkamų naujienų mažiau – pateik mažiau.
Ta pati tema neturi kartotis.

Kiekvienai atrinktai naujienai:
- "nr": numeris iš sąrašo;
- "regionas": "Lietuva"; "Kaimynai" – TIK Latvija, Estija, Lenkija, Švedija, Suomija ir visas Baltijos regionas;
  "Europa" – ES ir kitos Europos šalys (pvz., Vokietija, Ukraina, Moldova); "Pasaulis" – visa kita;
- "pavadinimas": trumpas pavadinimas lietuviškai;
- "santrauka": vienas ar du sakiniai lietuviškai TIK iš pateikto pavadinimo ir aprašo – jokių
  skaičių, faktų ar vertinimų, kurių tekste nėra; nerašyk, iš kur informacija (pvz. „pasak pavadinimo“);
- "svarba": "didelė", "vidutinė" arba "maža" Lietuvos energetikos verslui.
Vieną naujieną pažymėk kaip svarbiausią laukelyje "svarbiausia" (jos nr).

Rašyba: lietuviški skaičiai (dešimtainis kablelis, tarpas prieš %), jokio teksto didžiosiomis
raidėmis, prieš vienintelį jungtuką „ir“ kablelio nedėk. Kabutėms tekste naudok tik „ ir “.
Įmonių, institucijų, projektų ir produktų pavadinimų į kabutes nedėk, net jei šaltinyje jie kabutėse:
rašyk Litgrid, Ignitis grupė, Amber Grid, Harmony Link – ne „Litgrid“, „Ignitis grupė“.

Rezultatą pateik vieną kartą iškviesdamas įrankį pateikti_naujienas. Jei įrankio panaudoti
negali, grąžink tik JSON be paaiškinimų, pvz.:
{{"svarbiausia": 4, "naujienos": [{{"nr": 4, "regionas": "Lietuva", "pavadinimas": "…", "santrauka": "…", "svarba": "didelė"}}]}}

NAUJIENOS:
{block}"""
    data = ask_claude_json(prompt)
    items, top = [], None
    for row in data.get("naujienos", []):
        try:
            src = cand[int(row["nr"]) - 1]
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        reg = row.get("regionas")
        if reg not in REGIONS or not row.get("pavadinimas") or not row.get("santrauka"):
            continue
        if int(row["nr"]) == data.get("svarbiausia"):
            top = len(items)
        items.append({
            "regionas": reg,
            "pavadinimas": unquote_names(row["pavadinimas"].strip()),
            "santrauka": unquote_names(row["santrauka"].strip()),
            "svarba": row.get("svarba") if row.get("svarba") in ("didelė", "vidutinė", "maža") else None,
            "šaltinis": src["source"],
            "nuoroda": src.get("link") or None,
            "paskelbta": src.get("date") or None,
        })
    out["naujienos"] = items
    out["svarbiausia"] = top
    return out


def render_md(res: dict) -> str:
    L = [f"# Naujienų brifingas — {res['data']}", ""]
    if not res["naujienos"]:
        L.append("Šiandien energetikos naujienų nerasta.")
    for reg in REGIONS:
        rows = [n for n in res["naujienos"] if n["regionas"] == reg]
        if not rows:
            continue
        L += [f"## {reg}", ""]
        for n in rows:
            title = f"[**{n['pavadinimas']}**]({n['nuoroda']})" if n.get("nuoroda") else f"**{n['pavadinimas']}**"
            L += [title, f"{n['santrauka']} _{n['šaltinis']}{', ' + n['paskelbta'] if n.get('paskelbta') else ''}_", ""]
    L += ["---", f"_Generuota automatiškai {res['data']} · MB Enerconsult_"]
    return "\n".join(L)


# ── Pagrindinis srautas ───────────────────────────────────────────────────────

def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    date_str = args[0] if args else datetime.now(LT_TZ).strftime("%Y-%m-%d")
    print(f"📡 Naujienų brifingas {date_str}", file=sys.stderr)

    try:
        day = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        day = datetime.now(LT_TZ).date()
    news = collect(day)
    try:
        res = generate_json(news, date_str)
    except Exception as exc:              # ataskaita gaminama ir be naujienų bloko
        print(f"  ⚠ Naujienų atrinkti nepavyko: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        res = {"data": date_str, "sugeneruota": datetime.now(LT_TZ).isoformat(timespec="seconds"),
               "svarbiausia": None, "naujienos": [], "kandidatų": len(news), "klaida": type(exc).__name__}
    print(f"  Atrinkta naujienų: {len(res['naujienos'])}", file=sys.stderr)

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "naujienos.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    # šaltinių būsena rytinei suvestinei: kuris šaltinis kiek pateikė, kuris neatsakė, iš kurių atrinkta
    picked: dict[str, int] = {}
    for n in res["naujienos"]:
        picked[n["šaltinis"]] = picked.get(n["šaltinis"], 0) + 1
    with open(os.path.join(out_dir, "naujienų-šaltiniai.json"), "w", encoding="utf-8") as f:
        json.dump({"data": date_str, "kandidatų": len(news), "atrinkta": len(res["naujienos"]), "klaida": res.get("klaida"),
                   "šaltiniai": [dict(x, atrinkta=picked.get(x["šaltinis"], 0)) for x in SOURCE_STATUS]}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    md = render_md(res)
    with open(os.path.join(out_dir, "naujienų-brifingas.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print("\n✅ Išsaugota → data/naujienos.json, data/naujienų-brifingas.md", file=sys.stderr)


if __name__ == "__main__":
    main()
