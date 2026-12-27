/* Sample member for screenshots (ND check, tools/ui_test.py): signs up, copies three example rooms, makes a home and a
   before and after, shares the home, saves measurements, doorways, a blurred spot and an inventory, makes and shares a listing package. Resolves to window.SEED = {name: "#address"}. */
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
    const room = mine[0], id = room.id, put = (name, item) => call('change_list', id, name, 'put', item);
    await put('measures', { a: [-2, 0.4, -1.5], b: [-0.2, 0.4, -1.5], label: 'Between the windows' });
    await put('doors', { kind: 'door', label: 'Front door', w: 0.82, h: 2.03 });
    await put('doors', { kind: 'turn', label: 'Stairwell corner', w: 1.05, w2: 0.95, h: 2.4 });
    await call('change_list', id, 'doors', 'put', { kind: 'door', label: 'To the hall', a: [2.4, 0, -0.4], b: [2.4, 0, 0.45] });
    await call('change_list', mine[1].id, 'doors', 'put', { kind: 'door', label: 'From the hall', a: [-1.6, 0, -0.4], b: [-1.6, 0, 0.42] });
    await call('change_mark', id, 'put', { p: [-1.4, 1.2, -1.6], r: 0.25, kind: 'paper' });
    await call('looked_at_room', id, (await call('get_scan', id)).scan.blur.n);
    await call('save_brand', { name: 'Sam Rivera', line: 'Rivera Lettings (example)', phone: '+1 514 555 0100', logo: '', photo: '' });
    await call('update_scan', id, { visibility: 'link', share: { agent: true, listing: 'https://example.com/flat-12' } });
    for (const t of [['Oak table', 780, 'Bought second-hand'], ['Road bike', 1450, ''], ['Armchair', 320.5, '']]) await call('save_thing', null, { name: t[0], value: t[1], currency: 'CAD', note: t[2], scan: id, serial: t[0] === 'Road bike' ? 'WTU123456' : '', bought: '2025-04-02', p: [0.5, 0.5, 0.5] });
    window.UI_READY = false; location.hash = at('package', id);
    await until(() => window.UI_READY, 'the package page');
    await until(() => window.LS_VIEW_READY, 'the package page: 3D', 60000);
    (await until(() => $$('button').find((b) => /Make the package/.test(b.textContent) && b.getClientRects().length), 'Make the package')).click();
    await until(() => $$('.pk-pic img').length === 5 && !$$('.anvil-role-pk-busy').some((e) => e.getClientRects().length), 'five pictures', 90000);
    let pack = (await call('get_pack', id)).pack;
    for (const p of pack.pictures) pack = (await call('update_pack', pack.id, { looked: { i: p.i, h: p.url.split('&h=')[1], on: true } })).pack;
    pack = (await call('update_pack', pack.id, { shared: true, notes: 'Third floor, free from March. An example.' })).pack;
    window.SEED = { home: '#home', scan: at('scan', mine[0].id), place: at('place', home.id), compare: at('compare', pair), shared: '#h/' + home.token, plan: '#plan/' + mine[0].token,
      privacy: at('privacy', id), package: at('package', id), pack: '#pack/' + pack.token, list: '#list/' + room.token, things: '#things', thingsroom: at('things', id), room: '#s/' + room.token };
    window.SEED_IDS = { mine: mine, home: home, pair: pair };
    window.UI_READY = false; location.hash = '#explore';   /* so #home loads fresh, with the new rooms */
    await until(() => window.UI_READY, 'Explore');
    return window.SEED;
  } catch (e) { return { error: String(e && e.message || e) }; }
})();
