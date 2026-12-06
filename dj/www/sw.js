// Zynthian-Zentrale – Service Worker: die Seite startet auch ohne Verbindung (zeigt dann „nicht gefunden – mit dem
// WLAN „Zynthian“ verbinden“ und sucht den Zynthian selbst). Erst das Netz (frisch vom Zynthian), ohne Antwort binnen
// 3 s der gemerkte Stand. Die Schnittstelle (/api/…) wird nie gemerkt. Fremde Adressen (Suche) gehen unverändert durch.
// Browser erlauben Service Worker nur über https oder localhost – über http im eigenen Netz bleibt es eine normale Seite.
const KASTEN = "zentrale-1";
const GRUND = ["/", "/manifest.webmanifest", "/zentrale-icon.svg", "/qr.js"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(KASTEN).then(k => k.addAll(GRUND)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(n => Promise.all(n.filter(x => x !== KASTEN).map(x => caches.delete(x))))
    .then(() => self.clients.claim()));
});

function mitZeit(anfrage, ms) {
  return new Promise((ja, nein) => {
    const t = setTimeout(() => nein(new Error("Zeit")), ms);
    fetch(anfrage).then(r => { clearTimeout(t); ja(r); }, f => { clearTimeout(t); nein(f); });
  });
}

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  const pfad = u.pathname === "/index.html" ? "/" : u.pathname;
  if (!GRUND.includes(pfad)) return;
  e.respondWith((async () => {
    const k = await caches.open(KASTEN);
    try {
      const r = await mitZeit(e.request, 3000);
      if (r.ok) k.put(pfad, r.clone());
      return r;
    } catch (f) {
      return (await k.match(pfad)) || Response.error();
    }
  })());
});
