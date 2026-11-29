#!/usr/bin/env python3
"""Webpagina van de Morgenkrant (Flask + waitress).

Naast lezen kan de pagina zichzelf bijwerken: een nieuwe krant maken, de software
bijwerken vanaf de repo en een melding aanvragen voor als de krant klaar is.
"""
import os

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from krant import beheer, config, db, push, render

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 300
db.init()          # ook een database van een oudere versie krijgt de nieuwe tabellen


def _edities():
    return db.all_editions(14)


def _web_context(edition):
    """Voor de webpagina verwijzen prenten naar een URL in plaats van een bestandspad."""
    ctx = render.context(edition)
    ctx["rubrieken"] = [
        {**b, "beeld": f"/beeld/{str(b['beeld']).rsplit('/', 1)[-1]}"} if b.get("beeld") else b
        for b in ctx["rubrieken"]
    ]
    return ctx


@app.route("/")
def voorpagina():
    edition = db.get_edition()
    if not edition:
        return ("<h1>Nog geen editie</h1><p>Draai <code>python build.py</code> "
                "om de eerste krant te maken.</p>"), 503
    ctx = _web_context(edition)
    html = render.env.get_template("web.html").render(**ctx, edities=_edities())
    return html


@app.route("/editie/<day>")
def editie(day):
    edition = db.get_edition(day)
    if not edition:
        abort(404)
    ctx = _web_context(edition)
    return render.env.get_template("web.html").render(**ctx, edities=_edities())


@app.route("/pdf/<day>/<variant>.pdf")
def pdf(day, variant):
    if variant not in ("a4", "mobiel"):
        abort(404)
    path = config.EDITION_DIR / f"krant-{day}-{variant}.pdf"
    if not path.exists():
        if not db.get_edition(day):
            abort(404)
        render.render_pdf(db.get_edition(day), variant)
    return send_file(path, mimetype="application/pdf",
                     download_name=f"{config.PAPER_TITLE}-{day}-{variant}.pdf")


@app.route("/beeld/<path:naam>")
def beeld(naam):
    if not naam.lower().endswith((".jpg", ".jpeg", ".png")):
        abort(404)
    return send_from_directory(config.DATA_DIR / "rubrieken", naam)


@app.route("/fonts/<path:name>")
def fonts(name):
    return send_from_directory(config.FONTS_DIR, name)


# ---------------------------------------------------------------- app op de telefoon
@app.route("/manifest.webmanifest")
def manifest():
    antwoord = send_from_directory(config.STATIC_DIR, "manifest.webmanifest",
                                   mimetype="application/manifest+json")
    antwoord.headers["Cache-Control"] = "no-cache"
    return antwoord


@app.route("/sw.js")
def service_worker():
    antwoord = send_from_directory(config.STATIC_DIR, "sw.js",
                                   mimetype="text/javascript")
    antwoord.headers["Cache-Control"] = "no-cache"
    antwoord.headers["Service-Worker-Allowed"] = "/"
    return antwoord


@app.route("/static/<path:naam>")
def static_bestanden(naam):
    return send_from_directory(config.STATIC_DIR, naam)


# ---------------------------------------------------------------- beheer
@app.route("/api/status")
def api_status():
    edition = db.get_edition()
    payload = (edition or {}).get("payload") or {}
    werk = beheer.status()
    return jsonify({
        "editie": (edition or {}).get("day"),
        "nummer": payload.get("nummer"),
        "artikelen": len([a for a in [payload.get("lead")] + (payload.get("news") or [])
                          + (payload.get("tech") or []) if a]),
        "gebouwd": (edition or {}).get("created"),
        "versie": beheer.versie(),
        "bezig": bool(werk.get("bezig")),
        "bezig_met": werk.get("soort"),
        "gelukt": werk.get("gelukt"),
        "regels": (werk.get("regels") or [])[-12:],
        "meldingen": len(db.abonnementen()),
    })


@app.route("/api/bijwerken", methods=["POST"])
def api_bijwerken():
    if beheer.status().get("bezig"):
        return jsonify({"gestart": False, "melding": "Er loopt al een actie."}), 409
    beheer.start_bouw()
    return jsonify({"gestart": True, "melding": "De krant wordt nu gemaakt."})


@app.route("/api/update/controle")
def api_update_controle():
    stand = beheer.achterstand()
    return jsonify(stand)


