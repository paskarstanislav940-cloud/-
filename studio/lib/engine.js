const { createCanvas, GlobalFonts, Path2D } = require('@napi-rs/canvas');
const path = require('path');
const F = (p, f, w, n) => GlobalFonts.registerFromPath(path.join(__dirname, '../node_modules/@fontsource', p, 'files', `${f}-latin-${w}-normal.woff2`), n);
F('archivo', 'archivo', 600, 'A6'); F('archivo', 'archivo', 800, 'A8'); F('archivo', 'archivo', 900, 'A9');
F('archivo-narrow', 'archivo-narrow', 600, 'N6'); F('archivo-narrow', 'archivo-narrow', 700, 'N7');
F('ibm-plex-mono', 'ibm-plex-mono', 400, 'M4'); F('ibm-plex-mono', 'ibm-plex-mono', 600, 'M6');
const W = 1920, H = 1080;
const C = { ink: '#101C2C', paper: '#E6ECEE', white: '#FFFFFF', slate: '#5C6B7C', mist: '#C6D0D6', red: '#E0312F', blue: '#2468D6', amber: '#FFB000', teal: '#0E9C8A', sky: '#BFD8F7', night: '#1B2C42' };
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const out = x => 1 - Math.pow(1 - clamp(x), 3);
const io = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const back = x => { x = clamp(x); const c = 1.4; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
const lerp = (a, b, p) => a + (b - a) * p;
const usd = (n, d = 0) => (n < 0 ? '−' : '') + '$' + Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
class G {
  constructor(c) { this.c = c; }
  a(alpha, fn) { if (alpha <= 0.003) return; const c = this.c; c.save(); c.globalAlpha *= clamp(alpha); fn(); c.restore(); }
  at(x, y, fn, s = 1, r = 0) { const c = this.c; c.save(); c.translate(x, y); if (r) c.rotate(r); if (s !== 1) c.scale(s, s); fn(); c.restore(); }
  // enter: fade + rise starting at t0
  in(t, t0, fn, o = {}) { const p = out((t - t0) / (o.d || .5)); if (p <= 0) return; let q = 1; if (o.end) q = 1 - out((t - o.end) / .35); if (q <= 0) return;
    this.a(p * q, () => this.at(0, (1 - p) * (o.dy ?? 36), fn)); }
  pop(t, t0, x, y, fn, end) { const p = (t - t0) / .45; if (p <= 0) return; let q = 1; if (end) q = 1 - out((t - end) / .3); if (q <= 0) return; this.a(clamp(p * 3) * q, () => this.at(x, y, fn, Math.max(.01, lerp(.6, 1, back(p))))); }
  t(s, x, y, size, col = C.ink, font = 'A8', al = 'left') { const c = this.c; c.font = `${size}px ${font}`; c.fillStyle = col; c.textAlign = al; c.textBaseline = 'alphabetic'; c.fillText(s, x, y); }
  w(s, size, font = 'A8') { this.c.font = `${size}px ${font}`; return this.c.measureText(s).width; }
  r(x, y, w, h, col, rad = 0) { const c = this.c; c.fillStyle = col; c.beginPath(); rad ? c.roundRect(x, y, w, h, Math.min(rad, Math.abs(w) / 2, Math.abs(h) / 2)) : c.rect(x, y, w, h); c.fill(); }
  sr(x, y, w, h, col, lw = 4, rad = 0, dash) { const c = this.c; c.save(); c.strokeStyle = col; c.lineWidth = lw; if (dash) c.setLineDash(dash); c.beginPath(); rad ? c.roundRect(x, y, w, h, rad) : c.rect(x, y, w, h); c.stroke(); c.restore(); }
  l(x1, y1, x2, y2, col, lw = 4, dash) { const c = this.c; c.save(); c.strokeStyle = col; c.lineWidth = lw; c.lineCap = dash ? 'butt' : 'round'; if (dash) c.setLineDash(dash); c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); c.restore(); }
  arrow(x1, y1, x2, y2, p, col, lw = 8) { if (p <= 0) return; const x = lerp(x1, x2, p), y = lerp(y1, y2, p), a = Math.atan2(y2 - y1, x2 - x1), h = Math.max(30, lw * 2.8); this.l(x1, y1, x - Math.cos(a) * h * .7, y - Math.sin(a) * h * .7, col, lw); this.poly([[x, y], [x - h * Math.cos(a - .5), y - h * Math.sin(a - .5)], [x - h * Math.cos(a + .5), y - h * Math.sin(a + .5)]], col); }
  poly(p, col) { const c = this.c; c.fillStyle = col; c.beginPath(); p.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath(); c.fill(); }
  circ(x, y, r, col) { const c = this.c; c.fillStyle = col; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); }
  hatch(x, y, w, h, col, gap = 22) { const c = this.c; c.save(); c.beginPath(); c.rect(x, y, w, h); c.clip(); c.strokeStyle = col; c.lineWidth = 5; for (let i = -h; i < w; i += gap) { c.beginPath(); c.moveTo(x + i, y + h); c.lineTo(x + i + h, y); c.stroke(); } c.restore(); }
  check(x, y, s, col, p = 1) { const c = this.c; c.strokeStyle = col; c.lineWidth = s * .2; c.lineCap = 'round'; c.lineJoin = 'round'; c.beginPath(); c.moveTo(x - s * .4, y); const q = clamp(p * 2), r = clamp(p * 2 - 1); c.lineTo(x - s * .4 + s * .3 * q, y + s * .3 * q); if (r > 0) c.lineTo(x - s * .1 + s * .55 * r, y + s * .3 - s * .7 * r); c.stroke(); }
  // --- props. origin = bottom centre
  house(o = {}) { const b = o.body || C.white, f = o.roof || C.ink; this.r(-120, -170, 240, 170, b); this.poly([[-155, -165], [0, -290], [155, -165]], f); this.r(70, -285, 34, 75, f); this.r(-32, -100, 64, 100, o.door || C.red); this.circ(18, -48, 5, C.white); for (const x of [-95, 55]) { this.r(x, -130, 42, 46, o.win || C.sky); this.l(x + 21, -130, x + 21, -84, b, 4); } }
  county(col = C.ink, w = C.white) { this.r(-130, -18, 260, 18, col); this.r(-115, -36, 230, 18, col); for (const x of [-95, -45, 5, 55]) this.r(x + 5, -140, 30, 104, col); this.r(-120, -162, 240, 22, col); this.poly([[-135, -162], [0, -235], [135, -162]], col); this.circ(0, -186, 13, w); }
  umbrella(col = C.ink) { const c = this.c; c.fillStyle = col; c.beginPath(); c.arc(0, -110, 125, Math.PI, 0); for (let i = 0; i < 4; i++) c.arc(93.75 - i * 62.5, -110, 31.25, 0, Math.PI, true); c.fill(); this.l(0, -110, 0, -20, col, 10); c.strokeStyle = col; c.lineWidth = 10; c.lineCap = 'round'; c.beginPath(); c.arc(-20, -20, 20, 0, Math.PI); c.stroke(); this.r(-5, -250, 10, 20, col, 5); }
  car(col = C.red) { this.poly([[-95, -80], [-55, -138], [55, -138], [105, -80]], col); this.r(-170, -86, 340, 58, col, 22); this.poly([[-72, -84], [-44, -124], [-6, -124], [-6, -84]], C.sky); this.poly([[8, -84], [8, -124], [48, -124], [78, -84]], C.sky); for (const x of [-95, 95]) { this.circ(x, -26, 32, C.ink); this.circ(x, -26, 13, C.mist); } }
  doc(w, h, title) { this.c.save(); this.c.shadowColor = 'rgba(16,28,44,.22)'; this.c.shadowBlur = 40; this.c.shadowOffsetY = 16; this.r(0, 0, w, h, C.white); this.c.restore(); this.r(0, 0, w, 14, C.ink); if (title) this.t(title, 44, 82, 34, C.ink, 'N7'); }
  src(s, dark) { this.t(s, 80, 1030, 26, dark ? '#8FA2B5' : C.slate, 'N6'); }
}
module.exports = { G, C, W, H, clamp, out, io, back, lerp, usd, createCanvas };
