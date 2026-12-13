const prefix = "greek-exam-" + new URL(self.registration.scope).pathname + "-";
const release = prefix + "2026-12-14-2";
const files = [
  "./", "./index.html", "./style.css", "./app.js", "./labels.js", "./manifest.webmanifest",
  "./icons/icon-192.png", "./icons/icon-512.png", "./method.html",
  "./data/words.json", "./data/phrases.json", "./data/practice.json", "./data/coverage.json",
  "./greek-exam-vocabulary.xlsx",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(release).then((cache) =>
    cache.addAll(files.map((file) => new Request(file, {cache: "reload"})))));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys
    .filter((key) => key.startsWith(prefix) && key !== release)
    .map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const {request} = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin ||
      !url.href.startsWith(self.registration.scope)) return;
  if (request.headers.has("Range")) return;
  event.respondWith((async () => {
    const cache = await caches.open(release);
    const cached = await cache.match(request, {ignoreSearch: true});
    if (cached) return cached;
    if (request.mode === "navigate") {
      try { return await fetch(request); }
      catch { return (await cache.match("./index.html")) || Response.error(); }
    }
    return fetch(request);
  })());
});
