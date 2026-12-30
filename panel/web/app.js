// MNQ · Seguimiento — vistas. Solo lee del servidor local; lo único que escribe son cuentas y cierres que carga el usuario.
import { h, icono, usd, num, pct, clamp, diaCorto, diaLargo, hora, hace, horaLocal, api, q } from './util.js';
import { corredor, barrasDia } from './graficos.js';

const $ = (sel) => document.querySelector(sel);
const TABS = [['resumen', 'Resumen'], ['cuentas', 'Cuentas'], ['bot', 'Bot'], ['operaciones', 'Operaciones'], ['datos', 'Datos']];
const ORIGEN = { real: 'Real', ensayo: 'Ensayo', sombra: 'Sombra', historia: 'Historia' };
const ORIGEN_LARGO = {
  real: 'Tiempo real: orden ejecutada en una cuenta',
  ensayo: 'Ensayo: Sim101 o Playback, no es plata real',
  sombra: 'Sombra: el bot solo mira, no manda órdenes',
  historia: 'Historia: días que el gráfico reprocesó al cargar, no son órdenes reales',
};
const MOTIVO = { STOP: 'Stop', STOP_MOVIDO: 'Stop movido', STOP_MANUAL: 'Stop a mano', OBJETIVO: 'Objetivo', OBJETIVO_MANUAL: 'Objetivo a mano', CERRADA_MANUAL: 'Cerrada a mano', TIEMPO: 'Cierre por hora', CANCELADA_1530: 'Cancelada 15:30', CANCELADA_AL_APAGAR: 'Cancelada al apagar el bot',ORDEN_ACTIVA: 'Orden activa', BLOQUEADA: 'Bloqueada', NO_OPERA_ESTRUCTURA: 'Sin operar', EN_POSICION: 'En posición' };

const est = { resumen: null, clave: '', origenBot: null, planBot: null, filtros: { cuenta: '', setup: '', origen: '', estado: '', desde: '', hasta: '', preset: 'todo' }, error: null };

// ---------- piezas ----------
function chipEstado(estado, texto, soloIcono = false) {
  const tipo = { ok: 'ok', atencion: 'atencion', critico: 'critico', quemada: 'critico', pasada: 'pasada' }[estado] || 'info';
  return h('span', { class: `chip ${estado}`, title: texto, 'aria-label': soloIcono ? texto : null }, icono(tipo), soloIcono ? null : texto);
}
const chipOrigen = (o) => h('span', { class: 'chip', title: ORIGEN_LARGO[o] || o }, h('span', { class: `pt ${o}` }), ORIGEN[o] || o);
const chipNeutro = (t) => h('span', { class: 'chip neutro' }, t);
function medidor(etiqueta, valor, frac, clase, marca) {
  const f = clamp(Number.isFinite(frac) ? frac : 0, 0, 1);
  return h('div', { class: 'medidor' },
    h('div', { class: 'fila' }, h('span', null, etiqueta), h('span', null, valor)),
    h('div', { class: `pista ${clase}`, role: 'meter', 'aria-label': etiqueta, 'aria-valuemin': '0', 'aria-valuemax': '1', 'aria-valuenow': f.toFixed(3) },
      h('div', { class: 'relleno', style: `width:${(f * 100).toFixed(1)}%` }),
      marca != null ? h('div', { class: 'marca-tope', style: `left:calc(${(clamp(marca, 0, 1) * 100).toFixed(1)}% - 1px)` }) : null));
}
const claseMargen = (c) => (c.estado === 'quemada' || (c.margen_pct !== null && c.margen_pct < 0.25) ? 'm-critico' : (c.margen_pct !== null && c.margen_pct < 0.5 ? 'm-atencion' : 'm-ok'));
const tile = (etiqueta, valor, nota, extra) => h('div', { class: 'tarjeta tile' }, h('div', { class: 'etiqueta' }, etiqueta), h('div', { class: 'valor' }, valor), h('div', { class: 'nota' }, nota), extra);
const vacio = (...kids) => h('div', { class: 'vacio' }, ...kids);
const titulo = (t, derecha) => h('div', { class: 'titulo' }, h('h2', null, t), derecha || null);
const motivoTexto = (f) => (f.estado === 'abierta' ? 'Abierta' : (MOTIVO[f.motivo] || (f.motivo ? f.motivo.replace(/_/g, ' ').toLowerCase() : '—')));
const horaOp = (f) => (f.ts_art ? hora(f.ts_art) : (f.ts_ny ? hora(f.ts_ny) + ' NY' : ''));
const titleOp = (f) => [f.ts_ny ? `${f.ts_ny.replace('T', ' ')} hora de Nueva York` : '', f.stop_inicial ? `stop ${f.stop_inicial} · objetivo ${f.objetivo}` : '',
  f.movimientos_stop ? `${f.movimientos_stop} movimiento(s) de stop` : '', f.nota, f.bot ? `bot ${f.bot}` : ''].filter(Boolean).join('\n');

function alertasVista(alertas) {
  if (!alertas.length) return null;
  return h('div', { class: 'alertas', role: 'list' }, alertas.slice(0, 5).map((a) =>
    h('div', { class: `alerta ${a.nivel}`, role: 'listitem' }, icono(a.nivel === 'critico' ? 'critico' : (a.nivel === 'atencion' ? 'atencion' : 'info')), h('span', null, a.texto))));
}

function tarjetaCuenta(c) {
  const margenTxt = [h('b', null, usd(c.margen)), ` de ${usd(c.mll_monto)}`];
  const card = h('a', { class: 'tarjeta cuenta', href: '#/cuentas/' + encodeURIComponent(c.alias), 'aria-label': `Abrir la cuenta ${c.alias}` },
    h('div', { class: 'cab' }, h('span', { class: 'alias' }, c.alias), chipEstado(c.estado, c.estado_texto)),
    h('div', { class: 'sub' }, `${c.tamano} · ${c.fase === 'fondeada' ? 'fondeada' : 'evaluación'}${c.tipo === 'simulada' ? ' · simulada' : ''}`),
    h('div', { class: 'saldo' }, usd(c.saldo)),
    corredor(c, { alto: 92, mini: true }),
    c.objetivo ? medidor('Objetivo', [h('b', null, usd(c.ganancia, { signo: true })), ` de ${usd(c.objetivo)}`], c.progreso, 'm-ok') : medidor('Ganancia', [h('b', null, usd(c.ganancia, { signo: true }))], 0, 'm-ok'),
    medidor('Margen al límite', margenTxt, c.margen_pct, claseMargen(c)),
    h('div', { class: 'pie' },
      h('span', null, c.bot.n ? `Bot: ${c.bot.n} op · ${usd(c.bot.neto, { signo: true })}` : 'Bot: sin operaciones'),
      c.falta_cierre ? h('span', null, `Falta el cierre del ${diaCorto(c.falta_cierre)}`) : (c.falta != null && c.falta > 0 ? h('span', null, `Falta ${usd(c.falta)}`) : null)));
  return card;
}

