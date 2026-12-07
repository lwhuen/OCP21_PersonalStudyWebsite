const CACHE = "ocp21-4bd113fd1c";
const ASSETS = ["./", "index.html", "style.css?v=835addb11b", "search.js?v=835addb11b", "Week-01-glossary.html", "Week-01-notes.html", "Week-02-glossary.html", "Week-02-notes.html", "Week-03-glossary.html", "Week-03-notes.html", "Week-04-glossary.html", "Week-04-notes.html", "Week-05-glossary.html", "Week-05-notes.html", "Week-06-glossary.html", "Week-06-notes.html", "Week-07-glossary.html", "Week-07-notes.html", "Week-08-glossary.html", "Week-08-notes.html", "coverage.html", "review.html", "stats.html", "strategy.html", "study-plan.html", "favicon.svg", "icon-192.png", "icon-512.png", "manifest.webmanifest"];
const CORE_COUNT = 4;

const CORE = ASSETS.slice(0, CORE_COUNT);

self.addEventListener("install", (event) => {
  const fresh = (url) => new Request(url, { cache: "reload" });
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(CORE.map(fresh)).then(() =>
        Promise.all(ASSETS.slice(CORE_COUNT).map((url) => cache.add(fresh(url)).catch(() => {})))
      ))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;
  const keep = (response) => {
    if (response.ok) {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy));
    }
    return response;
  };
  if (request.mode === "navigate") {
    event.respondWith(
      caches.match(request, { ignoreSearch: true }).then((hit) =>
        hit || fetch(request).then(keep).catch(() => caches.match("index.html"))
      )
    );
    return;
  }
  event.respondWith(caches.match(request).then((hit) => hit || fetch(request).then(keep)));
});
