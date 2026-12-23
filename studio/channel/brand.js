const { G, C, createCanvas } = require('../lib/engine'); const fs = require('fs'), O = __dirname;
const save = (n, cv) => fs.writeFileSync(`${O}/${n}.png`, cv.toBuffer('image/png'));
function mark(s) { // "#" cut into the three layers
  const cv = createCanvas(s, s), c = cv.getContext('2d'), g = new G(c); g.t('#', s / 2, s * .86, s * 1.02, '#fff', 'A9', 'center');
  c.globalCompositeOperation = 'source-atop'; const a = s * .13, h = s * .74, k = [[0, .34, C.teal], [.34, .67, C.amber], [.67, 1.01, C.blue]];
  for (const [p, q, col] of k) { c.fillStyle = col; c.fillRect(0, a + h * p, s, h * (q - p)); } return cv; }
let cv = createCanvas(800, 800), g = new G(cv.getContext('2d')); g.r(0, 0, 800, 800, C.ink); g.c.drawImage(mark(680), 60, 56); save('avatar', cv);
cv = createCanvas(300, 300); g = new G(cv.getContext('2d')); g.circ(150, 150, 150, C.ink); g.c.drawImage(mark(230), 35, 34); save('watermark', cv);
// banner 2560x1440, phone-safe area 1544x423 in the centre
cv = createCanvas(2560, 1440); g = new G(cv.getContext('2d')); g.r(0, 0, 2560, 1440, C.ink);
const x = 560, y = 720; g.t('Open the Number', x, y - 10, 150, C.white, 'A9'); g.t('The math behind the bills Americans pay', x + 6, y + 75, 62, C.amber, 'N7');
g.r(x + 6, y + 125, 1330 * 100 / 233, 26, C.blue); g.r(x + 6 + 1330 * 100 / 233, y + 125, 1330 * 100 / 233, 26, C.amber); g.r(x + 6 + 1330 * 200 / 233, y + 125, 1330 * 33 / 233, 26, C.teal);
g.at(330, 1190, () => g.house({ body: C.night, roof: C.slate, door: C.red, win: C.ink }), .85); g.at(1010, 1190, () => g.umbrella(C.slate), .85); g.at(1600, 1190, () => g.county(C.slate, C.ink), .85); g.at(2210, 1190, () => g.car(C.slate), .9); g.r(0, 1190, 2560, 8, C.slate); save('banner', cv);
if (process.argv[2]) { const t = createCanvas(1600, 1000); g = new G(t.getContext('2d')); g.r(0, 0, 1600, 1000, '#fff'); g.c.drawImage(cv, 0, 0, 1600, 900); g.sr(508 / 1.6, 508.5 / 1.6, 1544 / 1.6, 423 / 1.6, 'red', 2); const { loadImage } = require('@napi-rs/canvas'); loadImage(O + '/avatar.png').then(i => { g.c.save(); g.c.beginPath(); g.c.arc(200, 150, 130, 0, 7); g.c.clip(); g.c.drawImage(i, 70, 20, 260, 260); g.c.restore(); g.c.save(); g.c.beginPath(); g.c.arc(420, 150, 24, 0, 7); g.c.clip(); g.c.drawImage(i, 396, 126, 48, 48); g.c.restore(); fs.writeFileSync(process.argv[2], t.toBuffer('image/png')); }); }