function onboarding(descubiertos) {
  return h('div', { class: 'tarjeta' },
    h('div', { class: 'vacio' }, h('b', null, 'Todavía no cargaste ninguna cuenta.'), h('div', { class: 'sub' }, 'Cargá cada cuenta una vez (tamaño, objetivo, límite) y el panel calcula el resto.')),
    descubiertos.length ? h('div', null, h('div', { class: 'sub', style: 'margin:6px 0' }, 'El bot ya escribió datos con estos nombres de cuenta:'),
      h('div', { class: 'acciones' }, descubiertos.map((d) => h('span', { class: 'acciones' }, chipNeutro(`${d.alias} · ${d.tamano}`),
        h('button', { class: 'boton chico', type: 'button', onclick: () => formCuenta({ alias: d.alias, sugerencia: d }) }, 'Agregar'),
        h('button', { class: 'boton chico', type: 'button', title: 'No es una cuenta mía: no mostrar más', onclick: () => accion(() => api.post('/api/ignorados/' + encodeURIComponent(d.alias))) }, 'Ignorar'))))) : null,
    h('div', { class: 'acciones', style: 'justify-content:center;margin-top:12px' }, h('button', { class: 'boton primario', type: 'button', onclick: () => formCuenta({}) }, 'Agregar cuenta')));
}

function tablaOps(filas, { cuenta = true, compacta = false } = {}) {
  if (!filas.length) return vacio('Sin operaciones para mostrar.');
  return h('div', { class: 'tabla-wrap' }, h('table', null,
    h('thead', null, h('tr', null, h('th', null, 'Fecha'), h('th', null, 'Hora ART'), cuenta ? h('th', null, 'Cuenta') : null, h('th', null, 'Origen'), h('th', null, 'Setup'), compacta ? null : [h('th', null, 'Lado'),
      h('th', { class: 'num' }, 'Cant.'), h('th', { class: 'num' }, 'Entrada'), h('th', { class: 'num' }, 'Salida')], h('th', null, 'Resultado'), h('th', { class: 'num' }, 'Neto'))),
    h('tbody', null, filas.map((f) => h('tr', { title: titleOp(f) },
      h('td', null, diaCorto(f.fecha)), h('td', null, horaOp(f)), cuenta ? h('td', null, f.cuenta) : null, h('td', null, chipOrigen(f.origen)), h('td', null, f.setup.replace('-v1', '')),
      compacta ? null : [h('td', null, f.lado ? f.lado.charAt(0) + f.lado.slice(1).toLowerCase() : '—'), h('td', { class: 'num' }, f.cantidad ?? '—'),
        h('td', { class: 'num' }, f.entrada != null ? num(f.entrada, 2) : '—'), h('td', { class: 'num' }, f.salida != null ? num(f.salida, 2) : '—')],
      h('td', { class: 'corto' }, motivoTexto(f)),
      h('td', { class: `num ${f.resultado === 'gana' ? 'gana' : (f.resultado === 'pierde' ? 'pierde' : '')}` }, f.usd_neto != null ? usd(f.usd_neto, { signo: true }) : '—'))))));
}

// La señal más reciente: si es de otro día no es «hoy», y un «en curso» viejo no está vigente (el bot dejó de escribir)
function senalVista(hoy, r) {
  if (!hoy) return { etiqueta: 'Bot hoy', texto: 'Sin datos', fecha: null };
  const esHoy = hoy.fecha === r.estado.ahora_ny.slice(0, 10);
  return { etiqueta: esHoy ? 'Bot hoy' : 'Última señal', fecha: hoy.fecha,
    texto: hoy.resultado === 'en_curso' && !esHoy ? 'Sin actualizar' : hoy.texto,
    nota: hoy.resultado === 'en_curso' && !esHoy ? 'quedó «en curso»' : '' };
}

// ---------- RESUMEN ----------
function vistaResumen(r, ops) {
  const activas = r.cuentas.filter((c) => c.activa);
  const reales = activas.filter((c) => c.tipo === 'real');
  const masBajo = reales.length ? reales.reduce((a, c) => (c.margen < a.margen ? c : a)) : null;
  const cuentaEstados = (e) => activas.filter((c) => c.estado === e).length;
  const aCuidar = cuentaEstados('atencion') + cuentaEstados('critico') + cuentaEstados('quemada');
  const br = r.bot_real, hoy = r.bot.hoy;
  const raiz = h('div');
  const al = alertasVista(r.alertas);
  if (al) raiz.append(al);
  raiz.append(h('div', { class: 'cuadricula kpis', style: al ? 'margin-top:12px' : '' },
    tile('Margen más bajo al límite', masBajo ? usd(masBajo.margen) : '—', masBajo ? `${masBajo.alias} · ${pct(masBajo.margen_pct)} del límite` : 'Cargá tus cuentas reales'),
    tile('Cuentas', String(activas.length), activas.length ? `${activas.length - aCuidar} en orden${aCuidar ? ` · ${aCuidar} a cuidar` : ''}` : 'Ninguna cargada'),
    tile('Bot · tiempo real', `${br.n} ${br.n === 1 ? 'operación' : 'operaciones'}`, br.n ? `${usd(br.neto, { signo: true })} · acierto ${pct(br.acierto)}` : 'Todavía sin órdenes reales'),
    (() => { const sv = senalVista(hoy, r); return tile(sv.etiqueta, sv.texto, hoy ? `${diaCorto(hoy.fecha)}${sv.nota ? ' ' + sv.nota : ''} · registrado ${hace(r.bot.antiguedad_s)}` : 'No hay señales registradas'); })()));
  raiz.append(h('section', { class: 'seccion' }, titulo('Cuentas', r.cuentas.length ? h('button', { class: 'boton chico', type: 'button', onclick: () => formCuenta({}) }, 'Agregar cuenta') : null),
    r.cuentas.length ? h('div', { class: 'cuadricula cuentas-grid' }, r.cuentas.map(tarjetaCuenta)) : onboarding(r.fuentes.descubiertos)));
  raiz.append(h('section', { class: 'seccion' }, titulo('Últimas operaciones del bot', h('a', { href: '#/operaciones' }, 'Ver todas')),
    h('div', { class: 'tarjeta' }, tablaOps(ops.filas))));
  return raiz;
}

