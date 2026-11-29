# De Morgenkrant

Elke ochtend om 05:30 een verse Nederlandstalige krant uit NOS, NU.nl, RTL Nieuws, de
Volkskrant, NRC, het AD, L1, Tweakers, Bright, Techzine en Computable — met een weerblok voor
twee plaatsen, drieëntwintig rubrieken op de achterpagina, en te lezen als webpagina, als app op
je telefoon of als PDF (A4 voor de laptop, telefoonformaat voor onderweg).

![Python](https://img.shields.io/badge/python-3.13%2B-1f2933?style=flat-square)
![Flask](https://img.shields.io/badge/web-Flask%20%2B%20waitress-1f2933?style=flat-square)
![WeasyPrint](https://img.shields.io/badge/pdf-WeasyPrint-1f2933?style=flat-square)
![PWA](https://img.shields.io/badge/telefoon-installeerbare%20app-1f2933?style=flat-square)
![Taal](https://img.shields.io/badge/taal-Nederlands-1f2933?style=flat-square)
![Licentie](https://img.shields.io/badge/licentie-alle%20rechten%20voorbehouden-1f2933?style=flat-square)

![De voorpagina op de laptop](docs/web-laptop.png)

## Wat het doet

- **Elke ochtend om 05:30 een nieuwe editie**, automatisch opgebouwd uit elf Nederlandse bronnen.
- **Drie manieren van lezen**: de webpagina, een PDF op A4, en een PDF op telefoonformaat.
- **Als app op je telefoon**: de pagina is een installeerbare PWA met eigen icoon, en je krijgt
  's ochtends een melding zodra de krant klaar is.
- **Bijwerken vanaf de pagina zelf**: een nieuwe editie maken of de software bijwerken, zonder
  inloggen op de server.
- **Drieëntwintig rubrieken** achterin: economie, inflatie en werkloosheid uit de CBS-cijfers,
  treinverkeer, op deze dag, citaat, gedicht, prent van de dag, AI, open source, gadgets, Formule
  1, L1 regio en cultuur, vooruitzichten, luchtkwaliteit, zon en maan, UV-index, tech-tip, games
  en film.
- **Weer en luchtkwaliteit** voor Sittard en Hilversum, vijf dagen vooruit (Open-Meteo, geen
  sleutel nodig).

| Telefoon | Beheer vanaf de pagina |
| --- | --- |
| ![De webpagina op de telefoon](docs/web-telefoon.png) | ![Het beheerpaneel](docs/app-beheer.png) |

Een rondleiding door de krant (7 seconden, scrollend door de voorpagina op telefoonformaat):
[`docs/rondleiding.mp4`](docs/rondleiding.mp4)

De PDF, voorpagina en achterpagina:

| Voorpagina (A4) | Achterpagina met de rubrieken |
| --- | --- |
| ![Voorpagina](docs/krant-a4.png) | ![Rubrieken](docs/krant-rubrieken.png) |

## Op een Proxmox-host

Eén regel, als root op de host:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Theberas04/morgenkrant/main/deploy/proxmox/install.sh)"
```

Het script zoekt een Debian-template die ook echt op je opslag staat, kiest een beschrijfbare
opslag, maakt een container (2 cores, 1 GB, 4 GB schijf, DHCP), installeert de app, zet twee
systemd-diensten op en bouwt meteen de eerste editie. Aan het eind print het het adres en de
commando's.

Opties: `CTID=120`, `CORES=2`, `MEM=1024`, `SCHIJF=4`, `POORT=8420`, `STORAGE=local-lvm`,
`TEMPLATE=debian-13-standard_13.6-1_amd64.tar.zst`, `KIT_DIR=/opt/morgenkrant-kit`. Proefdraaien
zonder iets aan te maken: `FETCH_ONLY=1 bash -c "$(curl -fsSL .../install.sh)"`.

Controle later:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Theberas04/morgenkrant/main/deploy/proxmox/check-morgenkrant.sh)"
```

## Zelf draaien (zonder container)

```bash
python3 -m venv .venv
env -u PYTHONPATH .venv/bin/pip install -r requirements.txt   # WeasyPrint heeft Pango + Cairo nodig
.venv/bin/python build.py            # feeds lezen + editie + PDF's
.venv/bin/python build.py --no-fetch # alleen opnieuw opmaken
.venv/bin/python reclean.py          # opgeslagen artikelen opschonen en taalfilteren
.venv/bin/python app.py              # webpagina op poort 8420
```

## De app op je telefoon

1. Open de pagina in Chrome of Safari en kies **Toevoegen aan startscherm** (of gebruik de knop
   *Zet op mijn beginscherm* in het beheerpaneel).
2. Open de krant daarna via dat icoon en tik op **Melding als de krant klaar is**. De browser
   vraagt om toestemming; daarna staat het abonnement van dat toestel in de database.
3. De ochtendbuild stuurt één melding per dag, zodra de eerste editie van die dag klaar is.

Op de iPhone moet de krant eerst op het beginscherm staan voordat Safari meldingen toestaat
(iOS 16.4 en nieuwer). De sleutels voor de meldingen maakt de app zelf aan in
`data/vapid-prive.pem`; het contactadres voor de pushdienst staat in `krant/config.py`
(`PUSH_CONTACT`).

## Hoe het werkt

1. `krant/fetch.py` leest de feeds, haalt per bron maximaal 8 nieuwe artikelen volledig op met
   trafilatura en slaat ze op in `data/krant.db`.
2. `krant/clean.py` haalt ruis weg (cookie- en abonneeteksten, "Lees ook", de kop die het
   artikel zelf herhaalt) en `krant/taal.py` gooit weg wat niet Nederlands is.
3. `krant/weer.py` haalt het weer en de verwachting op bij Open-Meteo (geen sleutel nodig).
4. `krant/select.py` kiest de editie: versheid weegt het zwaarst, een maximum per bron, vaste
   aantallen per rubriek (Nieuws, Binnenland, Regio, Techniek) en zeven korte berichten voor
   "In het kort". Geen LLM nodig.
5. `krant/rubrieken.py` vult de achterpagina; een rubriek die zijn bron niet kan ophalen valt
   weg in plaats van de build te breken.
6. `krant/render.py` maakt uit één HTML-bron de webpagina en twee PDF's met WeasyPrint.
7. `app.py` serveert de pagina, de PWA-bestanden en de beheer-API; `krant/beheer.py` start een
   build of een update op de achtergrond, `krant/push.py` verstuurt de ochtendmelding.

## Instellingen

Alles staat in `krant/config.py`: krantennaam, ondertitel, feeds met rubriek en maximum per bron,
titelfilters per bron, hoeveel artikelen per rubriek, hoe oud nieuws mag zijn, het aantal korte
berichten, de weerplaatsen (`WEER_PLAATSEN`) en het pushcontactadres (`PUSH_CONTACT`).

## Beeldmateriaal maken

`python scripts/demo.py` start zelf een headless Chromium en maakt de schermafbeeldingen, de
rondleidingsvideo (met ffmpeg) en de PDF-afbeeldingen in `docs/`.
`python scripts/shoot.py` doet alleen de twee schermafbeeldingen van de webpagina.

## Licentie

Alle rechten voorbehouden. Gebruikte onderdelen van derden houden hun eigen licentie:
trafilatura, WeasyPrint, Flask, feedparser, pywebpush, Open-Meteo en de lettertypen PT Serif,
PT Sans, Playfair Display en Roboto Condensed (SIL Open Font License).
