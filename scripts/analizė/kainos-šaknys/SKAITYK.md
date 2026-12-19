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
