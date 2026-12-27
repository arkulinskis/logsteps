/* ls-coach.js: the coach on a scan walk. It looks at the small grey pictures the frame keeper already makes (96 x 72, about three a
   second) and at the phone's motion sensors when there are any, and says one calm thing at a time.

   var c = new LS.Coach();
   c.offer(gray, {t (ms), bright (0-255), skip: "" | "blur" | "still", kept}, {rate (degrees a second), heading (0-360 or null), pitch (degrees, up = +, or null)})
        -> {id, text, warn} while there is something to say, else null
   c.verdict(motionSeen) -> {ok, title, lines, weak: [{a, b, why}] (stretches of KEPT frames to walk again), counts (for the scan's page)}
   c.splice(a, b, other)  the frames a..b were walked again: their notes are replaced by the other coach's

   The limits (LS.COACH) were measured on walks we made ourselves: flights through a computer-made room at known speeds and light,
   with motion blur and noise (tools/ui/coach_lab.js). They are estimates, not a promise about the finished room. */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {}, W = 96, H = 72, FOV = 62;
  LS.COACH = {
    fast: 0.42, calm: 0.3,         /* picture widths a second: above the first we speak up, below the second we stop */
    dark: 52, light: 64,           /* mean brightness, 0 to 255 */
    jump: 0.42,                    /* two kept pictures share less than about half: the 3D can tear there */
    match: 0.3,                    /* how alike two pictures must look to be called the same view */
    down: -24, up: 18              /* degrees the phone has to tilt to catch floor and ceiling */
  };
  /* how far one small picture has moved against another: both shrunk to 48 x 36, every shift tried in steps of 2, then the best one
     refined. like = how well they then agree (-1 to 1) */
  var LW = 48, LH = 36;
  function look(g) {
    var a = new Float32Array(LW * LH), x, y;
    for (y = 0; y < LH; y++) for (x = 0; x < LW; x++) { var o = y * 2 * W + x * 2; a[y * LW + x] = (g[o] + g[o + 1] + g[o + W] + g[o + W + 1]) / 4; }
    return a;
  }
  function agree(a, b, dx, dy, st) {
    var sa = 0, sb = 0, aa = 0, bb = 0, ab = 0, n = 0;
    for (var y = Math.max(0, -dy); y < Math.min(LH, LH - dy); y += st) for (var x = Math.max(0, -dx); x < Math.min(LW, LW - dx); x += st) {
      var p = a[y * LW + x], q = b[(y + dy) * LW + x + dx]; sa += p; sb += q; aa += p * p; bb += q * q; ab += p * q; n++;
    }
    var va = aa - sa * sa / n, vb = bb - sb * sb / n;
    return va < n * 2 || vb < n * 2 ? 0 : (ab - sa * sb / n) / Math.sqrt(va * vb);
  }
  function shift(a, b) {
    var best = -2, at = [0, 0], dx, dy, c;
    function tryAt(x, y, st) { c = agree(a, b, x, y, st) - (Math.abs(x) + Math.abs(y)) * 0.002; if (c > best) { best = c; at = [x, y]; } }
    for (dy = -8; dy <= 8; dy += 2) for (dx = -30; dx <= 30; dx += 2) tryAt(dx, dy, 2);
    var m = at; best = -2;
    for (dy = -1; dy <= 1; dy++) for (dx = -1; dx <= 1; dx++) tryAt(m[0] + dx, m[1] + dy, 1);
    return { x: at[0] / LW, y: at[1] / LH, like: best, xl: best, far: Math.max(Math.abs(at[0]) / LW, Math.abs(at[1]) / LH * 0.75) };
  }
  LS.coachShift = function (g1, g2) { return shift(look(g1), look(g2)); };

  function Coach(opts) {
    this.o = opts || {}; this.log = []; this.first = []; this.last = null; this.sp = 0; this.br = null; this.bl = 0; this.peak = 0; this.skips = 0;
    this.on = {}; this.say = null; this.quiet = 0; this.yaw = 0; this.sect = {}; this.sensor = false; this.low = this.high = false; this.pitchSeen = false;
    this.count = { fast: 0, dark: 0, blur: 0 }; this.newest = 0; this.t0 = null; this.turned = 0; this.closed = false;
  }
  LS.Coach = Coach;
  Coach.prototype._flag = function (id, v, on, off) { var was = !!this.on[id], is = was ? v > off : v > on; if (is && !was && this.count[id] != null) this.count[id]++; this.on[id] = is; return is; };
  Coach.prototype.offer = function (g, f, m) {
    var K = LS.COACH, self = this, t = f.t, cur = look(g), speed = 0;
    m = m || {};
    if (self.t0 == null) { self.t0 = t; self.newest = t; }
    if (self.last) {
      var dt = Math.max(0.05, (t - self.lastT) / 1000), s = shift(self.last, cur);
      speed = s.like > K.match ? s.far / dt : 0;
      if (s.like <= K.match && self.lastBright > 20 && f.skip !== 'still') speed = Math.max(speed, 0.55 / dt);   /* nothing in common any more */
      if (s.xl > K.match) { self.yaw += -s.x * FOV; self.turned += Math.abs(s.x) * FOV; }
    }
    if (m.rate) speed = Math.max(speed * 0.5, Math.min(m.rate / FOV, 3), speed > 1 ? speed : 0);
    self.last = cur; self.lastT = t; self.lastBright = f.bright;
    self.raw = (self.raw || []).concat(Math.min(speed, 2.5)).slice(-3);   /* the middle one of three: a single odd picture isn't a fast walk */
    self.sp += (self.raw.slice().sort(function (p, q) { return p - q; })[self.raw.length >> 1] - self.sp) * 0.7; self.peak = Math.max(self.peak, self.sp);
    self.br = self.br == null ? f.bright : self.br + (f.bright - self.br) * 0.4;
    self.bl += ((f.skip === 'blur' ? 1 : 0) - self.bl) * 0.35; if (f.skip === 'blur') self.skips++;
    if (m.heading != null) self.sensor = true;
    var head = m.heading != null ? m.heading : ((self.yaw % 360) + 360) % 360, sec = Math.floor(head / 30) % 12;
    if (!self.sect[sec]) { self.sect[sec] = 1; self.newest = t; }
    if (m.pitch != null) { self.pitchSeen = true; if (m.pitch < K.down) self.low = true; if (m.pitch > K.up) self.high = true; }
    if (f.kept) {
      var j = self.keptLook ? shift(self.keptLook, cur) : null;
      self.log.push({ t: t, bright: f.bright, peak: self.peak, far: j ? (j.like > K.match ? j.far : 0.6) : 0, skips: self.skips, look: cur });
      self.keptLook = cur; self.peak = self.sp; self.skips = 0;
      if (self.first.length < 4) self.first.push(cur);
    }
    var secs = (t - self.t0) / 1000, round = Object.keys(self.sect).length;
    if (secs > 20 && round >= 8 && self.first.length) self.closed = self.first.some(function (a) { var q = shift(a, cur); return q.like > 0.62 && q.far < 0.3; }) || (self.closed && t - self.closedAt < 4000);
    if (self.closed && !self.closedAt) self.closedAt = t;
    var fast = self._flag('fast', self.sp, K.fast, K.calm), dark = self._flag('dark', -self.br, -K.dark, -K.light), blur = self._flag('blur', self.bl, 0.62, 0.25);
    var say = fast ? { id: 'fast', text: 'Slower, please. Let the room pass gently', warn: true }
      : blur ? { id: 'blur', text: 'Hold the phone steady for a moment', warn: true }
      : dark ? { id: 'dark', text: 'It\'s dark here. Can you switch a light on?', warn: true }
      : f.skip === 'still' && t - (self.moved || self.t0) > 6000 ? { id: 'still', text: 'Keep walking slowly along the wall' }
      : secs > 22 && self.pitchSeen && !self.low ? { id: 'floor', text: 'Tip the phone down for a few steps, so the floor is in it' }
      : secs > 30 && self.pitchSeen && !self.high ? { id: 'ceiling', text: 'Now tip it up a little, for the corners under the ceiling' }
      : secs > 35 && round >= 5 && round < 11 && t - self.newest > 9000 ? { id: 'round', text: 'One side of the room hasn\'t been in the picture yet' }
      : secs > 30 && round >= 11 && !self.closed ? { id: 'ends', text: 'Nearly there. Walk back to where you started, then stop' }
      : self.closed && secs > 25 ? { id: 'done', text: 'You\'re back at the start. You can stop here' } : null;
    if (f.skip !== 'still') self.moved = t;
    /* one thing at a time: it stays a while, and the next one waits a moment; only "slower" may cut in */
    var now = self.say;
    if (now && t - now.at < 2600 && !(say && say.id === 'fast' && now.id !== 'fast')) return now;
    if (now && say && now.id === say.id) { if (say.warn || t - now.at < 6000) return now; }
    if (now) { self.said = self.said || {}; self.said[now.id] = t; self.say = null; self.quiet = t; }
    if (say && t - self.quiet >= 1500 && (say.warn || t - ((self.said || {})[say.id] || -1e9) > 14000)) { self.say = Object.assign({ at: t }, say); return self.say; }
    return null;
  };
  Coach.prototype.coverage = function () { return Object.keys(this.sect).length / 12; };
  Coach.prototype.splice = function (a, b, other) {
    Array.prototype.splice.apply(this.log, [a, b - a + 1].concat(other.log));
    var self = this, K = LS.COACH; Object.keys(other.sect).forEach(function (k) { if (self.sensor && other.sensor) self.sect[k] = 1; });
    self.low = self.low || other.low; self.high = self.high || other.high; self.redone = (self.redone || 0) + 1;
    [a, a + other.log.length].forEach(function (i) { if (i > 0 && self.log[i]) { var j = shift(self.log[i - 1].look, self.log[i].look); self.log[i].far = j.like > K.match ? j.far : 0.6; self.log[i].seam = true; } });
  };
  Coach.prototype.verdict = function () {
    var K = LS.COACH, log = this.log, n = log.length, bad = [], i, weak = [], lines = [], round = this.coverage();
    for (i = 0; i < n; i++) bad.push(i && log[i].far > K.jump ? 'jump' : log[i].skips >= 5 ? 'blur' : log[i].bright < K.dark - 12 ? 'dark' : '');
    for (i = 0; i < n; i++) {
      if (!bad[i]) continue;
      var a = i, b = i, kinds = {}, c = 0;
      for (var k = i; k < n && k - b <= 5; k++) if (bad[k]) { b = k; kinds[bad[k]] = (kinds[bad[k]] || 0) + 1; c++; }
      var why = Object.keys(kinds).sort(function (p, q) { return kinds[q] - kinds[p]; })[0];
      if (c >= (why === 'dark' ? 8 : 2)) weak.push({ a: Math.max(0, a - 1), b: b, why: why, n: c });
      i = b;
    }
    var WHY = { jump: 'you moved too fast, so the pictures hardly overlap', blur: 'most pictures were blurred', dark: 'it was too dark' };
    var at = function (w) { return Math.round((log[w.a].t - log[0].t) / 1000); };
    weak.sort(function (p, q) { return q.n - p.n; });
    weak.slice(0, 3).forEach(function (w) { w.text = 'Around ' + at(w) + ' to ' + Math.max(at(w) + 1, Math.round((log[w.b].t - log[0].t) / 1000)) + ' seconds in, ' + WHY[w.why] + '.'; lines.push(w.text); });
    var few = n < 40;
    if (few) lines.push('It\'s short: ' + n + ' sharp pictures. A whole room usually needs 60 or more.');
    if (n >= 12 && round < 0.75) lines.push((this.sensor ? 'You faced ' : 'Going by the pictures, you faced ') + 'about ' + Math.round(round * 100) + '% of the directions. What was behind you will be missing. That\'s fine for one wall or a corner.');
    if (this.pitchSeen && !this.low) lines.push('The floor was hardly in the picture.');
    if (round >= 0.9 && !this.closed && n >= 40) lines.push('You didn\'t finish where you started, so the first and last wall may not meet exactly.');
    return { ok: !weak.length && !few, weak: weak, lines: lines, title: weak.length ? (weak.length > 1 ? 'Walk some parts again' : 'Walk one part again') : few ? 'A bit short' : 'Good to send',
             counts: { fast: this.count.fast, dark: this.count.dark, blur: this.count.blur, round: Math.round(round * 100), ends: this.closed ? 1 : 0, redone: this.redone || 0 } };
  };

  /* a tone, a voice from the phone itself, a buzz: all off until chosen, remembered in this browser */
  LS.coachVoice = {
    get: function (k) { try { return localStorage.getItem('ls.coach.' + k) || ''; } catch (e) { return ''; } },
    set: function (k, v) { try { localStorage.setItem('ls.coach.' + k, v); } catch (e) { /* private window */ } },
    voice: function () { var l = window.speechSynthesis ? speechSynthesis.getVoices() : []; return l.filter(function (v) { return v.localService && /^en/i.test(v.lang); })[0] || null; },
    tell: function (hint) {
      var how = this.get('sound');
      if (this.get('buzz') === '1' && navigator.vibrate) navigator.vibrate(hint.warn ? [40, 60, 40] : 40);
      if (how === 'voice' && this.voice()) { speechSynthesis.cancel(); var u = new SpeechSynthesisUtterance(hint.text); u.voice = this.voice(); u.lang = u.voice.lang; u.rate = 0.95; speechSynthesis.speak(u); }
      else if (how) {
        try {
          var A = this.ctx = this.ctx || new (window.AudioContext || window.webkitAudioContext)(), o = A.createOscillator(), g = A.createGain(), t = A.currentTime;
          A.resume(); o.type = 'sine'; o.frequency.value = hint.warn ? 392 : 587; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.16, t + 0.03); g.gain.exponentialRampToValueAtTime(0.001, t + 0.5);
          o.connect(g); g.connect(A.destination); o.start(t); o.stop(t + 0.55);
        } catch (e) { /* no sound here */ }
      }
    }
  };

  /* The landing page: practise the walk in the example room. The view flies along the example's walk at the speed and light you choose, and
     the real coach watches it. v = the viewer; el gets the sliders and the words. */
  LS.coachDemo = function (v, el) {
    var path = v.opts.path || [], P = v.camera.position, c = document.createElement('canvas'), x = c.getContext('2d', { willReadFrequently: true }), mid = document.createElement('canvas'), mx = mid.getContext('2d');
    c.width = W; c.height = H; if (path.length < 2) return null;
    var h = { dead: false, coach: new LS.Coach(), speed: 1, light: 1 }, at = 0, lastAt = 0, raf, pts = path.map(function (e) { return new THREE.Vector3(e[0], e[1], e[2]); }), curve = new THREE.CatmullRomCurve3(pts, true, 'centripetal');
    el.innerHTML = '<p class="cd-say" role="status" data-say>Drag the sliders and see what the coach says.</p><div class="cd-row"><label><span>Your pace</span><input type="range" min="0.4" max="5" step="0.1" value="1" data-speed></label>' +
      '<label><span>Light</span><input type="range" min="0.08" max="1" step="0.02" value="1" data-light></label></div>';
    var say = el.querySelector('[data-say]'), veil = document.createElement('div'); veil.className = 'cd-veil'; v.el.appendChild(veil);
    v.stand(path[0].slice(0, 3), [path[0][0] + path[0][3], path[0][1] + path[0][4], path[0][2] + path[0][5]], 58); v.controls.enabled = false;
    el.addEventListener('input', function (e) { if (e.target.matches('[data-speed]')) h.speed = +e.target.value; if (e.target.matches('[data-light]')) { h.light = +e.target.value; veil.style.opacity = (1 - h.light) * 0.92; } });
    var t0 = performance.now();
    (function step() {
      if (h.dead || v.gone) return;
      raf = requestAnimationFrame(step);
      var now = performance.now(), dt = Math.min(0.1, (now - t0) / 1000); t0 = now; at = (at + dt * h.speed / 34) % 1;
      var fi = at * path.length, i = Math.floor(fi), k = fi - i, a = path[i % path.length], b = path[(i + 1) % path.length], p = curve.getPointAt(at);
      P.copy(p); v.camera.lookAt(p.x + a[3] + (b[3] - a[3]) * k, p.y + a[4] + (b[4] - a[4]) * k, p.z + a[5] + (b[5] - a[5]) * k); v.needs = true;
      if (now - lastAt < 330) return;
      lastAt = now;
      /* the room is drawn as dots: averaged down in halves, or the dots glitter in the small picture and nothing matches */
      var from = v.renderer.domElement, big = 8; mid.width = W * big; mid.height = H * big; mx.drawImage(from, 0, 0, W * big, H * big);
      for (; big > 1; big /= 2) mx.drawImage(mid, 0, 0, W * big, H * big, 0, 0, W * big / 2, H * big / 2);
      x.drawImage(mid, 0, 0, W, H, 0, 0, W, H);
      var d = x.getImageData(0, 0, W, H).data, g = new Float32Array(W * H), s = 0; for (var q = 0; q < g.length; q++) { g[q] = (0.299 * d[q * 4] + 0.587 * d[q * 4 + 1] + 0.114 * d[q * 4 + 2]) * h.light; s += g[q]; }
      var hint = h.coach.offer(g, { t: now, bright: s / g.length, skip: '', kept: true }, {});
      if (h.coach.log.length > 60) h.coach.log.shift();
      say.textContent = hint && hint.warn ? hint.text : 'Good pace, good light. Keep going like this'; say.classList.toggle('warn', !!(hint && hint.warn));
    })();
    h.dispose = function () { h.dead = true; cancelAnimationFrame(raf); veil.remove(); el.innerHTML = ''; if (!v.gone) v.rest(); };
    return h;
  };
})();
