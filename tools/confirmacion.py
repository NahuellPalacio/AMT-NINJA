"""CONFIRMACIÓN (CONF-v1) — ¿el flujo de órdenes del primer minuto en el VAH, VAL o POC de ayer dice si el precio va a rechazar?

Medición de tasas: NO simula entradas, NO envía órdenes, NO usa plantillas ni cuentas. Ficha fijada ANTES de ver desenlaces
(README, sección «Confirmación — CONF-v1»). Cambiarla después de ver resultados es sobreajuste.

Días: los evaluables de los otros estudios (RTH COMPLETO con segundos, día hábil anterior COMPLETO y del mismo contrato).
Niveles (principal): VAH, VAL y POC de la RTH anterior (historia_niveles.csv).
Evento: por nivel y día, el PRIMER segundo RTH (09:30:00 a 15:29:59 ET) que opera en el nivel o más allá (convención de noche.py:
  desde arriba, mínimo del segundo <= nivel; desde abajo, máximo >= nivel). Lado de llegada por el primer precio de la RTH: arriba
  del nivel = DESDE_ARRIBA (rechazo = hacia arriba); abajo = DESDE_ABAJO (rechazo = hacia abajo). Si la RTH abre justo en el nivel,
  el toque es el primer segundo (como noche.py) y el lado sale del cierre del último minuto de la noche (antes de las 09:30); si
  ese cierre también está en el nivel, el evento no se cuenta (abre_en_el_nivel_sin_lado).
Ventana: [t0, t0 + 60 s) desde el segundo del toque. t1 = t0 + 60 s. p1 = último precio antes de t1.
Desenlace, desde t1 y desde p1 (barras de 1 segundo): +/-2U alrededor de p1 durante 60 minutos (y hasta las 15:55 ET). RECHAZA si
  primero llega a p1 + 2U en el sentido del rechazo; ATRAVIESA si primero llega a 2U en contra; los dos en el mismo segundo =
  AMBIGUO; ninguno = SIN_RESOLVER. U = rango mediano de 1 minuto de la RTH anterior (como E2 / ON-v1).
Flujo en la ventana, ticks del disco de NinjaTrader con su cotización asociada (>= ask compra, <= bid venta; si no, sin lado):
  F1 órdenes agrupadas BIG-v0.2 (pausa 50 ms, >= 200 contratos) que EMPIEZAN dentro de la ventana; neto = al ask - al bid.
     A_FAVOR (neto en el sentido del rechazo) / EN_CONTRA / SIN_ORDEN (ninguna) / MIXTA (hubo y el neto es 0).
  F2 r = (compras - ventas) en el sentido del rechazo / (compras + ventas). A_FAVOR r >= +0,10; EN_CONTRA r <= -0,10; si no, PAREJO.
  F3 ABSORCION = F2 EN_CONTRA y p1 del lado de origen del nivel o en el nivel. Si no, NO.
  P (control, solo precio): ORIGEN = p1 del lado de origen o en el nivel; OTRO_LADO = p1 pasó al otro lado.
Hipótesis: (a) F1 A_FAVOR rechaza más que SIN_ORDEN; (b) F2 A_FAVOR más que EN_CONTRA; (c) F3 ABSORCION más que NO.
Lectura: rechaza / (rechaza + atraviesa), IC 95 % de Wilson, Fisher exacto bilateral. CONFIRMA solo si la diferencia va en el
  sentido fijado en los TRES contratos, cada grupo tiene >= 30 resueltos en cada contrato y el p del conjunto es < 0,0167.
  Con menos de 30 en algún grupo: MUESTRA INSUFICIENTE. Si no: NO VALIDADO.
Secundario (solo descriptivo): F1 con >= 100; ventanas de 30 y 120 s; cada nivel; niveles que no salen del perfil (máximo y
  mínimo de la RTH anterior, máximo y mínimo de la noche con la regla de ON-v1).

Uso (python -I -X utf8; corre con prioridad baja para no quitarle procesador a NinjaTrader):
  confirmacion.py --self-test                                        (o --autoprueba) escenarios SINTÉTICOS
  confirmacion.py --frecuencias --historia evidencia/historia_niveles.csv [--db <db\\tick>] [--procesos 4]
      Solo cobertura y frecuencias (toques, ticks, órdenes en la ventana, clases): NO calcula desenlaces.
  confirmacion.py --historia evidencia/historia_niveles.csv [--db <db\\tick>] [--dir evidencia] [--salida evidencia] [--procesos 4]
      El estudio: confirmacion_resultados.txt, confirmacion_eventos.csv, confirmacion_resumen.csv, confirmacion_verificacion.txt
"""
import bisect
import collections
import csv
import math
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import bigtrades  # noqa: E402
import contexto  # noqa: E402
import estudios  # noqa: E402
import fase_b  # noqa: E402
import ncd_ticks  # noqa: E402
import noche  # noqa: E402
import rafagas  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "CONF-v1"
TICK = fase_b.TICK
SEC = ncd_ticks.SEC
MS = rafagas.MS
WINDOW_S = 60                          # ventana principal
OTHER_WINDOWS = (30, 120)              # secundario
BIG = rafagas.DEFAULT_T                # 200 contratos (BIG-v0.2)
BIG_ALT = 100                          # secundario
PAUSE_MS = rafagas.DEFAULT_PAUSE       # 50 ms (BIG-v0.2)
R_NUM, R_DEN = 1, 10                   # |r| >= 0,10 (comparación con enteros: 10 * neto >= total)
RACE_U = estudios.E2_RACE_U            # 2U
RACE_S = estudios.E2_MAX_S             # 60 minutos
LAST_S = estudios.E2_LAST_S            # 15:30 ET: último momento para el toque
EXIT_S = estudios.EXIT_S               # 15:55 ET: fin de la carrera
MIN_N = fase_b.MIN_N                   # 30 resueltos por grupo y contrato
ALPHA = 0.0167                         # Bonferroni por tres hipótesis
MARGIN_S = 60                          # ticks leídos antes y después de la ventana para armar las órdenes agrupadas
PROFILE = ("VAH", "VAL", "POC")
OTHER = ("MAX_AYER", "MIN_AYER", "MAX_NOCHE", "MIN_NOCHE")
CONTRACTS = ("MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26")
RESOLVED = ("RECHAZA", "ATRAVIESA")
HYPS = (("a", "Orden grande (F1)", "f1", "A_FAVOR", "SIN_ORDEN"),
        ("b", "Delta de la ventana (F2)", "f2", "A_FAVOR", "EN_CONTRA"),
        ("c", "Absorción (F3)", "f3", "ABSORCION", "NO"))
DEFAULT_DB = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db", "tick")
REGISTRO = ("bigtrades_grafica_MNQ_DEC26_g200_p50.csv", "MNQ_DEC26", "2026-12-02")   # fecha con registro de la gráfica (BIG-v0.2)


