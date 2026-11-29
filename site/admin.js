// Owner dashboard. The database only answers if you're signed in as the admin account.
(function () {
  var URL_ = "https://pwthxugduzlcceedxqwk.supabase.co", KEY = "sb_publishable_Xx5NcuHzeKpRc_D9l8eSOQ_t_sGck7r";
  var root = document.getElementById("admin"), days = 30;
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function card(label, value, sub) { return '<div class="kpi"><b>' + esc(value) + '</b><span>' + esc(label) + '</span>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</div>'; }
  function table(rows, cols) {
    if (!rows || !rows.length) return '<p class="muted">Nothing yet.</p>';
    return '<table>' + rows.map(function (r) { return '<tr>' + cols.map(function (c, i) { return '<td' + (i ? ' class="num"' : '') + '>' + esc(r[c]) + '</td>'; }).join("") + '</tr>'; }).join("") + '</table>';
  }
  function chart(rows) {
    if (!rows || !rows.length) return '<p class="muted">No views yet. Visits start counting from today.</p>';
    var max = Math.max.apply(null, rows.map(function (r) { return r.views; })), w = 100 / rows.length;
    return '<svg viewBox="0 0 100 40" preserveAspectRatio="none" class="chart">' + rows.map(function (r, i) {
      var h = Math.max(0.6, 36 * r.views / max);
      return '<rect x="' + (i * w + w * 0.12) + '" y="' + (38 - h) + '" width="' + (w * 0.76) + '" height="' + h + '" rx="0.6"><title>' + esc(r.day) + ': ' + r.views + ' views</title></rect>';
    }).join("") + '</svg><p class="muted">' + esc(rows[0].day) + ' to ' + esc(rows[rows.length - 1].day) + ' · hover a bar for the day</p>';
  }
  function render(sb) {
    sb.rpc("admin_stats", { days: days }).then(function (r) {
      if (r.error) { root.innerHTML = '<p>' + (/Not allowed/.test(r.error.message) ? "This page is only for the site owner." : esc(r.error.message)) + '</p>'; return; }
      var d = r.data, acc = d.requests ? Math.round(100 * d.accepted / d.requests) + "% accepted" : "";
      root.innerHTML =
        '<div class="seg">' + [7, 30, 90].map(function (n) { return '<button data-d="' + n + '"' + (n === days ? ' aria-pressed="true"' : '') + '>' + n + ' days</button>'; }).join("") + '</div>' +
        '<div class="kpis">' + card("page views", d.views_total) + card("members", d.members, "+" + d.members_new + " new") +
        card("marked going", d.going_total) + card("connect requests", d.requests, acc) + card("Monday email list", d.digest_on) + card("listing reports", d.flags_open) + '</div>' +
        (d.traffic ? '<h2>Visitors</h2><div class="kpis">' + card("today", d.traffic.visitors_today, "yesterday " + d.traffic.visitors_yesterday) +
          card("this week", d.traffic.visitors_this_week, "last week " + d.traffic.visitors_last_week) +
          card("this month", d.traffic.visitors_this_month, "last month " + d.traffic.visitors_last_month) + '</div>' : '') +
        '<h2>Page views</h2>' + chart(d.views_by_day) +
        '<div class="two"><div><h2>Top pages</h2>' + table(d.top_pages, ["path", "views"]) + '</div>' +
        '<div><h2>Where visitors came from</h2>' + table(d.top_sources, ["ref", "views"]) + '</div></div>' +
        '<div class="two"><div><h2>Most "going"</h2>' + table(d.top_going, ["title", "going"]) + '</div>' +
        '<div><h2>Members by role</h2>' + table(d.roles, ["role", "n"]) + '</div></div>' +
        '<p class="muted">Counts are anonymous: page + referring site only. For countries and devices, see Cloudflare Web Analytics.</p>';
      root.querySelectorAll("[data-d]").forEach(function (b) { b.onclick = function () { days = +b.dataset.d; render(sb); }; });
    });
  }
  var s = document.createElement("script");
  s.src = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2";
  s.onload = function () {
    var sb = window.supabase.createClient(URL_, KEY, { auth: { persistSession: true } });
    sb.auth.getSession().then(function (r) {
      if (!r.data.session) { root.innerHTML = '<p>Sign in first: <a href="/account/?next=/admin/">sign in</a>.</p>'; return; }
      render(sb);
    });
  };
  document.head.appendChild(s);
})();
