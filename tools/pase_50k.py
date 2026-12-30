"""PASE 50K (PASE-v1) — si un bot opera un setup medido en la evaluación Lucid 50K desde 50.000, ¿con qué probabilidad llega a
53.000 antes de quemar la cuenta, y en cuántos días de mercado?

Simulación sobre la secuencia de días del backtest BT-v1 (evidencia/backtest_dias.csv, la escribe tools/backtest_lucid.py).
No es una estrategia validada ni una promesa de resultado; no envía órdenes. Ficha fijada el 03/12/2026 ANTES de correrla
(README, «Pase 50K — PASE-v1»). Cambiar estas reglas después de ver resultados es sobreajuste.

- Reglas de la cuenta: backtest_lucid.run_account (no se reimplementan): MLL por cierre con bloqueo, DLL, objetivo, consistencia.
- Plantillas: "50K" = Only50K 250/350 (las de NinjaTrader); "50K-150" = 150/250 (solo análisis, x1/x2/x3/x6).
- Monte Carlo: 10.000 caminos, semilla 20261203, horizonte 500 días de mercado.
  A) días sueltos sorteados con reposición; B) bloques circulares de 10 días seguidos (conserva rachas).
  Cada camino tiene sus propios sorteos, iguales en todos los escenarios (números aleatorios comunes).
- Escenarios: E1 medido; E2 sin ventaja (cada operación toma su resultado o el de su espejo, 50 % cada uno);
  E3 ventaja a la mitad (al neto y al peor flotante de cada operación se le resta la mitad de la media medida).
- Ventaja necesaria (con A): la media por operación más baja (grilla de USD 5, de 0 a la ganancia de la plantilla) con la que
  P(pasa en 60 / 120 días) llega al 50 % y al 70 %, sumando lo mismo al neto y al peor de cada operación. Bisección, que supone
  que la probabilidad crece con la media; se comprueba el borde (el punto anterior de la grilla no llega).

Uso:
  python -I -X utf8 tools/pase_50k.py --dias evidencia/backtest_dias.csv [--salida evidencia] [--caminos 10000]
  python -I -X utf8 tools/pase_50k.py --autoprueba
"""
import csv
import math
import os
import random
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402

VERSION = "PASE-v1"
SETUP = "H2-v1"
VARIANT = "T50"                      # stop móvil al 50 % (plantillas actuales)
PLANS = [("50K", "250/350", "Only50K x2/x5/x10, las plantillas de NinjaTrader"),
         ("50K-150", "150/250", "x1/x2/x3/x6, solo análisis")]
SEED = 20261203
PATHS = 10000
HORIZON = 500
BLOCK = 10
CHECKPOINTS = (20, 40, 60, 120, 250, 500)
EDGE_STEP = 5.0
EDGE_HORIZONS = (60, 120)
EDGE_LEVELS = (0.50, 0.70)
METHODS = [("A", "días sueltos"), ("B", f"bloques de {BLOCK} días")]
SCENARIOS = [("E1", "medido"), ("E2", "sin ventaja"), ("E3", "ventaja a la mitad")]


def account(name):
    for a in bt.ACCOUNTS + bt.ANALYSIS_ACCOUNTS:
        if a["name"] == name:
            return a
    raise KeyError(name)


def load_days(path, setup, cuenta, variante=VARIANT):
    """Días evaluables en orden: (fechas, días). Cada día es None (sin operación) o
    (neto, peor, neto_espejo, peor_espejo, cantidad, comisión)."""
    dates, days = [], []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] != setup or r["cuenta"] != cuenta or r["variante"] != variante:
                continue
            fd = r["fecha"]
            if dates and fd <= dates[-1]:
                raise ValueError(f"{path}: fecha repetida o fuera de orden {fd} ({setup} {cuenta} {variante})")
            if r["estado"] == "OPERA":
                days.append((float(r["neto"]), float(r["peor"]), float(r["neto_espejo"]), float(r["peor_espejo"]),
                             int(r["cantidad"]), float(r["comision"])))
            elif r["estado"] in ("SIN_SENAL", "NO_OPERA_ESTRUCTURA"):
                days.append(None)
            else:
                raise ValueError(f"{path}: estado desconocido {r['estado']!r} el {fd}")
            dates.append(fd)
    return dates, days


