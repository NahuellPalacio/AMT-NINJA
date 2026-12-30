// Gráficos SVG propios (sin librerías). Marcas finas, 2 px en líneas, extremo redondeado en barras, anillo del color de la superficie en los puntos,
// cursor con tooltip (también con el teclado) y una tabla equivalente en cada vista.
import { s, h, num, usd, diaCorto, hora, marcas, mostrarTip, ocultarTip, tipValor, tipFila, clamp } from './util.js';

const T = (t) => Date.parse(t + 'Z'); // la hora llega "ingenua" (Nueva York); solo se usa para ordenar y escalar
const fechaDe = (x) => new Date(x).toISOString().slice(0, 10);
const TIPO_TEXTO = { inicio: 'Saldo inicial', cierre: 'Cierre del día', bot: 'Operación del bot' };

function conAncho(cont, dibujar) {
  let ultimo = -1;
  const f = () => { const w = Math.round(cont.clientWidth); if (w > 0 && w !== ultimo) { ultimo = w; dibujar(w); } };
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(f).observe(cont);
  requestAnimationFrame(() => { if (ultimo < 0) { ultimo = cont.clientWidth || 640; dibujar(ultimo); } });
}

/** Corredor de una cuenta: saldo, objetivo y límite (MLL) en el mismo eje. */
export function corredor(c, { alto = 260, mini = false } = {}) {
  const cont = h('div', { class: 'grafico', role: 'img', tabindex: mini ? null : '0',
    'aria-label': `Saldo de ${c.alias}: ${usd(c.saldo)}; límite ${usd(c.mll_nivel)}${c.objetivo ? '; objetivo ' + usd(c.saldo_inicial + c.objetivo) : ''}` });
  const pts = c.curva.map((p) => ({ ...p, x: T(p.t) })).sort((a, b) => a.x - b.x);
  if (pts.length < 1) return cont;
  const objetivoNivel = c.objetivo ? c.saldo_inicial + c.objetivo : null;
  const serie = (c.mll_serie || []).map((p) => ({ x: T(p.t), nivel: p.nivel })).sort((a, b) => a.x - b.x);

  const nivelEn = (x) => { let v = serie.length ? null : c.mll_nivel; for (const p of serie) { if (p.x <= x) v = p.nivel; else break; } return v === null ? (serie.length ? serie[0].nivel : c.mll_nivel) : v; };

  let idxSel = pts.length - 1;
  function dibujar(W) {
    const m = mini ? { l: 4, r: 4, t: 6, b: 6 } : { l: 54, r: 10, t: 12, b: 24 };
    const iw = W - m.l - m.r, ih = alto - m.t - m.b;
    const xmin = pts[0].x;
    const xmax = Math.max(pts[pts.length - 1].x, xmin + 5 * 86400000);
    const ys = pts.map((p) => p.saldo).concat([c.saldo_inicial, c.mll_nivel], serie.map((p) => p.nivel), objetivoNivel ? [objetivoNivel] : []);
    let ymin = Math.min(...ys), ymax = Math.max(...ys);
    const pad = (ymax - ymin) * 0.07 || 50;
    ymin -= pad; ymax += pad;
    const X = (x) => m.l + ((x - xmin) / (xmax - xmin)) * iw;
    const Y = (v) => m.t + (1 - (v - ymin) / (ymax - ymin)) * ih;

    const svg = s('svg', { viewBox: `0 0 ${W} ${alto}`, height: alto, 'aria-hidden': 'true' });
    if (!mini) {
      for (const v of marcas(ymin, ymax, 4)) {
        if (v < ymin || v > ymax) continue;
        svg.append(s('line', { class: 'grid', x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v) }));
        svg.append(s('text', { x: m.l - 8, y: Y(v) + 4, 'text-anchor': 'end' }, num(v)));
      }
      const nx = Math.max(2, Math.min(5, Math.floor(iw / 110)));
      for (let i = 0; i < nx; i++) {
        const x = xmin + ((xmax - xmin) * i) / (nx - 1);
        svg.append(s('text', { x: X(x), y: alto - 6, 'text-anchor': i === 0 ? 'start' : (i === nx - 1 ? 'end' : 'middle') }, diaCorto(fechaDe(x))));
      }
      svg.append(s('line', { class: 'eje', x1: m.l, x2: W - m.r, y1: m.t + ih, y2: m.t + ih }));
    }
    // objetivo (fino, gris) y límite (escalón, rojo de estado)
    if (objetivoNivel !== null) {
      svg.append(s('line', { x1: m.l, x2: W - m.r, y1: Y(objetivoNivel), y2: Y(objetivoNivel), style: 'stroke:var(--ink2);stroke-width:1.5' }));
      if (!mini) svg.append(s('text', { x: W - m.r - 2, y: Y(objetivoNivel) - 5, 'text-anchor': 'end' }, 'Objetivo'));
    }
    let d = `M ${X(xmin)} ${Y(serie.length ? serie[0].nivel : c.mll_nivel)}`;
    let prev = serie.length ? serie[0].nivel : c.mll_nivel;
    for (const p of serie) { d += ` L ${X(p.x)} ${Y(prev)} L ${X(p.x)} ${Y(p.nivel)}`; prev = p.nivel; }
    d += ` L ${X(xmax)} ${Y(c.mll_nivel)}`;
    svg.append(s('path', { d, fill: 'none', style: 'stroke:var(--critico);stroke-width:2', 'stroke-linejoin': 'round' }));
    if (!mini) { const yl = Y(c.mll_nivel); svg.append(s('text', { x: W - m.r - 2, y: yl + 14 < m.t + ih ? yl + 14 : yl - 5, 'text-anchor': 'end' }, 'Límite')); }
    // saldo
    let linea = '';
    pts.forEach((p, i) => { linea += (i ? ' L ' : 'M ') + `${X(p.x)} ${Y(p.saldo)}`; });
    if (pts.length > 1) svg.append(s('path', { d: linea, fill: 'none', style: 'stroke:var(--s1);stroke-width:2', 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    const fin = pts[pts.length - 1];
    svg.append(s('circle', { cx: X(fin.x), cy: Y(fin.saldo), r: 4, style: 'fill:var(--s1);stroke:var(--surface);stroke-width:2' }));

    // cursor
    const cursor = s('g', { style: 'display:none' });
    const vline = s('line', { y1: m.t, y2: m.t + ih, style: 'stroke:var(--ink2);stroke-width:1' });
    const dot = s('circle', { r: 5, style: 'fill:var(--s1);stroke:var(--surface);stroke-width:2' });
    cursor.append(vline, dot);
    svg.append(cursor);
    const hit = s('rect', { x: m.l, y: m.t, width: iw, height: ih, fill: 'transparent', style: 'cursor:crosshair' });
    svg.append(hit);

    const mostrar = (i, ev) => {
      idxSel = clamp(i, 0, pts.length - 1);
      const p = pts[idxSel], prevP = pts[idxSel - 1];
      cursor.style.display = '';
      vline.setAttribute('x1', X(p.x)); vline.setAttribute('x2', X(p.x));
      dot.setAttribute('cx', X(p.x)); dot.setAttribute('cy', Y(p.saldo));
      const lim = nivelEn(p.x);
      const cuando = `${diaCorto(p.t.slice(0, 10))}${p.tipo === 'bot' ? ' ' + hora(p.t) + ' NY' : ''} · ${TIPO_TEXTO[p.tipo] || p.tipo}${p.fuente ? ' (' + p.fuente + ')' : ''}`;
      const nodos = [tipValor(usd(p.saldo), cuando)];
      if (prevP) nodos.push(tipFila(`${usd(p.saldo - prevP.saldo, { signo: true })} desde el punto anterior`));
      nodos.push(tipFila(`Límite ${usd(lim)} · margen ${usd(p.saldo - lim)}`, 'var(--critico)'));
      let px, py;
      if (ev && ev.clientX !== undefined) { px = ev.clientX; py = ev.clientY; }
      else { const r = svg.getBoundingClientRect(); px = r.left + (X(p.x) / W) * r.width; py = r.top + (Y(p.saldo) / alto) * r.height; }
      mostrarTip(px, py, nodos);
    };
    const ocultar = () => { cursor.style.display = 'none'; ocultarTip(); };
    hit.addEventListener('pointermove', (ev) => {
      const r = svg.getBoundingClientRect();
      const x = xmin + (((ev.clientX - r.left) / r.width * W - m.l) / iw) * (xmax - xmin);
      let best = 0, bd = Infinity;
      pts.forEach((p, i) => { const dd = Math.abs(p.x - x); if (dd < bd) { bd = dd; best = i; } });
      mostrar(best, ev);
    });
    hit.addEventListener('pointerleave', ocultar);
    cont.onkeydown = (ev) => {
      if (ev.key === 'ArrowLeft') { mostrar(idxSel - 1); ev.preventDefault(); }
      else if (ev.key === 'ArrowRight') { mostrar(idxSel + 1); ev.preventDefault(); }
      else if (ev.key === 'Escape') ocultar();
    };
    cont.onblur = ocultar;
    cont.replaceChildren(svg);
  }
  conAncho(cont, dibujar);
  return cont;
}

/** Barras por día (ganó / perdió), una por día con operaciones. */
export function barrasDia(datos, { alto = 210 } = {}) {
  const cont = h('div', { class: 'grafico', role: 'img', 'aria-label': `Resultado por día: ${datos.length} días, neto ${usd(datos.reduce((a, d) => a + d.neto, 0))}` });
  if (!datos.length) return h('div', { class: 'vacio' }, 'Sin operaciones cerradas para mostrar.');
  function dibujar(W) {
    const m = { l: 54, r: 8, t: 10, b: 24 };
    const iw = W - m.l - m.r, ih = alto - m.t - m.b;
    const vals = datos.map((d) => d.neto);
    let ymin = Math.min(0, ...vals), ymax = Math.max(0, ...vals);
    const pad = (ymax - ymin) * 0.08 || 50;
    if (ymin < 0) ymin -= pad;
    if (ymax > 0) ymax += pad;
    const Y = (v) => m.t + (1 - (v - ymin) / (ymax - ymin)) * ih;
    const banda = iw / datos.length;
    const bw = banda < 6 ? Math.max(1, banda - 2) : clamp(banda * 0.6, 4, 24);
    const svg = s('svg', { viewBox: `0 0 ${W} ${alto}`, height: alto, 'aria-hidden': 'false' });
    for (const v of marcas(ymin, ymax, 4)) {
      if (v < ymin || v > ymax) continue;
      svg.append(s('line', { class: 'grid', x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v) }));
      svg.append(s('text', { x: m.l - 8, y: Y(v) + 4, 'text-anchor': 'end' }, num(v)));
    }
    const cadaK = Math.max(1, Math.ceil(datos.length / Math.max(2, Math.floor(iw / 70))));
    const y0 = Y(0);
    datos.forEach((d, i) => {
      const cx = m.l + banda * (i + 0.5), x = cx - bw / 2;
      if (i % cadaK === 0) svg.append(s('text', { x: cx, y: alto - 6, 'text-anchor': 'middle' }, diaCorto(d.dia)));
      const y = Y(d.neto), alt = Math.abs(y - y0);
      if (alt < 0.5) return;
      const r = Math.min(4, alt / 2, bw / 2);
      const pos = d.neto >= 0;
      const path = pos
        ? `M ${x} ${y0} L ${x} ${y + r} Q ${x} ${y} ${x + r} ${y} L ${x + bw - r} ${y} Q ${x + bw} ${y} ${x + bw} ${y + r} L ${x + bw} ${y0} Z`
        : `M ${x} ${y0} L ${x + bw} ${y0} L ${x + bw} ${y - r} Q ${x + bw} ${y} ${x + bw - r} ${y} L ${x + r} ${y} Q ${x} ${y} ${x} ${y - r} Z`;
      const b = s('path', { d: path, class: 'barra', tabindex: '0', style: `fill:var(${pos ? '--s1' : '--s8'})`, role: 'img',
        'aria-label': `${diaCorto(d.dia)}: ${usd(d.neto, { signo: true })}, ${d.n} ${d.n === 1 ? 'operación' : 'operaciones'}` });
      const tip = (ev) => {
        let px = ev.clientX, py = ev.clientY;
        if (px === undefined || ev.type === 'focus') { const r2 = b.getBoundingClientRect(); px = r2.left + r2.width / 2; py = r2.top; }
        mostrarTip(px, py, [tipValor(usd(d.neto, { signo: true }), `${diaCorto(d.dia)} · ${d.n} ${d.n === 1 ? 'operación' : 'operaciones'}`)]);
      };
      b.addEventListener('pointermove', tip); b.addEventListener('focus', tip);
      b.addEventListener('pointerleave', ocultarTip); b.addEventListener('blur', ocultarTip);
      svg.append(b);
    });
    svg.append(s('line', { class: 'eje', x1: m.l, x2: W - m.r, y1: y0, y2: y0 }));
    cont.replaceChildren(svg);
  }
  conAncho(cont, dibujar);
  return cont;
}
