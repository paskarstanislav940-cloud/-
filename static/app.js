import { W, H, bandCount, drawFrame } from './preview.js';
import { el, fill, get, icon, renderPanel, TABS } from './panel.js';

const $ = id => document.getElementById(id);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const enc = encodeURIComponent;
const video = $('video'), loop = $('loop');

const S = { layout: null, export: null };       // макет — то, что уходит в пресет
let info, banners = [], sources = [], meta = null, tab = 'Кадр';
let tIn = 0, tOut = 0, view = [0, 1], segments = [], selected = -1;
let layers = { base: null, mid: null }, levels = null, jobs = [], logJob = null, logPos = 0, preset = '';

// ---------- утилиты
async function api(path, opt = {}) {
  if (opt.json !== undefined) opt = { method: 'POST', ...opt, body: JSON.stringify(opt.json), headers: { 'Content-Type': 'application/json' } };
  let r;
  try { r = await fetch('/api/' + path, opt); }
  catch { throw new Error('Сервер не отвечает. Проверьте окно, где запущен run.py'); }
  if (!r.ok) {
    let d; try { d = (await r.json()).detail; } catch { d = r.statusText; }
    throw new Error(typeof d === 'string' ? d : JSON.stringify(d));
  }
  return opt.raw ? r : r.json();
}
let toastT;
function toast(msg, bad = false) {
  $('toast').textContent = msg;
  $('toast').className = 'on' + (bad ? ' bad' : '');
  clearTimeout(toastT);
  toastT = setTimeout(() => { $('toast').className = ''; }, bad ? 7000 : 3000);
}
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, true); } };
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
function tc(t) {
  const c = Math.round(Math.max(0, t) * 100), p = n => String(n).padStart(2, '0');
  return `${Math.floor(c / 360000)}:${p(Math.floor(c / 6000) % 60)}:${p(Math.floor(c / 100) % 60)}.${p(c % 100)}`;
}
function parseTc(s) {
  const parts = s.trim().replace(',', '.').split(':').map(Number);
  if (!s.trim() || parts.length > 3 || parts.some(x => !Number.isFinite(x) || x < 0)) return null;
  return parts.reduce((a, x) => a * 60 + x, 0);
}
function drag(node, onStart) {
  node.addEventListener('pointerdown', e => {
    if (e.button) return;
    const move = onStart(e);
    if (!move) return;
    e.preventDefault(); e.stopPropagation();
    node.setPointerCapture(e.pointerId);
    const x0 = e.clientX, y0 = e.clientY;
    const mv = ev => move(ev.clientX - x0, ev.clientY - y0, ev);
    const up = () => { node.removeEventListener('pointermove', mv); node.removeEventListener('pointerup', up); node.removeEventListener('pointercancel', up); };
    node.addEventListener('pointermove', mv);
    node.addEventListener('pointerup', up);
    node.addEventListener('pointercancel', up);
  });
}

// ---------- макет с учётом выбранного отрезка
function overrideOf(s) {
  if (!s || !s.kind) return null;
  return s.kind === 'q' ? { nick: s.nick, text: s.text } : { image: s.kind.slice(4) };
}
function effective() {
  const ov = overrideOf(segments[selected]);
  if (!ov) return S.layout;
  const l = structuredClone(S.layout);
  l.middle.enabled = true;
  if (ov.image) { l.middle.mode = 'image'; l.middle.image = ov.image; }
  else { l.middle.mode = 'question'; Object.assign(l.middle.question, ov); }
  return l;
}

const layerKeys = {};
async function loadLayer(kind) {
  const l = effective();
  // ключ — только то, от чего слой зависит, чтобы не дёргать сервер из-за эквалайзера
  const key = JSON.stringify(kind === 'mid' ? [l.top, l.mid, l.middle] : [l.top, l.mid, l.middle.bg, l.middle.enabled, { ...l.bottom, viz: 0, crop: 0 }]);
  if (layerKeys[kind] === key) return;
  layerKeys[kind] = key;
  try {
    const bmp = await createImageBitmap(await (await api('layers/' + kind, { json: l, raw: true })).blob());
    if (layerKeys[kind] === key) layers[kind] = bmp;
  } catch (e) {
    if (layerKeys[kind] === key) { layerKeys[kind] = null; layers[kind] = null; toast(e.message, true); }
  }
}
const refreshLayers = debounce(() => { loadLayer('base'); loadLayer('mid'); }, 90);

let levelsKey = '';
async function loadLevels() {
  if (!meta || S.layout.bottom.mode !== 'viz') return;
  const v = S.layout.bottom.viz, bands = bandCount(v);
  let a = 0, b = meta.duration;
  if (b > 180) {
    const t = video.currentTime;
    a = t >= tIn && t <= tOut && t < tIn + 175 ? tIn : Math.max(0, t - 5);
    b = Math.min(meta.duration, a + 180);
  }
  const q = new URLSearchParams({ start: a, end: b, ref_start: tIn, ref_end: tOut, bands, sensitivity: v.sensitivity, smoothing: v.smoothing });
  const key = meta.name + q;
  if (key === levelsKey) return;
  levelsKey = key;
  const buf = new Uint8Array(await (await api(`sources/${enc(meta.name)}/levels?${q}`, { raw: true })).arrayBuffer());
  if (levelsKey === key) levels = { a, b, bands, buf };
}
const refreshLevels = debounce(() => loadLevels().catch(e => { levelsKey = ''; toast(e.message, true); }), 200);

