const { C, W, H, clamp, out, io, lerp, usd } = require('../../lib/engine');
const M = require('./model.json');
const L1 = C.blue, L2 = C.amber, L3 = C.teal;
const mono = 'M6';
const S = module.exports = {};
// T(id, sentence=0) -> start second ; E(id) -> end second
function row(g, x, y, w, a, b, c, col = C.ink, size = 30) { g.t(a, x, y, size, col, 'N6'); g.t(b, x + w * .68, y, size, C.slate, mono, 'right'); g.t(c, x + w, y, size, col, mono, 'right'); }
function letter(g, hot) { // 800 x 760
  g.doc(800, 760, 'ANNUAL ESCROW ACCOUNT STATEMENT');
  g.t('Dear homeowner,', 44, 150, 30, C.slate, 'N6'); g.t('Your monthly payment is changing.', 44, 192, 30, C.slate, 'N6');
  g.t('NOW', 44 + 712 * .68, 270, 24, C.slate, 'N7', 'right'); g.t('NEW', 756, 270, 24, C.slate, 'N7', 'right');
  g.l(44, 288, 756, 288, C.mist, 3);
  row(g, 44, 345, 712, 'Principal & interest', usd(M.PI, 2), usd(M.PI, 2)); row(g, 44, 410, 712, 'Escrow', usd(450, 2), usd(M.pay2 - M.PI, 2));
  g.l(44, 440, 756, 440, C.ink, 3); row(g, 44, 500, 712, 'Total payment', usd(M.pay1, 2), usd(M.pay2, 2), C.ink, 34);
  g.r(44, 560, 712, 120, hot ? C.red : C.paper, 10); g.t('Increase per month', 74, 635, 32, hot ? C.white : C.ink, 'N7'); g.t('+' + usd(M.increase, 2), 726, 638, 46, hot ? C.white : C.ink, mono, 'right');
}
// ---------------------------------------------------------------- hook
S.hook = { bg: C.paper, draw(g, t, T, E) {
  const p = out((t - T('a1') + .3) / .9), shift = io((t - T('a3')) / .7);
  g.at(lerp(150, 110, shift), lerp(1150, 165, p), () => letter(g, t > T('a3', 0) + 2.6), 1, -.018);
  const x = 1060, e = T('a3') - .25;
  g.in(t, T('a1') + .9, () => { g.t('FIXED RATE', x, 300, 116, C.ink, 'A9'); g.t('6.5%  ·  30 years', x + 4, 365, 44, C.slate, mono); }, { end: e });
  ['Rate hasn’t moved', 'Loan hasn’t changed', 'Never missed a payment'].forEach((s, i) => g.in(t, T('a2', i), () => { g.circ(x + 34, 500 + i * 110, 34, C.teal); g.check(x + 32, 500 + i * 110, 34, C.white, (t - T('a2', i) - .1) / .4); g.t(s, x + 96, 516 + i * 110, 48, C.ink, 'A6'); }, { end: e }));
  g.pop(t, T('a3') + 2.6, x + 370, 480, () => { g.t('+$233', 0, 50, 230, C.red, 'A9', 'center'); }, T('a4') - .2);
  g.pop(t, T('a3', 1), x + 370, 650, () => { g.r(-190, -58, 380, 96, C.ink, 48); g.t('EVERY MONTH', 0, 12, 44, C.white, 'A8', 'center'); }, T('a4') - .2);
  const bx = 1090, base = 850, k = 2.45;
  g.in(t, T('a4', 1), () => { const h = 100 * k * out((t - T('a4', 1)) / .8); g.r(bx, base - h, 260, h, L1); g.t('+$100', bx + 130, base - h - 24, 68, C.ink, 'A9', 'center'); g.t('what the bills rose', bx + 130, base + 50, 34, C.slate, 'N6', 'center'); });
  g.in(t, T('a4', 1) + 1.2, () => { const h = 233 * k * out((t - T('a4', 1) - 1.2) / .8), q = clamp((t - T('a5')) / .4); g.r(bx + 380, base - h, 260, h, C.red); if (q) g.a(q, () => { g.r(bx + 380, base - 233 * k, 260, 133 * k, C.white); g.hatch(bx + 380, base - 233 * k, 260, 133 * k, C.red); g.sr(bx + 380, base - 233 * k, 260, 133 * k, C.red, 6); g.r(bx + 380, base - 100 * k, 260, 100 * k, L1); }); g.t('+$233', bx + 510, base - h - 24, 68, C.red, 'A9', 'center'); g.t('what the letter wants', bx + 510, base + 50, 34, C.slate, 'N6', 'center'); });
  g.pop(t, T('a5') + .5, bx + 510, base - 166 * k, () => { g.r(-112, -62, 224, 124, C.white, 16); g.t('$133?', 0, 24, 70, C.ink, 'A9', 'center'); });
} };
// ---------------------------------------------------------------- promise
S.promise = { bg: C.ink, draw(g, t, T, E) {
  const e = T('b2') - .2;
  ['A mistake', 'A hidden fee'].forEach((s, i) => { const s0 = T('b1', i) + (i ? .3 : .1); g.in(t, s0, () => { const w = g.w(s, 150, 'A9'); g.t(s, 160, 430 + i * 230, 150, C.white, 'A9'); g.l(150, 380 + i * 230, 150 + (w + 20) * io((t - s0 - .7) / .4), 380 + i * 230, C.red, 18); }, { end: e }); });
  g.in(t, T('b2'), () => { g.t('It’s a formula.', 160, 300, 130, C.white, 'A9'); });
  g.in(t, T('b2', 1) + .5, () => { g.r(160, 390, 640, 240, C.night, 16); g.t('FEDERAL REGULATION', 205, 455, 30, C.amber, 'N7'); g.t('12 CFR', 205, 530, 62, C.white, mono); g.t('§ 1024.17', 205, 598, 62, C.white, mono); });
  g.in(t, T('b2', 1) + 1.8, () => { 'JFMAMJJASOND'.split('').forEach((m, i) => { const x = 960 + (i % 4) * 205, y = 390 + (i / 4 | 0) * 165; const on = t > T('b3') + .6 + i * .16, last = i === 11; g.r(x, y, 185, 145, on ? (last ? C.red : L1) : C.night, 12); g.t(m, x + 92, y + 98, 70, on ? C.white : '#6F859B', 'A8', 'center'); }); });
  g.in(t, T('b3'), () => { g.t('Let’s run it.', 160, 790, 84, C.amber, 'A9'); });
} };
// ---------------------------------------------------------------- split
S.split = { bg: C.white, draw(g, t, T, E) {
  g.r(0, 890, W, 190, C.paper);
  const go = io((t - T('c7')) / .8);
  g.pop(t, T('c1') + .1, 330, 890, () => g.at(0, 0, () => g.house({ body: C.paper }), 1.55));
  g.in(t, T('c1', 1), () => g.t('EXAMPLE HOUSE', 330, 960, 34, C.slate, 'N7', 'center'));
  g.in(t, T('c1') + .6, () => { g.t('What do you', 640, 440, 130, C.ink, 'A9'); g.t('actually pay?', 640, 580, 130, L1, 'A9'); }, { end: T('c2') - .2 });
  g.in(t, T('c2'), () => { g.t('$320,000 loan', 640, 190, 66, C.ink, 'A8'); g.t('6.5%  ·  30 years', 640, 250, 40, C.slate, mono); });
  const k = .47, x = 640, y = 420, pw = M.PI * k * io((t - T('c3')) / 1);
  if (t > T('c3')) { g.r(x, y, pw, 190, C.ink); g.in(t, T('c3') + .8, () => { g.t(usd(M.PI), x + 36, y + 95, 76, C.white, 'A9'); g.t('principal + interest', x + 38, y + 148, 36, C.mist, 'N6'); }); }
  if (t > T('c5')) { const q = io((t - T('c5') - .5) / .7); g.r(x + M.PI * k + 8, y, 450 * k * q, 190, L1); g.in(t, T('c6'), () => { g.t('$450', x + M.PI * k + 28, y + 95, 66, C.white, 'A9'); g.t('escrow', x + M.PI * k + 30, y + 148, 36, C.white, 'N6'); }); }
  g.in(t, T('c4'), () => { g.r(x, y - 66, 330, 54, L3, 27); g.t('SAME FOR 30 YEARS', x + 165, y - 28, 30, C.white, 'N7', 'center'); }, { end: T('c5') - .1 });
  g.in(t, T('c5') + .6, () => { g.t('Payment', x, y - 34, 40, C.slate, 'N6'); g.t(usd(M.pay1), x + 160, y - 28, 72, C.ink, 'A9'); }, { end: T('c8') - .1 });
  const ex = x + M.PI * k + 112;
  g.arrow(ex, y + 200, ex - 330, 690, out((t - T('c7', 1)) / .5), L1); g.arrow(ex, y + 200, ex - 10, 690, out((t - T('c7', 2) - 1.4) / .5), L1);
  g.pop(t, T('c7', 2), ex - 380, 890, () => { g.at(0, 0, () => g.county(C.ink, C.white), .75); }); g.in(t, T('c7', 2), () => g.t('property tax', ex - 380, 950, 38, C.ink, 'N7', 'center'));
  g.pop(t, T('c7', 2) + 1.4, ex - 10, 890, () => g.at(0, -2, () => g.umbrella(C.ink), .75)); g.in(t, T('c7', 2) + 1.4, () => g.t('home insurance', ex - 10, 950, 38, C.ink, 'N7', 'center'));
  g.in(t, T('c8') + .4, () => { g.t('FIXED', x + M.PI * k / 2, y - 34, 74, L3, 'A9', 'center'); });
  g.in(t, T('c8', 1) + .3, () => { g.t('NOT FIXED', 1815, y - 34, 74, C.red, 'A9', 'right'); });
} };
// ---------------------------------------------------------------- obvious
function grid(g, x, y, n, colf, s = 62) { for (let i = 0; i < 100; i++) { const X = x + (i % 10) * s, Y = y + (i / 10 | 0) * s; const c = colf(i); g.r(X + 9, Y + 24, s - 26, s - 34, c); g.poly([[X + 2, Y + 27], [X + 9 + (s - 26) / 2, Y + 4], [X + s - 10, Y + 27]], c); } }
S.obvious = { bg: C.paper, draw(g, t, T, E) {
  const e1 = T('d2') - .15, e2 = T('d3') - .15, e3 = T('d4') - .15, e4 = T('d5') - .15;
  g.in(t, T('d1'), () => { g.pop(t, T('d1') + 1.4, 560, 800, () => g.at(0, 0, () => g.umbrella(L1), 1.7)); g.pop(t, T('d1') + 2.2, 1320, 800, () => g.at(0, 0, () => g.county(C.ink, C.paper), 1.7)); g.arrow(880, 800, 880, 380, out((t - T('d1', 1)) / .5), C.red, 22); g.arrow(1640, 800, 1640, 380, out((t - T('d1', 1) - .15) / .5), C.red, 22); }, { end: e1 });
  g.in(t, T('d2'), () => { const n = 71 * clamp((t - T('d2') - .8) / 1.3), m = 42 * clamp((t - T('d2', 1)) / .9); grid(g, 150, 200, 0, i => i < m ? C.red : i < n ? L1 : C.mist);
    g.t('71%', 880, 380, 190, L1, 'A9'); g.t('say home insurance costs went up', 888, 440, 44, C.ink, 'N6'); g.in(t, T('d2', 1), () => { g.t('42%', 880, 680, 190, C.red, 'A9'); g.t('say they went up “a lot”', 888, 740, 44, C.ink, 'N6'); }); g.src('Source: Pew Research Center, survey of U.S. homeowners, 2026'); }, { end: e2 });
  g.in(t, T('d3'), () => { const h = 520 * out((t - T('d3') - 1) / 1.4), b = 860; g.r(330, b - 360, 280, 360, C.slate); g.t('2019', 470, b + 56, 44, C.slate, mono, 'center'); g.r(760, b - 360 - (h * 162 / 520), 280, 360 + h * 162 / 520, L1); g.t('2026', 900, b + 56, 44, C.ink, mono, 'center'); g.l(330, b - 360, 1120, b - 360, C.ink, 4, [14, 12]); g.t('+45%', 1180, 440, 200, C.ink, 'A9'); g.t('escrow costs since 2019', 1190, 505, 46, C.slate, 'N6'); g.src('Source: Cotality, 2026'); }, { end: e3 });
  g.in(t, T('d4'), () => { const n = 65 * clamp((t - T('d4') - 1) / 1.5); grid(g, 150, 200, 0, i => i < n ? C.red : C.mist); g.t('65%', 880, 480, 230, C.red, 'A9'); g.t('of escrow accounts projected', 892, 555, 48, C.ink, 'N6'); g.t('to come up short in 2026', 892, 612, 48, C.ink, 'N6'); g.src('Source: Cotality projection, as reported by CNBC and WTOP, 2026'); }, { end: e4 });
  g.in(t, T('d5'), () => { const x = 260, k = 6, y = 430; g.r(x, y, 100 * k * out((t - T('d5')) / .8), 210, L1); g.t('$100', x + 40, y + 135, 96, C.white, 'A9'); g.t('higher bills', x, y - 30, 44, C.ink, 'N7'); g.in(t, T('d5', 1), () => { g.r(x + 610, y, 133 * k, 210, C.white); g.hatch(x + 610, y, 133 * k, 210, C.red, 34); g.sr(x + 610, y, 133 * k, 210, C.red, 6); g.r(x + 850, y + 40, 320, 130, C.white, 12); g.t('$133', x + 1010, y + 137, 96, C.red, 'A9', 'center'); g.t('still unexplained', x + 610, y - 30, 44, C.red, 'N7'); }); });
} };
// ---------------------------------------------------------------- tank
const wave = (g, x, y, w, t) => { const c = g.c; c.beginPath(); c.moveTo(x, y); for (let i = 0; i <= w; i += 12) c.lineTo(x + i, y + Math.sin(i / 42 + t * 2.2) * 5); };
function tank(g, x, y, w, h, bal, cush, t, o = {}) { // y = floor
  const max = 4400, k = h / max, c = g.c; g.r(x, y - h, w, h, o.back || C.white);
  if (bal > 0) { c.save(); c.beginPath(); c.rect(x, y - h, w, h); c.clip(); wave(g, x, y - bal * k, w, t); c.lineTo(x + w, y); c.lineTo(x, y); c.closePath(); c.fillStyle = o.col || L1; c.fill(); c.restore(); }
  if (bal < 0) { g.r(x, y + 8, w, -bal * k * 1.6, C.red); g.hatch(x, y + 8, w, -bal * k * 1.6, 'rgba(255,255,255,.35)'); }
  if (cush) g.a(cush[1], () => { g.l(x - 24, y - cush[0] * k, x + w + 24, y - cush[0] * k, C.white, 14); g.l(x - 24, y - cush[0] * k, x + w + 24, y - cush[0] * k, C.red, 6, [18, 12]); });
  g.l(x, y - h - 10, x, y, C.ink, 12); g.l(x + w, y - h - 10, x + w, y, C.ink, 12); g.l(x, y, x + w, y, C.ink, 12);
}
const bal = (arr, m) => { if (m <= 0) return arr[0]; if (m >= 12) return arr[12]; const i = Math.floor(m), f = m - i, d = 450, a = arr[i], pre = a + d; return f < .72 ? lerp(a, pre, f / .72) : lerp(pre, arr[i + 1], io((f - .72) / .28)); };
function chart(g, arr, m, o = {}) { const x = 860, y = 760, w = 880, k = .1; g.l(x, y, x + w, y, C.ink, 4); for (let i = 1; i <= 12; i++) { const X = x + (i - .5) * w / 12; g.t(String(i), X, 820, 30, i <= Math.ceil(m) ? C.ink : '#9AA9B5', mono, 'center'); } g.t('MONTH', x, 868, 28, C.slate, 'N7'); g.t('$0', x - 18, y + 10, 28, C.slate, mono, 'right');
  if (o.cush) g.a(o.cush, () => g.l(x, y - 900 * k, x + w, y - 900 * k, C.red, 4, [14, 10]));
  if (o.ghost) line(g, o.ghost, 12, '#9AA9B5', 5, [12, 10]); line(g, arr, m, o.col || L1, 9);
  function line(g, A, m, col, lw, dash) { const c = g.c; c.save(); c.strokeStyle = col; c.lineWidth = lw; c.lineJoin = 'round'; if (dash) c.setLineDash(dash); c.beginPath(); const n = Math.max(1, Math.round(m * 25)); for (let i = 0; i <= n; i++) { const q = m * i / n; const X = x + q * w / 12, Y = y - bal(A, q) * k; i ? c.lineTo(X, Y) : c.moveTo(X, Y); } c.stroke(); c.restore(); if (!dash) g.circ(x + m * w / 12, y - bal(A, m) * k, 14, col); } }
