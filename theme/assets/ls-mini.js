/* ls-mini.js: rooms as small 3D models on the drafting table (New Dawn).
   Every room is its "mini" (server_code/Minis.py: about 9,000 points, 80 KB), never the full scan, so a shelf of rooms
   loads like a few photos. The walls nearest to you open up as you turn a room, like a dollhouse.

   LS.roomTable(el, roomsJson, optsJson, hooks) -> handle
     rooms: [{id, title, mini, size [w, d, h] in real metres, scale_k, x, z, a, area}]
     opts.mode "shelf": one room in front to turn, the others behind it (Home). hooks.select(id)
     opts.mode "home":  the rooms at their places in a home (Pages/Place). opts.edit: drag to move, walls snap together.
                        hooks.select(id), hooks.moved(json {id: {x, z, a}})
     handle: select(id), step(-1 | 1), turn(deg), nudge(dx, dz), view("top" | "corner"), spin(deg), zoom(factor),
             join(room a, door a, room b, door b), joined() (json pairs of titles), setRooms(json), picture(w, h) (a data URL from above, for the printed sheet), dispose()
   Built on ND.stage (nd-stage.js): drawing stops off screen; without WebGL the page's own list stays as it is. */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {};
  var cache = {};

  /* mini file -> {n, pos Float32Array, col Uint8Array, min, max} in the file's units */
  LS.parseMini = function (buf) {
    var dv = new DataView(buf);
    if (dv.byteLength < 32 || dv.getUint32(0, false) !== 0x4C534D31) throw new Error('not a small room file');
    var n = dv.getUint32(4, true), mn = [0, 1, 2].map(function (i) { return dv.getFloat32(8 + i * 4, true); });
    var mx = [0, 1, 2].map(function (i) { return dv.getFloat32(20 + i * 4, true); });
    var pos = new Float32Array(n * 3), col = new Uint8Array(n * 3);
    for (var i = 0, o = 32; i < n; i++, o += 9) for (var k = 0; k < 3; k++) {
      pos[i * 3 + k] = mn[k] + dv.getUint16(o + k * 2, true) / 65535 * (mx[k] - mn[k]);
      col[i * 3 + k] = dv.getUint8(o + 6 + k);
    }
    return { n: n, pos: pos, col: col, min: mn, max: mx };
  };
  LS.loadMini = function (url) {
    if (!url) return Promise.reject(new Error('no small copy'));
    if (!cache[url]) cache[url] = LS.fetchBuffer(url).then(LS.parseMini).catch(function (e) { delete cache[url]; throw e; });
    return cache[url];
  };

  /* colours are 0-1 as stored (no linear step), like the points */
  var VERT = 'attribute vec3 tint; varying vec3 vc; uniform float size; uniform float px; uniform vec3 eye; uniform vec3 half3; uniform float lit;' +
    'void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv; gl_PointSize = max(1.5, size * px / -mv.z);' +
    ' float near = 0.0; vec2 e = normalize(eye.xz + vec2(1e-4)); float skin = 0.16;' +
    ' if (position.y > 0.3) { if (e.x > 0.25 && position.x > half3.x - skin) near = 1.0; if (e.x < -0.25 && position.x < -half3.x + skin) near = 1.0;' +
    ' if (e.y > 0.25 && position.z > half3.z - skin) near = 1.0; if (e.y < -0.25 && position.z < -half3.z + skin) near = 1.0; }' +
    ' if (near > 0.5) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);' +
    ' float h = clamp(position.y / max(half3.y, 0.1), 0.0, 1.0); vc = tint * lit * (0.84 + 0.2 * h); }';
  var FRAG = 'varying vec3 vc; void main(){ vec2 d = gl_PointCoord - 0.5; if (dot(d, d) > 0.25) discard; gl_FragColor = vec4(vc, 1.0); }';

  function blob(T) {
    var c = document.createElement('canvas'); c.width = c.height = 128;
    var x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 20, 64, 64, 64);
    g.addColorStop(0, 'rgba(30,18,8,.55)'); g.addColorStop(.6, 'rgba(30,18,8,.22)'); g.addColorStop(1, 'rgba(30,18,8,0)');
    x.fillStyle = g; x.fillRect(0, 0, 128, 128);
    return new T.CanvasTexture(c);
  }

  LS.roomTable = function (el, roomsJson, optsJson, hooks) {
    var rooms = JSON.parse(roomsJson || '[]'), opts = JSON.parse(optsJson || '{}'), home = opts.mode === 'home';
    hooks = hooks || {};
    var h = { items: [], sel: null, dead: false }, ctx = null, T = null, shadowTex = null, table = null, labels = null;
    var yaw = 0.62, tilt = home ? 0.95 : 0.62, dist = 9, goalDist = 9, top = false, mid = { x: 0, z: 0 }, turn = 0.5, goalTurn = 0.5, front = 0;
    var S = function (v) { return Math.max(0.2, +v || 0); };

    function size3(r) { var s = r.size || [3, 3, 2.5]; return [S(s[0]), S(s[1]), S(s[2])]; }
    function quarter(a) { return Math.abs(Math.round((a || 0) / 90)) % 2 === 1; }
    function extent(r) { var s = size3(r); return quarter(r.a) ? [s[1] / 2, s[0] / 2] : [s[0] / 2, s[1] / 2]; }

    /* ---- one room: slab, contact shadow, outline, points */
    function make(r) {
      var g = new T.Group(), s = size3(r), it = { r: r, g: g, s: s, lift: 0, pts: null };
      var slab = new T.Mesh(new T.BoxGeometry(s[0] + 0.18, 0.07, s[1] + 0.18), new T.MeshLambertMaterial({ color: 0xffffff }));
      slab.position.y = 0.035; slab.userData.it = it; g.add(slab); it.slab = slab;
      var edge = new T.LineSegments(new T.EdgesGeometry(slab.geometry), new T.LineBasicMaterial({ color: 0xc2522b }));
      edge.position.copy(slab.position); g.add(edge); it.edge = edge;
      var sh = new T.Mesh(new T.PlaneGeometry(s[0] * 1.45 + 0.6, s[1] * 1.45 + 0.6), new T.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));
      sh.rotation.x = -Math.PI / 2; sh.position.set(0.12, 0.004, 0.16); it.shadow = sh; g.add(sh);
      var hit = new T.Mesh(new T.BoxGeometry(s[0], s[2] * 0.6, s[1]), new T.MeshBasicMaterial({ visible: false }));
      hit.position.y = s[2] * 0.3; hit.userData.it = it; g.add(hit); it.hit = hit;
      ctx.scene.add(g);
      LS.loadMini(r.mini).then(function (m) {
        if (h.dead || !g.parent) return;
        var k = +r.scale_k || 1, geo = new T.BufferGeometry(), n = m.n, p = new Float32Array(n * 3), c = new Float32Array(n * 3);
        var cx = (m.min[0] + m.max[0]) / 2, cz = (m.min[2] + m.max[2]) / 2;
        for (var i = 0; i < n; i++) {
          p[i * 3] = (m.pos[i * 3] - cx) * k; p[i * 3 + 1] = (m.pos[i * 3 + 1] - m.min[1]) * k; p[i * 3 + 2] = (m.pos[i * 3 + 2] - cz) * k;
          for (var q = 0; q < 3; q++) c[i * 3 + q] = m.col[i * 3 + q] / 255;
        }
        geo.setAttribute('position', new T.BufferAttribute(p, 3)); geo.setAttribute('tint', new T.BufferAttribute(c, 3));
        var hx = (m.max[0] - m.min[0]) / 2 * k, hz = (m.max[2] - m.min[2]) / 2 * k, hy = (m.max[1] - m.min[1]) * k;
        var gap = Math.sqrt((4 * hx * hz + 4 * (hx + hz) * hy) / n);
        it.pts = new T.Points(geo, new T.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG,
          uniforms: { size: { value: gap * 1.95 }, px: { value: 400 }, eye: { value: new T.Vector3() }, half3: { value: new T.Vector3(hx, hy, hz) }, lit: { value: 1.06 } } }));
        /* the floor under the points in the floor's own colour, so the gaps between points don't show */
        var fc = [0, 0, 0], fn = 0;
        for (i = 0; i < n; i++) if (p[i * 3 + 1] < 0.12) { fn++; for (q = 0; q < 3; q++) fc[q] += c[i * 3 + q]; }
        if (fn > 20) {
          var fl = new T.Mesh(new T.PlaneGeometry(hx * 2, hz * 2), new T.MeshBasicMaterial({ color: new T.Color(fc[0] / fn, fc[1] / fn, fc[2] / fn) }));
          fl.rotation.x = -Math.PI / 2; fl.position.y = 0.074; g.add(fl);
        }
        it.pts.position.y = 0.075; it.pts.frustumCulled = false; g.add(it.pts);
        it.mid = { x: cx, z: cz, k: k, hx: hx, hz: hz }; doorsOf(it); h.redraw(); if (hooks.loaded) hooks.loaded();
      }).catch(function (e) { console.warn('small room:', e.message); });
      return it;
    }
    /* ---- doorways marked in the scans (Dialogs/WayIn): a bar on the floor; two of them can be put against each other */
    function doorsOf(it) {
      (it.doors || []).forEach(function (d) { if (d.bar) { it.g.remove(d.bar); d.bar.geometry.dispose(); d.bar.material.dispose(); } });
      var m = it.mid; it.doors = [];
      if (!m) return;
      (it.r.doors || []).forEach(function (d) {
        if (d.kind !== 'door' || !d.a || !d.b) return;
        var a = [(d.a[0] - m.x) * m.k, (d.a[2] - m.z) * m.k], b = [(d.b[0] - m.x) * m.k, (d.b[2] - m.z) * m.k], c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        var w = Math.hypot(b[0] - a[0], b[1] - a[1]), n = [-(b[1] - a[1]) / w, (b[0] - a[0]) / w];
        if (n[0] * c[0] + n[1] * c[1] < 0) n = [-n[0], -n[1]];   /* out of the room */
        var bar = new T.Mesh(new T.BoxGeometry(w, 0.05, 0.12), new T.MeshBasicMaterial({ color: 0x4f7f6a }));
        bar.position.set(c[0], 0.11, c[1]); bar.rotation.y = -Math.atan2(b[1] - a[1], b[0] - a[0]); it.g.add(bar);
        it.doors.push({ id: d.id, c: c, n: n, w: w, bar: bar });
      });
    }
    function world(it, v, dir) {
      var a = (it.r.a || 0) * Math.PI / 180, x = v[0] * Math.cos(a) + v[1] * Math.sin(a), z = -v[0] * Math.sin(a) + v[1] * Math.cos(a);
      return dir ? [x, z] : [x + it.r.x, z + it.r.z];
    }
    h.join = function (ra, da, rb, db) {
      function find(r, d) { var it = h.items.filter(function (i) { return i.r.id === r; })[0]; return it && it.doors ? [it, it.doors.filter(function (o) { return o.id === d; })[0]] : [null, null]; }
      var A = find(ra, da), B = find(rb, db); if (!A[1] || !B[1]) return false;
      var na = world(A[0], A[1].n, true), at = world(A[0], A[1].c);
      /* turn b until its doorway looks the other way: a direction (x, z) turned by t becomes (x cos t + z sin t, -x sin t + z cos t) */
      var deg = (Math.atan2(B[1].n[1], B[1].n[0]) - Math.atan2(-na[1], -na[0])) * 180 / Math.PI;
      B[0].r.a = Math.round((((deg % 360) + 360) % 360) * 10) / 10;
      B[0].r.x = 0; B[0].r.z = 0;
      var c = world(B[0], B[1].c);
      B[0].r.x = Math.round((at[0] + na[0] * 0.1 - c[0]) * 1000) / 1000; B[0].r.z = Math.round((at[1] + na[1] * 0.1 - c[1]) * 1000) / 1000;
      choose(rb, true); frameHome(); tellMoved(B[0]); h.redraw();
      return true;
    };
    h.pairs = function () {
      var out = [];
      h.items.forEach(function (a, i) { h.items.slice(i + 1).forEach(function (b) {
        (a.doors || []).forEach(function (p) { (b.doors || []).forEach(function (q) {
          var c = world(a, p.c), d = world(b, q.c), n = world(a, p.n, true), m = world(b, q.n, true);
          if (Math.hypot(c[0] - d[0], c[1] - d[1]) < 0.35 && n[0] * m[0] + n[1] * m[1] < -0.85) out.push([a, b, [(c[0] + d[0]) / 2, (c[1] + d[1]) / 2]]);
        }); });
      }); });
      return out;
    };
    h.joined = function () { return JSON.stringify(h.pairs().map(function (p) { return [p[0].r.title || 'Room', p[1].r.title || 'Room']; })); };
    function drop(it) {
      ctx.scene.remove(it.g);
      it.g.traverse(function (o) { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
      if (it.tag) it.tag.remove();
    }

    /* ---- names over the rooms (real buttons, so a keyboard reaches them too) */
    function tag(it) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'lt-tag'; it.tag = b;
      b.addEventListener('click', function (e) { e.stopPropagation(); choose(it.r.id, true); });
      labels.appendChild(b); retag(it);
    }
    function retag(it) {
      var r = it.r, lap = home && opts.edit && h.items.some(function (o) { return o !== it && overlaps(it.r, o.r); });
      it.tag.innerHTML = '<b>' + UI.esc(r.title || 'Room') + '</b>' + (r.area ? '<span>' + UI.esc(LS.fmtArea(r.area)) + '</span>' : '') +
        (lap ? '<span class="lt-lap">overlaps</span>' : '');
      it.tag.classList.toggle('on', h.sel === r.id);
      it.tag.setAttribute('aria-pressed', h.sel === r.id ? 'true' : 'false');
    }
    function overlaps(a, b) {
      var ea = extent(a), eb = extent(b);
      return ea[0] + eb[0] - Math.abs(a.x - b.x) > 0.3 && ea[1] + eb[1] - Math.abs(a.z - b.z) > 0.3;
    }

    function frameHome() {
      if (!home || !h.items.length) return;
      var x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
      h.items.forEach(function (it) { var e = extent(it.r); x0 = Math.min(x0, it.r.x - e[0]); x1 = Math.max(x1, it.r.x + e[0]); z0 = Math.min(z0, it.r.z - e[1]); z1 = Math.max(z1, it.r.z + e[1]); });
      mid = { x: (x0 + x1) / 2, z: (z0 + z1) / 2 };
      var asp = ctx.camera.aspect || 1.6, span = Math.max((x1 - x0) / Math.min(asp, 1.7), z1 - z0, 3.4);
      goalDist = top ? span * 1.75 + 2.4 : Math.max(span * 1.5, Math.hypot(x1 - x0, z1 - z0) * 1.18 / Math.min(1.15, asp)) + 3.2;
    }

    function choose(id, tell) {
      h.sel = id;
      h.items.forEach(function (it, i) { if (it.r.id === id) front = i; });
      if (labels) h.items.forEach(retag);
      if (tell && hooks.select) hooks.select(String(id));
      h.redraw();
    }
    h.redraw = function () { if (h.stage) { if (ND.calm()) settle(); h.stage.redraw(); } };
    function settle() { dist = goalDist; turn = goalTurn; h.items.forEach(function (it, i) { place(it, i, 1); }); }

    /* shelf: the chosen room in front, the rest standing behind on the table */
    function place(it, i, f) {
      var g = it.g, on = h.sel === it.r.id;
      if (home) {
        it.lift += ((h.drag && h.drag.it === it && h.drag.moved ? 0.22 : 0) - it.lift) * f;
        g.position.set(it.r.x, it.lift, it.r.z); g.rotation.y = (it.r.a || 0) * Math.PI / 180; g.scale.setScalar(1);
      } else {
        var n = h.items.length, off = ((i - front) % n + n) % n; if (off > n / 2) off -= n;   /* half to the right, half to the left */
        var around = Math.max(it.s[0], it.s[1]), sc = (on ? 3.7 : 2.0) / around, side = off > 0 ? 1 : -1, rank = Math.abs(off);
        var gx = on ? 0 : side * (1.3 + rank * 1.95), gz = on ? 0.7 : -1.5 - rank * 0.25, gy = on ? 0.35 : 0;
        it.rank = rank;
        if (!on && rank > 4) sc = 0.0001;
        g.position.x += (gx - g.position.x) * f; g.position.z += (gz - g.position.z) * f; g.position.y += (gy - g.position.y) * f;
        var want = on ? turn : 0.5 + (off % 2 ? 0.25 : -0.1);
        g.rotation.y += (want - g.rotation.y) * (on ? 1 : f);
        g.scale.setScalar(g.scale.x + (sc - g.scale.x) * f);
      }
      it.shadow.material.opacity = 0.9 - Math.min(0.55, g.position.y * 0.9); it.shadow.position.y = 0.004 - g.position.y / (g.scale.x || 1) * (home ? 1 : 0.98);
      it.edge.material.color.copy(on ? h.col.brand : h.col.line);
    }

    function paintColours() {
      h.col = { brand: ctx.color('--c-brand', '#c2522b'), line: ctx.color('--c-faint', '#857769'), paper: ctx.color('--c-surface', '#fffcf7'), bg: ctx.color('--c-surface-2', '#efe6d8') };
      h.items.forEach(function (it) { it.slab.material.color.copy(h.col.paper); });
      if (table) {
        ctx.scene.remove(table); table.geometry.dispose(); table.material.dispose();
      }
      var ink = getComputedStyle(document.documentElement).colorScheme.indexOf('dark') >= 0 ? 0xf1e8dd : 0x786046;
      table = new T.GridHelper(80, 160, ink, ink); table.material.transparent = true; table.material.opacity = 0.13; table.material.depthWrite = false;
      table.position.y = 0.002; table.visible = home; ctx.scene.add(table);
    }

    function build(c) {
      ctx = c; T = c.THREE; h.ctx = c;
      c.renderer.outputEncoding = T.LinearEncoding;   /* colours are drawn as the scan stored them */
      shadowTex = blob(T);
      c.scene.add(new T.AmbientLight(0xffffff, 0.86));
      var sun = new T.DirectionalLight(0xfff2e0, 0.3); sun.position.set(-4, 8, 5); c.scene.add(sun);
      labels = document.createElement('div'); labels.className = 'lt-tags'; el.appendChild(labels); el.classList.toggle('lt-shelf', !home);
      paintColours();
      h.setRooms(JSON.stringify(rooms));
      if (h.sel == null && rooms[0]) choose(rooms[0].id, false);
      dist = goalDist;
      h.items.forEach(function (it, i) { place(it, i, 1); });
      h.watch = new MutationObserver(function () { if (!h.dead) { paintColours(); h.redraw(); } });
      h.watch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
      bind();
      var v = new T.Vector3();
      return {
        resize: function () { frameHome(); if (ND.calm()) dist = goalDist; },
        frame: function (t, dt) {
          var f = ctx.still ? 1 : 1 - Math.pow(0.0009, dt), cam = ctx.camera, w = el.clientWidth, hh = el.clientHeight;
          dist += (goalDist - dist) * f; turn += (goalTurn - turn) * Math.min(1, f * 1.6);
          if (!home && !h.touched && !ctx.still) goalTurn += dt * 0.16;    /* a slow turn until someone takes hold of it */
          h.items.forEach(function (it, i) { place(it, i, f); });
          if (home) {
            var tl = top ? 1.5 : tilt, yw = top ? 0 : yaw;
            cam.position.set(mid.x + Math.sin(yw) * Math.cos(tl) * dist, Math.sin(tl) * dist, mid.z + Math.cos(yw) * Math.cos(tl) * dist);
            cam.lookAt(mid.x, 0.4, mid.z);
          } else {
            var wide = Math.min(1, (cam.aspect || 1) / 1.7);
            cam.position.set(0, 5.3 / Math.max(0.66, wide), 7.6 / Math.max(0.6, wide)); cam.lookAt(0, 0.34, 0.1);
          }
          cam.updateMatrixWorld();
          var px = ctx.renderer.domElement.height / (2 * Math.tan(cam.fov * Math.PI / 360));
          h.items.forEach(function (it) {
            if (it.pts) { var u = it.pts.material.uniforms; u.px.value = px * it.g.scale.x; it.g.updateMatrixWorld(); u.eye.value.copy(cam.position); it.g.worldToLocal(u.eye.value); if (top) u.eye.value.set(0, 1, 0); }
            if (!it.tag) return;
            v.set(0, it.s[2] * (home ? 0.95 : 1.02), 0); it.g.localToWorld(v); v.project(cam);
            var hide = v.z > 1 || Math.abs(v.x) > 1.05 || Math.abs(v.y) > 1.1 || (!home && h.sel === it.r.id) || (!home && it.rank > 1);   /* further back: Next and Previous reach them */
            it.tag.style.display = hide ? 'none' : '';
            if (!hide) { var tw = it.tag.offsetWidth / 2 + 2, tx = Math.max(tw, Math.min(w - tw, (v.x + 1) / 2 * w)); it.tag.style.transform = 'translate(' + tx + 'px,' + (1 - v.y) / 2 * hh + 'px) translate(-50%,-50%)'; }
          });
        },
        dispose: function () { if (h.watch) h.watch.disconnect(); if (labels) labels.remove(); unbind(); }
      };
    }

    /* ---- hands: turn the room in front, or move rooms and turn the table */
    function ray(e) {
      var b = ctx.renderer.domElement.getBoundingClientRect(), r = new T.Raycaster();
      r.setFromCamera(new T.Vector2((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1), ctx.camera);
      return r;
    }
    function floorAt(e) { return ray(e).ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), 0), new T.Vector3()); }
    function roomAt(e) {
      var hit = ray(e).intersectObjects(h.items.reduce(function (a, it) { return a.concat(it.hit, it.slab); }, []), false)[0];
      return hit ? hit.object.userData.it : null;
    }
    function snap(it, x, z) {
      var e = extent(it.r), bx = { d: 0.24, v: x }, bz = { d: 0.24, v: z };
      h.items.forEach(function (o) {
        if (o === it) return;
        var q = extent(o.r), wall = 0.1;
        [o.r.x + q[0] + e[0] + wall, o.r.x - q[0] - e[0] - wall, o.r.x + q[0] - e[0], o.r.x - q[0] + e[0]].forEach(function (v) { if (Math.abs(v - x) < bx.d) bx = { d: Math.abs(v - x), v: v }; });
        [o.r.z + q[1] + e[1] + wall, o.r.z - q[1] - e[1] - wall, o.r.z + q[1] - e[1], o.r.z - q[1] + e[1]].forEach(function (v) { if (Math.abs(v - z) < bz.d) bz = { d: Math.abs(v - z), v: v }; });
      });
      return [Math.round(bx.v * 1000) / 1000, Math.round(bz.v * 1000) / 1000];
    }
    function tellMoved(it) {
      var out = {}; out[it.r.id] = { x: it.r.x, z: it.r.z, a: it.r.a || 0 };
      h.items.forEach(retag);
      if (hooks.moved) hooks.moved(JSON.stringify(out));
    }
    function down(e) {
      if (e.target.closest('button,a') || e.button > 0) return;
      var it = roomAt(e), p = floorAt(e);
      h.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, it: home && opts.edit ? it : null, hit: it, dx: 0, dz: 0, moved: false };
      if (h.drag.it && p) { h.drag.dx = it.r.x - p.x; h.drag.dz = it.r.z - p.z; }
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* fine without it */ }
    }
    function move(e) {
      var d = h.drag;
      if (!d || d.id !== e.pointerId) return;
      if (!d.moved && Math.hypot(e.clientX - d.sx, e.clientY - d.sy) < 5) return;
      d.moved = true; h.touched = true;
      if (d.it) {
        var p = floorAt(e); if (!p) return;
        var s = snap(d.it, p.x + d.dx, p.z + d.dz); d.it.r.x = s[0]; d.it.r.z = s[1];
        if (h.sel !== d.it.r.id) choose(d.it.r.id, true);
      } else if (home) { if (!top) { yaw -= (e.clientX - d.x) * 0.006; if (opts.edit) tilt = Math.max(0.45, Math.min(1.4, tilt + (e.clientY - d.y) * 0.004)); } }
      else { goalTurn += (e.clientX - d.x) * 0.011; turn = goalTurn; }
      d.x = e.clientX; d.y = e.clientY; h.redraw();
    }
    function up(e) {
      var d = h.drag;
      if (!d || d.id !== e.pointerId) return;
      h.drag = null;
      if (d.it && d.moved) { frameHome(); tellMoved(d.it); }
      else if (!d.moved && d.hit) choose(d.hit.r.id, true);
      h.redraw();
    }
    function bind() { el.addEventListener('pointerdown', down); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); }
    function unbind() { el.removeEventListener('pointerdown', down); el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); }

    /* ---- what the page's buttons do */
    function current() { return h.items.filter(function (it) { return it.r.id === h.sel; })[0] || null; }
    h.setRooms = function (json) {
      rooms = JSON.parse(json || '[]');
      if (!ctx) return;
      var old = {}; h.items.forEach(function (it) { old[it.r.id] = it; });
      h.items = rooms.map(function (r) {
        r.x = +r.x || 0; r.z = +r.z || 0; r.a = +r.a || 0;
        var it = old[r.id];
        if (it) { delete old[r.id]; it.r = r; doorsOf(it); return it; }
        it = make(r); tag(it); return it;
      });
      Object.keys(old).forEach(function (k) { drop(old[k]); });
      if (h.col) h.items.forEach(function (it) { it.slab.material.color.copy(h.col.paper); });
      if (h.sel != null && !current()) h.sel = rooms[0] ? rooms[0].id : null;
      h.items.forEach(retag); frameHome(); h.redraw();
    };
    h.select = function (id) { choose(id, false); };
    h.step = function (n) { if (!h.items.length) return; front = (front + n + h.items.length) % h.items.length; choose(h.items[front].r.id, true); };
    h.turn = function (deg) {
      h.touched = true;
      if (!home) { goalTurn += deg * Math.PI / 180; h.redraw(); return; }
      var it = current(); if (!it) return;
      it.r.a = ((it.r.a || 0) + deg + 360) % 360; frameHome(); tellMoved(it); h.redraw();
    };
    h.nudge = function (dx, dz) { var it = current(); if (!it) return; it.r.x = Math.round((it.r.x + dx) * 1000) / 1000; it.r.z = Math.round((it.r.z + dz) * 1000) / 1000; frameHome(); tellMoved(it); h.redraw(); };
    h.view = function (v) { top = v === 'top'; frameHome(); if (ctx && ctx.still) dist = goalDist; h.redraw(); };
    h.spin = function (deg) { top = false; yaw += deg * Math.PI / 180; h.redraw(); };
    h.zoom = function (f) { goalDist = Math.max(3, Math.min(80, goalDist * f)); h.redraw(); };
    /* the plan for the printed sheet: straight down, on white */
    h.picture = function (w, hh) {
      if (!ctx || !h.items.length) return '';
      var R = ctx.renderer, x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
      h.items.forEach(function (it) { var e = extent(it.r); x0 = Math.min(x0, it.r.x - e[0]); x1 = Math.max(x1, it.r.x + e[0]); z0 = Math.min(z0, it.r.z - e[1]); z1 = Math.max(z1, it.r.z + e[1]); });
      var half = Math.max((x1 - x0) / 2 * hh / w, (z1 - z0) / 2) * 1.08, asp = w / hh, cam = new T.OrthographicCamera(-half * asp, half * asp, half, -half, 0.1, 200);
      cam.position.set((x0 + x1) / 2, 60, (z0 + z1) / 2); cam.up.set(0, 0, -1); cam.lookAt((x0 + x1) / 2, 0, (z0 + z1) / 2); cam.updateMatrixWorld();
      var old = R.getSize(new T.Vector2()), pr = R.getPixelRatio(), keep = [];
      R.setPixelRatio(1); R.setSize(w, hh, false); R.setClearColor(0xffffff, 1); table.visible = false;
      h.items.forEach(function (it) {
        it.shadow.visible = false; it.slab.material.color.set(0xffffff);
        if (it.pts) { var u = it.pts.material.uniforms; keep.push([u, u.px.value]); it.pts.material.uniforms.eye.value.set(0, 1, 0); it.pts.material.uniforms.px.value = hh / (2 * half) * 60; }
      });
      /* an orthographic view has no depth in gl_PointSize's divide, so px above is scaled by the camera height */
      R.render(ctx.scene, cam);
      var c = document.createElement('canvas'); c.width = w; c.height = hh; var g = c.getContext('2d'); g.drawImage(R.domElement, 0, 0);
      var ppm = hh / (2 * half), X = function (x) { return w / 2 + (x - (x0 + x1) / 2) * ppm; }, Y = function (z) { return hh / 2 + (z - (z0 + z1) / 2) * ppm; };
      g.textAlign = 'center'; g.textBaseline = 'middle';
      h.items.forEach(function (it) {
        var s = it.s, fs = Math.max(20, w / 62), name = it.r.title || 'Room', dim = LS.fmtBox ? LS.fmtDim(s[0]) + ' × ' + LS.fmtDim(s[1]) + (LS.units === 'm' ? ' m' : '') : '';
        g.font = '600 ' + fs + 'px "Work Sans", sans-serif'; var room = Math.max(fs * 7, extent(it.r)[0] * 2 * ppm - fs * 1.6), full = name; while (name.length > 4 && g.measureText(name + '…').width > room) name = name.slice(0, -1); if (name !== full) name = name.trim() + '…';
        var tw = Math.max(g.measureText(name).width, g.measureText(dim).width) + fs;
        g.fillStyle = 'rgba(255,252,247,.93)'; g.fillRect(X(it.r.x) - tw / 2, Y(it.r.z) - fs * 1.4, tw, fs * 2.8);
        g.fillStyle = '#2a231e'; g.fillText(name, X(it.r.x), Y(it.r.z) - fs * 0.55);
        g.font = '500 ' + fs * 0.86 + 'px "JetBrains Mono", monospace'; g.fillStyle = '#a3431f'; g.fillText(dim, X(it.r.x), Y(it.r.z) + fs * 0.65);
      });
      /* joined doorways: a gap in the wall with a dot */
      h.pairs().forEach(function (p) { g.fillStyle = '#4f7f6a'; g.beginPath(); g.arc(X(p[2][0]), Y(p[2][1]), Math.max(9, 0.12 * ppm), 0, 7); g.fill(); });
      var m = LS.units === 'ft' ? 0.3048 * 5 : 1; g.strokeStyle = '#2a231e'; g.lineWidth = 4; g.beginPath(); g.moveTo(40, hh - 64); g.lineTo(40, hh - 48); g.lineTo(40 + m * ppm, hh - 48); g.lineTo(40 + m * ppm, hh - 64); g.stroke();
      g.textAlign = 'left'; g.fillStyle = '#2a231e'; g.font = '500 24px "JetBrains Mono", monospace'; g.fillText(LS.units === 'ft' ? '5 ft' : '1 m', 40, hh - 22);
      keep.forEach(function (k) { k[0].px.value = k[1]; });
      h.items.forEach(function (it) { it.shadow.visible = true; it.slab.material.color.copy(h.col.paper); });
      table.visible = home; R.setClearColor(0x000000, 0); R.setPixelRatio(pr); R.setSize(old.x, old.y, false); h.stage.redraw();
      return c.toDataURL('image/jpeg', 0.9);
    };
    h.dispose = function () { h.dead = true; if (h.stage) h.stage.dispose(); };
    if (home && opts.edit) el.classList.add('lt-hands');
    if (LS.webgl()) h.stage = ND.stage(el, { fov: home ? 38 : 34, camera: [0, 5, 8], look: [0, 0, 0], build: build });
    LS.lastTable = h;
    return h;
  };
})();