function levelsNow() {
  const bands = bandCount(S.layout.bottom.viz), out = new Float32Array(bands);
  if (!levels || levels.bands !== bands) return out;
  const t = video.currentTime, i = Math.floor((t - levels.a) * 30);
  if (t > levels.b - .1 && levels.b < meta.duration || t < levels.a) refreshLevels();
  if (i < 0 || (i + 1) * bands > levels.buf.length) return out;
  for (let k = 0; k < bands; k++) out[k] = levels.buf[i * bands + k] / 255;
  return out;
}

const store = debounce(() => {
  try { localStorage.setItem('layout', JSON.stringify(S)); } catch { /* приватный режим */ }
}, 300);
function changed(path = '') {
  $('still').hidden = true;
  if (/^layout\.(top|mid|pad_top)$/.test(path)) {
    S.layout.top = Math.round(S.layout.top / 2) * 2;
    S.layout.mid = clamp(Math.round(S.layout.mid / 2) * 2, 0, H - S.layout.top);
    S.layout.pad_top = clamp(Math.round(S.layout.pad_top / 2) * 2, 0, S.layout.top - 64);
    if ($('lock').checked) { refit('cam'); refit('bottom'); }
    syncPanel();
  }
  if (/\.fit$/.test(path) || !path) placeCrops();
  loadLoop(); store(); refreshLayers(); refreshLevels(); placeSplits(); placeCrops();
}
function syncPanel() {  // обновить числа без пересборки, чтобы не терять фокус
  for (const n of $('panel').querySelectorAll('[data-path]')) {
    if (n !== document.activeElement || n.type === 'range') n.value = +(+get(S, n.dataset.path)).toFixed(3);
    if (n.type === 'range') fill(n);
  }
}
const ctx = {
  state: S, change: changed, get info() { return info; }, banners: () => banners,
  uploadBanner(path) { pickFile('image/png,image/jpeg,image/webp', f => uploadBanner(f, path)); },
  deleteBanner: guard(async name => {
    if (!confirm(`Удалить баннер «${name}» с диска?`)) return;
    await api('banners/' + enc(name), { method: 'DELETE' });
    for (const p of ['middle', 'bottom']) if (S.layout[p].image === name) S.layout[p].image = null;
    for (const s of segments) if (s.kind === 'img:' + name) s.kind = '';
    await loadBanners(); changed();
  }),
  cropUI,
  sources: () => sources,
  setLoop: guard(async name => {
    if (name) await ensureReady(name);
    S.layout.bottom.loop = name || null;
    panel(); changed();
  }),
  uploadLoop: () => pickFile('video/*,.mkv', guard(async f => {
    const name = await sendVideo(f);
    await loadSources(); await ctx.setLoop(name);
  })),
};
let loopName = null;
function loadLoop() {
  const n = S.layout.bottom.mode === 'loop' ? S.layout.bottom.loop : null;
  if (n === loopName) return;
  loopName = n;
  if (n) loop.src = `/api/sources/${enc(n)}/media`; else { loop.removeAttribute('src'); loop.load(); }
}
loop.onloadedmetadata = () => syncLoop();
loop.onerror = () => { if (loopName) toast(`Ролик «${loopName}» не найден или не подготовлен. Выберите его заново на вкладке «Низ»`, true); };
function syncLoop() {  // в готовом видео ролик стартует вместе с отрезком
  if (!loopName || !loop.duration) return;
  const want = Math.max(0, video.currentTime - tIn) % loop.duration, d = Math.abs(loop.currentTime - want);
  if (Math.min(d, loop.duration - d) > .3 && !loop.seeking) loop.currentTime = want;
  if (video.paused !== loop.paused) video.paused ? loop.pause() : loop.play().catch(() => {});
}
async function ensureReady(name) {
  if ((await api('sources')).find(s => s.name === name)?.ready) return;
  const { id } = await api(`sources/${enc(name)}/prepare`, { method: 'POST' });
  toast('Готовлю ролик…'); poll();
  for (;;) {
    const j = (await api('jobs')).find(x => x.id === id);
    if (!j || j.status === 'done') return;
    if (j.status === 'error' || j.status === 'cancelled') throw new Error(j.error || 'Подготовка отменена');
    await new Promise(r => setTimeout(r, 300));
  }
}
function panel() {
  $('tabs').replaceChildren(...Object.keys(TABS).map(t => el('button', { textContent: t, className: t === tab ? 'on' : '', onclick: () => { tab = t; panel(); } })));
  renderPanel($('panel'), tab, ctx);
}

