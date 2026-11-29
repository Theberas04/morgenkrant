/* Service worker van De Morgenkrant: leest offline verder en toont de ochtendmelding. */
const CACHE = "morgenkrant-v1";
const KERN = ["/", "/manifest.webmanifest", "/static/icon-192.png"];

self.addEventListener("install", (gebeurtenis) => {
  gebeurtenis.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(KERN)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (gebeurtenis) => {
  gebeurtenis.waitUntil(
    caches.keys()
      .then((namen) => Promise.all(namen.filter((n) => n !== CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

/* Netwerk eerst: de krant van vandaag is belangrijker dan een oude kopie. Lukt het
   netwerk niet (telefoon zonder bereik), dan tonen we de laatst bewaarde pagina. */
self.addEventListener("fetch", (gebeurtenis) => {
  const verzoek = gebeurtenis.request;
  if (verzoek.method !== "GET" || new URL(verzoek.url).origin !== self.location.origin) return;
  if (new URL(verzoek.url).pathname.startsWith("/api/")) return;

  gebeurtenis.respondWith(
    fetch(verzoek)
      .then((antwoord) => {
        if (antwoord && antwoord.ok && antwoord.type === "basic") {
          const kopie = antwoord.clone();
          caches.open(CACHE).then((cache) => cache.put(verzoek, kopie));
        }
        return antwoord;
      })
      .catch(() => caches.match(verzoek).then((bewaard) => bewaard || caches.match("/")))
  );
});

/* De melding die 's ochtends binnenkomt als de krant klaar is. */
self.addEventListener("push", (gebeurtenis) => {
  let gegevens = { titel: "De Morgenkrant", tekst: "De krant van vandaag staat klaar.", url: "/" };
  try {
    if (gebeurtenis.data) gegevens = { ...gegevens, ...gebeurtenis.data.json() };
  } catch (fout) {
    if (gebeurtenis.data) gegevens.tekst = gebeurtenis.data.text();
  }
  gebeurtenis.waitUntil(
    self.registration.showNotification(gegevens.titel, {
      body: gegevens.tekst,
      tag: gegevens.tag || "morgenkrant",
      renotify: true,
      icon: "/static/icon-192.png",
      badge: "/static/icon-192.png",
      lang: "nl",
      data: { url: gegevens.url || "/" },
    })
  );
});

self.addEventListener("notificationclick", (gebeurtenis) => {
  gebeurtenis.notification.close();
  const doel = (gebeurtenis.notification.data || {}).url || "/";
  gebeurtenis.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((vensters) => {
      for (const venster of vensters) {
        if (new URL(venster.url).origin === self.location.origin) {
          venster.navigate(doel);
          return venster.focus();
        }
      }
      return self.clients.openWindow(doel);
    })
  );
});
