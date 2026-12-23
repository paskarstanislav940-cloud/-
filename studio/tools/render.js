// node tools/render.js <episode> [--stills t1,t2,...|--sheet N] ; default: full video, 4 parallel workers
const { spawn, fork, execFileSync } = require('child_process'); const fs = require('fs'), path = require('path');
const { G, W, H, C, io, createCanvas } = require('../lib/engine');
const ep = path.resolve(process.argv[2]), B = ep + '/build', FPS = 30, tm = JSON.parse(fs.readFileSync(B + '/timing.json')), S = require(ep + '/scenes.js');
const L = Object.fromEntries(tm.lines.map(l => [l.id, l]));
const T = (id, k = 0) => { const s = L[id].sents[k]; if (!s) throw Error(`no sentence ${id}/${k}`); return s.t0; }, E = id => L[id].t1;
const names = [...new Set(tm.lines.map(l => l.scene))], st = names.map((n, i) => i ? tm.lines.find(l => l.scene === n).t0 - .4 : 0);
const cv = createCanvas(W, H), c = cv.getContext('2d'), g = new G(c);
function scene(i, t) { const s = S[names[i]], end = st[i + 1] ?? tm.duration, z = 1 + .018 * (t - st[i]) / (end - st[i]); c.fillStyle = s.bg; c.fillRect(0, 0, W, H); c.save(); c.translate(W / 2, H / 2); c.scale(z, z); c.translate(-W / 2, -H / 2); s.draw(g, t, T, E); c.restore(); }
function frame(t) { let i = st.length - 1; while (i && t < st[i]) i--; c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; const p = (t - st[i]) / .45;
  if (i && p < 1) { scene(i - 1, t); const x = W * (1 - io(p)); c.save(); c.beginPath(); c.rect(x, 0, W, H); c.clip(); scene(i, t); c.restore(); c.fillStyle = C.ink; c.fillRect(x - 14, 0, 14, H); } else scene(i, t);
  const o = tm.duration - t; if (o < .8) { c.fillStyle = `rgba(0,0,0,${1 - o / .8})`; c.fillRect(0, 0, W, H); } }
const arg = process.argv[3];
if (arg === '--stills') { for (const t of process.argv[4].split(',')) { frame(+t); fs.writeFileSync(`${B}/still_${t}.png`, cv.toBuffer('image/png')); } }
else if (arg === '--sheet') { // contact sheets: one frame near the end of every line
  const ts = tm.lines.map(l => [l.id, l.t1 - .05]).concat([['end', tm.duration - 4]]), n = 12, sh = createCanvas(1920, 1440), s = sh.getContext('2d');
  for (let p = 0; p * n < ts.length; p++) { s.fillStyle = '#888'; s.fillRect(0, 0, 1920, 1440); ts.slice(p * n, p * n + n).forEach(([id, t], j) => { frame(t); const x = j % 3 * 640, y = (j / 3 | 0) * 360; s.drawImage(cv, x + 2, y + 2, 636, 356); s.fillStyle = '#f0f'; s.font = '22px A8'; s.fillText(id, x + 10, y + 350); }); fs.writeFileSync(`${B}/sheet${p}.png`, sh.toBuffer('image/png')); } }
else if (arg === '--part') { const [a, b, f] = [+process.argv[4], +process.argv[5], process.argv[6]];
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', FPS, '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', f], { stdio: ['pipe', 'inherit', 'inherit'] });
  (async () => { for (let i = a; i < b; i++) { frame(i / FPS); const d = Buffer.from(c.getImageData(0, 0, W, H).data.buffer); if (!ff.stdin.write(d)) await new Promise(r => ff.stdin.once('drain', r)); } ff.stdin.end(); })(); ff.on('close', x => process.exit(x)); }
else { const N = Math.round(tm.duration * FPS), P = 24, q = [...Array(P).keys()], fl = q.map(i => `${B}/part${String(i).padStart(2, '0')}.mp4`); let bad = 0;
  const go = () => { const i = q.shift(); if (i === undefined) return Promise.resolve(); return new Promise(r => fork(__filename, [ep, '--part', Math.round(N * i / P), Math.round(N * (i + 1) / P), fl[i]]).on('exit', x => { if (x) bad++; r(); })).then(go); };
  Promise.all([1, 2, 3, 4].map(go)).then(() => { if (bad) { console.error('failed parts', bad); process.exit(1); } fs.writeFileSync(B + '/list.txt', fl.map(f => `file '${f}'`).join('\n')); execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', B + '/list.txt', '-c', 'copy', B + '/video.mp4']); console.log('frames', N); }); }
