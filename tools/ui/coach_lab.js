/* Measures the coach's limits (LS.COACH in ls-coach.js): flies through the computer-made example loft along its walk at known
   paces and light, with motion blur and sensor noise, feeds the small grey pictures to the real LS.Coach at three a second, and
   lists what it makes of them. Run: python -I tools/ui_test.py --only coach_lab.js. Resolves to {ok, log}. */
(async function () {
  const log = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms)), end = Date.now() + 60000;
  while (!(window.LS_VIEW_READY && window.LS.lastView && LS.lastView.v) && Date.now() < end) await sleep(200);
  const v = LS.lastView.v, path = v.opts.path, W = 96, H = 72, c = document.createElement('canvas'), x = c.getContext('2d', { willReadFrequently: true }); c.width = W; c.height = H;
  const curve = new THREE.CatmullRomCurve3(path.map((e) => new THREE.Vector3(e[0], e[1], e[2])), true, 'centripetal'), P = v.camera.position;
  v.controls.autoRotate = false; v.stand(path[0].slice(0, 3), [path[0][0] + path[0][3], path[0][1] + path[0][4], path[0][2] + path[0][5]], 62);
  let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
  function dirAt(at) { const f = at * path.length, i = Math.floor(f) % path.length, k = f - Math.floor(f), a = path[i], b = path[(i + 1) % path.length]; return [3, 4, 5].map((q) => a[q] + (b[q] - a[q]) * k); }
  function put(at) { const p = curve.getPointAt(at % 1), d = dirAt(at % 1); P.copy(p); v.camera.lookAt(p.x + d[0], p.y + d[1], p.z + d[2]); v.camera.updateMatrixWorld(); return d; }
  function gray(at, blur, light, noise) {
    const g = new Float32Array(W * H);
    for (let s = 0; s < 3; s++) {
      put(at + blur * s / 3); v.snapshot(W, H, false, 'image/jpeg', 0.5, x);
      const d = x.getImageData(0, 0, W, H).data; for (let q = 0; q < g.length; q++) g[q] += (0.299 * d[q * 4] + 0.587 * d[q * 4 + 1] + 0.114 * d[q * 4 + 2]) / 3;
    }
    let sum = 0; for (let q = 0; q < g.length; q++) { g[q] = Math.max(0, Math.min(255, g[q] * light + rnd() * noise)); sum += g[q]; }
    return [g, sum / g.length];
  }
  const run = (lap, light, noise) => {   /* one lap in `lap` seconds */
    const co = new LS.Coach(), n = Math.min(150, Math.round(lap * 3)), sp = [], jump = [], said = {}; let turn = 0, last = null, br = 0, look = null;
    for (let i = 0; i < n; i++) {
      const at = i / 3 / lap, d = dirAt(at % 1), g = gray(at, 1 / 30 / lap, light, noise); br += g[1] / n;
      if (last) turn += Math.acos(Math.max(-1, Math.min(1, (d[0] * last[0] + d[1] * last[1] + d[2] * last[2]) / (Math.hypot(...d) * Math.hypot(...last))))) * 57.3; last = d;
      if (look) { const s = LS.coachShift(look, g[0]); jump.push([s.far * 3, s.like]); } look = g[0];
      const hint = co.offer(g[0], { t: i * 333, bright: g[1], skip: '', kept: true }, {}); sp.push(co.sp); if (hint) said[hint.id] = (said[hint.id] || 0) + 1;
    }
    const s = sp.slice(4).sort((a, b) => a - b), q = (a, p) => a[Math.floor((a.length - 1) * p)].toFixed(2), like = jump.map((j) => j[1]).sort((a, b) => a - b), far = jump.map((j) => j[0]).sort((a, b) => a - b);
    log.push('lap ' + String(lap).padStart(3) + ' s, light ' + light + ', noise ' + noise + ': turning ' + (turn / (n / 3)).toFixed(0) + ' deg/s, brightness ' + br.toFixed(0) + ', pace p50 ' + q(s, 0.5) + ' p90 ' + q(s, 0.9) + ' max ' + q(s, 1) +
      ', raw p50 ' + q(far, 0.5) + ' p90 ' + q(far, 0.9) + ', alike p10 ' + q(like, 0.1) + ' p50 ' + q(like, 0.5) + ', said ' + JSON.stringify(said) + ', verdict ' + co.verdict().title);
  };
  for (const lap of [90, 60, 45, 34, 25, 18, 12, 8]) run(lap, 1, 8);
  for (const light of [0.6, 0.4, 0.3, 0.2]) run(60, light, 14);
  v.rest();
  return { ok: true, log: log };
})();