// ---------- CUENTAS ----------
function vistaCuentas(r, c) {
  if (!r.cuentas.length) return onboarding(r.fuentes.descubiertos);
  const lista = h('div', { class: 'lista-cuentas' }, r.cuentas.map((x) => h('button', { class: 'item-cuenta', type: 'button', 'aria-current': c && x.alias === c.alias ? 'true' : null,
    onclick: () => { location.hash = '#/cuentas/' + encodeURIComponent(x.alias); } },
    h('span', null, h('b', null, x.alias), h('span', { class: 'sub', style: 'display:block' }, usd(x.saldo))), chipEstado(x.estado, x.estado_texto, true))),
    h('button', { class: 'boton', type: 'button', onclick: () => formCuenta({}) }, 'Agregar cuenta'));
  const cuerpo = h('div');
  if (!c) { cuerpo.append(vacio('Esa cuenta ya no existe.')); return h('div', { class: 'maestro' }, lista, cuerpo); }
  const gd = Object.fromEntries((c.ganancias_dia || []).map((g) => [g.dia, g.ganancia]));
  cuerpo.append(h('div', { class: 'cab-detalle' },
    h('div', null, h('h1', null, c.alias, c.nombre ? h('span', { class: 'sub', style: 'font-weight:450;margin-left:8px' }, c.nombre) : null),
      h('div', { class: 'acciones', style: 'margin-top:6px' }, chipEstado(c.estado, c.estado_texto), chipNeutro(c.tamano), chipNeutro(c.fase === 'fondeada' ? 'Fondeada' : 'Evaluación'), c.tipo === 'simulada' ? chipNeutro('Simulada') : null)),
    h('div', { class: 'acciones' }, h('button', { class: 'boton', type: 'button', onclick: () => formCuenta({ alias: c.alias, previo: c.config }) }, 'Editar'))));
  cuerpo.append(h('div', { class: 'cuadricula kpis compactos', style: 'margin-top:12px' },
    tile('Saldo estimado', usd(c.saldo), c.ultimo_cierre_dia ? `Cierre del ${diaCorto(c.ultimo_cierre_dia)}: ${usd(c.saldo_ultimo_cierre)}${c.bot_ops_suman ? ` · bot ${usd(c.bot_desde_cierre, { signo: true })}` : ''}` : `Inicial ${usd(c.saldo_inicial)}${c.bot_ops_suman ? ` · bot ${usd(c.bot_desde_cierre, { signo: true })}` : ''}`),
    tile(c.objetivo ? 'Objetivo' : 'Ganancia', usd(c.ganancia, { signo: true }), c.objetivo ? `de ${usd(c.objetivo)}${c.falta ? ` · falta ${usd(c.falta)}` : ''}` : 'Cuenta fondeada: sin objetivo',
      c.objetivo ? medidor('Progreso', pct(clamp(c.progreso, 0, 9)), c.progreso, 'm-ok') : null),
    tile('Margen al límite', usd(c.margen), `Límite ${usd(c.mll_nivel)} · ${c.mll_origen}${c.mll_bloqueado ? ' · bloqueado' : ''}${c.bot_puede_abrir ? '' : ' · el bot no abriría'}`,
      medidor('De ' + usd(c.mll_monto), pct(c.margen_pct), c.margen_pct, claseMargen(c))),
    tile('Consistencia', c.consistencia != null ? pct(c.consistencia, 1) : '—', c.consistencia != null ? `Mejor día ${usd(c.mejor_dia)} · tope ${pct(c.consistencia_max)}` : (c.mejor_dia != null ? `Mejor día ${usd(c.mejor_dia)}` : 'Se calcula con los cierres diarios cargados'),
      c.consistencia != null && c.consistencia_max ? medidor('Del total', c.consistencia_ok ? 'dentro del tope' : 'pasa el tope', c.consistencia, c.consistencia_ok ? 'm-ok' : 'm-atencion', c.consistencia_max) : null),
    c.dll ? tile('Límite del día (DLL)', usd(c.dll_margen), `Hoy el bot lleva ${usd(c.pnl_hoy_bot, { signo: true })} de ${usd(c.dll)}`) : null));
  cuerpo.append(h('section', { class: 'seccion' }, titulo('Saldo, objetivo y límite'),
    h('div', { class: 'tarjeta' }, corredor(c, { alto: 280 }),
      h('div', { class: 'leyenda' }, h('span', null, h('i', { class: 'linea', style: 'background:var(--s1)' }), 'Saldo'), h('span', null, h('i', { class: 'linea', style: 'background:var(--critico)' }), 'Límite (MLL)'),
        c.objetivo ? h('span', null, h('i', { class: 'linea', style: 'background:var(--ink2)' }), 'Objetivo') : null))));
  // cierres + operaciones
  const hoyNy = r.estado.ahora_ny ? r.estado.ahora_ny.slice(0, 10) : new Date().toISOString().slice(0, 10);
  const inDia = h('input', { type: 'date', value: c.falta_cierre || c.ultimo_cierre_dia || hoyNy, 'aria-label': 'Fecha del cierre', required: true });
  const inSaldo = h('input', { type: 'number', step: '0.01', placeholder: 'Saldo al cierre', 'aria-label': 'Saldo de cierre', required: true, style: 'width:140px' });
  const form = h('form', { class: 'cierre-form', onsubmit: (ev) => { ev.preventDefault(); accion(() => api.put(`/api/cuentas/${encodeURIComponent(c.alias)}/cierres/${inDia.value}`, { saldo: Number(inSaldo.value) })); } },
    h('label', null, 'Día', inDia), h('label', null, 'Saldo al cierre (USD)', inSaldo), h('button', { class: 'boton primario', type: 'submit' }, 'Cargar cierre'));
  const cierres = c.cierres.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
    h('thead', null, h('tr', null, h('th', null, 'Día'), h('th', { class: 'num' }, 'Saldo'), h('th', { class: 'num' }, 'Día'), h('th', null, 'Fuente'), h('th', null, ''))),
    h('tbody', null, [...c.cierres].reverse().slice(0, 15).map((x) => h('tr', null, h('td', null, diaLargo(x.dia)), h('td', { class: 'num' }, usd(x.saldo)),
      h('td', { class: `num ${gd[x.dia] > 0 ? 'gana' : (gd[x.dia] < 0 ? 'pierde' : '')}` }, gd[x.dia] != null ? usd(gd[x.dia], { signo: true }) : '—'),
      h('td', null, x.fuente === 'guardia' ? 'Guardia' : 'Manual'),
      h('td', null, x.fuente === 'manual' ? h('button', { class: 'boton chico peligro', type: 'button', 'aria-label': `Quitar el cierre del ${x.dia}`, onclick: () => accion(() => api.del(`/api/cuentas/${encodeURIComponent(c.alias)}/cierres/${x.dia}`)) }, 'Quitar') : null)))))) : vacio('Sin cierres cargados.');
  cuerpo.append(h('div', { class: 'cuadricula dos-col seccion' },
    h('section', { class: 'tarjeta' }, titulo('Cierres del día', h('span', { class: 'sub' }, 'Saldo de la cuenta al cierre (17:00 Nueva York)')), form, cierres),
    h('section', { class: 'tarjeta' }, titulo('Operaciones del bot en esta cuenta'), tablaOps(c.operaciones.slice(0, 10), { cuenta: false, compacta: true }))));
  cuerpo.append(h('details', { class: 'reglas' }, h('summary', null, 'Cómo se calcula'), h('ul', null,
    h('li', null, 'Saldo estimado = último cierre cargado + operaciones del bot cerradas después de ese cierre' + (c.usar_bot ? ` (desde el ${diaLargo(c.bot_desde)})` : ' (sumar el bot está desactivado)') + '. Lo que operás a mano entra cuando cargás el cierre del día.'),
    h('li', null, 'Límite (MLL): sube con el mayor saldo de cierre y se bloquea en el saldo inicial + 100 (50K: 50.100; 25K: 25.100). Un nivel cargado a mano vale hasta que un cierre posterior lo supere.'),
    h('li', null, 'Consistencia: mejor día ÷ ganancia total, tiene que quedar dentro del tope de la cuenta. Si el mejor día es grande, la ganancia que hace falta para pasar sube.'),
    h('li', null, `El bot solo abre si el margen es al menos 1,2 × el riesgo de su plan (${usd(c.margen_minimo_bot)} para ${c.tamano}).`))));
  return h('div', { class: 'maestro' }, lista, cuerpo);
}

