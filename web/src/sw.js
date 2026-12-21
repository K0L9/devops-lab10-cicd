// Service worker PWA: statyczne pliki z cache (działają offline), API zawsze z sieci.
// Nazwa cache zawiera wersję – po wdrożeniu nowej wersji stary cache jest usuwany.
const CACHE = "lab10-__APP_VERSION__";
const SHELL = ["./", "index.html", "app.js", "lib.js", "style.css", "icon.svg", "manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.pathname.startsWith("/api/")) return;  // API -> sieć
  event.respondWith(caches.match(event.request).then((hit) => hit || fetch(event.request)));
});