def _low_priority():
    """Prioridad 'por debajo de lo normal' (Windows): el usuario puede estar operando con NinjaTrader abierto."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00004000)
    except Exception:
        pass


# ---------------------------------------------------------------- reglas (funciones puras, probadas en --self-test)
def arrival(open_tk, level, pre_close):
    """(d, cómo): d = +1 si llega desde arriba (rechazo = hacia arriba), -1 desde abajo; None si no se puede decidir."""
    if open_tk > level:
        return +1, "apertura"
    if open_tk < level:
        return -1, "apertura"
    if pre_close is None or pre_close == level:
        return None, "abre_en_el_nivel_sin_lado"
    return (+1 if pre_close > level else -1), "cierre_previo"


def find_touch(secs, level, pre_close=None, last_s=LAST_S):
    """Primer segundo RTH antes de last_s que opera en el nivel o más allá, viniendo del lado de la apertura. (dict o None, motivo)."""
    if not secs:
        return None, "sin_datos"
    d, how = arrival(secs[0].o, level, pre_close)
    if d is None:
        return None, how
    for i, b in enumerate(secs):
        if b.s >= last_s:
            break
        if (b.l <= level) if d > 0 else (b.h >= level):
            return dict(i=i, t0=b.s, d=d, llegada_por=how), "evento"
    return None, "sin_toque"


def price_before(secs, i, t1):
    """Último precio antes de t1: cierre del último segundo con operaciones en [secs[i].s, t1) (secs[i] = segundo del toque)."""
    p = None
    for b in secs[i:]:
        if b.s >= t1:
            break
        p = b.c
    return p


def race(secs, t1, p1, d, u, race_u=RACE_U, race_s=RACE_S, exit_s=EXIT_S, starts=None):
    """Carrera desde t1 y desde p1: (RECHAZA | ATRAVIESA | AMBIGUO | SIN_RESOLVER, segundo que la resuelve o None)."""
    tgt = p1 + d * race_u * u          # rechazo
    bad = p1 - d * race_u * u          # atraviesa
    end = min(t1 + race_s, exit_s)
    j = bisect.bisect_left(starts, t1) if starts is not None else 0
    for b in secs[j:]:
        if b.s < t1:
            continue
        if b.s >= end:
            break
        rej = (b.h >= tgt) if d > 0 else (b.l <= tgt)
        thr = (b.l <= bad) if d > 0 else (b.h >= bad)
        if rej and thr:
            return "AMBIGUO", b
        if rej:
            return "RECHAZA", b
        if thr:
            return "ATRAVIESA", b
    return "SIN_RESOLVER", None


def flow_of(rows):
    """Contratos al ask (compras), al bid (ventas) y sin lado de los ticks dados (lado = rafagas.tick_side: la regla de la huella)."""
    buys = sells = none = 0
    for r in rows:
        s = rafagas.tick_side(r[1], r[3], r[4])
        if s == "A":
            buys += r[2]
        elif s == "B":
            sells += r[2]
        else:
            none += r[2]
    return dict(compras=buys, ventas=sells, sin_lado=none)


def orders_in(groups, T0, T1, threshold):
    """Órdenes agrupadas (rafagas.tick_groups) de >= threshold contratos que EMPIEZAN en [T0, T1): (cantidad, al ask, al bid, sin lado)."""
    n = a = b = x = 0
    for g in groups:
        if T0 <= g[0] < T1 and g[3] >= threshold:
            n += 1
            if g[2] == "A":
                a += g[3]
            elif g[2] == "B":
                b += g[3]
            else:
                x += g[3]
    return n, a, b, x


def classify_f1(n, a, b, d):
    if n == 0:
        return "SIN_ORDEN"
    x = d * (a - b)
    return "A_FAVOR" if x > 0 else ("EN_CONTRA" if x < 0 else "MIXTA")


def classify_f2(buys, sells, d, num=R_NUM, den=R_DEN, strict=False):
    """Con enteros: A_FAVOR si den * d * (compras - ventas) >= num * (compras + ventas) (r >= +0,10); EN_CONTRA si <= -0,10."""
    tot = buys + sells
    if tot == 0:
        return "PAREJO"
    x, lim = den * d * (buys - sells), num * tot
    if (x > lim) if strict else (x >= lim):
        return "A_FAVOR"
    if (x < -lim) if strict else (x <= -lim):
        return "EN_CONTRA"
    return "PAREJO"


def ratio(buys, sells, d):
    tot = buys + sells
    return d * (buys - sells) / tot if tot else None


def classify_p(p1, level, d):
    return "ORIGEN" if d * (p1 - level) >= 0 else "OTRO_LADO"


def classify_f3(f2, p):
    return "ABSORCION" if f2 == "EN_CONTRA" and p == "ORIGEN" else "NO"


def seconds_of(rows, base):
    """Barras de 1 segundo desde ticks (en el orden del archivo): {segundo desde las 09:30: [o, h, l, c, volumen, operaciones]}."""
    out = {}
    for r in rows:
        s = (r[0] - base) // SEC
        x = out.get(s)
        if x is None:
            out[s] = [r[1], r[1], r[1], r[1], r[2], 1]
        else:
            if r[1] > x[1]:
                x[1] = r[1]
            if r[1] < x[2]:
                x[2] = r[1]
            x[3] = r[1]
            x[4] += r[2]
            x[5] += 1
    return out


def fisher(a, b, c, d):
    """Fisher exacto bilateral de la tabla [[a, b], [c, d]]: suma de las tablas con los mismos márgenes y probabilidad <= la observada
    (aritmética entera, sin redondeo). None si algún margen es 0."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    if r1 == 0 or r2 == 0 or c1 == 0 or c1 == n:
        return None
    lo, hi = max(0, c1 - r2), min(r1, c1)
    w = {x: math.comb(r1, x) * math.comb(r2, c1 - x) for x in range(lo, hi + 1)}
    obs = w[a]
    return min(1.0, sum(v for v in w.values() if v <= obs) / math.comb(n, c1))


def verdict(per_contract, p_all, contracts=CONTRACTS, min_n=MIN_N, alpha=ALPHA):
    """per_contract = {contrato: ((rechaza_A, resueltos_A), (rechaza_B, resueltos_B))}; hipótesis: tasa A > tasa B."""
    if any(c not in per_contract for c in contracts) or any(na < min_n or nb < min_n for (_, na), (_, nb) in (per_contract[c] for c in contracts)):
        return "MUESTRA INSUFICIENTE"
    if all(ka * nb > kb * na for (ka, na), (kb, nb) in (per_contract[c] for c in contracts)) and p_all is not None and p_all < alpha:
        return "CONFIRMA"
    return "NO VALIDADO"


# ---------------------------------------------------------------- ticks del disco (en un proceso aparte por día)
class TickSource:
    """Archivos por hora de una carpeta de db\\tick, leídos una sola vez (ncd_ticks.read_file, modo estricto) mientras hagan falta.
    Las ventanas se piden en orden de hora: se descartan los archivos anteriores al primero que se necesita."""

    def __init__(self, folder):
        self.folder = folder
        self.cache = {}
        self.used = collections.Counter()
        self.read = 0
        self.non_mono = 0

    def rows(self, start, end):
        files = ncd_ticks.hour_files(self.folder, start, end)
        first = os.path.basename(files[0][0])
        for k in [k for k in self.cache if k < first]:
            del self.cache[k]
        out, missing = [], []
        for path, exists in files:
            name = os.path.basename(path)
            if not exists:
                missing.append(name)
                continue
            if name not in self.cache:
                tick, rows = ncd_ticks.read_file(path, self.used)
                if abs(tick - TICK) > 1e-12:
                    raise ncd_ticks.NcdError(f"{name}: tamaño de tick {tick}")
                times = [r[0] for r in rows]
                mono = all(times[i] <= times[i + 1] for i in range(len(times) - 1))
                if not mono:
                    self.non_mono += 1
                self.cache[name] = (rows, times, mono)
                self.read += 1
            rows, times, mono = self.cache[name]
            if mono:
                out.extend(rows[bisect.bisect_left(times, start):bisect.bisect_left(times, end)])
            else:
                out.extend(r for r in rows if start <= r[0] < end)
        return out, missing


def window_ticks(src, base, t0, w, margin_s=MARGIN_S):
    """Flujo de la ventana [t0, t0 + w) (segundos desde las 09:30; base = 09:30 ET en hora de NinjaTrader)."""
    T0, T1 = base + t0 * SEC, base + (t0 + w) * SEC
    m = margin_s
    while True:
        try:
            rows, missing = src.rows(T0 - margin_s * SEC, T1 + m * SEC)
        except ncd_ticks.NcdError as e:
            return dict(estado="SIN_TICKS", motivo=f"archivo no interpretable: {e}")
        if missing:
            return dict(estado="SIN_TICKS", motivo="faltan archivos: " + ", ".join(missing))
        groups = rafagas.tick_groups(rows, PAUSE_MS * MS)
        # Una orden que empieza en la ventana y sigue hasta el último tick leído quedaría cortada: se lee más hacia adelante.
        if groups and T0 <= groups[-1][0] < T1 and m < 4 * 3600:
            m *= 4
            continue
        break
    inside = [r for r in rows if T0 <= r[0] < T1]
    if not inside:
        return dict(estado="SIN_TICKS", motivo="ningún tick en la ventana")
    out = dict(estado="LEIDO", ticks=len(inside), margen_s=m, o200=orders_in(groups, T0, T1, BIG), o100=orders_in(groups, T0, T1, BIG_ALT),
               segundos=seconds_of(inside, base), archivos=[os.path.basename(p) for p, _ in ncd_ticks.hour_files(src.folder, T0, T1)])
    out.update(flow_of(inside))
    return out