// ---------- кроп
const cropObj = which => which === 'cam' ? S.layout.cam : S.layout.bottom.crop;
const blockAspect = which => W / Math.max(2, which === 'cam' ? S.layout.top - S.layout.pad_top : H - S.layout.top - S.layout.mid);
function refit(which) {
  if (!meta) return;
  const c = cropObj(which), asp = blockAspect(which) * meta.height / meta.width;  // в долях кадра
  const cx = c.x + c.w / 2, cy = c.y + c.h / 2;
  const w = Math.min(c.w, 1, asp), h = w / asp;
  Object.assign(c, { w, h, x: clamp(cx - w / 2, 0, 1 - w), y: clamp(cy - h / 2, 0, 1 - h) });
}
function placeCrops() {
  for (const [id, which] of [['cropCam', 'cam'], ['cropBottom', 'bottom']]) {
    const c = cropObj(which), n = $(id);
    n.hidden = which === 'bottom' && S.layout.bottom.mode !== 'video';
    Object.assign(n.style, { left: c.x * 100 + '%', top: c.y * 100 + '%', width: c.w * 100 + '%', height: c.h * 100 + '%' });
    if (meta) n.dataset.size = `${Math.round(c.w * meta.width)}×${Math.round(c.h * meta.height)}`;
  }
  for (const n of $('panel').querySelectorAll('[data-crop]')) if (n !== document.activeElement) n.value = cropPx(n);
}
const cropPx = n => {
  const [which, k] = n.dataset.crop.split('.'), full = k === 'x' || k === 'w' ? meta?.width ?? 1920 : meta?.height ?? 1080;
  return Math.round(cropObj(which)[k] * full);
};
function cropUI(path) {
  const which = path === 'layout.cam' ? 'cam' : 'bottom', box = el('div', { className: 'row' });
  box.style.gridTemplateColumns = 'repeat(4, 1fr)';
  for (const [k, t] of [['x', 'X'], ['y', 'Y'], ['w', 'Ширина'], ['h', 'Высота']]) {
    const n = el('input', { type: 'number', min: 0, step: 2, ariaLabel: t });
    n.dataset.crop = `${which}.${k}`;
    n.value = cropPx(n);
    n.style.width = '100%';
    n.onchange = () => {
      const c = cropObj(which), full = k === 'x' || k === 'w' ? meta?.width ?? 1920 : meta?.height ?? 1080;
      const v = (n.valueAsNumber || 0) / full;
      if (k === 'x') c.x = clamp(v, 0, 1 - c.w);
      else if (k === 'y') c.y = clamp(v, 0, 1 - c.h);
      else {
        const pos = k === 'w' ? 'x' : 'y';
        c[k] = clamp(v, 16 / full, 1 - c[pos]);
        if ($('lock').checked && meta) {
          const asp = blockAspect(which) * meta.height / meta.width;
          let w = k === 'w' ? c.w : c.h * asp;
          w = Math.min(w, 1 - c.x, (1 - c.y) * asp);
          c.w = w; c.h = w / asp;
        }
      }
      n.blur(); changed();
    };
    box.append(el('div', {}, el('label', { textContent: t, className: 'dim' }), n));
  }
  return box;
}
function initCrop(id, which) {
  const node = $(id);
  drag(node, () => {
    const c = cropObj(which), r0 = { ...c }, r = $('vwrap').getBoundingClientRect();
    return (dx, dy) => {
      c.x = clamp(r0.x + dx / r.width, 0, 1 - c.w); c.y = clamp(r0.y + dy / r.height, 0, 1 - c.h);
      changed();
    };
  });
  for (const hy of [-1, 0, 1]) for (const hx of [-1, 0, 1]) {
    if (!hx && !hy) continue;
    const h = el('i');
    Object.assign(h.style, { left: (hx + 1) * 50 + '%', top: (hy + 1) * 50 + '%', cursor: !hx ? 'ns-resize' : !hy ? 'ew-resize' : hx === hy ? 'nwse-resize' : 'nesw-resize' });
    node.append(h);
    drag(h, () => {
      const c = cropObj(which), r0 = { ...c }, r = $('vwrap').getBoundingClientRect(), MIN = .03;
      return (px, py) => {
        const dx = px / r.width * hx, dy = py / r.height * hy;
        if ($('lock').checked) {
          const asp = blockAspect(which) * meta.height / meta.width;
          // неподвижная точка — противоположный край (или центр, если тянут за середину стороны)
          const ax = r0.x + r0.w * (1 - hx) / 2, ay = r0.y + r0.h * (1 - hy) / 2;
          const room = (a, s) => s > 0 ? 1 - a : s < 0 ? a : 2 * Math.min(a, 1 - a);
          let w = Math.max(hx ? r0.w + dx : 0, hy ? (r0.h + dy) * asp : 0);
          w = clamp(w, MIN, Math.min(room(ax, hx), room(ay, hy) * asp));
          const hh = w / asp;
          Object.assign(c, { w, h: hh, x: clamp(ax - w * (1 - hx) / 2, 0, 1 - w), y: clamp(ay - hh * (1 - hy) / 2, 0, 1 - hh) });
        } else {
          if (hx > 0) c.w = clamp(r0.w + dx, MIN, 1 - r0.x);
          if (hx < 0) { c.w = clamp(r0.w + dx, MIN, r0.x + r0.w); c.x = Math.max(0, r0.x + r0.w - c.w); }
          if (hy > 0) c.h = clamp(r0.h + dy, MIN, 1 - r0.y);
          if (hy < 0) { c.h = clamp(r0.h + dy, MIN, r0.y + r0.h); c.y = Math.max(0, r0.y + r0.h - c.h); }
        }
        changed();
      };
    });
  }
}

