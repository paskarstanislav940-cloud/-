import { W, H, bandCount, drawFrame } from './preview.js';
import { el, fill, get, icon, renderPanel, STEPS } from './panel.js';

const $ = id => document.getElementById(id);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const enc = encodeURIComponent;
const video = $('video'), loop = $('loop');

const S = { layout: null, export: null };       // макет — то, что уходит в пресет
let info, banners = [], sources = [], meta = null, step = 'cam', many = false;
let tIn = 0, tOut = 0, view = [0, 1], segments = [], selected = -1;
let layers = { base: null, mid: null }, levels = null, found = [], foundAt = 0, jobs = [], logJob = null, logPos = 0, preset = '';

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
  if (/^layout\.(top|mid|pad_top)$/.test(path)) fixHeights(path === 'layout.top');
  if (path === 'layout.middle.image') fitBanner();
  loadLoop(); store(); refreshLayers(); refreshLevels(); placeSplits(); placeCrops();
}
function fixHeights(byHand) {
  const l = S.layout;
  l.top = clamp(Math.round(l.top / 2) * 2, 200, H);
  l.mid = clamp(Math.round(l.mid / 2) * 2, 0, H - l.top);
  l.pad_top = clamp(Math.round(l.pad_top / 2) * 2, 0, l.top - 64);
  if (byHand) S.whole = false;  // высоту задали вручную, вебка подстраивается под блок
  if (S.whole) wholeCam(); else refit('cam');
  refit('bottom');
  syncPanel(); drawCamSize();
}
function syncPanel() {  // обновить числа без пересборки, чтобы не терять фокус
  for (const n of document.querySelectorAll('.work [data-path]')) {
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
  cropUI, placeUI, rebuild: panel,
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

// ---------- шаги
const TITLES = {
  cam: ['Где вебка стримера?', 'Обведи её мышкой, края прилипнут сами. Точки по краям можно подвинуть.'],
  mid: ['Что поставить на баннер?', 'Он лежит между вебкой и низом. Тяни прямо на ролике, чтобы сдвинуть.'],
  bottom: ['Что будет снизу?', ''],
  cut: ['Какой момент режем?', 'Тяни края выделения. Играет то, что видно слева.'],
  done: ['Твои ролики', ''],
};
const STEP_NAMES = { cam: 'Вебка', mid: 'Баннер', bottom: 'Низ', cut: 'Момент', done: 'Готово' };
const ORDER = Object.keys(STEP_NAMES);
// маленькая схема ролика: сразу видно, что получится
function thumb(mid, bottom) {
  const M = {
    none: '', image: '<rect y="43" width="54" height="13" fill="#ffd21f"/><path d="M6 53l6-6 5 5 3-3 4 4z" fill="#17130a"/><path d="M29 47h18M29 51h12" stroke="#17130a" stroke-width="2"/>',
    chat: '<rect x="3" y="39" width="48" height="13" fill="#17191f"/><path d="M6 43.5h13" stroke="#57d495" stroke-width="2.5"/><path d="M21 43.5h26M6 48h22" stroke="#fff" stroke-width="2"/>',
    title: '<g stroke="#000" stroke-width="7" stroke-linecap="round"><path d="M12 41h30M9 49h36"/></g><g stroke-width="4" stroke-linecap="round"><path d="M12 41h30" stroke="#c87bff"/><path d="M9 49h36" stroke="#fff"/></g>',
    card: '<rect y="40" width="54" height="20" fill="#000"/><rect x="4" y="42" width="46" height="16" rx="4" fill="#2b3040"/><path d="M9 47h12" stroke="#ffd21f" stroke-width="2.5"/><path d="M9 52.5h30" stroke="#fff" stroke-width="2"/>',
  };
  const ray = (r0, f) => Array.from({ length: 20 }, (_, i) => { const a = i / 20 * 6.283, r = r0 + 2.5 + f(i); return `M${27 + Math.sin(a) * r0} ${70 - Math.cos(a) * r0}L${27 + Math.sin(a) * r} ${70 - Math.cos(a) * r}`; }).join('');
  const B = {
    circle: `<path d="${ray(10, i => i % 3 * 2.3)}" stroke="#ffd21f" stroke-width="1.7"/>`,
    bars: `<path d="${[5, 9, 15, 11, 18, 8, 13, 6, 10].map((h, i) => `M${7 + i * 5} ${70 - h / 2}v${h}`).join('')}" stroke="#ffd21f" stroke-width="2.5"/>`,
    wave: '<path d="M4 70c3 0 3-7 6-7s4 15 8 15 4-19 8-19 4 18 8 18 4-12 7-12 4 5 9 5" fill="none" stroke="#ffd21f" stroke-width="2.5"/>',
    video: '<rect y="46" width="54" height="50" fill="#4d7cff"/><path d="M0 96l17-21 11 11 9-9 17 19z" fill="#2c51bd"/><path d="M27 63v10M22 68h10" stroke="#fff" stroke-width="1.5"/>',
    loop: '<circle cx="27" cy="70" r="16" fill="none" stroke="#4dd0ee" stroke-width="3.5" stroke-dasharray="86 15"/><circle cx="31" cy="66" r="3.6" fill="#ff7b5a"/>',
    image: '<rect y="46" width="54" height="50" fill="#56c7a0"/><circle cx="40" cy="59" r="5" fill="#fff"/><path d="M0 96l20-24 14 14 8-7 12 17z" fill="#2c7d62"/>',
    empty: '',
  };
  const t = document.createElement('template');
  t.innerHTML = `<svg viewBox="0 0 54 96" aria-hidden="true"><rect width="54" height="96" fill="#05070c"/><rect width="54" height="46" fill="#7f8db0"/><circle cx="27" cy="19" r="8" fill="#e9edf7"/><path d="M11 46c0-11 7-16 16-16s16 5 16 16z" fill="#e9edf7"/>${B[bottom]}${M[mid]}</svg>`;
  return t.content.firstChild;
}
const midKind = () => { const m = S.layout.middle; return !m.enabled ? 'none' : m.mode === 'image' ? 'image' : m.question.style; };
const lowKind = () => S.layout.bottom.mode === 'viz' ? S.layout.bottom.viz.shape : S.layout.bottom.mode;
function setMid(kind) {
  const m = S.layout.middle;
  m.enabled = kind !== 'none';
  if (kind === 'none') { S.layout.mid = 0; fixHeights(); }
  else if (kind === 'image') { m.mode = 'image'; m.image ??= banners[0] ?? null; m.scale = 1; m.offset_y = 0; if (m.image) fitBanner(true); else { S.layout.mid = 300; fixHeights(); } }
  else {
    m.mode = 'question';
    const q = m.question, was = q.style;
    q.style = kind; m.scale = 1;
    if (was !== kind || q.text === '') Object.assign(q, {
      chat: { width: 1040, padding: 22, radius: 0, size: 50, font: 'Golos', align: 'left', nick_color: '#3fd16b' },
      card: { width: 960, padding: 44, radius: 28, size: 52, font: 'Golos', align: 'left', nick_color: '#ffd21f' },
      title: { width: 1040, size: 82, font: 'Rubik', align: 'center', nick_color: '#c04bff' },
    }[kind]);
    place(kind === 'card' ? 'strip' : 'over');
  }
  panel(); changed();
}
function place(how) {
  const m = S.layout.middle;
  if (how === 'over') { S.layout.mid = 0; m.offset_y = m.mode === 'image' ? 0 : m.question.style === 'title' ? -68 : -90; }
  else { m.offset_y = 0; S.layout.mid = 300; if (m.mode === 'image') return fitBanner(true); }
  fixHeights();
}
async function fitBanner(force) {  // полоса ровно под картинку, без чёрных полей
  const m = S.layout.middle, name = m.image;
  if (!name || !force && !S.layout.mid) return;
  const img = new Image();
  img.src = '/api/banners/' + enc(name);
  try { await img.decode(); } catch { return; }
  if (m.image !== name || m.mode !== 'image') return;
  S.layout.mid = clamp(W * img.naturalHeight / img.naturalWidth, 60, 700);
  fixHeights(); changed();
}
function placeUI() {
  const over = S.layout.mid === 0, box = el('div', { className: 'choice', role: 'group', ariaLabel: 'Где лежит' });
  for (const [v, t] of [['strip', 'Отдельной полосой'], ['over', 'Поверх вебки']])
    box.append(el('button', { textContent: t, className: (v === 'over') === over ? 'on' : '', onclick: () => { place(v); panel(); changed(); } }));
  return el('div', { className: 'row' }, el('label', { textContent: 'Где лежит' }), box);
}
function setLow(kind) {
  const b = S.layout.bottom;
  if (['circle', 'bars', 'wave'].includes(kind)) {
    b.mode = 'viz';
    if (b.viz.shape !== kind) Object.assign(b.viz, { shape: kind, bars: { circle: 96, bars: 48, wave: 40 }[kind] });
  } else b.mode = kind;
  if (kind === 'video') refit('bottom');
  panel(); changed();
}
function drawTiles() {
  const make = (list, cur, pick, art) => list.map(([v, t]) => el('button', { className: v === cur ? 'on' : '', ariaPressed: v === cur, onclick: () => pick(v) }, art(v), t));
  const low = lowKind(), mid = midKind();
  $('tiles').replaceChildren(...{
    mid: () => make([['image', 'Своя картинка'], ['chat', 'Вопрос из чата'], ['title', 'Заголовок'], ['card', 'Плашка с ником'], ['none', 'Без баннера']], mid, setMid, v => thumb(v, 'empty')),
    bottom: () => make([['video', 'Игра со стрима'], ['circle', 'Круг под звук'], ['bars', 'Столбики'], ['wave', 'Волна'], ['loop', 'Свой ролик'], ['image', 'Картинка']], low, setLow, v => thumb('none', v)),
    cut: () => [el('div', { className: 'choice' }, ...make([[false, 'Один ролик'], [true, 'Сразу несколько']], many, v => { many = v; if (!v) { segments = []; pick(-1); } panel(); }, () => ''))],
  }[step]?.() ?? []);
  $('tiles').hidden = !$('tiles').children.length;
}
function panel() {
  if (!meta) return;
  const show = (id, on) => { $(id).hidden = !on; };
  $('steps').replaceChildren(...ORDER.map((k, i) => el('button', { className: k === step ? 'on' : '', ariaCurrent: k === step ? 'step' : null, title: STEP_NAMES[k], onclick: () => go(k) },
    el('span', { textContent: i + 1 }), STEP_NAMES[k])));
  $('title').textContent = TITLES[step][0];
  $('lead').textContent = TITLES[step][1]; show('lead', TITLES[step][1]);
  const game = step === 'bottom' && S.layout.bottom.mode === 'video';
  show('viewer', step === 'cam' || game); show('camTools', step === 'cam'); show('cutTools', step === 'cut'); show('doneTools', step === 'done');
  if (step === 'cut') show('many', many);
  if (step === 'cam') drawCamSize();
  drawTiles();
  const spec = STEPS[step] ?? { basic: [], more: [] };
  renderPanel($('basic'), spec.basic, ctx); renderPanel($('moreBody'), spec.more, ctx);
  show('more', $('moreBody').children.length); show('basic', $('basic').children.length);
  $('back').textContent = step === 'cam' ? 'Другое видео' : 'Назад';
  show('next', true); renderLabel();
  fitStage(); placeCrops();
}
function renderLabel() {
  const n = many && segments.length || 1, last = n % 10, tens = n % 100;
  const word = last === 1 && tens !== 11 ? 'ролик' : last > 1 && last < 5 && (tens < 10 || tens > 20) ? 'ролика' : 'роликов';
  $('next').textContent = step === 'cut' ? (n === 1 ? 'Сделать ролик' : `Сделать ${n} ${word}`) : step === 'done' ? 'Нарезать ещё' : 'Дальше';
}
function go(k) { step = k; $('more').open = false; $('scroll').scrollTop = 0; $('still').hidden = true; panel(); }
$('next').onclick = guard(async () => {
  if (step === 'cut') return startRender();
  go(step === 'done' ? 'cut' : ORDER[ORDER.indexOf(step) + 1]);
});
$('back').onclick = () => step === 'cam' ? home() : go(ORDER[ORDER.indexOf(step) - 1]);
$('home').onclick = () => home();
function home() {
  video.pause(); wanted = '';
  $('editor').hidden = $('steps').hidden = true; $('start').hidden = false;
  meta = null; loadSources();
}

// ---------- кроп
const cropObj = which => which === 'cam' ? S.layout.cam : S.layout.bottom.crop;
const blockAspect = which => W / Math.max(2, which === 'cam' ? S.layout.top - S.layout.pad_top : H - S.layout.top - S.layout.mid);
function refit(which) {  // рамка в пропорциях блока; для вебки — внутри найденных границ
  if (!meta) return;
  const c = cropObj(which), box = which === 'cam' && S.exact ? S.exact : { x: 0, y: 0, w: 1, h: 1 };
  const asp = blockAspect(which) * meta.height / meta.width;  // в долях кадра
  const cx = c.x + c.w / 2, cy = c.y + c.h / 2;
  const w = which === 'cam' ? Math.min(box.w, box.h * asp) : Math.min(c.w, 1, asp), h = w / asp;
  Object.assign(c, { w, h, x: clamp(cx - w / 2, box.x, box.x + box.w - w), y: clamp(cy - h / 2, box.y, box.y + box.h - h) });
}
function wholeCam() {  // блок принимает форму вебки, ничего не обрезается
  if (!meta || !S.exact) return;
  const l = S.layout, h = W * (S.exact.h * meta.height) / (S.exact.w * meta.width);
  Object.assign(l.cam, S.exact, { fit: 'cover' });
  l.top = clamp(Math.round((l.pad_top + h) / 2) * 2, 200, 1500);
  l.mid = Math.min(l.mid, H - l.top);
}
function setExact(r, whole = S.whole) {
  S.exact = { x: r.x, y: r.y, w: r.w, h: r.h }; S.whole = whole;
  Object.assign(S.layout.cam, S.exact, { zoom: 1 });
  if (!whole) refit('cam'); else wholeCam();
  refit('bottom'); drawCamSize(); syncPanel(); changed();
}
function drawCamSize() {
  $('camSize').replaceChildren(...[[true, 'Вебка целиком'], [false, 'Крупно']].map(([v, t]) => el('button', {
    textContent: t, className: S.whole === v ? 'on' : '', ariaPressed: S.whole === v,
    onclick: () => { S.whole = v; if (!v) { S.layout.top = S.layout.pad_top + 960; S.layout.mid = Math.min(S.layout.mid, 500); refit('cam'); } else wholeCam(); refit('bottom'); drawCamSize(); syncPanel(); changed(); },
  })));
}
const span = () => ({ source: meta.name, start: tIn, end: Math.max(tOut, tIn + 1) });
async function findCam(auto) {
  const name = meta.name;
  $('finding').hidden = false; $('find').disabled = true;
  try {
    const list = await api('webcam', { json: span() });
    if (meta?.name !== name || auto && touched) return;
    found = list; foundAt = 0; $('findNext').hidden = list.length < 2;
    if (list.length) { setExact(list[0], true); toast('Нашёл вебку. Если мимо, просто обведи её мышкой'); }
    else {
      if (auto && S.exact && S.exact.w < .98) {  // рамка с прошлого стрима годится, только если под ней и тут есть границы
        const [r] = await api('webcam', { json: { ...span(), rect: S.exact } });
        if (meta?.name !== name || touched) return;
        if (r.snapped >= 3) return setExact(r, true);
      }
      setExact({ x: 0, y: 0, w: 1, h: 1 }, false);
      if (S.layout.top < 900) { S.layout.top = 960 + S.layout.pad_top; fixHeights(); changed(); }
      toast('Отдельной вебки не видно. Если она есть, обведи её мышкой');
    }
  } finally { $('finding').hidden = true; $('find').disabled = false; }
}
let touched = false;
$('find').onclick = guard(() => findCam(false));
$('findNext').onclick = () => { foundAt = (foundAt + 1) % found.length; setExact(found[foundAt], true); };
let snapSeq = 0;
async function snapCam() {  // мышкой обвели примерно — сервер подтянет к настоящим границам
  const c = S.layout.cam, seq = ++snapSeq, name = meta.name;
  const [r] = await api('webcam', { json: { ...span(), rect: { x: c.x, y: c.y, w: c.w, h: c.h } } });
  if (seq !== snapSeq || meta?.name !== name) return;
  setExact(r, true);
  if (r.snapped === 4) toast('Прилипло ровно по краям вебки');
  else if (r.snapped) toast('Часть краёв не нашёл, проверь точки');
}
const snapSoon = guard(snapCam);
function placeCrops() {
  for (const [id, which] of [['cropCam', 'cam'], ['cropBottom', 'bottom']]) {
    const c = cropObj(which), n = $(id);
    n.hidden = which !== (step === 'cam' ? 'cam' : 'bottom');
    Object.assign(n.style, { left: c.x * 100 + '%', top: c.y * 100 + '%', width: c.w * 100 + '%', height: c.h * 100 + '%' });
    n.classList.toggle('top', c.y < .09);
    if (meta) n.dataset.size = `${Math.round(c.w * meta.width)}×${Math.round(c.h * meta.height)}`;
  }
  for (const n of document.querySelectorAll('.work [data-crop]')) if (n !== document.activeElement) n.value = cropPx(n);
}
// лупа у пальца: край видно до пикселя
function loupe(x, y) {
  const n = $('loupe'), g = n.getContext('2d'), k = 10, half = 7.5, r = $('vwrap');
  n.hidden = false;
  g.imageSmoothingEnabled = false; g.fillStyle = '#0b0f18'; g.fillRect(0, 0, 150, 150);
  g.drawImage(video, x * video.videoWidth - half, y * video.videoHeight - half, half * 2, half * 2, 0, 0, 150, 150);
  g.fillStyle = '#ffd21f'; g.fillRect(74, 0, 2, 150); g.fillRect(0, 74, 150, 2);
  const px = x * r.clientWidth, py = y * r.clientHeight;
  n.style.left = clamp(px + (px > r.clientWidth / 2 ? -180 : 30), 4, Math.max(4, r.clientWidth - 154)) + 'px';
  n.style.top = clamp(py - 75, 4, Math.max(4, r.clientHeight - 154)) + 'px';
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
        if (which === 'bottom' && meta) {
          const asp = blockAspect(which) * meta.height / meta.width;
          let w = k === 'w' ? c.w : c.h * asp;
          w = Math.min(w, 1 - c.x, (1 - c.y) * asp);
          c.w = w; c.h = w / asp;
        }
      }
      if (which === 'cam') { touched = true; setExact(c, true); }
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
      touched = true;
      c.x = clamp(r0.x + dx / r.width, 0, 1 - c.w); c.y = clamp(r0.y + dy / r.height, 0, 1 - c.h);
      if (which === 'cam' && S.whole) S.exact = { x: c.x, y: c.y, w: c.w, h: c.h };
      changed();
    };
  });
  for (const hy of [-1, 0, 1]) for (const hx of [-1, 0, 1]) {
    if (!hx && !hy) continue;
    const h = el('i');
    Object.assign(h.style, { left: (hx + 1) * 50 + '%', top: (hy + 1) * 50 + '%', cursor: !hx ? 'ns-resize' : !hy ? 'ew-resize' : hx === hy ? 'nwse-resize' : 'nesw-resize' });
    node.append(h);
    drag(h, e => {
      const c = cropObj(which), r0 = { ...c }, r = $('vwrap').getBoundingClientRect(), MIN = .03;
      const sx = clamp((e.clientX - r.left) / r.width, 0, 1), sy = clamp((e.clientY - r.top) / r.height, 0, 1);
      let redraw = false;
      h.addEventListener('pointerup', () => { if (redraw) snapSoon(); }, { once: true });
      return (px, py) => {
        // угол протащили почти через всю рамку — значит, человек обводит вебку заново
        redraw = which === 'cam' && hx && hy && -px * hx > r0.w * .6 * r.width && -py * hy > r0.h * .6 * r.height;
        if (redraw) {
          touched = true; S.whole = true; snapSeq++;
          const x1 = clamp(sx + px / r.width, 0, 1), y1 = clamp(sy + py / r.height, 0, 1);
          Object.assign(c, { x: Math.min(sx, x1), y: Math.min(sy, y1), w: Math.abs(x1 - sx), h: Math.abs(y1 - sy), zoom: 1 });
          loupe(x1, y1); return placeCrops();
        }
        const dx = px / r.width * hx, dy = py / r.height * hy;
        touched = true;
        if (which === 'bottom' || !S.whole) {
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
        if (which === 'cam' && S.whole) { S.exact = { x: c.x, y: c.y, w: c.w, h: c.h }; wholeCam(); refit('bottom'); }
        loupe(c.x + c.w * (hx + 1) / 2, c.y + c.h * (hy + 1) / 2);
        changed();
      };
    });
  }
}