// ---------- BOT ----------
function vistaBot(b, r) {
  const raiz = h('div');
  const real = r.bot_real;
  const nt = r.estado.nt_abierto;
  raiz.append(h('div', { class: 'cuadricula kpis' },
    (() => { const sv = senalVista(b.hoy, r); return tile(sv.etiqueta === 'Bot hoy' ? 'Hoy' : sv.etiqueta, sv.texto, b.hoy ? `${diaCorto(b.hoy.fecha)} · ${b.hoy.instrumento.replace('_', ' ')}${b.hoy.u_ticks ? ` · U ${num(b.hoy.u_ticks)} ticks` : ''}${sv.nota ? ' · ' + sv.nota : ''}` : 'No hay señales registradas'); })(),
    tile('Último registro', hace(b.antiguedad_s), b.ultimo_registro ? `${horaLocal(b.ultimo_registro)} · ${nt === null ? 'NinjaTrader: sin dato' : (nt ? 'NinjaTrader abierto' : 'NinjaTrader cerrado')}` : 'Sin archivos del bot'),
    tile('Operaciones reales', String(real.n), real.n ? `${usd(real.neto, { signo: true })} · acierto ${pct(real.acierto)}` : 'Todavía sin órdenes reales')));
  // resultado por día
  const tieneDias = (o) => Object.values(b.por_dia[o] || {}).some((d) => d.length);
  const conDatos = ['real', 'ensayo', 'sombra', 'historia'].filter(tieneDias);
  if (!est.origenBot || !(est.origenBot in b.por_dia)) est.origenBot = conDatos[0] || 'real';
  // un plan a la vez: la misma señal simulada existe con cada plan y sumarlos duplicaría el resultado
  const porPlan = b.por_dia[est.origenBot] || {};
  const planes = Object.keys(porPlan).sort((x, y) => porPlan[y].length - porPlan[x].length || x.localeCompare(y));
  if (!planes.includes(est.planBot)) est.planBot = planes[0] || '';
  const dias = porPlan[est.planBot] || [];
  const seg = h('div', { class: 'segmentado', role: 'group', 'aria-label': 'Origen de las operaciones' }, ['real', 'ensayo', 'sombra', 'historia'].map((o) =>
    h('button', { type: 'button', 'aria-pressed': String(o === est.origenBot), title: ORIGEN_LARGO[o], onclick: () => { est.origenBot = o; cargar(true); } }, ORIGEN[o])));
  const totalDias = dias.reduce((a, d) => a + d.neto, 0);
  const segPlan = planes.length > 1 ? h('div', { class: 'segmentado', role: 'group', 'aria-label': 'Plan de riesgo' }, planes.map((p) =>
    h('button', { type: 'button', 'aria-pressed': String(p === est.planBot), title: 'Cada plan es un tamaño de riesgo distinto', onclick: () => { est.planBot = p; cargar(true); } }, p || 'sin plan'))) : null;
  raiz.append(h('section', { class: 'seccion' }, titulo('Resultado por día', h('div', { class: 'acciones' }, segPlan, seg)),
    h('div', { class: 'tarjeta' }, barrasDia(dias),
      dias.length ? h('div', { class: 'leyenda' }, h('span', null, h('i', { style: 'background:var(--s1)' }), 'Ganó'), h('span', null, h('i', { style: 'background:var(--s8)' }), 'Perdió'), h('span', null, `Total ${usd(totalDias, { signo: true })} en ${dias.length} día${dias.length === 1 ? '' : 's'}`)) : null)));
  // resultados por origen/plan/setup
  const filasRes = b.resumen.filter((x) => x.n > 0);
  const ocultas = b.resumen.length - filasRes.length;
  raiz.append(h('section', { class: 'seccion' }, titulo('Resultados por origen'),
    h('div', { class: 'tarjeta' }, filasRes.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
      h('thead', null, h('tr', null, ['Origen', 'Plan', 'Setup'].map((t) => h('th', null, t)), ['Op.', 'Acierto', 'Neto', 'Caída máx.', 'Factor', 'Esperanza'].map((t) => h('th', { class: 'num' }, t)))),
      h('tbody', null, filasRes.map((x) => h('tr', null, h('td', null, chipOrigen(x.origen)), h('td', null, x.plan || '—'), h('td', null, x.setup.replace('-v1', '')),
        h('td', { class: 'num' }, x.n), h('td', { class: 'num' }, x.n ? pct(x.acierto) : '—'),
        h('td', { class: `num ${x.neto > 0 ? 'gana' : (x.neto < 0 ? 'pierde' : '')}` }, x.n ? usd(x.neto, { signo: true }) : '—'),
        h('td', { class: 'num' }, x.n ? usd(x.caida_max) : '—'), h('td', { class: 'num' }, x.factor_ganancia != null ? num(x.factor_ganancia, 2) : '—'),
        h('td', { class: 'num' }, x.esperanza != null ? usd(x.esperanza, { signo: true }) : '—')))))) : vacio('Sin datos del bot.'),
    ocultas ? h('div', { class: 'sub', style: 'margin-top:8px' }, `${ocultas} combinación${ocultas === 1 ? '' : 'es'} sin operaciones cerradas no se muestra${ocultas === 1 ? '' : 'n'}.`) : null,
    h('details', { class: 'reglas' }, h('summary', null, '¿Qué es cada origen?'), h('ul', null, Object.keys(ORIGEN_LARGO).map((o) => h('li', null, ORIGEN_LARGO[o])))))));
  // instancias
  raiz.append(h('section', { class: 'seccion' }, titulo('Instancias del bot'),
    h('div', { class: 'tarjeta' }, b.instancias.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
      h('thead', null, h('tr', null, ['Instancia', 'Origen', 'Modo', 'Plan', 'Versión'].map((t) => h('th', null, t)), ['Filas', 'Cerradas', 'Neto'].map((t) => h('th', { class: 'num' }, t)), h('th', null, 'Última fecha'))),
      h('tbody', null, b.instancias.map((i) => h('tr', { title: i.ultima_nota || '' }, h('td', null, h('b', null, i.nombre)), h('td', null, chipOrigen(i.origen)),
        h('td', null, i.modo === 'TIEMPO_REAL' ? 'Tiempo real' : (i.modo === 'HISTORICO' ? 'Historia' : i.modo)), h('td', null, i.plan || '—'), h('td', null, i.bot || '—'),
        h('td', { class: 'num' }, i.filas), h('td', { class: 'num' }, i.cerradas), h('td', { class: `num ${i.neto > 0 ? 'gana' : (i.neto < 0 ? 'pierde' : '')}` }, i.cerradas ? usd(i.neto, { signo: true }) : '—'),
        h('td', null, diaCorto(i.ultima_fecha))))))) : vacio('Sin instancias registradas.'))));
  // señales + bloqueos + en curso
  raiz.append(h('div', { class: 'cuadricula dos-col seccion' },
    h('section', { class: 'tarjeta' }, titulo('Señales H2 por día'), b.senales.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
      h('thead', null, h('tr', null, h('th', null, 'Día'), h('th', null, 'Qué pasó'), h('th', { class: 'num' }, 'U (ticks)'), h('th', { class: 'num' }, 'VAH'), h('th', { class: 'num' }, 'VAL'))),
      h('tbody', null, b.senales.map((x) => h('tr', { title: x.nota || '' }, h('td', null, diaCorto(x.fecha)), h('td', null, x.texto), h('td', { class: 'num' }, x.u_ticks != null ? num(x.u_ticks) : '—'),
        h('td', { class: 'num' }, x.vah != null ? num(x.vah, 2) : '—'), h('td', { class: 'num' }, x.val != null ? num(x.val, 2) : '—')))))) : vacio('Sin señales.')),
    h('section', { class: 'tarjeta' }, titulo('Por qué no abrió'), b.bloqueos.length ? h('div', { class: 'alertas' }, b.bloqueos.map((x) =>
      h('div', { class: 'alerta info' }, icono('info'), h('span', null, h('b', null, `${x.cuenta} · ${diaCorto(x.fecha)} `), x.nota || 'sin detalle')))) : vacio('Ningún bloqueo registrado.'),
      b.en_curso.length ? h('div', { style: 'margin-top:14px' }, h('div', { class: 'sub', style: 'margin-bottom:6px' }, 'Órdenes o posiciones sin cierre registrado:'),
        h('div', { class: 'acciones' }, b.en_curso.map((x) => h('span', { class: 'chip', title: `${x.cuenta} · ${x.setup} · ${x.fecha}` }, h('span', { class: `pt ${x.origen}` }), `${x.cuenta} ${diaCorto(x.fecha)} · ${x.estado === 'abierta' ? 'abierta' : 'pendiente'}`)))) : null)));
  return raiz;
}

