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
      sb.rpc("list_count", {}).then(function (r) {
        if (r.error || r.data == null) return;
        var d = document.createElement("p"); d.className = "muted";
        d.innerHTML = "<b>" + r.data + "</b> on the email-only Monday list (no account).";
        root.insertBefore(d, root.children[1] || null);
      });
      sb.rpc("cpe_stats", {}).then(function (r) {
        if (r.error || !r.data) return;
        var d = document.createElement("p"); d.className = "muted";
        d.innerHTML = "CPE log: <b>" + r.data.people + "</b> people, " + r.data.entries + " entries, " + r.data.hours + " hours logged.";
        root.insertBefore(d, root.children[1] || null);
      });
      squads(sb);
    });
  }

  // ---------- Squads pilot: sign-ups, suggested squads, CSV ----------
  var AREA = { grc: "GRC", soc: "SOC/IR", red: "Red team", cloud: "Cloud/appsec", it: "IT/eng", ai: "AI/ML", other: "Other" };
  var EXP = { "student": 0, "0-2": 1, "3-7": 2, "8+": 3 };
  function score(g) {   // lower is better; follows the plan's matching rules in order of weight
    var s = 0, cos = {}, areas = {}, goals = {}, ints = {}, arr = {};
    g.forEach(function (p) {
      var c = (p.company || "").trim().toLowerCase(); if (c) { if (cos[c]) s += 1000; cos[c] = 1; }
      areas[p.area] = (areas[p.area] || 0) + 1;
      p.goals.forEach(function (x) { goals[x] = (goals[x] || 0) + 1; });
      (p.interests || []).forEach(function (x) { ints[x] = (ints[x] || 0) + 1; });
      arr[p.arrival] = (arr[p.arrival] || 0) + 1;
    });
    var senior = g.filter(function (p) { return p.stage === "8+"; }).length, mid = g.filter(function (p) { return EXP[p.stage] >= 2; }).length;
    if (senior > 1) s += 300 * (senior - 1);
    if (!mid) s += 120;
    Object.keys(areas).forEach(function (a) { if (areas[a] > 2) s += 100 * (areas[a] - 2); });
    if (!Object.keys(goals).some(function (k) { return goals[k] > 1; })) s += 60;
    if (!Object.keys(ints).some(function (k) { return ints[k] > 1; })) s += 30;
    if (!g.some(function (p) { return p.energy === "starter"; })) s += 40;
    if (g.every(function (p) { return p.energy === "listener"; })) s += 40;
    s += 10 * (Object.keys(arr).length - 1);
    return s;
  }
  function suggest(people) {
    var n = people.length; if (n < 3) return [people];
    var k = Math.max(1, Math.round(n / 4)), groups = [];
    for (var i = 0; i < k; i++) groups.push([]);
    people.slice().sort(function (a, b) { return EXP[b.stage] - EXP[a.stage]; }).forEach(function (p, i) {
      var r = Math.floor(i / k) % 2 ? k - 1 - (i % k) : i % k; groups[r].push(p);   // snake deal by experience
    });
    for (var pass = 0; pass < 200; pass++) {      // swap pairs while it lowers the total score
      var improved = false;
      for (var a = 0; a < k; a++) for (var b = a + 1; b < k; b++) for (var x = 0; x < groups[a].length; x++) for (var y = 0; y < groups[b].length; y++) {
        var before = score(groups[a]) + score(groups[b]), t = groups[a][x]; groups[a][x] = groups[b][y]; groups[b][y] = t;
        if (score(groups[a]) + score(groups[b]) < before) improved = true; else { t = groups[a][x]; groups[a][x] = groups[b][y]; groups[b][y] = t; }
      }
      if (!improved) break;
    }
    return groups;
  }
  function csv(rows) {
    var cols = ["squad", "first_name", "contact", "linkedin", "stage", "area", "goals", "interests", "energy", "arrival", "company", "status", "created_at"];
    var q = function (v) { v = Array.isArray(v) ? v.join("; ") : (v == null ? "" : String(v)); return '"' + v.replace(/"/g, '""') + '"'; };
    return cols.join(",") + "\n" + rows.map(function (r) { return cols.map(function (c) { return q(r[c]); }).join(","); }).join("\n");
  }
  function squads(sb) {
    sb.rpc("squad_list", {}).then(function (r) {
      if (r.error || !r.data) return;
      var all = r.data, live = all.filter(function (p) { return ["skipped", "dropped"].indexOf(p.status) < 0; });
      var box = document.createElement("section"); box.id = "squads";
      if (!all.length) { box.innerHTML = '<h2>Squads</h2><p class="muted">No sign-ups yet. Share thelineup.dev/squads/.</p>'; root.appendChild(box); return; }
      var groups = suggest(live);
      groups.forEach(function (g, i) { g.forEach(function (p) { p.squad = p.squad || (i + 1); }); });
      box.innerHTML = '<h2>Squads · ' + live.length + ' signed up</h2>' +
        '<p class="muted">Suggested squads follow the plan\'s rules (no coworkers, mixed experience and roles, a shared goal, a starter in each). Check every LinkedIn first; swap people by hand if something looks off.</p>' +
        groups.map(function (g, i) {
          return '<h3 style="margin:18px 0 6px">Squad ' + (i + 1) + (score(g) >= 100 ? ' <small style="color:#ff7a6b">check this one</small>' : '') + '</h3><table>' + g.map(function (p) {
            return '<tr><td><a href="' + esc(p.linkedin) + '" target="_blank" rel="noopener">' + esc(p.first_name) + '</a></td><td>' + esc(p.stage) + ' yrs · ' + esc(AREA[p.area] || p.area) +
              '</td><td>' + esc(p.goals.join(", ")) + '</td><td>' + esc(p.energy) + ' · ' + esc(p.arrival) + '</td><td>' + esc(p.contact) + '</td></tr>';
          }).join("") + '</table>';
        }).join("") +
        '<p><a class="btn" id="sqcsv" href="#">Download as spreadsheet (CSV)</a></p>';
      root.appendChild(box);
      document.getElementById("sqcsv").onclick = function (e) {
        e.preventDefault();
        var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv(all)], { type: "text/csv" })); a.download = "squads.csv"; a.click();
      };
      if (location.hash === "#squads") box.scrollIntoView();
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
