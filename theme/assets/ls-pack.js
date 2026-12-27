/* ls-pack.js: the pictures and the download of a listing package (Pages/Pack).
   LS.packViews(viewHandle, n) -> json [null (the whole room from outside), {p, to}, ...]
   LS.packShot(viewHandle, viewJson | "now") -> a JPEG data URL, 1500 x 1000, with the blurred spots already in it
   LS.packZip(filesJson [{name, url | text}], planHandle, name) -> Promise true: everything in one .zip, made in the browser */
(function () {
  'use strict';
  var LS = window.LS = window.LS || {}, W = 1500, H = 1000;
  LS.packViews = function (h, n) {
    var v = h.v, views = v.goodViews(Math.max(1, n - 1));
    v.rest();
    return JSON.stringify([null].concat(views.map(function (w) { return { p: w.p, to: w.to }; })));
  };
  LS.packShot = function (h, view) {
    var v = h.v, w = view === 'now' ? null : JSON.parse(view), q = 0.88, url;
    v.controls.autoRotate = false;
    if (view !== 'now') { if (w) v.stand(w.p, w.to, 62); else { v.rest(); v.fit(); } }
    do { url = v.shoot(W, H, q); q -= 0.12; } while (url.length > 1100000 && q > 0.4);
    if (view !== 'now') v.rest();
    return url;
  };
  LS.packZip = function (filesJson, plan, name) {
    return Promise.all(JSON.parse(filesJson).map(function (f) {
      if (f.text != null) return { name: f.name, data: '\ufeff' + f.text };
      if (f.url.indexOf('data:') === 0) return { name: f.name, data: f.url };
      return fetch(f.url).then(function (r) { if (!r.ok) throw new Error('A picture couldn\'t be loaded. Reload the page and try again.'); return r.arrayBuffer(); })
        .then(function (b) { return { name: f.name, data: new Uint8Array(b) }; });
    })).then(function (files) {
      if (plan && plan.canvas && plan.canvas.parentNode) files.push({ name: 'floor plan.png', data: plan.png() });
      LS.saveBlob(LS.zip(files), name); return true;
    });
  };
})();