// ---------- макет 9:16: размеры, границы, перетаскивание
function fitStage() {
  const s = $('stage'), h = Math.min(s.clientHeight - 20, (s.clientWidth - 20) * 16 / 9);
  $('frame').style.height = h + 'px'; $('frame').style.width = h * 9 / 16 + 'px';
  if (meta) {
    const v = $('viewer'), k = Math.min(v.clientWidth / meta.width, v.clientHeight / meta.height);
    const w = meta.width * k, hh = meta.height * k;
    Object.assign($('vwrap').style, { width: w + 'px', height: hh + 'px', left: (v.clientWidth - w) / 2 + 'px', top: (v.clientHeight - hh) / 2 + 'px' });
  }
  const t = $('timeline'), d = devicePixelRatio || 1;
  t.width = t.clientWidth * d; t.height = t.clientHeight * d;
}
function placeSplits() {
  $('split1').style.top = S.layout.top / H * 100 + '%';
  $('split2').style.top = (S.layout.top + S.layout.mid) / H * 100 + '%';
}
drag($('split1'), () => {
  const t0 = S.layout.top, sum = t0 + S.layout.mid, k = H / $('frame').clientHeight, m0 = S.layout.mid;
  return (dx, dy) => { // нижняя граница стоит на месте, меняются верх и середина
    S.layout.top = m0 ? clamp(t0 + dy * k, 200, sum) : clamp(t0 + dy * k, 200, H);
    S.layout.mid = m0 ? sum - S.layout.top : 0;
    changed('layout.top');
  };
});
drag($('split2'), () => {
  const m0 = S.layout.mid, k = H / $('frame').clientHeight;
  return (dx, dy) => { S.layout.mid = clamp(m0 + dy * k, 0, Math.min(1000, H - S.layout.top)); changed('layout.mid'); };
});
drag($('canvas'), e => {
  const r = $('canvas').getBoundingClientRect(), k = H / r.height, y = (e.clientY - r.top) * k;
  const l = S.layout, by = l.top + l.mid;
  if (l.middle.enabled && Math.abs(y - (l.top + l.mid / 2 + l.middle.offset_y)) < Math.max(90, l.mid / 2)) {
    const o = l.middle.offset_y;
    return (dx, dy) => { l.middle.offset_y = clamp(Math.round((o + dy * k) / 2) * 2, -900, 900); syncPanel(); changed(); };
  }
  if (l.bottom.mode === 'viz' && y > by) {
    const v = l.bottom.viz, { cx, cy } = v;
    return (dx, dy) => { v.cx = clamp(cx + dx * k / W, 0, 1); v.cy = clamp(cy + dy * k / (H - by), 0, 1); syncPanel(); changed(); };
  }
});
$('exact').onclick = guard(async () => {
  if (!meta) return toast('Сначала откройте исходник', true);
  $('exact').disabled = true;
  try {
    const r = await api('frame', { json: { source: meta.name, layout: effective(), t: video.currentTime, start: tIn, end: tOut }, raw: true });
    URL.revokeObjectURL($('still').src);
    $('still').src = URL.createObjectURL(await r.blob());
    video.pause(); $('still').hidden = false;
    toast('Кадр из FFmpeg. Клик по нему вернёт живое превью');
  } finally { $('exact').disabled = false; }
});
$('still').onclick = () => { $('still').hidden = true; };

// ---------- таймлайн
const tl = $('timeline');
const xOf = t => (t - view[0]) / (view[1] - view[0]) * tl.clientWidth;
const tOf = x => view[0] + x / tl.clientWidth * (view[1] - view[0]);
function drawTimeline() {
  const g = tl.getContext('2d'), d = devicePixelRatio || 1, w = tl.clientWidth, h = tl.clientHeight;
  g.setTransform(d, 0, 0, d, 0, 0);
  g.clearRect(0, 0, w, h);
  if (!meta) return;
  g.fillStyle = '#3a2116'; g.fillRect(xOf(tIn), 16, xOf(tOut) - xOf(tIn), h - 16);
  const env = meta.env, st = meta.env_step;
  const mid = (h + 18) / 2;
  for (let x = 0; x < w; x += 3) {
    const a = Math.floor(tOf(x) / st), b = Math.max(a + 1, Math.floor(tOf(x + 3) / st));
    let m = -80;
    for (let i = a; i < b && i < env.length; i++) if (env[i] > m) m = env[i];
    const hh = Math.max(0, (m + 55) / 55) * (h - 26), t = tOf(x);
    g.fillStyle = t >= tIn && t <= tOut ? '#ff7433' : '#454d54';
    g.fillRect(x, mid - hh / 2 - 1, 2, hh + 2);
  }
  const span = view[1] - view[0];
  const step = [.1, .5, 1, 5, 10, 30, 60, 300, 600, 1800, 3600].find(s => s / span * w > 74) ?? 7200;
  g.font = '10px Mono'; g.textBaseline = 'middle';
  for (let t = Math.ceil(view[0] / step) * step; t < view[1]; t += step) {
    g.fillStyle = '#31373d'; g.fillRect(xOf(t), 3, 1, 10);
    g.fillStyle = '#8e979f'; g.fillText(tc(t).slice(0, step < 1 ? -1 : -3), xOf(t) + 4, 7);
  }
  segments.forEach((s, i) => {
    const x = xOf(s.start), ww = xOf(s.end) - x;
    g.fillStyle = i === selected ? '#ff7433' : '#3cc4e6'; g.fillRect(x + 1, 15, Math.max(2, ww - 2), 3);
  });
  g.fillStyle = '#ff7433';
  for (const x of [xOf(tIn), xOf(tOut) - 4]) { g.beginPath(); g.roundRect(x, 16, 4, h - 16, 2); g.fill(); }
  g.fillStyle = '#fff'; g.fillRect(xOf(video.currentTime) - .75, 0, 1.5, h);
  g.beginPath(); g.arc(xOf(video.currentTime), 4, 4, 0, 7); g.fill();
}
function setRange(a, b, keep = false) {
  if (!meta) return;
  tIn = clamp(a, 0, meta.duration - .5); tOut = clamp(b, tIn + .5, meta.duration);
  if (!keep && segments[selected]) { segments[selected].start = tIn; segments[selected].end = tOut; drawSegments(); }
  syncRange(); refreshLevels();
}
function syncRange() {
  $('tIn').value = tc(tIn); $('tOut').value = tc(tOut); $('len').textContent = (tOut - tIn).toFixed(2) + ' с';
}
drag(tl, e => {
  if (!meta) return;
  const r = tl.getBoundingClientRect(), x = e.clientX - r.left;
  const at = ev => clamp(tOf(ev.clientX - r.left), 0, meta.duration);
  const dIn = Math.abs(x - xOf(tIn)), dOut = Math.abs(x - xOf(tOut));
  if (Math.min(dIn, dOut) < 7 && e.clientY - r.top > 14) {
    return dIn < dOut ? (a, b, ev) => { setRange(Math.min(at(ev), tOut - .5), tOut); seek(tIn); }
                      : (a, b, ev) => { setRange(tIn, at(ev)); seek(tOut - .05); };
  }
  seek(at(e));
  return (a, b, ev) => seek(at(ev));
});
tl.addEventListener('pointermove', e => {
  const x = e.offsetX;
  tl.style.cursor = meta && e.offsetY > 14 && Math.min(Math.abs(x - xOf(tIn)), Math.abs(x - xOf(tOut))) < 7 ? 'ew-resize' : 'crosshair';
});
tl.addEventListener('wheel', e => {
  if (!meta) return;
  e.preventDefault();
  let [a, b] = view;
  const D = meta.duration, d = e.deltaY || e.deltaX;
  if (e.shiftKey || !e.deltaY) { const s = clamp(d / 600 * (b - a), -a, D - b); a += s; b += s; }
  else {
    const t = tOf(e.offsetX), k = Math.exp(d * .0015), span = clamp((b - a) * k, Math.min(2, D), D), f = (t - a) / (b - a);
    a = clamp(t - span * f, 0, D - span); b = a + span;
  }
  view = [a, b];
}, { passive: false });

