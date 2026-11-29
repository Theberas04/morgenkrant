"""Beheer vanaf de webpagina: nu een krant maken, of de software bijwerken.

Beide acties draaien in een eigen proces op de achtergrond; de webpagina vraagt met
`status()` hoe ver het is. Er kan maar één actie tegelijk lopen.
"""
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone

from . import config

STATUS_BESTAND = config.DATA_DIR / "beheer.json"
REPO_DIR = config.BASE_DIR
REPO_URL = "https://codeload.github.com/Theberas04/morgenkrant/tar.gz/refs/heads/main"
CODE_PADEN = ("app.py", "build.py", "reclean.py", "requirements.txt", "README.md",
              "krant", "templates", "static", "fonts", "deploy")
TIMEOUT = 900
_slot = threading.Lock()
_geheugen = {"bezig": False, "soort": None, "gestart": None, "klaar": None,
             "gelukt": None, "regels": []}


def _omgeving():
    omgeving = os.environ.copy()
    omgeving.pop("PYTHONPATH", None)          # anders pakt de venv de verkeerde pakketten
    omgeving["PATH"] = os.path.expanduser("~/.local/bin") + ":" + omgeving.get("PATH", "/usr/bin:/bin")
    omgeving["PYTHONUNBUFFERED"] = "1"
    return omgeving


def _bewaar(nieuw):
    with _slot:
        _geheugen.update(nieuw)
        try:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            STATUS_BESTAND.write_text(json.dumps(_geheugen, indent=2))
        except OSError:
            pass


def status():
    """Wat er nu gebeurt (of het laatst gebeurde)."""
    if STATUS_BESTAND.exists():
        try:
            van_schijf = json.loads(STATUS_BESTAND.read_text())
        except ValueError:
            van_schijf = {}
        with _slot:
            samen = {**_geheugen, **van_schijf}
            # Een proces dat na een herstart nog 'bezig' stond, is niet meer bezig.
            if samen.get("bezig") and not _geheugen.get("bezig"):
                samen["bezig"] = False
                samen["gelukt"] = None
                samen["regels"] = (samen.get("regels") or [])[-40:] + \
                    ["De vorige actie is afgebroken door een herstart."]
                _geheugen.update(samen)
            return dict(samen)
    return dict(_geheugen)


def versie():
    ok, uit = _git("rev-parse", "--short", "HEAD")
    return uit.strip() if ok else "onbekend"


def _git(*args, timeout=90):
    try:
        uit = subprocess.run(["git", *args], cwd=REPO_DIR, env=_omgeving(),
                             capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as fout:
        return False, str(fout)
    return uit.returncode == 0, (uit.stdout + uit.stderr).strip()


def nieuwste_op_github():
    """De commit die in de repo klaarstaat (vraagt het netwerk)."""
    ok, uit = _git("ls-remote", "origin", "main", timeout=45)
    if not ok or not uit:
        return None
    return uit.split()[0][:7]


def achterstand():
    huidig = versie()
    nieuwste = nieuwste_op_github()
    return {"versie": huidig, "nieuwste": nieuwste,
            "achter": bool(nieuwste and huidig not in ("onbekend", nieuwste))}


def _draai(soort, opdrachten, nasleep=None):
    def werk():
        regels, gelukt = [], True
        for beschrijving, opdracht in opdrachten:
            regels.append(f"$ {beschrijving}")
            _bewaar({"regels": regels[-200:]})
            try:
                uit = subprocess.run(opdracht, cwd=REPO_DIR, env=_omgeving(),
                                     capture_output=True, text=True, timeout=TIMEOUT)
                for regel in (uit.stdout + uit.stderr).strip().splitlines()[-25:]:
                    regels.append("  " + regel)
                if uit.returncode != 0:
                    gelukt = False
                    regels.append(f"  [fout] '{beschrijving}' stopte met code {uit.returncode}.")
                    break
                regels.append("  ok")
            except subprocess.TimeoutExpired:
                gelukt = False
                regels.append(f"  [fout] '{beschrijving}' duurde langer dan {TIMEOUT // 60} minuten.")
                break
            except OSError as fout:
                gelukt = False
                regels.append(f"  [fout] {fout}")
                break
            _bewaar({"regels": regels[-200:]})
        if gelukt and nasleep:
            nasleep(regels)
        _bewaar({"bezig": False, "soort": soort, "klaar": datetime.now(timezone.utc).isoformat(),
                 "gelukt": gelukt, "regels": regels[-200:]})

    _bewaar({"bezig": True, "soort": soort, "gestart": datetime.now(timezone.utc).isoformat(),
             "klaar": None, "gelukt": None, "regels": []})
    threading.Thread(target=werk, daemon=True, name=f"morgenkrant-{soort}").start()
    return True


def start_bouw():
    """Nu een nieuwe editie bouwen (feeds lezen, PDF's maken, melding sturen)."""
    if status().get("bezig"):
        return False

    def nasleep(regels):
        regels.append("De webpagina ververst zichzelf als de krant klaar is.")

    return _draai("bouw", [("krant bouwen", [sys.executable, "build.py"])], nasleep)


def start_update():
    """De software bijwerken vanaf de repo en daarna de webpagina herstarten.

    In deze container staat een git-repo, in een Proxmox-container vaak niet (de app wordt
    daar als tarball neergezet). Zonder git haal ik de nieuwste tarball van GitHub en
    vervang ik alleen de code — `data/`, `edities/` en de venv blijven staan.
    """
    if status().get("bezig"):
        return False

    def nasleep(regels):
        regels.append("De webpagina wordt opnieuw gestart; ververs over een paar seconden.")
        try:
            subprocess.Popen(
                ["setsid", "bash", "-c",
                 "sleep 2; systemctl --user restart morgenkrant.service 2>/dev/null "
                 "|| systemctl restart morgenkrant.service"],
                cwd=REPO_DIR, env=_omgeving(), start_new_session=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as fout:
            regels.append(f"[!] Automatisch herstarten lukte niet ({fout}); "
                          "draai handmatig: systemctl restart morgenkrant")

    if (REPO_DIR / ".git").exists():
        opdrachten = [
            ("git fetch origin", ["git", "fetch", "--prune", "origin"]),
            ("git pull --ff-only", ["git", "pull", "--ff-only", "origin", "main"]),
        ]
    else:
        opdrachten = [("nieuwste versie ophalen", [sys.executable, "-c",
                       "from krant import beheer\n"
                       "beheer.ververs_uit_tarball()\n"
                       "print('code bijgewerkt uit de nieuwste versie op GitHub')"])]

    opdrachten.append(("pakketten bijwerken", [sys.executable, "-m", "pip", "install", "-q",
                                               "-r", "requirements.txt"]))
    return _draai("update", opdrachten, nasleep)


def ververs_uit_tarball():
    """Code vervangen door de nieuwste versie van GitHub (voor installaties zonder git)."""
    import shutil
    import tarfile
    import tempfile
    import urllib.request

    with tempfile.TemporaryDirectory() as tijd:
        archief = os.path.join(tijd, "krant.tar.gz")
        urllib.request.urlretrieve(REPO_URL, archief)
        with tarfile.open(archief) as pakket:
            pakket.extractall(tijd, filter="data")
        wortel = next(p for p in os.scandir(tijd) if p.is_dir())
        for naam in CODE_PADEN:
            van, naar = os.path.join(wortel.path, naam), REPO_DIR / naam
            if os.path.isdir(van):
                shutil.copytree(van, naar, dirs_exist_ok=True)
            elif os.path.exists(van):
                shutil.copy2(van, naar)
    return True
