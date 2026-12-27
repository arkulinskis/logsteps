/* ls-private.js: looking for faces, papers and screens, on this device. Nothing is sent anywhere to be recognised.

   LS.findIn(canvas) -> Promise [{x, y, w, h (pixels), kind: "face" | "paper" | "screen"}]
        faces: pico.js (Nenad Markus, MIT; pico.js + facefinder.bin, loaded the first time). Papers and screens: only a rough
        guess at bright or dark flat rectangles. Both miss things and both see things that aren't there, so every find is a
        question to the owner ("maybe"), never an answer.
   LS.findPrivate(viewHandle, scanJson, progress) -> Promise json [{id, p, r, kind, maybe: true}]   spots in the 3D room, from its
        camera pictures (if kept) and from views of the 3D model itself
   LS.blurPad(url, hooks)   a picture to mark by hand: drag a box, tap a box to take it away. Resolves to a JPEG data URL, or ''
   LS.frameCheck(el, scanId, hooks)   the owner goes through every camera picture (Privacy.get_pictures / look_pictures) */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {}, cascP = null, esc = function (s) { return UI.esc(s); };

  function cascade() {
    if (cascP) return cascP;
    cascP = new Promise(function (go, no) {
      if (window.pico) return go();
      var s = document.createElement('script'); s.src = '_/theme/pico.js?v=1'; s.onload = go; s.onerror = function () { no(new Error('face finder')); };
      document.head.appendChild(s);
    }).then(function () { return fetch('_/theme/facefinder.bin?v=1'); }).then(function (r) { if (!r.ok) throw new Error('face finder'); return r.arrayBuffer(); })
      .then(function (b) { return window.pico.unpack_cascade(new Int8Array(b)); });
    cascP.catch(function () { cascP = null; });
    return cascP;
  }

  function flats(d, W, H) {   /* bright or dark flat rectangles: paper? screen? */
    var s = Math.max(1, Math.round(W / 160)), w = Math.floor(W / s), h = Math.floor(H / s), L = new Float32Array(w * h), kind = new Uint8Array(w * h), i, sum = 0, out = [];
    for (i = 0; i < w * h; i++) {
      var o = (Math.floor(i / w) * s * W + (i % w) * s) * 4, r = d[o], g = d[o + 1], b = d[o + 2];
      L[i] = 0.3 * r + 0.59 * g + 0.11 * b; sum += L[i];
      if (Math.min(r, g, b) > 190 && Math.max(r, g, b) - Math.min(r, g, b) < 34) kind[i] = 1;
      else if (Math.max(r, g, b) < 46) kind[i] = 2;
    }
    var mean = sum / (w * h), seen = new Uint8Array(w * h);
    if (mean > 170 || mean < 40) return out;   /* a white room or a dark one: this guess means nothing there */
    for (i = 0; i < w * h; i++) {
      if (!kind[i] || seen[i]) continue;
      var st = [i], n = 0, x0 = w, x1 = 0, y0 = h, y1 = 0, k = kind[i]; seen[i] = 1;
      while (st.length) {
        var q = st.pop(), x = q % w, y = Math.floor(q / w); n++;
        x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(function (v) { var X = x + v[0], Y = y + v[1], j = Y * w + X; if (X >= 0 && Y >= 0 && X < w && Y < h && !seen[j] && kind[j] === k) { seen[j] = 1; st.push(j); } });
      }
      var bw = x1 - x0 + 1, bh = y1 - y0 + 1, part = n / (w * h);
      if (part < 0.004 || part > 0.16 || n / (bw * bh) < 0.74 || bw / bh > 2.8 || bh / bw > 2.8 || x0 === 0 || y0 === 0 || x1 === w - 1 || y1 === h - 1) continue;
      out.push({ x: x0 * s, y: y0 * s, w: bw * s, h: bh * s, kind: k === 1 ? 'paper' : 'screen' });
    }
    return out.sort(function (a, b) { return b.w * b.h - a.w * a.h; }).slice(0, 4);
  }

  LS.findIn = function (canvas) {
    var W = canvas.width, H = canvas.height, d = canvas.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, W, H).data, rest = flats(d, W, H);
    return cascade().then(function (classify) {
      var g = new Uint8Array(W * H);
      for (var i = 0; i < g.length; i++) g[i] = (2 * d[i * 4] + 7 * d[i * 4 + 1] + d[i * 4 + 2]) / 10;
      var dets = window.pico.run_cascade({ pixels: g, nrows: H, ncols: W, ldim: W }, classify, { shiftfactor: 0.1, minsize: Math.max(20, Math.round(W / 28)), maxsize: Math.min(W, H), scalefactor: 1.1 });
      return window.pico.cluster_detections(dets, 0.2).filter(function (f) { return f[3] > 7; }).slice(0, 8)
        .map(function (f) { var s = f[2] * 1.25; return { x: f[1] - s / 2, y: f[0] - s / 2, w: s, h: s, kind: 'face', sure: f[3] }; }).concat(rest);
    }, function () { return rest; });   /* the face finder didn't load: the page still asks people to look themselves */
  };

  function load(url) { return new Promise(function (go, no) { var i = new Image(); i.onload = function () { go(i); }; i.onerror = function () { no(new Error('picture')); }; i.src = url; }); }
  function toCanvas(img, side) {
    var s = Math.min(1, side / Math.max(img.width, img.height)), c = document.createElement('canvas');
    c.width = Math.round(img.width * s); c.height = Math.round(img.height * s); c.getContext('2d', { willReadFrequently: true }).drawImage(img, 0, 0, c.width, c.height); return c;
  }

  LS.findPrivate = function (h, scanJson, progress) {
    var v = h.v, T = THREE, scan = JSON.parse(scanJson), found = [], jobs = [], path = scan.path || [];
    if (!v) return Promise.resolve('[]');
    if (scan.frames_url && path.length) {
      var step = Math.max(1, Math.ceil(path.length / 36));
      for (var i = 0; i < path.length; i += step) (function (e, n) { jobs.push(function () { return load(scan.frames_url + '&i=' + (e[6] == null ? n : e[6])).then(function (im) { return look(toCanvas(im, 640), [e[0], e[1], e[2]], [e[3], e[4], e[5]], 62); }); }); })(path[i], i);
    }
    var views = v.goodViews(8), cv = document.createElement('canvas'); cv.width = 640; cv.height = 427;
    views.forEach(function (w) {
      jobs.push(function () { v.stand(w.p, w.to, 58); v.snapshot(640, 427, false, 'image/jpeg', 0.8, cv.getContext('2d', { willReadFrequently: true })); return look(cv, w.p, [w.to[0] - w.p[0], w.to[1] - w.p[1], w.to[2] - w.p[2]], 58 * Math.max(1, 640 / 427)); });
    });
    function look(c, eye, dir, fov) {
      return LS.findIn(c).then(function (list) {
        var f = new T.Vector3(dir[0], dir[1], dir[2]).normalize(), right = new T.Vector3().crossVectors(f, new T.Vector3(0, 1, 0)).normalize(), up = new T.Vector3().crossVectors(right, f), long = Math.max(c.width, c.height), tan = Math.tan(Math.min(100, fov) * Math.PI / 360) / (long / 2);
        list.forEach(function (b) {
          var x = (b.x + b.w / 2 - c.width / 2) * tan, y = -(b.y + b.h / 2 - c.height / 2) * tan;
          var ray = f.clone().addScaledVector(right, x).addScaledVector(up, y).normalize(), hit = v.hitFrom(eye, ray);
          if (!hit) return;
          var r = Math.max(0.09 / v.k, Math.min(0.6 / v.k, hit.d * tan * Math.max(b.w, b.h) * 0.62));
          var same = found.filter(function (o) { return o.kind === b.kind && Math.hypot(o.p[0] - hit.p.x, o.p[1] - hit.p.y, o.p[2] - hit.p.z) < Math.max(o.r, 0.3 / v.k); })[0];
          if (same) { same.n++; same.r = Math.max(same.r, r); } else found.push({ id: LS.newId(), p: [hit.p.x, hit.p.y, hit.p.z], r: r, kind: b.kind, maybe: true, n: 1 });
        });
      });
    }
    var at = 0;
    function next() {
      if (at >= jobs.length || h.dead) return Promise.resolve();
      if (progress) progress(at / jobs.length);
      return jobs[at++]().catch(function () { /* one picture less */ }).then(function () { return new Promise(function (r) { setTimeout(r, 0); }); }).then(next);
    }
    return next().then(function () {
      if (!h.dead) v.rest();
      found.sort(function (a, b) { return (b.kind === 'face') - (a.kind === 'face') || b.n - a.n; });
      return JSON.stringify(found.slice(0, 12));
    });
  };
  var P = LS.Viewer.prototype;
  P.hitFrom = function (eye, dir) {
    var rc = new THREE.Raycaster(new THREE.Vector3(eye[0], eye[1], eye[2]), dir, 0.15 / this.k, 100);
    rc.params.Points.threshold = Math.max(this.spacing * 2, 0.02);
    var hits = rc.intersectObjects(this.group.children.filter(function (o) { return o.visible; }), false);
    return hits.length ? { p: hits[0].point.clone(), d: hits[0].distance } : null;
  };
  P.rest = function () { if (this.gone) return; this.camera.fov = 55; this.camera.updateProjectionMatrix(); this.setMode('orbit'); };

  /* stand in front of a spot and look at it */
  LS.lookAtSpot = function (h, json) {
    var v = h && h.v, m = JSON.parse(json); if (!v) return;
    var c = v.box.getCenter(new THREE.Vector3()), dx = c.x - m.p[0], dz = c.z - m.p[2], len = Math.hypot(dx, dz) || 1, far = Math.min(Math.max(1.1 / v.k, m.r * 4), Math.max(len, 0.9 / v.k));
    v.controls.autoRotate = false;
    v.stand([m.p[0] + dx / len * far, Math.max(v.floorY() + 0.5 / v.k, m.p[1] + 0.2 / v.k), m.p[2] + dz / len * far], m.p, 50);
  };

  /* ------------------------------------------------------------------ marking a picture by hand */
  function smear(x, b, W, H) {   /* a box becomes at most 4 x 4 flat patches */
    var X = Math.max(0, Math.floor(b.x)), Y = Math.max(0, Math.floor(b.y)), w = Math.min(W - X, Math.ceil(b.w)), h = Math.min(H - Y, Math.ceil(b.h));
    if (w < 1 || h < 1) return;
    var t = document.createElement('canvas'); t.width = Math.min(4, w); t.height = Math.min(4, h);
    var d = x.getImageData(X, Y, w, h).data, tw = t.width, th = t.height, tx = t.getContext('2d'), sums = [], i;
    for (i = 0; i < tw * th; i++) sums.push([0, 0, 0, 0]);
    for (i = 0; i < w * h; i++) { var c = sums[Math.floor(Math.floor(i / w) * th / h) * tw + Math.floor((i % w) * tw / w)]; c[0] += d[i * 4]; c[1] += d[i * 4 + 1]; c[2] += d[i * 4 + 2]; c[3]++; }
    sums.forEach(function (c, n) { tx.fillStyle = 'rgb(' + [0, 1, 2].map(function (k) { return Math.round(c[k] / c[3]); }).join(',') + ')'; tx.fillRect(n % tw, Math.floor(n / tw), 1, 1); });
    x.imageSmoothingEnabled = false; x.drawImage(t, X, Y, w, h); x.imageSmoothingEnabled = true;
  }
  LS.smearBoxes = function (img, boxes) {
    var c = document.createElement('canvas'), x = c.getContext('2d', { willReadFrequently: true }); c.width = img.width; c.height = img.height; x.drawImage(img, 0, 0);
    boxes.forEach(function (b) { smear(x, { x: b.x * c.width, y: b.y * c.height, w: b.w * c.width, h: b.h * c.height }, c.width, c.height); });
    return c.toDataURL('image/jpeg', 0.86);
  };
  /* boxes are shares of the picture (0 to 1) */
  LS.blurPad = function (url, boxes) {
    return load(url).then(function (img) {
      return new Promise(function (go) {
        boxes = (boxes || []).map(function (b) { return Object.assign({}, b); });
        var out = null, m = UI.modal('<h2>What should nobody see?</h2><p class="muted small">Drag a box over it, or tap for a small one. Tap a box to take it away.</p>' +
          '<div class="pv-pad"><canvas aria-label="The picture to mark"></canvas></div><div class="ui-row end"><button type="button" class="ui-btn ghost" data-close>Cancel</button>' +
          '<button type="button" class="ui-btn primary" data-ok>' + UI.icon('check') + 'Blur these</button></div>', { wide: true, onclose: function () { go(out); } });
        var c = m.el.querySelector('canvas'), x = c.getContext('2d'), start = null, cur = null;
        c.width = img.width; c.height = img.height;
        function draw() {
          x.drawImage(img, 0, 0);
          boxes.concat(cur || []).forEach(function (b) { x.fillStyle = 'rgba(42,35,30,.72)'; x.fillRect(b.x * c.width, b.y * c.height, b.w * c.width, b.h * c.height); x.strokeStyle = '#f4d35e'; x.lineWidth = Math.max(2, c.width / 300); x.strokeRect(b.x * c.width, b.y * c.height, b.w * c.width, b.h * c.height); });
        }
        function at(e) { var r = c.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; }
        c.addEventListener('pointerdown', function (e) { e.preventDefault(); start = at(e); try { c.setPointerCapture(e.pointerId); } catch (err) { /* fine */ } });
        c.addEventListener('pointermove', function (e) { if (!start) return; var p = at(e); cur = [{ x: Math.min(p[0], start[0]), y: Math.min(p[1], start[1]), w: Math.abs(p[0] - start[0]), h: Math.abs(p[1] - start[1]) }]; draw(); });
        c.addEventListener('pointerup', function () {
          if (!start) return;
          var b = cur && cur[0], s = start; start = cur = null;
          if (b && b.w * c.width > 8 && b.h * c.height > 8) boxes.push(b);
          else {
            var hit = boxes.filter(function (o) { return s[0] >= o.x && s[0] <= o.x + o.w && s[1] >= o.y && s[1] <= o.y + o.h; }).pop();
            if (hit) boxes.splice(boxes.indexOf(hit), 1); else { var w = 0.12, hh = w * c.width / c.height; boxes.push({ x: s[0] - w / 2, y: s[1] - hh / 2, w: w, h: hh }); }
          }
          draw();
        });
        m.el.querySelector('[data-ok]').addEventListener('click', function () { out = boxes; m.close(); });
        draw(); LS.lastPad = { boxes: boxes, draw: draw };
      });
    });
  };
  /* for a package picture: mark, and get the finished JPEG ('' = nothing marked or cancelled) */
  LS.blurPicture = function (url) {
    return Promise.all([load(url).then(function (i) { return LS.findIn(toCanvas(i, 640)).then(function (l) { var c = toCanvas(i, 640); return l.filter(function (b) { return b.kind === 'face'; }).map(function (b) { return share(b, c); }); }); }), load(url)]).then(function (r) {
      return LS.blurPad(url, r[0]).then(function (b) { return b && b.length ? LS.smearBoxes(r[1], b) : ''; });
    });
  };
  function share(b, c) { return { x: b.x / c.width, y: b.y / c.height, w: b.w / c.width, h: b.h / c.height }; }

  /* ------------------------------------------------------------------ every camera picture, page by page */
  LS.frameCheck = function (el, scanId, hooks) {
    var h = { dead: false }, PAGE = 12, pics = [], base = '', page = 0;
    h.dispose = function () { h.dead = true; };
    h.ready = UI.api('get_pictures', scanId).then(function (r) {
      pics = r.pictures; base = r.url;
      var first = pics.findIndex(function (p) { return !p.look; }); page = first < 0 ? 0 : Math.floor(first / PAGE);
      draw(first < 0);
    });
    function left() { return pics.filter(function (p) { return !p.look; }).length; }
    function draw(end) {
      if (h.dead) return;
      if (end) {
        var hid = pics.filter(function (p) { return p.look === 'safe'; }).length, out = pics.filter(function (p) { return p.look === 'out'; }).length;
        el.innerHTML = '<p><b>You have looked at all ' + pics.length + ' pictures.</b> ' + (hid ? UI.plural(hid, 'picture') + ' blurred. ' : '') + (out ? UI.plural(out, 'picture') + ' left out. ' : '') + 'You can now include them on the share link.</p><button type="button" class="ui-btn sm" data-again>Look again</button>';
        return;
      }
      var now = pics.slice(page * PAGE, page * PAGE + PAGE);
      el.innerHTML = '<p class="muted small">Pictures ' + (page * PAGE + 1) + ' to ' + (page * PAGE + now.length) + ' of ' + pics.length + '. ' + left() + ' still to look at. Dark boxes are our guess at a face, a paper or a screen. We miss things, so look at each picture yourself. Tap one to change its boxes.</p>' +
        '<div class="pv-grid">' + now.map(function (p, i) { return '<figure class="pv-pic"><button type="button" data-pic="' + i + '" aria-label="Picture ' + (p.i + 1) + ': mark something"><canvas></canvas></button><label class="ui-check"><input type="checkbox" data-out="' + i + '"' + (p.look === 'out' ? ' checked' : '') + '><span>Leave out</span></label></figure>'; }).join('') + '</div>' +
        '<div class="ui-row">' + (page ? '<button type="button" class="ui-btn" data-back>Back</button>' : '') + '<button type="button" class="ui-btn primary" data-next disabled>' + UI.icon('check') + 'I looked at these ' + now.length + '</button></div>';
      Promise.all(now.map(function (p, i) {
        if (p.img) { paint(i, p); return null; }
        if (p.look === 'safe' && !p.boxes) return load(base + '&i=' + p.i + '&s1=1').then(function (im) { p.img = im; p.boxes = []; p.kept = true; paint(i, p); });   /* blurred last time: it stays that way */
        return load(base + '&i=' + p.i).then(function (im) { p.img = im; return p.boxes || LS.findIn(toCanvas(im, 480)).then(function (l) { var c = toCanvas(im, 480); return l.map(function (b) { return share(b, c); }); }); }).then(function (l) { p.boxes = l; paint(i, p); }).catch(function () { p.bad = true; });
      })).then(function () { var b = el.querySelector('[data-next]'); if (b && !h.dead) b.disabled = false; });
    }
    function paint(i, p) {
      var c = el.querySelectorAll('.pv-pic canvas')[i]; if (!c || !p.img) return;
      c.width = 320; c.height = Math.round(320 * p.img.height / p.img.width); var x = c.getContext('2d'); x.drawImage(p.img, 0, 0, c.width, c.height);
      (p.boxes || []).forEach(function (b) { x.fillStyle = 'rgba(42,35,30,.85)'; x.fillRect(b.x * c.width, b.y * c.height, b.w * c.width, b.h * c.height); });
    }
    el.addEventListener('click', function (e) {
      if (h.dead) return;
      var b = e.target.closest('[data-pic]'), now = pics.slice(page * PAGE, page * PAGE + PAGE);
      if (b) { var i = +b.getAttribute('data-pic'), p = now[i]; if (p.img) LS.blurPad(p.img.src, p.boxes).then(function (r) { if (r) { p.boxes = r; paint(i, p); } }); return; }
      if (e.target.closest('[data-again]')) { page = 0; draw(); return; }
      if (e.target.closest('[data-back]')) { page--; draw(); return; }
      var n = e.target.closest('[data-next]'); if (!n) return;
      var items = now.map(function (p, i) {
        if (p.bad || el.querySelector('[data-out="' + i + '"]').checked) return { i: p.i, look: 'out' };
        return p.boxes && p.boxes.length ? { i: p.i, look: 'safe', image: LS.smearBoxes(p.img, p.boxes) } : p.kept ? null : { i: p.i, look: 'ok' };
      });
      UI.busy(n, UI.apiQuiet('look_pictures', scanId, items.filter(Boolean))).then(function () {
        items.forEach(function (it, i) { if (it) now[i].look = it.look; now[i].img = null; if (now[i].kept) { now[i].kept = false; now[i].boxes = null; } });
        if ((page + 1) * PAGE < pics.length) { page++; draw(); el.scrollIntoView({ block: 'start', behavior: 'smooth' }); return; }
        if (left()) { page = Math.floor(pics.findIndex(function (p) { return !p.look; }) / PAGE); draw(); return; }
        UI.api('pictures_done', scanId, true).then(function () { draw(true); if (hooks && hooks.done) hooks.done(); });
      });
    });
    return h;
  };
})();
