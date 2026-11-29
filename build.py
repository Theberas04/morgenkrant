#!/usr/bin/env python3
"""Bouwt de editie van vandaag.

  python build.py                 # feeds lezen, artikelen ophalen, editie + 2 PDF's maken
  python build.py --no-fetch      # alleen opnieuw opmaken uit wat al in de database staat
  python build.py --geen-melding  # niets naar de telefoon sturen

De melding gaat alleen de deur uit bij de eerste editie van de dag, zodat een handmatige
herbouw je telefoon niet elke keer laat trillen.
"""
import argparse
import sys
from datetime import date

from krant import db, fetch, push, render, rubrieken, select, weer

SNAPSHOT = ("url", "title", "source", "section", "summary", "html",
            "published", "words", "status")


def snapshot(art):
    if not art:
        return None
    return {k: art.get(k) for k in SNAPSHOT}


def build(no_fetch=False, melding=True):
    db.init()
    if not no_fetch:
        fetch.refresh()

    pool = select.build_pool()
    if not pool:
        print("[build] geen verse artikelen in de database; niets gebouwd")
        return 1

    keuze = select.choose(pool)
    if not keuze["lead"] and not keuze["tech"]:
        print("[build] geen artikelen gekozen; niets gebouwd")
        return 1

    day = date.today().isoformat()
    bestaand = db.get_edition(day)
    eerste_editie = bestaand is None
    nummer = (bestaand["payload"].get("nummer") if bestaand else None) or len(db.all_editions(1000)) + 1
    weerdata = weer.haal_alles() or weer.laatste_weer()
    rubrieken_blokken = rubrieken.haal_alles(vers=False)
    payload = {
        "nummer": nummer,
        "weer": weerdata,
        "rubrieken": rubrieken_blokken,
        "lead": snapshot(keuze["lead"]),
        "news": [snapshot(a) for a in keuze["news"]],
        "tech": [snapshot(a) for a in keuze["tech"]],
        "shorts": [snapshot(a) for a in keuze["shorts"]],
    }
    db.save_edition(day, payload)
    edition = db.get_edition(day)

    for variant in ("a4", "mobiel"):
        path = render.render_pdf(edition, variant)
        size = path.stat().st_size // 1024
        print(f"[build] {path.name} ({size} kB)")

    alles = [keuze["lead"]] + keuze["news"] + keuze["tech"]
    print(f"[build] editie {day}: {len(alles)} artikelen van "
          f"{len({a['source'] for a in alles if a})} bronnen, "
          f"{len(keuze['shorts'])} korte berichten")

    if melding and eerste_editie:
        uitkomst = push.melding_nieuwe_editie(day, nummer)
        if uitkomst["apparaten"]:
            print(f"[build] melding verstuurd naar {uitkomst['verzonden']} van "
                  f"{uitkomst['apparaten']} toestel(len)")
        else:
            print("[build] nog geen toestel ingeschreven voor meldingen")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--geen-melding", action="store_true")
    args = ap.parse_args()
    sys.exit(build(no_fetch=args.no_fetch, melding=not args.geen_melding))