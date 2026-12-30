"""FASE B — Evaluador de la hipótesis H1 "rechazo del área de valor previa" (reglas fijadas ANTES de mirar resultados).

Es una medición sobre datos pasados, no una estrategia ni una promesa de resultado. No envía órdenes.
Parámetros fijos (versión H1-v1). Cambiarlos después de ver resultados invalida la medición (sobreajuste).

Datos
- Niveles: evidencia/historia_niveles.csv (mnq.ps1 historia). Barras de 1 minuto con perfil de la captura elegida.
- Referencia del día D: perfil RTH de la sesión hábil anterior P (lunes -> viernes). Se usan VAH, VAL y POC de P.
- Se evalúa D solo si RTH de P y RTH de D están COMPLETO. Si P no es el día hábil anterior (hueco o feriado), no se evalúa.

Contexto en 5 minutos (barras alineadas a 09:30 ET, armadas con las barras de 1 minuto de RTH)
- VENTA (rechazo arriba). Sonda: una barra de 5 min con máximo >= VAH + 4 ticks. Desde la sonda, el extremo es el máximo alcanzado.
  Rechazo: una barra de 5 min (la de la sonda u otra) cierra < VAH. Si cierran 7 barras seguidas sin volver (más de 6, = 30 min)
  es ACEPTACIÓN fuera del valor y el lado queda descartado ese día.
- COMPRA (rechazo abajo): simétrico con VAL (mínimo <= VAL - 4 ticks; cierre > VAL).

Gatillo en 1 minuto (dentro de los 15 minutos siguientes al cierre de la barra de rechazo)
- VENTA: el primer minuto que cierra < mínimo de la barra de 5 min de rechazo. COMPRA: cierra > máximo de esa barra.
- Si antes del gatillo un minuto supera el extremo de la sonda (VENTA: máximo > extremo; COMPRA: mínimo < extremo), se cancela
  y el lado vuelve a esperar una sonda nueva. Si pasan 15 minutos sin gatillo, también.
- Entrada: cierre del minuto gatillo con 1 tick de deslizamiento en contra. Solo con el minuto gatillo terminando <= 15:30 ET.
- Stop: extremo de la sonda + 2 ticks (COMPRA: - 2 ticks); al ejecutarse, 1 tick más de deslizamiento.
- Objetivo: POC de P (orden límite: cuenta como ejecutada solo si el precio lo atraviesa por 1 tick).
- Se descarta la señal si la recompensa (entrada -> POC) es menor que el riesgo (entrada -> stop): R:R mínimo 1.
- Cierre por tiempo: al cierre del minuto que termina 15:55 ET. Máximo UNA operación por día (la primera que se dispara). 1 MNQ.
- Si en un mismo minuto se tocan stop y objetivo, se asume el stop (supuesto conservador; se marca "ambiguo").

Confirmación de flujo (H1-F), solo con flujo VALIDADO (por defecto RT_LIVE; el delta histórico está NO VALIDADO)
- VENTA confirmada si el delta del minuto gatillo es < 0; COMPRA si es > 0. Se informa con delta estricto y con barridos.
- En histórico queda "NO_EVALUABLE": la parte de flujo de la hipótesis no se puede medir con Tick Replay.

Control (no es una prueba de ventaja): las mismas entradas con la misma distancia de stop y objetivo pero dirección al azar
(2000 repeticiones, semilla fija). Si el resultado real no se distingue del control, no hay evidencia de nada.

H1-v2 (fijada el 27/11/2026 ANTES de tener operaciones; la v1 dio 0 operaciones y se conserva tal cual):
MNQ se movía una mediana de 31-42 puntos por minuto (23-25/11), así que 4 ticks de sonda y 2 de stop eran ruido.
Única diferencia con v1, en unidades de U = rango mediano de 1 minuto (máximo - mínimo) de la RTH de P, conocido antes del día:
- Sonda: máximo >= VAH + redondeo(1,0 x U) (COMPRA: mínimo <= VAL - redondeo(1,0 x U)).
- Stop: extremo de la sonda +/- redondeo(0,25 x U). Redondeo = piso(x + 0,5), mínimo 1 tick.
Todo lo demás (rechazo, aceptación, gatillo, entrada, objetivo POC, R:R >= 1, horarios, supuestos) es igual a v1.
La misma lógica está en C# (src/H1Core.cs) para el indicador de la gráfica, y se contrasta contra esta.

Uso:
  python -I -X utf8 tools/fase_b.py --historia evidencia/historia_niveles.csv --dir evidencia [--comision-usd 0]
                                    [--flujo-validado RT_LIVE[,RT_PLAYBACK]] [--salida evidencia]
"""
import csv
import math
import os
import random
import sys
from datetime import date, datetime, timedelta