// ---------- воспроизведение
const seek = t => { video.currentTime = t; $('still').hidden = true; };
const toggle = () => {
  if (!meta) return;
  if (video.paused) { $('still').hidden = true; video.play().catch(e => toast('Не воспроизводится: ' + e.message, true)); } else video.pause();
};
video.onplay = video.onpause = () => { $('play').replaceChildren(icon(video.paused ? 'play' : 'pause')); $('play').ariaLabel = video.paused ? 'Пуск' : 'Пауза'; };
const step = n => { video.pause(); seek(clamp(video.currentTime + n / (meta?.fps || 30), 0, video.duration || 0)); };
$('play').onclick = toggle; $('stepB').onclick = () => step(-1); $('stepF').onclick = () => step(1);
const markIn = () => setRange(video.currentTime, Math.max(tOut, video.currentTime + .5));
const markOut = () => setRange(Math.min(tIn, Math.max(0, video.currentTime - .5)), video.currentTime);
$('markIn').onclick = markIn; $('markOut').onclick = markOut;
$('tIn').onchange = e => { const t = parseTc(e.target.value); t === null ? syncRange() : setRange(t, tOut); };
$('tOut').onchange = e => { const t = parseTc(e.target.value); t === null ? syncRange() : setRange(tIn, t); };
addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input:not([type=range]):not([type=checkbox]), textarea, select, dialog')) return;
  const f = { Space: toggle, KeyI: markIn, KeyO: markOut, ArrowLeft: () => step(e.shiftKey ? -30 : -1), ArrowRight: () => step(e.shiftKey ? 30 : 1) }[e.code];
  if (!f || (e.target.type === 'range' && e.code.startsWith('Arrow'))) return;
  e.preventDefault(); f();
});
addEventListener('keyup', e => { if (e.code === 'Space' && e.target.tagName === 'BUTTON') e.preventDefault(); });

