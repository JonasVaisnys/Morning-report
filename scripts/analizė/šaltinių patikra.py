#!/usr/bin/env python3
"""Vienkartinė patikra: kurie naujienų ir teisės aktų šaltiniai pasiekiami iš GitHub serverių ir kokia jų forma.
Rezultatas – data/bandymai/šaltinių-patikra.json (tik antraštės, nuorodos ir trumpa pradžia). Pagrindinės šakos neliečia."""
import html, json, os, re, time
from urllib.parse import urljoin, urlsplit
import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; EnerconsultBot/1.0; +https://enerconsult.lt)",
      "Accept": "text/html,application/xhtml+xml,application/xml,application/json;q=0.9,*/*;q=0.8", "Accept-Language": "lt,en;q=0.8"}
URLS = [
    "https://www.litgrid.eu/naujienos",
    "https://www.litgrid.eu/feed/",
    "https://www.litgrid.eu/naujienos/feed/",
    "https://www.litgrid.eu/wp-json/wp/v2/posts?per_page=8&_fields=id,date,link,title",
    "https://www.litgrid.eu/wp-json/wp/v2/types",
    "https://www.litgrid.eu/naujienos/sventine-savaite-del-mazesnio-poreikio-elektros-kaina-sumazejo-37-procentais",
    "https://ilte.lt/naujienos/47",
    "https://www.eso.lt/",
    "https://www.vert.lt/",
    "https://enmin.lrv.lt/lt/naujienos/",
    "https://www.epsog.lt/",
    "https://ignitisgrupe.lt/lt/naujienos",
    "https://www.ena.lt/naujienos/",
    "https://apva.lrv.lt/lt/naujienos/",
    "https://energetika.lt/category/naujienos/feed/",
    "https://www.baltpool.eu/lt/rss/",
    "https://www.lrt.lt/naujienos/verslas?rss",
    "https://www.e-tar.lt/portal/lt/legalAct/50f91a92029211f29a72d689fff05cbf",
    "https://www.e-tar.lt/rs/legalact/50f91a92029211f29a72d689fff05cbf/",
    "https://e-seimas.lrs.lt/portal/legalAct/lt/TAD/50f91a92029211f29a72d689fff05cbf",
]

def text_of(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

out, last = [], {}
for url in URLS:
    host = urlsplit(url).netloc
    wait = 3.0 - (time.time() - last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    rec = {"url": url}
    try:
        r = requests.get(url, headers=UA, timeout=25, allow_redirects=True)
        last[host] = time.time()
        body = r.text or ""
        rec.update({"status": r.status_code, "galutinis": r.url, "tipas": r.headers.get("content-type", ""), "baitų": len(r.content),
                    "serveris": r.headers.get("server", "")})
        m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
        rec["title"] = text_of(m.group(1))[:160] if m else None
        ct = rec["tipas"].lower()
        if "json" in ct:
            try:
                j = r.json()
                rec["json"] = (j[:8] if isinstance(j, list) else {k: (list(v.keys())[:12] if isinstance(v, dict) else str(v)[:120]) for k, v in list(j.items())[:20]})
            except ValueError:
                rec["json_klaida"] = body[:300]
        elif "xml" in ct or body.lstrip().startswith("<?xml") or "<rss" in body[:500]:
            items = re.findall(r"<item\b.*?</item>|<entry\b.*?</entry>", body, re.S)
            rec["rss_elementų"] = len(items)
            rec["rss"] = [{"t": text_of((re.search(r"<title[^>]*>(.*?)</title>", it, re.S) or [None, ""])[1])[:140],
                           "d": text_of((re.search(r"<(?:pubDate|published|updated)[^>]*>(.*?)</", it, re.S) or [None, ""])[1])[:40],
                           "l": text_of((re.search(r"<link[^>]*>(.*?)</link>", it, re.S) or [None, ""])[1])[:200]} for it in items[:8]]
        else:
            links = []
            for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', body, re.S | re.I):
                t = text_of(m.group(2))
                if 28 <= len(t) <= 220:
                    links.append({"l": urljoin(r.url, html.unescape(m.group(1)))[:220], "t": t[:170]})
            seen, uniq = set(), []
            for x in links:
                if x["l"] not in seen:
                    seen.add(x["l"]); uniq.append(x)
            rec["nuorodų"] = len(uniq); rec["nuorodos"] = uniq[:30]
            rec["datos"] = re.findall(r"20\d\d[-./ ]\d\d[-./ ]\d\d|20\d\d m\. [a-ząčęėįšųūž]+ \d{1,2} d\.", body)[:12]
            rec["feed_nuorodos"] = re.findall(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]*href="([^"]+)"', body)[:5]
            rec["pradžia"] = text_of(body)[:500]
            if "legalact" in url.lower() or "litgrid.eu/naujienos/" in url:
                rec["tekstas"] = text_of(re.sub(r"<(script|style)\b.*?</\1>", " ", body, flags=re.S | re.I))[:1800]
    except Exception as e:                                  # noqa: BLE001 – patikrai svarbi bet kokia klaida
        rec["klaida"] = f"{type(e).__name__}: {str(e)[:200]}"
    print(rec.get("status"), rec.get("baitų"), url, rec.get("klaida") or "", flush=True)
    out.append(rec)

os.makedirs("data/bandymai", exist_ok=True)
with open("data/bandymai/šaltinių-patikra.json", "w", encoding="utf-8") as f:
    json.dump({"atlikta": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rezultatai": out}, f, ensure_ascii=False, indent=1)
