// The Lineup app shell. Network first, so you always see fresh events when online;
// the last copy you saw opens instantly offline. No push, no tracking.
const CACHE = "lineup-v1";
const SHELL = ["/", "/a.js", "/globe.js?v=12", "/acct.js?v=8", "/manifest.webmanifest", "/icons/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;  // never touch sign-in, Supabase or analytics
  e.respondWith(fetch(req).then((res) => {
    if (res.ok && (req.mode === "navigate" || url.pathname.startsWith("/data/") || SHELL.includes(url.pathname + url.search))) {
      const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy));
    }
    return res;
  }).catch(() => caches.match(req).then((hit) => hit || (req.mode === "navigate" ? caches.match("/") : undefined))));
});
