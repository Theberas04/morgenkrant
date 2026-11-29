#!/usr/bin/env python3
"""Beeldmateriaal voor de repo: schermafbeeldingen en een rondleiding als video.

  python scripts/demo.py [url] [uitmap]

Maakt in de uitmap (standaard `docs/`):
  web-laptop.png     de webpagina op 1440 px
  web-telefoon.png   de webpagina op 390 px
  app-beheer.png     het beheerpaneel op de telefoon
  krant-a4.png       de voorpagina van de PDF
  krant-rubrieken.png de rubriekenpagina van de PDF
  rondleiding.mp4    het scrollen door de krant op telefoonformaat

De video wordt met losse beelden en ffmpeg gemaakt; er is geen extra pakket nodig.
"""
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, "/home/hermes/tools")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from shoot import open_tab, start_chrome  # noqa: E402

from cdp import CDP  # noqa: E402  (staat in /home/hermes/tools)


def klaar_voor(cdp, seconden=1.2):
    cdp.wacht(seconden)


def telefoon_shot(cdp, url, bestand, details_open=False):
    cdp.call("Emulation.setDeviceMetricsOverride", width=390, height=844,
             deviceScaleFactor=2, mobile=True)
    cdp.call("Page.navigate", url=url)
    klaar_voor(cdp, 2.4)
    if details_open:
        cdp.js("document.getElementById('beheer').open = true; "
               "document.getElementById('beheer').scrollIntoView({block: 'center'})")
        klaar_voor(cdp, 1.0)
    cdp.schermafbeelding(str(bestand))
    print("  ", bestand.name)


def laptop_shot(cdp, url, bestand):
    cdp.call("Emulation.setDeviceMetricsOverride", width=1440, height=1000,
             deviceScaleFactor=1, mobile=False)
    cdp.call("Page.navigate", url=url)
    klaar_voor(cdp, 2.4)
    cdp.schermafbeelding(str(bestand))
    print("  ", bestand.name)


def video(cdp, url, uitmap):
    """Door de krant scrollen en de losse beelden tot een mp4 maken."""
    beelden = uitmap / "_beelden"
    shutil.rmtree(beelden, ignore_errors=True)
    beelden.mkdir(parents=True)

    cdp.call("Emulation.setDeviceMetricsOverride", width=390, height=844,
             deviceScaleFactor=2, mobile=True)
    cdp.call("Page.navigate", url=url)
    klaar_voor(cdp, 3.0)

    hoogte = cdp.js("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
    stappen, sprong = 46, max(240, int(hoogte / 46))
    nummer = 0

    def bewaar(herhaling=2):
        nonlocal nummer
        for _ in range(herhaling):
            nummer += 1
            cdp.schermafbeelding(str(beelden / f"f{nummer:04d}.png"))

    bewaar(6)                                   # even blijven staan op de voorpagina
    for stap in range(stappen):
        cdp.js(f"window.scrollTo({{top: {sprong * (stap + 1)}, behavior: 'instant'}})")
        cdp.wacht(0.16)
        bewaar(2)
    cdp.js("window.scrollTo({top: 0, behavior: 'instant'})")
    cdp.wacht(0.5)
    bewaar(8)                                   # en terug naar boven

    uit = uitmap / "rondleiding.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", "14",
        "-i", str(beelden / "f%04d.png"),
        "-vf", "scale=390:844:flags=lanczos",
        "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(uit),
    ], check=True)
    shutil.rmtree(beelden, ignore_errors=True)
    print("  ", uit.name, f"({uit.stat().st_size // 1024} kB, {nummer} beelden)")


def pdf_beelden(uitmap):
    """Voorpagina en rubriekenpagina uit de PDF van vandaag als PNG."""
    import pypdfium2 as pdfium
    from krant import config, db

    editie = db.get_edition()
    if not editie:
        print("   geen editie gevonden; PDF-beelden overgeslagen")
        return
    pad = config.EDITION_DIR / f"krant-{editie['day']}-a4.pdf"
    if not pad.exists():
        print("   geen PDF gevonden; PDF-beelden overgeslagen")
        return
    doc = pdfium.PdfDocument(pad)
    doc[0].render(scale=1.4).to_pil().save(uitmap / "krant-a4.png")
    print("   krant-a4.png")
    laatste = len(doc) - 1
    doc[laatste].render(scale=1.4).to_pil().save(uitmap / "krant-rubrieken.png")
    print("   krant-rubrieken.png")


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8420/"
    uitmap = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "docs")
    uitmap.mkdir(parents=True, exist_ok=True)

    profiel = pathlib.Path("/tmp/krant-demo-profiel")
    shutil.rmtree(profiel, ignore_errors=True)
    profiel.mkdir(parents=True)
    proc, poort = start_chrome(profiel)
    try:
        cdp = CDP(open_tab(poort, "about:blank"))
        cdp.call("Page.enable")
        cdp.call("Emulation.setEmulatedMedia", media="screen")
        print("schermafbeeldingen:")
        laptop_shot(cdp, url, uitmap / "web-laptop.png")
        telefoon_shot(cdp, url, uitmap / "web-telefoon.png")
        telefoon_shot(cdp, url, uitmap / "app-beheer.png", details_open=True)
        print("video:")
        video(cdp, url, uitmap)
        print("pdf:")
        pdf_beelden(uitmap)
    finally:
        proc.terminate()


if __name__ == "__main__":
    main()