// ---------- OPERACIONES ----------
function aplicarPreset(p, hoyNy) {
  const f = est.filtros;
  f.preset = p;
  const d = new Date(hoyNy + 'T00:00:00Z');
  const menos = (n) => { const x = new Date(d); x.setUTCDate(x.getUTCDate() - n); return x.toISOString().slice(0, 10); };
  if (p === 'hoy') { f.desde = hoyNy; f.hasta = ''; } else if (p === '7') { f.desde = menos(6); f.hasta = ''; } else if (p === '30') { f.desde = menos(29); f.hasta = ''; } else { f.desde = ''; f.hasta = ''; }
}
function vistaOperaciones(o, r) {
  const f = est.filtros;
  const hoyNy = r.estado.ahora_ny.slice(0, 10);
  const sel = (nombre, valor, opciones, etiquetaTodos) => h('select', { 'aria-label': nombre, onchange: (ev) => { f[nombre.toLowerCase()] = ev.target.value; cargar(true); } },
    h('option', { value: '' }, etiquetaTodos), opciones.map(([v, t]) => h('option', { value: v, selected: v === valor ? true : null }, t)));
  const filtros = h('div', { class: 'filtros' },
    h('label', null, 'Rango', h('div', { class: 'segmentado', role: 'group', 'aria-label': 'Rango de fechas' }, [['hoy', 'Hoy'], ['7', '7 días'], ['30', '30 días'], ['todo', 'Todo']].map(([p, t]) =>
      h('button', { type: 'button', 'aria-pressed': String(f.preset === p), onclick: () => { aplicarPreset(p, hoyNy); cargar(true); } }, t)))),
    h('label', null, 'Cuenta', sel('Cuenta', f.cuenta, o.cuentas.map((c) => [c, c]), 'Todas')),
    h('label', null, 'Setup', sel('Setup', f.setup, o.setups.map((c) => [c, c.replace('-v1', '')]), 'Todos')),
    h('label', null, 'Origen', sel('Origen', f.origen, Object.entries(ORIGEN), 'Todos')),
    h('label', null, 'Estado', sel('Estado', f.estado, [['cerrada', 'Cerradas'], ['abierta', 'Abiertas'], ['pendiente', 'Pendientes'], ['cancelada', 'Canceladas'], ['bloqueada', 'Bloqueadas'], ['sin_operar', 'Sin operar']], 'Todos')),
    h('a', { class: 'boton', href: '/api/operaciones.csv' + q({ cuenta: f.cuenta, setup: f.setup, origen: f.origen, estado: f.estado, desde: f.desde, hasta: f.hasta }), download: 'operaciones_bot.csv' }, 'Descargar CSV'));
  const e = o.estadisticas;
  return h('div', null, filtros, h('div', { class: 'tarjeta' }, h('div', { class: 'sub', style: 'margin-bottom:8px' },
    `${o.total} fila${o.total === 1 ? '' : 's'}` + (e.n ? ` · ${e.n} cerradas · neto ${usd(e.neto, { signo: true })} · acierto ${pct(e.acierto)}` : '') + (o.total > o.filas.length ? ` · se muestran las últimas ${o.filas.length}` : '') + ' · hora en Buenos Aires (pasá el mouse para ver la de Nueva York)'),
    tablaOps(o.filas)));
}

