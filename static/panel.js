// Панель параметров описана таблицей: [тип, подпись, путь, ...настройки]
export const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids);
  return n;
};
export const icon = name => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS(s.namespaceURI, 'use');
  s.setAttribute('class', 'i'); u.setAttribute('href', '#i-' + name); s.append(u);
  return s;
};
export const fill = r => r.style.setProperty('--p', (r.value - r.min) / (r.max - r.min) * 100 + '%');
// варианты с картинкой показываются плитками
const TILES = { 'layout.bottom.mode': { viz: 'circle', video: 'game', loop: 'loop', image: 'image' },
  'layout.bottom.viz.shape': { circle: 'circle', bars: 'bars', wave: 'wave' },
  'layout.middle.mode': { image: 'image', question: 'chat' },
  'layout.middle.question.style': { card: 'card', chat: 'chat', title: 'title' } };
export const get = (o, path) => path.split('.').reduce((a, k) => a?.[k], o);
export const set = (o, path, v) => {
  const ks = path.split('.'), last = ks.pop();
  ks.reduce((a, k) => a[k], o)[last] = v;
};

const viz = s => s.layout.bottom.mode === 'viz';
const shape = (...a) => s => viz(s) && a.includes(s.layout.bottom.viz.shape);
const question = s => s.layout.middle.enabled && s.layout.middle.mode === 'question';
const styled = (...a) => s => question(s) && a.includes(s.layout.middle.question.style);
const image = s => s.layout.middle.enabled && s.layout.middle.mode === 'image';
const on = s => s.layout.middle.enabled;
const V = 'layout.bottom.viz.', Q = 'layout.middle.question.', M = 'layout.middle.', B = 'layout.bottom.';
const FIT = [['cover', 'Заполнить'], ['contain', 'Вписать']];

