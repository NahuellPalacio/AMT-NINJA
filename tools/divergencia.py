"""DIVERGENCIA (DIV-v1) — cuando el precio hace un máximo (o mínimo) nuevo de pivote en la RTH y el delta acumulado NO lo acompaña,
¿el precio revierte más que cuando el delta sí lo acompaña?

Medición de tasas: NO simula entradas, NO envía órdenes, NO usa plantillas, dólares ni cuentas, NO toca el bot. Ficha fijada ANTES
de ver desenlaces (README, sección «Divergencia — DIV-v1»). Cambiarla después de ver resultados es sobreajuste.

Días: RTH COMPLETO con segundos, día hábil anterior COMPLETO y del mismo contrato (como BARR-v1), MNQ 03-26, 06-26, 09-26 y 12-26,
  hasta LAST_DAY (muestra congelada). Un día entra solo si las barras de 1 segundo armadas con TODOS los ticks de su RTH
  [09:30:00, 16:00:00) son las del _segundos.csv (apertura, máximo, mínimo, cierre, volumen y operaciones de cada segundo).
CVD: desde las 09:30:00 ET, suma de (compras - ventas) de cada tick del disco de NinjaTrader con su cotización asociada
  (rafagas.tick_side: precio >= ask compra, <= bid venta, si no, sin lado = 0). Se evalúa al final de cada segundo.
Pivotes (principal P5): barras de 5 minutos de reloj de 09:30 a 15:30 ET. Alto = máximo estrictamente mayor que el de las 2 barras
  anteriores y las 2 siguientes (todas con operaciones); bajo, simétrico. Confirmado al cierre de la segunda barra siguiente (t0).
  Numerados por día y lado; H1 = el pivote inmediatamente anterior del mismo lado.
Clase de H2: H2 no pasa a H1 -> NO_NUEVO. Pasa (máximo más alto / mínimo más bajo) y el CVD, tomado al final del primer segundo en
  que cada barra tocó su extremo, no acompaña (alto: CVD(H2) < CVD(H1); bajo: CVD(H2) > CVD(H1)) -> DIVERGENCIA; si acompaña o
  empata -> CONFIRMACION. El primer pivote de cada lado: SIN_H1.
Desenlace: desde t0 y p0 (último precio antes de t0), barras de 1 segundo, 60 minutos y hasta las 15:55 ET, +/-2U (U = rango mediano
  de 1 minuto de la RTH anterior). REVIERTE si primero llega a 2U contra el pivote (alto: p0 - 2U; bajo: p0 + 2U); CONTINUA si
  primero llega a 2U a favor; los dos en el mismo segundo = AMBIGUO; ninguno = SIN_RESOLVER (los dos se excluyen y se cuentan).
Hipótesis primaria (sentido fijado): DIVERGENCIA revierte más que CONFIRMACION (los dos lados juntos).
Lectura: REVIERTE / (REVIERTE + CONTINUA), IC 95 % de Wilson, Fisher exacto bilateral. CONFIRMA solo si la diferencia va en el
  sentido fijado en al menos 3 de los 4 contratos y en el conjunto, cada grupo tiene >= 30 resueltos en el conjunto y el p del
  conjunto es < 0,05. Con menos de 30 en un grupo: MUESTRA INSUFICIENTE. Si no: NO VALIDADO.
Referencia: todos los pivotes (sin mirar el CVD) y todos los eventos (máximo o mínimo nuevo, sin mirar el CVD).
Secundario (solo descriptivo): pivotes de 1 minuto (3 barras a cada lado) y de 15 minutos (2); CVD al cierre de la barra; H2 - H1
  >= 1U; primeras dos horas (t0 antes de las 11:30 ET) contra el resto; cada lado; delta de las 5 últimas barras (la del pivote y
  las 4 anteriores) en lugar del acumulado. CVD desde las 18:00 ET: idéntico por construcción (ver README), no se calcula aparte.

Uso (python -I -X utf8; prioridad baja y pocos procesos: el usuario puede estar operando con NinjaTrader abierto):
  divergencia.py --self-test                                   (o --autoprueba) escenarios SINTÉTICOS y controles negativos
  divergencia.py --frecuencias --historia evidencia/historia_niveles.csv [--db <db\\tick>] [--dir evidencia] [--salida evidencia]
                 [--procesos 2] [--cache <carpeta>]
      Solo cobertura y frecuencias (pivotes, eventos, divergencias y confirmaciones): NO calcula desenlaces. -> divergencia_frecuencias.txt
  divergencia.py --historia evidencia/historia_niveles.csv [mismas opciones]
      El estudio: divergencia_resultados.txt, divergencia_eventos.csv, divergencia_resumen.csv, divergencia_verificacion.txt
  Reanudable: el CVD de cada día queda en <cache> (por defecto <salida>\\divergencia_cache, un .json.gz por día, con la firma de los
  archivos de ticks usados); una corrida cortada sigue desde el último día guardado.
"""
import bisect
import collections
import csv
import gzip
import hashlib
import json
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import bigtrades  # noqa: E402
import confirmacion as conf  # noqa: E402
import fase_b  # noqa: E402
import ncd_ticks  # noqa: E402
import rafagas  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "DIV-v1"
TICK = fase_b.TICK
SEC = ncd_ticks.SEC
CONTRACTS = ("MNQ_MAR26", "MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26")
LAST_DAY = "2026-12-04"                # último día COMPLETO al fijar la ficha: la muestra queda congelada
RTH_S = 6 * 3600 + 30 * 60             # 09:30:00 a 16:00:00 ET = 23.400 s
PIVOT_END_S = conf.LAST_S              # barras de pivote hasta las 15:30 ET
RACE_U, RACE_S, EXIT_S = conf.RACE_U, conf.RACE_S, conf.EXIT_S   # 2U, 60 minutos, 15:55 ET
MIN_N = fase_b.MIN_N                   # 30 resueltos por grupo en el conjunto
ALPHA = 0.05
MIN_DIR = 3                            # contratos con la diferencia en el sentido fijado
EARLY_S = 2 * 3600                     # primeras dos horas: t0 antes de las 11:30 ET
D_BARS = 5                             # secundario: delta de las últimas 5 barras
VARIANTS = (("P5", 300, 2), ("P1", 60, 3), ("P15", 900, 2))   # (nombre, barra en s, barras a cada lado)
MAIN = "P5"
GA, GB = "DIVERGENCIA", "CONFIRMACION"
RESOLVED = ("REVIERTE", "CONTINUA")
OUTCOME = {"RECHAZA": "REVIERTE", "ATRAVIESA": "CONTINUA", "AMBIGUO": "AMBIGUO", "SIN_RESOLVER": "SIN_RESOLVER"}
CACHE_V = 1


# ---------------------------------------------------------------- reglas (funciones puras, probadas en --self-test)
def in_sample(d, contract):
    """Día de la muestra de DIV-v1: uno de los cuatro contratos y hasta LAST_DAY."""
    return contract in CONTRACTS and d <= LAST_DAY


def add_net(net, rows, base):
    """Suma a net[s] (s = segundo desde base) compras - ventas de cada tick (lado = rafagas.tick_side; sin lado suma 0)."""
    n = len(net)
    for r in rows:
        s = (r[0] - base) // SEC
        if 0 <= s < n:
            sd = rafagas.tick_side(r[1], r[3], r[4])
            if sd == "A":
                net[s] += r[2]
            elif sd == "B":
                net[s] -= r[2]
    return net


def cumulative(net):
    """CVD al final de cada segundo: cum[s] = net[0] + ... + net[s]."""
    out, x = [], 0
    for v in net:
        x += v
        out.append(x)
    return out


def window_delta(cum, a, b):
    """Delta de los segundos [a, b] (inclusive)."""
    return cum[b] - (cum[a - 1] if a > 0 else 0)