def day_task(args):
    """(fecha, carpeta, base, [(clave, t0, w)]) -> (fecha, {clave: resultado}, info)."""
    _low_priority()
    fecha, folder, base, wins = args
    src = TickSource(folder)
    out = {}
    for key, t0, w in sorted(wins, key=lambda x: (x[1], x[2])):
        out[key] = window_ticks(src, base, t0, w)
    soft = sum(src.used[k] for k in ncd_ticks.BY_SECONDS_ONLY)
    return fecha, out, dict(archivos_leidos=src.read, no_monotonos=src.non_mono, codigo_centenas=soft)


# ---------------------------------------------------------------- historia
def pre_rth_close(path, dates):
    """{fecha: cierre (ticks) del último minuto de la noche antes de las 09:30 ET} desde un _minutos.csv (varias filas del mismo
    minuto: la última del archivo)."""
    best = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = row["trade_date"]
            if d not in dates or row["segmento"] == "RTH":
                continue
            k = row["ny"][:16]
            if k >= f"{d} 09:30":
                continue
            cur = best.get(d)
            if cur is None or k >= cur[0]:
                best[d] = (k, fase_b.tk(row["cierre"]))
    return {d: v[1] for d, v in best.items()}


def ny_of_s(d, s):
    return f"{d} {bigtrades.hms(s)}"


def build_events(hist_path, ev_dir, say=print):
    """Días con motivo y eventos (uno por nivel, día y ventana) con toque, t1 y p1. Sin desenlace ni flujo."""
    rth = bigtrades.history_rows(hist_path)
    complete = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    days, ok = [], []
    for d in complete:
        r = rth[d]
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        rp = rth.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or fase_b.other_contract(r, rp):
            days.append(dict(fecha=d, contrato=r.get("contrato", ""), motivo="sin_referencia_del_mismo_contrato"))
        else:
            days.append(dict(fecha=d, contrato=r.get("contrato", ""), motivo="evaluable", ref=p))
            ok.append(d)
    say(f"   leyendo minutos (U de ayer, noche y cierre previo) de {len(ok)} días evaluables...")
    bar_files, night_files = {}, {}
    for d in ok:
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        bar_files.setdefault(rth[p]["minutos"], set()).add(p)
        night_files.setdefault(rth[d]["minutos"], set()).add(d)
    bars, night, pre = {}, {}, {}
    for fname, ds in bar_files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    for fname, ds in night_files.items():
        night.update(contexto.load_night_and_open(os.path.join(ev_dir, fname), ds))
        pre.update(pre_rth_close(os.path.join(ev_dir, fname), ds))
    say("   leyendo segundos...")
    secs = segundos.load_for(hist_path, ev_dir, set(ok))
    events = []
    for day in days:
        if day["motivo"] != "evaluable":
            continue
        d = day["fecha"]
        r, rp = rth[d], rth[day["ref"]]
        s = secs.get(d)
        if not s:
            day["motivo"] = "sin_segundos"
            continue
        if not bars.get(day["ref"]):
            day["motivo"] = "sin_minutos_de_ayer"
            continue
        u = fase_b.unit_ticks(bars[day["ref"]])
        day.update(u_ticks=u, apertura=s[0].o, cierre_previo=pre.get(d))
        lv = noche.night_levels(night.get(d, ([], None))[0], d)
        day["noche"] = "completa" if lv and lv[2] else ("incompleta" if lv else "sin_noche")
        levels = [("VAH", fase_b.tk(rp["vah"])), ("VAL", fase_b.tk(rp["val"])), ("POC", fase_b.tk(rp["poc"])),
                  ("MAX_AYER", fase_b.tk(rp["maximo"])), ("MIN_AYER", fase_b.tk(rp["minimo"]))]
        if lv and lv[2]:
            levels += [("MAX_NOCHE", lv[0]), ("MIN_NOCHE", lv[1])]
        day["toques"] = {}
        for name, level in levels:
            ev, why = find_touch(s, level, pre.get(d))
            day["toques"][name] = why
            if ev is None:
                continue
            for w in (WINDOW_S,) + OTHER_WINDOWS:
                t0 = ev["t0"]
                t1 = t0 + w
                p1 = price_before(s, ev["i"], t1)
                events.append(dict(fecha=d, contrato=r.get("contrato", ""), nivel=name, conjunto="PERFIL" if name in PROFILE else "NO_PERFIL", ventana=w,
                                   precio_nivel=level, apertura=s[0].o, cierre_previo=pre.get(d), d=ev["d"], llegada_por=ev["llegada_por"], i=ev["i"],
                                   t0=t0, t1=t1, t0_ny=s[ev["i"]].ny, t1_ny=ny_of_s(d, t1), p1=p1, u_ticks=u))
    return days, events, secs, rth


def attach_ticks(events, rth, db_root, procs, say=print):
    """Lee los ticks de cada ventana (un proceso por día) y agrega el flujo a cada evento. Devuelve info por día."""
    by_day = collections.defaultdict(list)
    for k, e in enumerate(events):
        by_day[e["fecha"]].append((k, e["t0"], e["ventana"]))
    tasks, info = [], {}
    for d, wins in sorted(by_day.items()):
        inst = bigtrades.db_instrument(rth[d].get("contrato", ""))
        folder = os.path.join(db_root, inst) if inst else None
        if not folder or not os.path.isdir(folder):
            for k, _, _ in wins:
                events[k]["tk"] = dict(estado="SIN_TICKS", motivo=f"no hay carpeta de ticks para {rth[d].get('contrato', '?')}")
            continue
        tasks.append((d, folder, bigtrades.nt_of_ny(d, 9, 30), wins))
    say(f"   ticks del disco: {len(tasks)} días, {sum(len(t[3]) for t in tasks)} ventanas, {procs} procesos...")
    done = 0
    if procs > 1:
        import multiprocessing as mp
        with mp.Pool(procs) as pool:
            for d, out, inf in pool.imap_unordered(day_task, tasks):
                info[d] = inf
                for k, res in out.items():
                    events[k]["tk"] = res
                done += 1
                if done % 20 == 0:
                    say(f"      {done} de {len(tasks)} días")
    else:
        for t in tasks:
            d, out, inf = day_task(t)
            info[d] = inf
            for k, res in out.items():
                events[k]["tk"] = res
    return info


def check_seconds(events, rth, ev_dir):
    """Compara las barras de 1 segundo armadas con los ticks de cada ventana contra el _segundos.csv de la captura."""
    files = collections.defaultdict(set)
    for e in events:
        files[rth[e["fecha"]]["segundos"]].add(e["fecha"])
    for name, ds in files.items():
        sec = bigtrades.load_seconds(os.path.join(ev_dir, name), ds)
        for e in events:
            if e["fecha"] not in ds:
                continue
            tk = e.get("tk") or {}
            if tk.get("estado") != "LEIDO":
                continue
            known = {s: v for s, v in sec[e["fecha"]].items() if e["t0"] <= s < e["t1"]}
            mine = tk["segundos"]
            keys = set(known) | set(mine)
            bad = sorted(s for s in keys if known.get(s) != mine.get(s))
            tk.update(segundos_ventana=len(keys), segundos_iguales=len(keys) - len(bad), segundos_distintos=bad)
            tk["estado"] = "VERIFICADO" if not bad else "SEGUNDOS_DISTINTOS"
        del sec


def classify(e):
    """F1, F1 (100), F2, F3 y P del evento (solo con ticks verificados)."""
    tk = e.get("tk") or {}
    e["estado_ticks"] = tk.get("estado", "SIN_TICKS")
    e["p"] = classify_p(e["p1"], e["precio_nivel"], e["d"])
    if e["estado_ticks"] != "VERIFICADO":
        e.update(f1="", f1_100="", f2="", f3="", r=None)
        return
    d = e["d"]
    e["f1"] = classify_f1(tk["o200"][0], tk["o200"][1], tk["o200"][2], d)
    e["f1_100"] = classify_f1(tk["o100"][0], tk["o100"][1], tk["o100"][2], d)
    e["f2"] = classify_f2(tk["compras"], tk["ventas"], d)
    e["r"] = ratio(tk["compras"], tk["ventas"], d)
    e["f3"] = classify_f3(e["f2"], e["p"])


def outcomes(events, secs):
    starts = {d: [b.s for b in s] for d, s in secs.items()}
    for e in events:
        s = secs[e["fecha"]]
        res, at = race(s, e["t1"], e["p1"], e["d"], e["u_ticks"], starts=starts[e["fecha"]])
        e.update(desenlace=res, fin_ny=at.ny if at else "", seg_hasta=(at.s - e["t1"]) if at else "")


