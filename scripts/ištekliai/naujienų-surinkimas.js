// Institucijų naujienų surinkimas per Claude in Chrome: ESO, VERT, Energetikos ministerija, APVA.
// GitHub serverių šios svetainės neįsileidžia (Cloudflare tikrinimas), todėl jų naujienas kas rytą paima suplanuota užduotis
// per Jono Chrome (Jono sprendimas 2026-12-29; žr. rytinis-surinkimas.md, 5 skyrius).
// Tas pats skriptas vykdomas kiekvieno šaltinio naujienų puslapyje – tinklalapį jis atpažįsta pats, konstantų nereikia:
//   https://enmin.lrv.lt/lt/naujienos/                              (skaitomas to paties tinklalapio RSS /lt/naujienos/rss/)
//   https://apva.lrv.lt/lt/naujienos-24316/                         (RSS /lt/naujienos-24316/rss/)
//   https://www.eso.lt/naujienos/637                                (sąrašas puslapyje, įžanga – iš pranešimo puslapio)
//   https://www.vert.lt/Puslapiai/statine/naujienu-archyvas.aspx    (sąrašas puslapyje, data – nuorodoje, įžanga – iš pranešimo puslapio)
// Imamos paskutinių 2 dienų naujienos (neprivaloma konstanta NUO = "YYYY-MM-DD" pakeičia pradžios datą).
// Darbas vyksta fone: skriptas iškart grąžina „paleista“, o būseną rašo į window.__nauj:
//   {būsena: "vyksta"} → {būsena: "baigta", kvitas: "<kvitas>"} arba {būsena: "klaida", klaida: "..."}.
// Rezultatas (JSON) įrašomas į patį puslapį (<pre id="nauj">) – jį reikia perskaityti įrankiu get_page_text ir įrašyti
// skriptu naujienų-įrašymas.py, kuris pagal kvitą patikrina kontrolinę sumą. Tik skaitoma: nieko nepildoma ir nesiunčiama.
window.__nauj = { "būsena": "vyksta" };
(async () => {
  const host = location.hostname.replace(/^www\./, "");
  const pad = n => String(n).padStart(2, "0");
  const iso = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const nuo = (typeof NUO !== "undefined" && /^\d{4}-\d{2}-\d{2}$/.test(NUO)) ? NUO : iso(new Date(Date.now() - 2 * 864e5));
  const txt = s => (s || "").replace(/[\u200b\u00ad]/g, "").replace(/\s+/g, " ").trim();
  const plain = h => txt(new DOMParser().parseFromString(h || "", "text/html").body.textContent);
  const MEN = { sausio: 1, vasario: 2, kovo: 3, "balandžio": 4, "gegužės": 5, "birželio": 6, liepos: 7, "rugpjūčio": 8, "rugsėjo": 9, spalio: 10, "lapkričio": 11, "gruodžio": 12 };
  const page = async (u, ms) => {
    const c = new AbortController();
    const t = setTimeout(() => c.abort(), ms);
    try {
      const r = await fetch(u, { signal: c.signal, credentials: "same-origin" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      return await r.text();
    } finally { clearTimeout(t); }
  };
  let name, items = [], lead = null;
  if (host === "enmin.lrv.lt" || host === "apva.lrv.lt") {
    name = host === "enmin.lrv.lt" ? "Energetikos ministerija" : "APVA";
    const feed = host === "enmin.lrv.lt" ? "/lt/naujienos/rss/" : "/lt/naujienos-24316/rss/";
    const doc = new DOMParser().parseFromString(await page(feed, 15000), "text/xml");
    for (const it of doc.querySelectorAll("item")) {
      const g = n => ((it.querySelector(n) || {}).textContent || "").trim();
      const d = new Date(g("pubDate"));
      // aprašas RSS sraute – HTML su dar kartą užkoduotais ženklais (&scaron;), todėl atkoduojama du kartus
      if (!isNaN(d)) items.push({ d: iso(d), t: txt(g("title")), u: g("link"), l: plain(plain(g("description"))) });
    }
  } else if (host === "eso.lt") {
    name = "ESO";
    for (const a of document.querySelectorAll("a.news__item")) {
      const m = txt((a.querySelector(".date-block") || a).textContent).toLowerCase().match(/(20\d\d) m\. ([a-ząčęėįšųūž]+) (\d{1,2}) d/);
      const t = txt((a.querySelector(".title") || {}).textContent);
      if (m && MEN[m[2]] && t) items.push({ d: `${m[1]}-${pad(MEN[m[2]])}-${pad(+m[3])}`, t, u: a.href, l: "" });
    }
    lead = doc => [...doc.querySelectorAll(".content__text p")].map(p => txt(p.textContent)).find(s => s.length > 60) || "";
  } else if (host === "vert.lt") {
    name = "VERT";
    const re = /\/Puslapiai\/naujienos\/\d{4}-metai\/(\d{4}-\d{2}-\d{2})\//;
    for (const a of document.querySelectorAll("a[href]")) {
      const m = a.href.match(re), t = txt(a.textContent);
      if (m && t.length >= 10) items.push({ d: m[1], t, u: a.href, l: "" });
    }
    lead = doc => [...doc.querySelectorAll(".ms-rtestate-field p")].map(p => txt(p.textContent)).find(s => s.length > 60) || "";
  } else {
    throw new Error("šiam tinklalapiui taisyklių nėra: " + host);
  }
  const rasta = items.length;
  const seen = new Set();
  items = items.filter(x => x.d >= nuo && /^https:\/\//.test(x.u) && x.t.length >= 10 && !seen.has(x.u) && seen.add(x.u)).slice(0, 8);
  if (lead) {
    const t0 = Date.now();
    for (const x of items.slice(0, 6)) {
      if (Date.now() - t0 > 30000) break;
      try { x.l = lead(new DOMParser().parseFromString(await page(x.u, 6000), "text/html")); } catch (e) { /* įžanga neprivaloma */ }
    }
  }
  const obj = {
    "šaltinis": name, nuo, surinkta: new Date().toISOString(), rasta,
    naujienos: items.map(x => ({ data: x.d, pavadinimas: x.t, nuoroda: x.u, "įžanga": (x.l || "").slice(0, 360) })),
  };
  // kontrolinė suma – nuo glausto JSON (be tarpų), kad tarpų ar eilučių pokyčiai skaitant puslapį jos nekeistų
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  const dv = new DataView(await crypto.subtle.digest("SHA-256", bytes));
  const sha = [0, 1, 2, 3, 4, 5, 6, 7].map(i => dv.getUint32(i * 4));
  document.title = "naujienos";
  document.body.innerHTML = "";
  const pre = document.createElement("pre");
  pre.id = "nauj";
  pre.textContent = JSON.stringify(obj, null, 1);
  document.body.appendChild(pre);
  return JSON.stringify({ "šaltinis": name, rasta, nauju: obj.naujienos.length, baitai: bytes.length, sha });
})().then(
  k => { window.__nauj = { "būsena": "baigta", kvitas: k }; },
  e => { window.__nauj = { "būsena": "klaida", klaida: String(e && e.message || e) }; },
);
"paleista";