// ---------- DATOS ----------
function vistaDatos(d, r) {
  const raiz = h('div');
  raiz.append(h('div', { class: 'cuadricula dos-col' },
    h('section', { class: 'tarjeta' }, titulo('Archivos del bot'),
      d.operaciones.length + d.senales.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
        h('thead', null, h('tr', null, h('th', null, 'Archivo'), h('th', { class: 'num' }, 'Filas'), h('th', null, 'Modificado'))),
        h('tbody', null, [...d.operaciones, ...d.senales].map((x) => h('tr', null, h('td', { class: 'corto', title: x.archivo }, x.archivo.replace(/^bot_h2_/, '')), h('td', { class: 'num' }, x.filas), h('td', null, `${horaLocal(x.mtime)} · ${hace(x.antiguedad_s)}`)))))) : vacio('No hay archivos del bot en evidencia\\.'),
      h('div', { class: 'sub', style: 'margin-top:8px' }, d.carpeta_evidencia_ok ? `Carpeta: ${d.carpeta_evidencia}` : `No existe la carpeta ${d.carpeta_evidencia}`)),
    h('section', { class: 'tarjeta' }, titulo('Cierres de la guardia'),
      d.libros_guardia.length ? h('div', { class: 'tabla-wrap' }, h('table', null,
        h('thead', null, h('tr', null, h('th', null, 'Código'), h('th', { class: 'num' }, 'Días'), h('th', null, 'Último cierre'), h('th', null, 'Cuenta del panel'))),
        h('tbody', null, d.libros_guardia.map((l) => h('tr', null, h('td', null, l.codigo), h('td', { class: 'num' }, l.dias), h('td', null, l.ultimo_dia ? `${diaCorto(l.ultimo_dia)} · ${usd(l.ultimo_saldo)}` : '—'),
          h('td', null, h('select', { 'aria-label': `Cuenta para el código ${l.codigo}`, onchange: (ev) => asignarGuardia(l, ev.target.value, r) },
            h('option', { value: '' }, 'Sin asignar'), r.cuentas.map((c) => h('option', { value: c.alias, selected: c.alias === l.alias ? true : null }, c.alias))))))))) :
        vacio(d.carpeta_guardia_ok ? 'La guardia todavía no escribió cierres.' : 'No se encontró la carpeta de la guardia en Documentos\\NinjaTrader 8\\MNQAMT.'),
      h('div', { class: 'sub', style: 'margin-top:8px' }, 'El código lo calcula la guardia a partir de la cuenta (no es el número de cuenta). Asignalo a la cuenta que corresponda para que sus cierres se carguen solos.'))));
  if (d.descubiertos.length || d.ignorados.length) {
    raiz.append(h('section', { class: 'seccion' }, titulo('Nombres de cuenta que escribió el bot'), h('div', { class: 'tarjeta' },
      d.descubiertos.length ? h('div', { class: 'acciones' }, d.descubiertos.map((x) => h('span', { class: 'acciones' }, chipNeutro(`${x.alias} · ${x.tamano} · ${x.filas} fila${x.filas === 1 ? '' : 's'}`),
        h('button', { class: 'boton chico', type: 'button', onclick: () => formCuenta({ alias: x.alias, sugerencia: x }) }, 'Agregar'),
        h('button', { class: 'boton chico', type: 'button', onclick: () => accion(() => api.post('/api/ignorados/' + encodeURIComponent(x.alias))) }, 'Ignorar')))) : h('div', { class: 'sub' }, 'No hay nombres sin cargar.'),
      d.ignorados.length ? h('div', { style: 'margin-top:12px' }, h('div', { class: 'sub', style: 'margin-bottom:6px' }, 'Ignorados:'), h('div', { class: 'acciones' }, d.ignorados.map((a) => h('span', { class: 'acciones' }, chipNeutro(a),
        h('button', { class: 'boton chico', type: 'button', onclick: () => accion(() => api.del('/api/ignorados/' + encodeURIComponent(a))) }, 'Volver a mostrar'))))) : null)));
  }
  raiz.append(h('section', { class: 'seccion' }, titulo('Qué ve y qué no ve este panel'), h('div', { class: 'tarjeta' }, h('ul', { style: 'margin:0;padding-left:18px;display:grid;gap:6px' },
    h('li', null, 'Lee lo que el bot y la guardia ya escriben (evidencia\\bot_h2_*.csv y los cierres de la guardia). No habla con NinjaTrader, no envía ni cambia órdenes y no lee archivos de conexión.'),
    h('li', null, 'Las operaciones manuales (Chart Trader) no llegan solas: se ven cuando cargás el saldo de cierre del día en cada cuenta.'),
    h('li', null, 'Solo las operaciones con origen «Tiempo real» o «Ensayo», cerradas y de la cuenta, suman al saldo estimado, y solo desde la fecha que elijas al cargar la cuenta.'),
    h('li', null, 'Las horas se muestran en Buenos Aires; el bot trabaja en hora de Nueva York (pasá el mouse sobre una fila para verla).'),
    h('li', null, `Solo escucha en esta PC (127.0.0.1). Versión del panel ${r.estado.version}. La API está documentada en `, h('a', { href: '/api/docs' }, '/api/docs'), '.')))));
  return raiz;
}
function asignarGuardia(libro, alias, r) {
  accion(async () => {
    for (const c of r.cuentas) if (c.guardia === libro.codigo && c.alias !== alias) await api.put('/api/cuentas/' + encodeURIComponent(c.alias), { guardia: null });
    if (alias) await api.put('/api/cuentas/' + encodeURIComponent(alias), { guardia: libro.codigo });
  });
}