# ---------------------------------------------------------------- informe
def pct(x):
    return f"{100 * x:.0f} %"


def rate_txt(k, n):
    if n == 0:
        return "sin resueltos"
    lo, hi = volumen_amt.wilson(k, n)
    return f"{k:3d}/{n:3d} = {pct(k / n):>5} ({pct(lo)}-{pct(hi)})"


def kn(evs, key, val):
    xs = [e for e in evs if e[key] == val and e["desenlace"] in RESOLVED]
    return sum(1 for e in xs if e["desenlace"] == "RECHAZA"), len(xs)


def hyp_rows(evs, key, ga, gb, contracts=CONTRACTS):
    """{contrato | TODOS: ((kA, nA), (kB, nB), p)}"""
    out = {}
    for c in list(contracts) + ["TODOS"]:
        sub = evs if c == "TODOS" else [e for e in evs if e["contrato"] == c]
        (ka, na), (kb, nb) = kn(sub, key, ga), kn(sub, key, gb)
        out[c] = ((ka, na), (kb, nb), fisher(ka, na - ka, kb, nb - kb))
    return out


def summary_row(bloque, hyp, c, ga, gb, row, ver=""):
    (ka, na), (kb, nb), p = row
    wa, wb = volumen_amt.wilson(ka, na), volumen_amt.wilson(kb, nb)
    f = lambda x: f"{x:.4f}" if x is not None else ""
    return [VERSION, bloque, hyp, c, ga, na, ka, f(ka / na) if na else "", f(wa[0]) if wa else "", f(wa[1]) if wa else "",
            gb, nb, kb, f(kb / nb) if nb else "", f(wb[0]) if wb else "", f(wb[1]) if wb else "",
            f(ka / na - kb / nb) if na and nb else "", f"{p:.6f}" if p is not None else "", ver]


def print_hyp(say, rows, ga, gb, contracts=CONTRACTS, indent="      "):
    say(f"{indent}{'contrato':10}  {ga + ': rechaza/resueltos (IC 95 %)':38}  {gb + ': rechaza/resueltos (IC 95 %)':38}  diferencia  Fisher p")
    for c in list(contracts) + ["TODOS"]:
        (ka, na), (kb, nb), p = rows[c]
        diff = f"{100 * (ka / na - kb / nb):+6.1f} pp" if na and nb else "     -   "
        say(f"{indent}{c:10}  {rate_txt(ka, na):38}  {rate_txt(kb, nb):38}  {diff:10}  {p:.4f}" if p is not None else
            f"{indent}{c:10}  {rate_txt(ka, na):38}  {rate_txt(kb, nb):38}  {diff:10}  -")


def classes_line(evs, key):
    vals = sorted({e[key] for e in evs})
    parts = []
    for v in vals:
        k, n = kn(evs, key, v)
        parts.append(f"{v} {rate_txt(k, n).strip()}")
    return " | ".join(parts)


def direction_all(rows, contracts=CONTRACTS):
    return all(rows[c][0][1] and rows[c][1][1] and rows[c][0][0] * rows[c][1][1] > rows[c][1][0] * rows[c][0][1] for c in contracts)


def hyp_block(say, evs, bloque, summary, decide=False, hyps=HYPS, f1_key="f1"):
    verdicts = {}
    for h, title, key, ga, gb in hyps:
        key = f1_key if key == "f1" else key
        rows = hyp_rows(evs, key, ga, gb)
        say(f"   ({h}) {title}: ¿{ga} rechaza más que {gb}?")
        print_hyp(say, rows, ga, gb)
        say(f"      todas las clases (TODOS): {classes_line(evs, key)}")
        ver = ""
        if decide:
            per = {c: rows[c][:2] for c in CONTRACTS}
            ver = verdict(per, rows["TODOS"][2])
            verdicts[h] = ver
            say(f"      VEREDICTO ({h}): {ver}   [sentido fijado en los 3 contratos: {'sí' if direction_all(rows) else 'no'} | "
                f">= {MIN_N} resueltos por grupo y contrato: {'sí' if all(rows[c][0][1] >= MIN_N and rows[c][1][1] >= MIN_N for c in CONTRACTS) else 'no'} | "
                f"p del conjunto < {ALPHA}: {'sí' if rows['TODOS'][2] is not None and rows['TODOS'][2] < ALPHA else 'no'}]")
        else:
            say(f"      (descriptivo) sentido fijado en los 3 contratos: {'sí' if direction_all(rows) else 'no'}")
        for c in list(CONTRACTS) + ["TODOS"]:
            summary.append(summary_row(bloque, h, c, ga, gb, rows[c], ver if (decide and c == "TODOS") else ("" if decide else "descriptivo")))
    return verdicts


def outcome_counts(evs):
    c = collections.Counter(e["desenlace"] for e in evs)
    return " | ".join(f"{k} {c.get(k, 0)}" for k in ("RECHAZA", "ATRAVIESA", "AMBIGUO", "SIN_RESOLVER"))


def coverage(say, days, events, info, with_outcome):
    ev_days = [d for d in days if d["motivo"] != "sin_referencia_del_mismo_contrato"]
    bad = collections.Counter(d["motivo"] for d in days if d["motivo"] not in ("evaluable",))
    say(f"Sesiones RTH COMPLETO con segundos: {len(days)} | evaluables (ayer COMPLETO y del mismo contrato): {len(ev_days)} | "
        + ", ".join(f"{k} {v}" for k, v in sorted(bad.items())))
    say("   por contrato: " + ", ".join(f"{c} {sum(1 for d in ev_days if d['contrato'] == c)}" for c in CONTRACTS)
        + f" | noche completa: {sum(1 for d in ev_days if d.get('noche') == 'completa')}")
    say("Primer toque por nivel (eventos) y contrato; motivos sin evento:")
    for name in PROFILE + OTHER:
        cnt = {c: sum(1 for e in events if e["nivel"] == name and e["ventana"] == WINDOW_S and e["contrato"] == c) for c in CONTRACTS}
        whys = collections.Counter(d["toques"][name] for d in ev_days if name in d.get("toques", {}) and d["toques"][name] != "evento")
        whys += collections.Counter("noche_no_completa" for d in ev_days if "toques" in d and name not in d["toques"])
        by = collections.Counter(e["llegada_por"] for e in events if e["nivel"] == name and e["ventana"] == WINDOW_S)
        say(f"   {name:9} " + " ".join(f"{c[4:]} {cnt[c]:3d}" for c in CONTRACTS) + f" | total {sum(cnt.values()):3d} | sin evento: "
            + (", ".join(f"{k} {v}" for k, v in sorted(whys.items())) or "-") + f" | lado por el cierre previo (abre en el nivel): {by.get('cierre_previo', 0)}")
    main = [e for e in events if e["ventana"] == WINDOW_S]
    st = collections.Counter((e["conjunto"], e["estado_ticks"]) for e in main)
    say("Ticks del disco, ventana de 60 s: " + ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(st.items())))
    for e in main:
        if e["estado_ticks"] != "VERIFICADO":
            tk = e.get("tk") or {}
            say(f"      {e['fecha']} {e['nivel']} {e['t0_ny'][11:]}: {e['estado_ticks']} {tk.get('motivo', '')}"
                + (f" segundos distintos {len(tk.get('segundos_distintos', []))} de {tk.get('segundos_ventana', '?')}" if tk.get("segundos_distintos") else ""))
    if info:
        say(f"   archivos por hora leídos: {sum(i['archivos_leidos'] for i in info.values())} | con horas no ordenadas: "
            f"{sum(i['no_monotonos'] for i in info.values())} | ticks con el código de volumen en centenas: {sum(i['codigo_centenas'] for i in info.values())}")
    if with_outcome:
        say("Desenlace (ventana de 60 s, ticks verificados), por contrato:")
        for conj in ("PERFIL", "NO_PERFIL"):
            for c in list(CONTRACTS) + ["TODOS"]:
                sub = [e for e in main if e["conjunto"] == conj and e["estado_ticks"] == "VERIFICADO" and (c == "TODOS" or e["contrato"] == c)]
                say(f"   {conj:9} {c:10} {len(sub):3d} eventos | {outcome_counts(sub)}")


