/* Accessibility (axe, WCAG 2.2 A + AA, light and dark) on the pages of New Dawn round 2, and one small real test each of what a
   person can't see by hand: the way-in sums, two people saving at once on the real server, joined doors, the coach.
   Run: python -I tools/ui_test.py --only a11y.js. Resolves to {ok, log}. */
(async function () {
  /*AXE*/
  /*SEED*/
  const log = [], bad = [];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const vis = (e) => e && e.getBoundingClientRect().width > 0;
  const ascii = (s) => String(s).normalize('NFD').replace(/[^\x20-\x7e]/g, '');
  const ok = (cond, msg) => { if (cond) log.push('ok   ' + msg); else { bad.push(msg); log.push('FAIL ' + msg); } };
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  async function page(hash, ready) {
    if (location.hash !== hash) window.UI_READY = false;
    location.hash = hash;
    await until(() => window.UI_READY && location.hash === hash && (!ready || ready()), hash, 60000);
    await sleep(900);
  }
  if (!window.axe) { const s = document.createElement('script'); s.textContent = window.__AXE_SRC; document.head.appendChild(s); }

  async function scan(hash, ready) {
    await page(hash, ready);
    for (const theme of ['light', 'dark']) { window.UI.setTheme(theme); await sleep(900); /* let colour transitions and toasts settle */ await axeRun(hash + ' ' + theme); }
    window.UI.setTheme('auto');
  }
  async function axeRun(hash) {
    const res = await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] },
    });
    let serious = 0;
    for (const v of res.violations) {
      const wcag = v.tags.some((t) => /^wcag2/.test(t));
      const fail = wcag && (v.impact === 'serious' || v.impact === 'critical');
      const where = v.nodes.slice(0, 2).map((n) => ascii(n.target.join(' ')).slice(0, 70)).join(' | ');
      log.push((fail ? 'FAIL ' : 'note ') + hash + ' ' + v.id + ' (' + v.impact + ', ' + v.nodes.length + 'x): ' + where);
      if (fail) {
        serious++; bad.push(hash + ' ' + v.id);
        for (const n of v.nodes.slice(0, 3)) log.push('       ' + ascii(n.html).replace(/\s+/g, ' ').slice(0, 150) + ' :: ' + ascii((n.failureSummary || '').split(/\n/).slice(1).join(' ')).slice(0, 150));
      }
    }
    if (!serious) log.push('ok   ' + hash + ': no serious WCAG problems (' + res.passes.length + ' rules pass)');
  }

  async function call(fn, ...args) {
    const r = JSON.parse(await window.LS_BRIDGE('call', JSON.stringify({ fn: fn, args: args, quiet: true })));
    if (r.error) throw new Error(fn + ': ' + (r.detail || r.error)); return r.result;
  }
  const button = (re) => $$('button').find((b) => re.test(b.textContent.trim()) && b.getClientRects().length);
  const step = (s) => { window.__STEP = s; };
  try {
    const only = window.__ONLY || '';
    await scan('#landing', () => window.LS_VIEW_READY);
    step('practise'); button(/Practise the walk/).click();
    const speed = await until(() => $('[data-speed]'), 'the practice sliders');
    await sleep(2500); const calm = $('[data-say]').textContent;
    speed.value = 5; speed.dispatchEvent(new Event('input', { bubbles: true }));
    const said = await until(() => /Slower/.test($('[data-say]').textContent) && $('[data-say]').textContent, 'the coach to say slower', 15000).catch(() => 'said: ' + $('[data-say]').textContent);
    ok(/Good pace/.test(calm), 'coach at a calm pace: ' + ascii(calm)); ok(/Slower/.test(said), 'coach at a fast pace: ' + ascii(said));
    speed.value = 1; speed.dispatchEvent(new Event('input', { bubbles: true }));
    const light = $('[data-light]'); light.value = 0.1; light.dispatchEvent(new Event('input', { bubbles: true }));
    const dark = await until(() => /dark/.test($('[data-say]').textContent), 'the coach to say dark', 15000).then(() => true, () => false); ok(dark, 'coach in the dark: ' + ascii($('[data-say]').textContent));
    await axeRun('practise the walk');
    button(/Leave the room/).click(); await sleep(400);
    /* sums stated as facts: known answers */
    const near = (a, b) => Math.abs(a - b) < 0.01;
    ok(near(LS.cornerMax(1, 1, 0), 2.8284) && near(LS.cornerMax(1, 1, 0.5), 1.8284), 'hallway corner: longest piece ' + LS.cornerMax(1, 1, 0).toFixed(3) + ' and ' + LS.cornerMax(1, 1, 0.5).toFixed(3) + ' m');
    const way = (b, d, src) => JSON.parse(LS.wayIn(JSON.stringify(b), JSON.stringify(d), 1, src || 'phone')).doors.map((x) => x.verdict).join(',');
    const sofa = { w: 2.2, d: 0.95, h: 0.85 };
    ok(way(sofa, [{ kind: 'door', w: 1, h: 2 }, { kind: 'door', w: 0.7, h: 2 }, { kind: 'turn', w: 1, w2: 1, h: 2.1 }]) === 'ok,no,no', 'way in, typed sizes: ' + way(sofa, [{ kind: 'door', w: 1, h: 2 }, { kind: 'door', w: 0.7, h: 2 }, { kind: 'turn', w: 1, w2: 1, h: 2.1 }]));
    ok(way(sofa, [{ kind: 'door', a: [0, 0, 0], b: [0.88, 0, 0], h: 2 }], 'estimated') === 'tight', 'way in, a doorway marked in the scan 3 cm wider than needed: tight');

    await scan('#pack/example', () => $$('.pk-pic img').length === 5 && $('.pl-canvas'));
    step('seed'); const S = await window.__SEED(); if (S.error) throw new Error('seed: ' + S.error);
    const id = window.SEED_IDS.mine[0].id;
    /* four saves at the same moment, on the real server */
    const n0 = (await call('get_scan', id)).scan.measures.length;
    await Promise.all([1, 2, 3, 4].map((i) => call('change_list', id, 'measures', 'put', { a: [0, 0, 0], b: [i, 0, 0], label: 'Same moment ' + i })));
    const n1 = (await call('get_scan', id)).scan.measures.length; ok(n1 === n0 + 4, 'four measurements saved at once: ' + n0 + ' + 4 = ' + n1);
    for (const [name, ready] of [['scan', () => $('.sc-meas') && window.LS_VIEW_READY], ['privacy', () => $('.pv-mark') && window.LS_VIEW_READY], ['package', () => $$('.pk-pic img').length === 5 && $('.pl-canvas')],
      ['pack', () => $('.ac-card') && $('.pl-canvas')], ['room', () => $('.ac-card')], ['list', () => $$('.sl-row').length > 6], ['things', () => $$('.tg-row').length === 3], ['thingsroom', () => window.LS_VIEW_READY], ['place', () => $('.pc-join')], ['profile', () => 1]]) {
      step(name); await scan(S[name] || '#' + name, ready);
    }
    step('join'); await page(S.place, () => window.LS && LS.lastTable && LS.lastTable.items.filter((i) => i.doors && i.doors.length).length === 2);
    button(/Join them here/).click(); await sleep(1500);
    ok(JSON.parse(LS.lastTable.joined()).length === 1 && /Joined now/.test(document.body.innerText), 'two rooms joined at their doors: ' + LS.lastTable.joined());
    step('find'); await page(S.privacy, () => window.LS_VIEW_READY); button(/Search this room/).click();
    await until(() => button(/Look again/), 'the search', 120000); ok(true, 'search on this device: ' + ascii($$('.anvil-role-fine-print').map((e) => e.innerText).find((t) => /look at|found nothing/.test(t))));
    step('way in dialog'); await page(S.scan, () => window.LS_VIEW_READY); button(/The way in/).click();
    await until(() => $('.wi-dlg'), 'the way in'); await sleep(500); await axeRun('the way in (dialog)'); $$('.wi-dlg button').find((b) => /^Close$/.test(b.textContent.trim())).click(); await sleep(500);
    await page(S.things); button(/Add a thing/).click(); await until(() => $('.tg-dlg'), 'add a thing'); await sleep(500); await axeRun('add a thing (dialog)');
  } catch (e) { bad.push(String(e && e.message || e)); log.push('FAIL at ' + window.__STEP + ': ' + ascii(e && e.message || e)); }
  return { ok: !bad.length, log: log };
})();