drag($('vwrap'), e => {  // обвести новую рамку прямо по видео
  if (!meta || step !== 'cam') return;
  const r = $('vwrap').getBoundingClientRect(), x0 = clamp((e.clientX - r.left) / r.width, 0, 1), y0 = clamp((e.clientY - r.top) / r.height, 0, 1);
  const c = S.layout.cam, old = { ...S.exact ?? c };
  let moved = false;
  $('vwrap').addEventListener('pointerup', () => {
    $('loupe').hidden = true;
    if (!moved) return;
    if (c.w < .04 || c.h < .04) return setExact(old);
    snapSoon();
  }, { once: true });
  return (dx, dy) => {
    if (Math.hypot(dx, dy) < 6) return;
    moved = touched = true; S.whole = true; snapSeq++;
    const x1 = clamp(x0 + dx / r.width, 0, 1), y1 = clamp(y0 + dy / r.height, 0, 1);
    Object.assign(c, { x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.max(.005, Math.abs(x1 - x0)), h: Math.max(.005, Math.abs(y1 - y0)), zoom: 1 });
    loupe(x1, y1); placeCrops();
  };
});
addEventListener('pointerup', () => { $('loupe').hidden = true; });

// ---------- макет 9:16: размеры, границы, перетаскивание
function fitStage() {
  const s = $('stage'), h = Math.min(s.clientHeight - 14, (s.clientWidth - 14) * 16 / 9);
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
    S.whole = false; changed('layout.top');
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
  g.fillStyle = '#3a3520'; g.fillRect(xOf(tIn), 16, xOf(tOut) - xOf(tIn), h - 16);
  const env = meta.env, st = meta.env_step;
  const mid = (h + 18) / 2;
  for (let x = 0; x < w; x += 3) {
    const a = Math.floor(tOf(x) / st), b = Math.max(a + 1, Math.floor(tOf(x + 3) / st));
    let m = -80;
    for (let i = a; i < b && i < env.length; i++) if (env[i] > m) m = env[i];
    const hh = Math.max(0, (m + 55) / 55) * (h - 26), t = tOf(x);
    g.fillStyle = t >= tIn && t <= tOut ? '#ffd21f' : '#46557a';
    g.fillRect(x, mid - hh / 2 - 1, 2, hh + 2);
  }
  const span = view[1] - view[0];
  const step = [.1, .5, 1, 5, 10, 30, 60, 300, 600, 1800, 3600].find(s => s / span * w > 74) ?? 7200;
  g.font = '10px Mono'; g.textBaseline = 'middle';
  for (let t = Math.ceil(view[0] / step) * step; t < view[1]; t += step) {
    g.fillStyle = '#32405f'; g.fillRect(xOf(t), 3, 1, 10);
    g.fillStyle = '#9aa6bf'; g.fillText(tc(t).slice(0, step < 1 ? -1 : -3), xOf(t) + 4, 7);
  }
  segments.forEach((s, i) => {
    const x = xOf(s.start), ww = xOf(s.end) - x;
    g.fillStyle = i === selected ? '#ffd21f' : '#6f97ff'; g.fillRect(x + 1, 15, Math.max(2, ww - 2), 3);
  });
  g.fillStyle = '#ffd21f';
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
  $('tIn').value = tc(tIn); $('tOut').value = tc(tOut); $('len').textContent = (tOut - tIn).toFixed(1) + ' сек';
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
const nudge = n => { video.pause(); seek(clamp(video.currentTime + n / (meta?.fps || 30), 0, video.duration || 0)); };
$('play').onclick = toggle; $('scrub').oninput = e => seek(+e.target.value);
const markIn = () => setRange(video.currentTime, Math.max(tOut, video.currentTime + .5));
const markOut = () => setRange(Math.min(tIn, Math.max(0, video.currentTime - .5)), video.currentTime);
$('markIn').onclick = markIn; $('markOut').onclick = markOut;
$('tIn').onchange = e => { const t = parseTc(e.target.value); t === null ? syncRange() : setRange(t, tOut); };
$('tOut').onchange = e => { const t = parseTc(e.target.value); t === null ? syncRange() : setRange(tIn, t); };
addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input:not([type=range]):not([type=checkbox]), textarea, select, dialog')) return;
  const f = { Space: toggle, KeyI: markIn, KeyO: markOut, ArrowLeft: () => nudge(e.shiftKey ? -30 : -1), ArrowRight: () => nudge(e.shiftKey ? 30 : 1) }[e.code];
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
    for (const [v, t] of [['', 'Баннер общий для всех'], ['q', 'Свой вопрос'], ...banners.map(b => ['img:' + b, 'Баннер: ' + b])])
      sel.append(el('option', { value: v, textContent: t, selected: v === s.kind }));
    const row = el('div', { className: 'seg' + (i === selected ? ' on' : '') },
      el('button', { className: 'n mono', textContent: i + 1, title: 'Показать отрезок', onclick: () => { pick(i); seek(s.start); } }),
      time('start'), time('end'), sel,
      el('button', { className: 'ic', title: 'Убрать отрезок', ariaLabel: 'Убрать отрезок', onclick: () => { segments.splice(i, 1); pick(-1); } }, icon('x')));
    if (s.kind === 'q') row.append(el('div', { className: 'q' },
      el('input', { value: s.nick, maxLength: 60, ariaLabel: 'Ник', oninput: e => { s.nick = e.target.value; if (selected !== i) pickQuiet(i); refreshLayers(); } }),
      el('input', { value: s.text, maxLength: 600, ariaLabel: 'Сообщение', oninput: e => { s.text = e.target.value; if (selected !== i) pickQuiet(i); refreshLayers(); } })));
    return row;
  }));
  if (step === 'cut') renderLabel();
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
$('cutMode').onchange = () => { $('cutCountL').hidden = $('cutMode').value === 'fixed'; };
$('cutGo').onclick = guard(async () => {
  if (!meta) return toast('Сначала откройте исходник', true);
  if (segments.some(s => s.kind) && !confirm('Список отрезков заменится, свои баннеры и вопросы в нём пропадут. Продолжить?')) return;
  // если выбран отрезок, «выделение» — это он сам; режем весь файл
  const [start, end] = selected >= 0 ? [0, meta.duration] : [tIn, tOut];
  const parts = await api('split', { json: { source: meta.name, mode: $('cutMode').value, start, end, length: +$('cutLen').value, count: +$('cutCount').value } });
  segments = parts.map(p => ({ ...p, kind: '' }));
  selected = -1; drawSegments(); refreshLayers();
  toast(`Получилось: ${segments.length}. Нажми на номер, чтобы посмотреть`);
});
async function startRender() {
  const list = many && segments.length ? segments : [{ start: tIn, end: tOut, kind: '' }];
  const added = await api('render', { json: { source: meta.name, layout: S.layout, export: S.export, segments: list.map(s => ({ start: s.start, end: s.end, override: overrideOf(s) })) } });
  showLog(added[0].id); go('done'); poll();
}

