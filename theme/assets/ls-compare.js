/* ls-compare.js: before and after (New Dawn). Two scans of the same room under one camera, in one LS.Viewer (ls-viewer.js).

   LS.compareRooms(viewEl, barEl, pairJson, hooks) -> handle {dispose, ready, show(i), align}
     pair: {before, after (scan dicts), align {a, x, z, y} or null, can_edit}
     hooks.ready(json {score, auto}), hooks.changes(json [{kind, w, d, h, up}]), hooks.align(json) (Save on the line-up bar)
   Looks: Slider (drag the line), Side by side (the same view twice; one above the other on a phone), What changed (new
   points orange, gone points blue, numbered). Views: Orbit, Walk, Plan.

   Lining up (LS.alignRooms): both rooms' points in real metres (each with its own size fix), floors levelled, then the turn
   and shift where the most points of the second scan lie on the first. align moves the second scan: turned by a degrees
   about its own origin, then shifted by x, y, z metres.
   What changed (LS.findChanges): points of one scan with nothing of the other within the tolerance, grouped into lumps.
   Phone scans are a few centimetres off, and a corner only one walk saw looks like a change too: the page says so. */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {};
  var NEW = [1, 0.36, 0.13], GONE = [0.22, 0.6, 1];

  function rnd(seed) { return function () { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; }; }
  /* up to n points in real metres, with the floor at 0: Float32Array xyz + floor height */
  function sample(pos, k, n) {
    var total = pos.length / 3, r = rnd(5), m = Math.min(n, total), out = new Float32Array(m * 3), ys = [];
    for (var i = 0; i < m; i++) {
      var j = m === total ? i : Math.floor(r() * total);
      out[i * 3] = pos[j * 3] * k; out[i * 3 + 1] = pos[j * 3 + 1] * k; out[i * 3 + 2] = pos[j * 3 + 2] * k; ys.push(out[i * 3 + 1]);
    }
    ys.sort(function (a, b) { return a - b; });
    var floor = ys[Math.floor(ys.length * 0.02)] || 0;
    for (i = 0; i < m; i++) out[i * 3 + 1] -= floor;
    return { p: out, n: m, floor: floor };
  }
  function pct(a, q) { return a[Math.max(0, Math.min(a.length - 1, Math.floor(a.length * q)))]; }
  /* the direction of the walls, 0-89 degrees: the turn where the points pile up in the sharpest lines */
  function wallAngle(s) {
    function score(deg) {
      var a = deg * Math.PI / 180, c = Math.cos(a), t = Math.sin(a), bx = {}, bz = {}, sum = 0, i;
      for (i = 0; i < s.n; i += 2) {
        var y = s.p[i * 3 + 1]; if (y < 0.4 || y > 2.1) continue;
        var x = s.p[i * 3] * c + s.p[i * 3 + 2] * t, z = -s.p[i * 3] * t + s.p[i * 3 + 2] * c;
        var u = Math.round(x / 0.06), v = Math.round(z / 0.06); bx[u] = (bx[u] || 0) + 1; bz[v] = (bz[v] || 0) + 1;
      }
      for (i in bx) sum += bx[i] * bx[i];
      for (i in bz) sum += bz[i] * bz[i];
      return sum;
    }
    var best = 0, bs = -1, d, v;
    for (d = 0; d < 90; d += 1.5) { v = score(d); if (v > bs) { bs = v; best = d; } }
    for (d = best - 1.5; d <= best + 1.5; d += 0.25) { v = score(d); if (v > bs) { bs = v; best = d; } }
    return best;
  }
  var BANDS = [0.15, 0.8, 1.5, 2.2], CELL = 0.05, REACH = 10;
  function band(y) { return y < BANDS[0] || y >= BANDS[3] ? -1 : y < BANDS[1] ? 0 : y < BANDS[2] ? 1 : 2; }
  /* distance (in cells, up to REACH) to the first scan's points, for three height bands */
  function field(s) {
    var x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9, i;
    for (i = 0; i < s.n; i++) { x0 = Math.min(x0, s.p[i * 3]); x1 = Math.max(x1, s.p[i * 3]); z0 = Math.min(z0, s.p[i * 3 + 2]); z1 = Math.max(z1, s.p[i * 3 + 2]); }
    x0 -= 0.6; z0 -= 0.6; var W = Math.min(1200, Math.ceil((x1 + 0.6 - x0) / CELL)), H = Math.min(1200, Math.ceil((z1 + 0.6 - z0) / CELL)), g = [];
    for (var b = 0; b < 3; b++) g.push(new Float32Array(W * H).fill(REACH));
    for (i = 0; i < s.n; i++) { b = band(s.p[i * 3 + 1]); if (b < 0) continue; var u = Math.floor((s.p[i * 3] - x0) / CELL), v = Math.floor((s.p[i * 3 + 2] - z0) / CELL); if (u >= 0 && v >= 0 && u < W && v < H) g[b][v * W + u] = 0; }
    g.forEach(function (f) {
      var x, z, o;
      for (z = 1; z < H; z++) for (x = 1; x < W - 1; x++) { o = z * W + x; f[o] = Math.min(f[o], f[o - 1] + 1, f[o - W] + 1, f[o - W - 1] + 1.4, f[o - W + 1] + 1.4); }
      for (z = H - 2; z >= 0; z--) for (x = W - 2; x > 0; x--) { o = z * W + x; f[o] = Math.min(f[o], f[o + 1] + 1, f[o + W] + 1, f[o + W + 1] + 1.4, f[o + W - 1] + 1.4); }
    });
    return { g: g, W: W, H: H, x0: x0, z0: z0 };
  }
  function fitScore(f, s, a, tx, tz, n) {
    var r = a * Math.PI / 180, c = Math.cos(r), t = Math.sin(r), sum = 0, seen = 0, step = Math.max(1, Math.floor(s.n / n));
    for (var i = 0; i < s.n; i += step) {
      var b = band(s.p[i * 3 + 1]); if (b < 0) continue;
      var x = s.p[i * 3], z = s.p[i * 3 + 2], u = Math.floor((x * c + z * t + tx - f.x0) / CELL), v = Math.floor((-x * t + z * c + tz - f.z0) / CELL);
      seen++; if (u < 0 || v < 0 || u >= f.W || v >= f.H) continue;
      sum += 1 - f.g[b][v * f.W + u] / REACH;
    }
    return seen ? sum / seen : 0;
  }
  function centre(s, a) {
    var r = a * Math.PI / 180, c = Math.cos(r), t = Math.sin(r), xs = [], zs = [];
    for (var i = 0; i < s.n; i += 3) { if (band(s.p[i * 3 + 1]) < 0) continue; xs.push(s.p[i * 3] * c + s.p[i * 3 + 2] * t); zs.push(-s.p[i * 3] * t + s.p[i * 3 + 2] * c); }
    var by = function (p, q) { return p - q; }; xs.sort(by); zs.sort(by);
    return [(pct(xs, 0.02) + pct(xs, 0.98)) / 2, (pct(zs, 0.02) + pct(zs, 0.98)) / 2];
  }
  /* pos arrays in file units, k = metres per file unit. -> {a, x, z, y, score 0-1} */
  LS.alignRooms = function (posA, kA, posB, kB) {
    var A = sample(posA, kA, 26000), B = sample(posB, kB, 14000), f = field(A), cA = centre(A, 0);
    var base = wallAngle(B) - wallAngle(A), best = [];
    for (var q = 0; q < 4; q++) {
      /* rotating by a turns a wall lying at angle w to w - a, so the walls meet at base + quarter turns */
      var a = base + q * 90, c = centre(B, a), mx = cA[0] - c[0], mz = cA[1] - c[1];
      for (var dx = -1.2; dx <= 1.21; dx += 0.15) for (var dz = -1.2; dz <= 1.21; dz += 0.15) best.push({ a: a, x: mx + dx, z: mz + dz, s: fitScore(f, B, a, mx + dx, mz + dz, 500) });
    }
    best.sort(function (p, r) { return r.s - p.s; });
    var tops = [];
    best.some(function (p) { if (!tops.some(function (t) { return Math.abs(t.a - p.a) < 1 && Math.hypot(t.x - p.x, t.z - p.z) < 0.35; })) tops.push(p); return tops.length > 7; });
    tops = tops.map(function (p) {
      var cur = { a: p.a, x: p.x, z: p.z, s: fitScore(f, B, p.a, p.x, p.z, 3500) }, st = 0.12, sa = 2;
      while (st > 0.006) {
        var moved = false;
        [[st, 0, 0], [-st, 0, 0], [0, st, 0], [0, -st, 0], [0, 0, sa], [0, 0, -sa]].forEach(function (d) {
          /* turning about the room's middle, not its origin, keeps the shift still */
          var na = cur.a + d[2], nx = cur.x + d[0], nz = cur.z + d[1];
          if (d[2]) { var c0 = centreOf(cur.a), c1 = centreOf(na); nx += c0[0] - c1[0]; nz += c0[1] - c1[1]; }
          var s = fitScore(f, B, na, nx, nz, 3500); if (s > cur.s + 1e-5) { cur = { a: na, x: nx, z: nz, s: s }; moved = true; }
        });
        if (!moved) { st /= 2; sa /= 2; }
      }
      return cur;
    });
    var mid = null;
    function centreOf(a) { if (!mid) mid = centre(B, 0); var r = a * Math.PI / 180, c = Math.cos(r), t = Math.sin(r); return [mid[0] * c + mid[1] * t, -mid[0] * t + mid[1] * c]; }
    tops.sort(function (p, r) { return r.s - p.s; });
    var w = tops[0];
    return { a: ((w.a % 360) + 360) % 360, x: w.x, z: w.z, y: A.floor - B.floor, score: agree(f, B, w) };
  };
  /* the share of the second scan's points that lie within 10 cm of the first */
  function agree(f, s, w) {
    var r = w.a * Math.PI / 180, c = Math.cos(r), t = Math.sin(r), good = 0, seen = 0;
    for (var i = 0; i < s.n; i++) {
      var b = band(s.p[i * 3 + 1]); if (b < 0) continue; seen++;
      var x = s.p[i * 3], z = s.p[i * 3 + 2], u = Math.floor((x * c + z * t + w.x - f.x0) / CELL), v = Math.floor((-x * t + z * c + w.z - f.z0) / CELL);
      if (u >= 0 && v >= 0 && u < f.W && v < f.H && f.g[b][v * f.W + u] <= 2) good++;
    }
    return seen ? good / seen : 0;
  }
  /* Two walks guess the size from the phone's height, so one scan is often a few percent bigger than the other. -> alignRooms'
     answer + k: what to multiply the second scan by. k stays 1 unless another size clearly fits better. */
  LS.fitRooms = function (posA, kA, posB, kB) {
    var one = LS.alignRooms(posA, kA, posB, kB), best = one; one.k = 1;
    if (one.score > 0.93) return one;
    function box(s, a) {
      var g = a * Math.PI / 180, c = Math.cos(g), t = Math.sin(g), xs = [], zs = [], ys = [], by = function (p, q) { return p - q; };
      for (var i = 0; i < s.n; i++) { xs.push(s.p[i * 3] * c + s.p[i * 3 + 2] * t); zs.push(-s.p[i * 3] * t + s.p[i * 3 + 2] * c); ys.push(s.p[i * 3 + 1]); }
      return [xs, zs, ys].map(function (v) { v.sort(by); return pct(v, 0.985) - pct(v, 0.015); });
    }
    var A = box(sample(posA, kA, 9000), 0), B = box(sample(posB, kB, 9000), one.a), tried = {};
    function attempt(k) {
      k = Math.round(k * 200) / 200; if (k < 0.75 || k > 1.33 || tried[k] || k === 1) return; tried[k] = 1;
      var w = LS.alignRooms(posA, kA, posB, kB * k); w.k = k; if (w.score > best.score) best = w;
    }
    /* the room turned a quarter would swap the sides, so each side is compared with both */
    var ks = [A[2] / B[2], A[0] / B[0], A[1] / B[1]]; ks.forEach(attempt);
    [0.95, 1.05].forEach(function (f) { attempt(f); });
    if (best.k !== 1) { var c = best.k; [-0.03, -0.015, 0.015, 0.03].forEach(function (d) { attempt(c + d); }); c = best.k; attempt(c - 0.005); attempt(c + 0.005); }
    return best.score > one.score + 0.05 ? best : one;
  };
  LS.alignScore = function (posA, kA, posB, kB, al) { var A = sample(posA, kA, 26000), B = sample(posB, kB * (al.k || 1), 14000); return agree(field(A), B, al); };

  /* pa, pb: points already in the same frame, in metres. -> {newPts: Uint16Array over pb (0, or the id of its change), gonePts: over pa, list: [...]} */
  LS.findChanges = function (pa, pb, tol) {
    var mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9], i, k;
    [pa, pb].forEach(function (p) { for (i = 0; i < p.length; i++) { k = i % 3; if (p[i] < mn[k]) mn[k] = p[i]; if (p[i] > mx[k]) mx[k] = p[i]; } });
    var cell = Math.max(0.05, tol / 3), D, r = Math.max(1, Math.round(tol / cell));
    for (;;) { D = [0, 1, 2].map(function (q) { return Math.ceil((mx[q] - mn[q]) / cell) + 1 + 2 * r; }); if (D[0] * D[1] * D[2] < 9e6) break; cell *= 1.3; r = Math.max(1, Math.round(tol / cell)); }
    function at(p, i) { return (Math.floor((p[i] - mn[0]) / cell) + r) + D[0] * ((Math.floor((p[i + 1] - mn[1]) / cell) + r) + D[1] * (Math.floor((p[i + 2] - mn[2]) / cell) + r)); }
    /* 1 for points on something, 0 for strays floating alone in the room: grown to a box, one stray would hide a chair */
    function firm(p) {
      var S = 0.16, vox = new Map(), near = new Map(), keys = new Float64Array(p.length / 3), ok = new Uint8Array(p.length / 3), i, key, typical = [];
      for (i = 0; i < p.length; i += 3) { key = 1 + Math.floor((p[i] - mn[0]) / S) + 4096 * (1 + Math.floor((p[i + 1] - mn[1]) / S) + 4096 * (1 + Math.floor((p[i + 2] - mn[2]) / S))); keys[i / 3] = key; vox.set(key, (vox.get(key) || 0) + 1); }
      vox.forEach(function (n) { for (var q = 0; q < n; q += 8) typical.push(n); }); typical.sort(function (x, y) { return x - y; });
      var need = Math.max(3, (typical[typical.length >> 1] || 0) * 0.6);
      vox.forEach(function (n, k0) { for (var x = -1, sum = 0; x < 2; x++) for (var y = -1; y < 2; y++) for (var z = -1; z < 2; z++) sum += vox.get(k0 + x + 4096 * (y + 4096 * z)) || 0; near.set(k0, sum >= need ? 1 : 0); });
      for (i = 0; i < keys.length; i++) ok[i] = near.get(keys[i]);
      return ok;
    }
    function grown(p) {
      var g = new Uint8Array(D[0] * D[1] * D[2]), ok = firm(p);
      for (var i = 0; i < p.length; i += 3) if (ok[i / 3]) g[at(p, i)] = 1;
      [1, D[0], D[0] * D[1]].forEach(function (st, ax) {
        var len = D[ax], o1 = ax === 0 ? D[0] : 1, n1 = ax === 0 ? D[1] : D[0], o2 = ax === 2 ? D[0] : D[0] * D[1], n2 = ax === 2 ? D[1] : D[2], line = new Uint8Array(len);
        for (var a = 0; a < n1; a++) for (var b = 0; b < n2; b++) {
          var s = a * o1 + b * o2, last = -1e9, j;
          for (j = 0; j < len; j++) { if (g[s + j * st]) last = j; line[j] = j - last <= r ? 1 : 0; }
          last = 1e9;
          for (j = len - 1; j >= 0; j--) { if (g[s + j * st]) last = j; if (last - j <= r) line[j] = 1; }
          for (j = 0; j < len; j++) g[s + j * st] = line[j];
        }
      });
      return g;
    }
    var top = mn[1] + (mx[1] - mn[1]) * 0.93, list = [];
    function lumps(p, g, kind) {
      var out = new Uint16Array(p.length / 3), V = 0.16, vox = new Map(), i, key;
      for (i = 0; i < p.length; i += 3) {
        if (p[i + 1] > top || g[at(p, i)]) continue;     /* the ceiling is rarely seen twice the same way */
        key = Math.floor((p[i] - mn[0]) / V) + 4096 * (Math.floor((p[i + 1] - mn[1]) / V) + 4096 * Math.floor((p[i + 2] - mn[2]) / V));
        var v = vox.get(key); if (!v) vox.set(key, v = []); v.push(i);
      }
      var solid = new Map(), dens = Math.max(3, p.length / 3 / 40000);
      vox.forEach(function (v, key) { if (v.length >= dens) solid.set(key, v); });
      var done = new Set();
      solid.forEach(function (v0, start) {
        if (done.has(start)) return;
        var stack = [start], ids = []; done.add(start);
        while (stack.length) {
          key = stack.pop(); ids = ids.concat(solid.get(key));
          for (var dx = -1; dx < 2; dx++) for (var dy = -1; dy < 2; dy++) for (var dz = -1; dz < 2; dz++) { var nk = key + dx + 4096 * (dy + 4096 * dz); if (solid.has(nk) && !done.has(nk)) { done.add(nk); stack.push(nk); } }
        }
        var a = [1e9, 1e9, 1e9], b = [-1e9, -1e9, -1e9];
        ids.forEach(function (i) { for (var q = 0; q < 3; q++) { a[q] = Math.min(a[q], p[i + q]); b[q] = Math.max(b[q], p[i + q]); } });
        var s = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        if (ids.length < dens * 8 || Math.max(s[0], s[1], s[2]) < 0.22 || s[0] + s[1] + s[2] - Math.max(s[0], s[1], s[2]) < 0.14) return;
        var id = list.length + 1; ids.forEach(function (i) { out[i / 3] = id; });
        if (a[1] - mn[1] < tol + 0.12) s[1] = b[1] - mn[1];   /* it stands on the floor: the part within the tolerance counts */
        list.push({ id: id, kind: kind, n: ids.length, w: s[0], h: s[1], d: s[2], up: a[1] - mn[1] < tol + 0.12 ? 0 : a[1] - mn[1], c: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2] });
      });
      return out;
    }
    var gone = lumps(pa, grown(pb), 'gone'), fresh = lumps(pb, grown(pa), 'new');
    list.sort(function (p, q) { return q.n - p.n; });
    return { newPts: fresh, gonePts: gone, list: list.slice(0, 12) };
  };

  /* ================================================================== the view */
  LS.compareRooms = function (viewEl, barEl, pairJson, hooks) {
    var pair = JSON.parse(pairJson), h = { v: null, dead: false, look: 'slide', x: 0.5, tol: 0.15 }, V, T, B = {}, ic = UI.icon;
    hooks = hooks || {};
    var kA = +pair.before.scale_k || 1, kB = +pair.after.scale_k || 1, al = pair.align, found = null, foundFor = '', names = pair.names || [], outs = {};
    h.ready = function () { return !!h.v; };
    h.dispose = function () { h.dead = true; if (h.off) h.off(); if (h.v) { try { h.v.dispose(); } catch (e) { console.error(e); } } h.v = null; };

    if (!LS.webgl()) { viewEl.classList.add('ls-view'); LS.loading(viewEl).error('This browser can\'t show 3D (WebGL is off).'); return h; }
    var load = LS.loading(viewEl, 'Loading both rooms'), got = [0, 0], tot = [0, 0];
    function prog(i) { return function (g, t) { got[i] = g; tot[i] = t; load.progress(got[0] + got[1], tot[0] && tot[1] ? tot[0] + tot[1] : 0); }; }
    function file(s) { return s.model && (s.model.cloud || s.model.mesh); }
    Promise.all([LS.loadModel(file(pair.before), prog(0)), LS.loadModel(file(pair.after), prog(1))]).then(function (g) {
      if (h.dead) return;
      load.text('Lining the two rooms up');
      return new Promise(function (go) { setTimeout(go, 40); }).then(function () { if (!h.dead) start(g[0], g[1]); });
    }).catch(function (e) { console.warn('before and after:', e && e.message); load.error(e.message || 'Couldn\'t load these rooms.'); });

    function marksOf(s) { return s.smear || (s.blur && s.blur.marks) || []; }
    function start(ga, gb) {
      T = window.THREE;
      [ga, gb].forEach(function (g) { g.setIndex(null); });
      var auto = !al, r;
      if (auto) { r = LS.fitRooms(ga.attributes.position.array, kA, gb.attributes.position.array, kB); al = { a: r.a, x: r.x, z: r.z, y: r.y, k: r.k }; h.score = r.score; }
      else h.score = LS.alignScore(ga.attributes.position.array, kA, gb.attributes.position.array, kB, al);
      h.auto = auto;
      V = h.v = new LS.Viewer(viewEl, { path: pair.before.path, background: getComputedStyle(document.documentElement).getPropertyValue('--c-stage').trim() || '#2a231e' });
      V.setModel(ga, null); V.setScale(kA); V.blur(marksOf(pair.before));
      if (!gb.attributes.color) { var c = new Float32Array(gb.attributes.position.count * 3).fill(0.6); gb.setAttribute('color', new T.BufferAttribute(c, 3)); }
      LS.smearColours(gb, marksOf(pair.after));   /* what the owner blurred stays out of this view and its sheet too */
      B.geom = gb; B.photo = gb.attributes.color.array.slice(); B.mat = V.layers.points.obj.material.clone(); B.mat.clippingPlanes = [V.clip];
      B.obj = new T.Points(gb, B.mat); B.group = new T.Group(); B.group.add(B.obj); B.group.visible = false; V.scene.add(B.group);
      B.gone = new T.Points(new T.BufferGeometry(), B.mat.clone()); B.gone.material.clippingPlanes = [V.clip]; B.gone.visible = false; V.scene.add(B.gone);
      put(); V.paint = paint; V.fit();
      V.grid.visible = true;
      parts(); bar(); setLook('slide'); load.done();
      if (hooks.ready) hooks.ready(JSON.stringify({ score: h.score, auto: h.auto, k: al.k || 1 }));
    }
    function put() {
      B.group.rotation.y = al.a * Math.PI / 180; B.group.scale.setScalar(kB * (al.k || 1) / kA); B.group.position.set(al.x / kA, al.y / kA, al.z / kA);
      B.group.updateMatrixWorld(true); if (V) V.needs = true;
    }

    /* ---- drawing: the same camera for both rooms */
    function only(a, b, gone) { V.group.visible = a; B.group.visible = b; B.gone.visible = !!gone; }
    function pass(x, y, w, hh) { V.renderer.setViewport(x, y, w, hh); V.renderer.setScissor(x, y, w, hh); V.renderer.render(V.scene, V.active); }
    function paint() {
      var R = V.renderer, s = R.getSize(new T.Vector2()), w = s.x, hh = s.y, m = V.layers.points.obj.material;
      [B.mat, B.gone.material].forEach(function (q) { if (q.sizeAttenuation !== m.sizeAttenuation) { q.sizeAttenuation = m.sizeAttenuation; q.needsUpdate = true; } });
      B.mat.size = m.size; B.gone.material.size = m.size * 1.25;     /* sizes are in world units, as V's */
      R.setScissorTest(true);
      if (h.look === 'slide') {
        var x = Math.round(w * h.x);
        R.setViewport(0, 0, w, hh); only(true, false); R.setScissor(0, 0, x, hh); R.render(V.scene, V.active);
        only(false, true); R.setScissor(x, 0, w - x, hh); R.render(V.scene, V.active);
      } else if (h.look === 'side') {
        var tall = w < 600, ow = tall ? w : Math.floor(w / 2) - 1, oh = tall ? Math.floor(hh / 2) - 1 : hh, o = V.ortho, keep = [V.camera.aspect, o.left, o.right];
        V.camera.aspect = ow / oh; V.camera.updateProjectionMatrix();
        var half = (o.right - o.left) / 2, up = (o.top - o.bottom) / 2, f = Math.max(1, (tall ? 1 : half / (up * ow / oh)));
        o.left = -up * f * ow / oh; o.right = up * f * ow / oh; o.top = up * f; o.bottom = -up * f; o.updateProjectionMatrix();
        only(true, false); pass(0, tall ? hh - oh : 0, ow, oh); only(false, true); pass(w - ow, 0, ow, oh);
        V.camera.aspect = keep[0]; V.camera.updateProjectionMatrix(); o.left = keep[1]; o.right = keep[2]; o.top = up; o.bottom = -up; o.updateProjectionMatrix();
      } else { R.setViewport(0, 0, w, hh); R.setScissor(0, 0, w, hh); only(h.look === 'align' || h.look === 'before', h.look !== 'before', h.look === 'change'); R.render(V.scene, V.active); }
      R.setScissorTest(false); R.setViewport(0, 0, w, hh); V.group.visible = true;
    }

    /* ---- the line, and the Before / After tags */
    function parts() {
      var d = document.createElement('div'); d.className = 'cm-parts';
      d.innerHTML = '<span class="cm-tag a">Before</span><span class="cm-tag b">After</span><div class="cm-line"><i></i></div>' +
        '<input type="range" min="2" max="98" step="0.5" value="50" class="cm-range" aria-label="Move the line between before and after">';
      viewEl.appendChild(d); h.parts = d;
      var line = d.querySelector('.cm-line'), range = d.querySelector('.cm-range'), on = null;
      function set(x) { h.x = Math.max(0.02, Math.min(0.98, x)); line.style.left = h.x * 100 + '%'; range.value = h.x * 100; V.needs = true; }
      line.addEventListener('pointerdown', function (e) { on = e.pointerId; line.setPointerCapture(on); e.preventDefault(); e.stopPropagation(); });
      line.addEventListener('pointermove', function (e) { if (e.pointerId === on) { var r = viewEl.getBoundingClientRect(); set((e.clientX - r.left) / r.width); } });
      ['pointerup', 'pointercancel'].forEach(function (n) { line.addEventListener(n, function () { on = null; }); });
      range.addEventListener('input', function () { set(range.value / 100); });
      set(0.5); h.setLine = set;
    }

    /* ---- what changed */
    function world() {   /* both rooms' points in the first room's frame, in metres */
      var a = V.layers.points.geom.attributes.position.array, b = B.geom.attributes.position.array, pa = new Float32Array(a.length), pb = new Float32Array(b.length), i;
      for (i = 0; i < a.length; i++) pa[i] = a[i] * kA;
      var r = al.a * Math.PI / 180, c = Math.cos(r), t = Math.sin(r), kk = kB * (al.k || 1);
      for (i = 0; i < b.length; i += 3) { pb[i] = (b[i] * c + b[i + 2] * t) * kk + al.x; pb[i + 1] = b[i + 1] * kk + al.y; pb[i + 2] = (-b[i] * t + b[i + 2] * c) * kk + al.z; }
      return [pa, pb];
    }
    function changes() {
      var key = [al.k, al.a, al.x, al.z, al.y, h.tol].join('|');
      if (key !== foundFor) {
        var w = world(); found = LS.findChanges(w[0], w[1], h.tol); foundFor = key;
        known();
      }
      var c = B.geom.attributes.color.array, p = B.photo;
      for (var i = 0; i < found.newPts.length; i++) {
        if (found.newPts[i] && !outs[found.newPts[i]]) { c[i * 3] = NEW[0]; c[i * 3 + 1] = NEW[1]; c[i * 3 + 2] = NEW[2]; continue; }
        var l = 0.05 + 0.42 * (0.3 * p[i * 3] + 0.59 * p[i * 3 + 1] + 0.11 * p[i * 3 + 2]); c[i * 3] = l; c[i * 3 + 1] = l * 0.95; c[i * 3 + 2] = l * 0.88;
      }
      B.geom.attributes.color.needsUpdate = true;
    }
    /* the owner's own words for a change, and the ones they left out: kept by place, as the numbers move with the limit */
    function known() {
      var used = [];
      found.list.forEach(function (f) {
        var best = null, d = 0.5;
        names.forEach(function (e) { var q = e.kind === f.kind && used.indexOf(e) < 0 ? Math.hypot(e.c[0] - f.c[0], e.c[1] - f.c[1], e.c[2] - f.c[2]) : 9; if (q < d) { d = q; best = e; } });
        f.entry = best; if (best) used.push(best);
      });
      sorted();
    }
    function sorted() {
      function out(f) { return !!(f.entry && f.entry.out); }
      found.list.sort(function (p, q) { return out(p) - out(q) || q.n - p.n; });
      outs = {}; found.list.forEach(function (f) { if (out(f)) outs[f.id] = 1; });
      var gp = [], gc = [], pos = V.layers.points.geom.attributes.position.array;
      for (var i = 0; i < found.gonePts.length; i++) if (found.gonePts[i] && !outs[found.gonePts[i]]) { gp.push(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]); gc.push(GONE[0], GONE[1], GONE[2]); }
        B.gone.geometry.dispose(); B.gone.geometry = new T.BufferGeometry();
        B.gone.geometry.setAttribute('position', new T.Float32BufferAttribute(gp, 3)); B.gone.geometry.setAttribute('color', new T.Float32BufferAttribute(gc, 3));
      if (hooks.changes) hooks.changes(JSON.stringify(found.list.map(plain)));
    }
    function plain(f) { var e = f.entry || {}; return { kind: f.kind, w: f.w, d: f.d, h: f.h, up: f.up, name: e.name || '', out: !!e.out }; }
    function kept() { return found.list.filter(function (f) { return !outs[f.id]; }); }
    /* give change i a name, or leave it out (out = true). Returns all names as JSON, to save with the pair */
    h.name = function (i, name, out) {
      var f = found && found.list[i]; if (!f) return '';
      var was = !!(f.entry && f.entry.out), at = names.indexOf(f.entry);
      if (!f.entry) f.entry = { kind: f.kind, c: f.c.map(function (x) { return Math.round(x * 100) / 100; }) };
      f.entry.name = name; f.entry.out = !!out;
      if (name || out) { if (at < 0) names.push(f.entry); } else { if (at >= 0) names.splice(at, 1); f.entry = null; }
      if (was !== !!out) sorted();
      if (h.look === 'change') setLook('change');
      return JSON.stringify(names);
    };
    function tags(on) {
      (h.marks || []).forEach(function (m) { m.remove(); }); h.marks = [];
      V.setPins(on && found ? kept().map(function (f, i) { return { p: f.c.map(function (x) { return x / kA; }), label: (i + 1) + ' ' + ((f.entry && f.entry.name) || (f.kind === 'new' ? 'New' : 'Gone')), color: f.kind === 'new' ? 'brand' : 'ink' }; }) : [], null);
      V.pins.forEach(function (p, i) { p.el.classList.add('cm-' + found.list[i].kind); });
    }
    function photo() { B.geom.attributes.color.array.set(B.photo); B.geom.attributes.color.needsUpdate = true; }
    function tint(on) {
      if (!on) { V.setColor(V.state.color); return; }
      var a = V.layers.points.geom.attributes.color, i;
      for (i = 0; i < a.count; i++) { a.array[i * 3] = GONE[0]; a.array[i * 3 + 1] = GONE[1]; a.array[i * 3 + 2] = GONE[2]; } a.needsUpdate = true;
      var b = B.geom.attributes.color; for (i = 0; i < b.count; i++) { b.array[i * 3] = NEW[0]; b.array[i * 3 + 1] = NEW[1]; b.array[i * 3 + 2] = NEW[2]; } b.needsUpdate = true;
    }

    function setLook(k) {
      var was = h.look; h.look = k;
      if (was === 'align' && k !== 'align') { tint(false); V.setMode('orbit'); }
      if (k === 'change') changes(); else if (k !== 'align') photo();
      tags(k === 'change');
      viewEl.setAttribute('data-look', k); barEl.setAttribute('data-look', k);
      barEl.querySelectorAll('[data-look-b]').forEach(function (b) { var on = b.getAttribute('data-look-b') === k; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
      marks(); V.resize(); V.needs = true;
      if (hooks.look) hooks.look(k);
    }
    function marks() { barEl.querySelectorAll('[data-mode]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === V.state.mode); }); }
    h.look_ = setLook;

    function bar() {
      barEl.innerHTML = '<div class="ls-bar cm-bar">' +
        '<div class="ui-seg" role="group" aria-label="Compare"><button data-look-b="slide">' + ic('sliders') + 'Slider</button><button data-look-b="side">' + ic('layers') + 'Side by side</button>' +
        '<button data-look-b="change">' + ic('sparkle') + 'What changed</button></div><span class="grow"></span>' +
        '<div class="ui-seg cm-modes" role="group" aria-label="View"><button data-mode="orbit" class="on" title="Orbit">' + ic('cube') + '<span class="lbl">Orbit</span></button><button data-mode="walk" title="Walk through both at eye height">' + ic('walk') + '<span class="lbl">Walk</span></button>' +
        '<button data-mode="plan" title="From above">' + ic('plan') + '<span class="lbl">Plan</span></button></div>' +
        '<button class="ui-btn sm" data-lineup title="Move the second scan by hand">' + ic('move') + 'Line up</button>' +
        '<button class="ui-btn sm icon" data-shot title="Save a picture" aria-label="Save a picture">' + ic('image') + '</button></div>' +
        '<div class="cm-tol"><label>Ignore differences under <b data-tolv>15 cm</b><input type="range" min="6" max="40" step="1" value="15" data-tol></label>' +
        '<span class="cm-key"><i class="n"></i>New</span><span class="cm-key"><i class="g"></i>Gone</span></div>' +
        '<div class="cm-line-up"><p>Blue is before, orange is after. Drag the orange room until the walls meet.</p><div class="ui-row">' +
        '<button class="ui-btn sm" data-t="-90">Turn 90° left</button><button class="ui-btn sm" data-t="-1">1° left</button><button class="ui-btn sm" data-t="1">1° right</button><button class="ui-btn sm" data-t="90">Turn 90° right</button>' +
        ['Left:-0.05:0', 'Right:0.05:0', 'Up:0:-0.05', 'Down:0:0.05'].map(function (s) { var p = s.split(':'); return '<button class="ui-btn sm" data-n="' + p[1] + ',' + p[2] + '">' + p[0] + ' 5 cm</button>'; }).join('') +
        '<button class="ui-btn sm" data-k="0.99">1% smaller</button><button class="ui-btn sm" data-k="1.01">1% bigger</button><button class="ui-btn sm" data-auto>' + ic('refresh') + 'Automatic</button><span class="grow"></span><button class="ui-btn sm ghost" data-cancel>Cancel</button><button class="ui-btn sm primary" data-save>' + (pair.can_edit ? 'Save' : 'Done') + '</button></div></div>';
      barEl.onclick = function (e) {
        var b = e.target.closest('button'); if (!b || !h.v) return;
        var g = function (n) { return b.getAttribute(n); };
        if (g('data-look-b')) setLook(g('data-look-b'));
        else if (g('data-mode')) { V.setMode(g('data-mode')); marks(); if (h.look === 'side') V.needs = true; }
        else if (b.hasAttribute('data-lineup')) lineup();
        else if (g('data-t')) turnBy(-g('data-t'));
        else if (g('data-n')) { var n = g('data-n').split(','); al.x += +n[0]; al.z += +n[1]; put(); }
        else if (g('data-k')) { al.k = Math.max(0.7, Math.min(1.4, (al.k || 1) * g('data-k'))); put(); }
        else if (b.hasAttribute('data-auto')) { var r = LS.fitRooms(V.layers.points.geom.attributes.position.array, kA, B.geom.attributes.position.array, kB); al = { a: r.a, x: r.x, z: r.z, y: r.y, k: r.k }; put(); }
        else if (b.hasAttribute('data-cancel')) { al = h.keep; put(); setLook('slide'); }
        else if (b.hasAttribute('data-save')) {
          h.score = LS.alignScore(V.layers.points.geom.attributes.position.array, kA, B.geom.attributes.position.array, kB, al); setLook('slide');
          if (hooks.ready) hooks.ready(JSON.stringify({ score: h.score, auto: false, k: al.k || 1 }));
          if (pair.can_edit && hooks.align) hooks.align(JSON.stringify(al));
        } else if (b.hasAttribute('data-shot')) shot();
      };
      var tol = barEl.querySelector('[data-tol]'), tv = barEl.querySelector('[data-tolv]'), tm;
      function say() { tv.textContent = LS.fmtLen(h.tol); }
      tol.addEventListener('input', function () { h.tol = tol.value / 100; say(); clearTimeout(tm); tm = setTimeout(function () { if (h.v && h.look === 'change') setLook('change'); }, 250); });
      say(); h.off = LS.onUnits(say);
    }
    function turnBy(deg) {   /* about the middle of the first room */
      var c = V.box.getCenter(new T.Vector3()), mx = c.x * kA, mz = c.z * kA, r = deg * Math.PI / 180, x = al.x - mx, z = al.z - mz;
      al = { a: ((al.a + deg) % 360 + 360) % 360, x: x * Math.cos(r) + z * Math.sin(r) + mx, z: -x * Math.sin(r) + z * Math.cos(r) + mz, y: al.y, k: al.k || 1 }; put();
    }
    function lineup() {
      h.keep = al; al = { a: al.a, x: al.x, z: al.z, y: al.y, k: al.k || 1 };
      setLook('align'); tint(true); V.setMode('plan'); V.hint(''); marks();
      if (h.hands) return; h.hands = true;
      var d = null, cv = V.renderer.domElement;
      viewEl.addEventListener('pointerdown', function (e) { if (h.look === 'align' && e.target === cv) { var p = V._floorPoint(e.clientX, e.clientY); if (p) { d = { id: e.pointerId, x: p.x, z: p.z }; e.stopPropagation(); } } }, true);
      window.addEventListener('pointermove', function (e) { if (!d || d.id !== e.pointerId || !h.v) return; var p = V._floorPoint(e.clientX, e.clientY); al.x += (p.x - d.x) * kA; al.z += (p.z - d.z) * kA; d.x = p.x; d.z = p.z; put(); });
      ['pointerup', 'pointercancel'].forEach(function (n) { window.addEventListener(n, function () { d = null; }); });
    }
    /* the numbered list on the page: turn the view to change i */
    h.show = function (i) {
      if (!h.v || !found || !found.list[i]) return;
      if (h.look !== 'change') setLook('change');
      if (V.state.mode !== 'orbit') { V.setMode('orbit'); marks(); }
      V.setCut(found.list[i].c[1] / kA < V.box.min.y + V.height * 0.75);   /* a ceiling lamp: bring back the part that is cut away */
      var f = found.list[i], c = f.c.map(function (x) { return x / kA; }), far = Math.max(f.w, f.h, f.d, 0.6) / kA * 2.4 + 0.6 / kA, to = V.camera.position.clone().sub(V.controls.target).normalize();
      V.controls.target.set(c[0], c[1], c[2]); to.y = Math.max(to.y, 0.55); to.normalize(); V.camera.position.set(c[0], c[1], c[2]).addScaledVector(to, far); V.controls.update(); V.needs = true;
      V.pins.forEach(function (p, j) { p.el.classList.toggle('cm-on', j === i); });
    };
    /* three pictures from the same corner for the printed sheet (LS.compareSheet), as JSON: before, after, changed (numbered
       where the changes are: at = [x, y] between 0 and 1), and the list of changes */
    h.pictures = function () {
      if (!h.v) return '';
      var was = h.look, mode = V.state.mode, cam = V.camera, pos = cam.position.clone(), aim = V.controls.target.clone(), out = {}, grid = V.grid.visible;
      if (was === 'align') { al = h.keep; put(); }
      setLook('slide'); if (mode !== 'orbit') V.setMode('orbit');
      function pic(look, w, hh) {
        cam.aspect = w / hh; V.fit(); h.look = look;
        var s = V.camera.position.clone().sub(V.controls.target).multiplyScalar(0.86), aimAt = V.controls.target.clone(); aimAt.y -= V.height * 0.22; cam.position.copy(aimAt).add(s); cam.lookAt(aimAt); cam.updateMatrixWorld(true);
        if (look === 'change') out.at = kept().map(function (f) { var p = new T.Vector3(f.c[0] / kA, f.c[1] / kA, f.c[2] / kA).project(cam); return [(p.x + 1) / 2, (1 - p.y) / 2]; });
        return V.snapshot(w, hh, false);
      }
      V.grid.visible = false; var bg = V.scene.background; V.scene.background = new T.Color('#e4dbce');   /* paper: a page of black is a waste of ink */
      out.before = pic('before', 1160, 860); out.after = pic('after', 1160, 860);
      changes(); out.changed = pic('change', 1760, 920);
      out.list = kept().map(plain); out.tol = h.tol; out.score = h.score;
      V.grid.visible = grid; V.scene.background = bg; V.setMode(mode);
      if (mode === 'orbit') { cam.position.copy(pos); V.controls.target.copy(aim); V.controls.update(); }
      setLook(was === 'align' ? 'slide' : was);
      return JSON.stringify(out);
    };
    function shot() {
      var side = h.look === 'side', im = new Image();
      im.onload = function () {
        var c = document.createElement('canvas'); c.width = im.width; c.height = im.height; var g = c.getContext('2d'); g.drawImage(im, 0, 0);
        function tag(t, x, y, right) { g.font = '600 26px "Work Sans", sans-serif'; var w = g.measureText(t).width + 28; g.fillStyle = 'rgba(42,35,30,.85)'; g.fillRect(right ? x - w : x, y, w, 44); g.fillStyle = '#fff'; g.textBaseline = 'middle'; g.fillText(t, (right ? x - w : x) + 14, y + 23); }
        function day(s) { return s.created ? ' · ' + s.created.slice(0, 10) : ''; }
        if (h.look === 'change') tag('Orange: new. Blue: gone. Phone scans, a few centimetres off.', 20, 20);
        else { tag('Before' + day(pair.before), 20, 20); tag('After' + day(pair.after), im.width - 20, 20, true); }
        if (h.look === 'slide') { g.fillStyle = '#fff'; g.fillRect(im.width * h.x - 1.5, 0, 3, im.height); }
        var a = document.createElement('a'); a.href = c.toDataURL('image/jpeg', 0.9); a.download = 'before-and-after.jpg'; a.click(); UI.toast('Picture saved', 'ok');
      };
      im.src = V.snapshot(side ? 1800 : 1600, 1000, false);
    }
    h.debug = function () { return { score: h.score, align: al, look: h.look, list: found && found.list }; };
    LS.lastCompare = h;
    return h;
  };
})();
