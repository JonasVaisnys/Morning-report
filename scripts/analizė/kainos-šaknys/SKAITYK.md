# Kainos šaknų analizės skriptai (2026-12-19)

Vienkartinės analizės skriptai – ne kasdienės ar savaitinės eigos dalis. Rašyti Claude sesijoje, todėl
keliai įrašyti tiesiogiai (`/home/claude/work`, tarpiniai failai `roots.pkl`, `model_res.pkl`); prieš
naudojant kitur kelius reikia pakeisti. Visi skriptai kaip pirmą argumentą gauna repozitorijos kelią.

- `load.py`, `split.py` – LT kainos kilmė pagal valandas (SE4, PL, Suomija per Latviją, Baltija, LT atskirai).
- `nordic.py` – Skandinavijos duomenų (`data/istorija/šiaurė/`) įkėlimas.
- `chain.py` – kainų sritys: su kuriomis zonomis sutampa LT, SE4, SE3, NO2, FI, PL kainos.
- `roots.py` – paros duomenų rinkinys (kainos, rezervuarų nuokrypiai, branduolinė gamyba, vėjas, vartojimas, dujos).
- `model.py` – paros kainų modelis ir grupių Shapley; `robust.py` – ėjimas pirmyn ir tiesinis skaidymas.
- `week.py` – savaitės suvestinė „kodėl iki šaknų“ (antras argumentas – savaitės pirmadienis).

Rezultatai ir metodas – projekto dokumente „kaimynų-rinkų-įtaka“.

## Schema „Kas lėmė kaimynų kainas“ (aplankas `schema/`)

Šiaurės Europos žemėlapis Morning Report žemėlapio stiliumi: zonų savaitės kainos, vidutiniai srautai
jungtimis, kainų grandinė Vokietija → Rytų Danija → SE4 → Lietuva, penki veiksniai ir LT kainos kelias iki
šaknų. Gruodžio 7–13 d. versija – Design drobė „Kainos šaknų schema“ (Claude artefaktas).

1. `geo.js` – šalių kontūrai (Natural Earth 1:50m, Mercator, kadras 1,9–29,9° r. ilg., 51,7–66,3° š. pl.):
   `npm install world-atlas topojson-client`, tada `node geo.js` → `kontūrai.json` (laikyti `geo/` aplanke).
2. `schemos-duomenys.py <repozitorija> [pirmadienis] [išvestis]` – savaitės kainos, srautai ir bloko JSON.
3. `kainos-šaknų-dc.py <žemėlapio url> [duomenys] [kontūrai] [aplankas]` – žemėlapio pagrindas `žemėlapis.svg`
   (be teksto) ir drobės failai `project/Main.dc.html`, `project/canvas.json`; užrašai – atskiri elementai.
   Jungčių ir užrašų vietos įrašytos rankomis šiam kadrui – kitai savaitei tinka, jei srautų kryptys
   neapsiverčia taip, kad užrašai užliptų ant kitų.