// ---------- исходники
async function loadSources() {
  const list = await api('sources');
  sources = list.map(s => s.name);
  $('recent').replaceChildren(...(list.length ? [el('h3', { textContent: 'Недавние' }), ...list.slice(0, 12).map(s => el('div', {},
    el('button', { className: 'open', onclick: () => openSource(s.name) }, el('span', { textContent: s.name }), el('span', { className: 'mono', textContent: s.duration ? tc(s.duration).slice(0, -3) : '' })),
    el('button', { className: 'ic', title: 'Удалить с диска', ariaLabel: 'Удалить ' + s.name, onclick: guard(async () => {
      if (!confirm(`Удалить «${s.name}» с диска?`)) return;
      await api('sources/' + enc(s.name), { method: 'DELETE' }); await loadSources();
    }) }, icon('trash'))))] : []));
}
let wanted = '';
const openSource = guard(async name => {
  wanted = name;
  if (!name) return;
  const ready = (await api('sources')).find(s => s.name === name)?.ready;
  if (!ready) {
    const j = await api(`sources/${enc(name)}/prepare`, { method: 'POST' });
    showLog(j.id); return poll();
  }
  const m = await api('sources/' + enc(name));
  if (wanted !== name) return;
  meta = m; segments = []; selected = -1; levels = null; levelsKey = '';
  tIn = 0; tOut = Math.min(meta.duration, 60); view = [0, meta.duration]; many = false; touched = false; found = []; $('findNext').hidden = true;
  $('start').hidden = true; $('editor').hidden = $('steps').hidden = false; step = 'cam';
  $('scrub').max = meta.duration;
  video.src = `/api/sources/${enc(name)}/media`;
  refit('bottom'); syncRange(); drawSegments(); panel(); changed();
  await findCam(true);
});
video.onerror = () => { if (meta) toast('Браузер не смог открыть видео', true); };
function pickFile(accept, cb) { const i = el('input', { type: 'file', accept }); i.onchange = () => i.files[0] && cb(i.files[0]); i.click(); }
$('srcUpload').onclick = () => $('srcFile').click();
$('srcFile').onchange = e => { if (e.target.files[0]) uploadVideo(e.target.files[0]); e.target.value = ''; };
async function sendVideo(file) {
  const btn = $('srcUpload');
  btn.disabled = true;
  try {
    return await new Promise((ok, bad) => {  // XHR: у fetch нет прогресса отправки
      const x = new XMLHttpRequest();
      x.open('PUT', '/api/sources?name=' + enc(file.name));
      x.upload.onprogress = e => { $('srcUploadT').textContent = `загружаю ${Math.floor(e.loaded / e.total * 100)}%`; };
      x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch { /* не JSON */ } x.status < 300 ? ok(d.name) : bad(new Error(d.detail || 'Ошибка загрузки')); };
      x.onerror = () => bad(new Error('Загрузка прервалась'));
      x.send(file);
    });
  } finally { btn.disabled = false; $('srcUploadT').textContent = 'выбери файл'; }
}
const uploadVideo = guard(async file => { const name = await sendVideo(file); await loadSources(); await openSource(name); });
$('dlUrl').oninput = e => { $('dlRange').hidden = !/\/videos?\//.test(e.target.value); };
$('dl').onsubmit = guard(async e => {
  e.preventDefault();
  const long = !$('dlRange').hidden, start = long ? parseTc($('dlFrom').value) : null, end = long ? parseTc($('dlTo').value) : null;
  if (start !== null && end === null) return toast('Укажите и конец куска', true);
  const j = await api('sources/download', { json: { url: $('dlUrl').value.trim(), start, end } });
  autoOpen.add(j.id); showLog(j.id); poll(); $('dlUrl').value = '';
});

// ---------- баннеры
async function loadBanners() { banners = await api('banners'); panel(); drawSegments(); }
const uploadBanner = guard(async (file, path = 'layout.middle.image') => {
  const { name } = await api('banners?name=' + enc(file.name), { method: 'PUT', body: file });
  if (path === 'layout.middle.image') { Object.assign(S.layout.middle, { enabled: true, mode: 'image', image: name }); if (S.layout.mid) await fitBanner(true); }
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
  $('styleList').replaceChildren(...list.map(n => el('div', {},
    el('button', { textContent: n, onclick: guard(async () => { applyPreset(await api('presets/' + enc(n))); preset = n; $('styles').open = false; toast(`Стиль «${n}» включён`); }) }),
    el('button', { className: 'ic', title: 'Удалить стиль', ariaLabel: 'Удалить ' + n, onclick: guard(async () => {
      if (!confirm(`Удалить стиль «${n}»?`)) return;
      await api('presets/' + enc(n), { method: 'DELETE' }); if (preset === n) preset = ''; await loadPresets();
    }) }, icon('x')))));
}
function applyPreset(p) {
  const cam = p.layout.cam, keep = cam.w > .98 && cam.h > .98 && S.exact;  // в готовых стилях кропа нет — вебку не трогаем
  S.layout = p.layout; S.export = p.export;
  if (keep) setExact(S.exact, S.whole);
  else {
    S.exact = { x: cam.x, y: cam.y, w: cam.w, h: cam.h };
    S.whole = !!meta && Math.abs(W * cam.h * meta.height / (cam.w * meta.width) - (p.layout.top - p.layout.pad_top)) < 8;
  }
  if (!info.encoders.some(e => e.id === S.export.encoder)) S.export.encoder = info.encoders[0]?.id ?? 'libx264';
  panel(); changed();
}
document.addEventListener('pointerdown', e => { if (!e.target.closest('#styles')) $('styles').open = false; });
$('presetSave').onclick = guard(async () => {
  const name = prompt('Название стиля', preset || 'Мой стрим')?.trim();
  if (!name) return;
  if (name !== preset && (await api('presets')).includes(name) && !confirm(`Стиль «${name}» уже есть. Перезаписать?`)) return;
  preset = (await api('presets/' + enc(name), { method: 'PUT', json: { layout: S.layout, export: S.export } })).name;
  await loadPresets(); toast('Стиль сохранён');
});
$('presetExport').onclick = () => {
  const a = el('a', { href: URL.createObjectURL(new Blob([JSON.stringify({ layout: S.layout, export: S.export }, null, 2)], { type: 'application/json' })), download: (preset || 'preset') + '.json' });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$('presetImport').onclick = () => $('presetFile').click();
$('presetFile').onchange = guard(async e => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  let data; try { data = JSON.parse(await f.text()); } catch { throw new Error('Это не JSON'); }
  if (!data?.layout) throw new Error('В файле нет макета');
  const name = f.name.replace(/\.json$/i, '');
  if ((await api('presets')).includes(name) && !confirm(`Стиль «${name}» уже есть. Перезаписать?`)) return;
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
      if (j.status === 'error') { toast(j.error.split('\n').slice(0, 3).join('\n'), true); showLog(j.id); if (j.kind === 'render') $('logBox').open = true; }
    }
    seen = new Map(jobs.map(j => [j.id, j.status]));
    drawJobs(); await pullLog();
  } catch { /* сервер перезапускается — попробуем ещё раз */ }
  clearTimeout(polling);
  polling = setTimeout(poll, jobs.some(j => j.status === 'running' || j.status === 'queued') ? 500 : 3000);
}
function drawJobs() {
  const imp = jobs.findLast(j => j.kind === 'import' && ['running', 'queued'].includes(j.status));
  $('busy').hidden = !imp;
  if (imp) { $('busyT').textContent = `${imp.stage.startsWith('загрузка') ? 'Скачиваю' : 'Готовлю видео'}: ${Math.floor(imp.progress * 100)}%`; $('busy').querySelector('i').style.width = imp.progress * 100 + '%'; }
  const list = jobs.filter(j => j.kind === 'render' && j.status !== 'done' && j.status !== 'cancelled');
  $('jobs').replaceChildren(...list.map(j => {
    const live = j.status !== 'error', bar = el('i'); bar.style.width = j.progress * 100 + '%';
    return el('div', { className: 'job ' + j.status },
      el('span', { textContent: j.title.split(' · ').pop() }),
      el('button', { textContent: live ? 'Отмена' : 'Убрать', onclick: guard(async () => { await api('jobs/' + j.id, { method: 'DELETE' }); poll(); }) }),
      el('span', { className: 's', textContent: j.status === 'error' ? j.error : j.status === 'queued' ? 'Ждёт очереди' : `Делаю: ${Math.floor(j.progress * 100)}%` }),
      ...(live ? [el('div', { className: 'p' }, bar)] : []));
  }));
}
function showLog(id) { if (id !== logJob) { logJob = id; logPos = 0; $('log').textContent = ''; } }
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
  $('outputs').replaceChildren(...(list.length ? list.map(o => {
    const url = '/api/outputs/' + enc(o.name);
    return el('div', { className: 'out' },
      el('video', { src: url + '#t=0.5', preload: 'metadata', muted: true, title: `${o.name}, ${(o.size / 1e6).toFixed(1)} МБ`, onclick: () => play(o.name, url) }),
      el('div', {}, el('a', { className: 'btn primary', href: url + '?dl=1', textContent: 'Скачать' }),
        el('button', { title: 'Удалить ролик', ariaLabel: 'Удалить ' + o.name, onclick: guard(async () => {
          if (confirm(`Удалить «${o.name}» с диска?`)) { await api('outputs/' + enc(o.name), { method: 'DELETE' }); loadOutputs(); }
        }) }, icon('trash'))));
  }) : [el('div', { className: 'blank', textContent: 'Здесь появятся готовые ролики.' })]));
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
  if (meta && $('still').hidden) drawFrame($('canvas').getContext('2d'), effective(), { video, loop, ...layers, levels: levelsNow() });
  if (meta) {
    $('now').textContent = tc(video.currentTime).slice(0, -3);
    if (document.activeElement !== $('scrub') || !video.paused) $('scrub').value = video.currentTime;
    fill($('scrub'));
    if (step === 'cut') drawTimeline();
  }
  requestAnimationFrame(tick);
}
guard(async () => {
  info = await api('info');
  for (const f of info.fonts) document.fonts.add(new FontFace(`card-${f.name}`, `url(/fonts/${enc(f.text)})`));
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('layout')); } catch { /* испорченное сохранение */ }
  // дополняем значениями по умолчанию: формат мог измениться после обновления
  const merge = (d, s) => d && typeof d === 'object' && !Array.isArray(d) ? Object.fromEntries(Object.entries(d).map(([k, v]) => [k, merge(v, s?.[k])])) : s ?? d;
  Object.assign(S, merge(info.defaults, saved), { exact: saved?.exact ?? null, whole: saved?.whole ?? true });
  if (!saved) Object.assign(S.layout, { mid: 0, middle: { ...S.layout.middle, enabled: false } });  // без баннера, пока его не выбрали
  if (!info.encoders.some(e => e.id === S.export.encoder)) S.export.encoder = info.encoders[0]?.id ?? 'libx264';
  initCrop('cropCam', 'cam'); initCrop('cropBottom', 'bottom');
  await loadBanners(); await loadSources(); await loadPresets(); await loadOutputs();
  for (const id of ['stage', 'viewer', 'timeline']) new ResizeObserver(fitStage).observe($(id));
  changed(); poll(); requestAnimationFrame(tick);
})();