def frequencies(say, events):
    """Solo frecuencias de clases y órdenes (sin desenlaces)."""
    for conj in ("PERFIL", "NO_PERFIL"):
        for w in (WINDOW_S,) + OTHER_WINDOWS:
            sub = [e for e in events if e["conjunto"] == conj and e["ventana"] == w and e["estado_ticks"] == "VERIFICADO"]
            say(f"{conj}, ventana {w} s: {len(sub)} eventos con ticks verificados")
            for c in list(CONTRACTS) + ["TODOS"]:
                s2 = sub if c == "TODOS" else [e for e in sub if e["contrato"] == c]
                n200 = collections.Counter(min(e["tk"]["o200"][0], 3) for e in s2)
                n100 = collections.Counter(min(e["tk"]["o100"][0], 3) for e in s2)
                parts = []
                for key in ("f1", "f1_100", "f2", "f3", "p"):
                    cc = collections.Counter(e[key] for e in s2)
                    parts.append(f"{key}: " + ", ".join(f"{k} {v}" for k, v in sorted(cc.items())))
                say(f"   {c:10} n {len(s2):3d} | órdenes >=200 en la ventana (0/1/2/3+): {n200[0]}/{n200[1]}/{n200[2]}/{n200[3]} | >=100: "
                    f"{n100[0]}/{n100[1]}/{n100[2]}/{n100[3]}")
                say("              " + " · ".join(parts))


def report(say, days, events, info, summary):
    say("")
    say("1) COBERTURA")
    coverage(say, days, events, info, True)
    main = [e for e in events if e["conjunto"] == "PERFIL" and e["ventana"] == WINDOW_S and e["estado_ticks"] == "VERIFICADO"]
    say("")
    say("2) HIPÓTESIS — PRINCIPAL (VAH, VAL y POC de ayer; ventana de 60 s; F1 >= 200). Tasa = RECHAZA / (RECHAZA + ATRAVIESA).")
    say(f"   Regla: CONFIRMA solo si va en el sentido fijado en los 3 contratos, cada grupo con >= {MIN_N} resueltos en cada contrato y "
        f"p del conjunto < {ALPHA}. Con menos de {MIN_N} en algún grupo: MUESTRA INSUFICIENTE. Si no: NO VALIDADO.")
    k, n = sum(1 for e in main if e["desenlace"] == "RECHAZA"), sum(1 for e in main if e["desenlace"] in RESOLVED)
    say(f"   Referencia, todos los eventos principales: {rate_txt(k, n).strip()} | " + " | ".join(
        f"{c} {rate_txt(*kn([e for e in main if e['contrato'] == c], 'conjunto', 'PERFIL')).strip()}" for c in CONTRACTS))
    verdicts = hyp_block(say, main, "PRINCIPAL", summary, decide=True)
    say("")
    say("3) ESTRATIFICADO POR EL CONTROL P (solo precio en t1: ORIGEN = p1 del lado de origen o en el nivel; OTRO_LADO = lo pasó)")
    rows = hyp_rows(main, "p", "ORIGEN", "OTRO_LADO")
    say("   Solo precio: ¿ORIGEN rechaza más que OTRO_LADO?")
    print_hyp(say, rows, "ORIGEN", "OTRO_LADO")
    for c in list(CONTRACTS) + ["TODOS"]:
        summary.append(summary_row("SOLO_PRECIO", "P", c, "ORIGEN", "OTRO_LADO", rows[c], "descriptivo"))
    for stratum in ("ORIGEN", "OTRO_LADO"):
        sub = [e for e in main if e["p"] == stratum]
        say(f"   Dentro de P = {stratum} ({len(sub)} eventos):")
        hyps = HYPS if stratum == "ORIGEN" else HYPS[:2]
        hyp_block(say, sub, f"ESTRATO_P_{stratum}", summary, hyps=hyps)
        if stratum == "OTRO_LADO":
            say("   (c) no aplica dentro de P = OTRO_LADO: la absorción exige p1 del lado de origen.")
    say("")
    say("4) SECUNDARIO (declarado de antemano; solo descriptivo, no cambia el veredicto)")
    say("4.1) F1 con umbral >= 100 (VAH, VAL y POC; ventana de 60 s)")
    hyp_block(say, main, "SEC_F1_100", summary, hyps=HYPS[:1], f1_key="f1_100")
    for w in OTHER_WINDOWS:
        sub = [e for e in events if e["conjunto"] == "PERFIL" and e["ventana"] == w and e["estado_ticks"] == "VERIFICADO"]
        say(f"4.{2 if w == 30 else 3}) Ventana de {w} s (VAH, VAL y POC): {len(sub)} eventos | {outcome_counts(sub)}")
        hyp_block(say, sub, f"SEC_VENTANA_{w}", summary)
    say("4.4) Cada nivel del perfil por separado (ventana de 60 s)")
    for name in PROFILE:
        sub = [e for e in main if e["nivel"] == name]
        say(f"   {name}: {len(sub)} eventos | {outcome_counts(sub)}")
        hyp_block(say, sub, f"SEC_NIVEL_{name}", summary)
    other = [e for e in events if e["conjunto"] == "NO_PERFIL" and e["ventana"] == WINDOW_S and e["estado_ticks"] == "VERIFICADO"]
    say(f"4.5) Niveles que NO salen del perfil (máximo y mínimo de la RTH de ayer; máximo y mínimo de la noche, ON-v1), ventana de 60 s: "
        f"{len(other)} eventos | {outcome_counts(other)}")
    k, n = sum(1 for e in other if e["desenlace"] == "RECHAZA"), sum(1 for e in other if e["desenlace"] in RESOLVED)
    say(f"   Referencia: {rate_txt(k, n).strip()}")
    hyp_block(say, other, "SEC_NO_PERFIL", summary)
    for name in OTHER:
        sub = [e for e in other if e["nivel"] == name]
        say(f"   {name}: {len(sub)} eventos | {outcome_counts(sub)}")
        hyp_block(say, sub, f"SEC_NIVEL_{name}", summary)
    return verdicts


# ---------------------------------------------------------------- comprobaciones con datos reales
def full_rth_groups(folder, d, threshold=BIG):
    """Órdenes agrupadas >= threshold que empiezan en la RTH de d, con la ruta del estudio (TickSource + rafagas.tick_groups) y un
    margen de 60 s a cada lado. [(hora NT, lado A/B/N, contratos, ejecuciones)]."""
    base, end = bigtrades.nt_of_ny(d, 9, 30), bigtrades.nt_of_ny(d, 16, 0)
    src = TickSource(folder)
    rows, missing = src.rows(base - MARGIN_S * SEC, end + MARGIN_S * SEC)
    groups = rafagas.tick_groups(rows, PAUSE_MS * MS)
    return [(g[0], g[2], g[3], g[4]) for g in groups if base <= g[0] < end and g[3] >= threshold], missing, len(rows)


def grouper_rth(folder, d, threshold=BIG):
    """Lo mismo con rafagas.disk_grouper (el agrupador de capturas, con textos, otra implementación)."""
    base, end = bigtrades.nt_of_ny(d, 9, 30), bigtrades.nt_of_ny(d, 16, 0)
    gr, rows, missing = rafagas.disk_grouper(folder, base - MARGIN_S * SEC, end + MARGIN_S * SEC, threshold, PAUSE_MS)
    side = {"ASK": "A", "BID": "B"}
    return [(rafagas.local_units(r["nt_time"]), side.get(r["lado"], "N"), r["volumen"], r["eventos"]) for r in gr.rows
            if base <= rafagas.local_units(r["nt_time"]) < end]


def register_rth(path, d):
    side = {"ASK": "A", "BID": "B"}
    out = []
    for r in bigtrades.load_marks(path):
        if r["trade_date"] == d and r["tramo"] in ("APERTURA", "RESTO_RTH"):
            out.append((rafagas.local_units(r["nt_time"]), side.get(r["lado"], "N"), int(r["volumen"]), int(r["eventos"])))
    return out


