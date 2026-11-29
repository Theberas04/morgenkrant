/* De Morgenkrant in de browser: app op het beginscherm, bijwerken en meldingen. */
(() => {
  "use strict";
  const paneel = document.getElementById("beheer");
  const log = document.getElementById("beheer-log");
  const knoppen = {
    maken: document.getElementById("maak-nu"),
    update: document.getElementById("update-app"),
    controle: document.getElementById("controleer-update"),
    melding: document.getElementById("melding-aan"),
    test: document.getElementById("melding-test"),
    installeer: document.getElementById("installeer"),
  };
  const stand = document.getElementById("beheer-stand");
  const dezeEditie = document.body.dataset.editie || "";
  let bezig = false;
  let installeerUitstel = null;

  const meld = (tekst) => {
    if (!stand) return;
    stand.textContent = tekst || "";
    stand.hidden = !tekst;
  };
  const toonRegels = (regels) => {
    if (!log) return;
    log.textContent = (regels || []).join("\n");
    log.hidden = !(regels || []).length;
  };

  /* ---------------------------------------------------------------- app installeren */
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  }

  window.addEventListener("beforeinstallprompt", (gebeurtenis) => {
    gebeurtenis.preventDefault();
    installeerUitstel = gebeurtenis;
    if (knoppen.installeer) {
      knoppen.installeer.hidden = false;
      knoppen.installeer.textContent = "Zet op mijn beginscherm";
    }
  });
  window.addEventListener("appinstalled", () => {
    if (knoppen.installeer) knoppen.installeer.hidden = true;
    meld("De krant staat nu als app op je toestel.");
  });

  if (knoppen.installeer) {
    knoppen.installeer.addEventListener("click", async () => {
      if (installeerUitstel) {
        installeerUitstel.prompt();
        installeerUitstel = null;
        knoppen.installeer.hidden = true;
        return;
      }
      const ios = /iPad|iPhone|iPod/.test(navigator.userAgent);
      meld(ios
        ? "Tik onderaan op het deel-icoon en kies 'Zet op beginscherm'."
        : "Open het browsermenu en kies 'App installeren' of 'Toevoegen aan startscherm'.");
    });
  }

  /* ---------------------------------------------------------------- meldingen */
  const urlB64 = (sleutel) => {
    const aangevuld = sleutel + "=".repeat((4 - (sleutel.length % 4)) % 4);
    const ruw = atob(aangevuld.replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from([...ruw].map((teken) => teken.charCodeAt(0)));
  };

  const apparaatNaam = () => {
    const ua = navigator.userAgent;
    if (/Android/.test(ua)) return "Android";
    if (/iPhone|iPad|iPod/.test(ua)) return "iPhone of iPad";
    if (/Mac/.test(ua)) return "Mac";
    if (/Windows/.test(ua)) return "Windows";
    return "Onbekend toestel";
  };

  const zetMeldingStatus = async () => {
    if (!knoppen.melding) return;
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      knoppen.melding.hidden = true;
      if (knoppen.test) knoppen.test.hidden = true;
      return;
    }
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent);
    const los = window.matchMedia("(display-mode: standalone)").matches
      || navigator.standalone === true;
    const registratie = await navigator.serviceWorker.ready;
    const bestaand = await registratie.pushManager.getSubscription();
    if (Notification.permission === "granted" && bestaand) {
      knoppen.melding.textContent = "Meldingen staan aan";
      knoppen.melding.disabled = true;
      if (knoppen.test) knoppen.test.hidden = false;
      return;
    }
    if (ios && !los) {
      knoppen.melding.textContent = "Meldingen (eerst op beginscherm zetten)";
      knoppen.melding.disabled = true;
      return;
    }
    knoppen.melding.textContent = "Melding als de krant klaar is";
  };

  if (knoppen.melding) {
    knoppen.melding.addEventListener("click", async () => {
      try {
        const toestemming = await Notification.requestPermission();
        if (toestemming !== "granted") {
          meld("Meldingen zijn niet toegestaan in de browser.");
          return;
        }
        const registratie = await navigator.serviceWorker.ready;
        const { sleutel } = await (await fetch("/api/push/sleutel")).json();
        const abonnement = await registratie.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlB64(sleutel),
        });
        const antwoord = await fetch("/api/push/inschrijven", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ abonnement, apparaat: apparaatNaam() }),
        });
        if (!antwoord.ok) throw new Error("inschrijven mislukte");
        meld("Je krijgt een melding zodra de krant klaar is.");
        knoppen.melding.textContent = "Meldingen staan aan";
        knoppen.melding.disabled = true;
        if (knoppen.test) knoppen.test.hidden = false;
      } catch (fout) {
        meld("Meldingen aanzetten lukte niet: " + fout.message);
      }
    });
  }

  if (knoppen.test) {
    knoppen.test.addEventListener("click", async () => {
      const uitkomst = await (await fetch("/api/push/test", { method: "POST" })).json();
      meld(uitkomst.verzonden
        ? `Proefmelding verstuurd naar ${uitkomst.verzonden} toestel(len).`
        : "Geen toestel ingeschreven voor meldingen.");
    });
  }

  /* ---------------------------------------------------------------- bijwerken */
  const vraagStatus = async () => {
    try {
      return await (await fetch("/api/status", { cache: "no-store" })).json();
    } catch (fout) {
      return null;
    }
  };

  const verversStatus = async () => {
    const gegevens = await vraagStatus();
    if (!gegevens) return;
    bezig = gegevens.bezig;
    for (const knop of [knoppen.maken, knoppen.update]) {
      if (knop) knop.disabled = bezig;
    }
    if (bezig) {
      meld(gegevens.bezig_met === "update"
        ? "De software wordt bijgewerkt…"
        : "De krant wordt gemaakt…");
    } else if (gegevens.gelukt === false) {
      meld("De laatste actie is niet gelukt; zie de regels hieronder.");
    } else if (gegevens.gelukt === true) {
      meld(gegevens.bezig_met === "update"
        ? "Bijgewerkt. Ververs de pagina als je nog niets merkt."
        : "Klaar.");
    }
    toonRegels(gegevens.regels);
    if (!bezig && gegevens.editie && dezeEditie && gegevens.editie !== dezeEditie) {
      toonNieuweEditie(gegevens.editie);
    }
  };

  let gemeld = false;
  const toonNieuweEditie = (editie) => {
    if (gemeld) return;
    gemeld = true;
    const balk = document.getElementById("nieuw-balk");
    if (balk) {
      balk.hidden = false;
      balk.querySelector("a").href = `/editie/${editie}`;
    }
    if (Notification.permission === "granted") {
      new Notification("De krant van vandaag staat klaar", {
        body: "Tik om de nieuwe editie te lezen.",
        icon: "/static/icon-192.png",
        tag: "morgenkrant",
      });
    }
  };

  const startActie = async (pad, klaarTekst) => {
    meld(klaarTekst);
    const antwoord = await fetch(pad, { method: "POST" });
    const uitkomst = await antwoord.json().catch(() => ({}));
    if (!antwoord.ok) {
      meld(uitkomst.melding || "Dat lukte niet.");
      return;
    }
    bezig = true;
    for (const knop of [knoppen.maken, knoppen.update]) {
      if (knop) knop.disabled = true;
    }
    verversStatus();
  };

  if (knoppen.maken) {
    knoppen.maken.addEventListener("click", () =>
      startActie("/api/bijwerken", "De krant wordt nu gemaakt…"));
  }
  if (knoppen.update) {
    knoppen.update.addEventListener("click", () =>
      startActie("/api/update", "De software wordt bijgewerkt…"));
  }
  if (knoppen.controle) {
    knoppen.controle.addEventListener("click", async () => {
      meld("Even kijken of er een nieuwe versie is…");
      const standVan = await (await fetch("/api/update/controle")).json();
      meld(standVan.achter
        ? `Er staat een nieuwe versie klaar (${standVan.nieuwste}); je draait ${standVan.versie}.`
        : `Je draait de nieuwste versie (${standVan.versie}).`);
    });
  }

  if (paneel) {
    verversStatus();
    setInterval(() => {
      if (document.visibilityState === "visible") verversStatus();
    }, 20000);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") verversStatus();
    });
  }
})();
