const { G, C, createCanvas } = require('../../lib/engine'); const fs = require('fs');
const make = (f, fn) => { const cv = createCanvas(1280, 720), g = new G(cv.getContext('2d')); fn(g); fs.writeFileSync(f, cv.toBuffer('image/png')); };
const O = process.argv[2];
make(O + '/thumbnail-A.png', g => { g.r(0, 0, 1280, 720, C.red);
  g.at(60, 70, () => { g.doc(560, 700); g.t('YOUR MORTGAGE', 44, 100, 46, C.slate, 'N7'); g.t('FIXED', 40, 255, 136, C.ink, 'A9'); g.t('RATE', 40, 385, 136, C.ink, 'A9'); g.l(28, 238, 520, 172, C.red, 24); for (let i = 0; i < 3; i++) g.r(44, 470 + i * 50, 460 - i * 90, 18, C.mist); }, 1, -.045);
  g.t('+$233', 668, 390, 170, C.white, 'A9'); g.r(675, 440, 545, 116, C.ink, 14); g.t('EVERY MONTH', 947, 520, 62, C.white, 'A9', 'center'); });
make(O + '/thumbnail-B.png', g => { g.r(0, 0, 1280, 720, C.ink); g.r(0, 610, 1280, 110, C.night); g.at(330, 612, () => g.house({ roof: C.red, body: C.white, door: C.ink }), 1.75);
  const y0 = 612; [[33, C.teal, 60], [100, C.amber, 160], [100, C.blue, 160]].reduceRight((y, [v, c, h]) => { g.r(750, y - h, 400, h - 6, c); g.t('+$' + v, 950, y - h / 2 + (h > 100 ? 36 : 18), h > 100 ? 112 : 54, c === C.amber ? C.ink : C.white, 'A9', 'center'); return y - h; }, y0);
  g.t('“FIXED”', 950, 180, 128, C.white, 'A9', 'center'); });