// ---------- formulario de cuenta ----------
function formCuenta({ alias = '', previo = null, sugerencia = null }) {
  const dlg = $('#dlg-cuenta');
  const edit = !!previo;
  const p = previo || {};
  const hoyNy = est.resumen && est.resumen.estado.ahora_ny ? est.resumen.estado.ahora_ny.slice(0, 10) : new Date().toISOString().slice(0, 10);
  const libros = est.resumen ? est.resumen.fuentes.libros_guardia : [];
  const val = (v) => (v === null || v === undefined ? '' : String(v));
  const campo = (id, etiqueta, attrs, ayuda, ancho) => h('label', { class: ancho ? 'ancho' : null }, etiqueta, h('input', { id, ...attrs }), ayuda ? h('span', { class: 'ayuda' }, ayuda) : null);
  const selTam = h('select', { id: 'f-tamano' }, ['25K', '50K'].map((t) => h('option', { value: t, selected: (p.tamano || (sugerencia && sugerencia.tamano) || '50K') === t ? true : null }, t)));
  const err = h('div', { class: 'dlg-error', role: 'alert' });
  const inAlias = h('input', { id: 'f-alias', value: alias, readonly: edit ? true : null, maxlength: '32', required: true, placeholder: 'Ej. 50K-A', autocomplete: 'off' });
  const chk = (id, etiqueta, v) => h('label', { class: 'chk' }, h('input', { id, type: 'checkbox', checked: v ? true : null }), etiqueta);
  const cuerpo = h('div', { class: 'dlg-cuerpo' },
    h('label', null, 'Alias de la cuenta', inAlias, h('span', { class: 'ayuda' }, 'El mismo que usa el bot (nunca el número de cuenta).')),
    h('label', null, 'Nombre (opcional)', h('input', { id: 'f-nombre', value: val(p.nombre), maxlength: '40' })),
    h('label', null, 'Tamaño', selTam),
    h('label', null, 'Fase', h('select', { id: 'f-fase' }, [['evaluacion', 'Evaluación'], ['fondeada', 'Fondeada']].map(([v, t]) => h('option', { value: v, selected: (p.fase || 'evaluacion') === v ? true : null }, t)))),
    h('label', null, 'Tipo', h('select', { id: 'f-tipo' }, [['real', 'Real'], ['simulada', 'Simulada']].map(([v, t]) => h('option', { value: v, selected: (p.tipo || 'real') === v ? true : null }, t)))),
    campo('f-inicial', 'Saldo inicial (USD)', { type: 'number', step: '0.01', value: val(p.saldo_inicial), placeholder: 'según tamaño' }),
    campo('f-objetivo', 'Objetivo de ganancia (USD)', { type: 'number', step: '0.01', value: val(p.objetivo), placeholder: 'según tamaño' }),
    campo('f-mllmonto', 'Monto del límite (MLL)', { type: 'number', step: '0.01', value: val(p.mll_monto), placeholder: 'según tamaño' }),
    campo('f-mllnivel', 'Nivel actual del límite (opcional)', { type: 'number', step: '0.01', value: val(p.mll_nivel), placeholder: 'ej. 48997' }, 'Es un saldo (no una distancia): el que muestra Lucid como límite de pérdida.'),
    campo('f-mllnivel-dia', 'Nivel leído al cierre del', { type: 'date', value: val(p.mll_nivel_dia) || hoyNy }),
    campo('f-dll', 'Límite del día, DLL (opcional)', { type: 'number', step: '0.01', value: val(p.dll) }),
    campo('f-cons', 'Tope de consistencia (%)', { type: 'number', step: '1', min: '0', max: '100', value: val(p.consistencia ?? 50) }),
    h('label', { class: 'ancho' }, 'Cierres automáticos de la guardia (opcional)', h('select', { id: 'f-guardia' }, h('option', { value: '' }, 'Ninguno'),
      libros.map((l) => h('option', { value: l.codigo, selected: p.guardia === l.codigo ? true : null }, `${l.codigo} · ${l.dias} días · último ${l.ultimo_dia ? diaCorto(l.ultimo_dia) : '—'}`)))),
    chk('f-usarbot', 'Sumar al saldo las operaciones del bot de esta cuenta', p.usar_bot ?? true),
    campo('f-botdesde', 'Contar al bot desde', { type: 'date', value: val(p.bot_desde) || hoyNy }, 'Lo anterior no suma (evita contar ensayos viejos).'),
    chk('f-activa', 'Cuenta activa', p.activa ?? true),
    h('label', { class: 'ancho' }, 'Notas', h('input', { id: 'f-notas', value: val(p.notas), maxlength: '200' })),
    err);
  const num_ = (id) => { const v = $('#' + id).value.trim(); return v === '' ? null : Number(v.replace(',', '.')); };
  const guardar = async () => {
    err.textContent = '';
    const a = inAlias.value.trim();
    if (!a) { err.textContent = 'Falta el alias.'; return; }
    const cuerpoReq = { nombre: $('#f-nombre').value, tamano: $('#f-tamano').value, fase: $('#f-fase').value, tipo: $('#f-tipo').value, saldo_inicial: num_('f-inicial'),
      objetivo: num_('f-objetivo'), mll_monto: num_('f-mllmonto'), mll_nivel: num_('f-mllnivel'), mll_nivel_dia: num_('f-mllnivel') === null ? null : $('#f-mllnivel-dia').value,
      dll: num_('f-dll'), consistencia: num_('f-cons'), guardia: $('#f-guardia').value || null, usar_bot: $('#f-usarbot').checked, bot_desde: $('#f-botdesde').value || null,
      activa: $('#f-activa').checked, notas: $('#f-notas').value };
    try { await api.put('/api/cuentas/' + encodeURIComponent(a), cuerpoReq); dlg.close(); location.hash = '#/cuentas/' + encodeURIComponent(a); await cargar(true); } catch (e) { err.textContent = e.message; }
  };
  const borrar = async () => {
    if (!confirm(`¿Quitar la cuenta ${alias} del panel? Se borran sus cierres cargados a mano (los datos del bot y de la guardia no se tocan).`)) return;
    try { await api.del('/api/cuentas/' + encodeURIComponent(alias)); dlg.close(); location.hash = '#/cuentas'; await cargar(true); } catch (e) { err.textContent = e.message; }
  };
  dlg.replaceChildren(
    h('div', { class: 'dlg-cab' }, h('h2', { id: 'dlg-titulo' }, edit ? `Editar ${alias}` : 'Agregar cuenta'), h('button', { class: 'icono-btn', type: 'button', 'aria-label': 'Cerrar', onclick: () => dlg.close() }, '✕')),
    cuerpo,
    h('div', { class: 'dlg-pie' }, edit ? h('button', { class: 'boton peligro', type: 'button', onclick: borrar }, 'Quitar cuenta') : h('span'),
      h('div', { class: 'acciones' }, h('button', { class: 'boton', type: 'button', onclick: () => dlg.close() }, 'Cancelar'), h('button', { class: 'boton primario', type: 'button', onclick: guardar }, 'Guardar'))));
  dlg.showModal();
  (edit ? $('#f-nombre') : inAlias).focus();
}