# ---------------------------------------------------------------- update-link
def _beheer_pagina():
    """Kleine pagina achter de update-link: wat er gebeurt en hoe ver het is."""
    import html

    werk = beheer.status()
    bezig = bool(werk.get("bezig"))
    kleur = "#a4301f" if werk.get("gelukt") is False else "#17161a"
    titel = "Bezig…" if bezig else ("Klaar" if werk.get("gelukt") else
                                   "Nog niets gedaan" if werk.get("gelukt") is None else "Niet gelukt")
    regels = "\n".join(html.escape(r) for r in (werk.get("regels") or []))
    ververs = '<meta http-equiv="refresh" content="3">' if bezig else ""
    return f"""<!DOCTYPE html>
<html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{ververs}
<title>Beheer — {config.PAPER_TITLE}</title>
<style>
 body {{ margin:0; background:#e9e2d4; color:#17161a;
   font:16px/1.6 Georgia, serif; }}
 .wrap {{ max-width:40rem; margin:0 auto; background:#faf7f0; min-height:100vh;
   padding:28px 20px 60px; }}
 h1 {{ font-size:24px; margin:0 0 4px; }}
 .stand {{ font-family:"Helvetica Neue", Arial, sans-serif; font-size:13px; color:{kleur};
   text-transform:uppercase; letter-spacing:.1em; margin:0 0 18px; }}
 pre {{ background:#f2eee4; border:1px solid #d9d3c6; padding:12px; overflow:auto;
   font-size:12px; line-height:1.5; white-space:pre-wrap; max-height:60vh; }}
 a.knop {{ display:inline-block; border:1px solid #17161a; padding:8px 14px; margin:0 8px 10px 0;
   text-decoration:none; color:inherit; font-family:Arial, sans-serif; font-size:13px; }}
 small {{ color:#6d6659; }}
</style></head>
<body><div class="wrap">
<h1>Beheer</h1>
<p class="stand">{titel}{' — ' + html.escape(str(werk.get('soort') or '')) if werk.get('soort') else ''}</p>
<a class="knop" href="/">Naar de krant</a>
<a class="knop" href="/update">App bijwerken</a>
<a class="knop" href="/bijwerken">Krant nu maken</a>
<pre>{regels or 'Nog geen regels.'}</pre>
<p><small>Versie {html.escape(beheer.versie())}. Deze pagina ververst zichzelf zolang er iets loopt.</small></p>
</div></body></html>"""


@app.route("/beheer")
def beheer_pagina():
    return _beheer_pagina()


@app.route("/update")
def update_link():
    """Eén link die de software bijwerkt; handig als bladwijzer."""
    if not beheer.status().get("bezig"):
        beheer.start_update()
    return _beheer_pagina()


@app.route("/bijwerken")
def bijwerken_link():
    """Eén link die nu een nieuwe krant maakt."""
    if not beheer.status().get("bezig"):
        beheer.start_bouw()
    return _beheer_pagina()


@app.route("/api/update", methods=["POST"])
def api_update():
    if beheer.status().get("bezig"):
        return jsonify({"gestart": False, "melding": "Er loopt al een actie."}), 409
    beheer.start_update()
    return jsonify({"gestart": True, "melding": "De software wordt bijgewerkt."})


# ---------------------------------------------------------------- meldingen
@app.route("/api/push/sleutel")
def api_push_sleutel():
    return jsonify({"sleutel": push.publieke_sleutel(), "apparaten": len(db.abonnementen())})


@app.route("/api/push/inschrijven", methods=["POST"])
def api_push_inschrijven():
    gegevens = request.get_json(silent=True) or {}
    if not push.bewaar(gegevens.get("abonnement"), gegevens.get("apparaat")):
        return jsonify({"gelukt": False, "melding": "Onvolledig abonnement."}), 400
    return jsonify({"gelukt": True, "apparaten": len(db.abonnementen())})


@app.route("/api/push/uitschrijven", methods=["POST"])
def api_push_uitschrijven():
    gegevens = request.get_json(silent=True) or {}
    push.verwijder(gegevens.get("endpoint"))
    return jsonify({"gelukt": True, "apparaten": len(db.abonnementen())})


@app.route("/api/push/test", methods=["POST"])
def api_push_test():
    uitkomst = push.stuur("De Morgenkrant", "Meldingen staan aan op dit apparaat.",
                          url="/", tag="test")
    return jsonify(uitkomst)


@app.route("/gezondheid")
def gezondheid():
    ed = db.get_edition()
    return {"status": "ok", "laatste_editie": ed["day"] if ed else None,
            "artikelen_in_db": db.count_articles(),
            "versie": beheer.versie(),
            "meldingen": len(db.abonnementen())}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8420))
    from waitress import serve
    serve(app, host="0.0.0.0", port=port, threads=8)
