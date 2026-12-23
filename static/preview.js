// Геометрия и рисование живого превью. Формулы совпадают с app/render.py и app/visualizer.py.
export const W = 1080, H = 1920;
export const bandCount = v => v.shape === 'circle' ? Math.floor(v.bars / 2) + 1 : v.bars;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

export function resolveCrop(c, sw, sh, bw, bh) {
  let w = c.w * sw, h = c.h * sh;
  const cx = c.x * sw + w / 2, cy = c.y * sh + h / 2;
  w /= c.zoom; h /= c.zoom;
  let dst = [0, 0, bw, bh];
  if (c.fit === 'cover') {
    if (w / h > bw / bh) w = h * bw / bh; else h = w * bh / bw;
  } else {
    const k = Math.min(bw / w, bh / h);
    dst = [(bw - w * k) / 2, (bh - h * k) / 2, w * k, h * k];
  }
  w = Math.min(w, sw); h = Math.min(h, sh);
  return { src: [clamp(cx - w / 2, 0, sw - w), clamp(cy - h / 2, 0, sh - h), w, h], dst };
}

export function drawViz(g, v, lv, y0, bw, bh) {
  const cx = v.cx * bw, cy = y0 + v.cy * bh;
  g.save();
  g.beginPath(); g.rect(0, y0, bw, bh); g.clip();
  g.translate(cx, cy);
  g.lineCap = 'round'; g.lineJoin = 'round';
  const grad = f => { f.addColorStop(0, v.color1); f.addColorStop(1, v.color2); return f; };
  const n = v.bars;
  g.beginPath();
  if (v.shape === 'circle') {
    const R1 = v.size * Math.min(bw, bh) / 2 - 1, R0 = R1 * v.inner, slot = 2 * Math.PI / n;
    const half = Math.max(.75, v.thickness * .5 * slot * R0);
    const a0 = R0 + half, span = Math.max(0, R1 - R0 - 2 * half);
    for (let i = 0; i < n; i++) {
      const s = Math.sin(i * slot), c = -Math.cos(i * slot), e = a0 + lv[Math.min(i, n - i)] * span + .01;
      g.moveTo(s * a0, c * a0); g.lineTo(s * e, c * e);
    }
    g.lineWidth = half * 2;
    g.strokeStyle = grad(g.createRadialGradient(0, 0, R0, 0, 0, R1));
  } else {
    const w = v.size * bw, h = v.height * bh;
    if (v.shape === 'bars') {
      const slot = w / n, half = Math.max(.75, v.thickness * .5 * slot);
      const full = v.mirror ? h / 2 : h, a0 = v.mirror ? 0 : half, span = Math.max(0, full - half - a0);
      for (let i = 0; i < n; i++) {
        const x = (i + .5) * slot - w / 2, e = a0 + lv[i] * span + .01;
        g.moveTo(x, v.mirror ? e : h / 2 - a0); g.lineTo(x, v.mirror ? -e : h / 2 - e);
      }
      g.lineWidth = half * 2;
      if (v.mirror) {
        const f = g.createLinearGradient(0, h / 2, 0, -h / 2);
        f.addColorStop(0, v.color2); f.addColorStop(.5, v.color1); f.addColorStop(1, v.color2);
        g.strokeStyle = f;
      } else g.strokeStyle = grad(g.createLinearGradient(0, h / 2, 0, -h / 2));
    } else {
      const half = 1 + v.thickness * 11, amp = Math.max(0, h / 2 - half - 1);
      const pt = i => lv[i] * (i % 2 ? 1 : -1) * Math.sqrt(Math.max(0, Math.sin(Math.PI * i / (n - 1)))) * amp;
      for (let x = 0; x <= w; x += 2) {
        const p = x / w * (n - 1), i = Math.min(Math.floor(p), n - 2), f = (1 - Math.cos(Math.PI * (p - i))) / 2;
        g.lineTo(x - w / 2, pt(i) + (pt(i + 1) - pt(i)) * f);
      }
      g.lineWidth = half * 2; g.lineCap = 'butt';
      g.strokeStyle = grad(g.createLinearGradient(-w / 2, 0, w / 2, 0));
    }
  }
  g.stroke();
  g.restore();
}

export function drawFrame(g, lay, { video, loop, base, mid, levels }) {
  g.setTransform(g.canvas.width / W, 0, 0, g.canvas.height / H, 0, 0);
  g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
  if (base) g.drawImage(base, 0, 0, W, H);
  const y = lay.top + lay.mid, bh = H - y;
  const put = (crop, by, h, video_ = video) => {
    if (h <= 0 || video_.readyState < 2) return;
    const { src, dst } = resolveCrop(crop, video_.videoWidth, video_.videoHeight, W, h);
    g.drawImage(video_, ...src, dst[0], by + dst[1], dst[2], dst[3]);
  };
  put(lay.cam, lay.pad_top, lay.top - lay.pad_top);
  if (lay.bottom.mode === 'loop' && lay.bottom.loop) put({ x: 0, y: 0, w: 1, h: 1, zoom: 1, fit: 'cover' }, y, bh, loop);
  if (lay.bottom.mode === 'video') put(lay.bottom.crop, y, bh);
  if (lay.bottom.mode === 'viz' && bh > 1) drawViz(g, lay.bottom.viz, levels, y, W, bh);
  if (mid) g.drawImage(mid, 0, 0, W, H);
}