def make_bars(secs, bar_s, end_s=PIVOT_END_S):
    """Barras de reloj de bar_s segundos en [0, end_s) desde barras de 1 segundo en orden (segundos.SBar). None = sin operaciones.
    sh / sl = primer segundo en que la barra tocó su máximo / mínimo."""
    bars = [None] * (end_s // bar_s)
    for b in secs:
        if b.s < 0 or b.s >= end_s:
            continue
        k = b.s // bar_s
        x = bars[k]
        if x is None:
            bars[k] = dict(k=k, h=b.h, l=b.l, sh=b.s, sl=b.s, c=b.c)
        else:
            if b.h > x["h"]:
                x["h"], x["sh"] = b.h, b.s
            if b.l < x["l"]:
                x["l"], x["sl"] = b.l, b.s
            x["c"] = b.c
    return bars


def find_pivots(bars, k, bar_s, strict=True):
    """Pivotes altos (side +1) y bajos (-1): extremo estrictamente más allá del de las k barras anteriores y las k siguientes, todas
    con operaciones. t0 = cierre de la k-ésima barra siguiente."""
    out = []
    for i in range(k, len(bars) - k):
        b = bars[i]
        nb = [bars[j] for j in range(i - k, i + k + 1) if j != i]
        if b is None or any(x is None for x in nb):
            continue
        for side in (+1, -1):
            v = b["h"] if side > 0 else b["l"]
            others = [x["h"] if side > 0 else x["l"] for x in nb]
            if all((side * (v - o) > 0) if strict else (side * (v - o) >= 0) for o in others):
                out.append(dict(side=side, k=i, precio=v, s_ext=b["sh"] if side > 0 else b["sl"], barra_s=i * bar_s,
                                s_cierre=(i + 1) * bar_s - 1, t0=(i + k + 1) * bar_s))
    return out


def classify_pair(side, p1, p2, c1, c2, tie_conf=True):
    """NO_NUEVO si H2 no pasa a H1; DIVERGENCIA si pasa y el delta no acompaña; CONFIRMACION si acompaña o empata."""
    if side * (p2 - p1) <= 0:
        return "NO_NUEVO"
    x = side * (c2 - c1)
    if x < 0 or (x == 0 and not tie_conf):
        return GA
    return GB


def candidates(pivs, cum, u, bar_s, at="s_ext", tie_conf=True):
    """Pivotes numerados por lado, cada uno con su H1 (el inmediatamente anterior del mismo lado) y sus clases:
    clase (CVD en el segundo del extremo), clase_cierre (CVD al cierre de la barra), clase_d5 (delta de las últimas 5 barras)."""
    out = []
    for side in (+1, -1):
        prev, n = None, 0
        for p in sorted((p for p in pivs if p["side"] == side), key=lambda p: p["k"]):
            n += 1
            e = dict(p, numero=n, cvd=cum[p[at]], cvd_cierre=cum[p["s_cierre"]],
                     d5=window_delta(cum, max(0, (p["k"] - D_BARS + 1) * bar_s), p["s_cierre"]), h1=prev)
            if prev is None:
                e.update(clase="SIN_H1", clase_cierre="SIN_H1", clase_d5="SIN_H1", dif=None, dif_1u=None)
            else:
                e["clase"] = classify_pair(side, prev["precio"], e["precio"], prev["cvd"], e["cvd"], tie_conf)
                e["clase_cierre"] = classify_pair(side, prev["precio"], e["precio"], prev["cvd_cierre"], e["cvd_cierre"], tie_conf)
                e["clase_d5"] = classify_pair(side, prev["precio"], e["precio"], prev["d5"], e["d5"], tie_conf)
                e["dif"] = side * (e["precio"] - prev["precio"])
                e["dif_1u"] = e["dif"] >= u
            e["tramo"] = "PRIMERAS_2H" if e["t0"] < EARLY_S else "RESTO"
            out.append(e)
            prev = e
    return out


def price_before(secs, starts, t0):
    """Último precio antes de t0: cierre del último segundo con operaciones anterior a t0 (el segundo t0 no cuenta)."""
    j = bisect.bisect_left(starts, t0)
    return secs[j - 1].c if j > 0 else None


def outcome(secs, starts, t0, p0, side, u):
    """Carrera de CONF-v1 desde t0 y p0 en el sentido de la reversión (alto: hacia abajo; bajo: hacia arriba)."""
    res, at = conf.race(secs, t0, p0, -side, u, starts=starts)
    return OUTCOME[res], at


def seconds_digest(sec_map, n=RTH_S):
    """(SHA-256, cantidad) de los segundos [0, n) con [o, h, l, c, volumen, operaciones], en orden."""
    h = hashlib.sha256()
    k = 0
    for s in sorted(x for x in sec_map if 0 <= x < n):
        h.update(("%d,%d,%d,%d,%d,%d,%d\n" % ((s,) + tuple(sec_map[s]))).encode())
        k += 1
    return h.hexdigest(), k


def merge_seconds(into, part):
    """Agrega barras de 1 segundo de otro archivo (en orden de archivo)."""
    for s, x in part.items():
        y = into.get(s)
        if y is None:
            into[s] = list(x)
        else:
            y[1], y[2], y[3], y[4], y[5] = max(y[1], x[1]), min(y[2], x[2]), x[3], y[4] + x[4], y[5] + x[5]
    return into


def verdict(rows, contracts=CONTRACTS, min_n=MIN_N, alpha=ALPHA, min_dir=MIN_DIR):
    """rows = {contrato | TODOS: ((revierte A, resueltos A), (revierte B, resueltos B), p)}; hipótesis: tasa A > tasa B."""
    (ka, na), (kb, nb), p = rows["TODOS"]
    if na < min_n or nb < min_n:
        return "MUESTRA INSUFICIENTE"
    if n_dir(rows, contracts) >= min_dir and ka * nb > kb * na and p is not None and p < alpha:
        return "CONFIRMA"
    return "NO VALIDADO"


def n_dir(rows, contracts=CONTRACTS):
    """Contratos donde la tasa A supera a la B (con resueltos en los dos grupos)."""
    return sum(1 for c in contracts if c in rows and rows[c][0][1] and rows[c][1][1] and rows[c][0][0] * rows[c][1][1] > rows[c][1][0] * rows[c][0][1])


# ---------------------------------------------------------------- ticks del disco (un proceso por día, con caché)
def tick_files(folder, fecha):
    base, end = bigtrades.nt_of_ny(fecha, 9, 30), bigtrades.nt_of_ny(fecha, 16, 0)
    return base, end, ncd_ticks.hour_files(folder, base, end)


def signature(files):
    out = []
    for path, exists in files:
        if exists:
            st = os.stat(path)
            out.append([os.path.basename(path), st.st_size, st.st_mtime_ns])
        else:
            out.append([os.path.basename(path), None, None])
    return out


def read_day(folder, fecha):
    """Ticks de la RTH [09:30, 16:00) de una fecha, archivo por archivo (sin guardarlos): CVD por segundo, barras de 1 segundo y
    totales. Lanza ncd_ticks.NcdError si un archivo no se puede interpretar."""
    base, end, files = tick_files(folder, fecha)
    used = collections.Counter()
    net = [0] * RTH_S
    secs = {}
    tot = dict(compras=0, ventas=0, sin_lado=0)
    nt = nonmono = 0
    for path, exists in files:
        tick, rows = ncd_ticks.read_file(path, used)
        if abs(tick - TICK) > 1e-12:
            raise ncd_ticks.NcdError(f"{os.path.basename(path)}: tamaño de tick {tick}")
        if any(rows[i][0] > rows[i + 1][0] for i in range(len(rows) - 1)):
            nonmono += 1
        sel = [r for r in rows if base <= r[0] < end]
        del rows
        nt += len(sel)
        merge_seconds(secs, conf.seconds_of(sel, base))
        for k, v in conf.flow_of(sel).items():
            tot[k] += v
        add_net(net, sel, base)
    info = dict(ticks=nt, archivos_leidos=len(files), no_monotonos=nonmono, codigo_centenas=sum(used[k] for k in ncd_ticks.BY_SECONDS_ONLY), **tot)
    return net, secs, info


def cache_path(cache_dir, fecha):
    return os.path.join(cache_dir, f"divergencia_{fecha}.json.gz")


def load_cache(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def tick_day(args):
    """(fecha, contrato, carpeta, archivo de caché) -> resumen del día (sin el CVD). Reusa la caché si la firma de los archivos coincide."""
    conf._low_priority()
    fecha, contrato, folder, cpath = args
    _, _, files = tick_files(folder, fecha)
    sig = signature(files)
    c = load_cache(cpath)
    if c is not None and c.get("v") == CACHE_V and c.get("firma") == sig:
        c.pop("net", None)
        c["reusado"] = True
        return c
    out = dict(v=CACHE_V, fecha=fecha, contrato=contrato, carpeta=os.path.basename(folder), firma=sig)
    missing = [s[0] for s in sig if s[1] is None]
    if missing:
        out.update(estado="SIN_TICKS", motivo="faltan archivos: " + ", ".join(missing))
    else:
        try:
            net, secs, info = read_day(folder, fecha)
            dg, nseg = seconds_digest(secs)
            out.update(estado="LEIDO", motivo="", digest=dg, nseg=nseg, flujo_ok=sum(net) == info["compras"] - info["ventas"], **info)
            out["net"] = net
        except ncd_ticks.NcdError as e:
            out.update(estado="SIN_TICKS", motivo=f"archivo no interpretable: {e}")
    tmp = cpath + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    os.replace(tmp, cpath)
    out.pop("net", None)
    out["reusado"] = False
    return out


def attach_ticks(days, db_root, cache_dir, procs, say=print):
    """Lee (o toma de la caché) los ticks de cada día evaluable. Devuelve {fecha: resumen}."""
    os.makedirs(cache_dir, exist_ok=True)
    tasks, info = [], {}
    for day in days:
        inst = bigtrades.db_instrument(day["contrato"])
        folder = os.path.join(db_root, inst) if inst else None
        if not folder or not os.path.isdir(folder):
            info[day["fecha"]] = dict(estado="SIN_TICKS", motivo=f"no hay carpeta de ticks para {day['contrato']}", reusado=False)
            continue
        tasks.append((day["fecha"], day["contrato"], folder, cache_path(cache_dir, day["fecha"])))
    say(f"   ticks del disco: {len(tasks)} días, {procs} procesos con prioridad baja (caché en {cache_dir})...")
    done = 0
    if procs > 1:
        import multiprocessing as mp
        with mp.Pool(procs) as pool:
            for res in pool.imap_unordered(tick_day, tasks):
                info[res["fecha"]] = res
                done += 1
                if done % 20 == 0:
                    say(f"      {done} de {len(tasks)} días")
    else:
        for t in tasks:
            res = tick_day(t)
            info[res["fecha"]] = res
            done += 1
            if done % 20 == 0:
                say(f"      {done} de {len(tasks)} días")
    return info


# ---------------------------------------------------------------- historia
def build_days(hist_path, say=print):
    rth = bigtrades.history_rows(hist_path)
    complete = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    days, skipped = [], 0
    for d in complete:
        r = rth[d]
        if not in_sample(d, r.get("contrato", "")):
            skipped += 1
            continue
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        rp = rth.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or fase_b.other_contract(r, rp):
            days.append(dict(fecha=d, contrato=r.get("contrato", ""), motivo="sin_referencia_del_mismo_contrato"))
        else:
            days.append(dict(fecha=d, contrato=r.get("contrato", ""), motivo="evaluable", ref=p))
    say(f"   sesiones COMPLETO con segundos: {len(complete)} | fuera de la muestra (otro contrato o después del {LAST_DAY}): {skipped}")
    return days, rth


def stream_seconds(path, wanted):
    """Genera (fecha, {segundo: [o, h, l, c, volumen, operaciones]}) de las fechas pedidas, fila por fila (filas del mismo segundo
    fusionadas en orden de archivo, como bigtrades.load_seconds). Las filas de una fecha tienen que estar juntas en el archivo."""
    done = set()
    cur_d, cur = None, None
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {n: i for i, n in enumerate(h)}
        i_td, i_ny, i_o, i_h, i_l, i_c, i_v, i_n = (ix[n] for n in ("trade_date", "ny", "apertura", "maximo", "minimo", "cierre", "volumen", "operaciones"))
        for row in r:
            d = row[i_td]
            if d != cur_d:
                if cur_d in wanted:
                    done.add(cur_d)
                    yield cur_d, cur
                if d in done:
                    raise RuntimeError(f"{os.path.basename(path)}: las filas de {d} no están juntas")
                cur_d, cur = d, {}
            if d not in wanted:
                continue
            ny = row[i_ny]
            s = int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - segundos.RTH0
            o, hi, lo, c = (round(float(row[i]) / TICK) for i in (i_o, i_h, i_l, i_c))
            b = cur.get(s)
            if b is None:
                cur[s] = [o, hi, lo, c, int(row[i_v]), int(row[i_n])]
            else:
                b[1], b[2], b[3] = max(b[1], hi), min(b[2], lo), c
                b[4] += int(row[i_v])
                b[5] += int(row[i_n])
    if cur_d in wanted:
        yield cur_d, cur


def sbars(d, sec_map):
    out = []
    for s in sorted(x for x in sec_map if 0 <= x < RTH_S):
        o, h, l, c = sec_map[s][:4]
        b = segundos.SBar()
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"{d} {bigtrades.hms(s)}", o, h, l, c
        out.append(b)
    return out


def compare_detail(folder, fecha, sec_map):
    """Solo si los resúmenes no coinciden: rearma los segundos con los ticks y cuenta segundos iguales y distintos."""
    _, mine, _ = read_day(folder, fecha)
    keys = {s for s in mine if 0 <= s < RTH_S} | {s for s in sec_map if 0 <= s < RTH_S}
    bad = sorted(s for s in keys if mine.get(s) != sec_map.get(s))
    return len(keys), len(keys) - len(bad), bad


def process_day(day, sec_map, cache, u, with_outcome):
    """Pivotes de las tres variantes con sus clases (y desenlaces si se piden). Devuelve las filas del día."""
    d = day["fecha"]
    secs = sbars(d, sec_map)
    starts = [b.s for b in secs]
    cum = cumulative(cache["net"])
    rows = []
    day["barras_vacias"] = {}
    for name, bar_s, k in VARIANTS:
        bars = make_bars(secs, bar_s)
        day["barras_vacias"][name] = sum(1 for b in bars if b is None)
        for e in candidates(find_pivots(bars, k, bar_s), cum, u, bar_s):
            e.update(variante=name, fecha=d, contrato=day["contrato"], u_ticks=u, p0=price_before(secs, starts, e["t0"]))
            if with_outcome:
                res, at = outcome(secs, starts, e["t0"], e["p0"], e["side"], u)
                e.update(desenlace=res, fin_ny=at.ny if at else "", seg_hasta=(at.s - e["t0"]) if at else "")
            rows.append(e)
    return rows


def build(hist_path, ev_dir, db_root, cache_dir, procs, with_outcome, say=print):
    days, rth = build_days(hist_path, say)
    ok = [x for x in days if x["motivo"] == "evaluable"]
    say(f"   leyendo minutos (U de ayer) de {len(ok)} días evaluables...")
    bar_files = {}
    for x in ok:
        bar_files.setdefault(rth[x["ref"]]["minutos"], set()).add(x["ref"])
    bars = {}
    for fname, ds in bar_files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    for x in ok:
        x["u_ticks"] = fase_b.unit_ticks(bars.get(x["ref"]) or [])
        if x["u_ticks"] is None:
            x["motivo"] = "sin_minutos_de_ayer"
    ok = [x for x in ok if x["motivo"] == "evaluable"]
    info = attach_ticks(ok, db_root, cache_dir, procs, say)
    for x in ok:
        x["tk"] = info[x["fecha"]]
    sec_files = {}
    for x in ok:
        if x["tk"]["estado"] == "LEIDO":
            sec_files.setdefault(rth[x["fecha"]]["segundos"], set()).add(x["fecha"])
        else:
            x["ticks"] = "SIN_TICKS"
    by_date = {x["fecha"]: x for x in ok}
    rows = []
    for fname, ds in sorted(sec_files.items()):
        say(f"   leyendo segundos de {fname} ({len(ds)} días)...")
        seen = set()
        for d, sec_map in stream_seconds(os.path.join(ev_dir, fname), ds):
            seen.add(d)
            x = by_date[d]
            dg, nseg = seconds_digest(sec_map)
            if dg == x["tk"]["digest"] and nseg == x["tk"]["nseg"]:
                x.update(ticks="VERIFICADO", seg_comparados=nseg, seg_iguales=nseg, seg_distintos=[])
            else:
                folder = os.path.join(db_root, bigtrades.db_instrument(x["contrato"]))
                n, same, bad = compare_detail(folder, d, sec_map)
                x.update(ticks="SEGUNDOS_DISTINTOS", seg_comparados=n, seg_iguales=same, seg_distintos=bad)
                continue
            cache = load_cache(cache_path(cache_dir, d))
            rows += process_day(x, sec_map, cache, x["u_ticks"], with_outcome)
        for d in ds - seen:
            by_date[d]["ticks"] = "SIN_SEGUNDOS"
    return days, ok, rows


# ---------------------------------------------------------------- informe
def pct(x):
    return f"{100 * x:.0f} %"


def kn(evs):
    xs = [e for e in evs if e.get("desenlace") in RESOLVED]
    return sum(1 for e in xs if e["desenlace"] == "REVIERTE"), len(xs)


def group_rows(evs, key="clase", ga=GA, gb=GB):
    """{contrato | TODOS: ((revierte A, resueltos A), (revierte B, resueltos B), p de Fisher)}"""
    out = {}
    for c in CONTRACTS + ("TODOS",):
        sub = evs if c == "TODOS" else [e for e in evs if e["contrato"] == c]
        a, b = kn([e for e in sub if e[key] == ga]), kn([e for e in sub if e[key] == gb])
        out[c] = (a, b, conf.fisher(a[0], a[1] - a[0], b[0], b[1] - b[0]))
    return out


def ptxt(p):
    return f"{p:.4f}" if p is not None else "-"


def outcome_counts(evs):
    c = collections.Counter(e.get("desenlace", "") for e in evs)
    return " | ".join(f"{k} {c.get(k, 0)}" for k in ("REVIERTE", "CONTINUA", "AMBIGUO", "SIN_RESOLVER"))


def print_groups(say, rows, ga=GA, gb=GB, indent="      "):
    say(f"{indent}{'contrato':10}  {ga + ': revierte/resueltos (IC 95 %)':40}  {gb + ': revierte/resueltos (IC 95 %)':40}  diferencia  Fisher p")
    for c in CONTRACTS + ("TODOS",):
        (ka, na), (kb, nb), p = rows[c]
        diff = f"{100 * (ka / na - kb / nb):+6.1f} pp" if na and nb else "     -   "
        say(f"{indent}{c:10}  {conf.rate_txt(ka, na):40}  {conf.rate_txt(kb, nb):40}  {diff:10}  {ptxt(p)}")


def srow(bloque, variante, c, ga, a, gb, b, p, ver=""):
    (ka, na), (kb, nb) = a, b
    wa, wb = volumen_amt.wilson(ka, na), volumen_amt.wilson(kb, nb)
    f = lambda x: f"{x:.4f}" if x is not None else ""
    return [VERSION, bloque, variante, c, ga, na, ka, f(ka / na) if na else "", f(wa[0]) if wa else "", f(wa[1]) if wa else "",
            gb, nb if gb else "", kb if gb else "", f(kb / nb) if nb else "", f(wb[0]) if wb else "", f(wb[1]) if wb else "",
            f(ka / na - kb / nb) if na and nb else "", f"{p:.6f}" if p is not None else "", ver]


def group_block(say, evs, bloque, variante, summary, key="clase", decide=False):
    rows = group_rows(evs, key)
    print_groups(say, rows)
    for g in (GA, GB):
        say(f"      {g}: {outcome_counts([e for e in evs if e[key] == g])}")
    nd = n_dir(rows)
    ver = verdict(rows) if decide else "descriptivo"
    if decide:
        (ka, na), (kb, nb), p = rows["TODOS"]
        say(f"      VEREDICTO (ficha): {ver}   [sentido fijado (divergencia revierte más) en {nd} de 4 contratos (hacen falta {MIN_DIR}) | "
            f"en el conjunto: {'sí' if na and nb and ka * nb > kb * na else 'no'} | >= {MIN_N} resueltos por grupo en el conjunto: "
            f"{'sí' if na >= MIN_N and nb >= MIN_N else 'no'} ({na} y {nb}) | p del conjunto < {ALPHA}: {'sí' if p is not None and p < ALPHA else 'no'}]")
    else:
        say(f"      (descriptivo) sentido fijado en {nd} de 4 contratos")
    for c in CONTRACTS + ("TODOS",):
        summary.append(srow(bloque, variante, c, GA, rows[c][0], GB, rows[c][1], rows[c][2], ver if (c == "TODOS") else ""))
    return ver, rows


def ref_block(say, evs, bloque, variante, summary, label):
    parts = []
    for c in CONTRACTS + ("TODOS",):
        sub = evs if c == "TODOS" else [e for e in evs if e["contrato"] == c]
        k, n = kn(sub)
        parts.append(f"{c} {conf.rate_txt(k, n).strip()}")
        summary.append(srow(bloque, variante, c, label, (k, n), "", (0, 0), None, "referencia"))
    say(f"      {label}: {outcome_counts(evs)}")
    for x in parts:
        say(f"         {x}")


def freq_lines(say, rows, days_ok):
    """Solo frecuencias (sin desenlaces): pivotes, eventos, divergencias y confirmaciones por contrato y lado."""
    for name, bar_s, k in VARIANTS:
        sub = [e for e in rows if e["variante"] == name]
        tag = {"P5": "PRINCIPAL", "P1": "secundario", "P15": "secundario"}[name]
        say(f"Pivotes {name} (barras de {bar_s // 60} min, {k} a cada lado; {tag}): {len(sub)} pivotes")
        say(f"   {'contrato':10} {'lado':7} {'pivotes':>7} {'SIN_H1':>6} {'NO_NUEVO':>8} {'eventos':>7} {'DIVERG':>6} {'CONFIRM':>7}   "
            f"{'cierre D/C':>11} {'D5 D/C':>9} {'>=1U D/C':>9} {'2h D/C':>8} {'resto D/C':>9}")
        for c in CONTRACTS + ("TODOS",):
            for lado in (+1, -1, 0):
                s2 = [e for e in sub if (c == "TODOS" or e["contrato"] == c) and (lado == 0 or e["side"] == lado)]
                cc = collections.Counter(e["clase"] for e in s2)
                ev = [e for e in s2 if e["clase"] in (GA, GB)]
                cl = collections.Counter(e["clase_cierre"] for e in s2)
                c5 = collections.Counter(e["clase_d5"] for e in s2)
                u1 = collections.Counter(e["clase"] for e in ev if e["dif_1u"])
                e2 = collections.Counter(e["clase"] for e in ev if e["tramo"] == "PRIMERAS_2H")
                er = collections.Counter(e["clase"] for e in ev if e["tramo"] == "RESTO")
                say(f"   {c:10} {('MAXIMO' if lado > 0 else 'MINIMO' if lado < 0 else 'LOS DOS'):7} {len(s2):7d} {cc['SIN_H1']:6d} {cc['NO_NUEVO']:8d} {len(ev):7d} "
                    f"{cc[GA]:6d} {cc[GB]:7d}   {cl[GA]:5d}/{cl[GB]:<5d} {c5[GA]:4d}/{c5[GB]:<4d} {u1[GA]:4d}/{u1[GB]:<4d} {e2[GA]:3d}/{e2[GB]:<4d} {er[GA]:4d}/{er[GB]:<4d}")
        ev = [e for e in sub if e["clase"] in (GA, GB)]
        per_day = collections.Counter(e["fecha"] for e in ev)
        dist = collections.Counter(min(v, 6) for v in per_day.values())
        say(f"   días con al menos un evento: {len(per_day)} de {days_ok} | eventos por día (1/2/3/4/5/6+): "
            + "/".join(str(dist.get(i, 0)) for i in range(1, 7)))
        if ev:
            difs = sorted(e["dif"] / e["u_ticks"] for e in ev)
            say(f"   H2 - H1 en U (eventos): mediana {volumen_amt.median(difs):.2f} · p25 {difs[len(difs) // 4]:.2f} · p75 {difs[3 * len(difs) // 4]:.2f}")


def coverage(say, days, ok, rows):
    bad = collections.Counter(d["motivo"] for d in days if d["motivo"] != "evaluable")
    say(f"Sesiones RTH COMPLETO con segundos de la muestra (cuatro contratos, hasta el {LAST_DAY}): {len(days)} | evaluables (ayer COMPLETO "
        f"y del mismo contrato): {len(ok)}" + "".join(f" | {k} {v}" for k, v in sorted(bad.items())))
    say("   por contrato: " + ", ".join(f"{c} {sum(1 for d in ok if d['contrato'] == c)}" for c in CONTRACTS))
    st = collections.Counter(d.get("ticks", "?") for d in ok)
    say("Ticks de la RTH: " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())) + " | por contrato (verificados): "
        + ", ".join(f"{c} {sum(1 for d in ok if d['contrato'] == c and d.get('ticks') == 'VERIFICADO')}" for c in CONTRACTS))
    for d in ok:
        if d.get("ticks") != "VERIFICADO":
            say(f"      {d['fecha']} {d['contrato']}: {d.get('ticks')} {d['tk'].get('motivo', '')}"
                + (f" segundos distintos {len(d['seg_distintos'])} de {d['seg_comparados']}" if d.get("seg_distintos") else ""))
    ver = [d for d in ok if d.get("ticks") == "VERIFICADO"]
    say(f"   días del estudio: {len(ver)} | U (ticks): mediana {volumen_amt.median([d['u_ticks'] for d in ver]) if ver else '-'}")
    empt = collections.Counter()
    for d in ver:
        for k, v in d.get("barras_vacias", {}).items():
            empt[k] += v
    say("   barras sin operaciones (09:30-15:30): " + ", ".join(f"{k} {empt.get(k, 0)}" for k, _, _ in VARIANTS))
    return len(ver)


