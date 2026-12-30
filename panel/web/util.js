// Utilidades: DOM seguro (todo texto entra con textContent), formatos es-AR, API y tooltip.

const SVG_NS = 'http://www.w3.org/2000/svg';

function aplicar(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.setAttribute('class', v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
}
function hijos(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
  return el;
}
/** Elemento HTML. Los textos van como nodos de texto: nunca se interpreta HTML de los datos. */
export const h = (tag, attrs, ...kids) => { const el = document.createElement(tag); aplicar(el, attrs); return hijos(el, kids); };
/** Elemento SVG. */
export const s = (tag, attrs, ...kids) => { const el = document.createElementNS(SVG_NS, tag); aplicar(el, attrs); return hijos(el, kids); };

/** Íconos propios (cadenas fijas del código, no de los datos). */
const ICONOS = {
  ok: 'M3 8.5l3.2 3.2L13 5',
  atencion: 'M8 2.5l6 10.5H2zM8 7v3M8 11.6v.1',
  critico: 'M4 4l8 8M12 4l-8 8',
  info: 'M8 7v4.5M8 4.6v.1',
  pasada: 'M3 8.5l3.2 3.2L13 5',
};
export function icono(tipo) {
  const t = ICONOS[tipo] ? tipo : 'info';
  const svg = s('svg', { class: 'ic', viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.8', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' });
  svg.append(s('path', { d: ICONOS[t] }));
  if (t === 'info') svg.append(s('circle', { cx: 8, cy: 8, r: 6.2, 'stroke-width': '1.4' }));
  return svg;
}

// ---------- formatos ----------
const nf = (dec) => new Intl.NumberFormat('es-AR', { minimumFractionDigits: dec, maximumFractionDigits: dec });
const NF0 = nf(0), NF2 = nf(2), NF1 = nf(1);
export const num = (v, dec = 0) => (v === null || v === undefined || Number.isNaN(v) ? '—' : nf(dec).format(v));
/** USD con signo: −$253 / +$347 / $49.971 (decimales solo si hacen falta). */
export function usd(v, { signo = false, dec = null } = {}) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const d = dec !== null ? dec : (Math.abs(v - Math.round(v)) < 0.005 ? 0 : 2);
  const t = nf(d).format(Math.abs(v));
  const pref = v < -0.0000001 ? '−' : (signo && v > 0 ? '+' : '');
  return `${pref}$${t}`;
}
export const pct = (v, dec = 0) => (v === null || v === undefined ? '—' : nf(dec).format(v * 100) + ' %');
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** '2026-12-07' -> '07/12' */
export const diaCorto = (d) => (d ? `${d.slice(8, 10)}/${d.slice(5, 7)}` : '—');
export const diaLargo = (d) => (d ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : '—');
/** '2026-12-07T12:00:00' (hora ingenua) -> '12:00' */
export const hora = (t) => (t ? t.slice(11, 16) : '');
export function hace(seg) {
  if (seg === null || seg === undefined) return 'sin datos';
  if (seg < 90) return 'recién';
  const m = Math.floor(seg / 60);
  if (m < 90) return `hace ${m} min`;
  const hh = Math.floor(m / 60);
  if (hh < 36) return `hace ${hh} h ${m % 60 ? (m % 60) + ' min' : ''}`.trim();
  const dd = Math.floor(hh / 24);
  return `hace ${dd} d ${hh % 24} h`;
}
export function horaLocal(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('es-AR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

// ---------- API ----------
async function pedir(metodo, url, cuerpo) {
  const opts = { method: metodo, headers: { 'X-Panel': '1' }, cache: 'no-store' };
  if (cuerpo !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(cuerpo); }
  let r;
  try { r = await fetch(url, opts); } catch (e) { throw new Error('No hay conexión con el panel (¿se cerró el servidor?).'); }
  let datos = null;
  try { datos = await r.json(); } catch (e) { /* sin cuerpo */ }
  if (!r.ok) {
    const msg = datos && datos.error ? datos.error : (datos && datos.detail ? 'Dato inválido: ' + JSON.stringify(datos.detail).slice(0, 160) : `Error ${r.status}`);
    throw new Error(msg);
  }
  return datos;
}
export const api = {
  get: (u) => pedir('GET', u),
  put: (u, c) => pedir('PUT', u, c),
  post: (u, c) => pedir('POST', u, c ?? {}),
  del: (u) => pedir('DELETE', u),
};
export const q = (o) => { const p = new URLSearchParams(); for (const [k, v] of Object.entries(o)) if (v !== '' && v !== null && v !== undefined) p.set(k, v); const t = p.toString(); return t ? '?' + t : ''; };

// ---------- tooltip único ----------
let tip = null;
export function mostrarTip(x, y, nodos) {
  tip = tip || document.getElementById('tip');
  tip.replaceChildren(...nodos);
  tip.classList.add('visible');
  const w = tip.offsetWidth, hgt = tip.offsetHeight;
  let px = x + 14, py = y + 14;
  if (px + w > window.innerWidth - 8) px = x - w - 14;
  if (py + hgt > window.innerHeight - 8) py = y - hgt - 14;
  tip.style.left = Math.max(8, px) + 'px';
  tip.style.top = Math.max(8, py) + 'px';
}
export function ocultarTip() { tip = tip || document.getElementById('tip'); tip.classList.remove('visible'); }
/** Fila de tooltip: valor destacado, etiqueta secundaria; clave opcional (línea corta de color). */
export const tipValor = (valor, etiqueta) => h('div', null, h('div', { class: 'v' }, valor), etiqueta ? h('div', { class: 'e' }, etiqueta) : null);
export const tipFila = (texto, color) => h('div', { class: 'f' }, color ? h('i', { style: `background:${color}` }) : null, h('span', null, texto));

// ---------- escalas ----------
/** Marcas "redondas" del eje: [min..max] en ~n pasos. */
export function marcas(min, max, n = 4) {
  if (!(max > min)) { max = min + 1; }
  const crudo = (max - min) / n;
  const mag = Math.pow(10, Math.floor(Math.log10(crudo)));
  const f = crudo / mag;
  const paso = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
  const ini = Math.floor(min / paso) * paso, fin = Math.ceil(max / paso) * paso;
  const out = [];
  for (let v = ini; v <= fin + paso * 1e-9; v += paso) out.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
  return out;
}