// ---------- отрезки
function drawSegments() {
  $('segments').replaceChildren(...segments.map((s, i) => {
    const time = k => el('input', {
      className: 'tc', value: tc(s[k]), ariaLabel: k === 'start' ? 'Начало' : 'Конец',
      onchange: e => {
        const t = parseTc(e.target.value); selected = i;
        if (t !== null) setRange(k === 'start' ? t : s.start, k === 'end' ? t : s.end);
        drawSegments();
      },
    });
    const sel = el('select', { ariaLabel: 'Середина отрезка', title: 'Что показать в середине именно этого ролика',
      onchange: () => { s.kind = sel.value; if (s.kind === 'q') { s.nick ??= S.layout.middle.question.nick; s.text ??= S.layout.middle.question.text; } pick(i); } });
    for (const [v, t] of [['', 'Середина: как в макете'], ['q', 'Свой вопрос'], ...banners.map(b => ['img:' + b, 'Баннер: ' + b])])
      sel.append(el('option', { value: v, textContent: t, selected: v === s.kind }));
    const row = el('div', { className: 'seg' + (i === selected ? ' on' : '') },
      el('button', { className: 'n mono', textContent: i + 1, title: 'Показать отрезок', onclick: () => { pick(i); seek(s.start); } }),
      time('start'), time('end'), el('span', { className: 'mono dim', textContent: (s.end - s.start).toFixed(1) + ' с' }), sel,
      el('button', { className: 'ic', title: 'Убрать отрезок', ariaLabel: 'Убрать отрезок', onclick: () => { segments.splice(i, 1); pick(-1); } }, icon('x')));
    if (s.kind === 'q') row.append(el('div', { className: 'q' },
      el('input', { value: s.nick, maxLength: 60, ariaLabel: 'Ник', oninput: e => { s.nick = e.target.value; if (selected !== i) pickQuiet(i); refreshLayers(); } }),
      el('input', { value: s.text, maxLength: 600, ariaLabel: 'Сообщение', oninput: e => { s.text = e.target.value; if (selected !== i) pickQuiet(i); refreshLayers(); } })));
    return row;
  }));
  $('render').textContent = segments.length ? `Рендер: ${segments.length} шт.` : 'Рендер выделения';
}
function pickQuiet(i) {
  selected = i;
  const s = segments[i];
  if (s) setRange(s.start, s.end, true);
  [...$('segments').children].forEach((n, k) => n.classList.toggle('on', k === i));
}
function pick(i) { pickQuiet(i); drawSegments(); refreshLayers(); $('still').hidden = true; }
$('segAdd').onclick = () => {
  if (!meta) return toast('Сначала откройте исходник', true);
  segments.push({ start: tIn, end: tOut, kind: '' }); pick(segments.length - 1);
};
$('segClear').onclick = () => { segments = []; pick(-1); };
$('cutMode').onchange = () => { $('cutCountL').hidden = $('cutMode').value === 'fixed'; };
$('cutGo').onclick = guard(async () => {
  if (!meta) return toast('Сначала откройте исходник', true);
  if (segments.some(s => s.kind) && !confirm('Список отрезков заменится, свои баннеры и вопросы в нём пропадут. Продолжить?')) return;
  // если выбран отрезок, «выделение» — это он сам; режем весь файл
  const [start, end] = selected >= 0 ? [0, meta.duration] : [tIn, tOut];
  const parts = await api('split', { json: { source: meta.name, mode: $('cutMode').value, start, end, length: +$('cutLen').value, count: +$('cutCount').value } });
  segments = parts.map(p => ({ ...p, kind: '' }));
  selected = -1; drawSegments(); refreshLayers();
  toast(`Отрезков: ${segments.length}`);
});
$('render').onclick = guard(async () => {
  if (!meta) return toast('Сначала откройте исходник', true);
  const list = segments.length ? segments : [{ start: tIn, end: tOut, kind: '' }];
  const added = await api('render', { json: { source: meta.name, layout: S.layout, export: S.export, segments: list.map(s => ({ start: s.start, end: s.end, override: overrideOf(s) })) } });
  showLog(added[0].id); poll();
});

// ---------- исходники
async function loadSources(select) {
  const list = await api('sources');
  sources = list.map(s => s.name);
  const cur = select ?? meta?.name ?? '';
  $('source').replaceChildren(el('option', { value: '', textContent: list.length ? '— выберите файл —' : '— папка uploads пуста —' }),
    ...list.map(s => el('option', { value: s.name, textContent: s.name + (s.duration ? `  ${tc(s.duration).slice(0, -3)}` : ''), selected: s.name === cur })));
}
let wanted = '';
const openSource = guard(async name => {
  wanted = name;
  if (!name) return;
  const ready = (await api('sources')).find(s => s.name === name)?.ready;
  if (!ready) {
    const j = await api(`sources/${enc(name)}/prepare`, { method: 'POST' });
    toast('Анализирую файл…'); showLog(j.id); return poll();
  }
  const m = await api('sources/' + enc(name));
  if (wanted !== name) return;
  meta = m; segments = []; selected = -1; levels = null; levelsKey = '';
  tIn = 0; tOut = Math.min(meta.duration, 60); view = [0, meta.duration];
  $('empty').hidden = true; $('vwrap').hidden = false;
  video.src = `/api/sources/${enc(name)}/media`;
  $('srcInfo').textContent = `${meta.width}×${meta.height}  ${meta.fps} к/с  ${tc(meta.duration)}${meta.has_audio ? '' : '  без звука'}`;
  if ($('lock').checked) { refit('cam'); refit('bottom'); }
  fitStage(); syncRange(); drawSegments(); panel(); changed(); await loadSources(name);
});
video.onerror = () => { if (meta) toast('Браузер не смог открыть видео', true); };
$('source').onchange = e => openSource(e.target.value);
$('srcDelete').onclick = guard(async () => {
  const name = $('source').value;
  if (!name || !confirm(`Удалить «${name}» с диска?`)) return;
  if (meta?.name === name) {
    video.removeAttribute('src'); video.load();
    meta = null; segments = []; selected = -1; $('vwrap').hidden = true; $('empty').hidden = false; $('srcInfo').textContent = ''; drawSegments();
  }
  await api('sources/' + enc(name), { method: 'DELETE' }); await loadSources();
});
function pickFile(accept, cb) { const i = el('input', { type: 'file', accept }); i.onchange = () => i.files[0] && cb(i.files[0]); i.click(); }
$('emptyUpload').onclick = $('srcUpload').onclick = () => $('srcFile').click();
$('srcFile').onchange = e => { if (e.target.files[0]) uploadVideo(e.target.files[0]); e.target.value = ''; };
async function sendVideo(file) {
  const btn = $('srcUpload');
  btn.disabled = true;
  try {
    return await new Promise((ok, bad) => {  // XHR: у fetch нет прогресса отправки
      const x = new XMLHttpRequest();
      x.open('PUT', '/api/sources?name=' + enc(file.name));
      x.upload.onprogress = e => { $('srcUploadT').textContent = `${Math.floor(e.loaded / e.total * 100)}%`; };
      x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch { /* не JSON */ } x.status < 300 ? ok(d.name) : bad(new Error(d.detail || 'Ошибка загрузки')); };
      x.onerror = () => bad(new Error('Загрузка прервалась'));
      x.send(file);
    });
  } finally { btn.disabled = false; $('srcUploadT').textContent = 'Загрузить'; }
}
const uploadVideo = guard(async file => { const name = await sendVideo(file); await loadSources(name); await openSource(name); });
$('dl').onsubmit = guard(async e => {
  e.preventDefault();
  const start = parseTc($('dlFrom').value), end = parseTc($('dlTo').value);
  if (start !== null && end === null) return toast('Укажите и конец куска', true);
  const j = await api('sources/download', { json: { url: $('dlUrl').value.trim(), start, end } });
  autoOpen.add(j.id); showLog(j.id); poll(); $('dlUrl').value = '';
});

