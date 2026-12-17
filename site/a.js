// Visitor stats. Paste the Cloudflare Web Analytics token below to turn them on.
// Cloudflare's beacon sets no cookies and stores no personal data, so no cookie banner is needed.
(function () {
  var TOKEN = "1df4a625119d47e8acd0ebadbf5d91ad";
  if (!TOKEN || location.hostname !== "thelineup.dev") return;
  var s = document.createElement("script");
  s.defer = true;
  s.src = "https://static.cloudflareinsights.com/beacon.min.js";
  s.setAttribute("data-cf-beacon", JSON.stringify({ token: TOKEN }));
  document.head.appendChild(s);
})();

// App install: service worker for offline + "Install app" nudge (Android/desktop prompt, iPhone how-to). Once every 2 weeks at most.
(function () {
  if (!("serviceWorker" in navigator) || location.hostname !== "thelineup.dev") return;
  navigator.serviceWorker.register("/sw.js").catch(function () {});
  var standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  if (standalone) return;
  var seen = 0; try { seen = +localStorage.getItem("lineup_install_nudge") || 0; } catch (e) {}
  if (Date.now() - seen < 14 * 864e5) return;
  var pill;
  function show(text, onTap) {
    if (pill) return;
    pill = document.createElement("div");
    pill.setAttribute("role", "dialog");
    pill.style.cssText = "position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:50;display:flex;gap:10px;align-items:center;" +
      "background:#12161b;color:#e9edf1;border:1px solid #2a323b;border-radius:999px;padding:8px 8px 8px 16px;font:500 14px system-ui,sans-serif;" +
      "box-shadow:0 10px 30px rgba(0,0,0,.5);max-width:calc(100vw - 24px)";
    var t = document.createElement("span"); t.textContent = text; pill.appendChild(t);
    if (onTap) { var b = document.createElement("button"); b.textContent = "Install"; b.style.cssText = "all:unset;cursor:pointer;background:#ffb547;color:#17120a;font-weight:600;border-radius:999px;padding:6px 12px"; b.onclick = onTap; pill.appendChild(b); }
    var x = document.createElement("button"); x.textContent = "\u00d7"; x.setAttribute("aria-label", "Dismiss");
    x.style.cssText = "all:unset;cursor:pointer;color:#9aa7b4;font-size:20px;padding:0 6px"; x.onclick = hide; pill.appendChild(x);
    document.body.appendChild(pill);
  }
  function hide() { try { localStorage.setItem("lineup_install_nudge", String(Date.now())); } catch (e) {} if (pill) pill.remove(); pill = null; }
  var deferred;
  addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault(); deferred = e;
    setTimeout(function () { show("Get The Lineup on your home screen", function () { deferred.prompt(); deferred.userChoice.finally(hide); }); }, 20000);
  });
  var ios = /iphone|ipad|ipod/i.test(navigator.userAgent) && /safari/i.test(navigator.userAgent) && !/crios|fxios/i.test(navigator.userAgent);
  if (ios) setTimeout(function () { show("Add to Home Screen: tap Share, then \u201cAdd to Home Screen\u201d"); }, 25000);
})();

// Private page counter for the owner's /admin/ dashboard. Anonymous: page path + referring site only. No cookies, no IP, no ids.
(function () {
  if (location.hostname !== "thelineup.dev") return;
  // The owner: opening /admin/ once marks this browser so your own visits stop counting.
  try { if (/^\/admin\//.test(location.pathname)) { localStorage.setItem("lineup_owner", "1"); return; } if (localStorage.getItem("lineup_owner")) return; } catch (e) { return; }
  // Skip search-engine crawlers, link previews and automated browsers.
  var ua = navigator.userAgent || "";
  if (navigator.webdriver || /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|embedly|quora|pinterest|vkshare|whatsapp|skype|bingpreview|google-inspectiontool|chrome-lighthouse|python|curl|wget/i.test(ua)) return;
  if (!navigator.languages || !navigator.languages.length) return;
  // "Have I been counted today / this week / this month?" lives only in this browser. Nothing identifying is sent.
  function firstVisit() {
    var d = new Date(), day = d.toISOString().slice(0, 10), mon = day.slice(0, 7);
    var wk = new Date(d); wk.setDate(d.getDate() - ((d.getDay() + 6) % 7)); wk = wk.toISOString().slice(0, 10);
    var out = { nd: false, nw: false, nm: false };
    try {
      var s = JSON.parse(localStorage.getItem("lineup_seen") || "{}");
      if (s.d !== day) { out.nd = true; s.d = day; }
      if (s.w !== wk) { out.nw = true; s.w = wk; }
      if (s.m !== mon) { out.nm = true; s.m = mon; }
      localStorage.setItem("lineup_seen", JSON.stringify(s));
    } catch (e) {}
    return out;
  }
  var ref = "";
  try { var r = document.referrer && new URL(document.referrer); if (r && r.hostname !== location.hostname) ref = r.hostname; } catch (e) {}
  if (!ref) { var u = new URLSearchParams(location.search).get("source") || new URLSearchParams(location.search).get("utm_source"); if (u) ref = u; }
  // Count only after a person has had the page in front of them for 2 seconds (crawlers render and leave).
  var sent = false;
  function send() {
    if (sent || document.visibilityState !== "visible") return;
    sent = true;
    try {
      fetch("https://pwthxugduzlcceedxqwk.supabase.co/rest/v1/rpc/hit", { method: "POST", keepalive: true,
        headers: { "apikey": "sb_publishable_Xx5NcuHzeKpRc_D9l8eSOQ_t_sGck7r", "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ p: location.pathname, r: ref }, firstVisit())) }).catch(function () {});
    } catch (e) {}
  }
  setTimeout(send, 2000);
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") setTimeout(send, 2000); });
})();

// Email-only weekly list: one email + a state, no account needed.
window.lineupList = function (email, st, cb) {
  email = (email || "").trim();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return cb("That email doesn't look right.");
  if (!/^[A-Z]{2}$/.test(st || "")) return cb("Pick your state so we know which meetups to send.");
  var K = "sb_publishable_Xx5NcuHzeKpRc_D9l8eSOQ_t_sGck7r";
  fetch("https://pwthxugduzlcceedxqwk.supabase.co/rest/v1/rpc/subscribe", { method: "POST",
    headers: { apikey: K, Authorization: "Bearer " + K, "Content-Type": "application/json" },
    body: JSON.stringify({ e: email, st: st }) })
    .then(function (r) { if (r.ok) cb(null); else r.json().then(function (j) { cb((j && j.message) || "Something went wrong. Try again."); }, function () { cb("Something went wrong. Try again."); }); })
    .catch(function () { cb("Couldn't reach the server. Check your connection and try again."); });
};