def report(say, days, ok, rows, summary):
    say("")
    say("1) COBERTURA")
    n_days = coverage(say, days, ok, rows)
    say("")
    say("2) FRECUENCIAS (D = DIVERGENCIA, C = CONFIRMACION)")
    freq_lines(say, rows, n_days)
    main = [e for e in rows if e["variante"] == MAIN]
    ev = [e for e in main if e["clase"] in (GA, GB)]
    say("")
    say("3) HIPÓTESIS PRIMARIA — pivotes de 5 minutos, CVD en el segundo del extremo, los dos lados juntos.")
    say(f"   ¿Con DIVERGENCIA el precio revierte más que con CONFIRMACION? Tasa = REVIERTE / (REVIERTE + CONTINUA); carrera +/-{RACE_U:g}U desde p0.")
    say(f"   Regla: CONFIRMA solo si va en el sentido fijado en >= {MIN_DIR} de 4 contratos y en el conjunto, cada grupo con >= {MIN_N} resueltos "
        f"en el conjunto y p del conjunto < {ALPHA}. Con menos de {MIN_N} en un grupo: MUESTRA INSUFICIENTE. Si no: NO VALIDADO.")
    say(f"   Eventos: {len(ev)} ({outcome_counts(ev)}) | días que aportan eventos: {len({e['fecha'] for e in ev})} de {n_days}. "
        "Los eventos de un mismo día no son independientes: el p de Fisher es optimista.")
    ver, _ = group_block(say, ev, "PRINCIPAL", MAIN, summary, decide=True)
    say("")
    say("4) REFERENCIA (sin mirar el CVD; pivotes de 5 minutos)")
    ref_block(say, main, "REFERENCIA_TODOS_LOS_PIVOTES", MAIN, summary, "TODOS_LOS_PIVOTES")
    ref_block(say, ev, "REFERENCIA_TODOS_LOS_EVENTOS", MAIN, summary, "TODOS_LOS_EVENTOS")
    say("")
    say("5) SECUNDARIO (declarado antes de ver desenlaces; solo descriptivo, no cambia el veredicto)")
    blocks = [("5.1) Pivotes de 1 minuto (3 barras a cada lado)", "SEC_P1", "P1", "clase", None),
              ("5.2) Pivotes de 15 minutos (2 barras a cada lado)", "SEC_P15", "P15", "clase", None),
              ("5.4) CVD tomado al cierre de la barra (no en el segundo del extremo)", "SEC_CVD_CIERRE", MAIN, "clase_cierre", None),
              ("5.5) Solo eventos con H2 - H1 >= 1U", "SEC_DIF_1U", MAIN, "clase", lambda e: e["dif_1u"]),
              ("5.6a) Primeras dos horas (t0 antes de las 11:30 ET)", "SEC_PRIMERAS_2H", MAIN, "clase", lambda e: e["tramo"] == "PRIMERAS_2H"),
              ("5.6b) Resto (t0 desde las 11:30 ET)", "SEC_RESTO", MAIN, "clase", lambda e: e["tramo"] == "RESTO"),
              ("5.7a) Solo máximos (divergencia bajista contra confirmación alcista)", "SEC_MAXIMOS", MAIN, "clase", lambda e: e["side"] > 0),
              ("5.7b) Solo mínimos (divergencia alcista contra confirmación bajista)", "SEC_MINIMOS", MAIN, "clase", lambda e: e["side"] < 0),
              ("5.8) Delta de las últimas 5 barras (la del pivote y las 4 anteriores) en lugar del acumulado", "SEC_DELTA_5_BARRAS", MAIN, "clase_d5", None)]
    for title, bloque, var, key, filt in blocks:
        if bloque == "SEC_CVD_CIERRE":
            say("5.3) CVD que reinicia a las 18:00 ET: difiere del de las 09:30 en una constante por día (el delta de la noche) y H1 y H2 son del")
            say("     mismo día, así que CVD(H2) - CVD(H1) y la clase son idénticas por construcción (autoprueba). No se calcula aparte.")
        sub = [e for e in rows if e["variante"] == var and e[key] in (GA, GB) and (filt is None or filt(e))]
        say(f"{title}: {len(sub)} eventos | días {len({e['fecha'] for e in sub})}")
        group_block(say, sub, bloque, var, summary, key=key)
    nsec = sum(1 for r in summary if r[3] == "TODOS" and r[18] == "descriptivo" and r[17] != "")
    say(f"   Comparaciones secundarias del conjunto con p: {nsec} (al 5 % se espera alrededor de {nsec * 0.05:.1f} con p < 0,05 por azar).")
    return ver


