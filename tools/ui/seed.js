/* Sample member for screenshots (ND check, tools/ui_test.py): signs up, copies three example rooms, makes a home and a
   before and after, shares the home. Resolves to window.SEED = {name: "#address"}. */
(async function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  async function call(fn, ...args) {
    const r = JSON.parse(await window.LS_BRIDGE('call', JSON.stringify({ fn: fn, args: args, quiet: true })));
    if (r.error || (r.result && r.result.ok === false)) throw new Error(fn + ': ' + (r.detail || r.error || r.result.error));
    return r.result;
  }
  const at = (name, id) => '#' + name + '/' + encodeURIComponent(id);
  try {
    if (location.hash !== '#auth/signup') window.UI_READY = false;
    location.hash = '#auth/signup';
    await until(() => window.UI_READY && $$('.au-card input').length >= 3, 'sign-up');
    const inputs = $$('.au-card input[type=text], .au-card input[type=email], .au-card input[type=password]');
    type(inputs[0], 'Sam Rivera'); type(inputs[1], 'shots' + Date.now() + Math.floor(Math.random() * 1e4) + '@example.com'); type(inputs[2], 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7');
    const tick = $('.au-card input[type=checkbox]'); if (tick && !tick.checked) tick.click();
    $$('.anvil-role-btn-block button').find((b) => /Create account/.test(b.textContent)).click();
    await until(() => location.hash === '#home' && window.UI_READY, 'the first page after sign-up', 60000);
    const pub = (await call('list_explore', {})).scans.filter((s) => s.demo).slice(0, 4);
    for (const s of pub) await call('remix', s.token);
    const mine = (await call('get_library')).scans.filter((s) => s.status === 'ready');
    const home = (await call('create_home', 'The flat on Rue Clark', mine.slice(0, 3).map((s) => s.id))).home;
    await call('update_home', home.id, { shared: true, notes: 'Second floor, keys at number 12.' });
    const pair = (await call('create_compare', mine[1].id, mine[0].id, 'Move-in and move-out')).id;
    window.SEED = { home: '#home', scan: at('scan', mine[0].id), place: at('place', home.id), compare: at('compare', pair), shared: '#h/' + home.token, plan: '#plan/' + mine[0].token };
    window.SEED_IDS = { mine: mine, home: home, pair: pair };
    window.UI_READY = false; location.hash = '#explore';   /* so #home loads fresh, with the new rooms */
    await until(() => window.UI_READY, 'Explore');
    return window.SEED;
  } catch (e) { return { error: String(e && e.message || e) }; }
})();