def draw_path(rng, n, horizon, method):
    """Índices de los días de la historia que forman un camino de `horizon` días."""
    if method == "A":
        return rng.choices(range(n), k=horizon)
    idx = []
    while len(idx) < horizon:
        k = rng.randrange(n)
        idx.extend((k + j) % n for j in range(BLOCK))
    return idx[:horizon]


def build_seq(real, mirror, idx, flips=None):
    """Secuencia de días para run_account: (neto, peor) o None. Con flips (E2), cada día toma el espejo si su sorteo >= 0,5."""
    if flips is None:
        return [real[i] for i in idx]
    return [real[i] if u < 0.5 else mirror[i] for i, u in zip(idx, flips)]


def drawdown(acct, seq, end_day, burned):
    """Peor caída del saldo de cierre desde su máximo, hasta el día en que terminó el camino (si se quemó, ese día cuenta el
    peor flotante). Igual a la cuenta de run_account mientras ningún día toque la DLL (ver dll_never_hit)."""
    bal = peak = acct["start"]
    dd = 0.0
    for k, x in enumerate(seq[:end_day]):
        if x is None:
            continue
        bal += x[1] if (burned and k == end_day - 1) else x[0]
        peak = max(peak, bal)
        dd = max(dd, peak - bal)
    return dd


def dll_never_hit(days, acct, shift):
    """Con una operación por día, la DLL corta solo si el peor flotante de esa operación llega a -DLL."""
    if acct["dll"] <= 0:
        return True
    return all(min(d[1] + shift, d[3]) > -acct["dll"] for d in days if d is not None)


def simulate(days, acct, method, scenario="E1", shift=0.0, paths=PATHS, horizon=HORIZON, seed=SEED, with_dd=True):
    """Corre `paths` caminos. shift se suma al neto y al peor de cada operación real (E3 y ventaja necesaria). Devuelve los
    resultados de run_account (+ 'caida')."""
    n = len(days)
    real = [None if d is None else (d[0] + shift, d[1] + shift) for d in days]
    mirror = [None if d is None else (d[2], d[3]) for d in days]
    outs = []
    for p in range(paths):
        rng = random.Random(f"{VERSION}|{seed}|{method}|{p}")
        idx = draw_path(rng, n, horizon, method)
        flips = None
        if scenario == "E2":
            fr = random.Random(f"{VERSION}|{seed}|{method}|giro|{p}")
            flips = [fr.random() for _ in range(horizon)]
        seq = build_seq(real, mirror, idx, flips)
        res = bt.run_account(acct, seq)
        if with_dd:
            res["caida"] = drawdown(acct, seq, res["day"], res["result"] == "QUEMADA")
        outs.append(res)
    return outs


def pct(xs, q):
    """Percentil por rango más cercano sobre una lista ORDENADA; None si está vacía."""
    if not xs:
        return None
    return xs[max(0, math.ceil(q * len(xs)) - 1)]


def summarize(outs, horizon=HORIZON):
    n = len(outs)
    row = {}
    for h in CHECKPOINTS:
        if h > horizon:
            continue
        row[f"pasa_{h}"] = sum(1 for o in outs if o["result"] == "PASA" and o["day"] <= h) / n
        row[f"quema_{h}"] = sum(1 for o in outs if o["result"] == "QUEMADA" and o["day"] <= h) / n
    row["sin_terminar"] = sum(1 for o in outs if o["result"] == "SIN_TERMINAR") / n
    passed = sorted(o["day"] for o in outs if o["result"] == "PASA")
    trades = sorted(o["trades"] for o in outs if o["result"] == "PASA")
    dd = sorted(o["caida"] for o in outs if "caida" in o)
    row.update(dias_p25=pct(passed, 0.25), dias_mediana=pct(passed, 0.5), dias_p75=pct(passed, 0.75),
               oper_mediana=pct(trades, 0.5), caida_mediana=pct(dd, 0.5), caida_p90=pct(dd, 0.9))
    return row


