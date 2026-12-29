// Rytinis TAR surinkimas per Claude in Chrome (lietuviškas IP – data.gov.lt užkarda nepraleidžia GitHub serverių).
// Du šaltiniai, tas pats rezultatas:
//   SALTINIS = "data.gov.lt" – vykdoma kortelėje, atidarytoje https://get.data.gov.lt/ (atvirų duomenų API, viena užklausa);
//   SALTINIS = "e-tar"       – vykdoma kortelėje, atidarytoje https://www.e-tar.lt/portal/lt/newLegalActs?showByValidDate=false
//                              („Naujausi teisės aktai“: valstybės institucijų ir savivaldybių aktai, puslapiai po 20, naujausi viršuje).
//   data.gov.lt aktų rinkinys dažnai neatsako (2026-12-22 net limit(1) nepateikė per 2 min., vėliau HTTP 500) ir aktus įkelia su
//   kelių dienų vėlavimu, todėl jam nepavykus imama iš e-TAR.
// Prieš šį tekstą įterpiama: const R = <scripts/ištekliai/teisės-aktų-atranka.json>; const NUO = "YYYY-MM-DD"; const IKI = "YYYY-MM-DD";
//   const SALTINIS = "data.gov.lt" arba "e-tar";
// Darbas vyksta fone: skriptas iškart grąžina „paleista“, o būseną rašo į window.__tar:
//   {būsena: "vyksta"} → {būsena: "baigta", kvitas: "<kvitas>"} arba {būsena: "klaida", klaida: "..."}.
//   Būseną tikrinti trumpu javascript_tool kvietimu `JSON.stringify(window.__tar)` kas ~10 s
//   (ilgai laukiantis javascript_tool kvietimas po 45 s nutrūksta ir „užšaldo“ kortelę – patikrinta 2026-12-22).
// Rezultatas (JSON) įrašomas į patį puslapį (<pre id="tar">) – jį reikia perskaityti įrankiu get_page_text.
// Nuo 2026-12-29 po JSON puslapyje dar yra žymė =====TEKSTAI===== ir aktų teksto ištraukos (eilutė „<TAR kodas> >>> <ištrauka>“) –
// iš jų „teisės aktų aprašai.py“ sukuria eilutę „apie ką“. Ištraukos imamos tik e-TAR kortelėje (/rs/legalact/<id>/, tas pats tinklalapis),
// tik ataskaitose rodomų sričių aktams. Tai neprivaloma dalis: jos klaidos pagrindinio rezultato ir kvito nekeičia.
// Kvitas {nuo, iki, viso, aktu, baitai, sha} trumpas: javascript_tool ilgą atsakymą nukerta (~1000 simb.),
// o tekstą su ilgais šešioliktainiais kodais (e-TAR nuorodos) blokuoja. Pagal kvitą scripts/ištekliai/tar-įrašymas.py patikrina,
// ar perskaitytas tekstas nepakito, ir tik tada įrašo data/šaltiniai/tar.json.
window.__tar = { "būsena": "vyksta", "šaltinis": SALTINIS, "pradėta": new Date().toISOString() };
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  // ── data.gov.lt: viena užklausa, ne ilgiau kaip 150 s ──
  async function isDataGov() {
    const D = "/datasets/gov/lrsk/teises_aktai/Dokumentas";
    const F = "select(_id,nuoroda,pavadinimas,rusis,priemusi_inst,parengusi_inst,priimtas,paskelbta_tar,isigalioja,tar_kodas,atv_dok_nr,galioj_busena)";
    const url = `${D}?${F}&paskelbta_tar>="${NUO}"&paskelbta_tar<"${IKI}"&limit(5000)`;
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 150000);
    let resp;
    try {
      resp = await fetch(url, { headers: { Accept: "application/json" }, signal: ctl.signal });
    } catch (e) {
      throw new Error(ctl.signal.aborted ? "data.gov.lt neatsakė per 150 s" : `data.gov.lt: ${e.message}`);
    } finally {
      clearTimeout(timer);
    }
    if (!resp.ok) throw new Error(`data.gov.lt HTTP ${resp.status}`);
    return { rows: (await resp.json())._data || [], pavadinimas: "data.gov.lt TAR" };
  }

  // ── e-TAR „Naujausi teisės aktai“: verčiami puslapiai, kol registracijos data tampa ankstesnė už NUO ──
  async function isEtar() {
    if (!window.PrimeFaces || !location.pathname.includes("newLegalActs")) throw new Error("e-TAR: kortelėje ne „Naujausi teisės aktai“ puslapis");
    const rows = [], seen = new Set();
    for (const tab of [0, 1]) {  // 0 – valstybės institucijų ir įstaigų, 1 – savivaldybių teisės aktai
      const id = `contentForm:newLegalActsTabs:${tab}:newLegalActsTable`;
      const w = PrimeFaces.widgets[`widget_contentForm_newLegalActsTabs_${tab}_newLegalActsTable`];
      if (!w || !document.getElementById(id)) throw new Error(`e-TAR: nerasta ${tab}-oji lentelė`);
      // numatytasis laikotarpis – paskutinis mėnuo; jis turi apimti NUO
      const nuoLaukas = [...document.querySelectorAll(`input[name^="contentForm:newLegalActsTabs:${tab}:"][name$="calendar_input"]`)][0];
      if (!nuoLaukas || !(nuoLaukas.value <= NUO)) throw new Error(`e-TAR: lentelės laikotarpis prasideda ${nuoLaukas && nuoLaukas.value}, vėliau nei ${NUO}`);
      const table = () => document.getElementById(id);
      const head = [...table().querySelectorAll("thead th")].map(th => th.textContent.replace(/\s+/g, " ").trim());
      const col = name => { const i = head.findIndex(h => h.startsWith(name)); if (i < 0) throw new Error(`e-TAR: nerastas stulpelis „${name}“`); return i; };
      const C = { rusis: col("Rūšis"), pav: col("Pavadinimas"), nr: col("Įstaigos suteiktas"), priimtas: col("Priėmimo data"), reg: col("Registracijos data"), isig: col("Įsigaliojimo data") };
      const pages = w.paginator.getPageCount ? w.paginator.getPageCount() : Math.ceil(w.cfg.paginator.rowCount / w.cfg.paginator.rows);
      let prevReg = "9999-99-99";
      for (let page = 0; page < pages; page++) {
        if (page > 0 || (w.paginator.getCurrentPage ? w.paginator.getCurrentPage() : 0) !== 0) {
          const before = table().querySelector("tbody tr").textContent;
          w.paginator.setPage(page);
          const t0 = Date.now();
          while (table().querySelector("tbody tr").textContent === before) {
            if (Date.now() - t0 > 20000) throw new Error(`e-TAR: ${tab}-osios lentelės ${page + 1} puslapis neįsikėlė per 20 s`);
            await sleep(250);
          }
          await sleep(150);
        }
        let older = false;
        for (const tr of table().querySelectorAll("tbody tr")) {
          const td = tr.querySelectorAll("td");
          if (td.length < head.length) continue;  // „Įrašų nerasta“
          const txt = i => td[i].textContent.replace(/\s+/g, " ").trim();  // textContent: neaktyvaus skirtuko innerText kitoks
          const reg = txt(C.reg);
          if (!/^\d{4}-\d{2}-\d{2}$/.test(reg)) throw new Error(`e-TAR: netikėta registracijos data „${reg}“`);
          if (reg > prevReg) throw new Error("e-TAR: aktai surikiuoti ne nuo naujausių");
          prevReg = reg;
          if (reg < NUO) { older = true; continue; }
          if (reg >= IKI) continue;
          const a = td[C.pav].querySelector("a[href*='/legalAct/']");
          if (!a) throw new Error("e-TAR: akto eilutėje nėra nuorodos");
          const hash = a.getAttribute("href").split("/legalAct/")[1].split(/[?#]/)[0];
          if (seen.has(hash)) continue;
          seen.add(hash);
          // langelis: <a>pavadinimas</a><br> Priėmė <institucija><br>Identifikacinis kodas <kodas>
          const rest = txt(C.pav).slice(a.textContent.replace(/\s+/g, " ").trim().length);
          const pr = ((rest.match(/Priėmė\s+(.*?)\s*(?:Identifikacinis kodas|$)/) || [])[1] || "").trim();
          const kodas = (rest.match(/Identifikacinis kodas\s+(\S+)/) || [])[1] || "";
          rows.push({
            pavadinimas: a.textContent.replace(/\s+/g, " ").trim(), rusis: txt(C.rusis), priemusi_inst: pr, parengusi_inst: "",
            priimtas: txt(C.priimtas) || null, paskelbta_tar: reg, isigalioja: txt(C.isig) || null,
            tar_kodas: kodas || null, atv_dok_nr: txt(C.nr) || null, nuoroda: `https://e-tar.lt/portal/lt/legalAct/${hash}`,
          });
        }
        if (older) break;
      }
    }
    return { rows, pavadinimas: "e-TAR (Naujausi teisės aktai)" };
  }

  const { rows, pavadinimas } = SALTINIS === "e-tar" ? await isEtar() : await isDataGov();
  const low = s => (s || "").toLowerCase();
  function sritis(d) {
    const t = low(d.pavadinimas), pi = low(d.priemusi_inst) + " " + low(d.parengusi_inst);
    if (R["neįtraukti_pavadinime"].some(k => t.includes(k))) return null;
    if (R["neįtraukti_institucijos"].some(k => pi.includes(k))) return null;
    if (pi.includes("valstybinė energetikos reguliavimo taryba") && R["vert_ne_energetika"].some(k => t.includes(k))) return null;
    for (const [s, kws] of R["sritys"]) if (kws.some(k => t.includes(k))) return s;
    return R["visada_institucijos"].some(k => pi.includes(k)) ? "Kita energetika" : null;
  }
  const order = R["sritys"].map(x => x[0]);
  const aktai = rows
    .map(d => ({ ...d, sritis: sritis(d) }))
    .filter(d => d.sritis)
    .sort((a, b) => (a.paskelbta_tar || "").localeCompare(b.paskelbta_tar || "") || order.indexOf(a.sritis) - order.indexOf(b.sritis))
    .map(d => ({
      pavadinimas: d.pavadinimas, sritis: d.sritis, rusis: d.rusis, priemusi_inst: d.priemusi_inst,
      priimtas: d.priimtas, paskelbta_tar: d.paskelbta_tar, isigalioja: d.isigalioja,
      tar_kodas: d.tar_kodas, atv_dok_nr: d.atv_dok_nr, nuoroda: d.nuoroda,
    }));
  // ── teksto ištraukos eilutei „apie ką“ (neprivaloma; žr. antraštę) ──
  const tekstai = [];
  try {
    if (SALTINIS === "e-tar") {
      const hidden = R["nerodyti_sričių"] || [];
      // TURI (neprivaloma) – aktų kodai, kuriems eilutė „apie ką“ jau sukurta iš teksto: jų ištraukų nebereikia,
      // todėl kasdien perrašomos tik naujų aktų ištraukos (konstantą išspausdina „tar-įrašymas.py --turi“)
      const turi = (typeof TURI !== "undefined" && Array.isArray(TURI)) ? TURI : [];
      const want = aktai.filter(a => a.tar_kodas && !hidden.includes(a.sritis) && !turi.includes(a.tar_kodas)).slice(-16);  // naujausi – sąrašo gale
      const t0 = Date.now();
      for (const a of want) {
        if (Date.now() - t0 > 40000) break;
        const ctl = new AbortController();
        const timer = setTimeout(() => ctl.abort(), 6000);
        try {
          const hash = a.nuoroda.split("/legalAct/")[1];
          const r = await fetch(`/rs/legalact/${hash}/`, { signal: ctl.signal, credentials: "same-origin" });
          if (!r.ok) continue;
          const doc = new DOMParser().parseFromString(await r.text(), "text/html");
          doc.querySelectorAll("script,style").forEach(e => e.remove());
          let t = (doc.body ? doc.body.textContent : "").replace(/\s+/g, " ").trim();
          // antraštė (pavadinimas, data, numeris, vieta) praleidžiama – ji jau yra pavadinime
          const m = t.match(/\d{4} m\. \S+ \d{1,2} d\. Nr\. \S+(?: [A-ZĄČĘĖĮŠŲŪŽ][a-ząčęėįšųūž]+)?/);
          if (m && m.index < 1200) t = t.slice(m.index + m[0].length).trim();
          // įžanga („Vadovaudamasis … įstatymo … straipsniu“) praleidžiama: ištrauka pradedama nuo to, kas nusprendžiama
          if (/^(Vadovaudam|Įgyvendindam|Atsižvelgdam|Siekdam|Remdam)/.test(t)) {
            const v = t.slice(0, 4000).search(/n ?u ?s ?p ?r ?e ?n ?d ?ž ?i ?[au]|n ?u ?t ?a ?r ?i ?a|į ?s ?a ?k ?a ?u|t ?v ?i ?r ?t ?i ?n ?[ua]|p ?a ?k ?e ?i ?č ?i ?[ua]/i);
            if (v > 60) t = t.slice(v).trim();
          }
          t = t.replace(/>>>/g, "").slice(0, 520).trim();
          if (t.length >= 40) tekstai.push(`${a.tar_kodas} >>> ${t}`);
        } catch (e) { /* neprivaloma */ } finally {
          clearTimeout(timer);
        }
      }
    }
  } catch (e) { /* neprivaloma */ }
  const perDay = {};
  for (const d of rows) perDay[d.paskelbta_tar] = (perDay[d.paskelbta_tar] || 0) + 1;
  const obj = { "šaltinis": pavadinimas, nuo: NUO, iki: IKI, surinkta: new Date().toISOString(), viso: rows.length, pagal_dieną: perDay, aktai };
  // kontrolinė suma – nuo glausto JSON (be tarpų), kad tarpų ar eilučių pokyčiai skaitant puslapį jos nekeistų
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  const dv = new DataView(await crypto.subtle.digest("SHA-256", bytes));
  const sha = [0, 1, 2, 3, 4, 5, 6, 7].map(i => dv.getUint32(i * 4));
  document.title = "tar";
  document.body.innerHTML = "";
  const pre = document.createElement("pre");
  pre.id = "tar";
  pre.textContent = JSON.stringify(obj, null, 1);
  document.body.appendChild(pre);
  if (tekstai.length) {
    const pre2 = document.createElement("pre");
    pre2.id = "tekstai";
    pre2.textContent = "=====TEKSTAI=====\n" + tekstai.join("\n");
    document.body.appendChild(pre2);
  }
  return JSON.stringify({ nuo: NUO, iki: IKI, viso: rows.length, aktu: aktai.length, baitai: bytes.length, sha });
})().then(
  k => { window.__tar = { "būsena": "baigta", "šaltinis": SALTINIS, kvitas: k }; },
  e => { window.__tar = { "būsena": "klaida", "šaltinis": SALTINIS, klaida: String(e && e.message || e) }; },
);
"paleista";