def verification(say, events, db_root, ev_dir, rth):
    ok = True
    say("COMPROBACIONES CON DATOS REALES")
    for w in (WINDOW_S,) + OTHER_WINDOWS:
        sub = [e for e in events if e["ventana"] == w]
        read = [e for e in sub if (e.get("tk") or {}).get("estado") in ("VERIFICADO", "SEGUNDOS_DISTINTOS")]
        same = sum(1 for e in read if e["tk"]["estado"] == "VERIFICADO")
        nsec = sum(e["tk"]["segundos_ventana"] for e in read)
        nsame = sum(e["tk"]["segundos_iguales"] for e in read)
        no_tk = len(sub) - len(read)
        say(f"1) Ventana de {w} s: {len(sub)} eventos | sin ticks {no_tk} | con ticks {len(read)}: segundos de la ventana iguales al _segundos.csv "
            f"(apertura, máximo, mínimo, cierre, volumen y operaciones) en {same} eventos, distintos en {len(read) - same} | segundos comparados {nsec:,}, "
            f"iguales {nsame:,}, distintos {nsec - nsame:,}")
        ok = ok and len(read) == same
        p1_bad = sum(1 for e in read if e["tk"]["estado"] == "VERIFICADO" and e["tk"]["segundos"][max(e["tk"]["segundos"])][3] != e["p1"])
        say(f"   p1 desde los ticks (último tick antes de t1) = p1 desde los segundos: {same - p1_bad} de {same} verificados")
        ok = ok and p1_bad == 0
        marg = collections.Counter(e["tk"]["margen_s"] for e in read)
        say(f"   margen leído después de la ventana para no cortar órdenes (s): " + ", ".join(f"{k} s en {v}" for k, v in sorted(marg.items())))
    # 2) órdenes agrupadas: ruta del estudio contra rafagas.py (Grouper) y contra el registro de la gráfica
    reg_name, reg_contract, reg_date = REGISTRO
    dates = [(reg_date, reg_contract, os.path.join(ev_dir, reg_name))]
    for c in CONTRACTS:
        ds = sorted({e["fecha"] for e in events if e["contrato"] == c and e["ventana"] == WINDOW_S})
        if ds:
            dates.append((ds[len(ds) // 2], c, None))
    for d, c, reg in dates:
        folder = os.path.join(db_root, bigtrades.db_instrument(c))
        mine, missing, nrows = full_rth_groups(folder, d)
        theirs = grouper_rth(folder, d)
        eq = mine == theirs
        vol = sum(x[2] for x in mine)
        line = (f"2) {d} ({c}, RTH, {nrows:,} ticks leídos): órdenes >= {BIG} con la ruta del estudio {len(mine)} ({vol:,} contratos) | rafagas.py (Grouper) "
                f"{len(theirs)} | iguales en hora de inicio, lado, contratos y ejecuciones: {'sí' if eq else 'NO'}")
        ok = ok and eq and not missing
        if reg and os.path.exists(reg):
            rr = register_rth(reg, d)
            eq2 = mine == rr
            line += f" | registro de la gráfica (C#, {os.path.basename(reg)}) {len(rr)}: {'iguales' if eq2 else 'DISTINTAS'}"
            ok = ok and eq2
            if not eq2:
                a, b = set(mine), set(rr)
                line += f" (solo en el estudio {len(a - b)}, solo en la gráfica {len(b - a)})"
        say(line)
        if not eq:
            a, b = set(mine), set(theirs)
            say(f"      solo en el estudio {sorted(a - b)[:5]} | solo en rafagas {sorted(b - a)[:5]}")
        # 3) las ventanas de esa fecha: órdenes que empiezan en la ventana, desde la lectura con margen contra la lectura de la RTH entera
        if reg is None:
            n = same = 0
            for e in events:
                if e["fecha"] != d or (e.get("tk") or {}).get("estado") not in ("VERIFICADO", "SEGUNDOS_DISTINTOS"):
                    continue
                base = bigtrades.nt_of_ny(d, 9, 30)
                T0, T1 = base + e["t0"] * SEC, base + e["t1"] * SEC
                sel = [x for x in mine if T0 <= x[0] < T1]
                exp = (len(sel), sum(x[2] for x in sel if x[1] == "A"), sum(x[2] for x in sel if x[1] == "B"), sum(x[2] for x in sel if x[1] == "N"))
                n += 1
                same += exp == tuple(e["tk"]["o200"])
            say(f"3) {d}: órdenes >= {BIG} de cada ventana (lectura con margen) contra las de la RTH entera: {same} de {n} ventanas iguales")
            ok = ok and same == n
    return ok


# ---------------------------------------------------------------- salida
EVENT_COLS = ["version", "conjunto", "nivel", "ventana_s", "fecha", "contrato", "precio_nivel", "apertura_rth", "cierre_previo", "llegada", "llegada_por",
              "sentido_rechazo", "t0_ny", "t1_ny", "p1", "u_ticks", "rechazo_en", "atraviesa_en", "estado_ticks", "motivo_ticks", "ticks_ventana",
              "segundos_ventana", "segundos_iguales", "compras", "ventas", "sin_lado", "r", "ordenes_200", "ask_200", "bid_200", "sin_lado_200",
              "neto_200_sentido", "f1", "ordenes_100", "ask_100", "bid_100", "sin_lado_100", "neto_100_sentido", "f1_100", "f2", "p", "f3",
              "desenlace", "fin_ny", "segundos_hasta_desenlace", "margen_s", "archivos"]
SUMMARY_COLS = ["version", "bloque", "hipotesis", "contrato", "grupo_a", "resueltos_a", "rechaza_a", "tasa_a", "ic_a_bajo", "ic_a_alto",
                "grupo_b", "resueltos_b", "rechaza_b", "tasa_b", "ic_b_bajo", "ic_b_alto", "diferencia", "p_fisher", "veredicto"]


def px(t):
    return f"{t * TICK:.2f}" if t is not None else ""


def event_row(e):
    tk = e.get("tk") or {}
    d = e["d"]
    o2, o1 = tk.get("o200", ("", "", "", "")), tk.get("o100", ("", "", "", ""))
    ver = e["estado_ticks"] in ("VERIFICADO", "SEGUNDOS_DISTINTOS")
    return [VERSION, e["conjunto"], e["nivel"], e["ventana"], e["fecha"], e["contrato"], px(e["precio_nivel"]), px(e["apertura"]), px(e["cierre_previo"]),
            "DESDE_ARRIBA" if d > 0 else "DESDE_ABAJO", e["llegada_por"], "ARRIBA" if d > 0 else "ABAJO", e["t0_ny"], e["t1_ny"], px(e["p1"]),
            f"{e['u_ticks']:g}", f"{(e['p1'] + d * RACE_U * e['u_ticks']) * TICK:.2f}", f"{(e['p1'] - d * RACE_U * e['u_ticks']) * TICK:.2f}",
            e["estado_ticks"], tk.get("motivo", ""), tk.get("ticks", ""), tk.get("segundos_ventana", ""), tk.get("segundos_iguales", ""),
            tk.get("compras", ""), tk.get("ventas", ""), tk.get("sin_lado", ""), f"{e['r']:.4f}" if e.get("r") is not None else "",
            o2[0], o2[1], o2[2], o2[3], d * (o2[1] - o2[2]) if ver else "", e["f1"], o1[0], o1[1], o1[2], o1[3], d * (o1[1] - o1[2]) if ver else "",
            e["f1_100"], e["f2"], e["p"], e["f3"], e.get("desenlace", ""), e.get("fin_ny", ""), e.get("seg_hasta", ""), tk.get("margen_s", ""),
            "|".join(tk.get("archivos", []))]


def run(argv, freq_only):
    _low_priority()
    hist_path = argv[argv.index("--historia") + 1]
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    db_root = argv[argv.index("--db") + 1] if "--db" in argv else DEFAULT_DB
    procs = int(argv[argv.index("--procesos") + 1]) if "--procesos" in argv else 4
    lines, log = [], []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    def note(s=""):
        log.append(s)
        print(s, flush=True)

    t_start = datetime.now()
    note(f"confirmacion.py {VERSION} — {'FRECUENCIAS (sin desenlaces)' if freq_only else 'estudio'} — {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    days, events, secs, rth = build_events(hist_path, ev_dir, note)
    info = attach_ticks(events, rth, db_root, procs, note)
    note("   comparando los segundos de cada ventana con el _segundos.csv...")
    check_seconds(events, rth, ev_dir)
    for e in events:
        classify(e)
    if freq_only:
        say(f"CONFIRMACIÓN {VERSION} — COBERTURA Y FRECUENCIAS (NO se calcularon desenlaces)   confirmacion.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        coverage(say, days, events, info, False)
        say("")
        frequencies(say, events)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "confirmacion_frecuencias.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"Archivo: {os.path.join(out_dir, 'confirmacion_frecuencias.txt')}")
        return 0
    outcomes(events, secs)
    say(f"CONFIRMACIÓN {VERSION} — ¿el flujo del primer minuto en el VAH, VAL o POC de ayer dice si el precio va a rechazar?   "
        f"confirmacion.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Ficha fijada ANTES de ver desenlaces: README, «Confirmación — CONF-v1». Medición de tasas; no simula entradas.")
    summary = []
    verdicts = report(say, days, events, info, summary)
    say("")
    say("VEREDICTOS (ficha): " + " | ".join(f"({h}) {verdicts[h]}" for h, *_ in HYPS))
    vlines = []

    def vsay(s=""):
        vlines.append(s)
        print(s, flush=True)

    vsay(f"CONFIRMACIÓN {VERSION} — comprobaciones   confirmacion.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    vok = verification(vsay, events, db_root, ev_dir, rth)
    vsay("Resultado: " + ("OK" if vok else "REVISAR"))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "confirmacion_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(EVENT_COLS)
        order = {n: i for i, n in enumerate(PROFILE + OTHER)}
        for e in sorted(events, key=lambda e: (e["ventana"] != WINDOW_S, e["ventana"], e["fecha"], order[e["nivel"]])):
            w.writerow(event_row(e))
    with open(os.path.join(out_dir, "confirmacion_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SUMMARY_COLS)
        w.writerows(summary)
    with open(os.path.join(out_dir, "confirmacion_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "confirmacion_verificacion.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(vlines) + "\n")
    print("Archivos: confirmacion_resultados.txt, confirmacion_eventos.csv, confirmacion_resumen.csv, confirmacion_verificacion.txt en " + out_dir)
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
        hh, rem = divmod(segundos.RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", o, h, l, c
        return b

    # --- toque y lado de llegada (nivel 1000)
    above = [sb(0, 1010, 1012, 1005, 1008), sb(100, 1008, 1009, 1001, 1002), sb(200, 1002, 1003, 1000, 1001)]
    ev, why = find_touch(above, 1000)
    check(ev is not None and ev["t0"] == 200 and ev["d"] == +1 and ev["llegada_por"] == "apertura", "abre arriba: toca cuando el mínimo llega a 1000 (1001 no) -> DESDE_ARRIBA")
    below = [sb(0, 990, 995, 988, 994), sb(50, 994, 999, 994, 998), sb(70, 998, 1003, 997, 1002)]
    ev, _ = find_touch(below, 1000)
    check(ev["t0"] == 70 and ev["d"] == -1, "abre abajo: toca cuando el máximo llega a 1000 o más (salta 1000 sin negociarlo: cuenta) -> DESDE_ABAJO")
    at = [sb(0, 1000, 1002, 998, 1001)]
    ev1, _ = find_touch(at, 1000, 1004)
    ev2, _ = find_touch(at, 1000, 996)
    ev3, why3 = find_touch(at, 1000, 1000)
    ev4, why4 = find_touch(at, 1000, None)
    check(ev1["t0"] == 0 and ev1["d"] == +1 and ev1["llegada_por"] == "cierre_previo" and ev2["d"] == -1 and ev3 is None and why3 == "abre_en_el_nivel_sin_lado"
          and ev4 is None, "abre justo en el nivel: toque en el primer segundo; el lado sale del cierre previo (en el nivel o sin dato: no cuenta)")
    ev, why = find_touch([sb(0, 1010, 1012, 1005, 1008), sb(LAST_S, 1005, 1005, 999, 1000)], 1000)
    check(ev is None and why == "sin_toque", "un toque a las 15:30:00 ya no cuenta")
    ev, _ = find_touch([sb(0, 1010, 1012, 1005, 1008), sb(LAST_S - 1, 1005, 1005, 1000, 1000)], 1000)
    check(ev is not None and ev["t0"] == LAST_S - 1, "un toque a las 15:29:59 cuenta")
    ev, why = find_touch([sb(0, 1010, 1012, 1005, 1008)], 1000)
    check(ev is None and why == "sin_toque", "no llega al nivel -> sin toque")
    # --- ventana y p1: toque en s=200, t1 = 260
    day = [sb(0, 1010, 1012, 1005, 1008), sb(200, 1002, 1003, 1000, 1001), sb(230, 1001, 1020, 1001, 1004), sb(259, 1004, 1004, 1002, 1003),
           sb(260, 1003, 1011, 999, 1000), sb(300, 1000, 1005, 993, 995)]
    check(price_before(day, 1, 260) == 1003 and price_before(day, 1, 230) == 1001 and price_before(day, 1, 201) == 1001,
          "p1 = cierre del último segundo antes de t1 (el segundo t1 no cuenta)")
    # --- carrera desde t1 y desde p1 (U = 5 -> 2U = 10; p1 = 1003: rechazo en 1013, atraviesa en 993)
    st = [b.s for b in day]
    res, at_ = race(day, 260, 1003, +1, 5, starts=st)
    check(res == "ATRAVIESA" and at_.s == 300, "1011 no llega a 1013; 993 llega a p1 - 2U a los 40 s de t1 -> ATRAVIESA; lo de la ventana (1020 a las 230) no cuenta")
    res_lvl, _ = race(day, 260, 1000, +1, 5, starts=st)
    check(res_lvl == "RECHAZA" and res_lvl != res, "CONTROL NEGATIVO: medir la carrera desde el nivel (1000) en vez de p1 cambia el desenlace")
    res, at_ = race([sb(260, 1003, 1012, 994, 1000), sb(300, 1000, 1013, 1000, 1010)], 260, 1003, +1, 5)
    check(res == "RECHAZA" and at_.s == 300, "1012 no llega a 1013; después llega a p1 + 2U -> RECHAZA")
    res, _ = race([sb(260, 1003, 1013, 993, 1000)], 260, 1003, +1, 5)
    check(res == "AMBIGUO", "los dos en el mismo segundo -> AMBIGUO")
    res, _ = race([sb(260, 1003, 1012, 994, 1000), sb(260 + RACE_S, 1000, 1020, 1000, 1020)], 260, 1003, +1, 5)
    check(res == "SIN_RESOLVER", "lo que pasa 60 minutos después de t1 no cuenta -> SIN_RESOLVER")
    t1 = LAST_S + 59
    res_a, _ = race([sb(EXIT_S - 1, 1003, 1013, 1003, 1013)], t1, 1003, +1, 5)
    res_b, _ = race([sb(EXIT_S, 1003, 1013, 1003, 1013)], t1, 1003, +1, 5)
    check(res_a == "RECHAZA" and res_b == "SIN_RESOLVER", "la carrera termina a las 15:55 (15:54:59 cuenta; 15:55:00 no)")
    res, _ = race([sb(260, 1003, 1011, 993, 1000)], 260, 1003, -1, 5)
    check(res == "RECHAZA", "desde abajo: el rechazo es hacia abajo (p1 - 2U = 993)")
    res, _ = race([sb(260, 1003, 1013, 994, 1000)], 260, 1003, -1, 5)
    check(res == "ATRAVIESA", "desde abajo: llegar a p1 + 2U es atravesar")
    res, _ = race([sb(260, 1003, 1013, 1003, 1010)], 260, 1003, +1, 5.5)
    check(res == "SIN_RESOLVER", "U con medio tick: 2U = 11, 1013 no llega a 1014")
    # --- flujo de la ventana con ticks (base = 09:30 ET; ventana [200 s, 260 s))
    base = ncd_ticks.from_dt(datetime(2026, 11, 24, 11, 30))
    T0, T1 = base + 200 * SEC, base + 260 * SEC
    A = lambda t, p, v: (t, p, v, p - 1, p)       # al ask: compra
    B = lambda t, p, v: (t, p, v, p, p + 1)       # al bid: venta
    rows = [A(T0 - 1, 1000, 1000), A(T0, 1000, 55), B(T0 + SEC, 999, 45), (T0 + 2 * SEC, 1000, 7, 998, 1001), B(T1, 999, 1000)]
    inside = [r for r in rows if T0 <= r[0] < T1]
    fl = flow_of(inside)
    check(fl == dict(compras=55, ventas=45, sin_lado=7), "ventana [t0, t1): el tick de t0 entra; el anterior y el de t1 no; dentro del spread = sin lado")
    check(classify_f2(55, 45, +1) == "A_FAVOR" and classify_f2(55, 45, -1) == "EN_CONTRA" and abs(ratio(55, 45, +1) - 0.10) < 1e-12,
          "F2: r = +0,10 exacto -> A_FAVOR (desde abajo, -0,10 -> EN_CONTRA)")
    check(classify_f2(54, 46, +1) == "PAREJO" and classify_f2(45, 55, +1) == "EN_CONTRA" and classify_f2(0, 0, +1) == "PAREJO", "F2: 0,08 PAREJO; -0,10 EN_CONTRA; sin lado PAREJO")
    check(classify_f2(55, 45, +1, strict=True) == "PAREJO", "CONTROL NEGATIVO: con > en vez de >= el borde de 0,10 cambia de clase")
    fl_inc = flow_of([r for r in rows if T0 <= r[0] <= T1])
    check(classify_f2(fl_inc["compras"], fl_inc["ventas"], +1) != classify_f2(fl["compras"], fl["ventas"], +1),
          "CONTROL NEGATIVO: cerrar la ventana en t1 (incluir el tick de t1) cambia F2")
    g = rafagas.tick_groups(rows, PAUSE_MS * MS)
    check(orders_in(g, T0, T1, BIG) == (0, 0, 0, 0) and classify_f1(*orders_in(g, T0, T1, BIG)[:3], +1) == "SIN_ORDEN",
          "F1: la orden de 1.055 empezó antes de t0 y la de t1 empieza en t1 -> ninguna empieza en la ventana -> SIN_ORDEN")
    check(any(gg[3] == 1055 for gg in g) and sum(1 for gg in g if gg[0] < T1 and gg[1] >= T0 and gg[3] >= BIG) >= 1,
          "CONTROL NEGATIVO: contar las órdenes que solo se superponen con la ventana daría una orden")
    rows = [A(T1 - 20 * MS, 1000, 120), A(T1 + 10 * MS, 1001, 130)]
    g = rafagas.tick_groups(rows, PAUSE_MS * MS)
    o = orders_in(g, T0, T1, BIG)
    check(o == (1, 250, 0, 0) and classify_f1(*o[:3], +1) == "A_FAVOR" and classify_f1(*o[:3], -1) == "EN_CONTRA"
          and flow_of([r for r in rows if T0 <= r[0] < T1])["compras"] == 120,
          "F1: empieza dentro y termina después de t1 -> cuenta entera (250); F2 solo ve los 120 de adentro")
    check(orders_in(g, T0, T1, 251)[0] == 0 and orders_in(g, T0, T1, 250)[0] == 1, "umbral: 250 cuenta con >= 250 y no con >= 251")
    rows50 = [A(T0 + SEC, 1000, 150), A(T0 + SEC + 50 * MS, 1000, 150)]
    rows51 = [A(T0 + SEC, 1000, 150), A(T0 + SEC + 51 * MS, 1000, 150)]
    check(orders_in(rafagas.tick_groups(rows50, PAUSE_MS * MS), T0, T1, BIG)[0] == 1 and orders_in(rafagas.tick_groups(rows51, PAUSE_MS * MS), T0, T1, BIG)[0] == 0,
          "pausa: 50 ms exactos = misma orden (300); 51 ms = dos de 150 -> ninguna >= 200")
    check(orders_in(rafagas.tick_groups(rows51, 51 * MS), T0, T1, BIG)[0] == 1, "CONTROL NEGATIVO: con pausa 51 ms los dos tramos se unen")
    rows = [A(T0 + SEC, 1000, 300), B(T0 + 3 * SEC, 999, 300)]
    o = orders_in(rafagas.tick_groups(rows, PAUSE_MS * MS), T0, T1, BIG)
    check(o == (2, 300, 300, 0) and classify_f1(*o[:3], +1) == "MIXTA", "F1: 300 al ask y 300 al bid -> MIXTA")
    rows = [B(T0 + SEC, 999, 250)]
    o = orders_in(rafagas.tick_groups(rows, PAUSE_MS * MS), T0, T1, BIG)
    check(classify_f1(*o[:3], +1) == "EN_CONTRA" and classify_f1(*o[:3], -1) == "A_FAVOR", "F1: 250 al bid: en contra si el rechazo es hacia arriba; a favor si es hacia abajo")
    rows = [(T0, 1002, 5, 1000, 1001), (T0, 999, 3, 1000, 1001), (T0, 1000, 4, 1000, 1000), (T0, 1000, 2, 1001, 1000)]
    check(flow_of(rows) == dict(compras=5, ventas=3, sin_lado=6), "lado: arriba del ask compra, abajo del bid venta, bid = ask o cruzado: sin lado")
    # --- P y F3 (nivel 1000)
    check(classify_p(1000, 1000, +1) == "ORIGEN" and classify_p(1001, 1000, +1) == "ORIGEN" and classify_p(999, 1000, +1) == "OTRO_LADO"
          and classify_p(1000, 1000, -1) == "ORIGEN" and classify_p(999, 1000, -1) == "ORIGEN" and classify_p(1001, 1000, -1) == "OTRO_LADO",
          "P: en el nivel o del lado de origen = ORIGEN; pasado = OTRO_LADO")
    check(classify_f3("EN_CONTRA", "ORIGEN") == "ABSORCION" and classify_f3("EN_CONTRA", "OTRO_LADO") == "NO" and classify_f3("PAREJO", "ORIGEN") == "NO"
          and classify_f3("A_FAVOR", "ORIGEN") == "NO", "F3: absorción = delta en contra y el precio no pasó el nivel")
    # --- segundos desde ticks
    sx = seconds_of([A(T0 + 5, 1000, 2), B(T0 + 10, 998, 1), A(T0 + SEC - 1, 1001, 3), A(T0 + SEC, 1002, 1)], base)
    check(sx == {200: [1000, 1001, 998, 1001, 6, 3], 201: [1002, 1002, 1002, 1002, 1, 1]}, "segundos desde ticks: apertura, máximo, mínimo, cierre, volumen y operaciones")
    # --- estadística
    lo, hi = volumen_amt.wilson(5, 10)
    lo0, hi0 = volumen_amt.wilson(0, 10)
    check(abs(lo - 0.2366) < 5e-4 and abs(hi - 0.7634) < 5e-4 and lo0 == 0.0 and abs(hi0 - 0.2775) < 5e-4, "Wilson 95 %: 5/10 -> 23,7-76,3 %; 0/10 -> 0-27,8 %")
    check(abs(fisher(3, 1, 1, 3) - 0.4857142857) < 1e-9, "Fisher: tabla del té [[3,1],[1,3]] -> p = 0,4857")
    check(abs(fisher(1, 9, 11, 3) - 0.0027594) < 1e-6, "Fisher: [[1,9],[11,3]] -> p = 0,00276")
    check(abs(fisher(10, 0, 0, 10) - 2 / math.comb(20, 10)) < 1e-15 and fisher(0, 0, 3, 4) is None and abs(fisher(5, 5, 5, 5) - 1.0) < 1e-12,
          "Fisher: separación total, margen vacío (None) y tabla igual (p = 1)")
    big = lambda ka, kb: {c: ((ka, 40), (kb, 40)) for c in CONTRACTS}
    check(verdict(big(28, 18), 0.01) == "CONFIRMA" and verdict(big(28, 18), 0.02) == "NO VALIDADO", "veredicto: sentido en los 3, n >= 30 y p < 0,0167 -> CONFIRMA; p 0,02 -> NO VALIDADO")
    pc = big(28, 18)
    pc["MNQ_SEP26"] = ((18, 40), (18, 40))
    check(verdict(pc, 0.001) == "NO VALIDADO", "veredicto: empate en un contrato -> NO VALIDADO")
    pc["MNQ_SEP26"] = ((17, 40), (18, 40))
    check(verdict(pc, 0.001) == "NO VALIDADO", "veredicto: sentido contrario en un contrato -> NO VALIDADO")
    pc = big(28, 18)
    pc["MNQ_DEC26"] = ((25, 29), (18, 40))
    check(verdict(pc, 0.001) == "MUESTRA INSUFICIENTE", "veredicto: 29 resueltos en un grupo -> MUESTRA INSUFICIENTE")
    check(verdict({c: ((28, 40), (18, 40)) for c in CONTRACTS[:2]}, 0.001) == "MUESTRA INSUFICIENTE", "veredicto: falta un contrato -> MUESTRA INSUFICIENTE")
    check(verdict(big(28, 18), 0.0167) == "NO VALIDADO", "veredicto: p = 0,0167 exacto no alcanza (< 0,0167)")
    print(f"AUTOPRUEBA confirmacion ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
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