export const TABS = {
  'Кадр': [
    ['head', 'Высота блоков'],
    ['range', 'Верх, px', 'layout.top', 200, 1920, 2],
    ['range', 'Отступ сверху', 'layout.pad_top', 0, 600, 2],
    ['range', 'Середина, px', 'layout.mid', 0, 1000, 2],
    ['note', 'Границы блоков можно тянуть прямо на макете. Середина 0 — баннер ляжет поверх стыка верха и низа.'],
    ['head', 'Верхний блок: кроп'],
    ['crop', 'layout.cam'],
    ['range', 'Масштаб', 'layout.cam.zoom', 1, 4, .01],
    ['choice', 'Вписывание', 'layout.cam.fit', FIT],
  ],
  'Середина': [
    ['check', 'Показывать', M + 'enabled'],
    ['choice', 'Режим', M + 'mode', [['image', 'Баннер'], ['question', 'Вопрос из чата']], on],
    ['banners', M + 'image', image],
    ['choice', 'Вписывание', M + 'image_fit', FIT, image],
    ['range', 'Размер', M + 'scale', .2, 2, .01, on],
    ['range', 'Сдвиг по Y', M + 'offset_y', -900, 900, 2, on],
    ['color', 'Подложка', M + 'bg', on],
    ['head', 'Текст', question],
    ['choice', 'Стиль', Q + 'style', [['card', 'Плашка'], ['chat', 'Чат'], ['title', 'Заголовок']], question],
    ['text', 'Надпись', Q + 'caption', 80, styled('card')],
    ['text', 'Ник, строка 1', Q + 'nick', 60, question],
    ['area', 'Сообщение', Q + 'text', 600, question],
    ['head', 'Шрифт', question],
    ['fonts', Q + 'font', question],
    ['range', 'Кегль', Q + 'size', 20, 140, 1, question],
    ['check', 'Автокегль', Q + 'auto_fit', question],
    ['choice', 'Выключка', Q + 'align', [['left', 'Влево'], ['center', 'По центру']], styled('card', 'title')],
    ['head', 'Цвета и плашка', question],
    ['color', 'Ник', Q + 'nick_color', question],
    ['color', 'Текст', Q + 'text_color', question],
    ['color', 'Фон', Q + 'card_color', styled('card', 'chat')],
    ['range', 'Непрозрачность', Q + 'card_opacity', 0, 1, .01, styled('card', 'chat')],
    ['range', 'Ширина', Q + 'width', 300, 1080, 2, question],
    ['range', 'Отступы', Q + 'padding', 0, 140, 1, styled('card', 'chat')],
    ['range', 'Скругление', Q + 'radius', 0, 120, 1, styled('card', 'chat')],
  ],
  'Низ': [
    ['choice', 'Содержимое', B + 'mode', [['viz', 'Эквалайзер'], ['video', 'Игра'], ['loop', 'Ролик'], ['image', 'Фото']]],
    ['head', 'Зацикленный ролик под низ', s => s.layout.bottom.mode === 'loop'],
    ['loop', B + 'loop', s => s.layout.bottom.mode === 'loop'],
    ['note', 'Любое видео из uploads/: шарик в кольце, паркур, слайм. Крутится по кругу, звук отключён.', s => s.layout.bottom.mode === 'loop'],
    ['head', 'Второй кроп: игра или экран', s => s.layout.bottom.mode === 'video'],
    ['crop', 'layout.bottom.crop', s => s.layout.bottom.mode === 'video'],
    ['range', 'Масштаб', B + 'crop.zoom', 1, 4, .01, s => s.layout.bottom.mode === 'video'],
    ['choice', 'Вписывание', B + 'crop.fit', FIT, s => s.layout.bottom.mode === 'video'],
    ['head', 'Форма', viz],
    ['choice', 'Вид', V + 'shape', [['circle', 'Круг'], ['bars', 'Столбики'], ['wave', 'Волна']], viz],
    ['range', 'Полос', V + 'bars', 12, 200, 2, viz],
    ['range', 'Толщина', V + 'thickness', .05, 1, .01, viz],
    ['check', 'Зеркально', V + 'mirror', shape('bars')],
    ['head', 'Реакция на звук', viz],
    ['range', 'Чувствит.', V + 'sensitivity', .2, 3, .01, viz],
    ['range', 'Плавность', V + 'smoothing', 0, 1, .01, viz],
    ['head', 'Положение', viz],
    ['range', 'Размер', V + 'size', .1, 1, .01, viz],
    ['range', 'Высота', V + 'height', .05, 1, .01, shape('bars', 'wave')],
    ['range', 'Внутр. радиус', V + 'inner', .1, .85, .01, shape('circle')],
    ['range', 'По X', V + 'cx', 0, 1, .005, viz],
    ['range', 'По Y', V + 'cy', 0, 1, .005, viz],
    ['head', 'Цвет', viz],
    ['color', 'От', V + 'color1', viz],
    ['color', 'До', V + 'color2', viz],
    ['head', 'Фон блока'],
    ['choice', 'Фон', B + 'bg', [['solid', 'Цвет'], ['gradient', 'Градиент'], ['image', 'Фото']], s => s.layout.bottom.mode !== 'image'],
    ['color', 'Цвет 1', B + 'bg1', s => s.layout.bottom.bg !== 'image'],
    ['color', 'Цвет 2', B + 'bg2', s => s.layout.bottom.bg === 'gradient'],
    ['banners', B + 'image', s => s.layout.bottom.bg === 'image' || s.layout.bottom.mode === 'image'],
  ],
  'Экспорт': [
    ['head', 'Видео'],
    ['choice', 'Кадров/с', 'export.fps', [[30, '30'], [60, '60']]],
    ['encoders', 'Кодек', 'export.encoder'],
    ['select', 'Пресет x264', 'export.speed', ['veryfast', 'fast', 'medium', 'slow'], s => s.export.encoder === 'libx264'],
    ['range', 'CRF / CQ', 'export.quality', 10, 35, 1],
    ['note', 'Меньше число — выше качество и больше файл. 18–21 хватает для TikTok и Shorts.'],
    ['head', 'Звук'],
    ['check', 'Нормализовать', 'export.loudnorm'],
    ['range', 'Громкость, LUFS', 'export.lufs', -30, -8, .5, s => s.export.loudnorm],
  ],
};