# ---------------------------------------------------------------- comprobaciones con datos reales
def verification(say, ok):
    good = True
    say("COMPROBACIONES CON DATOS REALES")
    read = [d for d in ok if d["tk"].get("estado") == "LEIDO"]
    no_tk = [d for d in ok if d["tk"].get("estado") != "LEIDO"]
    cmp_ = [d for d in read if d.get("ticks") in ("VERIFICADO", "SEGUNDOS_DISTINTOS")]
    same = [d for d in cmp_ if d["ticks"] == "VERIFICADO"]
    n = sum(d["seg_comparados"] for d in cmp_)
    eq = sum(d["seg_iguales"] for d in cmp_)
    say(f"1) Días evaluables {len(ok)} | sin ticks {len(no_tk)} | con ticks {len(read)}: barras de 1 segundo de la RTH [09:30, 16:00) armadas con "
        f"los ticks iguales al _segundos.csv (apertura, máximo, mínimo, cierre, volumen y operaciones) en {len(same)} días, distintas en "
        f"{len(cmp_) - len(same)} | segundos comparados {n:,}, iguales {eq:,}, distintos {n - eq:,}")
    for d in no_tk:
        say(f"      sin ticks: {d['fecha']} {d['contrato']}: {d['tk'].get('motivo', '')}")
    good = good and len(cmp_) == len(same) == len(read)
    fl = sum(1 for d in read if d["tk"].get("flujo_ok"))
    say(f"2) CVD del día (suma de compras - ventas por segundo) = compras - ventas de confirmacion.flow_of con los mismos ticks: {fl} de {len(read)} días")
    good = good and fl == len(read)
    tks = sum(d["tk"].get("ticks", 0) for d in read)
    say(f"3) Ticks de la RTH leídos: {tks:,} | compras {sum(d['tk'].get('compras', 0) for d in read):,} · ventas {sum(d['tk'].get('ventas', 0) for d in read):,} · "
        f"sin lado {sum(d['tk'].get('sin_lado', 0) for d in read):,} contratos | archivos por hora: {sum(d['tk'].get('archivos_leidos', 0) for d in read)} "
        f"(días tomados de la caché en esta corrida: {sum(1 for d in read if d['tk'].get('reusado'))}) | archivos con horas no ordenadas: "
        f"{sum(d['tk'].get('no_monotonos', 0) for d in read)} | ticks con el código de volumen en centenas: {sum(d['tk'].get('codigo_centenas', 0) for d in read)}")
    return good