VERSION = "H1-v1"
VERSIONS = ("H1-v1", "H1-v2")
V2_PROBE_U = 1.0
V2_STOP_U = 0.25
TICK = 0.25
USD_PER_TICK = 0.50                   # MNQ: 2 USD por punto
PROBE_TICKS = 4
ACCEPT_BARS = 6
TRIGGER_MINUTES = 15
STOP_BUFFER_TICKS = 2
SLIPPAGE_TICKS = 1
MIN_RR = 1.0
ENTRY_LAST_END = 360                  # minutos desde 09:30 -> 15:30 ET (fin del minuto gatillo)
EXIT_END = 385                        # 15:55 ET
CONTROL_REPS = 2000
BOOT_REPS = 5000
MIN_N = 30


def tk(s):
    return int(round(float(s) / TICK))


def unit_ticks(bars):
    """U: rango mediano de 1 minuto (máximo - mínimo, en ticks) de una sesión. Mediana par = promedio de los dos centrales."""
    r = sorted(b.h - b.l for b in bars)
    n = len(r)
    if n == 0:
        return None
    return r[n // 2] if n % 2 else (r[n // 2 - 1] + r[n // 2]) / 2


def scaled(u, mult):
    """Redondeo fijo (piso(x + 0,5)), mínimo 1 tick. Igual en C# (H1Core.Scaled)."""
    return max(1, int(math.floor(mult * u + 0.5)))


def params_for(version, prev_bars):
    """(ticks de sonda, ticks de colchón del stop, U) de la versión. None si v2 no tiene U del día anterior."""
    if version == "H1-v1":
        return PROBE_TICKS, STOP_BUFFER_TICKS, None
    u = unit_ticks(prev_bars)
    if u is None:
        return None
    return scaled(u, V2_PROBE_U), scaled(u, V2_STOP_U), u


def prev_weekday(d):
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


class Bar:
    __slots__ = ("m", "ny", "o", "h", "l", "c", "vol", "buy", "sell", "bs", "ss", "src")


def bar_end_s(b):
    """Fin de la barra en segundos desde las 09:30: minutos (m + 1) * 60; barras de 1 segundo (segundos.SBar) su end_s."""
    e = getattr(b, "end_s", None)
    return (b.m + 1) * 60 if e is None else e


def load_minutes(path, dates):
    """Barras RTH de las fechas pedidas, fusionando filas del mismo minuto (en orden de archivo)."""
    out = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["segmento"] != "RTH":
                continue
            d = row["trade_date"]
            if d not in out:
                continue
            ny = row["ny"]
            m = int(ny[11:13]) * 60 + int(ny[14:16]) - (9 * 60 + 30)
            b = out[d].get(m)
            if b is None:
                b = Bar()
                b.m, b.ny, b.o, b.h, b.l = m, ny, tk(row["apertura"]), tk(row["maximo"]), tk(row["minimo"])
                b.vol = b.buy = b.sell = b.bs = b.ss = 0
                b.src = set()
                out[d][m] = b
            b.h = max(b.h, tk(row["maximo"]))
            b.l = min(b.l, tk(row["minimo"]))
            b.c = tk(row["cierre"])
            b.vol += int(row["volumen"])
            b.buy += int(row["compra_estricta"])
            b.sell += int(row["venta_estricta"])
            b.bs += int(row["barrido_compra"])
            b.ss += int(row["barrido_venta"])
            b.src.add(row["fuente"])
    return {d: [bars[m] for m in sorted(bars)] for d, bars in out.items()}


def bracket(bars_after, direction, close_tk, risk, reward):
    """Simula una entrada al cierre close_tk (+/- deslizamiento) con stop a 'risk' ticks y objetivo a 'reward' ticks.
    direction: +1 compra, -1 venta. Devuelve dict con resultado en ticks, motivo, salida, MFE/MAE."""
    entry = close_tk + direction * SLIPPAGE_TICKS
    stop = entry - direction * risk
    target = entry + direction * reward
    mfe = mae = 0
    for b in bars_after:
        hi_move = (b.h - entry) * direction if direction > 0 else (entry - b.l)
        lo_move = (entry - b.l) if direction > 0 else (b.h - entry)
        mfe = max(mfe, hi_move)
        mae = max(mae, lo_move)
        hit_stop = b.l <= stop if direction > 0 else b.h >= stop
        hit_target = b.h >= target + 1 if direction > 0 else b.l <= target - 1
        if hit_stop:
            px = stop - direction * SLIPPAGE_TICKS
            return dict(entry=entry, stop=stop, target=target, exit=px, reason="STOP", ny=b.ny, ambiguous=hit_target,
                        ticks=(px - entry) * direction, mfe=mfe, mae=mae)
        if hit_target:
            return dict(entry=entry, stop=stop, target=target, exit=target, reason="OBJETIVO", ny=b.ny, ambiguous=False,
                        ticks=(target - entry) * direction, mfe=mfe, mae=mae)
        if bar_end_s(b) >= EXIT_END * 60:
            px = b.c - direction * SLIPPAGE_TICKS
            return dict(entry=entry, stop=stop, target=target, exit=px, reason="TIEMPO", ny=b.ny, ambiguous=False,
                        ticks=(px - entry) * direction, mfe=mfe, mae=mae)
    last = bars_after[-1] if bars_after else None
    px = (last.c if last else close_tk) - direction * SLIPPAGE_TICKS
    return dict(entry=entry, stop=stop, target=target, exit=px, reason="FIN_DATOS", ny=last.ny if last else "", ambiguous=False,
                ticks=(px - entry) * direction, mfe=mfe, mae=mae)


def simulate_day(bars, vah, val, poc, probe_ticks=PROBE_TICKS, stop_buffer=STOP_BUFFER_TICKS):
    """Devuelve (operación o None, motivo del día, descriptivos). v1: 4 y 2 ticks; v2: relativos a U (params_for)."""
    sides = {
        -1: {"state": "IDLE", "name": "VENTA"},
        +1: {"state": "IDLE", "name": "COMPRA"},
    }
    desc = {"sonda": {-1: 0, 1: 0}, "rechazo": {-1: 0, 1: 0}, "aceptacion": {-1: 0, 1: 0}, "rr": 0, "cancelada": 0, "vencida": 0}
    buckets = {}
    for b in bars:
        buckets.setdefault(b.m // 5, []).append(b)
    order = sorted(buckets)
    for bi in order:
        mins = buckets[bi]
        for idx, b in enumerate(mins):
            end = b.m + 1
            for d in (-1, +1):
                s = sides[d]
                if s["state"] != "ARMED":
                    continue
                if (d < 0 and b.h > s["ext"]) or (d > 0 and b.l < s["ext"]):
                    s["state"] = "IDLE"; desc["cancelada"] += 1; continue
                if end > s["window_end"]:
                    s["state"] = "IDLE"; desc["vencida"] += 1; continue
                if (d < 0 and b.c < s["rej_extreme"]) or (d > 0 and b.c > s["rej_extreme"]):
                    if end > ENTRY_LAST_END:
                        s["state"] = "IDLE"; continue
                    entry = b.c + d * SLIPPAGE_TICKS
                    stop = s["ext"] - d * stop_buffer                # VENTA: ext + colchón; COMPRA: ext - colchón
                    risk = (stop - entry) * -d
                    reward = (poc - entry) * d
                    if risk <= 0 or reward <= 0 or reward < MIN_RR * risk:
                        s["state"] = "IDLE"; desc["rr"] += 1; continue
                    after = [x for x in bars if x.m > b.m]
                    res = bracket(after, d, b.c, risk, reward)
                    trade = dict(side=s["name"], direction=d, probe_ny=s["probe_ny"], ext=s["ext"], rej_ny=s["rej_ny"], trig_ny=b.ny,
                                 trig_bar=b, risk=risk, reward=reward, after=after, **res)
                    return trade, "operacion", desc
        # cierre de la barra de 5 minutos: contexto
        end5 = (bi + 1) * 5
        if end5 > ENTRY_LAST_END:
            continue
        o5, h5, l5, c5 = mins[0].o, max(x.h for x in mins), min(x.l for x in mins), mins[-1].c
        for d in (-1, +1):
            s = sides[d]
            if s["state"] in ("ARMED", "DEAD"):
                continue
            outside_now = (d < 0 and h5 >= vah + probe_ticks) or (d > 0 and l5 <= val - probe_ticks)
            if s["state"] == "IDLE":
                if not outside_now:
                    continue
                # sonda nueva; count = barras de 5 min cerradas fuera del valor desde la sonda (incluida esta si no vuelve)
                s.update(state="PROBE", ext=h5 if d < 0 else l5, count=0, probe_ny=mins[0].ny)
                desc["sonda"][d] += 1
            else:
                s["ext"] = max(s["ext"], h5) if d < 0 else min(s["ext"], l5)
            back_inside = (d < 0 and c5 < vah) or (d > 0 and c5 > val)
            if back_inside:
                s.update(state="ARMED", rej_extreme=l5 if d < 0 else h5, rej_ny=mins[-1].ny, window_end=end5 + TRIGGER_MINUTES)
                desc["rechazo"][d] += 1
            else:
                s["count"] += 1
                if s["count"] > ACCEPT_BARS:
                    s["state"] = "DEAD"
                    desc["aceptacion"][d] += 1
    reason = "sin_sonda" if not (desc["sonda"][-1] or desc["sonda"][1]) else (
        "rr_insuficiente" if desc["rr"] else "sin_gatillo" if (desc["rechazo"][-1] or desc["rechazo"][1]) else "aceptacion_o_sin_rechazo")
    return None, reason, desc


def stats(rs, rng_seed=12345):
    n = len(rs)
    if n == 0:
        return {}
    mean = sum(rs) / n
    srt = sorted(rs)
    med = srt[n // 2] if n % 2 else (srt[n // 2 - 1] + srt[n // 2]) / 2
    eq = dd = peak = 0.0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    rng = random.Random(rng_seed)
    boots = sorted(sum(rng.choice(rs) for _ in range(n)) / n for _ in range(BOOT_REPS))
    return dict(n=n, mean=mean, median=med, total=sum(rs), maxdd=dd, ci=(boots[int(0.025 * BOOT_REPS)], boots[int(0.975 * BOOT_REPS) - 1]))


def self_test():
    """Escenarios SINTÉTICOS etiquetados (precios inventados) para la lógica de simulate_day. Devuelve cantidad de fallas."""
    def bar(m, h, l, c):
        b = Bar()
        b.m, b.ny = m, f"2026-11-24 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"
        b.o, b.h, b.l, b.c = tk(c), tk(h), tk(l), tk(c)
        b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"HIST_TICKREPLAY"}
        return b

    fails = []

    def check(cond, name):
        if not cond:
            fails.append(name)

    vah, val, poc = tk(100.0), tk(95.0), tk(96.0)
    probe = [bar(0, 100.75, 100.25, 100.5), bar(1, 101.0, 100.5, 100.75)] + [bar(m, 100.75, 100.25, 100.5) for m in (2, 3, 4)]
    reject = [bar(5, 100.75, 100.0, 100.25), bar(6, 100.5, 99.75, 100.0), bar(7, 100.25, 99.5, 99.75), bar(8, 100.0, 99.5, 99.75), bar(9, 99.75, 99.5, 99.75)]
    # 1) venta: sonda 101.0, rechazo (cierre 99.75 < VAH), gatillo 99.25 < 99.5, entrada 99.0, stop 101.5, objetivo 96 alcanzado
    t, r, _ = simulate_day(probe + reject + [bar(10, 99.75, 99.5, 99.5), bar(11, 99.5, 99.0, 99.25), bar(12, 99.25, 98.0, 98.25),
                                            bar(13, 98.5, 96.5, 96.75), bar(14, 97.0, 95.75, 96.0)], vah, val, poc)
    check(t is not None and t["side"] == "VENTA" and t["entry"] == tk(99.0) and t["stop"] == tk(101.5) and t["reason"] == "OBJETIVO"
          and t["ticks"] == 12 and t["risk"] == 10 and t["trig_ny"].endswith("09:41"), "1 venta con objetivo")
    # 2) aceptación: 7 barras de 5 min cerrando fuera del valor -> lado descartado aunque después vuelva
    acc = [bar(m, 101.0, 100.25, 100.5) for m in range(35)] + [bar(m, 100.0, 99.0, 99.5) for m in range(35, 45)]
    t, r, d = simulate_day(acc, vah, val, poc)
    check(t is None and d["aceptacion"][-1] == 1 and d["rechazo"][-1] == 0, "2 aceptación")
    # 3) stop y objetivo en el mismo minuto -> stop (ambiguo), salida 101.75 con deslizamiento
    t, r, _ = simulate_day(probe + reject + [bar(10, 99.75, 99.5, 99.5), bar(11, 99.5, 99.0, 99.25), bar(12, 101.75, 95.75, 98.0)], vah, val, poc)
    check(t is not None and t["reason"] == "STOP" and t["ambiguous"] and t["exit"] == tk(101.75) and t["ticks"] == -11, "3 ambiguo => stop")
    # 4) antes del gatillo un minuto supera el extremo -> se cancela; sigue fuera -> sin operación
    t, r, d = simulate_day(probe + reject + [bar(10, 101.25, 99.5, 100.5), bar(11, 100.75, 99.0, 99.25)]
                           + [bar(m, 100.75, 100.25, 100.5) for m in (12, 13, 14)], vah, val, poc)
    check(t is None and d["cancelada"] == 1, "4 cancelación por nuevo extremo")
    # 5) compra simétrica: VAL 100, sonda 99.0, rechazo, gatillo > 100.5, objetivo POC 104 atravesado
    val2, vah2, poc2 = tk(100.0), tk(105.0), tk(104.0)
    longs = ([bar(m, 99.75, 99.25 if m != 1 else 99.0, 99.5) for m in range(5)] + [bar(m, 100.5, 99.25, 100.25) for m in range(5, 10)]
             + [bar(10, 100.5, 100.0, 100.25), bar(11, 100.75, 100.25, 100.75), bar(12, 104.25, 100.5, 104.0)])
    t, r, _ = simulate_day(longs, vah2, val2, poc2)
    check(t is not None and t["side"] == "COMPRA" and t["entry"] == tk(101.0) and t["stop"] == tk(98.5) and t["reason"] == "OBJETIVO"
          and t["ticks"] == 12, "5 compra con objetivo")
    # 6) gatillo 15:29 (último permitido) y cierre por tiempo a las 15:55 con deslizamiento
    late = ([bar(m, 101.0, 100.25, 100.5) for m in range(345, 350)] + [bar(m, 100.5, 99.5, 99.75) for m in range(350, 359)]
            + [bar(359, 99.5, 99.0, 99.25)] + [bar(m, 99.25, 98.75, 99.0) for m in range(360, 390)])
    t, r, _ = simulate_day(late, vah, val, poc)
    check(t is not None and t["reason"] == "TIEMPO" and t["ny"].endswith("15:54") and t["exit"] == tk(99.25) and t["ticks"] == -1, "6 cierre por tiempo")
    # 7) R:R insuficiente (POC demasiado cerca) -> sin operación
    t, r, d = simulate_day(probe + reject + [bar(10, 99.75, 99.5, 99.5), bar(11, 99.5, 99.0, 99.25)], vah, val, tk(98.0))
    check(t is None and d["rr"] == 1, "7 R:R insuficiente")
    # --- H1-v2 (escala relativa)
    day1 = probe + reject + [bar(10, 99.75, 99.5, 99.5), bar(11, 99.5, 99.0, 99.25), bar(12, 99.25, 98.0, 98.25),
                             bar(13, 98.5, 96.5, 96.75), bar(14, 97.0, 95.75, 96.0)]
    # 8) sonda de 5 ticks: el máximo 101,0 = VAH + 4 ticks no alcanza -> sin sonda
    t, r, d = simulate_day(day1, vah, val, poc, probe_ticks=5, stop_buffer=2)
    check(t is None and d["sonda"][-1] == 0, "8 v2: sonda más exigente que la v1 -> sin sonda")
    # 9) colchón de 8 ticks: stop 103,0; riesgo 16 > recompensa 12 -> R:R insuficiente
    t, r, d = simulate_day(day1, vah, val, poc, probe_ticks=4, stop_buffer=8)
    check(t is None and d["rr"] == 1, "9 v2: colchón de 8 ticks -> R:R insuficiente")
    # 10) colchón de 1 tick: stop 101,25; riesgo 9
    t, r, d = simulate_day(day1, vah, val, poc, probe_ticks=4, stop_buffer=1)
    check(t is not None and t["stop"] == tk(101.25) and t["risk"] == 9 and t["reason"] == "OBJETIVO", "10 v2: colchón de 1 tick -> stop 101,25")
    # 11) U y redondeo: rangos 4, 6, 8, 10 ticks -> U = 7 -> sonda 7, colchón piso(1,75 + 0,5) = 2
    ub = [bar(m, 100 + r_ * TICK, 100.0, 100.0) for m, r_ in enumerate((4, 6, 8, 10))]
    check(unit_ticks(ub) == 7 and params_for("H1-v2", ub) == (7, 2, 7) and params_for("H1-v1", ub) == (4, 2, None)
          and scaled(133.5, 0.25) == 33 and scaled(2.0, 0.25) == 1 and scaled(1.5, 1.0) == 2 and params_for("H1-v2", []) is None,
          "11 v2: U, redondeo y mínimo de 1 tick")
    check(other_contract({"contrato": "MNQ_DEC26"}, {"contrato": "MNQ_SEP26"}) and not other_contract({"contrato": "MNQ_DEC26"}, {"contrato": "MNQ_DEC26"})
          and not other_contract({"contrato": "MNQ_DEC26"}, {"contrato": ""}) and not other_contract({}, {}),
          "12 cambio de contrato: distinto -> sin referencia; igual o desconocido -> se usa")
    n_checks = 12
    print(f"AUTOPRUEBA fase_b (H1-v1 y H1-v2, escenarios SINTÉTICOS): {n_checks - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def other_contract(row_d, row_p):
    """True si el día y su referencia son de contratos distintos (columna 'contrato' de historia_niveles.csv). En el rollover el
    precio salta (MNQ 09-26 -> 12-26: ~300 pts): los niveles del día anterior no sirven como referencia."""
    a, b = row_d.get("contrato") or "", row_p.get("contrato") or ""
    return bool(a and b and a != b)


def evaluate(hist_path, ev_dir, commission=0.0, validated=("RT_LIVE",), version="H1-v1"):
    """Aplica H1 (v1 o v2) a toda la historia. Devuelve (fechas RTH, días con motivo, operaciones, descriptivos).
    La usan también tools/backtest_lucid.py y tools/volumen_amt.py: las señales son exactamente las de esta medición."""
    if version not in VERSIONS:
        raise ValueError("versión desconocida: " + version)
    validated = set(validated)
    with open(hist_path, newline="", encoding="utf-8") as f:
        hist = {(r["trade_date"], r["perfil"]): r for r in csv.DictReader(f)}
    rth_dates = sorted(date.fromisoformat(d) for d, p in hist if p == "RTH")

    days, todo = [], {}
    for d in rth_dates:
        p = prev_weekday(d)
        row_d, row_p = hist[(d.isoformat(), "RTH")], hist.get((p.isoformat(), "RTH"))
        if row_p is None:
            days.append(dict(fecha=d.isoformat(), referencia=p.isoformat(), motivo="sin_referencia")); continue
        if other_contract(row_d, row_p):
            days.append(dict(fecha=d.isoformat(), referencia=p.isoformat(), motivo="cambio_de_contrato")); continue
        if row_p["estado"] != "COMPLETO":
            days.append(dict(fecha=d.isoformat(), referencia=p.isoformat(), motivo="referencia_" + row_p["estado"].lower())); continue
        if row_d["estado"] != "COMPLETO":
            days.append(dict(fecha=d.isoformat(), referencia=p.isoformat(), motivo="dia_" + row_d["estado"].lower())); continue
        days.append(dict(fecha=d.isoformat(), referencia=p.isoformat(), motivo=None, ref=row_p, minutos=row_d["minutos"]))
        todo.setdefault(row_d["minutos"], set()).add(d.isoformat())
        if version != "H1-v1":
            todo.setdefault(row_p["minutos"], set()).add(p.isoformat())   # v2: U sale de la RTH de P

    bars_by_date = {}
    for fname, dates in todo.items():
        for dd, bb in load_minutes(os.path.join(ev_dir, fname), dates).items():
            if bb or dd not in bars_by_date:
                bars_by_date[dd] = bb

    trades = []
    desc_tot = {"sonda": {-1: 0, 1: 0}, "rechazo": {-1: 0, 1: 0}, "aceptacion": {-1: 0, 1: 0}}
    for day in days:
        if day["motivo"] is not None:
            continue
        bars = bars_by_date.get(day["fecha"], [])
        prm = params_for(version, bars_by_date.get(day["referencia"], []))
        if prm is None:
            day["motivo"] = "sin_escala_de_referencia"
            continue
        day["minutos_rth"] = len(bars)
        ref = day["ref"]
        vah, val, poc = tk(ref["vah"]), tk(ref["val"]), tk(ref["poc"])
        trade, reason, desc = simulate_day(bars, vah, val, poc, prm[0], prm[1])
        day["motivo"] = reason
        day.update(sonda_ticks=prm[0], colchon_ticks=prm[1], u_ticks=prm[2])
        for k in desc_tot:
            for s in (-1, 1):
                desc_tot[k][s] += desc[k][s]
        if trade:
            trade.update(fecha=day["fecha"], referencia=day["referencia"], vah=vah, val=val, poc=poc, version=version,
                         sonda_ticks=prm[0], colchon_ticks=prm[1], u_ticks=prm[2])
            tb = trade["trig_bar"]
            flow_ok = tb.src <= validated
            trade["fuentes"] = "+".join(sorted(tb.src))
            trade["d_est"] = tb.buy - tb.sell
            trade["d_ext"] = (tb.buy + tb.bs) - (tb.sell + tb.ss)
            trade["flujo"] = ("CONFIRMA" if trade["d_est"] * trade["direction"] > 0 else "NO_CONFIRMA") if flow_ok else "NO_EVALUABLE"
            trade["flujo_ext"] = ("CONFIRMA" if trade["d_ext"] * trade["direction"] > 0 else "NO_CONFIRMA") if flow_ok else "NO_EVALUABLE"
            trade["R"] = trade["ticks"] / trade["risk"]
            trade["usd"] = trade["ticks"] * USD_PER_TICK - commission
            # control: misma entrada y distancias, dirección contraria
            mirror = bracket(trade["after"], -trade["direction"], tb.c, trade["risk"], trade["reward"])
            trade["R_espejo"] = mirror["ticks"] / trade["risk"]
            trades.append(trade)
    return rth_dates, days, trades, desc_tot


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    hist_path, ev_dir, out_dir, commission, validated = None, None, None, 0.0, {"RT_LIVE"}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--historia":
            hist_path = argv[i + 1]; i += 2
        elif a == "--dir":
            ev_dir = argv[i + 1]; i += 2
        elif a == "--salida":
            out_dir = argv[i + 1]; i += 2
        elif a == "--comision-usd":
            commission = float(argv[i + 1]); i += 2
        elif a == "--flujo-validado":
            validated = set(argv[i + 1].split(",")); i += 2
        else:
            print(__doc__); return 2
    if not hist_path:
        print(__doc__); return 2
    ev_dir = ev_dir or os.path.dirname(hist_path)
    out_dir = out_dir or ev_dir
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    os.makedirs(out_dir, exist_ok=True)
    px = lambda t: f"{t * TICK:.2f}".rstrip("0").rstrip(".")
    op_rows, day_rows = [], []
    for version in VERSIONS:
        rth_dates, days, trades, desc_tot = evaluate(hist_path, ev_dir, commission, validated, version)
        for t in trades:
            op_rows.append([version, t["fecha"], t["side"], t["referencia"], px(t["vah"]), px(t["val"]), px(t["poc"]), t["probe_ny"], px(t["ext"]),
                            t["rej_ny"], t["trig_ny"], px(t["entry"]), px(t["stop"]), px(t["target"]), t["risk"], t["reward"], t["ny"], px(t["exit"]),
                            t["reason"], int(t["ambiguous"]), t["ticks"], f"{t['R']:.3f}", f"{t['usd']:.2f}", t["mfe"], t["mae"], t["fuentes"],
                            t["d_est"], t["d_ext"], t["flujo"], t["flujo_ext"], f"{t['R_espejo']:.3f}", t["sonda_ticks"], t["colchon_ticks"],
                            "" if t["u_ticks"] is None else t["u_ticks"]])
        for d in days:
            day_rows.append([version, d["fecha"], d["referencia"], d["motivo"], d.get("minutos_rth", ""), d.get("sonda_ticks", ""),
                             d.get("colchon_ticks", ""), "" if d.get("u_ticks") is None else d["u_ticks"]])
        if version != VERSIONS[0]:
            say("")
        report(say, version, hist_path, rth_dates, days, trades, desc_tot, commission, px)

    with open(os.path.join(out_dir, "fase_b_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "fecha", "lado", "referencia", "vah_prev", "val_prev", "poc_prev", "sonda_ny", "extremo", "rechazo_ny", "gatillo_ny",
                    "entrada", "stop", "objetivo", "riesgo_ticks", "recompensa_ticks", "salida_ny", "salida", "motivo", "ambiguo",
                    "resultado_ticks", "R", "usd", "mfe_ticks", "mae_ticks", "fuentes_gatillo", "delta_estricto_gatillo",
                    "delta_barridos_gatillo", "flujo_estricto", "flujo_barridos", "R_espejo", "sonda_ticks", "colchon_ticks", "u_ticks"])
        w.writerows(op_rows)
    with open(os.path.join(out_dir, "fase_b_dias.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "fecha", "referencia", "resultado", "minutos_rth", "sonda_ticks", "colchon_ticks", "u_ticks"])
        w.writerows(day_rows)
    with open(os.path.join(out_dir, "fase_b_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"fase_b.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


def report(say, version, hist_path, rth_dates, days, trades, desc_tot, commission, px):
    evaluated = [d for d in days if "minutos_rth" in d]
    say(f"FASE B {version} — rechazo del área de valor RTH previa (medición descriptiva; NO valida una ventaja)"
        + (" [principal]" if version == "H1-v2" else " [original, conservada]"))
    if version == "H1-v2" and evaluated:
        us = sorted(d["u_ticks"] for d in evaluated)
        say(f"Escala: U (rango mediano de 1 min del día anterior) entre {us[0] * TICK:.2f} y {us[-1] * TICK:.2f} pts | "
            f"sonda = 1,0 x U, colchón del stop = 0,25 x U")
    say(f"Historia: {hist_path} | sesiones RTH: {len(rth_dates)} | días evaluables: {len(evaluated)} | "
        f"omitidos: {len(days) - len(evaluated)} ({', '.join(sorted({d['motivo'] for d in days if 'minutos_rth' not in d})) or '-'})")
    say(f"Sondas fuera del VA previo (barras de 5 min, antes de 15:30): arriba {desc_tot['sonda'][-1]} / abajo {desc_tot['sonda'][1]} | "
        f"rechazos (vuelta adentro <= 30 min): {desc_tot['rechazo'][-1]} / {desc_tot['rechazo'][1]} | "
        f"aceptaciones: {desc_tot['aceptacion'][-1]} / {desc_tot['aceptacion'][1]}")
    say("Días: " + ", ".join(f"{d['fecha']}={d['motivo']}" for d in days))
    n = len(trades)
    say(f"Operaciones: {n} (máx. 1 por día) | comisión supuesta por operación: USD {commission:.2f} | deslizamiento: 1 tick en entrada y en stop")
    for t in trades:
        say(f"  {t['fecha']} {t['side']:6} gatillo {t['trig_ny'][11:]} entrada {px(t['entry'])} stop {px(t['stop'])} objetivo {px(t['target'])} "
            f"-> {t['reason']:9} {t['ticks']:+5d} ticks ({t['R']:+.2f} R, USD {t['usd']:+.2f}) | flujo {t['flujo']} | espejo {t['R_espejo']:+.2f} R")
    if n:
        rs = [t["R"] for t in trades]
        s = stats(rs)
        wins = sum(1 for t in trades if t["reason"] == "OBJETIVO")
        say(f"Resumen: objetivo {wins} | stop {sum(1 for t in trades if t['reason'] == 'STOP')} | tiempo {sum(1 for t in trades if t['reason'] == 'TIEMPO')} | "
            f"media {s['mean']:+.3f} R (IC 95 % bootstrap {s['ci'][0]:+.2f} a {s['ci'][1]:+.2f}) | mediana {s['median']:+.2f} R | "
            f"total {s['total']:+.2f} R / {sum(t['ticks'] for t in trades):+d} ticks / USD {sum(t['usd'] for t in trades):+.2f} | "
            f"máx. caída {s['maxdd']:.2f} R")
        rng = random.Random(54321)
        ctrl = [sum(t["R"] if rng.random() < 0.5 else t["R_espejo"] for t in trades) / n for _ in range(CONTROL_REPS)]
        p_ctrl = sum(1 for c in ctrl if c >= s["mean"]) / CONTROL_REPS
        say(f"Control (dirección al azar, mismas distancias): media del control {sum(ctrl) / CONTROL_REPS:+.3f} R | "
            f"fracción del control >= resultado real: {p_ctrl:.2f}")
        ev = [t for t in trades if t["flujo"] != "NO_EVALUABLE"]
        if ev:
            for lab in ("CONFIRMA", "NO_CONFIRMA"):
                g = [t["R"] for t in ev if t["flujo"] == lab]
                say(f"Flujo estricto {lab}: {len(g)} operaciones" + (f", media {sum(g) / len(g):+.2f} R" if g else ""))
        else:
            say("Flujo (H1-F): NO_EVALUABLE en todas las operaciones (no hay minutos con flujo validado en los gatillos).")
        if n < MIN_N:
            say(f"MUESTRA INSUFICIENTE: {n} operaciones (< {MIN_N}). Esto es descriptivo y no permite ninguna conclusión.")
    else:
        say("Sin operaciones con estas reglas en la historia disponible.")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
