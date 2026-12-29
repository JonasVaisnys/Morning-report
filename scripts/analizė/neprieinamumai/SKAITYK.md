# Elektrinių neprieinamumų veiksnio vertinimas (2026-12-29)

Bandymas, ar verta pridėti kainos veiksnį „Elektrinių neprieinamumai“. Gamybinio modelio ir ataskaitos nekeičia.

- `rinkimas.py` – ENTSO-E A80 ir A77 pranešimų rinkimas (eiga `neprieinamumu-rinkimas.yml`, tik šioje šakoje).
- `rodiklis.py`, `pozymiai.py` – valymas ir valandinis rodiklis (paskutinė versija iki D−1 12:00 CET, be atšauktų, be dublių).
- `modelis.py`, `paruosti.py`, `bandymas*.py` – kasdienio modelio kopija ir palyginimai su rodikliu bei be jo.
- `data/analizė/neprieinamumai/rodiklis-paros.csv` – suvestinė, MW pagal zoną ir parą (be elektrinių pavadinimų).
- Pranešimai su elektrinių pavadinimais saugykloje tik užšifruoti (`pranešimai*.tgz.enc`), nes licencijos klausimas neišspręstas.

Išvados – Claude Docs „Elektrinių neprieinamumai kaip kainos veiksnys – vertinimas“ ir projekto užrašai.
Keliai skriptuose rodo į bandymo aplinką; prieš naudojant kitur juos reikia pakeisti.
