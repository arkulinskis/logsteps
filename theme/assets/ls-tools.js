/* ls-tools.js: what sits around the 3D view since New Dawn round 2.

   How exact is a length?   LS.tol(metres, source) -> metres; LS.fmtPm(metres, source) -> "2.14 m ± 6 cm". Our own estimate, by where
                            the room's scale comes from (scan.scale_source). Not a promise.
   The way in               LS.wayIn(jsonBox, jsonDoors, k, source) -> json {verdict, doors: [{verdict, how, text}]}: does a box go through
                            each doorway, hallway and hallway corner, standing, on its side, on its end or tilted?
   Blurred spots            Viewer.blur(marks): colours inside a ball smeared into flat patches, the same way server_code/Privacy.py does
                            it for visitors. Viewer.showMarks(marks) draws the balls (privacy page).
   Doorways                 Viewer.setDoors(doors): a line on the floor with its name and width.
   Pictures of a room       Viewer.shoot(w, h) (this view, nothing drawn on top), Viewer.goodViews(n) (n views worth a picture).
   How long will it take    LS.estimateText(estimate) -> sentences, from server_code/Estimates.py.
   Files                    LS.zip([{name, data}]), LS.saveBlob, LS.shrink(file, side, bytes), LS.readFile(input, bytes). */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {};

  /* ------------------------------------------------------------------ how exact is a length */
  var TOL = { demo: [0.01, 0], phone: [0.02, 0.02], calibrated: [0.02, 0.02], import: [0.02, 0.02], height: [0.02, 0.05], estimated: [0.02, 0.08], tape: [0.01, 0] };
  LS.tol = function (m, src) { var t = TOL[src] || TOL.estimated; return t[0] + Math.abs(+m || 0) * t[1]; };
  LS.fmtTol = function (t) { return '± ' + (LS.units === 'ft' ? LS.ftIn(Math.max(0.0127, t)) : t >= 1 ? t.toFixed(1) + ' m' : Math.max(1, Math.ceil(t * 100 - 1e-6)) + ' cm'); };
  LS.fmtPm = function (m, src) { return LS.fmtLen(m) + ' ' + LS.fmtTol(LS.tol(m, src)); };

  /* ------------------------------------------------------------------ the way in */
  /* does a p x q rectangle go through a W x H opening? 1 = straight, 2 = tilted (Carver's rule for a box in a box), 0 = no */
  function through(p, q, W, H) {
    var a = Math.max(p, q), b = Math.min(p, q), A = Math.max(W, H), B = Math.min(W, H);
    if ((p <= W && q <= H)) return 1;
    if (a <= A && b <= B) return 1;
    if (a > A && b <= B && B >= (2 * a * b * A + (a * a - b * b) * Math.sqrt(Math.max(0, a * a + b * b - A * A))) / (a * a + b * b)) return 2;
    return 0;
  }
  /* the longest piece of thickness t that turns the corner from a hallway a wide into one b wide */
  LS.cornerMax = function (a, b, t) {
    if (t > Math.min(a, b)) return 0;
    var best = Infinity;
    for (var d = 1; d < 90; d += 0.5) { var r = d * Math.PI / 180, s = Math.sin(r), c = Math.cos(r); best = Math.min(best, (a * c + b * s - t) / (s * c)); }
    return best;
  };
  function turns(L, T, a, b) {
    if (L < T) { var x = L; L = T; T = x; }
    if ((T <= a && L <= b) || (L <= a && T <= b)) return 1;   /* no turning needed: along the first, sideways into the second */
    return L <= LS.cornerMax(a, b, T) ? 1 : 0;
  }
  function passes(box, d, W, H, W2) {
    var w = box.w, dp = box.d, h = box.h, any = H == null, i, r;
    var ways = [['standing up', w, dp, h], ['on its side', h, dp, w], ['on its end', w, h, dp]];
    if (d.kind === 'turn') {
      for (i = 0; i < 3; i++) if ((any || ways[i][3] <= H) && turns(ways[i][1], ways[i][2], W, W2)) return ways[i][0];
      return '';
    }
    /* the side that leads: the box goes in along its longer footprint side, so width x height of the opening meet the other two */
    for (i = 0; i < 3; i++) {
      var foot = Math.min(ways[i][1], ways[i][2]);
      if (foot <= W && (any || ways[i][3] <= H)) return ways[i][0];
    }
    if (any) return '';
    var pairs = [[w, h], [dp, h], [w, dp]];
    for (i = 0; i < 3; i++) { r = through(pairs[i][0], pairs[i][1], W, H); if (r === 2) return 'tilted in the opening'; }
    return '';
  }
  LS.doorWidth = function (d, k, src) {   /* [metres, may be off by] */
    if (d.w) return [d.w, LS.tol(d.w, 'tape')];
    if (!d.a || !d.b) return [0, 0];
    var m = Math.hypot(d.a[0] - d.b[0], d.a[2] - d.b[2]) * (k || 1);
    return [m, LS.tol(m, src)];
  };
  LS.wayIn = function (boxJson, doorsJson, k, src) {
    var box = JSON.parse(boxJson), rank = { ok: 0, tight: 1, no: 2 }, worst = 'ok';
    var list = JSON.parse(doorsJson || '[]').map(function (d) {
      var w = LS.doorWidth(d, k, src), H = d.h || null, tt = 0.01, name = d.label || (d.kind === 'door' ? 'Doorway' : d.kind === 'hall' ? 'Hallway' : 'Hallway corner');
      var sure = passes(box, d, w[0] - w[1], H && H - tt, d.w2 && d.w2 - tt), maybe = sure || passes(box, d, w[0] + w[1], H && H + tt, d.w2 && d.w2 + tt);
      var v = sure ? 'ok' : maybe ? 'tight' : 'no', size = LS.fmtLen(w[0]) + (d.w ? '' : ' ' + LS.fmtTol(w[1])) + (d.kind === 'turn' ? ' into ' + LS.fmtLen(d.w2) : '') + ' wide' + (H ? ', ' + LS.fmtLen(H) + ' high' : '');
      if (rank[v] > rank[worst]) worst = v;
      return { id: d.id, name: name, size: size, verdict: v, how: sure || maybe,
               text: v === 'ok' ? 'Goes through ' + sure + (H ? '' : ' (type the height to check that too)') : v === 'tight' ? 'Tight: measure this one by hand. It may go through ' + maybe : 'Too big, whichever way you turn it' };
    });
    return JSON.stringify({ verdict: list.length ? worst : '', doors: list });
  };

  /* ------------------------------------------------------------------ how long will it take */
  function mins(ms) { return ms / 60000; }
  function range(r) {
    var a = mins(r[0]), b = mins(r[1]);
    if (b < 1) return 'less than a minute';
    if (b > 100) return Math.max(1, Math.round(a / 60)) + ' to ' + Math.ceil(b / 60) + ' hours';
    a = Math.max(1, Math.floor(a)); b = Math.ceil(b);
    return a === b ? 'about ' + UI.plural(a, 'minute') : a + ' to ' + b + ' minutes';
  }
  LS.estimateText = function (e) {
    e = typeof e === 'string' ? JSON.parse(e) : e;
    if (!e) return '';
    var ahead = e.ahead ? UI.plural(e.ahead, 'scan') + (e.ahead === 1 ? ' goes' : ' go') + ' before yours' + (e.wait ? ', which takes ' + range(e.wait) : '') + '. ' : e.online ? 'Nobody is waiting before you. ' : '';
    var own = e.own ? (e.online ? 'Your room then takes ' : 'Once it is on, your room takes ') + range(e.own) + ' to compute, going by the last ' + e.jobs + ' scans like it. '
      : 'Not enough data yet to say how long it takes: ' + (e.jobs ? 'only ' + UI.plural(e.jobs, 'scan') + ' like it finished here so far. ' : 'no scan like it has finished here yet. ');
    return (e.online ? '' : 'The scan computer is off right now, and we can\'t say when it is back. Your scan keeps its place. ') + ahead + own + 'It costs you nothing.';
  };

  /* ------------------------------------------------------------------ the viewer: blurred spots, doorways, pictures */
  var V = LS.Viewer.prototype;
  function smeared(p, n, colours, marks) {   /* a copy of the colours (3 a point), flat patches inside every mark */
    var c = colours.slice();
    marks.forEach(function (m) {
      var r2 = m.r * m.r, s = m.r / 1.4, cells = {}, i, q;
      for (i = 0; i < n; i++) {
        var x = p[i * 3] - m.p[0], y = p[i * 3 + 1] - m.p[1], z = p[i * 3 + 2] - m.p[2];
        if (x * x + y * y + z * z > r2) continue;
        q = Math.trunc(x / s) + ',' + Math.trunc(y / s) + ',' + Math.trunc(z / s);
        (cells[q] = cells[q] || []).push(i);
      }
      Object.keys(cells).forEach(function (q) {
        var a = cells[q], t = [0, 0, 0];
        a.forEach(function (i) { for (var k = 0; k < 3; k++) t[k] += c[i * 3 + k]; });
        a.forEach(function (i) { for (var k = 0; k < 3; k++) c[i * 3 + k] = t[k] / a.length; });
      });
    });
    return c;
  }
  LS.smearColours = function (geom, marks) {
    var c = geom.attributes.color; if (!c || !marks.length) return;
    c.array.set(smeared(geom.attributes.position.array, geom.attributes.position.count, c.array, marks)); c.needsUpdate = true;
  };
  V.blur = function (marks) {
    var self = this;
    marks = marks || [];
    Object.keys(self.layers || {}).forEach(function (key) {
      var g = self.layers[key].geom, u = g.userData;
      u.raw = u.raw || u.photo; if (!u.raw) return;
      u.photo = marks.length ? smeared(g.attributes.position.array, g.attributes.position.count, u.raw, marks) : u.raw;
    });
    self.setColor(self.state.color);
  };
  V.showMarks = function (marks, sel) {
    var self = this, T = THREE;
    (self._marks || []).forEach(function (o) { self.helpers.remove(o); o.geometry.dispose(); o.material.dispose(); });
    self._marks = (marks || []).map(function (m) {
      var o = new T.LineSegments(new T.WireframeGeometry(new T.IcosahedronGeometry(m.r, 1)), new T.LineBasicMaterial({ color: m.maybe ? 0xf4d35e : m.id === sel ? 0xffffff : 0xe07a52, depthTest: false }));
      o.position.set(m.p[0], m.p[1], m.p[2]); o.renderOrder = 8; self.helpers.add(o); return o;
    });
    self.needs = true;
  };
  V.setDoors = function (doors) {
    var self = this, T = THREE;
    (self.doors || []).forEach(function (d) { self.helpers.remove(d.line); d.line.geometry.dispose(); d.label.remove(); });
    self.doorList = doors || [];
    self.doors = self.doorList.filter(function (d) { return d.a && d.b; }).map(function (d) {
      var y = self.floorY() + 0.03, a = new T.Vector3(d.a[0], y, d.a[2]), b = new T.Vector3(d.b[0], y, d.b[2]), up = new T.Vector3(0, 0.9 / self.k, 0);
      var line = new T.LineSegments(new T.BufferGeometry().setFromPoints([a, b, a, a.clone().add(up), b, b.clone().add(up)]), new T.LineBasicMaterial({ color: 0x8dbfa6, depthTest: false }));
      line.renderOrder = 9; self.helpers.add(line);
      var el = document.createElement('div'); el.className = 'ls-measure saved ls-door'; self.overlay.appendChild(el);
      return { d: d, line: line, label: el, mid: a.clone().add(b).multiplyScalar(0.5).add(up) };
    });
    self._doorWords(); self.needs = true;
  };
  V._doorWords = function () {
    var self = this;
    (self.doors || []).forEach(function (o) { o.label.textContent = (o.d.label || 'Doorway') + ' · ' + LS.fmtLen(LS.doorWidth(o.d, self.k, self.src)[0]); });
  };
  /* a picture of exactly this camera: no lines, grid, boxes or labels */
  V.shoot = function (w, h, quality) {
    var hide = [this.helpers, this.fitGroup], was = hide.map(function (g) { return g.visible; });
    hide.forEach(function (g) { g.visible = false; });
    var url = this.snapshot(w, h, false, 'image/jpeg', quality);
    hide.forEach(function (g, i) { g.visible = was[i]; });
    return url;
  };
  /* Stand here, look there (file coordinates), eye level. fov in degrees. */
  V.stand = function (p, to, fov) {
    var c = this.camera;
    if (this.state.mode !== 'walk') this.setMode('walk');
    this.hint('');
    c.position.set(p[0], p[1], p[2]); c.fov = fov || 55; c.updateProjectionMatrix();
    var d = [to[0] - p[0], to[1] - p[1], to[2] - p[2]];
    this.walk.yaw = Math.atan2(-d[0], -d[2]); this.walk.pitch = Math.atan2(d[1], Math.hypot(d[0], d[2]));
    this.setPointSize(1.7); this._applyLook();
  };
  /* n places worth a picture: from the walk and the corners, scored on a tiny render (how much of it is room, how much there is to
     see), spread out so the pictures differ. */
  V.goodViews = function (n) {
    var self = this, b = self.box, c = b.getCenter(new THREE.Vector3()), eye = self.floorY() + 1.5 / self.k, all = [], path = self.opts.path || [], i;
    var sx = (b.max.x - b.min.x), sz = (b.max.z - b.min.z), look = [c.x, self.floorY() + 0.95 / self.k, c.z];
    for (i = 0; i < 12; i++) {
      var a = i / 12 * Math.PI * 2, s = Math.min(sx * 0.4 / Math.max(0.01, Math.abs(Math.cos(a))), sz * 0.4 / Math.max(0.01, Math.abs(Math.sin(a))));
      all.push({ p: [c.x + Math.cos(a) * s, eye, c.z + Math.sin(a) * s], to: look });
    }
    var step = Math.max(1, Math.floor(path.length / 24));
    for (i = 0; i < path.length; i += step) { var e = path[i]; all.push({ p: [e[0], e[1], e[2]], to: [e[0] + e[3] * 2, e[1] + e[4], e[2] + e[5] * 2] }); }
    var W = 72, H = 48, cv = document.createElement('canvas'), x = cv.getContext('2d', { willReadFrequently: true }), bg = self.bg.clone().convertLinearToSRGB();
    cv.width = W; cv.height = H;
    var B = [bg.r * 255, bg.g * 255, bg.b * 255], pos = self.layers[Object.keys(self.layers)[0]].geom.attributes.position, st = Math.max(1, Math.floor(pos.count / 6000));
    all.forEach(function (v) {
      self.stand(v.p, v.to, 68);
      self.snapshot(W, H, false, 'image/jpeg', 0.5, x);
      var d = x.getImageData(0, 0, W, H).data, full = 0, hist = {}, near = 0, j, ahead = [];
      for (j = 0; j < d.length; j += 4) {
        if (Math.abs(d[j] - B[0]) + Math.abs(d[j + 1] - B[1]) + Math.abs(d[j + 2] - B[2]) > 24) full++;
        var key = (d[j] >> 5) * 64 + (d[j + 1] >> 5) * 8 + (d[j + 2] >> 5); hist[key] = (hist[key] || 0) + 1;
      }
      var l = new THREE.Vector3(v.to[0] - v.p[0], v.to[1] - v.p[1], v.to[2] - v.p[2]).normalize();
      for (j = 0; j < pos.count; j += st) {
        var ax = pos.getX(j) - v.p[0], ay = pos.getY(j) - v.p[1], az = pos.getZ(j) - v.p[2], r = Math.hypot(ax, ay, az);
        if (r * self.k < 0.45) near++;
        if (ax * l.x + ay * l.y + az * l.z > r * 0.94) ahead.push(r * self.k);
      }
      /* how far away what you look at is: a wall one metre off makes a poor picture */
      ahead.sort(function (p, q) { return p - q; }); var deep = ahead.length ? ahead[ahead.length >> 2] : 0;
      var ent = 0; Object.keys(hist).forEach(function (q) { var f = hist[q] / (W * H); ent -= f * Math.log(f); });
      v.full = full / (W * H); v.score = v.full * 2 + ent / 3 - Math.min(1.5, near / 60) + Math.min(1, deep / 3.5) * 2.5;
    });
    var out = [];
    while (out.length < n && all.length) {
      all.forEach(function (v) {
        v.s = v.score;
        out.forEach(function (o) {
          var d1 = [v.to[0] - v.p[0], v.to[2] - v.p[2]], d2 = [o.to[0] - o.p[0], o.to[2] - o.p[2]];
          var cos = (d1[0] * d2[0] + d1[1] * d2[1]) / (Math.hypot(d1[0], d1[1]) * Math.hypot(d2[0], d2[1]) || 1), far = Math.hypot(v.p[0] - o.p[0], v.p[2] - o.p[2]) / self.span;
          v.s -= Math.max(0, cos) * Math.max(0, 1 - far * 1.6) * 2;
        });
      });
      all.sort(function (p, q) { return q.s - p.s; }); out.push(all.shift());
    }
    return out;
  };

  /* ------------------------------------------------------------------ files */
  var CRC = null;
  function crc(b) {
    if (!CRC) { CRC = new Uint32Array(256); for (var n = 0; n < 256; n++) { var c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; CRC[n] = c >>> 0; } }
    var r = 0xFFFFFFFF; for (var i = 0; i < b.length; i++) r = CRC[(r ^ b[i]) & 255] ^ (r >>> 8);
    return (r ^ 0xFFFFFFFF) >>> 0;
  }
  LS.bytes = function (data) {   /* data URL or text -> bytes */
    if (data instanceof Uint8Array) return data;
    var m = /^data:[^,]*;base64,/.exec(data);
    if (!m) return new TextEncoder().encode(data);
    var s = atob(data.slice(m[0].length)), b = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) b[i] = s.charCodeAt(i);
    return b;
  };
  /* a plain .zip (stored, not squeezed: pictures don't get smaller) */
  LS.zip = function (files) {
    var parts = [], dir = [], at = 0, now = new Date(), t = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1), d = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
    function head(sig, len, f) { var v = new DataView(new ArrayBuffer(len)); v.setUint32(0, sig, true); f(v); return new Uint8Array(v.buffer); }
    files.forEach(function (f) {
      var nm = new TextEncoder().encode(f.name), b = LS.bytes(f.data), c = crc(b), pos = at;
      function common(v, o) { v.setUint16(o, 20, true); v.setUint16(o + 2, 0x800, true); v.setUint16(o + 4, 0, true); v.setUint16(o + 6, t, true); v.setUint16(o + 8, d, true); v.setUint32(o + 10, c, true); v.setUint32(o + 14, b.length, true); v.setUint32(o + 18, b.length, true); v.setUint16(o + 22, nm.length, true); }
      parts.push(head(0x04034b50, 30, function (v) { common(v, 4); }), nm, b); at += 30 + nm.length + b.length;
      dir.push(head(0x02014b50, 46, function (v) { v.setUint16(4, 20, true); common(v, 6); v.setUint32(42, pos, true); }), nm);
    });
    var size = dir.reduce(function (a, x) { return a + x.length; }, 0);
    return new Blob(parts.concat(dir, head(0x06054b50, 22, function (v) { v.setUint16(8, files.length, true); v.setUint16(10, files.length, true); v.setUint32(12, size, true); v.setUint32(16, at, true); })), { type: 'application/zip' });
  };
  LS.nextFrame = function () { return new Promise(function (go) { requestAnimationFrame(function () { setTimeout(go, 0); }); setTimeout(go, 400); }); };
  LS.saveBlob = function (blob, name) {
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  };
  LS.saveText = function (text, name, type) { LS.saveBlob(new Blob(['\ufeff' + text], { type: (type || 'text/csv') + ';charset=utf-8' }), name); };
  LS.fileName = function (s) { return String(s || 'room').replace(/[^\w\- ]+/g, '').trim() || 'room'; };
  /* a chosen photo as a JPEG data URL no longer than `side` and no bigger than `bytes`; '' when it can't be read */
  LS.shrink = function (input, side, bytes) {
    return new Promise(function (go) {
      var f = input.files && input.files[0]; if (!f) return go('');
      var i = new Image(), u = URL.createObjectURL(f);
      i.onerror = function () { URL.revokeObjectURL(u); go(''); };
      i.onload = function () {
        var c = document.createElement('canvas'), x = c.getContext('2d'), s = Math.min(1, side / Math.max(i.width, i.height)), q = 0.86, d;
        do {
          c.width = Math.max(1, Math.round(i.width * s)); c.height = Math.max(1, Math.round(i.height * s));
          x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(i, 0, 0, c.width, c.height);
          d = c.toDataURL('image/jpeg', q); q -= 0.12; if (q < 0.45) { q = 0.8; s *= 0.7; }
        } while (d.length * 0.75 > bytes && s > 0.05);
        URL.revokeObjectURL(u); go(d);
      };
      i.src = u;
    });
  };
  /* a chosen file as it is: json {name, data} ; {error} when it is too big */
  LS.readFile = function (input, bytes) {
    return new Promise(function (go) {
      var f = input.files && input.files[0]; if (!f) return go('{}');
      if (/^image\//.test(f.type)) return LS.shrink(input, 1600, bytes).then(function (d) { go(JSON.stringify(d ? { name: f.name, data: d } : { error: 'That picture can\'t be read. Use a JPEG, a PNG or a PDF.' })); });
      if (f.size > bytes) return go(JSON.stringify({ error: 'That file is too big. The limit is ' + Math.round(bytes / 1024) + ' KB; a photo of the receipt works too.' }));
      var r = new FileReader(); r.onload = function () { go(JSON.stringify({ name: f.name, data: r.result })); }; r.onerror = function () { go(JSON.stringify({ error: 'That file can\'t be read.' })); }; r.readAsDataURL(f);
    });
  };
})();