// ---------- баннеры
async function loadBanners() { banners = await api('banners'); panel(); drawSegments(); }
const uploadBanner = guard(async (file, path = 'layout.middle.image') => {
  const { name } = await api('banners?name=' + enc(file.name), { method: 'PUT', body: file });
  if (path === 'layout.middle.image') Object.assign(S.layout.middle, { enabled: true, mode: 'image', image: name });
  else S.layout.bottom.image = name;
  await loadBanners(); changed();
});
let depth = 0;
const hasFiles = e => e.dataTransfer?.types.includes('Files');
addEventListener('dragenter', e => { if (hasFiles(e)) { depth++; document.body.classList.add('drop'); } });
addEventListener('dragleave', e => { if (hasFiles(e) && --depth <= 0) { depth = 0; document.body.classList.remove('drop'); } });
addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
addEventListener('drop', async e => {
  if (!hasFiles(e)) return;
  e.preventDefault(); depth = 0; document.body.classList.remove('drop');
  for (const f of [...e.dataTransfer.files]) await (/\.(png|jpe?g|webp)$/i.test(f.name) ? uploadBanner(f) : uploadVideo(f));
});

// ---------- пресеты
async function loadPresets() {
  const list = await api('presets');
  $('preset').replaceChildren(el('option', { value: '', textContent: '— не выбран —' }), ...list.map(n => el('option', { value: n, textContent: n, selected: n === preset })));
}
function applyPreset(p) {
  S.layout = p.layout; S.export = p.export;
  if (!info.encoders.some(e => e.id === S.export.encoder)) S.export.encoder = info.encoders[0]?.id ?? 'libx264';
  panel(); changed();
}
$('preset').onchange = guard(async e => { preset = e.target.value; if (preset) applyPreset(await api('presets/' + enc(preset))); });
$('presetSave').onclick = guard(async () => {
  const name = prompt('Название пресета', preset || 'Мой стрим')?.trim();
  if (!name) return;
  if (name !== preset && (await api('presets')).includes(name) && !confirm(`Пресет «${name}» уже есть. Перезаписать?`)) return;
  preset = (await api('presets/' + enc(name), { method: 'PUT', json: S })).name;
  await loadPresets(); toast('Пресет сохранён в presets/');
});
$('presetDelete').onclick = guard(async () => {
  if (!preset || !confirm(`Удалить пресет «${preset}»?`)) return;
  await api('presets/' + enc(preset), { method: 'DELETE' }); preset = ''; await loadPresets();
});
$('presetExport').onclick = () => {
  const a = el('a', { href: URL.createObjectURL(new Blob([JSON.stringify(S, null, 2)], { type: 'application/json' })), download: (preset || 'preset') + '.json' });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$('presetImport').onclick = () => $('presetFile').click();
$('presetFile').onchange = guard(async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  let data; try { data = JSON.parse(await f.text()); } catch { throw new Error('Это не JSON'); }
  if (!data?.layout) throw new Error('В файле нет макета');
  const name = f.name.replace(/\.json$/i, '');
  if ((await api('presets')).includes(name) && !confirm(`Пресет «${name}» уже есть. Перезаписать?`)) return;
  preset = (await api('presets/' + enc(name), { method: 'PUT', json: data })).name;  // сервер проверит схему
  await loadPresets(); applyPreset(await api('presets/' + enc(preset)));
});

