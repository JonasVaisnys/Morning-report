// Rytinis TAR surinkimas per Claude in Chrome (lietuviškas IP – data.gov.lt užkarda nepraleidžia GitHub serverių).
// Vykdoma kortelėje, atidarytoje https://get.data.gov.lt/ (tas pats šaltinis, todėl CORS netrukdo).
// Prieš šį tekstą įterpiama: const R = <scripts/ištekliai/teisės-aktų-atranka.json>; const NUO = "YYYY-MM-DD"; const IKI = "YYYY-MM-DD";
// Rezultatas (JSON) įrašomas į patį puslapį (<pre id="tar">) – jį reikia perskaityti įrankiu get_page_text.
// Pati funkcija grąžina tik trumpą kvitą {nuo, iki, viso, aktu, baitai, sha}: javascript_tool ilgą atsakymą nukerta (~1000 simb.),
// o tekstą su ilgais šešioliktainiais kodais (e-TAR nuorodos) blokuoja. Pagal kvitą scripts/ištekliai/tar-įrašymas.py patikrina,
// ar perskaitytas tekstas nepakito, ir tik tada įrašo data/šaltiniai/tar.json.
const D = "/datasets/gov/lrsk/teises_aktai/Dokumentas";
const F = "select(_id,nuoroda,pavadinimas,rusis,priemusi_inst,parengusi_inst,priimtas,paskelbta_tar,isigalioja,tar_kodas,atv_dok_nr,galioj_busena)";
const url = `${D}?${F}&paskelbta_tar>="${NUO}"&paskelbta_tar<"${IKI}"&limit(5000)`;
const resp = await fetch(url, { headers: { Accept: "application/json" } });
if (!resp.ok) throw new Error(`data.gov.lt HTTP ${resp.status}`);
const rows = (await resp.json())._data || [];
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
const perDay = {};
for (const d of rows) perDay[d.paskelbta_tar] = (perDay[d.paskelbta_tar] || 0) + 1;
const obj = { "šaltinis": "data.gov.lt TAR", nuo: NUO, iki: IKI, surinkta: new Date().toISOString(), viso: rows.length, pagal_dieną: perDay, aktai };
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
JSON.stringify({ nuo: NUO, iki: IKI, viso: rows.length, aktu: aktai.length, baitai: bytes.length, sha });