# ---------------------------------------------------------------- salida
EVENT_COLS = ["version", "variante", "fecha", "contrato", "lado", "numero", "u_ticks",
              "h1_barra_ny", "h1_extremo_ny", "h1_precio", "h1_cvd", "h1_cvd_cierre", "h1_delta_5",
              "h2_barra_ny", "h2_extremo_ny", "h2_precio", "h2_cvd", "h2_cvd_cierre", "h2_delta_5",
              "dif_ticks", "dif_u", "clase", "clase_cvd_cierre", "clase_delta_5", "dif_1u", "tramo",
              "t0_ny", "p0", "revierte_en", "continua_en", "desenlace", "fin_ny", "segundos_hasta_desenlace"]
SUMMARY_COLS = ["version", "bloque", "variante", "contrato", "grupo_a", "resueltos_a", "revierte_a", "tasa_a", "ic_a_bajo", "ic_a_alto",
                "grupo_b", "resueltos_b", "revierte_b", "tasa_b", "ic_b_bajo", "ic_b_alto", "diferencia", "p_fisher", "veredicto"]


def px(t):
    return f"{t * TICK:.2f}" if t is not None else ""


def event_row(e):
    d = e["fecha"]
    h1 = e["h1"]
    sd = e["side"]
    h1c = [bigtrades.hms(h1["barra_s"]), bigtrades.hms(h1["s_ext"]), px(h1["precio"]), h1["cvd"], h1["cvd_cierre"], h1["d5"]] if h1 else [""] * 6
    return ([VERSION, e["variante"], d, e["contrato"], "MAXIMO" if sd > 0 else "MINIMO", e["numero"], f"{e['u_ticks']:g}"] + h1c
            + [bigtrades.hms(e["barra_s"]), bigtrades.hms(e["s_ext"]), px(e["precio"]), e["cvd"], e["cvd_cierre"], e["d5"],
               "" if e["dif"] is None else e["dif"], "" if e["dif"] is None else f"{e['dif'] / e['u_ticks']:.3f}",
               e["clase"], e["clase_cierre"], e["clase_d5"], "" if e["dif_1u"] is None else ("SI" if e["dif_1u"] else "NO"), e["tramo"],
               f"{d} {bigtrades.hms(e['t0'])}", px(e["p0"]), f"{(e['p0'] - sd * RACE_U * e['u_ticks']) * TICK:.2f}",
               f"{(e['p0'] + sd * RACE_U * e['u_ticks']) * TICK:.2f}", e.get("desenlace", ""), e.get("fin_ny", ""), e.get("seg_hasta", "")])


