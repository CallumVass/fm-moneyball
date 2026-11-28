// Draws every screen of the Moneyball page from data.json. The analysis step works out every number; this only draws,
// apart from the Sell what-if, which adds up the ticked players' money as they are ticked.
(function () {
  "use strict";

  var embedded = JSON.parse(document.getElementById("report-data").textContent);
  var live = !embedded;            // served by the local app: fetch the data and watch for new exports
  var data = embedded;
  var P = {}, SLOTS = {};
  var ORDER = { yes: 0, stretch: 1, no: 2 };
  var AFFORD = { yes: "Within budget", stretch: "A stretch", no: "Out of reach" };
  var VERDICT = { yes: "Within budget.", stretch: "A stretch. Only the low end of his value fits.",
                  no: "Out of reach. His value and wage are above what you have." };
  var TITLES = { home: "Home", slot: "Slot", targets: "Targets", sell: "Sell", transfers: "Transfers", player: "Player", tactic: "Tactic", team: "Team", eleven: "Eleven", style: "Style" };
  // Where each slot sits: x across, y up the pitch, as percentages. Wide slots are pulled in so names stay on the pitch.
  var SPOT = {
    GK: [50, 13], DR: [86, 32], DCR: [76, 34], DC: [50, 31], DCL: [24, 34], DL: [14, 32],
    WBR: [86, 53], WBL: [14, 53], DMR: [62, 52], DMC: [50, 50], DML: [38, 52],
    MR: [86, 64], MCR: [64, 64], MC: [50, 64], MCL: [36, 64], ML: [14, 64],
    AMR: [77, 73], AMCR: [64, 76], AMC: [50, 76], AMCL: [36, 76], AML: [23, 73],
    STR: [64, 90], ST: [50, 90], STL: [36, 90]
  };
  var PITCH_LINES = '<svg class="lines" viewBox="0 0 68 88" preserveAspectRatio="none" aria-hidden="true"><g fill="none">' +
    '<rect x="2" y="2" width="64" height="84"/><line x1="2" y1="44" x2="66" y2="44"/><circle cx="34" cy="44" r="8"/>' +
    '<rect x="15" y="2" width="38" height="13"/><rect x="25" y="2" width="18" height="5"/>' +
    '<rect x="15" y="73" width="38" height="13"/><rect x="25" y="81" width="18" height="5"/></g></svg>';
  var RING = '<svg class="ring" viewBox="0 0 100 100" aria-hidden="true"><path d="M52 6c26 1 43 20 42 44-1 26-21 44-46 43' +
    'C22 92 5 73 7 48 9 24 27 7 50 6c5 0 9 1 13 3"/></svg>';

  // What the person has picked, kept across redraws so a new export never moves them.
  var ui = { phase: "inPossession", lastSlot: null, hideOut: true, picked: {}, chip: "all", onlyUp: true,
             hideOutTargets: true, gainDir: -1, ticked: {}, playerSlot: {}, min: null, typed: null,
             targetPlot: "value", styleOverlay: 0 };

  /* ---------------------------------------------------------------- small helpers */

  function esc(text) {
    return String(text === null || text === undefined ? "" : text).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  // Rounds half to even, as the analysis step does, so a figure reads the same on every screen.
  function rnd(n) {
    var floor = Math.floor(n);
    if (Math.abs(n - floor - 0.5) < 1e-9) return floor % 2 === 0 ? floor : floor + 1;
    return Math.round(n);
  }
  function trim(text) { return text.indexOf(".") < 0 ? text : text.replace(/0+$/, "").replace(/\.$/, ""); }
  function money(n, week) {
    if (n === null || n === undefined) return "Unknown";
    var text = n >= 1e6 ? "£" + trim((n / 1e6).toFixed(2)) + "M"
      : n >= 1e3 ? "£" + trim((n / 1e3).toFixed(n < 1e4 ? 2 : 1)) + "K"
      : "£" + n.toFixed(0);
    return text + (week ? " a week" : "");
  }
  function signed(n) {
    var r = rnd(n);
    return r > 0 ? "+" + r : r < 0 ? "−" + Math.abs(r) : "0";
  }
  function state(score) {
    return score === null || score === undefined ? "none" : score >= 65 ? "strong" : score >= 50 ? "fine" : "weak";
  }
  function role(slot) {
    var a = slot.inPossession.role || slot.inPossession.abbreviation, b = slot.outOfPossession.role || slot.outOfPossession.abbreviation;
    return a === b ? a : a + " / " + b;
  }
  function plural(n, one, many) { return n === 1 ? one : many; }
  function age(p) { return p.age === null ? "" : rnd(p.age); }
  function mark(low, high, limit) {
    if (low === null || high === null || limit === null || limit === undefined) return null;
    return high <= limit ? "yes" : low <= limit ? "stretch" : "no";
  }
  function worse(a, b) {
    if (!a) return b; if (!b) return a;
    return ORDER[a] >= ORDER[b] ? a : b;
  }
  function tag(text, cls) { return '<span class="tag' + (cls ? " " + cls : "") + '">' + esc(text) + "</span>"; }
  function budgetTag(p) { return tag(AFFORD[p.afford] || "Budget unknown", "a-" + (p.afford || "unknown")); }
  function tags(p) { return p.source === "squad" ? tag("Squad") : tag("Target") + budgetTag(p); }
  function nameLink(p) { return '<a href="#player-' + esc(p.id) + '"><b>' + esc(p.name) + "</b></a>"; }
  function bar(width, cls, tick) {
    return '<span class="track"><span class="fill' + (cls ? " " + cls : "") + '" style="width:' + width + '%"></span>' +
      (tick === null || tick === undefined ? "" : '<span class="tick" style="left:' + tick + '%"></span>') + "</span>";
  }
  // What the scouts know of an attribute: "12", or "8 to 14" where they have only a range.
  function span(a) { return a.low === a.high ? rnd(a.low) : rnd(a.low) + " to " + rnd(a.high); }
  // A score resting on scouted ranges could lie anywhere in this band; said only when the band is wide.
  function band(fit) { return fit && fit.high - fit.low > 10 ? "could be " + rnd(fit.low) + " to " + rnd(fit.high) : ""; }
  function bestIn(code) {
    var best = SLOTS[code] && SLOTS[code].best;
    return best ? { p: P[best.id], score: best.score } : { p: null, score: null };
  }
  function index() {
    P = {}; SLOTS = {};
    data.squad.concat(data.targets).forEach(function (p) { P[p.id] = p; });
    data.slots.forEach(function (s) { SLOTS[s.slot] = s; });
  }
  // The slot "Slots" opens: the last one looked at, or the biggest gap the first time.
  function slotsHome() {
    if (ui.lastSlot && SLOTS[ui.lastSlot]) return ui.lastSlot;
    if (data.gaps.length) return data.gaps[0].slot;
    var weakest = data.slots.slice().sort(function (a, b) {
      return (a.best ? a.best.score : -1) - (b.best ? b.best.score : -1);
    })[0];
    return weakest ? weakest.slot : "";
  }

  /* ---------------------------------------------------------------- charts */

  function shortLbl(text, max) {
    var s = String(text || "").replace(/\s*\(%\)/g, " %").replace(/\s+per\s+90(\s+minutes)?/i, "/90").replace(/\s+per\s+game/i, "/gm")
      .replace(/^Open\s+play\s+/i, "OP ").replace(/\s+completion\s+ratio/i, " %").replace(/\s+won\s+ratio/i, " won %");
    return s.length > (max || 18) ? s.slice(0, (max || 18) - 1) + "\u2026" : s;
  }

  function logMoney(v) { return Math.log10(1 + Math.max(0, v) / 1000); }

  function radarSvg(axes, series, opts) {
    opts = opts || {};
    var n = axes.length;
    if (n < 3) return "";
    var size = opts.size || 320, cx = size / 2, cy = size / 2, r = opts.radius || (size * 0.34);
    var pt = function (i, val) {
      var a = -Math.PI / 2 + (2 * Math.PI * i) / n;
      var d = (Math.max(0, Math.min(100, val || 0)) / 100) * r;
      return [cx + Math.cos(a) * d, cy + Math.sin(a) * d];
    };
    var rings = [25, 50, 75, 100].map(function (lv) {
      var pts = axes.map(function (_, i) { var p = pt(i, lv); return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ");
      return '<polygon class="vz-grid" points="' + pts + '"/>';
    }).join("");
    var spokes = axes.map(function (ax, i) {
      var end = pt(i, 100), lbl = pt(i, 118);
      var dx = lbl[0] - cx, anchor = Math.abs(dx) < 8 ? "middle" : dx > 0 ? "start" : "end";
      var dy = lbl[1] - cy, base = dy < -r * 0.85 ? "auto" : dy > r * 0.85 ? "hanging" : "central";
      return '<line class="vz-grid" x1="' + cx + '" y1="' + cy + '" x2="' + end[0].toFixed(1) + '" y2="' + end[1].toFixed(1) + '"/>' +
        '<text class="vz-lbl" x="' + lbl[0].toFixed(1) + '" y="' + lbl[1].toFixed(1) + '" text-anchor="' + anchor + '" dominant-baseline="' + base + '">' + esc(shortLbl(ax.label, opts.maxLbl || 16)) + "</text>";
    }).join("");
    var polys = series.map(function (s) {
      var pts = axes.map(function (_, i) { var p = pt(i, s.values[i]); return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ");
      var dots = axes.map(function (ax, i) {
        if (s.values[i] === null || s.values[i] === undefined) return "";
        var p = pt(i, s.values[i]);
        var tip = ax.label + ": " + rnd(s.values[i]) + (s.name ? " (" + s.name + ")" : "");
        return '<g class="vz-pt"' + (ax.link ? ' data-link="' + esc(ax.link) + '"' : "") + ' data-tip="' + esc(tip) + '">' +
          '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="3.2" fill="' + (s.dot || "var(--ink)") + '"><title>' + esc(tip) + "</title></circle></g>";
      }).join("");
      return '<polygon class="' + s.cls + '" points="' + pts + '"/>' + dots;
    }).join("");
    return '<svg class="vz-svg ' + (opts.cls || "vz-radar") + '" viewBox="0 0 ' + size + " " + size + '" role="img" aria-label="' + esc(opts.aria || "Radar chart") + '">' +
      rings + spokes + polys + "</svg>";
  }

  function targetsScatter(rows, chip) {
    if (!rows.length) return "";
    var byAge = ui.targetPlot === "age";
    var pts = rows.filter(function (r) {
      return byAge ? (r.p.age !== null && r.p.age !== undefined) : (r.p.valueLow !== null && r.p.valueLow !== undefined);
    });
    if (pts.length < 2 && !byAge) { byAge = true; pts = rows.filter(function (r) { return r.p.age !== null && r.p.age !== undefined; }); }
    if (pts.length < 2) return "";
    var omitted = rows.length - pts.length;
    var W = 760, H = 250, L = 52, R = 24, T = 20, B = 38, pw = W - L - R, ph = H - T - B;
    var xs, ys, xMin, xMax, yMin, yMax, xTicks = [], yTicks = [];
    if (byAge) {
      var ages = pts.map(function (r) { return r.p.age; });
      xMin = Math.max(15, Math.floor(Math.min.apply(null, ages) - 1));
      xMax = Math.min(42, Math.ceil(Math.max.apply(null, ages) + 1));
      if (xMax <= xMin) xMax = xMin + 4;
      var step = xMax - xMin > 14 ? 4 : 2;
      for (var a = Math.ceil(xMin / step) * step; a <= xMax; a += step) xTicks.push([a, String(a)]);
      var gains = pts.map(function (r) { return r.gain === null ? null : r.gain; }).filter(function (g) { return g !== null; });
      var topG = gains.length ? Math.max.apply(null, gains) : 10;
      var lowG = gains.length ? Math.min.apply(null, gains) : 0;
      yMin = Math.min(0, Math.floor(lowG / 5) * 5);
      yMax = Math.max(10, Math.ceil((topG + 4) / 5) * 5);
      for (var y = yMin; y <= yMax; y += Math.max(5, Math.ceil((yMax - yMin) / 4 / 5) * 5)) yTicks.push([y, y > 0 ? "+" + y : String(y)]);
      xs = function (r) { return L + ((r.p.age - xMin) / (xMax - xMin)) * pw; };
      ys = function (r) { var v = r.gain === null ? yMax - 1 : r.gain; return T + ph - ((v - yMin) / (yMax - yMin)) * ph; };
    } else {
      var vals = pts.map(function (r) { return r.p.valueLow; });
      var maxV = Math.max.apply(null, vals);
      if (data.club.transferBudget && data.club.transferBudget > 0) maxV = Math.max(maxV, data.club.transferBudget * 1.15);
      xMin = 0; xMax = Math.max(logMoney(10000), logMoney(maxV) * 1.05);
      [0, 5e3, 25e3, 1e5, 5e5, 2e6, 1e7, 5e7].forEach(function (v) {
        if (logMoney(v) <= xMax * 1.01) xTicks.push([logMoney(v), v === 0 ? "Free" : money(v)]);
      });
      var fits = pts.map(function (r) { return r.fit; });
      var bestSlotScore = chip !== "all" ? bestIn(chip).score : null;
      yMin = Math.max(0, Math.floor((Math.min.apply(null, fits.concat(bestSlotScore !== null ? [bestSlotScore] : [])) - 4) / 10) * 10);
      yMax = Math.min(100, Math.ceil((Math.max.apply(null, fits.concat(bestSlotScore !== null ? [bestSlotScore] : [])) + 4) / 10) * 10);
      if (yMax - yMin < 20) { yMin = Math.max(0, yMin - 10); yMax = Math.min(100, yMax + 10); }
      for (var f = yMin; f <= yMax; f += (yMax - yMin > 50 ? 20 : 10)) yTicks.push([f, String(f)]);
      xs = function (r) { return L + ((logMoney(r.p.valueLow) - xMin) / (xMax - xMin)) * pw; };
      ys = function (r) { return T + ph - ((r.fit - yMin) / (yMax - yMin)) * ph; };
    }
    var xAt = function (v) { return L + ((v - xMin) / (xMax - xMin)) * pw; };
    var yAt = function (v) { return T + ph - ((v - yMin) / (yMax - yMin)) * ph; };
    var grid = yTicks.map(function (t) {
      var py = yAt(t[0]);
      return '<line class="vz-grid" x1="' + L + '" y1="' + py.toFixed(1) + '" x2="' + (W - R) + '" y2="' + py.toFixed(1) + '"/>' +
        '<text class="vz-lbl" x="' + (L - 8) + '" y="' + py.toFixed(1) + '" text-anchor="end" dominant-baseline="central">' + esc(t[1]) + "</text>";
    }).join("") + xTicks.map(function (t) {
      var px = xAt(t[0]);
      return '<line class="vz-grid" x1="' + px.toFixed(1) + '" y1="' + T + '" x2="' + px.toFixed(1) + '" y2="' + (T + ph) + '"/>' +
        '<text class="vz-lbl" x="' + px.toFixed(1) + '" y="' + (T + ph + 16) + '" text-anchor="middle">' + esc(t[1]) + "</text>";
    }).join("");
    var refs = "";
    if (!byAge && data.club.transferBudget !== null && data.club.transferBudget !== undefined) {
      var bx = xAt(logMoney(data.club.transferBudget));
      if (bx >= L && bx <= W - R) {
        refs += '<line class="vz-ref is-red" x1="' + bx.toFixed(1) + '" y1="' + T + '" x2="' + bx.toFixed(1) + '" y2="' + (T + ph) + '"/>' +
          '<text class="vz-lbl" style="fill:var(--accent)" x="' + Math.min(W - R - 4, bx + 4).toFixed(1) + '" y="' + (T + 10) + '" text-anchor="' + (bx > W - 110 ? "end" : "start") + '">Budget ' + esc(money(data.club.transferBudget)) + "</text>";
      }
    }
    if (!byAge && chip !== "all" && bestIn(chip).score !== null) {
      var my = yAt(bestIn(chip).score);
      refs += '<line class="vz-ref" x1="' + L + '" y1="' + my.toFixed(1) + '" x2="' + (W - R) + '" y2="' + my.toFixed(1) + '"/>' +
        '<text class="vz-lbl-b" x="' + (W - R - 4) + '" y="' + (my - 5).toFixed(1) + '" text-anchor="end">Your best at ' + esc(chip) + ": " + rnd(bestIn(chip).score) + "</text>";
    }
    if (byAge && yMin < 0 && yMax > 0) {
      var zy = yAt(0);
      refs += '<line class="vz-ref" x1="' + L + '" y1="' + zy.toFixed(1) + '" x2="' + (W - R) + '" y2="' + zy.toFixed(1) + '"/>';
    }
    var labelled = [];
    var dots = pts.slice().reverse().map(function (r) {
      var px = xs(r), py = ys(r), p = r.p;
      var fill = p.afford === "yes" ? "var(--pitch)" : p.afford === "stretch" ? "var(--surface)" : p.afford === "no" ? "var(--accent)" : "var(--bar-2)";
      var stroke = p.afford === "stretch" ? "var(--ink)" : "var(--surface)";
      var rad = r.gain === null || r.gain >= 8 ? 6 : 4.8;
      var tip = p.name + " \u00b7 " + r.code + " \u00b7 Fit " + rnd(r.fit) + (r.gain === null ? " (no cover)" : " (" + signed(r.gain) + ")") +
        " \u00b7 Age " + age(p) + " \u00b7 " + p.valueText + " \u00b7 " + (AFFORD[p.afford] || "Budget unknown");
      return '<g class="vz-pt" tabindex="0" role="link" data-href="#player-' + esc(p.id) + '" data-link="p-' + esc(p.id) + '" data-tip="' + esc(tip) + '" aria-label="' + esc(tip) + '">' +
        '<circle class="vz-dot-halo" cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + (rad + 4) + '"/>' +
        '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + rad + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="1.6"><title>' + esc(tip) + "</title></circle></g>";
    }).join("");
    pts.slice(0, 6).forEach(function (r) {
      var px = xs(r), py = ys(r);
      if (labelled.some(function (o) { return Math.abs(o[0] - px) < 72 && Math.abs(o[1] - py) < 15; })) return;
      labelled.push([px, py, r.p.name.split(" ").slice(-1)[0]]);
    });
    var names = labelled.map(function (o) {
      var right = o[0] < W - 110;
      return '<text class="vz-pt-lbl" x="' + (o[0] + (right ? 8 : -8)).toFixed(1) + '" y="' + (o[1] + 3).toFixed(1) + '" text-anchor="' + (right ? "start" : "end") + '">' + esc(o[2]) + "</text>";
    }).join("");
    var modeSeg = [["value", "Fit vs value"], ["age", "Gain vs age"]].map(function (b) {
      return '<button type="button" data-target-plot="' + b[0] + '" data-focus="tplot-' + b[0] + '" aria-pressed="' + ((byAge ? "age" : "value") === b[0]) + '">' + b[1] + "</button>";
    }).join("");
    return '<section class="vz vz-scatter"><div class="vz-head"><div class="vz-legend">' +
      '<span><i class="vz-sw is-pitch"></i>Within budget</span><span><i class="vz-sw is-ring"></i>Stretch</span><span><i class="vz-sw is-red"></i>Out of reach</span>' +
      (omitted ? "<span>" + omitted + " without " + (byAge ? "age" : "value") + " not plotted</span>" : "") +
      '</div><div class="seg" role="group" aria-label="Chart axes">' + modeSeg + "</div></div>" +
      '<p class="vz-tip is-idle" data-vz-tip>Hover a dot or row to cross-highlight; click a dot to open the player.</p>' +
      '<svg class="vz-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Targets scatter plot">' +
      grid + refs + dots + names +
      '<text class="vz-lbl" x="' + (L + pw / 2) + '" y="' + (H - 4) + '" text-anchor="middle">' + (byAge ? "Age" : "Estimated transfer value (low end, log scale)") + "</text>" +
      '<text class="vz-lbl" x="14" y="' + (T + ph / 2) + '" text-anchor="middle" transform="rotate(-90 14 ' + (T + ph / 2) + ')">' + (byAge ? "Fit gain" : "Fit score") + "</text></svg></section>";
  }

  function sellScatter(cases) {
    var pts = cases.map(function (c) { return { c: c, p: P[c.id] }; }).filter(function (x) { return x.p && x.p.valueHigh !== null; });
    if (pts.length < 3) return "";
    var W = 680, H = 250, L = 58, R = 22, T = 22, B = 38, pw = W - L - R, ph = H - T - B;
    var vals = pts.map(function (x) { return x.p.valueHigh; }).sort(function (a, b) { return a - b; });
    var medVal = vals[Math.floor(vals.length / 2)];
    var maxV = Math.max(10000, vals[vals.length - 1]);
    var yMax = logMoney(maxV) * 1.06;
    var xAt = function (fit) { return L + (Math.max(0, Math.min(100, fit)) / 100) * pw; };
    var yAt = function (v) { return T + ph - (logMoney(v) / yMax) * ph; };
    var mx = xAt(55), my = yAt(medVal);
    var grid = [0, 25, 50, 75, 100].map(function (f) {
      var px = xAt(f);
      return '<line class="vz-grid" x1="' + px.toFixed(1) + '" y1="' + T + '" x2="' + px.toFixed(1) + '" y2="' + (T + ph) + '"/>' +
        '<text class="vz-lbl" x="' + px.toFixed(1) + '" y="' + (T + ph + 16) + '" text-anchor="middle">' + (f === 0 ? "No slot" : f) + "</text>";
    }).join("");
    [0, 1e4, 5e4, 2.5e5, 1e6, 5e6, 2.5e7].forEach(function (v) {
      if (logMoney(v) > yMax * 1.01) return;
      var py = yAt(v);
      grid += '<line class="vz-grid" x1="' + L + '" y1="' + py.toFixed(1) + '" x2="' + (W - R) + '" y2="' + py.toFixed(1) + '"/>' +
        '<text class="vz-lbl" x="' + (L - 8) + '" y="' + py.toFixed(1) + '" text-anchor="end" dominant-baseline="central">' + (v === 0 ? "\u00a30" : money(v)) + "</text>";
    });
    var quads = '<line class="vz-ref is-muted" x1="' + mx.toFixed(1) + '" y1="' + T + '" x2="' + mx.toFixed(1) + '" y2="' + (T + ph) + '"/>' +
      '<line class="vz-ref is-muted" x1="' + L + '" y1="' + my.toFixed(1) + '" x2="' + (W - R) + '" y2="' + my.toFixed(1) + '"/>' +
      '<text class="vz-quad is-red" x="' + (L + 6) + '" y="' + (T + 12) + '">Sell first (high value, poor fit)</text>' +
      '<text class="vz-quad" x="' + (W - R - 6) + '" y="' + (T + 12) + '" text-anchor="end">Core assets</text>' +
      '<text class="vz-quad" x="' + (L + 6) + '" y="' + (T + ph - 6) + '">Move on / release</text>' +
      '<text class="vz-quad" x="' + (W - R - 6) + '" y="' + (T + ph - 6) + '" text-anchor="end">Bargain depth</text>';
    var labelled = [];
    var dots = pts.slice().reverse().map(function (x) {
      var p = x.p, c = x.c, fit = p.bestScore === null ? 4 : p.bestScore;
      var px = xAt(fit), py = yAt(p.valueHigh), on = !!ui.ticked[p.id];
      var rad = on ? 6.8 : c.case >= 55 ? 6 : 5;
      var fill = on ? "var(--accent)" : c.case >= 55 ? "var(--surface)" : "var(--ink)";
      var stroke = on ? "var(--ink)" : c.case >= 55 ? "var(--accent)" : "var(--surface)";
      var tip = p.name + " \u00b7 Case " + c.case + " \u00b7 " + (p.bestScore === null ? "No slot" : "Fit " + rnd(p.bestScore)) +
        " \u00b7 " + p.valueText + (on ? " \u00b7 Ticked to sell" : "") + (c.reasons[0] ? " \u2014 " + c.reasons[0] : "");
      return '<g class="vz-pt" tabindex="0" role="checkbox" aria-checked="' + on + '" data-tick-toggle="' + esc(p.id) + '" data-link="p-' + esc(p.id) + '" data-tip="' + esc(tip) + '" aria-label="' + esc(tip) + '">' +
        '<circle class="vz-dot-halo" cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + (rad + 4) + '"/>' +
        '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + rad + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="' + (c.case >= 55 || on ? 2.2 : 1.5) + '"><title>' + esc(tip) + "</title></circle></g>";
    }).join("");
    pts.filter(function (x, i) { return i < 5 || ui.ticked[x.p.id]; }).forEach(function (x) {
      var px = xAt(x.p.bestScore === null ? 4 : x.p.bestScore), py = yAt(x.p.valueHigh);
      if (labelled.some(function (o) { return Math.abs(o[0] - px) < 70 && Math.abs(o[1] - py) < 15; })) return;
      labelled.push([px, py, x.p.name.split(" ").slice(-1)[0]]);
    });
    var names = labelled.map(function (o) {
      var right = o[0] < W - 110;
      return '<text class="vz-pt-lbl" x="' + (o[0] + (right ? 9 : -9)).toFixed(1) + '" y="' + (o[1] + 3).toFixed(1) + '" text-anchor="' + (right ? "start" : "end") + '">' + esc(o[2]) + "</text>";
    }).join("");
    return '<section class="vz vz-scatter"><div class="vz-head"><div class="vz-legend">' +
      '<span><i class="vz-sw is-red-ring"></i>Strong sell case</span><span><i class="vz-sw is-navy"></i>Squad</span><span><i class="vz-sw is-red"></i>Ticked in what-if</span></div></div>' +
      '<p class="vz-tip is-idle" data-vz-tip>Click any dot to tick or untick him in the what-if simulator.</p>' +
      '<svg class="vz-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Squad value versus fit">' +
      grid + quads + dots + names +
      '<text class="vz-lbl" x="' + (L + pw / 2) + '" y="' + (H - 4) + '" text-anchor="middle">Best tactical fit score</text>' +
      '<text class="vz-lbl" x="14" y="' + (T + ph / 2) + '" text-anchor="middle" transform="rotate(-90 14 ' + (T + ph / 2) + ')">Transfer value (high end)</text></svg></section>';
  }

  function playerMiniPitch(p, activeSlot) {
    var marks = data.slots.map(function (s) {
      var spot = SPOT[s.slot] || [50, 50];
      var fit = p.fits[s.slot], canPlay = p.eligible.indexOf(s.slot) >= 0;
      if (!canPlay && !fit) {
        return '<span class="mp-mk is-off" style="left:' + spot[0] + "%;top:" + (100 - spot[1]) + '%" aria-hidden="true"></span>';
      }
      var score = fit ? fit.score : null, kind = state(score), on = s.slot === activeSlot;
      var tagEl = fit ? "button" : "span";
      return "<" + tagEl + (fit ? ' type="button" data-player-slot="' + esc(s.slot) + '" data-focus="pslot-' + esc(s.slot) + '" aria-pressed="' + on + '"' : "") +
        ' class="mp-mk is-' + kind + '" style="left:' + spot[0] + "%;top:" + (100 - spot[1]) + '%" aria-label="' + esc(s.slot + (score === null ? ", not scored" : ", fit " + rnd(score))) + '">' +
        (score === null ? "?" : rnd(score)) + '<span class="mp-code">' + esc(s.slot) + "</span></" + tagEl + ">";
    }).join("");
    return '<div class="mini-pitch" role="group" aria-label="Slots he can play">' + PITCH_LINES + marks + "</div>";
  }

  function playerDumbbell(p, codes) {
    var both = codes.filter(function (c) { var f = p.fits[c]; return f && f.can !== null && f.can !== undefined && f.does !== null && f.does !== undefined; });
    if (!both.length) return "";
    var rows = both.map(function (c) {
      var f = p.fits[c], lo = Math.min(f.can, f.does), hi = Math.max(f.can, f.does), up = f.does >= f.can;
      var color = Math.abs(f.does - f.can) < 4 ? "var(--ink-2)" : up ? "var(--pitch)" : "var(--accent)";
      var x = function (v) { return 8 + (Math.max(0, Math.min(100, v)) / 100) * 184; };
      return '<li class="db-row" data-link="ps-' + esc(c) + '"><button type="button" class="slot" style="border:0;background:none;padding:0;text-align:left;cursor:pointer" data-player-slot="' + esc(c) + '">' + esc(c) + "</button>" +
        '<svg class="vz-svg" viewBox="0 0 200 22" role="img" aria-label="' + esc(c + ": attributes " + rnd(f.can) + ", matches " + rnd(f.does)) + '">' +
        '<line x1="8" y1="11" x2="192" y2="11" stroke="var(--track)" stroke-width="4" stroke-linecap="round"/>' +
        '<line x1="' + x(lo).toFixed(1) + '" y1="11" x2="' + x(hi).toFixed(1) + '" y2="11" stroke="' + color + '" stroke-width="3.5" stroke-linecap="round"/>' +
        '<line x1="' + x(f.score).toFixed(1) + '" y1="4" x2="' + x(f.score).toFixed(1) + '" y2="18" stroke="var(--ink)" stroke-width="1.8"/>' +
        '<circle cx="' + x(f.can).toFixed(1) + '" cy="11" r="4.5" fill="var(--surface)" stroke="var(--ink)" stroke-width="2"><title>Attributes: ' + rnd(f.can) + "</title></circle>" +
        '<circle cx="' + x(f.does).toFixed(1) + '" cy="11" r="4.5" fill="' + color + '"><title>Match stats: ' + rnd(f.does) + "</title></circle></svg>" +
        '<span class="db-nums">' + rnd(f.can) + " \u2192 <b>" + rnd(f.does) + "</b></span></li>";
    }).join("");
    return '<h3 class="apart">Attributes vs match output</h3><div class="vz-legend">' +
      '<span><i class="vz-sw is-ring"></i>Can (attributes)</span><span><i class="vz-sw is-pitch"></i>Outperforming</span><span><i class="vz-sw is-red"></i>Underperforming</span></div>' +
      '<ol class="rows">' + rows + "</ol>";
  }

  function divergingRow(s) {
    var pct = 0;
    if (s.team !== null && s.team !== undefined && s.league !== null && s.league !== undefined) {
      pct = s.league === 0 ? (s.team === 0 ? 0 : 40) : ((s.team - s.league) / Math.abs(s.league)) * 100;
    }
    var capped = Math.max(-50, Math.min(50, pct));
    var cx = 90, x = cx + (capped / 50) * 76;
    var color = s.verdict === "concern" ? "var(--accent)" : (s.verdict === "as-intended" || s.verdict === "bonus") ? "var(--pitch)" : "var(--bar-2)";
    var tagged = s.verdict ? tag(s.verdictText, VERDICT_TAG[s.verdict]) : "";
    if (s.rank) tagged += '<span class="sub">' + ordinal(s.rank) + " highest of " + s.of + "</span>";
    var diff = Math.abs(pct) < 1 ? "level" : (pct > 0 ? "+" : "") + Math.round(pct) + "%";
    return '<li class="row tm-row-viz"><span class="cell"><b>' + esc(s.name) + '</b><span class="sub">' + esc(s.why || "") + "</span></span>" +
      '<span class="tm-lolli"><span class="tm-lolli-nums"><b>' + num(s.team) + '</b><span>lg ' + num(s.league) + " (" + diff + ")</span></span>" +
      '<svg class="vz-svg" viewBox="0 0 180 18" aria-hidden="true">' +
      '<line x1="12" y1="9" x2="168" y2="9" stroke="var(--track)" stroke-width="3" stroke-linecap="round"/>' +
      '<line x1="' + cx + '" y1="2" x2="' + cx + '" y2="16" stroke="var(--ink-2)" stroke-width="1.2"/>' +
      '<line x1="' + cx + '" y1="9" x2="' + x.toFixed(1) + '" y2="9" stroke="' + color + '" stroke-width="3.5" stroke-linecap="round"/>' +
      '<circle cx="' + x.toFixed(1) + '" cy="9" r="4.8" fill="' + color + '"/></svg></span>' +
      '<span class="cell">' + tagged + "</span></li>";
  }

  function goalTimelineSvg(scored, conceded) {
    var order = ["0-15", "16-30", "31-45", "46-60", "61-75", "76-90"];
    var extra = Object.keys(scored || {}).concat(Object.keys(conceded || {})).filter(function (k) { return order.indexOf(k) < 0; });
    var bands = order.concat(extra.filter(function (k, i) { return extra.indexOf(k) === i; })).filter(function (k) {
      return (scored && k in scored) || (conceded && k in conceded);
    });
    if (!bands.length) return "";
    var max = 1;
    bands.forEach(function (k) { max = Math.max(max, (scored && scored[k]) || 0, (conceded && conceded[k]) || 0); });
    var W = 540, H = 176, L = 24, R = 24, mid = 88, half = 58, bw = Math.min(48, ((W - L - R) / bands.length) * 0.56);
    var cols = bands.map(function (k, i) {
      var cx = L + ((i + 0.5) * (W - L - R)) / bands.length;
      var sc = (scored && scored[k]) || 0, co = (conceded && conceded[k]) || 0;
      var sh = (sc / max) * half, ch = (co / max) * half;
      return (sc ? '<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + (mid - sh).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + sh.toFixed(1) + '" rx="3" fill="var(--pitch)"><title>' + esc(k + ": " + sc + " scored") + "</title></rect>" +
          '<text class="vz-lbl-b" x="' + cx.toFixed(1) + '" y="' + (mid - sh - 5).toFixed(1) + '" text-anchor="middle">' + sc + "</text>" : "") +
        (co ? '<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + mid + '" width="' + bw.toFixed(1) + '" height="' + ch.toFixed(1) + '" rx="3" fill="var(--accent)"><title>' + esc(k + ": " + co + " conceded") + "</title></rect>" +
          '<text class="vz-lbl-b" style="fill:var(--accent)" x="' + cx.toFixed(1) + '" y="' + (mid + ch + 13).toFixed(1) + '" text-anchor="middle">' + co + "</text>" : "") +
        '<text class="vz-lbl" x="' + cx.toFixed(1) + '" y="' + (H - 4) + '" text-anchor="middle">' + esc(k) + "</text>";
    }).join("");
    return '<section class="sheet wide"><h2>When goals happen</h2><div class="vz-legend">' +
      '<span><i class="vz-sw is-pitch"></i>Goals scored (up)</span><span><i class="vz-sw is-red"></i>Goals conceded (down)</span></div>' +
      '<svg class="vz-svg" style="max-width:620px" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Goals scored and conceded by 15-minute period">' +
      '<line class="vz-axis" x1="' + L + '" y1="' + mid + '" x2="' + (W - R) + '" y2="' + mid + '"/>' + cols + "</svg></section>";
  }

  var GOAL_SPOT = {
    GK: [50, 12], DL: [16, 30], DC: [50, 28], DR: [84, 30], WBL: [16, 48], WBR: [84, 48],
    DM: [50, 44], ML: [18, 60], MC: [50, 58], MR: [82, 60], AML: [20, 74], AMC: [50, 74], AMR: [80, 74], ST: [50, 88]
  };

  function goalPitchMap(title, positions, kind) {
    var keys = Object.keys(positions || {}).filter(function (k) { return positions[k] > 0; });
    if (!keys.length) return '<div class="gm-card"><h3 class="minor">' + esc(title) + '</h3><p class="sub">None recorded.</p></div>';
    var max = Math.max.apply(null, keys.map(function (k) { return positions[k]; })) || 1;
    var unmapped = [];
    var dots = keys.map(function (k) {
      var clean = k.replace(/\s*\([A-Z]+\)/, "").trim();
      var spot = GOAL_SPOT[k] || GOAL_SPOT[clean];
      if (!spot) { unmapped.push(k + ": " + positions[k]); return ""; }
      var sz = Math.round(24 + (positions[k] / max) * 18);
      return '<span class="gm-dot is-' + kind + '" style="left:' + spot[0] + "%;top:" + (100 - spot[1]) + "%;width:" + sz + "px;height:" + sz + 'px" title="' + esc(k + ": " + positions[k]) + '">' +
        positions[k] + '<span class="gm-lbl">' + esc(k) + "</span></span>";
    }).join("");
    return '<div class="gm-card"><h3 class="minor">' + esc(title) + '</h3><div class="mini-pitch" role="img" aria-label="' + esc(title) + '">' + PITCH_LINES + dots + "</div>" +
      (unmapped.length ? '<p class="sub">Other: ' + esc(unmapped.join(", ")) + "</p>" : "") + "</div>";
  }

  function formTrendSvg(form, compact) {
    var league = (form.season || []).filter(function (m) { return m.league; });
    if (league.length < 2) return "";
    var W = compact ? 520 : 760, H = compact ? 132 : 176, L = 36, R = 16, T = 18, B = 24, pw = W - L - R, ph = H - T - B;
    var tk = form.takeover, splitAt = tk ? tk.before : -1;
    var n = league.length, xAt = function (i) { return L + ((i + 0.5) * pw) / n; };
    var yPpg = function (v) { return T + ph - (v / 3) * ph; };
    var maxGd = Math.max(2, Math.max.apply(null, league.map(function (m) { return Math.abs(m["for"] - m.against); })));
    var baseGd = T + ph * 0.52, scaleGd = (ph * 0.34) / maxGd;
    var grid = [0, 1, 2, 3].map(function (v) {
      var py = yPpg(v);
      return '<line class="vz-grid" x1="' + L + '" y1="' + py.toFixed(1) + '" x2="' + (W - R) + '" y2="' + py.toFixed(1) + '"/>' +
        '<text class="vz-lbl" x="' + (L - 6) + '" y="' + py.toFixed(1) + '" text-anchor="end" dominant-baseline="central">' + v + "</text>";
    }).join("");
    var bars = "", linePts = [];
    for (var i = 0; i < n; i++) {
      var m = league[i], px = xAt(i), gd = m["for"] - m.against;
      var winStart = Math.max(splitAt > 0 && i >= splitAt ? splitAt : 0, i - 4);
      var sum = 0;
      for (var j = winStart; j <= i; j++) sum += league[j].outcome === "W" ? 3 : league[j].outcome === "D" ? 1 : 0;
      var ppg = sum / (i - winStart + 1);
      linePts.push([px, yPpg(ppg), splitAt > 0 && i < splitAt]);
      var col = m.outcome === "W" ? "var(--pitch)" : m.outcome === "L" ? "var(--accent)" : "var(--bar-2)";
      var bw = Math.max(4, Math.min(18, (pw / n) * 0.55));
      var op = splitAt > 0 && i < splitAt ? "0.42" : "0.75";
      var tip = m.date + " \u00b7 " + m.venue + " v " + m.opposition + " \u00b7 " + m["for"] + "-" + m.against + " (" + m.outcome + ") \u00b7 5-game pace " + ppg.toFixed(2) + " PPG";
      var shape = gd === 0
        ? '<rect x="' + (px - bw / 2).toFixed(1) + '" y="' + (baseGd - 2).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="4" rx="1" fill="' + col + '" opacity="' + op + '"/>'
        : '<rect x="' + (px - bw / 2).toFixed(1) + '" y="' + (gd > 0 ? baseGd - gd * scaleGd : baseGd).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + (Math.abs(gd) * scaleGd).toFixed(1) + '" rx="2" fill="' + col + '" opacity="' + op + '"/>';
      bars += '<g class="vz-pt" data-link="m-' + esc(m.date) + '" data-tip="' + esc(tip) + '">' + shape +
        '<circle cx="' + px.toFixed(1) + '" cy="' + yPpg(ppg).toFixed(1) + '" r="3.2" fill="' + (splitAt > 0 && i < splitAt ? "var(--ink-2)" : "var(--ink)") + '"><title>' + esc(tip) + "</title></circle></g>";
    }
    var beforePts = linePts.filter(function (p) { return p[2]; }), yoursPts = linePts.filter(function (p) { return !p[2]; });
    var lines = (beforePts.length > 1 ? '<polyline fill="none" stroke="var(--ink-2)" stroke-width="1.8" stroke-dasharray="4 3" points="' + beforePts.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ") + '"/>' : "") +
      (yoursPts.length > 1 ? '<polyline fill="none" stroke="var(--ink)" stroke-width="2.2" points="' + yoursPts.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ") + '"/>' : "");
    var split = "";
    if (splitAt > 0 && splitAt <= n) {
      var sx = splitAt === n ? W - R - 2 : (xAt(splitAt - 1) + xAt(splitAt)) / 2;
      split = '<line class="vz-ref is-red" x1="' + sx.toFixed(1) + '" y1="' + T + '" x2="' + sx.toFixed(1) + '" y2="' + (T + ph) + '"/>' +
        '<text class="vz-lbl" style="fill:var(--accent)" x="' + Math.min(W - R - 4, sx + 4).toFixed(1) + '" y="' + (T + 10) + '" text-anchor="' + (sx > W - 120 ? "end" : "start") + '">Arrived ' + esc(tk.since) + "</text>";
    }
    return '<div class="vz vz-trend"><div class="vz-legend"><span><i class="vz-sw is-navy"></i>5-game rolling points/game</span><span><i class="vz-sw is-pitch"></i>Win GD</span><span><i class="vz-sw is-red"></i>Loss GD</span></div>' +
      '<p class="vz-tip is-idle" data-vz-tip>Hover any match to see the result and rolling pace.</p>' +
      '<svg class="vz-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Season league form trend">' +
      grid + bars + lines + split +
      '<text class="vz-lbl" x="' + L + '" y="' + (H - 4) + '">Game 1</text><text class="vz-lbl" x="' + (W - R) + '" y="' + (H - 4) + '" text-anchor="end">Game ' + n + "</text></svg></div>";
  }

  function styleRadar(st) {
    var rated = st.traits.filter(function (t) { return t.score !== null && t.score !== undefined; });
    if (rated.length < 3) return "";
    var styles = (st.advice && st.advice.styles) || [];
    var idx = ui.styleOverlay >= 0 && ui.styleOverlay < styles.length ? ui.styleOverlay : 0;
    var picked = styles[idx] || null;
    var axes = rated.map(function (t) { return { label: t.name, link: "tr-" + t.id }; });
    var series = [{ name: st.attributes ? "Can (attributes)" : "Match stats", cls: "vz-poly-own", dot: "var(--ink)", values: rated.map(function (t) { return t.score; }) }];
    if (st.attributes && st.matches) {
      series.push({ name: "In matches", cls: "vz-poly-match", dot: "var(--pitch)", values: rated.map(function (t) { return t.does === null || t.does === undefined ? 0 : t.does; }) });
    }
    if (picked) {
      var needMap = {};
      (picked.needs || []).forEach(function (n) { needMap[n.trait] = n.weight * 10; });
      series.push({ name: picked.name + " demand", cls: "vz-poly-style", dot: "var(--accent)", values: rated.map(function (t) { return needMap[t.id] || 0; }) });
    }
    var pills = styles.length ? '<div class="st-pills" role="group" aria-label="Overlay style on radar">' + styles.map(function (s, i) {
      return '<button type="button" data-style-overlay="' + i + '" data-focus="sov-' + i + '" aria-pressed="' + (i === idx) + '">' + esc(s.name) + " (" + (s.score === null ? "?" : s.score) + ")</button>";
    }).join("") + "</div>" : "";
    var gapNote = "";
    if (picked) {
      var shorts = (picked.needs || []).filter(function (n) { return n.weight * 10 - (n.score || 0) >= 15; }).map(function (n) { return n.name.toLowerCase(); });
      gapNote = '<p class="sub">' + (shorts.length
        ? "Where " + esc(picked.name) + " asks for more than this squad has: " + esc(shorts.join(", ")) + "."
        : esc(picked.name) + " sits comfortably inside what this squad can do.") + "</p>";
    }
    return '<section class="sheet wide vz"><h2>Squad shape' + (picked ? " vs " + esc(picked.name) : "") + '</h2><div class="st-radar-wrap">' +
      radarSvg(axes, series, { size: 420, radius: 136, cls: "vz-radar-lg", maxLbl: 15, aria: "Squad trait profile radar" }) +
      '<div class="cell" style="gap:10px"><div class="vz-legend">' +
      '<span><i class="vz-sw is-navy"></i>' + (st.attributes ? "Squad attributes (can)" : "Squad match output") + "</span>" +
      (st.attributes && st.matches ? '<span><i class="vz-sw is-dash"></i>Matches so far (does)</span>' : "") +
      (picked ? '<span><i class="vz-sw is-dash-red"></i>Style demand (weight \u00d7 10)</span>' : "") + "</div>" +
      '<p class="vz-tip is-idle" data-vz-tip>Hover a trait spoke or row below to compare; pick a style to overlay its demands.</p>' +
      pills + gapNote + "</div></div></section>";
  }

  /* ---------------------------------------------------------------- shared pieces */

  function rail(current) {
    var empty = !data || data.empty;
    var links = [["Home", "#home"], ["Eleven", "#eleven"], ["Slots", empty ? "#home" : "#slot-" + slotsHome()], ["Targets", "#targets"], ["Sell", "#sell"], ["Transfers", "#transfers"], ["Team", "#team"], ["Tactic", "#tactic"], ["Style", "#style"]]
      .map(function (link) {
        return '<a href="' + esc(link[1]) + '"' + (link[0] === current ? ' aria-current="page"' : "") + ">" + link[0] + "</a>";
      }).join("");
    var club = data && data.clubName ? '<span class="brand-club">' + esc(data.clubName) + "</span>" : "";
    var stamp = data && data.lastExport ? "Last export " + data.lastExport : "No export yet";
    return '<nav class="rail" aria-label="Main"><div class="brand"><span class="brand-name">Moneyball</span>' + club + "</div>" +
      '<div class="links">' + links + '</div><p class="stamp-time">' + esc(stamp) + "</p></nav>";
  }

  function moneyStrip() {
    var club = data.club;
    return '<dl class="money"><div><dt>Transfer budget left</dt><dd>' + money(club.transferBudget) + "</dd></div>" +
      "<div><dt>Wage budget left</dt><dd>" + money(club.maxWage, true) + "</dd></div>" +
      "<div><dt>Bank balance</dt><dd>" + money(club.balance) + "</dd></div></dl>";
  }

  function warn() {
    return data.staleNote ? '<p class="warn" role="status"><b>Your tactic changed.</b> ' + esc(data.staleNote) + "</p>" : "";
  }

  function tabs(current) {
    return '<nav class="tabs" aria-label="Slots">' + data.slots.map(function (s) {
      var best = s.best ? s.best.score : null;
      return '<a href="#slot-' + esc(s.slot) + '" class="tab is-' + state(best) + '"' + (s.slot === current ? ' aria-current="page"' : "") + ">" +
        '<span class="tab-code">' + esc(s.slot) + '</span><span class="tab-num">' + (best === null ? "none" : rnd(best)) + "</span></a>";
    }).join("") + "</nav>";
  }

  function frame(current, main, cls) {
    return rail(current) + '<main class="main ' + cls + '">' + main + "</main>";
  }

  /* ---------------------------------------------------------------- home */

  function marker(slot) {
    var spot = SPOT[slot.slot] || [50, 50];
    var mine = bestIn(slot.slot);
    var kind = state(mine.score);
    var figure = mine.score === null ? "" : String(rnd(mine.score));
    // Unscored for want of minutes is not the problem an empty slot is: only the empty one gets the ring.
    var nobody = !mine.p && !slot.unscored.length;
    var unfit = kind === "weak" && !!mine.p;   // scored, and still not suited: nobody is put forward
    var name = unfit ? "No one suitable" : mine.p ? mine.p.name : nobody ? "Nobody plays here" : "Not scored yet";
    var r = slot[ui.phase];
    var label = slot.position + ", " + (r.role || r.abbreviation) + ": " + (unfit ? "no one suitable, best option " + mine.p.name : name) + (figure ? ", fit " + figure : "");
    return '<a class="mk is-' + kind + '" href="#slot-' + esc(slot.slot) + '" data-link="slot-' + esc(slot.slot) + '" style="left:' + spot[0] + "%;top:" + (100 - spot[1]) + '%" aria-label="' + esc(label) + '">' +
      (kind === "weak" || nobody ? RING : "") + '<span class="mk-badge">' + (unfit ? "!" : figure || "?") + "</span>" +
      '<span class="mk-name">' + esc(name) + '</span><span class="mk-role">' + esc(r.abbreviation) + "</span></a>";
  }

  function minutesControl() {
    return '<p class="caution">Fit scores start from attributes. Match statistics join in once a player has ' + data.minMinutes + " minutes, and count for more as his minutes build.</p>";
  }

  function home() {
    var gapRows = data.gaps.slice(0, 4).map(function (row, i) {
      var slot = SLOTS[row.slot];
      var unscored = !row.mine && slot.unscored.length > 0;
      var mine = row.mine ? '<b>' + esc(P[row.mine.id].name) + '</b><span class="num">' + rnd(row.mine.score) + "</span>"
        : unscored ? "<b>Not scored yet</b>" : "<b>Nobody plays here</b>";
      var fix = '<span class="sub">No scored target in range</span>';
      if (row.target) {
        var t = P[row.target.id];
        fix = '<span class="pick' + (i === 0 ? " is-top" : "") + '"><b>' + esc(t.name) + '</b><span class="num">' + rnd(row.target.score) + "</span></span>" +
          '<span class="sub">' + esc(t.club) + ", " + esc(t.valueText) + (band(t.fits[row.slot]) ? ". Scouted in part: " + band(t.fits[row.slot]) : "") + "</span>";
      }
      var gain = row.gain === null ? '<span class="gain is-words">No cover</span>' : '<span class="gain">+' + rnd(row.gain) + "</span>";
      return '<li class="row row-gap" data-href="#slot-' + esc(row.slot) + '" data-link="slot-' + esc(row.slot) + '"><a class="slot" href="#slot-' + esc(row.slot) + '">' + esc(row.slot) + "</a>" +
        '<span class="cell"><span class="sub">' + esc(role(slot)) + '</span><span class="who">' + mine + "</span>" + teamNeed(row.teamNeeds) + "</span>" +
        '<span class="cell">' + fix + "</span>" + gain + "</li>";
    }).join("");
    var gapsSheet = gapRows ? '<div class="heads heads-gap"><span>Slot</span><span>Your best</span><span>Best target in range</span><span>Gain</span></div><ol class="rows">' + gapRows + "</ol>"
      : '<p class="lede">No target in range beats your best eleven.</p>';

    var sellRows = data.sell.filter(function (c) { return c.case !== null; }).slice(0, 4).map(function (c) {
      var p = P[c.id];
      return '<li class="row row-sell"' + (p.elevenSlot ? ' data-link="slot-' + esc(p.elevenSlot) + '"' : "") + '><span class="cell">' + nameLink(p) + '<span class="sub">' + esc(p.valueText) + ", " + esc(p.wageText) + "</span></span>" +
        '<span class="meter">' + bar(c.case) + '<span class="num">' + c.case + "</span></span>" +
        '<span class="why">' + esc(c.reasons[0] || "") + "</span></li>";
    }).join("");

    var contractRows = data.contracts.rows.slice(0, 4).map(function (row) {
      var p = P[row.id];
      return '<li class="row row-contract" data-link="slot-' + esc(row.slot) + '"><span class="cell">' + nameLink(p) + '<span class="sub">' + esc(row.slot) + ", fit " + rnd(row.fit) + "</span></span>" +
        '<span class="cell fig"><span>' + esc(p.endsText) + '</span><span class="sub">' + esc(p.wageText) + "</span></span></li>";
    }).join("");

    var seg = [["inPossession", "With the ball"], ["outOfPossession", "Without the ball"]].map(function (b) {
      return '<button type="button" data-phase="' + b[0] + '" data-focus="phase-' + b[0] + '" aria-pressed="' + (ui.phase === b[0]) + '">' + b[1] + "</button>";
    }).join("");

    var focusRows = (data.focuses || []).map(function (f) {
      return '<li class="row fo-row" data-link="slot-' + esc(f.Slot) + '"><a href="#slot-' + esc(f.Slot) + '" class="slot">' + esc(f.Slot) + "</a>" +
        '<span class="cell"><b>' + esc(f.InPossession || "Any role") + '</b><span class="sub">' + esc(f.OutOfPossession || "Any role") + " without the ball" + (f.OutOfPossessionSlot && f.OutOfPossessionSlot !== f.Slot ? ", from " + esc(f.OutOfPossessionSlot) : "") + "</span></span>" +
        '<span class="cell sub">' + esc(f.Stats.map(function (x) { return x.Stat; }).join(", ") || "No stats the game offers") +
        focusNeeds(f.TeamNeeds) + "</span>" +
        '<span class="cell sub">' + (f.MaxValue ? "Up to " + money(f.MaxValue) : "Any value") + "</span></li>";
    }).join("");
    var teamSheet = "";
    if (data.team) {
      var worries = (data.team.concerns || []).slice(0, 3).map(function (c) {
        return '<li class="row tm-row"><span class="cell"><b>' + esc(c.name) + '</b><span class="sub">' + esc(c.why) + "</span></span>" +
          '<span class="num">' + num(c.team) + '</span><span class="num tm-league">' + num(c.league) + '</span><span class="cell">' + tag("A concern", "a-no") + "</span></li>";
      }).join("");
      teamSheet = '<section class="sheet wide"><h2>Team picture</h2><p class="lede">' + esc(data.team.summary) + "</p>" +
        (data.team.inherited ? '<p class="sub">' + esc(data.team.inheritedNote) + "</p>"
          : worries ? '<div class="heads tm-row"><span>Below the league where your tactic needs it not to be</span><span>You</span><span>League</span><span></span></div><ol class="rows">' + worries + "</ol>"
          : (data.team.judged ? '<p class="sub">Nothing is off in a way your tactic does not expect.</p>' : "")) +
        '<p class="more"><a href="#team">The whole team picture</a></p></section>';
    }
    var focusSheet = '<section class="sheet wide"><h2>Scouting focuses</h2>' + (focusRows
      ? '<p class="lede">One for each weak slot, from players with 450 minutes or more. Press <kbd>F9</kbd> in the game to create them; nothing is created until you do.</p>' +
        '<div class="heads fo-row"><span>Slot</span><span>Role</span><span>Stats to look for</span><span>Value</span></div><ol class="rows">' + focusRows + "</ol>"
      : '<p class="lede">No slot is weak at 450 minutes or more, so no focus is suggested.</p>') + "</section>";
    return frame("Home",
      '<header class="top"><div class="title"><h1>' + esc(data.tactic.name.split(" - ")[0]) + "</h1>" + minutesControl() + "</div>" + moneyStrip() + "</header>" + warn() +
      '<div class="body"><section class="board" aria-label="Best eleven"><div class="board-head"><h2>Best eleven</h2>' +
      '<div class="seg" role="group" aria-label="Roles shown">' + seg + "</div></div>" +
      '<div class="pitch">' + PITCH_LINES + data.slots.map(marker).join("") + "</div>" +
      '<ul class="legend"><li><span class="key is-strong"></span>Strong, 65 and over</li><li><span class="key is-fine"></span>Fine, 50 to 64</li>' +
      '<li><span class="key is-weak"></span>Weak, under 50</li><li><span class="key is-none"></span>Not scored</li></ul></section>' +
      '<div class="sheets"><section class="sheet wide"><h2>Biggest gaps</h2>' + gapsSheet + "</section>" +
      elevenSheet() + reviewSheet(false) + focusSheet + teamSheet +
      '<section class="sheet"><h2>Cases to sell</h2><div class="heads heads-sell"><span>Player</span><span>Case</span></div><ol class="rows">' + sellRows + "</ol></section>" +
      '<section class="sheet"><h2>Contracts ending first</h2><div class="heads heads-contract"><span>' + esc(data.contracts.note) + "</span><span>Ends</span></div>" +
      '<ol class="rows">' + contractRows + "</ol></section></div></div>", "home");
  }

  function empty() {
    if (data && data.drafting) {
      return frame("Home",
        '<header class="top"><div class="title"><h1>' + esc(data.drafting.title) + "</h1></div></header>" +
        '<div class="body"><section class="board" aria-label="Best eleven"><div class="pitch">' + PITCH_LINES + "</div></section>" +
        '<div class="sheets"><section class="sheet wide steps" role="status"><h2>Slot profiles</h2><p class="lede">' + esc(data.drafting.text) + "</p></section></div></div>", "home");
    }
    var profilesOnly = data && data.missing && data.missing.length === 1 && data.missing[0] === "profiles";
    var lede = profilesOnly
      ? "The game's data is here, but the slot profiles are missing and redrafting is switched off. Start the page without --no-redraft and it drafts them itself."
      : "With Football Manager in front, press each key once. It moves through the screens by itself. This page fills in when it finishes.";
    return frame("Home",
      '<header class="top"><div class="title"><h1>Nothing collected yet</h1></div></header>' +
      '<div class="body"><section class="board" aria-label="Best eleven"><div class="pitch">' + PITCH_LINES + "</div></section>" +
      '<div class="sheets"><section class="sheet wide steps"><h2>Collect from the game</h2><p class="lede">' + esc(lede) + "</p>" +
      '<ol class="rows"><li class="row row-step"><kbd>F11</kbd><span class="cell"><b>Your tactic</b><span class="sub">Formation, both roles for every slot and the team instructions. Press it again only when you change the tactic.</span></span></li>' +
      '<li class="row row-step"><kbd>F10</kbd><span class="cell"><b>Your squad, the player database and finances</b><span class="sub">About 25 seconds. Press it after each match.</span></span></li>' +
      "</ol>" + (data && data.style && data.style.attributes ? '<p class="more"><a href="#style">Your squad has been read: see which style of play suits it</a></p>' : "") +
      "</section></div></div>", "home");
  }

  /* ---------------------------------------------------------------- slot */

  function slotPage(code) {
    var slot = SLOTS[code];
    ui.lastSlot = code;
    var mine = bestIn(code), best = mine.score;

    function roleBlock(title, r) {
      return '<div class="role"><span class="sub">' + title + "</span><b>" + esc(r.role || r.abbreviation) + "</b>" +
        (r.traits && r.traits.length ? '<span class="traits">' + esc(r.traits.join(", ")) + "</span>" : "") + "</div>";
    }
    var weights = slot.weights.map(function (w) {
      return '<li><span class="w-name">' + esc(w.label) + (w.low ? '<span class="low">lower is better</span>' : "") + "</span>" +
        bar(w.weight * 10) + '<span class="num">' + w.weight + "</span></li>";
    }).join("");

    var wanted = (slot.attributes || []).map(function (a) {
      return '<li><span class="w-name">' + esc(a.label) + "</span>" + bar(a.weight * 50) + '<span class="sub">' + (a.weight > 1 ? "both roles" : "one role") + "</span></li>";
    }).join("");
    if (wanted) wanted = '<h3>Attributes the roles ask for</h3><ol class="weights wanted">' + wanted + "</ol>";

    var hidden = 0, rank = 0, shown = [];
    slot.ranked.forEach(function (r) {
      var p = P[r.id];
      if (p.source === "target" && p.afford === "no" && ui.hideOut) { hidden++; return; }
      shown.push(r);
    });
    var pickedId = ui.picked[code];
    if (!shown.some(function (r) { return r.id === pickedId && P[r.id].source === "target"; })) {
      var first = shown.filter(function (r) { return P[r.id].source === "target"; })[0];
      pickedId = first ? first.id : null;
    }
    var rows = shown.map(function (r) {
      var p = P[r.id], squad = p.source === "squad", picked = r.id === pickedId;
      rank++;
      var delta = squad || best === null ? "" : signed(r.score - best);
      return '<li class="d-row' + (squad ? " is-squad" : "") + (picked ? " is-top" : "") + '"' + (picked ? ' aria-current="true"' : "") +
        (squad ? "" : ' data-pick="' + esc(r.id) + '" data-focus="pick-' + esc(r.id) + '" tabindex="0" aria-label="Compare ' + esc(p.name) + ' with your best"') + ">" +
        '<span class="d-rank num">' + rank + "</span>" +
        '<span class="d-who">' + nameLink(p) + tags(p) + "</span>" +
        '<span class="d-bar">' + bar(r.score, "", best) + '<span class="num">' + rnd(r.score) + "</span></span>" +
        '<span class="d-delta num' + (delta.charAt(0) === "+" ? " up" : "") + '">' + delta + "</span>" +
        '<span class="d-meta">' + age(p) + ", " + esc(p.club) + ", " + rnd(p.minutes) + " min" + (band(p.fits[code]) ? ", " + band(p.fits[code]) : "") + "</span>" +
        '<span class="d-cost">' + esc(p.valueText) + ", " + esc(p.wageText) + "</span></li>";
    }).join("") + slot.unscored.map(function (id) {
      var p = P[id];
      return '<li class="d-row is-squad is-unscored"><span class="d-rank num"></span>' +
        '<span class="d-who">' + nameLink(p) + tag("Squad") + "</span>" +
        '<span class="d-bar"><span class="unscored">Not scored, ' + rnd(p.minutes) + " of " + data.minMinutes + " minutes</span></span>" +
        '<span class="d-delta"></span><span class="d-meta">' + age(p) + ", " + esc(p.club) + "</span>" +
        '<span class="d-cost">' + esc(p.valueText) + ", " + esc(p.wageText) + "</span></li>";
    }).join("");

    var lede = "Fit from 0 to 100 against the " + slot.scored + " " + plural(slot.scored, "player", "players") + " who can play here.";
    if (slot.scored < 5) lede += " With so few, the score says little.";
    if (best !== null) lede += " The line marks your best, " + rnd(best) + ".";
    var count = hidden ? ' <span class="sub">' + hidden + " hidden</span>" : "";

    function head(p, score, kind) {
      if (!p) {
        var why = slot.eligible.some(function (id) { return P[id] && P[id].source === "squad"; })
          ? "No squad player has enough minutes here" : "No squad player has " + slot.position + " as a position";
        return '<div><span class="tag">Squad</span><b>Nobody plays here</b><span class="sub">' + esc(why) + "</span></div>";
      }
      return '<div><span class="tag">' + kind + "</span>" + nameLink(p) + '<span class="sub">' + age(p) + ", " + esc(p.club) + "</span>" +
        '<span class="c-fit num">' + rnd(score) + "</span></div>";
    }

    var compare = "";
    if (pickedId) {
      var picked = P[pickedId], yours = mine.p;
      var theirs = {}, ours = {};
      picked.fits[code].stats.forEach(function (s) { theirs[s.label] = s; });
      if (yours && yours.fits[code]) yours.fits[code].stats.forEach(function (s) { ours[s.label] = s; });
      var onStats = picked.fits[code].stats.length > 0;
      if (!onStats) {
        picked.fits[code].attributes.forEach(function (s) { theirs[s.label] = s; });
        if (yours && yours.fits[code]) yours.fits[code].attributes.forEach(function (s) { ours[s.label] = s; });
      }
      var compareAxes = (onStats ? slot.weights.slice(0, 7) : slot.attributes || []).filter(function (w) { return !!theirs[w.label]; });
      var compareSeries = [{ name: picked.name, cls: "vz-poly-other", dot: "var(--bar-2)", values: compareAxes.map(function (w) { return theirs[w.label].percentile; }) }];
      if (yours && yours.fits[code]) {
        compareSeries.unshift({ name: yours.name, cls: "vz-poly-own", dot: "var(--ink)", values: compareAxes.map(function (w) { return ours[w.label] ? ours[w.label].percentile : 0; }) });
      }
      var compareRadar = compareAxes.length >= 3
        ? '<div class="vz">' + radarSvg(compareAxes.map(function (w) { return { label: w.label, link: "cmp-" + w.label }; }), compareSeries, { size: 300, radius: 96, maxLbl: 13, aria: "Head-to-head radar" }) +
          '<div class="vz-legend"><span><i class="vz-sw is-slate"></i>' + esc(picked.name) + "</span>" + (yours ? '<span><i class="vz-sw is-navy"></i>' + esc(yours.name) + "</span>" : "") + "</div>" +
          '<p class="vz-tip is-idle" data-vz-tip>Hover a spoke or stat to compare.</p></div>'
        : "";
      var pairs = compareAxes.map(function (w) {
        var a = theirs[w.label], b = ours[w.label];
        return '<li data-link="cmp-' + esc(w.label) + '"><span class="c-name">' + esc(w.label) + "</span>" +
          '<span class="c-pair">' + bar(a.percentile, "is-target") + '<span class="num">' + a.percentile + "</span></span>" +
          (b ? '<span class="c-pair">' + bar(b.percentile) + '<span class="num">' + b.percentile + "</span></span>" : '<span class="c-pair"></span>') + "</li>";
      }).join("");
      var pair = function (label, key) {
        return "<div><dt>" + label + "</dt><dd>" + esc(picked[key]) + "</dd><dd>" + (yours ? esc(yours[key]) : "") + "</dd></div>";
      };
      compare = '<section class="sheet compare" aria-live="polite"><h2>Compare</h2><div class="c-head">' + head(picked, picked.fits[code].score, "Target") + head(yours, best, "Squad") + "</div>" +
        compareRadar +
        '<p class="sub c-note">' + (onStats ? "Percentile for each stat, most important first." : "Percentile for each attribute the roles ask for." + (band(picked.fits[code]) ? " The scouts have only ranges for him: his fit " + band(picked.fits[code]) + "." : "")) + '</p><ol class="c-rows">' + pairs + "</ol>" +
        '<dl class="c-cost">' + pair("Value", "valueText") + pair("Wage", "wageText") + pair("Contract ends", "endsText") + "</dl>" +
        '<p class="verdict a-' + picked.afford + '">' + (VERDICT[picked.afford] || "Budget unknown.") + "</p></section>";
    }

    return frame("Slots",
      '<header class="top"><div class="title"><h1>' + esc(role(slot)) + '</h1><p class="summary">' + esc(slot.summary) + "</p></div>" + moneyStrip() + "</header>" + warn() +
      tabs(code) + '<div class="panes"><section class="sheet needs"><h2>What the slot needs</h2>' +
      '<div class="roles">' + roleBlock("With the ball", slot.inPossession) + roleBlock("Without the ball", slot.outOfPossession) + "</div>" +
      wanted + "<h3>Stats that count, by weight</h3><ol class=\"weights\">" + weights + "</ol></section>" +
      '<section class="sheet depth"><div class="depth-head"><h2>Depth chart</h2>' +
      '<label class="check"><input type="checkbox" data-toggle="hideOut" data-focus="hideOut"' + (ui.hideOut ? " checked" : "") + "> Hide out of reach" + count + "</label></div>" +
      '<p class="lede">' + esc(lede) + '</p><ol class="d-rows">' + rows + "</ol></section>" + compare + "</div>", "slotpage");
  }

  /* ---------------------------------------------------------------- targets */

  function targetsPage() {
    var rows = [], hiddenOut = 0, lesser = 0, inRange = 0;
    data.targets.forEach(function (p) {
      var code, fit, gain;
      if (ui.chip === "all") {
        if (!p.bestSlot) return;
        code = p.bestSlot; fit = p.bestScore; gain = p.bestGain;
      } else {
        if (!p.fits[ui.chip]) return;
        code = ui.chip; fit = p.fits[ui.chip].score; gain = p.fits[ui.chip].gain;
      }
      var upgrade = gain === null || rnd(gain) > 0;
      if (p.afford !== "no" && upgrade) inRange++;
      if (p.afford === "no") { hiddenOut++; if (ui.hideOutTargets) return; }
      if (!upgrade) { lesser++; if (ui.onlyUp) return; }
      rows.push({ p: p, code: code, fit: fit, gain: gain });
    });
    var key = function (r) { return r.gain === null ? 999 : r.gain; };
    // Biggest gain first (a slot with no cover before all); ties keep the higher fit first.
    rows.sort(function (a, b) { return (ui.gainDir < 0 ? key(b) - key(a) : key(a) - key(b)) || b.fit - a.fit; });
    var body = rows.map(function (r) {
      var p = r.p, best = bestIn(r.code).score;
      var gainText = r.gain === null ? '<span class="t-gain is-words">No cover</span>'
        : '<span class="t-gain num' + (r.gain > 0.5 ? " up" : "") + '">' + signed(r.gain) + "</span>";
      return '<li class="t-row" data-link="p-' + esc(p.id) + '"><span class="t-who">' + nameLink(p) + '<span class="sub">' + age(p) + ", " + esc(p.club) + (band(p.fits[r.code]) ? ". Scouted in part: " + band(p.fits[r.code]) : "") + "</span></span>" +
        '<span class="t-slot slot">' + esc(r.code) + "</span>" +
        '<span class="t-bar">' + bar(r.fit, "is-target", best) + '<span class="num">' + rnd(r.fit) + "</span></span>" + gainText +
        '<span class="t-min" data-label="Minutes">' + rnd(p.minutes) + '</span><span class="t-rating" data-label="Rating">' + (p.rating ? p.rating.toFixed(2) : "") + "</span>" +
        '<span class="t-value" data-label="Value">' + esc(p.valueText) + '</span><span class="t-wage" data-label="Wage">' + esc(p.wageText) + "</span>" +
        '<span class="t-ends" data-label="Ends">' + esc(p.endsText) + '</span><span class="t-budget">' + budgetTag(p) + "</span></li>";
    }).join("");

    var chips = [["all", "All slots"]].concat(data.slots.map(function (s) { return [s.slot, s.slot]; })).map(function (c) {
      return '<button type="button" data-chip="' + esc(c[0]) + '" data-focus="chip-' + esc(c[0]) + '" aria-pressed="' + (ui.chip === c[0]) + '">' + esc(c[1]) + "</button>";
    }).join("");
    var summary = inRange + " " + plural(inRange, "player", "players") + " in range would improve your best eleven" +
      (ui.chip === "all" ? ". Each is shown in the slot he fits best." : " at " + ui.chip + ".");
    var hiddenText = function (on, n) { return on && n ? ' <span class="sub">' + n + " hidden</span>" : ""; };
    var direction = ui.gainDir < 0 ? "highest" : "lowest";

    return frame("Targets",
      '<header class="top"><div class="title"><h1>Targets</h1><p class="summary">' + esc(summary) + "</p></div>" + moneyStrip() + "</header>" + warn() +
      '<div class="filters"><div class="chips" role="group" aria-label="Slot">' + chips + "</div>" +
      '<div class="checks"><label class="check"><input type="checkbox" data-toggle="onlyUp" data-focus="onlyUp"' + (ui.onlyUp ? " checked" : "") + "> Only upgrades" + hiddenText(ui.onlyUp, lesser) + "</label>" +
      '<label class="check"><input type="checkbox" data-toggle="hideOutTargets" data-focus="hideOutTargets"' + (ui.hideOutTargets ? " checked" : "") + "> Hide out of reach" + hiddenText(ui.hideOutTargets, hiddenOut) + "</label></div></div>" +
      targetsScatter(rows, ui.chip) +
      '<section class="sheet"><div class="t-heads heads"><span>Player</span><span>Slot</span><span>Fit, with your best marked</span>' +
      '<button type="button" class="sort" data-sort="gain" data-focus="sort" aria-label="Gain, sorted ' + direction + ' first">Gain <span class="arrow' + (ui.gainDir > 0 ? " is-up" : "") + '" aria-hidden="true"></span></button>' +
      "<span>Minutes</span><span>Rating</span><span>Value</span><span>Wage a week</span><span>Contract ends</span><span>Budget</span></div>" +
      '<ol class="t-rows">' + body + "</ol></section>", "targets");
  }

  /* ---------------------------------------------------------------- sell */

  function contract(p) {
    return p.endsText === "No contract" ? "No wage or contract listed" : p.wageText + ", ends " + p.endsText;
  }

  function whatIf(ticked) {
    var club = data.club;
    if (!ticked.length) return '<p class="lede">Tick players to see what selling them would free up.</p>';
    var wages = 0, low = 0, high = 0;
    ticked.forEach(function (p) { wages += p.wageHigh || 0; low += p.valueLow || 0; high += p.valueHigh || 0; });
    var transfer = club.transferBudget === null ? null : club.transferBudget + low;
    var wageRoom = club.maxWage === null ? null : club.maxWage + wages;

    var opened = data.targets.filter(function (p) { return p.bestSlot; }).map(function (p) {
      var after = worse(mark(p.valueLow, p.valueHigh, transfer), mark(p.wageLow, p.wageHigh, wageRoom));
      return { p: p, before: p.afford, after: after };
    }).filter(function (r) { return r.before && r.after && ORDER[r.after] < ORDER[r.before]; });
    opened.sort(function (a, b) { return b.p.bestScore - a.p.bestScore; });
    var openRows = opened.slice(0, 5).map(function (r) {
      return '<li class="row row-open"><span class="cell">' + nameLink(r.p) + '<span class="sub">' + esc(r.p.bestSlot) + ", fit " + rnd(r.p.bestScore) + ". " + esc(r.p.valueText) + "</span></span>" +
        '<span class="cell fig">' + tag(AFFORD[r.after], "a-" + r.after) + '<span class="sub">was ' + AFFORD[r.before].toLowerCase() + "</span></span></li>";
    }).join("");
    var more = opened.length > 5 ? '<p class="sub">and ' + (opened.length - 5) + " more</p>" : "";
    var none = opened.length ? "" : '<p class="sub">None yet.</p>';

    var holes = ticked.filter(function (p) { return p.elevenSlot; }).map(function (p) {
      var code = p.elevenSlot;
      var cover = SLOTS[code].cover.filter(function (id) { return !ui.ticked[id]; })[0];
      return '<p class="hole">' + esc(p.name) + " is the " + esc(code) + " in your best eleven. " +
        (cover ? esc(P[cover].name) + " is next there." : "Nobody else is scored there.") + "</p>";
    }).join("");

    return '<p class="lede">Selling ' + ticked.length + " " + plural(ticked.length, "player", "players") + " frees " + money(wages, true) +
      " and " + money(low) + " to " + money(high) + " in fees. Only the low end is counted.</p>" +
      '<dl class="money whatif"><div><dt>Transfer budget</dt><dd>' + money(transfer) + '</dd><span class="sub">now ' + money(club.transferBudget) + "</span></div>" +
      "<div><dt>Wage budget</dt><dd>" + money(wageRoom, true) + '</dd><span class="sub">now ' + money(club.maxWage, true) + "</span></div></dl>" +
      holes + "<h3>Targets this brings closer</h3>" + (openRows ? '<ol class="rows">' + openRows + "</ol>" : none) + more;
  }

  function sellPage() {
    var cases = data.sell.filter(function (c) { return c.case !== null; });
    var unjudged = data.sell.filter(function (c) { return c.case === null; }).map(function (c) { return P[c.id]; });
    var ticked = cases.filter(function (c) { return ui.ticked[c.id]; }).map(function (c) { return P[c.id]; });
    var rows = cases.map(function (c) {
      var p = P[c.id], on = !!ui.ticked[c.id];
      var where = p.elevenSlot ? p.elevenSlot + " in your best eleven, fit " + rnd(SLOTS[p.elevenSlot].best.score)
        : p.bestSlot ? "Best at " + p.bestSlot + ", fit " + rnd(p.bestScore) : "No slot for his position";
      return '<li class="s-row' + (on ? " is-top" : "") + '" data-link="p-' + esc(p.id) + '"><label class="s-tick"><input type="checkbox" data-tick="' + esc(p.id) + '" data-focus="tick-' + esc(p.id) + '"' + (on ? " checked" : "") +
        ' aria-label="What if you sold ' + esc(p.name) + '"></label>' +
        '<span class="s-who">' + nameLink(p) + '<span class="sub">' + age(p) + ", " + esc(p.position) + ". " + esc(where) + "</span></span>" +
        '<span class="meter">' + bar(c.case) + '<span class="num">' + c.case + "</span></span>" +
        '<span class="s-why">' + esc(c.reasons.join(". ")) + "</span>" +
        '<span class="s-money"><span>' + esc(p.valueText) + '</span><span class="sub">' + esc(contract(p)) + "</span></span></li>";
    }).join("");
    var waiting = unjudged.map(function (p) {
      return '<li><a href="#player-' + esc(p.id) + '">' + esc(p.name) + '</a><span class="sub">' + rnd(p.minutes) + " min</span></li>";
    }).join("");

    var inheritedNote = data.takeover && !data.takeover.teamReady
      ? '<p class="caution">Match statistics and average ratings still reflect the previous manager\'s system (' + data.takeover.before + " league games before " + esc(data.takeover.since) + "). Open a player to compare his attributes with his match output.</p>"
      : "";
    return frame("Sell",
      '<header class="top"><div class="title"><h1>Cases to sell</h1><p class="summary">A high case means he is worth a lot to someone else and either fits poorly or is playing badly.</p></div>' + moneyStrip() + "</header>" + warn() + inheritedNote +
      sellScatter(cases) +
      '<div class="s-panes"><section class="sheet"><div class="s-heads heads"><span></span><span>Player</span><span>Case</span><span>Why</span><span>Value and wage</span></div>' +
      '<ol class="s-rows">' + rows + "</ol>" +
      (waiting ? '<h2 class="apart minor">Too few minutes to judge</h2><ul class="waiting">' + waiting + "</ul>" : "") + "</section>" +
      '<aside class="s-side"><section class="sheet" aria-live="polite"><h2>If you sold the ticked players</h2>' + whatIf(ticked) + "</section></aside></div>", "sell");
  }

  /* ---------------------------------------------------------------- player */

  function number(v) { return v === null || v === undefined ? "" : trim(v.toFixed(2)); }

  function playerPage(id) {
    var p = P[id];
    var codes = Object.keys(p.fits);
    var code = ui.playerSlot[id] && p.fits[ui.playerSlot[id]] ? ui.playerSlot[id] : p.bestSlot;
    var isTarget = p.source === "target";
    var series = isTarget ? "is-target" : "";   // navy is your squad, slate is a target

    var fits = codes.slice().sort(function (a, b) { return p.fits[b].score - p.fits[a].score; }).map(function (c) {
      var fit = p.fits[c], mine = bestIn(c);
      var versus = !mine.p ? "Nobody plays here" : mine.p.id === p.id ? "In your best eleven"
        : signed(fit.score - mine.score) + " on " + mine.p.name + ", " + rnd(mine.score);
      return '<li class="f-row' + (c === code ? " is-top" : "") + '"><a href="#slot-' + esc(c) + '" class="slot">' + esc(c) + "</a>" +
        '<span class="d-bar">' + bar(fit.score, series, mine.score) + '<span class="num">' + rnd(fit.score) + "</span></span>" +
        '<span class="sub f-vs">' + esc(role(SLOTS[c])) + ". " + esc(versus) + "</span></li>";
    }).join("");
    if (!codes.length) {
      fits = '<p class="lede">' + (p.eligible.length ? "Not scored, " + rnd(p.minutes) + " of " + data.minMinutes + " minutes."
        : "No slot in this tactic uses his position.") + "</p>";
    }

    var statsSheet = "";
    if (code) {
      var slot = SLOTS[code], yours = bestIn(code);
      var ours = {};
      if (yours.p && yours.p.id !== p.id && yours.p.fits[code]) yours.p.fits[code].stats.forEach(function (s) { ours[s.label] = s; });
      var sortedStats = p.fits[code].stats.slice().sort(function (a, b) { return b.weight - a.weight; });
      var stats = sortedStats.map(function (s) {
        var b = ours[s.label];
        return '<li class="p-row" data-link="pst-' + esc(s.label) + '"><span class="p-name">' + esc(s.label) + (s.low ? '<span class="low">lower is better</span>' : "") + "</span>" +
          '<span class="p-val num">' + number(s.value) + "</span>" +
          '<span class="d-bar">' + bar(s.percentile, series, b ? b.percentile : null) + '<span class="num">' + s.percentile + "</span></span>" +
          '<span class="p-yours num">' + (b ? number(b.value) : "") + '</span><span class="p-weight num">' + s.weight + "</span></li>";
      }).join("");
      if (yours.p && yours.p.id !== p.id && yours.p.fits[code]) yours.p.fits[code].attributes.forEach(function (s) { ours[s.label] = s; });
      var fit = p.fits[code], sortedAttrs = fit.attributes.slice().sort(function (a, b) { return b.percentile - a.percentile; });
      var abilities = sortedAttrs.map(function (a) {
        var b = ours[a.label];
        return '<li class="p-row" data-link="pat-' + esc(a.label) + '"><span class="p-name">' + esc(a.label) + "</span>" +
          '<span class="p-val num">' + span(a) + "</span>" +
          '<span class="d-bar">' + bar(a.percentile, series, b ? b.percentile : null) + '<span class="num">' + a.percentile + "</span></span>" +
          '<span class="p-yours num">' + (b ? span(b) : "") + '</span><span class="p-weight num"></span></li>';
      }).join("");
      var basis = fit.basis === "attributes" ? "His fit of " + rnd(fit.score) + " rests on attributes alone: he has not played enough for match statistics." + (band(fit) ? " The scouts have only ranges for some, so it " + band(fit) + "." : "")
        : fit.basis === "both" ? "His fit of " + rnd(fit.score) + " blends " + rnd(fit.can) + " from attributes with " + rnd(fit.does) + " from match statistics, which count for more as his minutes build."
        : "His fit of " + rnd(fit.score) + " rests on match statistics alone.";
      var seg = codes.map(function (c) {
        return '<button type="button" data-player-slot="' + esc(c) + '" data-focus="pslot-' + esc(c) + '" aria-pressed="' + (c === code) + '">' + esc(c) + "</button>";
      }).join("");
      var line = !yours.p ? " Nobody in your squad plays there." : yours.p.id === p.id ? " He is your best there."
        : " The line marks " + yours.p.name + ", your best there.";
      var radarSource = sortedStats.length >= 3 ? sortedStats.slice(0, 8) : sortedAttrs.slice(0, 8);
      var radarPrefix = sortedStats.length >= 3 ? "pst-" : "pat-";
      var pRadar = "";
      if (radarSource.length >= 3) {
        var rSeries = [{ name: p.name, cls: isTarget ? "vz-poly-other" : "vz-poly-own", dot: isTarget ? "var(--bar-2)" : "var(--ink)",
          values: radarSource.map(function (x) { return x.percentile; }) }];
        if (yours.p && yours.p.id !== p.id && yours.p.fits[code]) {
          rSeries.unshift({ name: yours.p.name, cls: "vz-poly-own", dot: "var(--ink)",
            values: radarSource.map(function (x) { return ours[x.label] ? ours[x.label].percentile : 0; }) });
        }
        pRadar = '<div class="vz">' + radarSvg(radarSource.map(function (x) { return { label: x.label, link: radarPrefix + x.label }; }), rSeries, { size: 320, radius: 102, maxLbl: 15, aria: p.name + " radar for " + code }) +
          '<div class="vz-legend"><span><i class="vz-sw ' + (isTarget ? "is-slate" : "is-navy") + '"></i>' + esc(p.name) + "</span>" +
          (yours.p && yours.p.id !== p.id ? '<span><i class="vz-sw is-navy"></i>' + esc(yours.p.name) + " (your best)</span>" : "") + "</div>" +
          '<p class="vz-tip is-idle" data-vz-tip>Hover a spoke or stat row to compare.</p></div>';
      }
      statsSheet = '<section class="sheet"><div class="depth-head"><h2>What is behind his fit</h2><div class="seg" role="group" aria-label="Slot">' + seg + "</div></div>" +
        '<p class="lede">' + esc(basis) + "</p>" + pRadar +
        (abilities ? '<div class="p-heads heads"><span>Attribute the roles ask for</span><span>His</span><span>Percentile</span><span>Yours</span><span></span></div><ol class="p-rows">' + abilities + "</ol>" : "") +
        (!stats ? "</section>" : '<h3 class="apart">Match statistics</h3><p class="lede">' + esc("Percentile among the " + slot.pool + " " + plural(slot.pool, "player", "players") + " who can play " + code + "." + line) + "</p>" +
        '<div class="p-heads heads"><span>Stat, most important first</span><span>His</span><span>Percentile</span><span>Yours</span><span>Weight</span></div>' +
        '<ol class="p-rows">' + stats + "</ol></section>");
    }

    var rating = p.rating ? p.rating.toFixed(2) : "None";
    return frame(isTarget ? "Targets" : "Sell",
      '<header class="top"><div class="title"><h1>' + esc(p.name) + "</h1>" +
      '<p class="summary who-line">' + tags(p) + " " + age(p) + ", " + esc(p.club) + ". Plays " + esc(p.position) + ".</p></div>" + moneyStrip() + "</header>" + warn() +
      '<div class="p-panes"><div class="p-side"><section class="sheet"><h2>Fit by slot</h2>' + playerMiniPitch(p, code) +
      (codes.length ? '<ol class="f-rows">' + fits + "</ol>" : fits) + playerDumbbell(p, codes) + "</section>" +
      '<section class="sheet"><h2>Cost</h2><dl class="facts"><div><dt>Value</dt><dd>' + esc(p.valueText) + "</dd></div><div><dt>Wage</dt><dd>" + esc(p.wageText) + "</dd></div>" +
      "<div><dt>Contract ends</dt><dd>" + esc(p.endsText) + "</dd></div><div><dt>Minutes played</dt><dd>" + rnd(p.minutes) + "</dd></div>" +
      "<div><dt>Average rating</dt><dd>" + rating + "</dd></div></dl>" +
      (isTarget ? '<p class="verdict a-' + p.afford + '">' + (VERDICT[p.afford] || "Budget unknown.") + "</p>" : "") + "</section></div>" +
      statsSheet + "</div>", "player");
  }

  /* ---------------------------------------------------------------- tactic */

  /* ---------------------------------------------------------------- transfers */

  function transfersPage() {
    var seasons = data.transfers || [];
    if (!seasons.length) {
      return frame("Transfers", '<header class="top"><div class="title"><h1>Transfers</h1>' +
        '<p class="summary">No transfer history collected yet. Press F10 in the game.</p></div></header>' + warn(), "transfers");
    }
    var season = seasons.filter(function (s) { return s.season === ui.season; })[0] || seasons[0];
    var fee = function (row) {
      return '<span class="tr-fee' + (row.fee ? "" : " is-words") + '">' + esc(row.feeText) + "</span>";
    };
    var ins = season["in"].map(function (row) {
      var p = row.id ? P[row.id] : null, fit;
      if (p && p.bestScore !== null && p.bestScore !== undefined) {
        var slot = p.elevenSlot || p.bestSlot;
        fit = '<span class="tr-fit"><span class="slot">' + esc(slot) + "</span>" + bar(p.fits[slot].score) +
          '<span class="num">' + rnd(p.fits[slot].score) + "</span></span>";
      } else {
        fit = '<span class="sub">' + (p ? "Not scored yet" : "Not in your first-team squad") + "</span>";
      }
      return '<li class="tr-row"><span class="tr-who">' + (p ? nameLink(p) : "<b>" + esc(row.name) + "</b>") +
        '<span class="sub">' + esc(row.date) + ", " + (row.club === "Free Agent" ? "a free agent" : "from " + esc(row.club)) + "</span></span>" +
        '<span class="tr-apps">' + esc(row.apps) + '</span><span class="tr-rating">' + (row.rating === null ? "" : row.rating.toFixed(2)) + "</span>" +
        fit + fee(row) + "</li>";
    }).join("");
    var outs = season.out.map(function (row) {
      return '<li class="tr-row"><span class="tr-who"><b>' + esc(row.name) + '</b><span class="sub">' + esc(row.date) + ", " +
        (row.club === "Free Agent" ? "released" : "to " + esc(row.club)) + "</span></span>" + fee(row) + "</li>";
    }).join("");
    var net = (season.net < 0 ? "\u2212" : season.net > 0 ? "+" : "") + money(Math.abs(season.net));
    var undisclosed = !season.undisclosed ? "" : season.undisclosed === 1 ? " 1 fee is undisclosed and not counted."
      : " " + season.undisclosed + " fees are undisclosed and not counted.";
    var pick = seasons.map(function (s) {
      return '<button data-season="' + esc(s.season) + '" aria-pressed="' + (s === season) + '">Season ' + esc(s.season) + "</button>";
    }).join("");
    return frame("Transfers", '<header class="top"><div class="title"><h1>Transfers</h1>' +
      '<p class="summary">Done deals, as the game\'s Transfer History lists them.' + undisclosed + "</p></div>" +
      '<dl class="money"><div><dt>Spent</dt><dd>' + money(season.spent) + "</dd></div><div><dt>Received</dt><dd>" + money(season.received) +
      "</dd></div><div><dt>Net</dt><dd>" + net + "</dd></div></dl></header>" + warn() +
      '<div class="seg tr-seasons" role="group" aria-label="Season">' + pick + "</div>" +
      '<div class="tr-panes"><section class="sheet tr-in"><h2>In (' + season["in"].length + ")</h2>" +
      '<div class="heads tr-heads"><span>Player</span><span>Apps</span><span>Rating</span><span>Fit now, in his best slot</span><span>Fee</span></div>' +
      "<ol>" + ins + '</ol></section><section class="sheet tr-out"><h2>Out (' + season.out.length + ")</h2>" +
      '<div class="heads tr-heads"><span>Player</span><span>Fee</span></div><ol>' + outs + "</ol></section></div>", "transfers");
  }

  /* ---------------------------------------------------------------- form and review */

  function formStrip(form, whole) {
    var tk = form.takeover;
    var list = tk ? (whole && form.yoursMatches && form.yoursMatches.length ? form.yoursMatches : form.matches) : (whole && form.season || form.matches);
    var chips = list.map(function (m) {
      return '<li class="fm-chip is-' + m.outcome + '" data-link="m-' + esc(m.date) + '" title="' + esc(m.date + ", " + m.competition) + '"><b>' + m["for"] + "-" + m.against + '</b><span>' + esc(m.opposition) + " (" + esc(m.venue) + ")</span></li>";
    }).join("");
    var line = function (label, f) {
      return f && f.played ? "<div><dt>" + label + "</dt><dd>" + f.pointsAGame + ' <span class="sub">points a game, ' + f.forAGame + " scored, " + f.againstAGame + " conceded</span></dd></div>" : "";
    };
    var lines = tk
      ? line("Your last " + form.recent.played + " league " + plural(form.recent.played, "game", "games"), form.recent) +
        line("Your " + form.earlier.played + " before", form.earlier) +
        line("Before you arrived (" + tk.before + " league games)", tk.inherited)
      : line("Last " + form.recent.played + " league games", form.recent) + line("The " + form.earlier.played + " before", form.earlier);
    return formTrendSvg(form, !whole) + '<ol class="fm-strip">' + chips + '</ol><dl class="fm-lines">' + lines + "</dl>";
  }

  function seasonEnds() {
    var s = data.season;
    if (!s) return "";
    var end = function (e) {
      var par = e.league === null || e.league === undefined ? "" : '<span class="sub">League average ' + num(e.league) +
        (e.gap > 0 ? ", so " + e.gap + "% worse" : e.gap < 0 ? ", so " + (-e.gap) + "% better" : ", level with it") +
        (e.fromBottom ? ". " + ordinal(e.fromBottom) + " worst of " + e.of : "") + ".</span>";
      return "<div><dt>" + esc(e.title) + ", whole season</dt><dd>" + num(e.aGame) + ' <span class="sub">goals a game</span></dd>' + par +
        '<span class="sub">' + esc(e.facts.join(". ")) + ".</span></div>";
    };
    return '<dl class="fm-lines fm-season">' + end(s.attack) + end(s.defence) + "</dl>";
  }

  var KIND = { instruction: "Team instruction", role: "Role", personnel: "Player", mentality: "Mentality", shape: "Shape", squad: "Dressing room" };

  function tweakRow(t, i) {
    return '<li class="row tw-row"><span class="tw-n">' + (i + 1) + '</span><span class="cell"><b>' + esc(t.change) + '</b><span class="sub">' + esc(t.why) + "</span>" +
      '<span class="sub tw-ev"><b>Evidence.</b> ' + esc(t.evidence) + '</span><span class="sub tw-ev"><b>Risk.</b> ' + esc(t.risk) + "</span></span>" +
      '<span class="cell">' + tag(KIND[t.kind] || t.kind) + '<span class="sub">' + esc(t.confidence.charAt(0).toUpperCase() + t.confidence.slice(1)) + " confidence</span></span></li>";
  }

  function reviewSheet(full) {
    if (!data.form) return "";
    var r = data.review, tk = data.form.takeover, body;
    if (tk && !tk.reviewReady) {
      body = '<p class="warn" role="status"><b>Tactic review waits for ' + tk.reviewNeed + " league games under you.</b> You arrived on " +
        esc(tk.since) + " (" + tk.yours + " of " + tk.reviewNeed + " played so far); the earlier " + tk.before + " league games belong to the previous manager.</p>";
    } else if (!r) body = '<p class="warn" role="status"><b>Reviewing the tactic against these results.</b> It takes about a minute and appears here by itself.</p>';
    else if (!full) {
      body = '<p class="lede">' + esc(r.headline) + '</p><ol class="rows">' + r.tweaks.slice(0, 2).map(tweakRow).join("") + "</ol>" +
        '<p class="more"><a href="#tactic">The whole review, ' + r.tweaks.length + " changes</a></p>";
    } else {
      body = '<p class="lede">' + esc(r.headline) + "</p>" +
        '<h3 class="minor">Changes to try, the most valuable first</h3><ol class="rows">' + r.tweaks.map(tweakRow).join("") + "</ol>" +
        '<h3 class="minor">What the evidence says</h3><ol class="rows">' + r.diagnosis.map(function (d) {
          return '<li class="row co-row"><span class="cell"><b>' + esc(d.finding) + '</b><span class="sub">' + esc(d.evidence) + "</span></span></li>";
        }).join("") + "</ol>" +
        '<h3 class="minor">Leave alone</h3><ul class="keep">' + r.keep.map(function (k) { return "<li>" + esc(k) + "</li>"; }).join("") + "</ul>" +
        '<p class="caution">' + esc(r.caveat) + "</p>";
    }
    var mood = (data.dynamics || []).filter(function (d) { return d.rating; }).map(function (d) {
      return "<div><dt>" + esc(d.title) + "</dt><dd>" + esc(d.rating) + (full ? d.notes.map(function (n) { return '<span class="sub">' + esc(n) + "</span>"; }).join("") : "") + "</dd></div>";
    }).join("");
    return '<section class="sheet wide"><h2>Form and tactic review</h2>' + formStrip(data.form, full) + seasonEnds() +
      (mood ? '<dl class="fm-lines fm-mood">' + mood + "</dl>" : "") + body + "</section>";
  }

  function tacticPage() {
    var tactic = data.tactic;
    var cell = function (r) {
      return '<span class="cell"><b>' + esc(r.role || r.abbreviation) + '</b><span class="sub">' + esc((r.traits || []).join(", ")) + "</span></span>";
    };
    var rows = data.slots.map(function (s) {
      var looks = s.scoredAs ? '<span class="cell">' + tag("Role changed", "a-no") + '<span class="sub">Still scored as a ' + esc(s.scoredAs) + "</span></span>"
        : '<span class="cell sub">' + esc(s.summary) + "</span>";
      return '<li class="row r-row"><a href="#slot-' + esc(s.slot) + '" class="slot">' + esc(s.slot) + "</a>" + cell(s.inPossession) + cell(s.outOfPossession) + looks + "</li>";
    }).join("");
    var groups = {}, order = [];
    tactic.instructions.forEach(function (i) {
      if (!groups[i.phase]) { groups[i.phase] = []; order.push(i.phase); }
      groups[i.phase].push(i);
    });
    var blocks = order.map(function (phase) {
      return '<div class="i-group"><h3>' + esc(phase) + "</h3><dl>" + groups[phase].map(function (i) {
        return "<div><dt>" + esc(i.instruction) + "</dt><dd>" + esc(i.value) + "</dd></div>";
      }).join("") + "</dl></div>";
    }).join("");
    var settings = ["Mentality", "Style"].filter(function (k) { return tactic.settings[k]; }).map(function (k) {
      return "<div><dt>" + k + "</dt><dd>" + esc(tactic.settings[k]) + "</dd></div>";
    }).join("");
    var saved = (data.setups || []).map(function (u) {
      return '<li class="row su-row"><span class="cell"><b>' + esc(u.name) + '</b><span class="sub">' + esc(u.style) + "</span></span>" +
        '<span class="cell sub">' + esc(u.shape) + "</span>" +
        '<span class="cell sub">' + (u.current ? tag("In use", "a-yes") : "Saved " + esc(u.savedAt)) + "</span></li>";
    }).join("");
    var setups = saved ? '<section class="sheet"><h2>Saved setups</h2><p class="lede">Every setup you have played is kept with what its scores looked for. Go back to one in the game, press F11, and its scores return as they were.</p>' +
      '<ol class="rows">' + saved + "</ol></section>" : "";
    return frame("Tactic",
      '<header class="top"><div class="title"><h1>' + esc(tactic.name.split(" - ")[0]) + '</h1><p class="summary">As read from the game. Press F11 on the Tactics screen after you change it.</p></div>' +
      '<dl class="money">' + settings + "</dl></header>" + warn() + reviewSheet(true) +
      '<section class="sheet"><h2>Roles</h2><div class="heads r-heads"><span>Slot</span><span>With the ball</span><span>Without the ball</span><span>What the scores look for</span></div>' +
      '<ol class="rows">' + rows + "</ol></section>" +
      '<section class="sheet"><h2>Team instructions</h2><div class="i-groups">' + blocks + "</div></section>" + setups, "tactic");
  }

  /* ---------------------------------------------------------------- team */

  var VERDICT_TAG = { concern: "a-no", bonus: "a-yes" };

  function num(n) { return n === null || n === undefined ? "" : (Math.round(n * (Math.abs(n) < 10 ? 100 : 10)) / (Math.abs(n) < 10 ? 100 : 10)).toString(); }

  function lower(text) { return text.charAt(0).toLowerCase() + text.slice(1); }

  function teamNeed(needs) {
    if (!needs || !needs.length) return "";
    var seen = {}, names = [];
    needs.forEach(function (n) { if (!seen[n.concern]) { seen[n.concern] = 1; names.push(lower(n.concern)); } });
    return '<span class="need">Team concern here: ' + esc(names.slice(0, 2).join(", ")) + "</span>";
  }

  // One line per team concern, naming the stats moved to the front for it.
  function focusNeeds(needs) {
    var by = {}, order = [];
    (needs || []).forEach(function (n) { if (!by[n.Concern]) { by[n.Concern] = []; order.push(n.Concern); } by[n.Concern].push(n.Stat); });
    return order.map(function (c) { return '<span class="need">' + esc(by[c].join(" and ")) + " first: the team is short on " + esc(lower(c)) + "</span>"; }).join("");
  }

  function ordinal(n) {
    var tail = n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th";
    return n + tail;
  }

  function teamStat(s) {
    var tagged = s.verdict ? tag(s.verdictText, VERDICT_TAG[s.verdict]) : "";
    if (s.rank) tagged += '<span class="sub">' + ordinal(s.rank) + " highest of " + s.of + "</span>";
    return '<li class="row tm-row"><span class="cell"><b>' + esc(s.name) + '</b><span class="sub">' + esc(s.why || "") + "</span></span>" +
      '<span class="num">' + num(s.team) + '</span><span class="num tm-league">' + num(s.league) + "</span>" +
      '<span class="cell">' + tagged + "</span></li>";
  }

  function tally(counts, inOrder) {
    var keys = Object.keys(counts || {});
    // Time bands read in match order, zeros and all; everything else, the biggest first.
    if (!inOrder) keys = keys.filter(function (k) { return counts[k] > 0; }).sort(function (a, b) { return counts[b] - counts[a]; });
    if (!keys.length) return '<p class="sub">None recorded.</p>';
    var most = Math.max.apply(null, keys.map(function (k) { return counts[k]; })) || 1;
    return '<ol class="rows">' + keys.map(function (k) {
      return '<li class="row tl-row"><span>' + esc(k) + "</span>" + bar(Math.round(100 * counts[k] / most)) + '<span class="num">' + counts[k] + "</span></li>";
    }).join("") + "</ol>";
  }

  function goalsHalf(title, half) {
    var notes = (half.notes || []).map(function (n) { return '<p class="sub">' + esc(n) + "</p>"; }).join("");
    return '<section class="sheet"><h2>' + title + " (" + (half.total || 0) + ")</h2>" +
      '<h3 class="minor">The pass before the goal</h3>' + tally(half.assists) + notes +
      '<h3 class="minor">By type of finish</h3>' + tally(half.types) + "</section>";
  }

  function teamPage() {
    var t = data.team;
    if (!t) {
      return frame("Team",
        '<header class="top"><div class="title"><h1>Team picture</h1><p class="summary">Not collected yet.</p></div></header>' +
        '<section class="sheet wide steps"><h2>Collect from the game</h2><p class="lede">Press <kbd>F10</kbd> in the game. Its run now ends in the Data Hub, where the team is compared with its league.</p></section>', "team");
    }
    var groups = t.groups.map(function (g) {
      return '<section class="sheet"><h2>' + esc(g.title) + "</h2><p class=\"lede\">" + esc(g.rating ? g.rating + ". " : "") + esc(g.note) + "</p>" +
        '<div class="heads tm-row-viz"><span>Figure, and what the tactic does to it</span><span>You vs league average</span><span>For this tactic</span></div>' +
        '<ol class="rows">' + g.stats.map(divergingRow).join("") + "</ol></section>";
    }).join("");
    var more = t.hasCharts ? "" : '<p class="sub">Press <kbd>F6</kbd> in the game for about thirty more figures, with your league rank on each. It takes two minutes, so it is not part of F10.</p>';
    var pending = t.inherited
      ? '<p class="warn" role="status"><b>Mostly from before you arrived.</b> ' + esc(t.inheritedNote) + "</p>"
      : t.judged ? (t.mixedNote ? '<p class="caution">' + esc(t.mixedNote) + "</p>" : "")
      : '<p class="warn" role="status"><b>Working out what your tactic expects.</b> Each figure gets its reading in about a minute.</p>';
    var callouts = t.callouts.length ? '<section class="sheet"><h2>What the analysts single out</h2><ol class="rows">' + t.callouts.map(function (c) {
      return '<li class="row co-row"><span class="cell"><b>' + esc(c.text) + '</b><span class="sub">' + esc(c.title.charAt(0) + c.title.slice(1).toLowerCase()) + ". " + esc(c.rating) + "</span></span></li>";
    }).join("") + "</ol></section>" : "";
    var goalMaps = '<section class="sheet wide"><h2>Where goals come from</h2><div class="goal-maps">' +
      goalPitchMap("Goals scored by position (" + (t.goals.scored.total || 0) + ")", t.goals.scored.positions, "for") +
      goalPitchMap("Goals conceded by opposition position (" + (t.goals.conceded.total || 0) + ")", t.goals.conceded.positions, "ag") + "</div></section>";
    return frame("Team",
      '<header class="top"><div class="title"><h1>Team picture</h1><p class="summary">' + esc(t.summary) + "</p></div>" +
      '<dl class="money"><div><dt>' + esc(t.league) + "</dt><dd>" + esc(t.place || "") + "</dd></div><div><dt>Read from the Data Hub</dt><dd>" + esc(t.collected) + "</dd></div></dl></header>" +
      pending + '<div class="tm-panes">' + groups + "</div>" + more +
      goalTimelineSvg(t.goals.scored.times, t.goals.conceded.times) + goalMaps +
      '<div class="tm-panes">' + goalsHalf("Goals scored", t.goals.scored) + goalsHalf("Goals conceded", t.goals.conceded) + "</div>" + callouts, "team");
  }

  /* ---------------------------------------------------------------- eleven */

  var EL_WORD = { fix: "Needs fixing", change: "Change", "try": "Worth a try", close: "Close call", keep: "Keep", out: "Unavailable", empty: "Nobody picked", unscored: "Not scored yet", unknown: "Not read" };
  var EL_TAG = { fix: "a-no", change: "a-no", "try": "", close: "", keep: "a-yes", out: "a-no", empty: "a-no" };

  function elMan(m, other) {
    if (!m) return '<span class="cell"><span class="sub">Nobody</span></span>';
    var bits = [];
    if (m.rating) bits.push("rating " + number(m.rating));
    bits.push(rnd(m.minutes || 0) + " minutes");
    return '<span class="cell"><span class="who"><a href="#player-' + esc(m.id) + '"><b>' + esc(m.name) + '</b></a><span class="num">' + (m.fit === null ? "?" : rnd(m.fit)) + "</span></span>" +
      '<span class="sub">' + esc(bits.join(", ")) + (other ? ". " + esc(other) : "") + "</span>" + (m.flag ? tag(m.flag, m.flag === "Injured" ? "a-no" : "") : "") + "</span>";
  }

  function elWhy(r, thin) {
    if (r.verdict === "keep") return "The best fit you have for this slot.";
    if (r.verdict === "fix") {
      var t = r.target && P[r.target.id];
      return "Nobody with enough minutes suits this role, so no one is recommended. " +
        (t ? "Best target in range: " + t.name + ", fit " + rnd(r.target.score) + "." : "No scored target in range either.");
    }
    if (r.verdict === "empty") return "The game shows no player selected in this slot. Fill it before the next match.";
    if (r.verdict === "out") return "Flagged as injured in the game, so he cannot start.";
    if (r.verdict === "unscored") return "Too few minutes to score him here, so there is nothing to compare.";
    if (r.verdict === "unknown") return "The picked player could not be matched to the squad list.";
    var swap = r["with"].length ? "Judged together with " + r["with"].join(" and ") + ", as one reshuffle. " : "";
    if (r.verdict === "try") return swap + "Scores higher, but from under " + thin + " minutes. Give him a start before trusting it.";
    if (r.verdict === "close") return swap + "Too small a difference to break up a settled side for.";
    return swap + "A clear gain from a player with enough minutes to trust.";
  }

  function elRow(r, thin) {
    var same = r.best && r.picked && r.best.id === r.picked.id;
    var moved = r.from ? "Starts at " + r.from + " now" : "";
    var gain = r.gain === null || same ? "" : '<span class="gain">' + (r.gain > 0 ? "+" : "") + rnd(r.gain) + "</span>";
    return '<li class="row el-row' + (r.verdict === "fix" || r.verdict === "change" || r.verdict === "out" || r.verdict === "empty" ? " is-top" : "") + '" data-link="slot-' + esc(r.slot) + '"><a class="slot" href="#slot-' + esc(r.slot) + '">' + esc(r.slot) + "</a>" +
      elMan(r.picked) + (r.verdict === "fix" ? '<span class="cell"><b class="el-none">No suitable player</b><span class="sub">Best scored option: ' + esc(r.option.name) + ", fit " + rnd(r.option.fit) + "</span></span>" : same ? '<span class="cell"><span class="sub">Same player</span></span>' : elMan(r.best, moved)) +
      '<span class="cell">' + tag(EL_WORD[r.verdict], EL_TAG[r.verdict]) + '<span class="sub">' + esc(elWhy(r, thin)) + "</span></span>" + gain + "</li>";
  }

  function elHeads() {
    return '<div class="heads el-row"><span>Slot</span><span>Picked in the game, and his fit</span><span>Strongest available</span><span>Verdict</span><span>Gain</span></div>';
  }

  function elevenSheet() {
    var e = data.eleven;
    if (!e) return "";
    var by = {}; e.rows.forEach(function (r) { by[r.slot] = r; });
    var top = e.changes.map(function (c) { return by[c]; }).filter(function (r) { return r.verdict !== "close"; }).slice(0, 4);
    return '<section class="sheet wide"><h2>Your eleven</h2>' + (top.length
      ? '<p class="lede">' + (e.pickedFit === null ? "No side is picked in the game at the moment. This is the strongest available by fit."
          : "The side picked in the game averages a fit of " + rnd(e.pickedFit) + ". The strongest available side averages " + rnd(e.bestFit) + ".") + "</p>" +
        elHeads() + '<ol class="rows">' + top.map(function (r) { return elRow(r, e.thin); }).join("") + "</ol>"
      : '<p class="lede">The side picked in the game is the strongest you have by fit.</p>') +
      '<p class="more"><a href="#eleven">The whole eleven and the bench</a></p></section>';
  }

  function elevenPage() {
    var e = data.eleven;
    if (!e) {
      return frame("Eleven", '<header class="top"><div class="title"><h1>Your eleven</h1><p class="summary">Not read yet.</p></div></header>' +
        '<section class="sheet wide steps"><h2>Collect from the game</h2><p class="lede">Press <kbd>F11</kbd> on the Tactics screen. Its run records who is picked in each slot.</p></section>', "eleven");
    }
    var by = {}; e.rows.forEach(function (r) { by[r.slot] = r; });
    var count = function (v) { return e.rows.filter(function (r) { return r.verdict === v; }).length; };
    var act = e.changes.map(function (c) { return by[c]; });
    var keep = e.rows.filter(function (r) { return e.changes.indexOf(r.slot) < 0; });
    var said = (count("change") + count("out") + count("empty") + count("fix")) === 0 && count("try") === 0 ? "By fit, the side picked in the game is the strongest you have."
      : plural((count("change") + count("out") + count("empty") + count("fix")), "One change", ((count("change") + count("out") + count("empty") + count("fix"))) + " changes") + " worth making" +
        (count("try") ? ", and " + count("try") + " to test in a low-stakes game" : "") + ".";
    var side = function (title, list, lede) {
      return '<section class="sheet"><h2>' + title + '</h2><p class="lede">' + lede + '</p><ol class="rows">' + (list.map(function (b) {
        var name = b.id ? '<a href="#player-' + esc(b.id) + '"><b>' + esc(b.name) + "</b></a>" : "<b>" + esc(b.name) + "</b>";
        return '<li class="row el-side"><span class="cell">' + name + (b.flag ? tag(b.flag, b.flag === "Injured" ? "a-no" : "") : "") + "</span>" +
          '<span class="sub">' + (b.slot ? "Best at " + esc(b.slot) : "Not scored yet") + '</span><span class="num">' + (b.fit === null ? "" : rnd(b.fit)) + "</span></li>";
      }).join("") || '<li class="row"><span class="sub">Nobody.</span></li>') + "</ol></section>";
    };
    return frame("Eleven",
      '<header class="top"><div class="title"><h1>Your eleven</h1><p class="summary">' + esc(said) + " Read from the Tactics screen on " + esc(e.at.replace("T", " at ").slice(0, 19)) +
      "; press F11 there after changing the side.</p>" + minutesControl() + "</div>" +
      '<dl class="money"><div><dt>Picked side, average fit</dt><dd>' + (e.pickedFit === null ? "None picked" : rnd(e.pickedFit)) + "</dd></div><div><dt>Strongest available</dt><dd>" + (e.bestFit === null ? "" : rnd(e.bestFit)) + "</dd></div></dl></header>" + warn() +
      (act.length ? '<section class="sheet wide"><h2>Slots to look at</h2><p class="lede">The biggest first. A settled side matters too, so make the clear changes and test the others one at a time.</p>' +
        elHeads() + '<ol class="rows">' + act.map(function (r) { return elRow(r, e.thin); }).join("") + "</ol></section>" : "") +
      '<section class="sheet wide"><h2>Leave as they are</h2>' + elHeads() + '<ol class="rows">' + keep.map(function (r) { return elRow(r, e.thin); }).join("") + "</ol></section>" +
      '<div class="tm-panes">' + side("Bench", e.bench, "The seven named in the game, with the slot each fits best.") +
      side("Left out of the eighteen", e.leftOut, "Scored players who are in neither the eleven nor the bench.") + "</div>" +
      '<p class="caution">Fit comes from the attributes the role asks for, and from match statistics once a player has the minutes, so it says who suits the role, not who is fresh or happy. The game\'s fitness, sharpness and morale are not read.</p>', "eleven");
  }

  /* ---------------------------------------------------------------- style */

  var READ_WORD = { shown: "As shown", "held back": "Held back by the tactic", flattered: "Flattered by the tactic" };
  var READ_TAG = { shown: "a-yes", "held back": "", flattered: "a-no" };

  function traitRow(t) {
    var st = data.style;
    var best = t.best.map(function (b) { return (P[b.id] ? '<a href="#player-' + esc(b.id) + '">' + esc(b.name) + "</a>" : esc(b.name)) + " " + b.score; }).join(", ");
    var behind = st.attributes ? t.attributes.join(", ") + (t.value === null ? "" : ". Squad average " + num(t.value) + " out of 20") : t.stats.join(", ");
    var done = st.attributes && t.does !== null && t.does !== undefined ? '<span class="sub">In matches so far: ' + t.does + "</span>" : "";
    return '<li class="row st-row" data-link="tr-' + esc(t.id) + '"><span class="cell"><b>' + esc(t.name) + '</b><span class="sub">' + esc(behind) + "</span></span>" +
      '<span class="cell"><span class="meter">' + (t.score === null ? '<span class="sub">Too few players to rate</span>' : bar(t.score) + '<span class="num">' + t.score + "</span>") + "</span>" + done + "</span>" +
      '<span class="cell">' + (t.reading && st.matches ? tag(READ_WORD[t.reading], READ_TAG[t.reading]) : "") + (t.note ? '<span class="sub">' + esc(t.note) + "</span>" : "") +
      '<span class="sub">Best: ' + best + "</span></span></li>";
  }

  function styleCard(s, i) {
    var needs = s.needs.map(function (n) {
      return '<li class="row st-need" data-link="tr-' + esc(n.trait) + '"><span>' + esc(n.name) + (n.reading !== "shown" && data.style.matches ? ' <span class="sub">' + esc(lower(READ_WORD[n.reading])) + "</span>" : "") + "</span>" +
        '<span class="meter">' + bar(n.score) + '<span class="num">' + n.score + '</span></span><span class="sub">weight ' + n.weight + "</span></li>";
    }).join("");
    var sets = s.instructions.map(function (x) { return "<div><dt>" + esc(x.instruction) + "</dt><dd>" + esc(x.value) + "</dd></div>"; }).join("");
    var list = function (items) { return '<ul class="keep">' + items.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>"; };
    var on = i === (ui.styleOverlay >= 0 && ui.styleOverlay < ((data.style.advice && data.style.advice.styles) || []).length ? ui.styleOverlay : 0);
    return '<section class="sheet wide st-card' + (i === 0 ? " is-top" : "") + '"><div class="st-head"><span class="tw-n">' + (i + 1) + "</span><h2>" + esc(s.name) + "</h2>" +
      (s.current ? tag("How you play now") : "") +
      '<button type="button" class="tag" style="cursor:pointer;background:' + (on ? "var(--current);color:var(--current-ink);border-color:var(--current)" : "var(--surface)") + '" data-style-overlay="' + i + '">' + (on ? "On radar" : "Show on radar") + "</button>" +
      '<span class="st-score"><span class="num">' + (s.score === null ? "?" : s.score) + '</span><span class="sub">squad rating on what it leans on</span></span></div>' +
      '<p class="lede">' + esc(s.plays) + "</p>" +
      '<div class="tm-panes"><div><h3 class="minor">What it leans on, and how the squad rates</h3><ol class="rows">' + needs + "</ol>" +
      (s.untested.length && data.style.matches ? '<p class="sub">Untested under your tactic: ' + esc(s.untested.join(", ").toLowerCase()) + ".</p>" : "") +
      '<h3 class="minor">Shape</h3><p class="sub">' + esc(s.formation) + "</p>" +
      '<h3 class="minor">Who it suits</h3>' + list(s.suits) + "</div>" +
      '<div><h3 class="minor">Instructions to set</h3><dl class="st-set">' + sets + "</dl>" +
      '<h3 class="minor">Where the squad is short</h3>' + list(s.weak) +
      '<h3 class="minor">Risk</h3><p class="sub">' + esc(s.risk) + "</p></div></div></section>";
  }

  function stylePage() {
    var st = data.style, a = st.advice;
    var scale = st.attributes
      ? "From attributes, so it holds before a match is played. Each rating is where the squad stands, 0 to 100, among the " + st.known + " players your scouts can see, line against line, weighting your players by how much they are expected to play. Those players are mostly at or below your level, so compare the ratings with each other more than with 50."
      : "Each rating is where the squad stands, 0 to 100, among " + st.yardstick + " players seen in your database with " + st.minMinutes + " minutes or more, line against line. 50 is the middle.";
    var traits = '<section class="sheet wide"><h2>' + (st.attributes ? "What this squad can do" : "What this squad does") + '</h2><p class="lede">' + scale + "</p>" +
      '<div class="heads st-row"><span>Trait, and what is behind it</span><span>Squad rating</span><span>' + (st.matches ? "How far to trust it" : "What to know") + '</span></div><ol class="rows">' +
      st.traits.slice().sort(function (x, y) { return (y.score || 0) - (x.score || 0); }).map(traitRow).join("") + "</ol></section>";
    var body = a ? '<section class="sheet wide"><h2>What to do</h2><p class="lede">' + esc(a.advice) + '</p><p class="caution">' + esc(a.caveat) + "</p></section>" +
        styleRadar(st) + a.styles.map(styleCard).join("")
      : styleRadar(st) + (st.waiting ? '<p class="warn" role="status"><b>Style advice needs five league matches.</b> Until then the page shows the ratings only.</p>'
      : '<p class="warn" role="status"><b>Working out which styles suit this squad.</b> It takes about two minutes and appears here by itself.</p>');
    var inheritedNote = data.takeover && !data.takeover.teamReady && st.matches
      ? '<p class="caution">The match figures beside attributes come from the ' + data.takeover.before + " league games before you arrived on " + esc(data.takeover.since) + ", not from your tactic yet.</p>"
      : "";
    return frame("Style",
      '<header class="top"><div class="title"><h1>Style of play</h1><p class="summary">' + esc(a ? a.headline : st.attributes ? "What the squad can do, from its attributes." : "What the squad has shown it does well, from its match statistics.") + "</p></div></header>" + (data.empty ? "" : warn()) + inheritedNote +
      (a ? body + traits : body + traits), "style");
  }

  /* ---------------------------------------------------------------- routing and drawing */

  function route() {
    var hash = location.hash.replace(/^#/, "");
    var m = /^(slot|player)-(.+)$/.exec(hash);
    if (m && m[1] === "slot") return SLOTS[m[2]] ? { name: "slot", arg: m[2] } : { name: "slot", arg: slotsHome() };
    if (m && m[1] === "player") return P[m[2]] ? { name: "player", arg: m[2] } : { name: "home" };
    return ["targets", "sell", "transfers", "team", "tactic", "eleven", "style"].indexOf(hash) >= 0 ? { name: hash } : { name: "home" };
  }

  function draw() {
    var app = document.getElementById("app");
    if (!data) return;
    var active = document.activeElement && document.activeElement.getAttribute("data-focus");
    var html, r = { name: "home" };
    if (data.empty) {
      // A new save has a squad before it has a tactic: the Style page works from the squad alone.
      if (location.hash === "#style" && data.style) { r = { name: "style" }; html = stylePage(); }
      else html = empty();
    } else {
      index();
      r = route();
      html = r.name === "slot" ? slotPage(r.arg) : r.name === "player" ? playerPage(r.arg) : r.name === "targets" ? targetsPage()
        : r.name === "sell" ? sellPage() : r.name === "transfers" ? transfersPage() : r.name === "team" ? teamPage() : r.name === "eleven" ? elevenPage() : r.name === "style" ? stylePage() : r.name === "tactic" ? tacticPage() : home();
    }
    app.innerHTML = html;
    document.title = "Moneyball, " + (r.name === "player" ? P[r.arg].name : TITLES[r.name]);
    if (active) {
      var again = app.querySelector('[data-focus="' + active + '"]');
      if (again) again.focus();
    }
  }

  function load() {
    return fetch("data.json" + (ui.min === null ? "" : "?min=" + ui.min), { cache: "no-store" })
      .then(function (response) { return response.json(); })
      .then(function (fresh) { data = fresh; if (ui.min === null) ui.min = fresh.minMinutes; draw(); });
  }

  var app = document.getElementById("app");
  var hotLink = null;
  function setHot(link, source) {
    if (hotLink === link && !source) return;
    hotLink = link;
    var nodes = app.querySelectorAll("[data-link]"), pairedTip = null;
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i], match = !!link && el.getAttribute("data-link") === link;
      el.classList.toggle("is-hot", match);
      if (match && !pairedTip && el.hasAttribute("data-tip")) pairedTip = el;
    }
    var tipHost = (source && source.closest && source.closest(".vz")) || (pairedTip && pairedTip.closest && pairedTip.closest(".vz"));
    var tipText = (source && source.getAttribute && source.getAttribute("data-tip")) || (pairedTip && pairedTip.getAttribute("data-tip")) || "";
    var tips = app.querySelectorAll("[data-vz-tip]");
    for (var j = 0; j < tips.length; j++) {
      var barEl = tips[j];
      if (!barEl.hasAttribute("data-idle")) barEl.setAttribute("data-idle", barEl.textContent);
      if (tipText && tipHost && barEl.closest(".vz") === tipHost) {
        barEl.textContent = tipText;
        barEl.classList.remove("is-idle");
      } else {
        barEl.textContent = barEl.getAttribute("data-idle");
        barEl.classList.add("is-idle");
      }
    }
  }
  app.addEventListener("mouseover", function (event) {
    var el = event.target && event.target.closest ? event.target.closest("[data-link], [data-tip]") : null;
    setHot(el ? el.getAttribute("data-link") : null, el);
  });
  app.addEventListener("mouseleave", function () { setHot(null, null); });
  app.addEventListener("focusin", function (event) {
    var el = event.target && event.target.closest ? event.target.closest("[data-link], [data-tip]") : null;
    if (el) setHot(el.getAttribute("data-link"), el);
  });
  app.addEventListener("focusout", function (event) {
    if (!event.relatedTarget || !app.contains(event.relatedTarget)) setHot(null, null);
  });
  app.addEventListener("click", function (event) {
    var t = event.target;
    var season = t.closest("[data-season]");
    if (season) { ui.season = season.getAttribute("data-season"); draw(); return; }
    var phase = t.closest("[data-phase]");
    if (phase) { ui.phase = phase.getAttribute("data-phase"); draw(); return; }
    var chip = t.closest("[data-chip]");
    if (chip) { ui.chip = chip.getAttribute("data-chip"); draw(); return; }
    var tplot = t.closest("[data-target-plot]");
    if (tplot) { ui.targetPlot = tplot.getAttribute("data-target-plot"); draw(); return; }
    var sov = t.closest("[data-style-overlay]");
    if (sov) { ui.styleOverlay = parseInt(sov.getAttribute("data-style-overlay"), 10) || 0; draw(); return; }
    if (t.closest("[data-sort]")) { ui.gainDir = -ui.gainDir; draw(); return; }
    var ps = t.closest("[data-player-slot]");
    if (ps) { ui.playerSlot[route().arg] = ps.getAttribute("data-player-slot"); draw(); return; }
    var tickPt = t.closest("[data-tick-toggle]");
    if (tickPt) { var tid = tickPt.getAttribute("data-tick-toggle"); ui.ticked[tid] = !ui.ticked[tid]; draw(); return; }
    if (t.closest("a, input, label, button, select")) return;
    var pick = t.closest("[data-pick]");
    if (pick) { ui.picked[route().arg] = pick.getAttribute("data-pick"); draw(); return; }
    var row = t.closest("[data-href]");
    if (row) location.hash = row.getAttribute("data-href");
  });
  app.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" && event.key !== " ") return;
    var target = event.target;
    if (!target || !target.closest) return;
    var pick = target.closest("[data-pick]");
    if (pick && target === pick) {
      event.preventDefault();
      ui.picked[route().arg] = pick.getAttribute("data-pick");
      draw();
      return;
    }
    var tickPt = target.closest("[data-tick-toggle]");
    if (tickPt && target === tickPt) {
      event.preventDefault();
      var tid = tickPt.getAttribute("data-tick-toggle");
      ui.ticked[tid] = !ui.ticked[tid];
      draw();
      return;
    }
    var ptHref = target.closest(".vz-pt[data-href]");
    if (ptHref && target === ptHref) {
      event.preventDefault();
      location.hash = ptHref.getAttribute("data-href");
    }
  });
  app.addEventListener("change", function (event) {
    var t = event.target;
    if (t.hasAttribute("data-toggle")) { ui[t.getAttribute("data-toggle")] = t.checked; draw(); }
    else if (t.hasAttribute("data-tick")) { ui.ticked[t.getAttribute("data-tick")] = t.checked; draw(); }
  });
  window.addEventListener("hashchange", function () { draw(); window.scrollTo(0, 0); });

  if (live) {
    load().catch(function () {
      app.innerHTML = '<main class="main"><h1>Could not load the data</h1><p class="lede">Is the Moneyball server still running?</p></main>';
    });
    // A new export changes the stamp: fetch the numbers again and redraw in place, keeping the screen as it is.
    setInterval(function () {
      fetch("stamp", { cache: "no-store" }).then(function (r) { return r.text(); }).then(function (stamp) {
        if (data && stamp !== data.stamp) load();
      }).catch(function () {});
    }, 3000);
  } else {
    draw();
  }
})();