/** ctx: { state, change(path), info, banners, cropUI(path), uploadBanner(), deleteBanner(name) } */
export function renderPanel(root, tab, ctx) {
  const { state } = ctx;
  const scroll = root.dataset.tab === tab ? root.scrollTop : 0;
  root.dataset.tab = tab;
  const put = (path, v, rebuild) => { set(state, path, v); ctx.change(path); if (rebuild) renderPanel(root, tab, ctx); };
  const row = (label, node, wide) => {
    const id = node.id || (node.id = 'f' + Math.random().toString(36).slice(2));
    return el('div', { className: 'row' + (wide ? ' wide' : '') }, ...(label ? [el('label', { textContent: label, htmlFor: id })] : []), node);
  };
  const out = [];
  for (const spec of TABS[tab]) {
    const cond = spec.at(-1);
    const args = typeof cond === 'function' ? spec.slice(0, -1) : spec;
    if (typeof cond === 'function' && !cond(state)) continue;
    const [type, label, path, a, b, step] = args;
    const val = path && !['banners', 'loop', 'crop', 'fonts'].includes(type) ? get(state, path) : null;
    if (type === 'head') out.push(el('h3', { textContent: label }));
    else if (type === 'note') out.push(el('div', { className: 'note', textContent: label }));
    else if (type === 'range') {
      const p = { min: a, max: b, step, value: val };
      const r = el('input', { type: 'range', ...p }), n = el('input', { type: 'number', ...p });
      r.dataset.path = n.dataset.path = path;
      r.ariaLabel = label; fill(r);
      r.oninput = () => { n.value = r.value; fill(r); put(path, +r.value); };
      n.onchange = () => {
        const v = Number.isFinite(n.valueAsNumber) ? Math.min(b, Math.max(a, n.valueAsNumber)) : get(state, path);
        const s = Math.round((v - a) / step) * step + a;
        n.value = r.value = +s.toFixed(3); fill(r); put(path, +s.toFixed(3));
      };
      n.id = 'f_' + path;
      out.push(el('div', { className: 'row' }, el('label', { textContent: label, htmlFor: n.id }), el('div', { className: 'rng' }, r, n)));
    } else if (type === 'check') {
      out.push(row(label, el('input', { type: 'checkbox', checked: val, onchange: e => put(path, e.target.checked, true) })));
    } else if (type === 'color') {
      out.push(row(label, el('input', { type: 'color', value: val, oninput: e => put(path, e.target.value) })));
    } else if (type === 'text') {
      out.push(row(label, el('input', { type: 'text', value: val, maxLength: a, oninput: e => put(path, e.target.value) })));
    } else if (type === 'area') {
      out.push(row(label, el('textarea', { value: val, maxLength: a, oninput: e => put(path, e.target.value) }), true));
    } else if (type === 'choice') {
      const tiles = TILES[path];
      const box = el('div', { className: 'choice' + (tiles ? ' tiles' : ''), role: 'group', ariaLabel: label });
      for (const [v, t] of a) box.append(el('button', { className: v === val ? 'on' : '', ariaPressed: v === val, onclick: () => {
        if (v === 'wave') state.layout.bottom.viz.bars = Math.min(40, state.layout.bottom.viz.bars); // чаще — линия слипается
        put(path, v, true);
      } }, ...(tiles ? [icon(tiles[v])] : []), t));
      out.push(tiles ? el('div', { className: 'row wide' }, box) : el('div', { className: 'row' }, el('label', { textContent: label }), box));
    } else if (type === 'select' || type === 'encoders') {
      const opts = type === 'select' ? a.map(x => [x, x]) : ctx.info.encoders.map(e => [e.id, e.title]);
      const s = el('select', { onchange: () => put(path, s.value, true) });
      for (const [v, t] of opts) s.append(el('option', { value: v, textContent: t, selected: v === val }));
      out.push(row(label, s));
    } else if (type === 'fonts') {
      const p = label, cur = get(state, p), box = el('div', { className: 'fonts' });
      for (const f of ctx.info.fonts) {
        const btn = el('button', { textContent: `${f.name} — Привет, чат!`, className: f.name === cur ? 'on' : '', onclick: () => put(p, f.name, true) });
        btn.style.fontFamily = `"card-${f.name}"`;
        box.append(btn);
      }
      out.push(el('div', { className: 'row wide' }, box));
    } else if (type === 'banners') {
      const p = label, cur = get(state, p), box = el('div', { className: 'pics' });
      for (const name of ctx.banners()) {
        box.append(el('div', {},
          el('button', { className: 'pic' + (name === cur ? ' on' : ''), title: name, onclick: () => put(p, name, true) },
            el('img', { src: '/api/banners/' + encodeURIComponent(name), alt: name, loading: 'lazy' })),
          el('button', { className: 'x', title: 'Удалить баннер', ariaLabel: 'Удалить ' + name, onclick: () => ctx.deleteBanner(name) }, icon('x'))));
      }
      box.append(el('button', { className: 'pic add', onclick: () => ctx.uploadBanner(p) }, icon('plus'), 'Добавить'));
      out.push(el('div', { className: 'row wide' }, box));
    } else if (type === 'loop') {
      const cur = get(state, label), s = el('select', { ariaLabel: 'Ролик', onchange: () => ctx.setLoop(s.value) });
      s.append(el('option', { value: '', textContent: '— выберите ролик —' }));
      for (const n of ctx.sources()) s.append(el('option', { value: n, textContent: n, selected: n === cur }));
      out.push(el('div', { className: 'row wide' }, s, el('button', { textContent: 'Загрузить ролик', onclick: ctx.uploadLoop })));
    } else if (type === 'crop') out.push(ctx.cropUI(label));
  }
  const groups = [];
  for (const n of out) {
    if (n.tagName === 'H3' || !groups.length) groups.push(el('section'));
    groups.at(-1).append(n);
  }
  root.replaceChildren(...groups);
  root.scrollTop = scroll;
}