def args_of(argv):
    hist_path = argv[argv.index("--historia") + 1]
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    db_root = argv[argv.index("--db") + 1] if "--db" in argv else conf.DEFAULT_DB
    procs = int(argv[argv.index("--procesos") + 1]) if "--procesos" in argv else 2
    cache_dir = argv[argv.index("--cache") + 1] if "--cache" in argv else os.path.join(out_dir, "divergencia_cache")
    return hist_path, ev_dir, out_dir, db_root, procs, cache_dir


def run(argv, freq_only):
    conf._low_priority()
    hist_path, ev_dir, out_dir, db_root, procs, cache_dir = args_of(argv)
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    def note(s=""):
        print(s, flush=True)

    t_start = datetime.now()
    note(f"divergencia.py {VERSION} — {'FRECUENCIAS (sin desenlaces)' if freq_only else 'estudio'} — {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    days, ok, rows = build(hist_path, ev_dir, db_root, cache_dir, procs, not freq_only, note)
    os.makedirs(out_dir, exist_ok=True)
    if freq_only:
        say(f"DIVERGENCIA {VERSION} — COBERTURA Y FRECUENCIAS (NO se calcularon desenlaces)   divergencia.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        n_days = coverage(say, days, ok, rows)
        say("")
        freq_lines(say, rows, n_days)
        say("")
        verification(say, ok)
        with open(os.path.join(out_dir, "divergencia_frecuencias.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"Archivo: {os.path.join(out_dir, 'divergencia_frecuencias.txt')}")
        return 0
    say(f"DIVERGENCIA {VERSION} — con divergencia entre el precio y el delta acumulado, ¿el precio revierte más que con confirmación?   "
        f"divergencia.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Ficha fijada ANTES de ver desenlaces: README, «Divergencia — DIV-v1». Medición de tasas; no simula entradas.")
    summary = []
    ver = report(say, days, ok, rows, summary)
    say("")
    say(f"VEREDICTO (ficha): {ver}")
    vlines = []

    def vsay(s=""):
        vlines.append(s)
        print(s, flush=True)

    vsay(f"DIVERGENCIA {VERSION} — comprobaciones   divergencia.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    vok = verification(vsay, ok)
    vsay("Resultado: " + ("OK" if vok else "REVISAR"))
    order = {v[0]: i for i, v in enumerate(VARIANTS)}
    with open(os.path.join(out_dir, "divergencia_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(EVENT_COLS)
        for e in sorted(rows, key=lambda e: (order[e["variante"]], e["fecha"], -e["side"], e["numero"])):
            w.writerow(event_row(e))
    with open(os.path.join(out_dir, "divergencia_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SUMMARY_COLS)
        w.writerows(summary)
    with open(os.path.join(out_dir, "divergencia_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "divergencia_verificacion.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(vlines) + "\n")
    print("Archivos: divergencia_resultados.txt, divergencia_eventos.csv, divergencia_resumen.csv, divergencia_verificacion.txt en " + out_dir)
    return 0 if vok else 1


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    def sb(s, o, h, l, c):
        b = segundos.SBar()
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {bigtrades.hms(s)}", o, h, l, c
        return b

    def bar(k, h, l, sh=None, sl=None, c=None):
        return dict(k=k, h=h, l=l, sh=k * 300 if sh is None else sh, sl=k * 300 if sl is None else sl, c=l if c is None else c)

    # --- CVD por segundo desde ticks (base = 09:30 ET): al ask compra, al bid venta, dentro del spread o cruzado sin lado
    base = ncd_ticks.from_dt(datetime(2026, 11, 24, 11, 30))
    A = lambda t, p, v: (t, p, v, p - 1, p)
    B = lambda t, p, v: (t, p, v, p, p + 1)
    rows = [A(base - 1, 1000, 99), A(base, 1000, 5), B(base + SEC // 2, 999, 3), (base + SEC - 1, 1000, 7, 999, 1001), (base + SEC, 1000, 4, 1000, 1000),
            B(base + 2 * SEC, 999, 6), A(base + 3 * SEC, 1001, 2), A(base + 10 * SEC, 1001, 50)]
    net = add_net([0] * 10, rows, base)
    check(net == [2, 0, -6, 2, 0, 0, 0, 0, 0, 0], "CVD: tick antes de las 09:30 y después del último segundo no entran; ask +, bid -, sin lado 0")
    cum = cumulative(net)
    check(cum == [2, 2, -4, -2, -2, -2, -2, -2, -2, -2] and window_delta(cum, 2, 3) == -4 and window_delta(cum, 0, 1) == 2,
          "CVD acumulado al final de cada segundo y delta de un tramo")
    fl = conf.flow_of([r for r in rows if base <= r[0] < base + 10 * SEC])
    check(sum(net) == fl["compras"] - fl["ventas"], "CVD del tramo = compras - ventas de confirmacion.flow_of")
    sx = merge_seconds(conf.seconds_of([A(base + 5, 1000, 2), B(base + 10, 998, 1)], base), conf.seconds_of([A(base + SEC - 1, 1001, 3)], base))
    check(sx == {0: [1000, 1001, 998, 1001, 6, 3]}, "segundos de dos archivos: se fusionan en orden (apertura, máximo, mínimo, cierre, volumen, operaciones)")
    d1, n1 = seconds_digest({0: [1, 2, 0, 1, 5, 2], 5: [1, 1, 1, 1, 1, 1], RTH_S: [9, 9, 9, 9, 9, 9]})
    d2, _ = seconds_digest({5: [1, 1, 1, 1, 1, 1], 0: [1, 2, 0, 1, 5, 2]})
    d3, _ = seconds_digest({0: [1, 2, 0, 1, 6, 2], 5: [1, 1, 1, 1, 1, 1]})
    check(d1 == d2 and n1 == 2 and d1 != d3, "resumen de segundos: no depende del orden ni de lo que cae fuera de la RTH; un contrato distinto lo cambia")
    # --- barras de 5 minutos desde segundos
    secs = [sb(0, 100, 105, 99, 101), sb(10, 101, 107, 100, 106), sb(20, 106, 107, 98, 105), sb(600, 105, 106, 104, 104)]
    bars = make_bars(secs, 300, 900)
    check(bars[0] == dict(k=0, h=107, l=98, sh=10, sl=20, c=105) and bars[1] is None and bars[2]["h"] == 106 and len(bars) == 3,
          "barras: máximo 107 tocado primero a los 10 s (no a los 20); mínimo a los 20 s; cierre; barra vacía = None")
    check(len(make_bars([sb(21599, 1, 1, 1, 1), sb(21600, 2, 2, 2, 2)], 300)) == 72 and make_bars([sb(21600, 2, 2, 2, 2)], 300)[71] is None,
          "72 barras de 5 minutos de 09:30 a 15:30; el segundo de las 15:30:00 ya no entra")
    # --- pivotes (2 barras a cada lado)
    hs = [10, 12, 15, 13, 11, 14, 18, 16, 17, 9]
    ls = [5, 4, 6, 3, 7, 8, 9, 2, 10, 11]
    bars = [bar(i, hs[i], ls[i]) for i in range(10)]
    pv = find_pivots(bars, 2, 300)
    hi = [(p["k"], p["precio"], p["t0"]) for p in pv if p["side"] > 0]
    lo = [(p["k"], p["precio"]) for p in pv if p["side"] < 0]
    check(hi == [(2, 15, 1500), (6, 18, 2700)], "pivotes altos: 15 y 18 (17 en la barra 8 no tiene 2 barras siguientes); t0 = cierre de la segunda barra siguiente")
    check(lo == [(3, 3), (7, 2)], "pivotes bajos: 3 y 2")
    tie = [bar(i, h, 0) for i, h in enumerate([10, 12, 15, 15, 11, 10, 9])]
    check(not any(p["side"] > 0 for p in find_pivots(tie, 2, 300)), "dos barras con el mismo máximo: ninguna es pivote (estrictamente mayor)")
    check(any(p["side"] > 0 for p in find_pivots(tie, 2, 300, strict=False)), "CONTROL NEGATIVO: con >= en vez de > el empate da un pivote")
    gap = list(bars)
    gap[4] = None
    check([p["k"] for p in find_pivots(gap, 2, 300) if p["side"] > 0] == [], "una barra vecina sin operaciones: no hay pivote a su lado")
    check([(p["k"], p["t0"]) for p in find_pivots([bar(i, h, 0) for i, h in enumerate([1, 2, 3, 9, 4, 5, 6, 7])], 3, 60) if p["side"] > 0] == [(3, 420)],
          "pivote de 1 minuto con 3 barras a cada lado: t0 = cierre de la tercera barra siguiente")
    # --- H1/H2, divergencia y confirmación (los dos lados)
    check(classify_pair(+1, 100, 105, 50, 40) == GA and classify_pair(+1, 100, 105, 50, 50) == GB and classify_pair(+1, 100, 105, 50, 60) == GB,
          "máximo más alto: CVD menor -> DIVERGENCIA; igual o mayor -> CONFIRMACION")
    check(classify_pair(+1, 100, 100, 50, 10) == "NO_NUEVO" and classify_pair(+1, 100, 99, 50, 10) == "NO_NUEVO", "máximo igual o más bajo que H1: no es evento")
    check(classify_pair(-1, 100, 95, 50, 60) == GA and classify_pair(-1, 100, 95, 50, 50) == GB and classify_pair(-1, 100, 95, 50, 40) == GB
          and classify_pair(-1, 100, 100, 50, 60) == "NO_NUEVO", "mínimo más bajo: CVD mayor -> DIVERGENCIA alcista; igual o menor -> CONFIRMACION")
    check(classify_pair(+1, 100, 105, 50, 50, tie_conf=False) == GA, "CONTROL NEGATIVO: con <= en vez de < el empate pasa a DIVERGENCIA")
    check(all(classify_pair(s, 100, p2, 50 + 777, c2 + 777) == classify_pair(s, 100, p2, 50, c2) for s in (1, -1) for p2 in (95, 100, 105) for c2 in (40, 50, 60)),
          "CVD desde las 18:00 = CVD desde las 09:30 + una constante del día: la clase no cambia")
    # día completo: barras con dos pivotes altos y CVD armado
    net = [0] * 3600
    for s in range(600, 700):
        net[s] = 3                    # compran hasta el primer máximo (barra 2, segundo 650)
    for s in range(1800, 1900):
        net[s] = -2                   # venden mientras se hace el segundo máximo (barra 6)
    cum = cumulative(net)
    bars = [bar(i, hs[i], ls[i]) for i in range(10)]
    bars[2]["sh"], bars[6]["sh"] = 650, 1850
    cs = candidates(find_pivots(bars, 2, 300), cum, 2, 300)
    h = [e for e in cs if e["side"] > 0]
    check([e["numero"] for e in h] == [1, 2] and h[0]["clase"] == "SIN_H1" and h[1]["h1"] is h[0] and h[0]["cvd"] == 153 and h[1]["cvd"] == 300 - 102,
          "pivotes numerados por lado; el primero no tiene H1; CVD en el segundo del máximo (153 y 198)")
    check(h[1]["clase"] == GB and h[1]["dif"] == 3 and h[1]["dif_1u"] is True and h[1]["cvd_cierre"] == 100 and h[1]["h1"]["cvd_cierre"] == 300
          and h[1]["clase_cierre"] == GA,
          "18 > 15 con CVD 198 >= 153 -> CONFIRMACION; H2 - H1 = 3 ticks >= 1U (U = 2); al cierre de las barras (300 y 100) sería DIVERGENCIA")
    net2 = list(net)
    for s in range(1700, 1800):
        net2[s] = -1                  # ventas antes del segundo máximo: ahora 98 < 153
    cs2 = candidates(find_pivots(bars, 2, 300), cumulative(net2), 4, 300)
    h2 = [e for e in cs2 if e["side"] > 0][1]
    check(h2["clase"] == GA and h2["dif_1u"] is False and h2["d5"] == window_delta(cumulative(net2), 2 * 300, 7 * 300 - 1),
          "CVD 98 < 153 con máximo más alto -> DIVERGENCIA; 3 ticks < 1U (U = 4); delta de 5 barras = barras 2 a 6")
    cs3 = candidates(find_pivots(bars, 2, 300), cumulative(net2), 4, 300, at="barra_s")
    check([e for e in cs3 if e["side"] > 0][1]["clase"] != h2["clase"],
          "CONTROL NEGATIVO: tomar el CVD al empezar la barra en vez de en el segundo del máximo cambia la clase")
    lows = [e for e in cs if e["side"] < 0]
    check([e["clase"] for e in lows] == ["SIN_H1", GB] and lows[1]["h1"]["precio"] == 3 and lows[1]["precio"] == 2 and lows[1]["cvd"] == 100
          and lows[1]["h1"]["cvd"] == 300, "mínimos: 2 < 3 con CVD 100 < 300 (el delta acompaña la baja) -> CONFIRMACION")
    three = [bar(i, h, 0) for i, h in enumerate([1, 2, 9, 3, 4, 6, 5, 4, 8, 6, 5])]
    c3 = [e for e in candidates(find_pivots(three, 2, 300), cumulative([0] * 3600), 1, 300) if e["side"] > 0]
    check([(e["numero"], e["precio"]) for e in c3] == [(1, 9), (2, 6), (3, 8)] and c3[2]["h1"]["precio"] == 6 and c3[1]["clase"] == "NO_NUEVO"
          and c3[2]["clase"] == GB, "H1 es el pivote inmediatamente anterior (6), no el más alto del día (9): 8 > 6 es evento")
    check(candidates([dict(side=1, k=2, precio=5, s_ext=600, barra_s=600, s_cierre=899, t0=1500)], cumulative([1] * 3600), 1, 300)[0]["d5"] == 900,
          "delta de 5 barras de un pivote en la barra 2: desde las 09:30 (900 s)")
    check(candidates([dict(side=1, k=23, precio=5, s_ext=7000, barra_s=6900, s_cierre=7199, t0=7800)], cumulative([1] * 8000), 1, 300)[0]["tramo"] == "RESTO"
          and candidates([dict(side=1, k=20, precio=5, s_ext=6100, barra_s=6000, s_cierre=6299, t0=7199)], cumulative([1] * 8000), 1, 300)[0]["tramo"] == "PRIMERAS_2H",
          "primeras dos horas: t0 a las 11:29:59 sí, a las 11:30:00 no")
    # --- p0 y carrera desde p0 (U = 5 -> 2U = 10)
    day = [sb(0, 1000, 1000, 1000, 1000), sb(1499, 1000, 1004, 999, 1003), sb(1500, 1003, 1012, 995, 1000), sb(1600, 1000, 1001, 993, 994)]
    st = [b.s for b in day]
    check(price_before(day, st, 1500) == 1003 and price_before(day, st, 1501) == 1000 and price_before(day, st, 0) is None,
          "p0 = cierre del último segundo antes de t0 (el segundo t0 no cuenta)")
    res, at = outcome(day, st, 1500, 1003, +1, 5)
    check(res == "REVIERTE" and at.s == 1600, "pivote alto: 995 no llega a 993 ni 1012 a 1013; después 993 = p0 - 2U -> REVIERTE")
    res2, _ = outcome(day, st, 1500, 1002, +1, 5)
    check(res2 == "CONTINUA" and res2 != res, "CONTROL NEGATIVO: medir desde el precio de H2 (1002) en vez de p0 cambia el desenlace")
    check(outcome(day, st, 1500, 1003, -1, 5)[0] == "CONTINUA", "pivote bajo: llegar a p0 - 2U es continuar")
    check(outcome([sb(1500, 1003, 1013, 994, 1000)], [1500], 1500, 1003, +1, 5)[0] == "CONTINUA", "pivote alto: llegar a p0 + 2U es continuar")
    check(outcome([sb(1500, 1003, 1013, 994, 1000), sb(1501, 1000, 1000, 990, 990)], [1500, 1501], 1500, 1003, -1, 5)[0] == "REVIERTE",
          "pivote bajo: llegar a p0 + 2U es revertir")
    check(outcome([sb(1500, 1003, 1013, 993, 1000)], [1500], 1500, 1003, +1, 5)[0] == "AMBIGUO", "los dos en el mismo segundo -> AMBIGUO")
    check(outcome([sb(1500, 1003, 1012, 994, 1000), sb(1500 + RACE_S, 1000, 1000, 900, 900)], [1500, 1500 + RACE_S], 1500, 1003, +1, 5)[0] == "SIN_RESOLVER",
          "pasados 60 minutos desde t0 no cuenta -> SIN_RESOLVER")
    check(outcome([sb(EXIT_S - 1, 1003, 1003, 993, 993)], [EXIT_S - 1], 21600, 1003, +1, 5)[0] == "REVIERTE"
          and outcome([sb(EXIT_S, 1003, 1003, 993, 993)], [EXIT_S], 21600, 1003, +1, 5)[0] == "SIN_RESOLVER", "la carrera termina a las 15:55 (15:54:59 sí, 15:55:00 no)")
    check(outcome([sb(1500, 1003, 1013, 993, 1003)], [1500], 1500, 1003, +1, 5.5)[0] == "SIN_RESOLVER", "U con medio tick: 2U = 11")
    # --- estadística y veredicto
    lo_, hi_ = volumen_amt.wilson(5, 10)
    check(abs(lo_ - 0.2366) < 5e-4 and abs(hi_ - 0.7634) < 5e-4, "Wilson 95 %: 5/10 -> 23,7-76,3 %")
    check(abs(conf.fisher(3, 1, 1, 3) - 0.4857142857) < 1e-9 and abs(conf.fisher(1, 9, 11, 3) - 0.0027594) < 1e-6 and conf.fisher(0, 0, 3, 4) is None,
          "Fisher exacto bilateral: [[3,1],[1,3]] 0,4857; [[1,9],[11,3]] 0,00276; margen vacío None")

    def rows_of(per, tot, p):
        r = dict(per)
        r["TODOS"] = (tot[0], tot[1], p)
        return r

    four = {c: ((12, 20), (8, 20), None) for c in CONTRACTS}
    check(verdict(rows_of(four, ((48, 80), (32, 80)), 0.01)) == "CONFIRMA", "veredicto: 4 de 4 contratos, >= 30 por grupo y p < 0,05 -> CONFIRMA")
    three_c = dict(four)
    three_c["MNQ_SEP26"] = ((8, 20), (12, 20), None)
    check(verdict(rows_of(three_c, ((44, 80), (36, 80)), 0.01)) == "CONFIRMA", "veredicto: 3 de 4 contratos alcanza")
    two_c = dict(three_c)
    two_c["MNQ_DEC26"] = ((10, 20), (10, 20), None)
    check(verdict(rows_of(two_c, ((42, 80), (38, 80)), 0.01)) == "NO VALIDADO", "veredicto: 2 de 4 (un empate no cuenta) -> NO VALIDADO")
    empty_c = dict(three_c)
    empty_c["MNQ_DEC26"] = ((0, 0), (8, 20), None)
    check(n_dir(rows_of(empty_c, ((1, 1), (1, 1)), None)) == 2, "un contrato sin resueltos en un grupo no cuenta como sentido fijado")
    check(verdict(rows_of(four, ((48, 80), (32, 80)), 0.05)) == "NO VALIDADO", "veredicto: p = 0,05 exacto no alcanza (< 0,05)")
    check(verdict(rows_of(four, ((20, 29), (32, 80)), 0.001)) == "MUESTRA INSUFICIENTE", "veredicto: 29 resueltos en un grupo -> MUESTRA INSUFICIENTE")
    check(verdict(rows_of(four, ((32, 80), (48, 80)), 0.01)) == "NO VALIDADO", "veredicto: conjunto al revés -> NO VALIDADO aunque los contratos vayan en el sentido")
    check(in_sample(LAST_DAY, "MNQ_DEC26") and not in_sample("2026-12-07", "MNQ_DEC26") and not in_sample("2025-12-10", "MNQ_DEC25")
          and in_sample("2025-12-16", "MNQ_MAR26"), "muestra congelada: los cuatro contratos hasta el 04/12/2026")
    # --- informe con eventos sintéticos (que no se corte)
    evs = []
    for i, c in enumerate(CONTRACTS * 10):
        for cl, res in ((GA, "REVIERTE"), (GB, "CONTINUA"), (GA, "CONTINUA"), (GB, "AMBIGUO")):
            evs.append(dict(variante=MAIN, contrato=c, fecha=f"2026-01-{1 + i % 28:02d}", clase=cl, clase_cierre=cl, clase_d5=cl, desenlace=res,
                            side=1 if i % 2 else -1, dif_1u=bool(i % 3), tramo="RESTO", u_ticks=4, dif=3))
    out = []
    summ = []
    v, r = group_block(out.append, evs, "PRUEBA", MAIN, summ, decide=True)
    check(v in ("CONFIRMA", "NO VALIDADO", "MUESTRA INSUFICIENTE") and r["TODOS"][0] == (40, 80) and r["TODOS"][1] == (0, 40)
          and len(summ) == 5 and summ[-1][18] == v, "informe: tablas, veredicto y filas del resumen (AMBIGUO no entra en los resueltos)")
    print(f"AUTOPRUEBA divergencia ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--self-test" in argv or "--autoprueba" in argv:
        return 1 if self_test() else 0
    if "--historia" not in argv:
        print(__doc__)
        return 2
    return run(argv, "--frecuencias" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