const seq = (t, pts) => { let m = pts[0][1]; for (let i = 1; i < pts.length; i++) { const [a, b] = [pts[i - 1], pts[i]]; if (t >= b[0]) m = b[1]; else if (t > a[0]) return lerp(a[1], b[1], (t - a[0]) / (b[0] - a[0])); else break; } return m; };
S.plan = { bg: C.paper, draw(g, t, T, E) {
  const m = seq(t, [[T('e2'), 0], [E('e2') + .3, 3], [T('e3') + .3, 3.4], [T('e3') + 2, 4], [T('e3', 1), 9.4], [T('e3', 1) + 2, 10], [T('e4'), 10], [T('e4') + 2, 12]]);
  const cu = clamp((t - T('e5') - .6) / .5), b = bal(M.plan, m);
  g.in(t, T('e1'), () => { tank(g, 170, 860, 480, 600, b, [900, cu], t); g.t('ESCROW', 410, 225, 44, C.ink, 'A8', 'center'); g.t(usd(b), 410, 935, 60, C.ink, mono, 'center'); });
  g.in(t, T('e2'), () => { g.t('+$450', 700, 330, 60, L1, 'A9'); g.t('every month', 702, 375, 34, C.slate, 'N6'); g.arrow(690, 312, 560, 312, out((t - T('e2')) / .5), L1, 10); }, { end: T('e3') });
  g.in(t, T('e2'), () => chart(g, M.plan, m, { cush: cu }), { end: T('e6') - .2 });
  const tag = (t0, mm, s, l) => g.in(t, t0, () => { const x = 860 + (mm - .5) * 880 / 12; g.t(s, x, 190, 58, C.red, 'A9', 'center'); g.t(l, x, 234, 34, C.slate, 'N6', 'center'); g.l(x + 36, 250, x + 36, 296, C.red, 4); }, { end: T('e4') - .1 });
  tag(T('e3') + 1.2, 4, '−$1,800', 'insurance'); tag(T('e3', 1) + 1.2, 10, '−$3,600', 'property tax');
  g.in(t, T('e4', 1), () => { g.t('$5,400 in', 880, 215, 66, L1, 'A9'); }, { end: T('e6') - .2 }); g.in(t, T('e4', 2), () => { g.t('$5,400 out', 1300, 215, 66, C.red, 'A9'); }, { end: T('e6') - .2 });
  g.in(t, T('e6'), () => { g.t('THE CUSHION', 860, 300, 92, C.red, 'A9'); });
  g.in(t, T('e6', 1) + 3, () => { for (let i = 0; i < 6; i++) { g.r(864 + i * 146, 390, 134, 130, i ? C.white : C.red, 8); } g.t('up to 1/6 of a year’s bills', 864, 590, 50, C.ink, 'A6'); });
  g.in(t, T('e7'), () => { g.t('$5,400 ÷ 6 =', 864, 740, 72, C.ink, mono); g.pop(t, T('e7') + 1.8, 1560, 715, () => { g.r(-150, -70, 300, 130, C.red, 16); g.t('$900', 0, 24, 86, C.white, 'A9', 'center'); }); });
} };
// ---------------------------------------------------------------- real
S.real = { bg: '#F7E6CF', draw(g, t, T, E) {
  const m = seq(t, [[T('f1', 1), 0], [T('f2'), 3], [T('f2', 2), 3.7], [T('f2', 2) + 1, 4], [T('f3'), 5.5], [E('f3'), 8], [T('f5'), 9.6], [T('f5', 1), 9.75], [T('f5', 1) + 1.1, 10]]);
  const b = bal(M.real, m), sh = (t > T('f5', 1) + .5 && t < T('f5', 1) + 1.1) ? Math.sin(t * 90) * 7 : 0, fin = T('f6');
  const cover = io((t - T('f6', 1) - 2.6) / .8);
  g.at(sh, 0, () => { tank(g, 170, 860, 480, 600, b, [900, 1], t, { back: '#FFF8EC' }); g.t('ESCROW', 410, 225, 44, C.ink, 'A8', 'center'); g.t(usd(b), 410, b < 0 ? 985 : 935, 60, b < 0 ? C.red : C.ink, mono, 'center'); });
  g.in(t, T('f1', 1), () => { chart(g, M.real, m, { cush: 1, ghost: M.plan, col: b < 0 ? C.red : C.ink }); }, { end: fin - .1 });
  g.in(t, T('f1', 1), () => { g.l(1420, 868 - 9, 1480, 868 - 9, '#9AA9B5', 5, [12, 10]); g.t('the plan', 1495, 868, 30, C.slate, 'N6'); }, { end: fin - .1 });
  const bill = (id, x, lab, o, n) => g.in(t, T(id), () => { g.t(lab, x, 170, 38, C.slate, 'N7'); g.in(t, T(id, 1), () => { g.t(o, x, 240, 52, C.slate, 'A8'); g.l(x - 6, 222, x - 6 + 178 * io((t - T(id, 1) - .7) / .3), 219, C.red, 8); }); g.in(t, T(id, 2), () => g.t(n, x + 196, 240, 64, C.red, 'A9')); }, { end: T('f4') - .1 });
  bill('f2', 860, 'INSURANCE', '$1,800', '$2,400'); bill('f3', 1340, 'PROPERTY TAX', '$3,600', '$4,200');
  g.in(t, T('f4'), () => { g.t('Payment in: still $450', 860, 225, 72, C.ink, 'A9'); }, { end: T('f5') - .1 });
  g.pop(t, T('f5', 2), 1230, 220, () => g.t('$300 below zero', 0, 0, 92, C.red, 'A9', 'center'), fin - .1);
  g.in(t, fin, () => { g.pop(t, fin + .2, 1640, 610, () => g.at(0, 0, () => g.county(C.ink, '#F7E6CF'), 1.1)); g.t('tax bill: paid', 1640, 670, 40, C.ink, 'N7', 'center'); }, { end: T('f7') - .1 });
  g.in(t, T('f6', 1), () => { g.r(860, 420, 400, 190, C.ink, 14); g.t('SERVICER', 1060, 500, 50, C.white, 'A8', 'center'); g.t('covers the gap', 1060, 556, 38, C.mist, 'N6', 'center'); g.arrow(1275, 515, 1465, 515, out((t - T('f6', 1) - 1.5) / .6), C.red, 12); g.arrow(1060, 625, 1060, 790, cover, C.amber, 12); g.t('…and bills you later', 1060, 850, 46, C.ink, 'A8', 'center'); }, { end: T('f7') - .1 });
  const p = out((t - T('f7')) / .8); if (p > 0) g.at(960, lerp(1150, 190, p), () => letter(g, true), .98, .015);
} };
// ---------------------------------------------------------------- why
S.why = { bg: C.ink, draw(g, t, T, E) {
  g.in(t, T('g1'), () => { g.t('Why pay your tax bill for you?', 160, 220, 92, C.white, 'A9'); });
  g.pop(t, T('g1') + .5, 430, 880, () => g.at(0, 0, () => g.house({ body: C.white, roof: C.slate }), 1.9)); g.l(0, 884, W, 884, C.slate, 6);
  g.in(t, T('g2') + 1.4, () => { g.pop(t, T('g2') + 2.6, 430, 640, () => { g.r(-150, -50, 300, 100, C.red, 8); g.t('TAX LIEN', 0, 20, 58, C.white, 'A9', 'center'); }); });
  g.in(t, T('g2', 1), () => { g.t('Who gets paid first', 900, 380, 44, C.mist, 'N6'); g.r(900, 420, 820, 140, C.red, 12); g.t('1', 950, 520, 90, C.white, 'A9'); g.t('The county', 1040, 512, 62, C.white, 'A8'); });
  g.in(t, T('g2', 1) + 2.2, () => { g.r(900, 585, 820, 140, C.slate, 12); g.t('2', 950, 685, 90, C.white, 'A9'); g.t('The mortgage', 1040, 677, 62, C.white, 'A8'); });
  g.in(t, T('g3', 1), () => { g.t('Escrow protects the lender, too.', 900, 826, 56, C.amber, 'A8'); });
} };
// ---------------------------------------------------------------- layers
S.layers = { bg: C.white, draw(g, t, T, E) {
  const k = 2.75, bx = 130, bw = 420, base = 900;
  const blk = (t0, from, v, col, lab, tc) => { const p = out((t - t0) / .6); if (p <= 0) return; const y = base - (from + v) * k - (1 - p) * 400; g.a(p * 2, () => { g.r(bx, y, bw, v * k - 6, col); if (v < 50) { g.t('+$' + v, bx + 30, y + v * k / 2 + 20, 60, tc, 'A9'); g.t(lab, bx + bw - 26, y + v * k / 2 + 14, 38, tc, 'N7', 'right'); } else { g.t('+$' + v, bx + 30, y + 130, 96, tc, 'A9'); g.t(lab, bx + 34, y + 190, 42, tc, 'N7'); } }); };
  g.r(0, 0, 680, H, C.paper); g.l(bx - 30, base, bx + bw + 30, base, C.ink, 8);
  g.in(t, T('h1'), () => { g.t('YOUR INCREASE', bx, 970, 36, C.slate, 'N7'); });
  blk(T('h3', 1), 0, 100, L1, 'new price', C.white); blk(T('h5', 2), 100, 100, L2, 'old price', C.ink); blk(T('h9', 1), 200, 33, L3, 'fuller tank', C.white);
  const X = 780, head = (id, n, s, col, e) => g.in(t, T(id), () => { g.r(X, 130, 190, 60, col, 30); g.t('LAYER ' + n, X + 95, 173, 34, col === L2 ? C.ink : C.white, 'A8', 'center'); g.in(t, T(id, 1), () => g.t(s, X, 300, 100, C.ink, 'A9')); }, { end: e });
  g.in(t, T('h1') + .8, () => { g.t('Escrow analysis', X, 330, 110, C.ink, 'A9'); g.t('once a year', X + 4, 395, 48, C.slate, 'N6'); [L1, L2, L3].forEach((c, i) => g.pop(t, T('h1', 1) + 1 + i * .35, X + 130 + i * 330, 640, () => { g.r(-130, -130, 260, 260, c, 18); g.t(String(i + 1), 0, 52, 150, i === 1 ? C.ink : C.white, 'A9', 'center'); })); }, { end: T('h2') - .1 });
  head('h2', 1, 'The new price', L1, T('h4') - .1);
  g.in(t, T('h3'), () => { const q = 1200 * out((t - T('h3') - .4) / .9); g.t('last year', X, 460, 38, C.slate, 'N6'); g.r(X, 480, 5400 * .13, 100, C.slate); g.t('$5,400', X + 26, 548, 54, C.white, 'A8'); g.t('this year', X, 650, 38, C.slate, 'N6'); g.r(X, 670, 5400 * .13, 100, C.slate); g.r(X + 5400 * .13, 670, q * .13, 100, L1); g.t('$6,600', X + 26, 738, 54, C.white, 'A8'); g.in(t, T('h3', 1), () => { g.t('$1,200 ÷ 12 =', X, 890, 60, C.ink, mono); g.t('$100', X + 510, 892, 76, L1, 'A9'); }); }, { end: T('h4') - .1 });
  head('h4', 2, 'The old price, again', L2, T('h7') - .1);
  g.in(t, T('h5'), () => { g.t('last year’s bills', X, 450, 38, C.slate, 'N6'); g.r(X, 470, 6600 * .125, 90, C.ink); g.t('$6,600', X + 26, 533, 50, C.white, 'A8'); g.t('what you paid in', X, 620, 38, C.slate, 'N6'); g.r(X, 640, 5400 * .125, 90, L1); g.t('$5,400', X + 26, 703, 50, C.white, 'A8'); g.in(t, T('h5') + 1.6, () => { g.r(X + 5400 * .125, 640, 150, 90, C.white); g.hatch(X + 5400 * .125, 640, 150, 90, C.amber); g.sr(X + 5400 * .125, 640, 150, 90, C.amber, 6); g.t('$1,200', X + 850, 703, 60, C.ink, 'A9'); }); g.in(t, T('h5', 2), () => { g.t('$1,200 ÷ 12 =', X, 870, 60, C.ink, mono); g.r(X + 495, 800, 230, 90, L2, 10); g.t('$100', X + 610, 878, 76, C.ink, 'A9', 'center'); }); }, { end: T('h6') - .1 });
  g.in(t, T('h6'), () => { g.r(X + 340, 420, 340, 100, C.ink, 12); g.t('+$1,200', X + 510, 492, 66, C.white, 'A9', 'center'); g.arrow(X + 420, 530, X + 230, 650, out((t - T('h6', 1)) / .5), L1, 12); g.arrow(X + 600, 530, X + 790, 650, out((t - T('h6', 1) - 2) / .5), C.amber, 12); g.in(t, T('h6', 1) + .3, () => { g.r(X, 670, 460, 170, L1, 12); g.t('next year', X + 230, 740, 52, C.white, 'A8', 'center'); g.t('the year that’s coming', X + 230, 795, 34, C.white, 'N6', 'center'); }); g.in(t, T('h6', 1) + 2.2, () => { g.r(X + 540, 670, 460, 170, L2, 12); g.t('last year', X + 770, 740, 52, C.ink, 'A8', 'center'); g.t('already happened', X + 770, 795, 34, C.ink, 'N6', 'center'); }); }, { end: T('h7') - .1 });
  g.in(t, T('h7'), () => { g.r(X, 130, 190, 60, L3, 30); g.t('LAYER 3', X + 95, 173, 34, C.white, 'A8', 'center'); g.in(t, T('h7', 1), () => g.t('A fuller tank', X, 300, 100, C.ink, 'A9')); }, { end: T('h10') - .1 });
  g.in(t, T('h7', 1), () => { const q = io((t - T('h8', 2)) / 1.2), c2 = 900 + 200 * io((t - T('h8') - 1.4) / .8); tank(g, X + 20, 850, 340, 440, 1800, [900, 1], t, { back: C.paper }); tank(g, X + 560, 850, 340, 440, 1800 + 400 * q, [c2, 1], t + 2, { back: C.paper, col: L3 }); g.t('last year', X + 190, 910, 38, C.slate, 'N6', 'center'); g.t('this year', X + 730, 910, 38, C.slate, 'N6', 'center'); g.in(t, T('h8', 1), () => { g.t('$900', X + 372, 850 - 95, 40, C.red, mono); g.t(usd(c2), X + 912, 850 - 115, 40, C.red, mono); }); g.in(t, T('h9'), () => g.t('+$400', X + 730, 392, 58, L3, 'A9', 'center')); g.in(t, T('h9', 1), () => g.t('$400 ÷ 12 = $33', X, 1000, 52, C.ink, mono)); }, { end: T('h10') - .1 });
  g.in(t, T('h10'), () => { [['$100', L1, C.white], ['$100', L2, C.ink], ['$33', L3, C.white]].forEach(([s, c, tc], i) => g.pop(t, T('h10', i), X + 140 + i * 340, 330, () => { g.r(-140, -85, 280, 170, c, 14); g.t(s, 0, 32, 92, tc, 'A9', 'center'); })); g.t('+', X + 310, 356, 70, C.ink, 'A9', 'center'); g.t('+', X + 650, 356, 70, C.ink, 'A9', 'center'); g.pop(t, T('h10', 3), X + 480, 620, () => g.t('= $233', 0, 40, 200, C.red, 'A9', 'center'), T('h11') - .1); });
  g.in(t, T('h11'), () => { g.t('Bills rose', X, 560, 44, C.slate, 'N6'); g.r(X, 580, 1200 * .27, 110, C.slate); g.t('$1,200', X + 24, 655, 62, C.white, 'A9'); g.in(t, T('h11') + 1.8, () => { g.t('You pay extra, over 12 months', X, 780, 44, C.slate, 'N6'); let x = X; for (const [v, c] of [[1200, L1], [1200, L2], [400, L3]]) { const w = v * .27 * out((t - T('h11') - 1.8) / .9); g.r(x, 800, w, 130, c); x += w; } g.t('$2,800', X + 24, 890, 80, C.white, 'A9'); }); });
} };
// ---------------------------------------------------------------- headline
S.headline = { bg: C.amber, draw(g, t, T, E) {
  g.at(120, lerp(1150, 170, out((t - T('i2') + .2) / .8)), () => { g.doc(760, 740); g.t('2026 PROJECTION', 50, 90, 34, C.slate, 'N7'); g.in(t, T('i2') + 3, () => { g.t('$2,100', 50, 260, 150, C.ink, 'A9'); g.t('average escrow shortage', 54, 320, 42, C.slate, 'N6'); }); g.l(50, 370, 710, 370, C.mist, 4); g.in(t, T('i2', 1), () => { g.t('+$175', 50, 540, 150, C.red, 'A9'); g.t('per month, average payment', 54, 600, 42, C.slate, 'N6'); }); g.t('Cotality, via WTOP, July 2026', 50, 690, 30, C.slate, 'N6'); }, 1, -.012);
  g.in(t, T('i1'), () => g.t('Read the headline again', 480, 560, 90, C.ink, 'A9'), { end: T('i2') - .3 });
  g.in(t, T('i3'), () => { g.t('$2,100 ÷ 12', 990, 320, 96, C.ink, mono); g.pop(t, T('i3', 1), 1240, 470, () => g.t('= $175', 0, 30, 170, C.ink, 'A9', 'center')); });
  g.in(t, T('i4', 1) + 1, () => { g.r(990, 760, 520, 130, C.white, 0); g.r(990, 760, 520, 130, C.ink); g.t('$175', 1020, 850, 72, C.white, 'A9'); g.t('catch-up', 1220, 842, 42, C.mist, 'N6'); });
  g.in(t, T('i4', 2), () => { g.hatch(990, 620, 520, 134, C.red, 26); g.sr(990, 620, 520, 134, C.red, 6); g.r(1130, 645, 240, 84, C.amber, 10); g.t('+ ?', 1250, 712, 76, C.red, 'A9', 'center'); g.t('higher bills', 1540, 682, 42, C.ink, 'N7'); g.t('going forward', 1540, 730, 42, C.ink, 'N7'); });
} };
// ---------------------------------------------------------------- branches
S.branches = { bg: C.paper, draw(g, t, T, E) {
  const cols = [['j2', 'Bills stop rising', [2473, 2706, 2573], L3], ['j3', 'Bills rise again', [2473, 2706, 2806], C.red], ['j4', 'Pay it off at once', [2473, 2573, 2573], L1]], endAll = T('j6') - .15, sumT = T('j5', 1);
  g.in(t, T('j1'), () => { g.t('Same house, three ways', 110, 150, 76, C.ink, 'A9'); }, { end: endAll });
  g.in(t, T('j2'), () => g.src('Bars start at $2,300 to show the difference. Rounded to the dollar.'), { end: sumT - .1 });
  cols.forEach(([id, lab, v, col], i) => { const x = 110 + i * 580; g.in(t, T('j1', 1) + .3 + i * .25, () => { const on = t > T(id) && (i === 2 || t < T(cols[i + 1][0])) || t > T('j5'); g.r(x, 210, 540, 700, C.white, 16); if (on) g.sr(x, 210, 540, 700, col, 8, 16); g.t(lab, x + 36, 285, 46, on ? C.ink : C.slate, 'A8');
    const b = 780, Y = n => b - (n - 2300) * .78, w = 150; g.l(x + 36, b, x + 504, b, C.mist, 4);
    v.forEach((n, j) => { const t0 = j === 0 ? T(id) : j === 1 ? T(id) + .8 : T(id, i === 1 ? 1 : 1) + (i === 0 ? 1.4 : .6); const p = out((t - t0) / .6); if (p <= 0) return; const X = x + 40 + j * 160, h = (b - Y(n)) * p; g.r(X, b - h, w - 10, h, j === 0 ? C.slate : col); g.t(usd(n), X + (w - 10) / 2, b - h - 18, 38, C.ink, 'A8', 'center'); g.t(['now', 'year 1', 'year 2'][j], X + (w - 10) / 2, b + 48, 32, C.slate, 'N6', 'center'); });
    if (i === 0) g.in(t, T('j2', 1) + 1.6, () => { g.t('−$133', x + 430, 390, 58, L3, 'A9', 'center'); }); if (i === 1) g.in(t, T('j3', 1), () => g.t('catch-up never ends', x + 36, 345, 38, C.red, 'N7')); if (i === 2) g.pop(t, T('j4') + 1.6, x + 270, 390, () => { g.r(-225, -52, 450, 104, C.ink, 10); g.t('one check: $1,600', 0, 16, 46, C.white, 'A8', 'center'); }); }, { end: i === 1 ? sumT - .1 : sumT - .1 }); });
  g.in(t, sumT, () => { const k = .42, y1 = 360, y2 = 620; g.t('Spread it out', 110, y1 - 28, 46, C.ink, 'A8'); g.r(110, y1, 2800 * k * out((t - sumT) / .9), 130, C.red); g.t('$233 × 12', 140, y1 + 86, 60, C.white, mono); g.t('Pay it at once', 110, y2 - 28, 46, C.ink, 'A8'); g.r(110, y2, 1600 * k * out((t - sumT - .4) / .7), 130, C.ink); g.r(110 + 1600 * k, y2, 1200 * k * out((t - sumT - 1) / .5), 130, L1); g.t('$1,600', 140, y2 + 86, 60, C.white, mono); g.in(t, sumT + 1.1, () => g.t('$100 × 12', 140 + 1600 * k, y2 + 86, 60, C.white, mono)); g.in(t, T('j5', 2), () => { g.t('$2,800', 1350, y1 + 98, 110, C.ink, 'A9'); g.t('$2,800', 1350, y2 + 98, 110, C.ink, 'A9'); }); }, { end: endAll });
  g.in(t, T('j6'), () => { g.t('It works in reverse, too', 110, 210, 92, C.ink, 'A9'); });
  g.in(t, T('j6', 1), () => { g.at(110, 0, () => tank(g, 60, 860, 420, 520, 2900, [900, 1], t, { back: C.white, col: L3 })); g.arrow(700, 560, 980, 560, out((t - T('j6', 1) - 2.4) / .6), L3, 16); g.t('Surplus of $50 or more', 1040, 510, 64, C.ink, 'A8'); g.in(t, T('j6', 1) + 3.6, () => { g.t('refund within 30 days', 1040, 600, 64, L3, 'A9'); g.t('if the loan is current', 1042, 660, 42, C.slate, 'N6'); }); g.src('12 CFR § 1024.17(f)(2)'); });
} };
// ---------------------------------------------------------------- newbuild
S.newbuild = { bg: '#D7E9DC', draw(g, t, T, E) {
  g.r(0, 800, W, 280, '#8DB79A'); const e = T('k3') - .1;
  g.in(t, T('k1'), () => g.t('The new-construction trap', 130, 190, 96, C.ink, 'A9'));
  g.pop(t, T('k1') + .2, 1530, 800, () => g.at(0, 0, () => g.house(), 1.7));
  g.in(t, T('k2'), () => { g.sr(330, 660, 420, 140, C.ink, 6, 0, [18, 14]); g.r(520, 610, 12, 190, C.ink); g.r(420, 560, 212, 90, C.white, 6); g.t('LOT 14', 526, 622, 50, C.ink, 'A8', 'center'); });
  g.in(t, T('k2') + .6, () => { g.t('what the county last saw', 540, 860, 42, C.ink, 'N7', 'center'); }); g.in(t, T('k2', 1), () => g.t('what you bought', 1530, 860, 42, C.ink, 'N7', 'center'));
  g.in(t, T('k3'), () => { g.t('$900', 540, 470, 110, C.ink, 'A9', 'center'); g.t('tax per year', 540, 520, 40, C.slate, 'N6', 'center'); }, { end: T('k5') - .1 });
  g.in(t, T('k3', 1), () => { g.r(1650, 320, 0, 0, C.ink); g.t('$4,800', 1000, 470, 110, C.red, 'A9', 'center'); g.t('tax per year', 1010, 520, 40, C.slate, 'N6', 'center'); }, { end: T('k5') - .1 });
  g.in(t, T('k4'), () => { g.t('escrow was set here', 540, 330, 40, L1, 'N7', 'center'); g.in(t, T('k4') + 2.2, () => g.t('the bill lands here', 1010, 330, 40, C.red, 'N7', 'center')); }, { end: T('k5') - .1 });
  g.in(t, T('k5'), () => { g.t('+$325 / month', 130, 400, 136, C.red, 'A9'); g.in(t, T('k5', 1), () => g.t('before any catch-up', 136, 475, 56, C.ink, 'N7')); });
  g.t('Illustrative figures. Rules vary by state and county.', 80, 1030, 26, C.ink, 'N6');
} };
// ---------------------------------------------------------------- long
S.long = { bg: C.ink, draw(g, t, T, E) {
  const x = 190, y = 900, w = 1450, h = 660, k = h / 4700, X = i => x + i * w / 30, n = 30 * io((t - T('l2')) / 1.6), hs = 'rgba(255,255,255,.12)';
  g.in(t, T('l1'), () => { for (let v = 0; v <= 4000; v += 1000) { g.l(x, y - v * k, x + w, y - v * k, hs, 2); g.t(usd(v), x - 20, y - v * k + 10, 30, '#8FA2B5', mono, 'right'); } for (let i = 0; i <= 30; i += 5) g.t(String(i), X(i), y + 48, 30, '#8FA2B5', mono, 'center'); g.t('YEAR', x + w + 40, y + 48, 28, '#8FA2B5', 'N7'); });
  const m = 30 * clamp((t - T('l3') - 1) / 5.5), stack = io((t - T('l5')) / 1);
  if (m > 0) { const c = g.c; c.beginPath(); c.moveTo(X(0), y - stack * M.PI * k); for (let i = 0; i <= m; i += .25) c.lineTo(X(i), y - (M.escrow1 * Math.pow(1.06, i) + stack * M.PI) * k); c.lineTo(X(m), y - stack * M.PI * k); c.closePath(); c.fillStyle = L1; c.globalAlpha *= .9; c.fill(); c.globalAlpha /= .9; }
  if (stack > 0) g.a(stack, () => g.r(x, y - M.PI * k, w, M.PI * k, C.slate));
  if (n > 0) g.l(x, y - M.PI * k, X(n), y - M.PI * k, C.white, 9);
  g.in(t, T('l2') + .8, () => g.t('Loan payment  $2,023', x + 20, y - M.PI * k - 24, 44, C.white, 'A8'), { end: T('l5') - .1 });
  g.in(t, T('l3', 0) + 2, () => { g.t('Tax + insurance', x + 20, y - 700 * k - 70, 44, '#8DB8FF', 'A8'); g.t('assuming +6% a year', x + 22, y - 700 * k - 28, 34, '#8FA2B5', 'N6'); }, { end: T('l4') - .1 });
  g.pop(t, T('l4'), X(26), y - 2047 * k, () => { g.circ(0, 0, 22, C.amber); g.r(-290, -170, 420, 110, C.amber, 14); g.t('YEAR 27', -80, -92, 72, C.ink, 'A9', 'center'); g.l(0, -60, 0, -22, C.amber, 8); }, T('l5') - .1);
  g.in(t, T('l5', 1), () => { g.t('Total payment, year 30', 700, 200, 44, '#8FA2B5', 'N6'); g.t(usd(M.last), 700, 320, 130, C.amber, 'A9'); }, { end: T('l6') - .1 });
  g.in(t, T('l6'), () => { g.t('Loan: done.', 220, 200, 90, C.white, 'A9'); g.in(t, T('l6', 1), () => g.t('Taxes and insurance: not done.', 220, 300, 66, '#8DB8FF', 'A9')); });
  g.t('Illustration, not a forecast', 80, 1030, 26, '#8FA2B5', 'N6');
} };
// ---------------------------------------------------------------- check
S.check = { bg: C.paper, draw(g, t, T, E) {
  const ids = ['m2', 'm3', 'm4', 'm5'], lab = ['Read the statement', 'Check the real bill', 'Isolate the shortage', 'Go after layer one'];
  g.in(t, T('m1'), () => g.t('If the letter shows up', 110, 160, 84, C.ink, 'A9'));
  ids.forEach((id, i) => g.in(t, T('m1') + 1.2 + i * .3, () => { const on = t > T(id) && (i === 3 || t < T(ids[i + 1])), y = 250 + i * 175; g.r(110, y, 640, 150, on ? C.ink : C.white, 14); g.t(String(i + 1), 150, y + 106, 88, on ? C.amber : C.mist, 'A9'); g.t(lab[i], 235, y + 92, 46, on ? C.white : C.slate, 'A8'); }));
  const X = 850, end = i => T(ids[i + 1]) - .1;
  g.in(t, T('m2', 1), () => { g.at(X, 250, () => { g.doc(920, 580, 'ESCROW ACCOUNT HISTORY'); g.t('EXPECTED', 640, 165, 26, C.slate, 'N7', 'right'); g.t('ACTUAL', 876, 165, 26, C.slate, 'N7', 'right'); const hot = t > T('m2', 2); [['Deposits', '$5,400', '$5,400'], ['Insurance', '$1,800', '$2,400'], ['Property tax', '$3,600', '$4,200']].forEach(([a, b, c], i) => { const y = 250 + i * 110; if (hot && i) g.r(28, y - 62, 864, 94, '#FBD9D6', 8); g.t(a, 44, y, 40, C.ink, 'N6'); g.t(b, 640, y, 40, C.slate, mono, 'right'); g.t(c, 876, y, 40, hot && i ? C.red : C.ink, mono, 'right'); }); }); }, { end: end(0) });
  g.in(t, T('m3'), () => { g.at(X, 300, () => { g.doc(430, 440, 'STATEMENT'); g.t('Property tax', 44, 210, 40, C.slate, 'N6'); g.t('$4,200', 44, 300, 80, C.ink, mono); }); g.at(X + 490, 300, () => { g.doc(430, 440, 'COUNTY BILL'); g.t('Property tax', 44, 210, 40, C.slate, 'N6'); g.t('$3,750', 44, 300, 80, C.red, mono); g.in(t, T('m3', 1) + 2.4, () => g.t('exemption applied', 44, 365, 38, L3, 'N7')); }); g.in(t, T('m3', 1) + 1, () => { g.circ(X + 460, 520, 60, C.red); g.t('≠', X + 460, 548, 84, C.white, 'A9', 'center'); }); g.in(t, T('m3', 1) + 4, () => g.t('Mismatch? Dispute it.', X, 830, 64, C.ink, 'A9')); }, { end: end(1) });
  g.in(t, T('m4'), () => { g.t('Shortage', X, 330, 46, C.slate, 'N6'); g.t('$1,600', X, 460, 140, L2 === C.amber ? C.ink : L2, 'A9'); g.in(t, T('m4', 1), () => { for (let i = 0; i < 12; i++) { const p = out((t - T('m4', 1) - 3.6 - i * .1) / .4); g.r(X + i * 78, 560, 68, 110, C.white, 8); g.a(p, () => g.r(X + i * 78, 560, 68, 110, C.amber, 8)); g.t(String(i + 1), X + i * 78 + 34, 630, 36, C.ink, mono, 'center'); } g.t('at least 12 months to repay', X, 760, 54, C.ink, 'A8'); g.t('when it’s one month of escrow or more', X, 815, 40, C.slate, 'N6'); }); }, { end: end(2) });
  g.in(t, T('m5'), () => { const b = 860, f = 1 - .55 * io((t - T('m5', 1) - 2.6) / 1.2); let y = b; [[100, L1, 'new price', C.white], [100, L2, 'old price', C.ink], [33, L3, 'fuller tank', C.white]].forEach(([v, c, s, tc]) => { const h = v * 2.4 * f; y -= h; g.r(X, y, 420, h - 5, c); if (h > 40) g.t(s, X + 28, y + h / 2 + 12, 40, tc, 'N7'); }); g.l(X - 20, b, X + 440, b, C.ink, 8); g.in(t, T('m5', 1), () => { g.t('Cheaper policy', X + 510, 480, 56, C.ink, 'A8'); g.t('or tax appeal', X + 510, 545, 56, C.ink, 'A8'); g.arrow(X + 700, 590, X + 700, 740, out((t - T('m5', 1) - 2.4) / .6), L3, 16); g.t('lower bills', X + 510, 830, 64, L3, 'A9'); }); });
  g.t('Educational example, not financial advice.', 80, 1030, 26, C.slate, 'N6');
} };
// ---------------------------------------------------------------- outro
S.outro = { bg: C.ink, draw(g, t, T, E) {
  const e = T('n2') - .15, e2 = T('n3') - .15, e3 = E('n4') + .6;
  g.in(t, T('n1', 1), () => { g.t('The rate is fixed.', 160, 480, 122, C.white, 'A9'); }, { end: e }); g.in(t, T('n1', 2), () => g.t('The payment never was.', 160, 640, 122, C.amber, 'A9'), { end: e });
  g.in(t, T('n2'), () => { g.t('+$233', 1120, 520, 210, C.white, 'A9'); g.t('is three increases', 1130, 600, 56, C.mist, 'N6'); [['The new price', L1, C.white], ['The old price, again', L2, C.ink], ['A fuller tank', L3, C.white]].forEach(([s, c, tc], i) => g.pop(t, T('n2', 2 + i), 580, 300 + i * 220, () => { g.r(-420, -90, 840, 180, c, 14); g.t(s, 0, 24, 72, tc, 'A9', 'center'); })); }, { end: e2 });
  g.in(t, T('n3'), () => { const q = out((t - T('n3', 1)) / 1); g.t('NEXT NUMBER', 160, 250, 48, C.amber, 'N7'); g.at(lerp(-400, 620, q), 860, () => g.car(C.red), 2.1); g.l(0, 862, W, 862, C.slate, 6); g.pop(t, T('n3', 1) + 2.8, 1390, 560, () => { g.r(-270, -120, 540, 240, C.white, 14); g.t('Your totaled car', 0, -40, 42, C.slate, 'N6', 'center'); g.t('$??,???', 0, 68, 104, C.ink, mono, 'center'); }); }, { end: e3 });
  g.in(t, e3 + .3, () => { g.t('Open another number', 160, 210, 92, C.white, 'A9'); g.r(160, 300, 980, 552, C.night, 16); g.sr(160, 300, 980, 552, C.slate, 5, 16); g.circ(1500, 530, 170, C.night); g.c.strokeStyle = C.slate; g.c.lineWidth = 5; g.c.beginPath(); g.c.arc(1500, 530, 170, 0, 7); g.c.stroke(); g.t('Subscribe', 1500, 790, 56, C.white, 'A8', 'center'); });
} };
