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
export const get = (o, path) => path.split('.').reduce((a, k) => a?.[k], o);
export const set = (o, path, v) => {
  const ks = path.split('.'), last = ks.pop();
  ks.reduce((a, k) => a[k], o)[last] = v;
};

const has = (...m) => s => m.includes(s.layout.bottom.mode);
const viz = has('viz');
const shape = (...a) => s => viz(s) && a.includes(s.layout.bottom.viz.shape);
const on = s => s.layout.middle.enabled;
const image = s => on(s) && s.layout.middle.mode === 'image';
const text = (...a) => s => on(s) && s.layout.middle.mode === 'question' && (!a.length || a.includes(s.layout.middle.question.style));
const V = 'layout.bottom.viz.', Q = 'layout.middle.question.', M = 'layout.middle.', B = 'layout.bottom.';
const FIT = [['cover', 'Заполнить'], ['contain', 'Вписать']];

// basic видно сразу, more спрятано под «Точная настройка»
export const STEPS = {
  cam: {
    basic: [],
    more: [
      ['crop', 'layout.cam'],
      ['range', 'Приблизить', 'layout.cam.zoom', 1, 4, .01],
      ['range', 'Высота блока', 'layout.top', 200, 1920, 2],
      ['range', 'Отступ сверху', 'layout.pad_top', 0, 600, 2],
    ],
  },
  mid: {
    basic: [
      ['banners', M + 'image', image],
      ['text', 'Ник', Q + 'nick', 60, text('chat', 'card')],
      ['area', 'Сообщение', Q + 'text', 600, text('chat', 'card')],
      ['text', 'Первая строка', Q + 'nick', 60, text('title')],
      ['text', 'Вторая строка', Q + 'text', 600, text('title')],
      ['place', '', '', on],
      ['range', 'Размер', M + 'scale', .2, 2, .01, on],
    ],
    more: [
      ['fonts', Q + 'font', text()],
      ['color', 'Цвет ника', Q + 'nick_color', text('chat', 'card')],
      ['color', 'Цвет 1-й строки', Q + 'nick_color', text('title')],
      ['color', 'Цвет текста', Q + 'text_color', text()],
      ['color', 'Фон плашки', Q + 'card_color', text('chat', 'card')],
      ['range', 'Плотность фона', Q + 'card_opacity', 0, 1, .01, text('chat', 'card')],
      ['range', 'Кегль', Q + 'size', 20, 140, 1, text()],
      ['range', 'Ширина', Q + 'width', 300, 1080, 2, text()],
      ['range', 'Отступы', Q + 'padding', 0, 140, 1, text('chat', 'card')],
      ['range', 'Скругление', Q + 'radius', 0, 120, 1, text('chat', 'card')],
      ['choice', 'Выравнивание', Q + 'align', [['left', 'Влево'], ['center', 'По центру']], text('card', 'title')],
      ['text', 'Надпись сверху', Q + 'caption', 80, text('card')],
      ['check', 'Ужимать, если не влез', Q + 'auto_fit', text()],
      ['choice', 'Картинка', M + 'image_fit', FIT, image],
      ['range', 'Сдвиг по высоте', M + 'offset_y', -900, 900, 2, on],
      ['range', 'Высота полосы', 'layout.mid', 0, 1000, 2, on],
      ['color', 'Фон полосы', M + 'bg', on],
    ],
  },
  bottom: {
    basic: [
      ['loop', B + 'loop', has('loop')],
      ['banners', B + 'image', has('image')],
      ['color', 'Цвет 1', V + 'color1', viz],
      ['color', 'Цвет 2', V + 'color2', viz],
      ['range', 'Размер', V + 'size', .1, 1, .01, viz],
      ['range', 'Реакция на звук', V + 'sensitivity', .2, 3, .01, viz],
      ['range', 'Приблизить', B + 'crop.zoom', 1, 4, .01, has('video')],
    ],
    more: [
      ['range', 'Полос', V + 'bars', 12, 200, 2, viz],
      ['range', 'Толщина', V + 'thickness', .05, 1, .01, viz],
      ['range', 'Плавность', V + 'smoothing', 0, 1, .01, viz],
      ['range', 'Высота', V + 'height', .05, 1, .01, shape('bars', 'wave')],
      ['range', 'Дырка в круге', V + 'inner', .1, .85, .01, shape('circle')],
      ['check', 'В обе стороны', V + 'mirror', shape('bars')],
      ['range', 'По горизонтали', V + 'cx', 0, 1, .005, viz],
      ['range', 'По вертикали', V + 'cy', 0, 1, .005, viz],
      ['crop', 'layout.bottom.crop', has('video')],
      ['choice', 'Вписывание', B + 'crop.fit', FIT, has('video')],
      ['choice', 'Фон', B + 'bg', [['solid', 'Цвет'], ['gradient', 'Градиент'], ['image', 'Картинка']], has('viz', 'video', 'loop')],
      ['color', 'Цвет фона', B + 'bg1', s => s.layout.bottom.bg !== 'image'],
      ['color', 'Второй цвет фона', B + 'bg2', s => s.layout.bottom.bg === 'gradient'],
      ['banners', B + 'image', s => s.layout.bottom.bg === 'image' && s.layout.bottom.mode !== 'image'],
    ],
  },
  cut: {
    basic: [],
    more: [
      ['choice', 'Кадров в секунду', 'export.fps', [[30, '30'], [60, '60']]],
      ['encoders', 'Чем кодировать', 'export.encoder'],
      ['range', 'Сжатие', 'export.quality', 10, 35, 1],
      ['note', 'Меньше число: лучше картинка, больше файл. Для TikTok хватает 18–21.'],
      ['select', 'Пресет x264', 'export.speed', ['veryfast', 'fast', 'medium', 'slow'], s => s.export.encoder === 'libx264'],
      ['check', 'Выровнять громкость', 'export.loudnorm'],
      ['range', 'Громкость, LUFS', 'export.lufs', -30, -8, .5, s => s.export.loudnorm],
    ],
  },
};

export function renderPanel(root, specs, ctx) {
  const { state } = ctx;
  const put = (path, v, rebuild) => { set(state, path, v); ctx.change(path); if (rebuild) ctx.rebuild(); };
  const row = (label, node, wide) => {
    const id = node.id || (node.id = 'f' + Math.random().toString(36).slice(2));
    return el('div', { className: 'row' + (wide ? ' wide' : '') }, ...(label ? [el('label', { textContent: label, htmlFor: id })] : []), node);
  };
  const out = [];
  for (const spec of specs) {
    const cond = spec.at(-1);
    const args = typeof cond === 'function' ? spec.slice(0, -1) : spec;
    if (typeof cond === 'function' && !cond(state)) continue;
    const [type, label, path, a, b, step] = args;
    const val = path && !['banners', 'loop', 'crop', 'fonts', 'place'].includes(type) ? get(state, path) : null;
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
      const box = el('div', { className: 'choice', role: 'group', ariaLabel: label });
      for (const [v, t] of a) box.append(el('button', { className: v === val ? 'on' : '', ariaPressed: v === val, onclick: () => put(path, v, true) }, t));
      out.push(el('div', { className: 'row' }, el('label', { textContent: label }), box));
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
    } else if (type === 'place') out.push(ctx.placeUI());
    else if (type === 'crop') out.push(ctx.cropUI(label));
  }
  root.replaceChildren(...out);
}