// ---------- очередь, лог, галерея
const STATUS = { queued: 'в очереди', running: 'идёт', done: 'готово', error: 'ошибка', cancelled: 'отменено' };
const autoOpen = new Set();
let seen = null, polling;
async function poll() {
  clearTimeout(polling);
  try {
    jobs = await api('jobs');
    const before = seen ?? new Map(jobs.map(j => [j.id, j.status]));
    for (const j of jobs) {
      if (before.get(j.id) === j.status) continue;
      if (j.status === 'done' && j.kind === 'render') loadOutputs();
      if (j.status === 'done' && j.kind === 'import') {
        await loadSources();
        if (j.result === wanted || autoOpen.has(j.id)) { autoOpen.delete(j.id); openSource(j.result); }
      }
      if (j.status === 'error') { toast(j.error.split('\n').slice(0, 3).join('\n'), true); showLog(j.id); dock('log'); }
    }
    seen = new Map(jobs.map(j => [j.id, j.status]));
    drawJobs(); await pullLog();
  } catch { /* сервер перезапускается — попробуем ещё раз */ }
  clearTimeout(polling);
  polling = setTimeout(poll, jobs.some(j => j.status === 'running' || j.status === 'queued') ? 500 : 3000);
}
function drawJobs() {
  $('jobs').replaceChildren(...(jobs.length ? jobs.toReversed().sort((a, b) => (b.status === 'running') - (a.status === 'running')).map(j => {
    const live = j.status === 'running' || j.status === 'queued';
    const bar = el('i'); bar.style.width = j.progress * 100 + '%';
    return el('div', { className: `job ${j.status}${j.id === logJob ? ' on' : ''}`, onclick: () => { showLog(j.id); drawJobs(); pullLog(); dock('log'); } },
      el('span', { className: 't', textContent: j.title, title: j.title }),
      el('button', { textContent: live ? 'Отмена' : 'Убрать', ariaLabel: live ? 'Отменить' : 'Убрать из списка', onclick: guard(async e => { e.stopPropagation(); await api('jobs/' + j.id, { method: 'DELETE' }); poll(); }) }),
      el('span', { className: 's', textContent: j.status === 'running' ? j.stage : j.error.split('\n')[0] || STATUS[j.status] }),
      el('span', { className: 'mono dim', textContent: j.status === 'running' ? `${Math.floor(j.progress * 100)}%` : j.elapsed ? j.elapsed + ' с' : '' }),
      el('div', { className: 'p' }, bar));
  }) : [el('div', { className: 'blank', textContent: 'Задач пока нет' })]));
}
const dock = name => {
  for (const b of document.querySelectorAll('.dt')) { b.classList.toggle('on', b.dataset.dock === name); $(b.dataset.dock).hidden = b.dataset.dock !== name; }
  if (name === 'log') $('log').scrollTop = $('log').scrollHeight;
};
for (const b of document.querySelectorAll('.dt')) b.onclick = () => dock(b.dataset.dock);
$('jobsClear').onclick = guard(async () => {
  for (const j of jobs) if (!['running', 'queued'].includes(j.status)) await api('jobs/' + j.id, { method: 'DELETE' });
  poll();
});
function showLog(id) { if (id !== logJob) { logJob = id; logPos = 0; $('log').textContent = ''; } $('logName').textContent = '№ ' + id; }
let pulling = false;
async function pullLog() {
  if (!logJob || pulling || !jobs.some(j => j.id === logJob)) return;
  pulling = true;
  try {
    const id = logJob, r = await api(`jobs/${id}/log?after=${logPos}`);
    if (id !== logJob || !r.lines.length) return;
    logPos = r.pos;
    const n = $('log'), end = n.scrollHeight - n.scrollTop - n.clientHeight < 30;
    n.append(r.lines.join('\n') + '\n');
    if (end) n.scrollTop = n.scrollHeight;
  } finally { pulling = false; }
}
async function loadOutputs() {
  const list = await api('outputs');
  $('outCount').textContent = list.length || '';
  $('outputs').replaceChildren(...(list.length ? list.map(o => {
    const url = '/api/outputs/' + enc(o.name);
    return el('div', { className: 'out' },
      el('video', { src: url + '#t=0.5', preload: 'metadata', muted: true, title: `${o.name}, ${(o.size / 1e6).toFixed(1)} МБ`, onclick: () => play(o.name, url) }),
      el('div', {}, el('a', { href: url + '?dl=1', title: 'Скачать', ariaLabel: 'Скачать ' + o.name }, icon('down')),
        el('button', { title: 'Удалить ролик', ariaLabel: 'Удалить ' + o.name, onclick: guard(async () => {
          if (confirm(`Удалить «${o.name}» с диска?`)) { await api('outputs/' + enc(o.name), { method: 'DELETE' }); loadOutputs(); }
        }) }, icon('trash'))));
  }) : [el('div', { className: 'blank', textContent: 'Готовые ролики появятся здесь. Нажми «Рендер», когда макет готов.' })]));
}
const dlg = $('player');
function play(name, url) {
  video.pause();
  dlg.querySelector('video').src = url; dlg.querySelector('.mono').textContent = name; dlg.querySelector('a').href = url + '?dl=1';
  dlg.showModal(); dlg.querySelector('video').play().catch(() => {});
}
dlg.querySelector('button').onclick = () => dlg.close();
dlg.onclose = () => dlg.querySelector('video').removeAttribute('src');
dlg.onclick = e => { if (e.target === dlg) dlg.close(); };

// ---------- запуск
function tick() {
  syncLoop();
  if ($('still').hidden) drawFrame($('canvas').getContext('2d'), effective(), { video, loop, ...layers, levels: levelsNow() });
  $('now').textContent = tc(video.currentTime);
  drawTimeline();
  requestAnimationFrame(tick);
}
guard(async () => {
  info = await api('info');
  for (const f of info.fonts) document.fonts.add(new FontFace(`card-${f.name}`, `url(/fonts/${enc(f.text)})`));
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('layout')); } catch { /* испорченное сохранение */ }
  // дополняем значениями по умолчанию: формат мог измениться после обновления
  const merge = (d, s) => d && typeof d === 'object' && !Array.isArray(d) ? Object.fromEntries(Object.entries(d).map(([k, v]) => [k, merge(v, s?.[k])])) : s ?? d;
  Object.assign(S, merge(info.defaults, saved));
  if (!info.encoders.some(e => e.id === S.export.encoder)) S.export.encoder = info.encoders[0]?.id ?? 'libx264';
  $('lock').checked = true;
  $('lock').onchange = () => { if ($('lock').checked) { refit('cam'); refit('bottom'); changed(); } };
  initCrop('cropCam', 'cam'); initCrop('cropBottom', 'bottom');
  await loadBanners(); await loadSources(); await loadPresets(); await loadOutputs();
  new ResizeObserver(fitStage).observe($('stage')); new ResizeObserver(fitStage).observe($('viewer')); fitStage();
  changed(); poll(); requestAnimationFrame(tick);
})();
