"""Meldingen naar de telefoon en de laptop (Web Push, zonder dienst van buiten).

De sleutels worden één keer gemaakt en daarna hergebruikt; het abonnement van elk
apparaat staat in de database. De ochtendbuild stuurt na een geslaagde bouw één
melding naar alle apparaten. Lukt dat niet, dan is dat geen reden om de build te laten
mislukken: meldingen zijn bijzaak.
"""
import base64
import json
import logging

from . import config, db

log = logging.getLogger("push")
PRIVE_BESTAND = config.DATA_DIR / "vapid-prive.pem"
OUD_BESTAND = config.DATA_DIR / "vapid.json"
_publiek = None


def _maak_sleutel():
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid02

    sleutel = Vapid02()
    sleutel.generate_keys()
    pem = sleutel.private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    PRIVE_BESTAND.write_text(pem)
    PRIVE_BESTAND.chmod(0o600)
    log.info("Nieuwe VAPID-sleutel gemaakt in %s", PRIVE_BESTAND)
    return pem


def prive_pad():
    """Pad naar de privésleutel; pywebpush leest die als PEM van schijf.

    Een sleutel als tekst doorgeven werkt niet: pywebpush leest een string als base64-DER
    en struikelt over PEM. Als bestandspad herkent hij het PEM-formaat wel.
    """
    if PRIVE_BESTAND.exists():
        return PRIVE_BESTAND
    if OUD_BESTAND.exists():                 # oudere installatie: sleutel uit vapid.json
        try:
            pem = json.loads(OUD_BESTAND.read_text()).get("prive")
        except ValueError:
            pem = None
        if pem:
            PRIVE_BESTAND.write_text(pem)
            PRIVE_BESTAND.chmod(0o600)
            return PRIVE_BESTAND
    _maak_sleutel()
    return PRIVE_BESTAND


def publieke_sleutel():
    """De sleutel die de browser nodig heeft (base64url, ongecomprimeerd punt)."""
    global _publiek
    if _publiek is None:
        from cryptography.hazmat.primitives import serialization

        sleutel = serialization.load_pem_private_key(prive_pad().read_bytes(), password=None)
        _publiek = base64.urlsafe_b64encode(
            sleutel.public_key().public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
        ).decode().rstrip("=")
    return _publiek


def bewaar(abonnement, apparaat=None):
    """Abonnement van een apparaat opslaan; zonder endpoint of sleutels doe ik niets."""
    endpoint = (abonnement or {}).get("endpoint")
    p256dh = ((abonnement or {}).get("keys") or {}).get("p256dh")
    auth = ((abonnement or {}).get("keys") or {}).get("auth")
    if not (endpoint and p256dh and auth):
        return False
    db.bewaar_abonnement(endpoint, p256dh, auth, apparaat)
    return True


def verwijder(endpoint):
    if endpoint:
        db.verwijder_abonnement(endpoint)


def stuur(titel, tekst, url="/", tag="morgenkrant"):
    """Stuur één melding naar alle bekende apparaten.

    Geeft terug hoeveel er verzonden zijn en hoeveel abonnementen opgeruimd zijn omdat
    het apparaat ze niet meer kent (opzegging of app verwijderd).
    """
    from pywebpush import WebPushException, webpush

    abonnementen = db.abonnementen()
    if not abonnementen:
        return {"verzonden": 0, "opgeruimd": 0, "apparaten": 0}

    bericht = json.dumps({
        "titel": titel,
        "tekst": tekst,
        "url": url,
        "tag": tag,
    })
    verzonden, opgeruimd = 0, 0
    for abonnement in abonnementen:
        try:
            webpush(
                subscription_info={
                    "endpoint": abonnement["endpoint"],
                    "keys": {"p256dh": abonnement["p256dh"], "auth": abonnement["auth"]},
                },
                data=bericht,
                vapid_private_key=str(prive_pad()),
                vapid_claims={"sub": config.PUSH_CONTACT},
                timeout=15,
            )
            verzonden += 1
        except WebPushException as fout:
            code = getattr(getattr(fout, "response", None), "status_code", None)
            if code in (404, 410):
                verwijder(abonnement["endpoint"])
                opgeruimd += 1
            else:
                log.warning("Melding naar %s mislukt: %s",
                            abonnement.get("apparaat") or abonnement["endpoint"][:40], fout)
        except Exception as fout:  # noqa: BLE001 - meldingen mogen nooit de build breken
            log.warning("Melding mislukt: %s", fout)
    return {"verzonden": verzonden, "opgeruimd": opgeruimd, "apparaten": len(abonnementen)}


def melding_nieuwe_editie(day, nummer=None):
    """De melding die 's ochtends op de telefoon hoort te vallen."""
    titel = f"De krant van {day} staat klaar"
    if nummer:
        titel = f"Editie {nummer} staat klaar"
    tekst = "Tik om de krant van vandaag te lezen."
    try:
        return stuur(titel, tekst, url=f"/editie/{day}")
    except Exception as fout:  # noqa: BLE001
        log.warning("Ochtendmelding niet verstuurd: %s", fout)
        return {"verzonden": 0, "opgeruimd": 0, "apparaten": 0}