def p_pass_by(days, acct, shift, paths, seed, horizons=EDGE_HORIZONS):
    outs = simulate(days, acct, "A", "E1", shift, paths, max(horizons), seed, with_dd=False)
    return {h: sum(1 for o in outs if o["result"] == "PASA" and o["day"] <= h) / len(outs) for h in horizons}


def required_edge(days, acct, mean, cap, paths=PATHS, seed=SEED, horizons=EDGE_HORIZONS, levels=EDGE_LEVELS):
    """Media por operación más baja de la grilla (0, 5, ..., cap) con P(pasa en h días) >= nivel. Bisección con caché.
    Devuelve {(h, nivel): dict(media, p, p_anterior, borde_ok)}; media None si ni con cap se llega."""
    grid_n = int(cap // EDGE_STEP + 1e-9)
    cache = {}

    def at(i):
        if i not in cache:
            cache[i] = p_pass_by(days, acct, i * EDGE_STEP - mean, paths, seed, horizons)
        return cache[i]

    out = {}
    for h in horizons:
        for lv in levels:
            if at(grid_n)[h] < lv:
                out[(h, lv)] = dict(media=None, p=at(grid_n)[h], p_anterior=None, borde_ok=None)
                continue
            if at(0)[h] >= lv:
                out[(h, lv)] = dict(media=0.0, p=at(0)[h], p_anterior=None, borde_ok=True)
                continue
            lo, hi = 0, grid_n            # at(lo) no llega, at(hi) llega
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if at(mid)[h] >= lv:
                    hi = mid
                else:
                    lo = mid
            out[(h, lv)] = dict(media=hi * EDGE_STEP, p=at(hi)[h], p_anterior=at(hi - 1)[h], borde_ok=at(hi - 1)[h] < lv)
    return out


def replay(days, acct):
    """La historia tal cual, desde el día 1: (resultado de run_account, total neto, operaciones)."""
    res = bt.run_account(acct, [None if d is None else (d[0], d[1]) for d in days])
    trades = [d for d in days if d is not None]
    return res, sum(d[0] for d in trades), len(trades)


def check_replay(res, total, n_trades, n_days, row):
    """Diferencias entre la repetición y la fila de backtest_resumen.csv (lista vacía = igual)."""
    if row is None:
        return ["falta la fila en backtest_resumen.csv"]
    diffs = []
    if abs(float(row["total_usd"]) - total) > 0.005:
        diffs.append(f"total {total:.2f} vs {row['total_usd']}")
    if row["evaluacion"] != res["result"]:
        diffs.append(f"evaluación {res['result']} vs {row['evaluacion']}")
    if int(row["dia_evaluacion"]) != res["day"]:
        diffs.append(f"día {res['day']} vs {row['dia_evaluacion']}")
    if int(row["operaciones"]) != n_trades:
        diffs.append(f"operaciones {n_trades} vs {row['operaciones']}")
    if int(row["dias_evaluables"]) != n_days:
        diffs.append(f"días evaluables {n_days} vs {row['dias_evaluables']}")
    return diffs


def ops_total(path, setup, cuenta, version=bt.VERSION):
    """Suma y cantidad de usd_neto de backtest_operaciones.csv para un setup y cuenta (solo la plantilla actual)."""
    tot, n = 0.0, 0
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["version"] == version and r["setup"] == setup and r["cuenta"] == cuenta and r["usd_neto"] != "":
                tot += float(r["usd_neto"])
                n += 1
    return tot, n


def es_num(x, dec=2, signed=False):
    s = f"{x:+,.{dec}f}" if signed else f"{x:,.{dec}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def es_pc(p):
    if p is None:
        return "-"
    if p == 0:
        return "0 %"
    if p < 0.005:
        return "<1 %"
    if p > 0.995 and p < 1:
        return ">99 %"
    return f"{p * 100:.0f} %"


def es_pc1(p):
    return "-" if p is None else f"{es_num(p * 100, 1)} %"


def opt(x):
    return "-" if x is None else str(x)


CSV_COLS = (["version", "setup", "cuenta", "plantilla", "escenario", "remuestreo", "caminos", "horizonte", "semilla", "dias_hist",
             "operaciones_hist", "media_oper", "usd_dia", "desplazamiento"]
            + [f"{k}_{h}" for h in CHECKPOINTS for k in ("pasa", "quema")]
            + ["sin_terminar", "dias_pasa_p25", "dias_pasa_mediana", "dias_pasa_p75", "oper_pasa_mediana", "caida_mediana", "caida_p90"])
EDGE_COLS = ["version", "setup", "cuenta", "plantilla", "horizonte_dias", "nivel", "media_medida", "media_necesaria", "R_necesario",
             "p_obtenida", "p_punto_anterior", "borde_ok", "caminos", "semilla"]


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    days_path, out_dir, paths = None, None, PATHS
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--dias":
            days_path = argv[i + 1]; i += 2
        elif a == "--salida":
            out_dir = argv[i + 1]; i += 2
        elif a == "--caminos":
            paths = int(argv[i + 1]); i += 2
        else:
            print(__doc__); return 2
    if not days_path:
        print(__doc__); return 2
    ev_dir = os.path.dirname(os.path.abspath(days_path))
    out_dir = out_dir or ev_dir
    lines, rows, edge_rows, problems = [], [], [], []

    def say(s=""):
        lines.append(s); print(s, flush=True)

    with open(os.path.join(ev_dir, "backtest_resumen.csv"), newline="", encoding="utf-8") as f:
        resumen = {(r["setup"], r["cuenta"]): r for r in csv.DictReader(f)}
    ops_path = os.path.join(ev_dir, "backtest_operaciones.csv")

    say(f"PASE 50K ({VERSION}) — un bot que opera solo {SETUP} en la evaluación Lucid 50K, de 50.000 a 53.000 "
        "(simulación; NO valida una ventaja)")
    say(f"Simulación: {es_num(paths, 0)} caminos · semilla {SEED} · horizonte {HORIZON} días de mercado · "
        f"A) días sueltos con reposición · B) bloques circulares de {BLOCK} días · mismos sorteos en todos los escenarios")
    say("Escenarios: E1 medido · E2 sin ventaja (resultado o espejo al 50 %) · E3 ventaja a la mitad (neto y peor − media/2)")
    say("Cuenta: MLL 2.000 por cierre (fijo en 50.100 al cerrar ≥ 52.100) · DLL 1.200 · objetivo 3.000 · consistencia 40 % "
        "(backtest_lucid.run_account)")

    for cuenta, plan, desc in PLANS:
        acct = account(cuenta)
        dates, days = load_days(days_path, SETUP, cuenta)
        trades = [d for d in days if d is not None]
        if not days or not trades:
            say(f"\n{cuenta}: sin días u operaciones de {SETUP} en {days_path}")
            problems.append(f"{cuenta}: sin datos")
            continue
        n_days, n_tr = len(days), len(trades)
        total = sum(d[0] for d in trades)
        mean, per_day = total / n_tr, total / n_days
        wins = sum(1 for d in trades if d[0] > 0)
        say("")
        say(f"=== Plantilla {plan} ({desc}) — cuenta {cuenta}")
        say(f"Historia: {n_tr} operaciones en {n_days} días evaluables ({dates[0]} a {dates[-1]}; {es_num(n_tr / n_days)} por día) · "
            f"ganadoras {wins} · total USD {es_num(total, signed=True)} · media USD {es_num(mean, signed=True)} por operación · "
            f"USD {es_num(per_day, signed=True)} por día · comisión total USD {es_num(sum(d[5] for d in trades))}")
        say(f"Extremos por operación: neto {es_num(min(d[0] for d in trades), signed=True)} a {es_num(max(d[0] for d in trades), signed=True)} · "
            f"peor flotante {es_num(min(d[1] for d in trades), signed=True)} (espejo {es_num(min(d[3] for d in trades), signed=True)})")
        res, tot_r, n_r = replay(days, acct)
        diffs = check_replay(res, tot_r, n_r, n_days, resumen.get((SETUP, cuenta))) if cuenta in ("50K", "25K") else []
        o_tot, o_n = ops_total(ops_path, SETUP, cuenta)
        if abs(o_tot - total) > 0.005 or o_n != n_tr:
            diffs.append(f"backtest_operaciones.csv: {o_n} operaciones, USD {o_tot:.2f}")
        same = ("igual a backtest_resumen.csv y backtest_operaciones.csv" if cuenta in ("50K", "25K")
                else "igual a backtest_operaciones.csv (esta cuenta no está en el resumen)")
        say(f"Repetición desde el día 1: {res['result']} en el día {res['day']} con {res['trades']} operaciones, saldo "
            f"{es_num(res['balance'])} → " + (same if not diffs else "DIFERENCIAS: " + "; ".join(diffs)))
        problems += [f"{cuenta}: {d}" for d in diffs]
        if per_day > 0:
            say(f"Referencia: a USD {es_num(per_day)} por día, 3.000 tardan ≈ {3000 / per_day:.0f} días de mercado "
                f"(≈ {es_num(3000 / per_day / 21, 1)} meses de 21 días)")
        else:
            say("Referencia: con media por día ≤ 0, la historia no llega a 3.000 por su media")
        dll_ok = all(dll_never_hit(days, acct, s) for s in (0.0, -mean / 2))
        say("DLL: " + ("ninguna operación llega a −1.200 (ni su espejo): la DLL no corta en ningún escenario; la caída es exacta"
                       if dll_ok else "ALGUNA operación llega a la DLL: la caída informada es aproximada"))
        say("")
        say(f"{'escenario':22} {'remuestreo':21} {'pasa a 20/40/60/120/250/500 días':42} {'quema a 500':>11} {'sin term.':>9} "
            f"{'días hasta pasar p25/med/p75':>28} {'oper.':>5} {'caída med/p90':>15}")
        for sc, sc_name in SCENARIOS:
            shift = -mean / 2 if sc == "E3" else 0.0
            for m, m_name in METHODS:
                outs = simulate(days, acct, m, sc, shift, paths, HORIZON, SEED)
                s = summarize(outs)
                say(f"{sc + ' ' + sc_name:22} {m + ') ' + m_name:21} "
                    f"{' / '.join(es_pc(s[f'pasa_{h}']) for h in CHECKPOINTS):42} {es_pc(s['quema_500']):>11} {es_pc(s['sin_terminar']):>9} "
                    f"{opt(s['dias_p25']) + ' / ' + opt(s['dias_mediana']) + ' / ' + opt(s['dias_p75']):>28} {opt(s['oper_mediana']):>5} "
                    f"{es_num(s['caida_mediana'], 0) + ' / ' + es_num(s['caida_p90'], 0):>15}")
                rows.append([VERSION, SETUP, cuenta, plan, sc, m, paths, HORIZON, SEED, n_days, n_tr, f"{mean:.2f}", f"{per_day:.2f}",
                             f"{shift:.2f}"]
                            + [f"{s[f'{k}_{h}']:.4f}" for h in CHECKPOINTS for k in ("pasa", "quema")]
                            + [f"{s['sin_terminar']:.4f}", opt(s["dias_p25"]), opt(s["dias_mediana"]), opt(s["dias_p75"]),
                               opt(s["oper_mediana"]), f"{s['caida_mediana']:.2f}", f"{s['caida_p90']:.2f}"])
        say("Días hasta pasar y operaciones: solo los caminos que pasan dentro de los 500 días. Caída: saldo de cierre desde su máximo.")
        say("")
        cap = math.floor(acct["reward"] / EDGE_STEP) * EDGE_STEP
        say(f"Ventaja necesaria (A, días sueltos; grilla de USD {EDGE_STEP:.0f} entre 0 y {cap:.0f}; media medida USD {es_num(mean, signed=True)}):")
        edge = required_edge(days, acct, mean, cap, paths, SEED)
        for h in EDGE_HORIZONS:
            parts = []
            for lv in EDGE_LEVELS:
                e = edge[(h, lv)]
                if e["media"] is None:
                    parts.append(f"{es_pc(lv)}: no se llega ni con USD {cap:.0f} por operación (P = {es_pc1(e['p'])})")
                else:
                    parts.append(f"{es_pc(lv)}: USD {es_num(e['media'], 0, signed=True)} por operación "
                                 f"({es_num(e['media'] / acct['risk'], signed=True)} R; P = {es_pc1(e['p'])}"
                                 + (f", con USD {es_num(e['media'] - EDGE_STEP, 0)} da {es_pc1(e['p_anterior'])}" if e["p_anterior"] is not None else "")
                                 + ("" if e["borde_ok"] in (True, None) else ", BORDE NO COMPROBADO") + ")")
                if e["borde_ok"] is False:
                    problems.append(f"{cuenta}: borde de la ventaja necesaria {h} días {lv}")
                edge_rows.append([VERSION, SETUP, cuenta, plan, h, f"{lv:.2f}", f"{mean:.2f}", "" if e["media"] is None else f"{e['media']:.2f}",
                                  "" if e["media"] is None else f"{e['media'] / acct['risk']:.3f}", f"{e['p']:.4f}",
                                  "" if e["p_anterior"] is None else f"{e['p_anterior']:.4f}", "" if e["borde_ok"] is None else int(e["borde_ok"]),
                                  paths, SEED])
            say(f"  en {h} días → " + " · ".join(parts))
        say("  (se suma lo mismo a cada operación: es una aproximación; no dice cómo conseguir esa media)")

    say("")
    say("Advertencias: 33 operaciones (13 en MNQ 12-26 y 20 en MNQ 09-26), NO VALIDADO. El remuestreo supone que el futuro se "
        "parece a esos 104 días. No cambia H2 ni las plantillas de NinjaTrader.")
    if problems:
        say("CONTROLES: FALLAS → " + "; ".join(problems))
    else:
        say("CONTROLES: OK (repetición = backtest; bordes de la ventaja necesaria comprobados)")

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "pase_50k.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLS)
        w.writerows(rows)
    with open(os.path.join(out_dir, "pase_50k_ventaja.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(EDGE_COLS)
        w.writerows(edge_rows)
    with open(os.path.join(out_dir, "pase_50k.txt"), "w", encoding="utf-8") as f:
        f.write(f"pase_50k.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 1 if problems else 0


def self_test():
    """Escenarios SINTÉTICOS con resultado conocido. Devuelve la cantidad de fallas."""
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    a50 = account("50K")
    win = (350.0, -20.0, -350.0, -350.0, 10, 10.0)
    loss = (-300.0, -300.0, 300.0, 0.0, 2, 2.0)
    # 1) Todo ganador: 9 de 350 = 3.150 pasan el día 9 en todos los caminos (consistencia: 350 <= 40 % de 3.150)
    outs = simulate([win, win, win], a50, "A", paths=40, horizon=30)
    s = summarize(outs, 30)
    check(all(o["result"] == "PASA" and o["day"] == 9 and o["trades"] == 9 for o in outs) and s["pasa_20"] == 1.0
          and s["dias_mediana"] == 9 and s["oper_mediana"] == 9, "todo ganador: pasa el día 9 con 9 operaciones")
    # 2) Todo perdedor de 300: MLL 48.000; el día 7 el saldo 48.200 - 300 lo toca
    outs = simulate([loss] * 3, a50, "B", paths=40, horizon=30)
    check(all(o["result"] == "QUEMADA" and o["day"] == 7 for o in outs), "todo perdedor de 300: quema el día 7")
    # 3) Ruina del jugador: +-100 por día con MLL FIJO en 48.000 -> pasa con probabilidad 2.000 / 5.000 = 40 %
    fixed = dict(a50, trail_lock=a50["start"])
    pm = [(100.0, 0.0, -100.0, -100.0, 1, 0.0), (-100.0, -100.0, 100.0, 0.0, 1, 0.0)]
    outs_f = simulate(pm, fixed, "A", paths=3000, horizon=3000, with_dd=False)
    p_fixed = sum(1 for o in outs_f if o["result"] == "PASA") / len(outs_f)
    unf = sum(1 for o in outs_f if o["result"] == "SIN_TERMINAR") / len(outs_f)
    check(0.37 <= p_fixed <= 0.43 and unf < 0.01, f"ruina del jugador con MLL fijo: {p_fixed:.3f} cerca de 0,40 (sin terminar {unf:.3f})")
    # 4) El MLL que sube con los cierres baja esa probabilidad (cuenta continua: e^(-21/20) x ~0,69 ~ 0,24)
    outs_t = simulate(pm, a50, "A", paths=3000, horizon=3000, with_dd=False)
    p_trail = sum(1 for o in outs_t if o["result"] == "PASA") / len(outs_t)
    check(p_trail < 0.33, f"MLL móvil: {p_trail:.3f} < 0,33")
    # 5) Misma semilla = mismos caminos; otra semilla = otros
    k = lambda os_: [(o["result"], o["day"]) for o in os_]
    o1 = simulate(pm, a50, "A", paths=200, horizon=200, with_dd=False)
    o2 = simulate(pm, a50, "A", paths=200, horizon=200, with_dd=False)
    o3 = simulate(pm, a50, "A", paths=200, horizon=200, seed=SEED + 1, with_dd=False)
    check(k(o1) == k(o2) and k(o1) != k(o3), "semilla: se repite igual y cambia con otra semilla")
    # 6) Bloques: posiciones seguidas dentro de cada bloque de 10 (circular)
    idx = draw_path(random.Random(7), 7, 25, "B")
    check(len(idx) == 25 and all(0 <= x < 7 for x in idx)
          and all(idx[j + 1] == (idx[j] + 1) % 7 for b in (0, 10, 20) for j in range(b, min(b + 9, 24))), "bloques circulares de 10 días")
    # 7) E2 toma el espejo la mitad de las veces y deja igual los días sin operación
    real, mirror = [(100.0, 0.0), None], [(-100.0, -100.0), None]
    rng = random.Random(3)
    idx = [0, 1] * 2000
    seq = build_seq(real, mirror, idx, [rng.random() for _ in idx])
    ups = sum(1 for x in seq if x is not None and x[0] > 0)
    check(seq[1::2] == [None] * 2000 and 900 <= ups <= 1100, f"E2: espejo en {2000 - ups} de 2000 operaciones")
    # 8) Ventaja necesaria con resultado exacto: cada día una operación de 0 -> con media m, pasa el día ceil(3.000 / m)
    zero = [(0.0, 0.0, 0.0, 0.0, 1, 0.0)]
    e = required_edge(zero, a50, 0.0, 350.0, paths=20, seed=SEED)
    check(e[(60, 0.5)]["media"] == 50 and e[(60, 0.7)]["media"] == 50 and e[(120, 0.5)]["media"] == 25 and e[(120, 0.7)]["media"] == 25
          and all(v["borde_ok"] for v in e.values()), "ventaja necesaria: 50 por operación en 60 días y 25 en 120")
    e = required_edge(zero, a50, 0.0, 20.0, paths=20, seed=SEED)
    check(e[(60, 0.5)]["media"] is None and e[(120, 0.7)]["media"] is None, "ventaja necesaria: con tope 20 no se llega")
    # 9) Caída del saldo de cierre (y el día de la quema cuenta el peor flotante)
    check(abs(drawdown(a50, [(100, 0), (-300, -300), None, (50, 0), (-100, -100)], 5, False) - 350) < 1e-9, "caída 50.100 -> 49.750 = 350")
    no_dll = dict(a50, dll=0.0)
    r = bt.run_account(no_dll, [(100, 0), (-50, -2500)])
    check(r["result"] == "QUEMADA" and r["day"] == 2 and abs(drawdown(no_dll, [(100, 0), (-50, -2500)], 2, True) - 2500) < 1e-9,
          "quema el día 2: la caída cuenta el peor flotante (2.500)")
    check(dll_never_hit([win, loss], a50, 0.0) and not dll_never_hit([(-1300.0, -1300.0, 0.0, 0.0, 1, 0.0)], a50, 0.0),
          "DLL: detecta una operación que llega a -1.200")
    # 10) Lectura del archivo de días: filtra setup, cuenta y variante; rechaza fechas repetidas
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "backtest_dias.csv")
        rows = [["BT-v1", "H2-v1", "50K", "T50", "2026-07-01", "OPERA", "Only50K x10", "10", "70.00", "-95.00", "30.00", "-60.00", "10.00"],
                ["BT-v1", "H2-v1", "50K", "T50", "2026-07-02", "SIN_SENAL", "", "", "", "", "", "", ""],
                ["BT-v1", "H2-v1", "50K", "T50", "2026-07-03", "NO_OPERA_ESTRUCTURA", "-", "", "", "", "", "", ""],
                ["BT-v1-T60", "H2-v1", "50K", "T60", "2026-07-01", "OPERA", "Only50K x10", "10", "30.00", "-95.00", "10.00", "-60.00", "10.00"],
                ["BT-v1", "H3-v1", "50K", "T50", "2026-07-01", "OPERA", "Only50K x5", "5", "-257.50", "-257.50", "345.00", "-7.50", "5.00"],
                ["BT-v1", "H2-v1", "50K-150", "T50", "2026-07-01", "OPERA", "P150 x6", "6", "40.00", "-60.00", "20.00", "-30.00", "6.00"]]
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(bt.DAYS_COLS)
            w.writerows(rows)
        dts, dys = load_days(p, "H2-v1", "50K")
        check(dts == ["2026-07-01", "2026-07-02", "2026-07-03"] and dys == [(70.0, -95.0, 30.0, -60.0, 10, 10.0), None, None],
              "lectura: H2 50K T50 = 3 días, 1 operación")
        check(load_days(p, "H2-v1", "50K-150")[1] == [(40.0, -60.0, 20.0, -30.0, 6, 6.0)], "lectura: cuenta 150/250")
        with open(p, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(rows[1])
        try:
            load_days(p, "H2-v1", "50K")
            check(False, "lectura: fecha repetida rechazada")
        except ValueError:
            check(True, "lectura: fecha repetida rechazada")
    # 11) Control de la repetición contra el resumen, y control negativo (1 centavo de diferencia)
    row = dict(total_usd="920.00", evaluacion="SIN_TERMINAR", dia_evaluacion="104", operaciones="33", dias_evaluables="104")
    res = dict(result="SIN_TERMINAR", day=104)
    check(check_replay(res, 920.0, 33, 104, row) == [] and len(check_replay(res, 920.0, 33, 104, dict(row, total_usd="920.01"))) == 1
          and len(check_replay(res, 920.0, 33, 104, dict(row, dia_evaluacion="103"))) == 1 and check_replay(res, 920.0, 33, 104, None),
          "repetición: igual al resumen y detecta 1 centavo o 1 día de diferencia")
    # 12) Percentiles por rango más cercano
    check(pct([1, 2, 3, 4], 0.25) == 1 and pct([1, 2, 3, 4], 0.5) == 2 and pct([1, 2, 3, 4], 0.75) == 3 and pct([], 0.5) is None,
          "percentiles por rango más cercano")
    print(f"AUTOPRUEBA pase_50k ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas"
          + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