// ---------- carga y ciclo ----------
async function accion(f) {
  try { await f(); await cargar(true); } catch (e) { mostrarError(e.message); }
}
let tError = null;
function mostrarError(msg) {
  est.error = msg;
  $('#banda').replaceChildren(h('div', { class: 'banda-error', role: 'alert' }, msg));
  clearTimeout(tError);
  tError = setTimeout(() => { est.error = null; pintarBanda(); }, 8000);
}
function pintarBanda() {
  const r = est.resumen;
  const kids = [];
  if (r && r.estado.sintetico) kids.push(h('div', { class: 'banda-prueba' }, 'DATOS DE PRUEBA (sintéticos): no son tus cuentas'));
  if (est.error) kids.push(h('div', { class: 'banda-error', role: 'alert' }, est.error));
  $('#banda').replaceChildren(...kids);
}
function ruta() {
  const [t, a] = (location.hash || '#/resumen').slice(2).split('/');
  return { tab: TABS.some((x) => x[0] === t) ? t : 'resumen', arg: a ? decodeURIComponent(a) : null };
}
function pintarCabecera(r, fallo) {
  const { tab } = ruta();
  $('#tabs').replaceChildren(...TABS.map(([id, t]) => h('button', { class: 'tab', type: 'button', role: 'tab', 'aria-selected': String(id === tab), onclick: () => { location.hash = '#/' + id; } }, t)));
  const nt = r ? r.estado.nt_abierto : null;
  const hora_ = new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  $('#estado-barra').replaceChildren(
    fallo ? h('span', { class: 'chip critico' }, icono('critico'), 'Sin conexión con el panel') : h('span', null, h('span', { class: 'punto ok' }), ' ', `Actualizado ${hora_}`),
    r ? h('span', { title: 'Si NinjaTrader está cerrado, el bot no escribe datos nuevos' }, h('span', { class: `punto ${nt === null ? '' : (nt ? 'ok' : 'aviso')}` }), ' ', nt === null ? 'NT: sin dato' : (nt ? 'NT abierto' : 'NT cerrado')) : null,
    r ? h('span', null, `Bot: ${hace(r.bot.antiguedad_s)}`) : null);
  pintarBanda();
}
const editando = () => { const a = document.activeElement; return !!a && $('#main').contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && a.type !== 'checkbox'; };

let cargandoAhora = false, primera = true, pendiente = null;
async function cargar(forzar = false) {
  // Si ya hay una carga en curso (p. ej. el refresco de 15 s) no se pierde el pedido: se repite al terminar (un pedido forzado manda sobre uno que no lo es)
  if (cargandoAhora) { pendiente = pendiente === true || forzar; return; }
  cargandoAhora = true;
  const main = $('#main');
  const { tab, arg } = ruta();
  if (forzar && !primera) main.classList.add('cargando');
  try {
    let r, extra = null, destino = arg;
    try {
      r = await api.get('/api/resumen');
      if (tab === 'resumen') extra = await api.get('/api/operaciones?limite=8');
      else if (tab === 'bot') extra = await api.get('/api/bot');
      else if (tab === 'operaciones') extra = await api.get('/api/operaciones' + q({ ...est.filtros, preset: '' }));
      else if (tab === 'datos') extra = await api.get('/api/fuentes');
      else if (tab === 'cuentas') {
        destino = arg && r.cuentas.some((c) => c.alias === arg) ? arg : (r.cuentas[0] ? r.cuentas[0].alias : null);
        if (destino) extra = await api.get('/api/cuentas/' + encodeURIComponent(destino));
      }
    } catch (e) {  // falló el pedido al servidor: se deja lo que había en pantalla
      pintarCabecera(est.resumen, true);
      if (primera) main.replaceChildren(vacio(e.message));
      return;
    }
    est.resumen = r;
    pintarCabecera(r, false);
    const clave = JSON.stringify([tab, destino, extra, r.cuentas, r.alertas, r.bot.hoy, r.bot.ultimo_registro, r.bot.instancias, r.fuentes, r.bot_real, est.origenBot, est.planBot]);
    if (forzar || clave !== est.clave) {
      if (!forzar && editando()) return;
      est.clave = clave;
      try {
        let vista;
        if (tab === 'resumen') vista = vistaResumen(r, extra);
        else if (tab === 'cuentas') vista = vistaCuentas(r, extra);
        else if (tab === 'bot') vista = vistaBot(extra, r);
        else if (tab === 'operaciones') vista = vistaOperaciones(extra, r);
        else vista = vistaDatos(extra, r);
        main.replaceChildren(vista);
      } catch (e) {  // error al dibujar: se dice cuál, no se disfraza de falta de conexión
        console.error(e);
        est.clave = '';
        main.replaceChildren(vacio('No se pudo mostrar esta vista: ' + e.message));
      }
    }
    primera = false;
  } finally {
    main.classList.remove('cargando');
    cargandoAhora = false;
    if (pendiente !== null) { const f = pendiente; pendiente = null; cargar(f); }
  }
}

// ---------- arranque ----------
const temaGuardado = localStorage.getItem('mnq-tema');
if (temaGuardado) document.documentElement.dataset.tema = temaGuardado;
$('#tema').addEventListener('click', () => {
  const oscuroSistema = matchMedia('(prefers-color-scheme: dark)').matches;
  const actual = document.documentElement.dataset.tema || (oscuroSistema ? 'oscuro' : 'claro');
  const nuevo = actual === 'oscuro' ? 'claro' : 'oscuro';
  document.documentElement.dataset.tema = nuevo;
  localStorage.setItem('mnq-tema', nuevo);
});
window.addEventListener('hashchange', () => cargar(true));
setInterval(() => { if (!document.hidden) cargar(false); }, 15000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) cargar(false); });
cargar(true);
