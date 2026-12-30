"""BACKTEST LUCID (BT-v1) — señales H1-v2 + gestión de las plantillas ATM + reglas de las cuentas Lucid.

Es una simulación sobre datos pasados, no una estrategia validada ni una promesa de resultado. No envía órdenes.
Reglas fijadas ANTES de mirar resultados (versión BT-v1). Cambiarlas después de ver resultados es sobreajuste.

Señales: exactamente las de H1-v2 (tools/fase_b.py, función evaluate; sonda y colchón del stop relativos a la volatilidad del
día anterior): sonda, rechazo, gatillo, entrada al cierre del minuto gatillo con 1 tick de deslizamiento, filtro R:R >= 1 contra
el POC previo, gatillo <= 15:30 ET, máximo 1 operación por día. Son las mismas que muestra el indicador MNQH1 en la gráfica.

Gestión (lo que se opera con las plantillas de NinjaTrader; mismas cuentas que tools/AtmLucid.cs y mnq.ps1 atm):
- 50K: Only50K x2 / x5 / x10 (pierde 250 / gana 350 USD). 25K: Only25K x1 / x2 / x5 (125 / 175 USD).
- Elección de plantilla (fija): la de MÁS contratos cuyo stop queda igual o más lejos que el stop estructural de H1
  (extremo de la sonda +/- 2 ticks, medido desde la entrada). Si ninguna alcanza, no se opera.
- Stop fijo de la plantilla. Al ganar el 50 % del objetivo, el stop pasa a entrada + 1 tick y sigue al precio a
  (disparador - 1) ticks, de a 4 ticks (AutoTrail de NinjaTrader). Objetivo límite: cuenta solo si el precio lo atraviesa por 1 tick.
- Cierre por tiempo 15:55 ET (como H1). Deslizamiento: 1 tick en la entrada y en cada stop. Comisión por MNQ ida y vuelta (parámetro).
- Barras de 1 minuto: el orden dentro del minuto no se conoce, así que se usan supuestos conservadores:
  1) primero el extremo en contra contra el stop vigente; 2) después el objetivo; 3) después el stop se mueve con el extremo
  a favor, y si ese mismo minuto también tocó el stop nuevo, se asume que salió ahí ("ambiguo").

Cuentas (evaluación; reglas de src/LucidCore.cs). Las dos 50K reciben las mismas operaciones: mismo resultado.
- 50K: MLL 2.000 por cierre (se fija en 50.100 al cerrar >= 52.100), objetivo 3.000, DLL 1.200.
- 25K: MLL 1.000 (25.100 al cerrar >= 26.100), objetivo 1.250, DLL 600. Consistencia 40 % en ambas.
- En el día: MLL y DLL contra el peor flotante de la operación (extremo en contra de cada minuto). DLL: corte blando, se cierra en -DLL.
- Pasa cuando ganancia >= objetivo y mejor día <= 40 % de la ganancia (si no, sigue operando hasta cumplirlo).
- Solo de análisis (PASE-v1, 03/12): "50K-150", la 50K con plantillas 150/250 (x1/x2/x3/x6). No va a la gráfica ni al resumen.

Archivos: backtest_resultados.txt, backtest_operaciones.csv, backtest_grafica.csv y backtest_resumen.csv (los lee NinjaTrader),
backtest_dias.csv (cada día evaluable de cada setup, cuenta y variante; lo lee tools/pase_50k.py).

Lectura (una sola historia es una sola muestra):
  a) desde el primer día; b) empezando en cada día de la historia (ventanas solapadas, NO independientes);
  c) control: mismas entradas y plantillas con dirección al azar (2000 repeticiones, semilla fija);
  d) variante H1-V: solo las operaciones cuya sonda tuvo POCO volumen relativo (tools/volumen_amt.py, VOL-v1).
  Con menos de 30 operaciones todo es descriptivo y no permite conclusiones.

Uso:
  python -I -X utf8 tools/backtest_lucid.py --historia evidencia/historia_niveles.csv --dir evidencia [--comision-mnq 1.0] [--salida evidencia]
  python -I -X utf8 tools/backtest_lucid.py --autoprueba
"""
import csv
import os
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402
import segundos  # noqa: E402
import setups  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "BT-v1"
H1_VERSION = "H1-v2"
TICK = fase_b.TICK
USD_PER_TICK = fase_b.USD_PER_TICK      # por contrato MNQ
SLIP = fase_b.SLIPPAGE_TICKS
EXIT_END = fase_b.EXIT_END
MOVE_AT = 0.5
CUSHION = 1
FREQ = 4
CONTROL_REPS = 2000
MIN_N = fase_b.MIN_N

ACCOUNTS = [
    dict(name="50K", start=50000.0, mll=2000.0, trail_lock=52100.0, target=3000.0, dll=1200.0, consistency=0.40,
         max_micros=40, risk=250.0, reward=350.0, qtys=(2, 5, 10), prefix="Only50K"),
    dict(name="25K", start=25000.0, mll=1000.0, trail_lock=26100.0, target=1250.0, dll=600.0, consistency=0.40,
         max_micros=20, risk=125.0, reward=175.0, qtys=(1, 2, 5), prefix="Only25K"),
]
# Cuentas SOLO DE ANÁLISIS (PASE-v1, 03/12, pedida por el usuario): la 50K con plantillas de 150/250. No se escriben en NinjaTrader,
# ni van a la gráfica ni al resumen (los leen MNQBacktest y MNQH2); solo a backtest_operaciones.csv, backtest_dias.csv y el informe.
# Con 1/2/3/6 micros los stops quedan en 75 / 37,5 / 25 / 12,5 pts: las mismas distancias que x5/x10 de la 250/350, más dos.
ANALYSIS_ACCOUNTS = [
    dict(name="50K-150", start=50000.0, mll=2000.0, trail_lock=52100.0, target=3000.0, dll=1200.0, consistency=0.40,
         max_micros=40, risk=150.0, reward=250.0, qtys=(1, 2, 3, 6), prefix="P150"),
]
DAYS_COLS = ["version", "setup", "cuenta", "variante", "fecha", "estado", "plantilla", "cantidad", "neto", "peor", "neto_espejo",
             "peor_espejo", "comision"]


class Template:
    """Igual que AtmPlan.Build (src/LucidCore.cs): ticks hacia abajo para no superar el monto pedido.
    move_at: fracción del objetivo en la que el stop pasa a entrada + 1 tick y empieza a seguir al precio."""

    def __init__(self, prefix, risk_usd, reward_usd, qty, move_at=MOVE_AT):
        per = qty * USD_PER_TICK
        self.name = f"{prefix} x{qty}"
        self.qty = qty
        self.stop = int(risk_usd / per + 1e-9)
        self.target = int(reward_usd / per + 1e-9)
        self.trigger = int(self.target * move_at + 1e-9)
        self.trail = self.trigger - CUSHION
        self.freq = FREQ


def templates_for(acct, move_at=MOVE_AT):
    return [Template(acct["prefix"], acct["risk"], acct["reward"], q, move_at) for q in acct["qtys"]]


# Variante del stop móvil pedida por el usuario el 28/11 (fijada ANTES de ver su resultado): el stop se mueve al 60 % del
# objetivo en lugar del 50 % de las plantillas actuales. Se informa al lado de la actual; la gráfica y el resumen siguen
# mostrando la plantilla real (50 %). La prueba que decide es el contrato que no se usó para elegirla (MNQ 09-26).
VARIANT_MOVE_AT = 0.6


def choose_template(tpls, structural_ticks):
    ok = [t for t in tpls if t.stop >= structural_ticks]
    return max(ok, key=lambda t: t.qty) if ok else None


def simulate_atm(bars_after, direction, close_tk, tpl, entry_tk=None, fill_bar=None):
    """Entrada al cierre close_tk +/- deslizamiento (o al precio entry_tk de una orden límite) con la plantilla tpl.
    fill_bar: minuto en que se ejecutó la orden límite; ahí solo se mira el stop (el resto del minuto no se conoce).
    Resultado en ticks POR CONTRATO."""
    d = direction
    entry = close_tk + d * SLIP if entry_tk is None else entry_tk
    stop = entry - d * tpl.stop
    target = entry + d * tpl.target
    trail_on, anchor, mae = False, 0, 0

    def done(px, reason, b, ambiguous=False):
        nonlocal mae
        mae = max(mae, (entry - px) * d)
        return dict(entry=entry, exit=px, reason=reason, ny=b.ny if b else "", ambiguous=ambiguous,
                    ticks=(px - entry) * d, mae=mae, trailed=trail_on)

    if fill_bar is not None:
        # Para llegar al stop el precio pasa antes por la entrada: salió ahí. Ambiguo solo si ese minuto también tocó el objetivo.
        if fill_bar.l <= stop if d > 0 else fill_bar.h >= stop:
            return done(stop - d * SLIP, "STOP", fill_bar, ambiguous=(fill_bar.h >= target + 1 if d > 0 else fill_bar.l <= target - 1))
        mae = max(mae, (entry - (fill_bar.l if d > 0 else fill_bar.h)) * d)
    for b in bars_after:
        hit_stop = b.l <= stop if d > 0 else b.h >= stop
        hit_target = b.h >= target + 1 if d > 0 else b.l <= target - 1
        if hit_stop:
            return done(stop - d * SLIP, "STOP_MOVIDO" if trail_on else "STOP", b, ambiguous=hit_target)
        mae = max(mae, (entry - (b.l if d > 0 else b.h)) * d)
        if hit_target:
            return done(target, "OBJETIVO", b)
        if fase_b.bar_end_s(b) >= EXIT_END * 60:
            return done(b.c - d * SLIP, "TIEMPO", b)
        fav = ((b.h if d > 0 else b.l) - entry) * d
        moved = False
        if not trail_on and fav >= tpl.trigger:
            trail_on, anchor = True, tpl.trigger
        if trail_on:
            while fav >= anchor + tpl.freq:
                anchor += tpl.freq
            new_stop = entry + d * (anchor - tpl.trail)
            if (new_stop - stop) * d > 0:
                stop, moved = new_stop, True
        if moved and (b.l <= stop if d > 0 else b.h >= stop):
            return done(stop - d * SLIP, "STOP_MOVIDO", b, ambiguous=True)
    last = bars_after[-1] if bars_after else None
    return done((last.c if last else close_tk) - d * SLIP, "FIN_DATOS", last)


def usd_result(res, tpl, commission_mnq):
    comm = commission_mnq * tpl.qty
    net = res["ticks"] * USD_PER_TICK * tpl.qty - comm
    worst = min(-res["mae"] * USD_PER_TICK * tpl.qty - comm, net)
    return net, worst, comm


def run_account(acct, days):
    """days: lista cronológica de None (sin operación) o (neto_usd, peor_usd). Devuelve dict con el resultado."""
    start = acct["start"]
    balance, max_close, best_day = start, start, 0.0
    trades = dll_hits = 0
    for i, day in enumerate(days):
        hi = min(max(max_close, start), acct["trail_lock"])
        mll = hi - acct["mll"]
        pnl = 0.0
        if day is not None:
            trades += 1
            net, worst = day
            dll_level = balance - acct["dll"] if acct["dll"] > 0 else float("-inf")
            if balance + worst <= max(mll, dll_level):
                if mll >= dll_level:
                    return dict(result="QUEMADA", day=i + 1, trades=trades, balance=balance + worst, dll_hits=dll_hits, mll=mll)
                net = -acct["dll"]
                dll_hits += 1
            pnl = net
            balance += pnl
        max_close = max(max_close, balance)
        best_day = max(best_day, pnl)
        profit = balance - start
        if profit >= acct["target"] and best_day <= acct["consistency"] * profit + 1e-9:
            return dict(result="PASA", day=i + 1, trades=trades, balance=balance, dll_hits=dll_hits, mll=mll)
    return dict(result="SIN_TERMINAR", day=len(days), trades=trades, balance=balance, dll_hits=dll_hits,
                mll=min(max(max_close, start), acct["trail_lock"]) - acct["mll"])


def self_test():
    """Escenarios SINTÉTICOS calculados a mano (precios inventados). Devuelve la cantidad de fallas."""
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def bar(m, h, l, c):
        b = fase_b.Bar()
        b.m, b.ny = m, f"2026-11-24 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"
        b.o, b.h, b.l, b.c = c, h, l, c
        b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"HIST_TICKREPLAY"}
        return b

    a50, a25 = ACCOUNTS
    t50, t25 = {t.qty: t for t in templates_for(a50)}, {t.qty: t for t in templates_for(a25)}
    x5 = t50[5]
    check((x5.stop, x5.target, x5.trigger, x5.trail, x5.freq) == (100, 140, 70, 69, 4), "plantilla Only50K x5 = 100/140/70/69/4")
    check((t50[2].stop, t50[10].stop, t50[10].target, t50[10].trigger) == (250, 50, 70, 35), "Only50K x2 y x10")
    check((t25[1].stop, t25[1].target, t25[1].trigger, t25[2].stop, t25[2].target, t25[2].trigger, t25[2].trail, t25[5].stop)
          == (250, 350, 175, 125, 175, 87, 86, 50), "Only25K x1/x2/x5")
    check(choose_template(templates_for(a50), 80).qty == 5 and choose_template(templates_for(a50), 40).qty == 10
          and choose_template(templates_for(a50), 250).qty == 2 and choose_template(templates_for(a50), 251) is None, "elección 50K")
    check(choose_template(templates_for(a25), 100).qty == 2 and choose_template(templates_for(a25), 50).qty == 5, "elección 25K")
    (a150,) = ANALYSIS_ACCOUNTS
    t150 = {t.qty: t for t in templates_for(a150)}
    check(sorted(t150) == [1, 2, 3, 6] and t150[3].name == "P150 x3"
          and [(t150[q].stop, t150[q].target, t150[q].trigger, t150[q].trail) for q in (1, 2, 3, 6)]
          == [(300, 500, 250, 249), (150, 250, 125, 124), (100, 166, 83, 82), (50, 83, 41, 40)],
          "análisis 150/250: x1 300/500, x2 150/250, x3 100/166, x6 50/83 (ticks hacia abajo)")
    check(choose_template(templates_for(a150), 100).qty == 3 and choose_template(templates_for(a150), 101).qty == 2
          and choose_template(templates_for(a150), 50).qty == 6 and choose_template(templates_for(a150), 300).qty == 1
          and choose_template(templates_for(a150), 301) is None, "elección 150/250 por estructura")
    check(all(t.qty * t.stop * USD_PER_TICK <= 150 + 1e-9 and t.qty * t.target * USD_PER_TICK <= 250 + 1e-9 and t.qty <= a150["max_micros"]
              for t in t150.values()), "150/250: ninguna plantilla pasa 150 de riesgo, 250 de objetivo ni 40 micros")
    v50 = {t.qty: t for t in templates_for(a50, VARIANT_MOVE_AT)}
    v25 = {t.qty: t for t in templates_for(a25, VARIANT_MOVE_AT)}
    check((v50[5].trigger, v50[5].trail, v50[10].trigger, v50[2].trigger, v25[2].trigger, v25[2].trail, v50[5].stop, v50[5].target)
          == (84, 83, 42, 210, 105, 104, 100, 140), "variante 60 %: disparadores 84/42/210 (50K) y 105 (25K x2); stop y objetivo sin cambios")
    r = simulate_atm([bar(1, 1080, 1050, 1075), bar(2, 1060, 900, 920)], +1, 1000, v50[5])
    check(r["reason"] == "STOP" and r["ticks"] == -101, "variante 60 %: +79 no llega al disparador 84, el stop sigue en 901 y sale por stop")
    r = simulate_atm([bar(1, 1086, 1050, 1080), bar(2, 1080, 1000, 1010)], +1, 1000, v50[5])
    check(r["reason"] == "STOP_MOVIDO" and r["exit"] == 1001 and r["ticks"] == 0, "variante 60 %: +85 mueve el stop a 1002 (anclaje 84 - 83) y sale en 1001")

    # Compra con x5: cierre 1000 -> entrada 1001, stop 901, objetivo 1141, disparador +70 (1071)
    r = simulate_atm([bar(1, 1080, 1050, 1070), bar(2, 1100, 1060, 1090), bar(3, 1105, 1029, 1040)], +1, 1000, x5)
    # minuto 1: a favor 79 -> anclaje 70, 74, 78 -> stop 1010; minuto 2: a favor 99 -> anclaje 98 -> stop 1030; minuto 3 toca 1030 -> sale 1029
    check(r["reason"] == "STOP_MOVIDO" and r["exit"] == 1029 and r["ticks"] == 28 and not r["ambiguous"] and r["mae"] == 0, "compra: trailing y salida 1029")
    net, worst, comm = usd_result(r, x5, 1.0)
    check(abs(net - (28 * 0.5 * 5 - 5)) < 1e-9 and abs(comm - 5) < 1e-9 and abs(worst - (-5)) < 1e-9, "compra: USD 65 neto con comisión 5")
    r = simulate_atm([bar(1, 1080, 1000, 1070)], +1, 1000, x5)
    check(r["reason"] == "STOP_MOVIDO" and r["ambiguous"] and r["exit"] == 1009 and r["ticks"] == 8, "mismo minuto: disparador y stop nuevo 1010 -> sale 1009")
    r = simulate_atm([bar(1, 1050, 990, 1040), bar(2, 1142, 1030, 1140)], +1, 1000, x5)
    check(r["reason"] == "OBJETIVO" and r["exit"] == 1141 and r["ticks"] == 140 and r["mae"] == 11, "compra: objetivo 1141 (+140)")
    r = simulate_atm([bar(1, 1010, 901, 950)], +1, 1000, x5)
    check(r["reason"] == "STOP" and r["exit"] == 900 and r["ticks"] == -101 and r["mae"] == 101, "compra: stop 901 -> sale 900")
    r = simulate_atm([bar(1, 1142, 901, 950)], +1, 1000, x5)
    check(r["reason"] == "STOP" and r["ambiguous"], "stop y objetivo en el mismo minuto -> stop")
    # Venta con x10: cierre 2000 -> entrada 1999, stop 2049, objetivo 1929, disparador -35 (1964)
    x10 = t50[10]
    r = simulate_atm([bar(1, 1990, 1960, 1965), bar(2, 1970, 1930, 1935)], -1, 2000, x10)
    # minuto 1: a favor 39 -> anclaje 35, 39 -> stop 1999 - 5 = 1994 (máximo 1990: no lo toca);
    # minuto 2: a favor 69 -> anclaje 67 -> stop 1966, y el máximo 1970 lo toca en el mismo minuto -> sale 1967
    check(r["reason"] == "STOP_MOVIDO" and r["exit"] == 1967 and r["ticks"] == 32 and r["ambiguous"], "venta: anclaje 67, stop 1966, toca en el mismo minuto")
    r = simulate_atm([bar(1, 2000, 1960, 1965)], -1, 2000, x10)
    check(r["reason"] == "STOP_MOVIDO" and r["exit"] == 1995 and r["ticks"] == 4 and r["ambiguous"], "venta: el máximo del minuto ya toca el stop nuevo 1994")
    r = simulate_atm([bar(384, 2010, 1990, 2005)], -1, 2000, x10)
    check(r["reason"] == "TIEMPO" and r["exit"] == 2006 and r["ticks"] == -7, "venta: cierre por tiempo 15:55 con deslizamiento")
    # Orden límite (H2): compra ejecutada en 1000 dentro del minuto; el stop de x5 (900) en ese minuto cuenta primero
    r = simulate_atm([bar(2, 1150, 1100, 1140)], +1, None, x5, entry_tk=1000, fill_bar=bar(1, 1010, 899, 950))
    check(r["reason"] == "STOP" and not r["ambiguous"] and r["entry"] == 1000 and r["exit"] == 899, "límite: el minuto de la ejecución toca el stop (no el objetivo) -> stop seguro")
    r = simulate_atm([], +1, None, x5, entry_tk=1000, fill_bar=bar(1, 1141, 899, 950))
    check(r["reason"] == "STOP" and r["ambiguous"] and r["exit"] == 899, "límite: el minuto de la ejecución toca stop y objetivo -> stop ambiguo")
    r = simulate_atm([bar(2, 1141, 990, 1140)], +1, None, x5, entry_tk=1000, fill_bar=bar(1, 1200, 950, 990))
    check(r["reason"] == "OBJETIVO" and r["ticks"] == 140 and r["mae"] == 50, "límite: el objetivo del minuto de ejecución no cuenta; cuenta el siguiente")

    # Cuentas (días sintéticos: (neto, peor))
    res = run_account(a25, [(-300, -300)] * 3 + [(-100, -150)])
    check(res["result"] == "QUEMADA" and res["day"] == 4, "25K: 3 pérdidas de 300 y un flotante de -150 tocan el MLL 24.000")
    res = run_account(a50, [(350, -20)] * 8 + [None] + [(350, -20)])
    check(res["result"] == "PASA" and res["day"] == 10 and res["trades"] == 9, "50K: 9 ganadoras de 350 (3.150) pasan el día 10")
    res = run_account(a25, [(700, 0), (600, 0), (300, 0), (200, 0)])
    check(res["result"] == "PASA" and res["day"] == 4, "25K: mejor día 700 demora el pase hasta 1.800 de ganancia")
    res = run_account(a25, [(1200, 0), (-1100, -1150)])
    check(res["result"] == "SIN_TERMINAR" and res["dll_hits"] == 1 and abs(res["balance"] - 25600) < 1e-9, "25K: el DLL corta en -600 antes del MLL 25.100")
    res = run_account(a25, [(1200, 0), (-500, -500), (-500, -500), (-100, -150)])
    check(res["result"] == "QUEMADA" and res["day"] == 4 and abs(res["mll"] - 25100) < 1e-9, "25K: cierre 26.200 fija el MLL en 25.100")
    res = run_account(a25, [(-650, -650)])
    check(res["result"] == "SIN_TERMINAR" and res["dll_hits"] == 1 and abs(res["balance"] - 24400) < 1e-9, "25K: DLL 600 corta la pérdida")
    # De punta a punta con archivos sintéticos: historia + minutos -> señal H1 (escenario 1 de fase_b) -> plantilla -> CSV
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        rc = write_sample(tmp)
        with open(os.path.join(tmp, "backtest_operaciones.csv"), newline="", encoding="utf-8") as f:
            out = {r["cuenta"]: r for r in csv.DictReader(f) if r["setup"] == H1_VERSION}
        with open(os.path.join(tmp, "backtest_grafica.csv"), newline="", encoding="utf-8") as f:
            ch = {r["cuenta"]: r for r in csv.DictReader(f) if r["setup"] == H1_VERSION}
        with open(os.path.join(tmp, "backtest_resumen.csv"), newline="", encoding="utf-8") as f:
            sm = {(r["setup"], r["cuenta"]): r for r in csv.DictReader(f)}
        c50 = ch.get("50K", {})
        check(c50.get("entrada_ny") == "2026-11-24 09:41" and c50.get("entrada") == "99.00" and c50.get("stop_estructural") == "101.25"
              and c50.get("objetivo_setup") == "96.00" and c50.get("plantilla") == "Only50K x10" and c50.get("cantidad") == "10"
              and c50.get("stop_plantilla") == "111.50" and c50.get("objetivo_plantilla") == "81.50" and c50.get("salida_ny") == "2026-11-24 09:44"
              and c50.get("salida") == "96.25" and c50.get("usd_neto") == "45.00" and c50.get("lado") == "VENTA",
              "archivo para la gráfica 50K: entrada 09:41 en 99,00, stop de plantilla 111,50, objetivo 81,50, salida 96,25")
        s50 = sm.get((H1_VERSION, "50K"), {})
        check(s50.get("operaciones") == "1" and s50.get("ganadoras") == "1" and s50.get("total_usd") == "45.00" and s50.get("evaluacion") == "SIN_TERMINAR"
              and len(sm) == 6, "resumen: 3 setups x 2 cuentas; H1 50K con 1 operación ganadora de 45")
        # venta (H1-v2 con U = 4): entrada 99.00, stop estructural 101.25 = 9 ticks -> x10 (50K) / x5 (25K); fin de datos 96.00 + 1 tick = 96.25
        check(rc == 0 and out.get("50K", {}).get("plantilla") == "Only50K x10" and out["50K"]["entrada"] == "99.00"
              and out["50K"]["stop_estructural_ticks"] == "9"
              and out["50K"]["salida"] == "96.25" and out["50K"]["resultado_ticks_por_contrato"] == "11" and out["50K"]["usd_neto"] == "45.00",
              "punta a punta 50K: Only50K x10, +11 ticks x 10 - 10 de comisión = 45")
        check(out.get("25K", {}).get("plantilla") == "Only25K x5" and out["25K"]["usd_neto"] == "22.50", "punta a punta 25K: Only25K x5 = 22,50")
        # 150/250: stop estructural 9 ticks -> x6 (stop 50, objetivo 83); +11 ticks x 6 = 33 - 6 de comisión = 27
        check(out.get("50K-150", {}).get("plantilla") == "P150 x6" and out["50K-150"]["usd_neto"] == "27.00"
              and ("H1-v2", "50K-150") not in sm and "50K-150" not in ch, "punta a punta 150/250: P150 x6 = 27,00, fuera de la gráfica y del resumen")
        with open(os.path.join(tmp, "backtest_dias.csv"), newline="", encoding="utf-8") as f:
            dd = list(csv.DictReader(f))
        h1 = {(r["cuenta"], r["variante"]): r for r in dd if r["setup"] == H1_VERSION}
        # 1 día evaluable (24/11): 3 setups x 3 cuentas en T50 + la variante T60 solo del setup con señal (H1) en las 2 cuentas reales
        check(len(dd) == 11 and list(dd[0].keys()) == DAYS_COLS
              and h1.get(("50K", "T50"), {}).get("estado") == "OPERA" and h1[("50K", "T50")]["neto"] == "45.00"
              and h1[("50K", "T50")]["cantidad"] == "10" and h1[("50K", "T50")]["comision"] == "10.00"
              and h1.get(("50K-150", "T50"), {}).get("neto") == "27.00" and ("50K-150", "T60") not in h1
              and all(r["estado"] == "SIN_SENAL" for r in dd if r["setup"] != H1_VERSION),
              "backtest_dias.csv: una fila por setup, cuenta, variante y día; H1 50K OPERA +45 (x10, comisión 10); 150/250 +27")
    print(f"AUTOPRUEBA backtest_lucid ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas"
          + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def write_sample(out_dir):
    """Escenario SINTÉTICO fijo de punta a punta (2 días): escribe la historia, los minutos y todos los archivos del backtest en
    out_dir. Lo usan la autoprueba y 'probar' (tools/BacktestCheck.cs lee estos archivos con el código del indicador MNQBacktest)."""
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "historia_niveles.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trade_date", "perfil", "estado", "minutos", "vah", "val", "poc"])
        w.writerow(["2026-11-23", "RTH", "COMPLETO", "SYN_minutos.csv", "100", "95", "96"])
        w.writerow(["2026-11-24", "RTH", "COMPLETO", "SYN_minutos.csv", "101", "94", "97"])
    prev = [(m, 101.0, 100.0, 100.5) for m in range(10)]   # día anterior: rango de 1 punto -> U = 4 ticks -> sonda 4, colchón 1
    path = [(0, 100.75, 100.25, 100.5), (1, 101.0, 100.5, 100.75), (2, 100.75, 100.25, 100.5), (3, 100.75, 100.25, 100.5),
            (4, 100.75, 100.25, 100.5), (5, 100.75, 100.0, 100.25), (6, 100.5, 99.75, 100.0), (7, 100.25, 99.5, 99.75),
            (8, 100.0, 99.5, 99.75), (9, 99.75, 99.5, 99.75), (10, 99.75, 99.5, 99.5), (11, 99.5, 99.0, 99.25),
            (12, 99.25, 98.0, 98.25), (13, 98.5, 96.5, 96.75), (14, 97.0, 95.75, 96.0)]
    with open(os.path.join(out_dir, "SYN_minutos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["segmento", "trade_date", "ny", "apertura", "maximo", "minimo", "cierre", "volumen", "compra_estricta",
                    "venta_estricta", "barrido_compra", "barrido_venta", "fuente", "perfil"])
        for dd, rows_ in (("2026-11-23", prev), ("2026-11-24", path)):
            for m, h, l, c in rows_:
                w.writerow(["RTH", dd, f"{dd} {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}:00", c, h, l, c, 1, 0, 0, 0, 0, "HIST_TICKREPLAY", f"{c}:1"])
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return main(["x", "--historia", os.path.join(out_dir, "historia_niveles.csv"), "--dir", out_dir, "--comision-mnq", "1"])


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    if len(argv) > 2 and argv[1] == "--muestra":
        rc = write_sample(argv[2])
        print(f"backtest_lucid: muestra SINTÉTICA escrita en {argv[2]} (código {rc})")
        return rc
    hist_path, ev_dir, out_dir, commission = None, None, None, 1.0
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--historia":
            hist_path = argv[i + 1]; i += 2
        elif a == "--dir":
            ev_dir = argv[i + 1]; i += 2
        elif a == "--salida":
            out_dir = argv[i + 1]; i += 2
        elif a == "--comision-mnq":
            commission = float(argv[i + 1]); i += 2
        else:
            print(__doc__); return 2
    if not hist_path:
        print(__doc__); return 2
    ev_dir = ev_dir or os.path.dirname(hist_path)
    out_dir = out_dir or ev_dir
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    rth_dates, days, signals, _ = fase_b.evaluate(hist_path, ev_dir, version=H1_VERSION)
    evaluated = [d for d in days if "minutos_rth" in d]
    vol_cls = volumen_amt.signal_classes(hist_path, ev_dir, signals) if signals else {}
    # Señales de cada setup en un formato común: entrada exacta, stop estructural, minutos posteriores y minuto de ejecución.
    all_setups = [(H1_VERSION, [dict(fecha=s["fecha"], side=s["side"], direction=s["direction"], structural=s["risk"],
                                     entry_tk=s["trig_bar"].c + s["direction"] * SLIP, after=s["after"], fill_bar=None, ny=s["trig_ny"],
                                     target_tk=s["target"], own_reason=s["reason"], own_R=s["R"])
                                for s in signals])]
    raw = [(name, setups.evaluate(hist_path, ev_dir, name)[1]) for name in setups.SETUPS]
    # Barras de 1 segundo (si la historia las tiene): cada operación se vuelve a simular desde la entrada con segundos.
    sig_dates = {s["fecha"] for s in signals} | {s["fecha"] for _, sg in raw for s in sg}
    secs = segundos.load_for(hist_path, ev_dir, sig_dates) if sig_dates else {}
    for name, sg in raw:
        setups.apply_seconds(sg, secs)      # resultado propio del setup (R) con segundos, para la gráfica y el resumen
        all_setups.append((name, [dict(fecha=s["fecha"], side=s["side"], direction=s["direction"], structural=s["risk"], entry_tk=s["entry"],
                                       after=s["after"], fill_bar=s["fill_bar"], ny=s["entry_ny"],
                                       target_tk=s["target"], own_reason=s["reason"], own_R=s["R"]) for s in sg]))

    say(f"BACKTEST {VERSION} — setups {', '.join(n for n, _ in all_setups)} + plantillas Only50K / Only25K + reglas Lucid (simulación; NO valida una ventaja)")
    say(f"Historia: {len(rth_dates)} sesiones RTH | días evaluables: {len(evaluated)} "
        f"({evaluated[0]['fecha'] if evaluated else '-'} a {evaluated[-1]['fecha'] if evaluated else '-'}) | señales: "
        + ", ".join(f"{n} {len(sg)}" for n, sg in all_setups))
    say(f"Comisión supuesta: USD {commission:.2f} por MNQ ida y vuelta | deslizamiento 1 tick en entrada y stops | "
        f"stop al {MOVE_AT * 100:.0f} % del objetivo a entrada + {CUSHION} tick, paso {FREQ} ticks | cierre 15:55 ET")
    say("Cada setup se mide por separado, como si fuera la única estrategia de la cuenta.")
    say(f"Resolución: barras de 1 segundo para {len(secs)} de {len(sig_dates)} fechas con señal; el resto con barras de 1 minuto "
        "(supuesto conservador dentro del minuto).")

    rows, chart_rows, summary_rows, comp, days_rows = [], [], [], [], []
    for setup_name, sigs in all_setups:
        say("")
        say(f"################ {setup_name} ################")
        comp += report_setup(setup_name, sigs, evaluated, vol_cls if setup_name == H1_VERSION else None, commission, say, rows, chart_rows,
                             summary_rows, secs, days_rows=days_rows)
    say("")
    say(f"################ VARIANTE: stop móvil al {VARIANT_MOVE_AT * 100:.0f} % del objetivo (pedida el 28/11, fijada antes de verla) ################")
    say("Mismas entradas, mismas plantillas (stop y objetivo); solo cambia en qué punto se mueve el stop a entrada + 1 tick y empieza a seguir.")
    for setup_name, sigs in all_setups:
        if not sigs:
            continue
        say("")
        say(f"################ {setup_name} · variante ################")
        comp += report_setup(setup_name, sigs, evaluated, None, commission, say, rows, chart_rows, summary_rows, secs, move_at=VARIANT_MOVE_AT,
                             days_rows=days_rows)
    say("")
    say("################ ANÁLISIS: 50K con plantillas de 150/250 (PASE-v1, pedida el 03/12; no son plantillas de NinjaTrader) ################")
    say("Mismas entradas y la misma gestión (stop móvil al 50 %); cambian el monto por operación y las cantidades (x1/x2/x3/x6). "
        "No va a la gráfica ni al resumen.")
    for setup_name, sigs in all_setups:
        say("")
        say(f"################ {setup_name} · 150/250 ################")
        report_setup(setup_name, sigs, evaluated, None, commission, say, rows, [], [], secs, accounts=ANALYSIS_ACCOUNTS, days_rows=days_rows)
    say("")
    say("################ COMPARACIÓN: stop móvil 50 % (plantilla actual) vs variante ################")
    say(f"{'setup':7} {'cuenta':6} {'mueve':>5} {'oper':>4} {'gana':>9} {'gan.media':>9} {'pérd.media':>10} {'empate':>7} {'total USD':>10} "
        f"{'gana c/stop movido':>18} {'desde día 1':>16} {'ventanas quemadas':>17} {'azar>=real':>10}")
    for c in sorted(comp, key=lambda c: (c["setup"], c["acct"], c["move_at"])):
        if not c["n"]:
            continue
        say(f"{c['setup']:7} {c['acct']:6} {c['move_at'] * 100:4.0f}% {c['n']:4d} {c['wins']:3d} ({c['wins'] / c['n']:4.0%}) {c['avg_win']:9.0f} "
            f"{c['avg_loss']:10.0f} {'' if c['breakeven'] is None else format(c['breakeven'], '.0%'):>7} {c['total']:+10.2f} {c['moved_win']:18d} "
            f"{c['result'] + ' ' + str(c['day']):>16} {str(c['burned_windows']) + '/' + str(c['windows']):>17} "
            f"{'' if c['ctrl'] is None else format(c['ctrl'], '.2f'):>10}")
    say("'empate' = acierto necesario para no perder con esa ganancia y pérdida media. Muestra chica: descriptivo; decide el contrato no usado (MNQ 09-26).")

    os.makedirs(out_dir, exist_ok=True)
    # Para el indicador MNQBacktest (dibuja cada operación en la gráfica) — una fila por setup, fecha y cuenta.
    with open(os.path.join(out_dir, "backtest_grafica.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CHART_COLS)
        w.writerows(chart_rows)
    with open(os.path.join(out_dir, "backtest_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_COLS)
        w.writerows(summary_rows)
    with open(os.path.join(out_dir, "backtest_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "setup", "cuenta", "fecha", "lado", "stop_estructural_ticks", "plantilla", "entrada_ny", "entrada", "salida_ny", "salida",
                    "resultado_ticks_por_contrato", "motivo", "ambiguo", "usd_bruto", "comision", "usd_neto", "peor_flotante_usd", "usd_espejo",
                    "resolucion", "motivo_con_minutos", "ambiguo_con_minutos", "usd_neto_con_minutos"])
        w.writerows(rows)
    # Para tools/pase_50k.py (PASE-v1): cada día evaluable de cada setup, cuenta y variante, con o sin operación.
    with open(os.path.join(out_dir, "backtest_dias.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(DAYS_COLS)
        w.writerows(days_rows)
    with open(os.path.join(out_dir, "backtest_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"backtest_lucid.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


CHART_COLS = ["version", "setup", "cuenta", "fecha", "lado", "entrada_ny", "entrada", "stop_estructural", "objetivo_setup", "resultado_setup",
              "R_setup", "plantilla", "cantidad", "stop_plantilla", "objetivo_plantilla", "salida_ny", "salida", "motivo", "ambiguo", "usd_neto",
              "resolucion"]
SUMMARY_COLS = ["version", "setup", "cuenta", "dias_evaluables", "senales", "operaciones", "sin_plantilla", "ganadoras", "total_usd",
                "evaluacion", "dia_evaluacion", "ventanas_pasa", "ventanas_quema", "ventanas_sin_terminar", "control_mayor_o_igual"]


def report_setup(setup_name, sigs, evaluated, vol_cls, commission, say, rows, chart_rows, summary_rows, secs=None, move_at=MOVE_AT,
                 accounts=None, days_rows=None):
    """Informe de un setup con las plantillas (move_at = dónde se mueve el stop). Solo la plantilla real (MOVE_AT) escribe las
    filas de la gráfica y del resumen; una variante solo escribe sus operaciones (versión con sufijo -T<porcentaje>).
    accounts: cuentas a operar (ACCOUNTS por omisión). days_rows: si se da, recibe una fila por cuenta y día evaluable (DAYS_COLS).
    Devuelve una fila de comparación por cuenta."""
    variant = abs(move_at - MOVE_AT) > 1e-9
    version = VERSION if not variant else f"{VERSION}-T{round(move_at * 100)}"
    variant_tag = f"T{round(move_at * 100)}"
    days_rows = days_rows if days_rows is not None else []
    chart_rows = chart_rows if not variant else []
    summary_rows = summary_rows if not variant else []
    stats_out = []
    by_date = {s["fecha"]: s for s in sigs}
    rng = random.Random(24680)
    pxf = lambda t: f"{t * TICK:.2f}"
    secs = secs or {}
    aggs = {d: segundos.minute_ohlc(v) for d, v in secs.items()}
    # Por señal: (segundo de ejecución, segundos posteriores) si los segundos reproducen exactamente esos minutos; si no, None.
    refined = {s["fecha"]: segundos.refine(secs.get(s["fecha"]), s["after"], s["fill_bar"], s["entry_tk"], s["direction"], aggs.get(s["fecha"]))
               for s in sigs}
    for acct in (accounts or ACCOUNTS):
        tpls = templates_for(acct, move_at)
        say("")
        say(f"=== {setup_name} · cuenta {acct['name']} (evaluación) · stop móvil al {move_at * 100:.0f} % del objetivo"
            + (" (VARIANTE)" if variant else " (plantilla actual)")
            + f" — plantillas {', '.join(t.name for t in tpls)} | MLL {acct['mll']:.0f} | "
            f"objetivo {acct['target']:.0f} | DLL {acct['dll']:.0f} | consistencia {acct['consistency'] * 100:.0f} %"
            + (" | vale para las dos 50K (mismas operaciones)" if acct["name"] == "50K" else ""))
        seq, seq_mirror, skipped, trades = [], [], 0, []
        for d in evaluated:
            s = by_date.get(d["fecha"])
            if s is None:
                seq.append(None); seq_mirror.append(None)
                days_rows.append([version, setup_name, acct["name"], variant_tag, d["fecha"], "SIN_SENAL", "", "", "", "", "", "", ""])
                continue
            tpl = choose_template(tpls, s["structural"])
            if tpl is None:
                skipped += 1
                seq.append(None); seq_mirror.append(None)
                days_rows.append([version, setup_name, acct["name"], variant_tag, d["fecha"], "NO_OPERA_ESTRUCTURA", "-", "", "", "", "", "", ""])
                rows.append([version, setup_name, acct["name"], s["fecha"], s["side"], s["structural"], "-", "", "", "", "", "", "NO_OPERA_ESTRUCTURA",
                             "", "", "", "", "", "", "", "", "", ""])
                chart_rows.append([VERSION, setup_name, acct["name"], s["fecha"], s["side"], s["ny"][:16], pxf(s["entry_tk"]),
                                   pxf(s["entry_tk"] - s["direction"] * s["structural"]), pxf(s["target_tk"]), s["own_reason"], f"{s['own_R']:.3f}",
                                   "-", 0, "", "", "", "", "NO_OPERA_ESTRUCTURA", 0, "", ""])
                continue
            r_min = simulate_atm(s["after"], s["direction"], None, tpl, entry_tk=s["entry_tk"], fill_bar=s["fill_bar"])
            ref = refined.get(s["fecha"])
            if ref is not None:
                fill, after, res_src = ref[0], ref[1], "SEGUNDOS"
            else:
                fill, after, res_src = s["fill_bar"], s["after"], "MINUTOS"
            r = simulate_atm(after, s["direction"], None, tpl, entry_tk=s["entry_tk"], fill_bar=fill)
            m = simulate_atm(after, -s["direction"], None, tpl, entry_tk=s["entry_tk"], fill_bar=fill)
            net, worst, comm = usd_result(r, tpl, commission)
            mnet, mworst, _ = usd_result(m, tpl, commission)
            net_min = usd_result(r_min, tpl, commission)[0]
            seq.append((net, worst)); seq_mirror.append(((net, worst), (mnet, mworst)))
            days_rows.append([version, setup_name, acct["name"], variant_tag, d["fecha"], "OPERA", tpl.name, tpl.qty, f"{net:.2f}", f"{worst:.2f}",
                              f"{mnet:.2f}", f"{mworst:.2f}", f"{comm:.2f}"])
            trades.append(dict(fecha=s["fecha"], side=s["side"], tpl=tpl, res=r, net=net, worst=worst, mnet=mnet, src=res_src, res_min=r_min, net_min=net_min))
            px = lambda t: f"{t * TICK:.2f}"
            rows.append([version, setup_name, acct["name"], s["fecha"], s["side"], s["structural"], tpl.name, s["ny"][11:], px(r["entry"]), r["ny"][11:],
                         px(r["exit"]), r["ticks"], r["reason"], int(r["ambiguous"]), f"{r['ticks'] * USD_PER_TICK * tpl.qty:.2f}",
                         f"{comm:.2f}", f"{net:.2f}", f"{worst:.2f}", f"{mnet:.2f}", res_src, r_min["reason"], int(r_min["ambiguous"]), f"{net_min:.2f}"])
            d_ = s["direction"]
            chart_rows.append([VERSION, setup_name, acct["name"], s["fecha"], s["side"], s["ny"][:16], pxf(r["entry"]),
                               pxf(r["entry"] - d_ * s["structural"]), pxf(s["target_tk"]), s["own_reason"], f"{s['own_R']:.3f}",
                               tpl.name, tpl.qty, pxf(r["entry"] - d_ * tpl.stop), pxf(r["entry"] + d_ * tpl.target), r["ny"][:16], pxf(r["exit"]),
                               r["reason"], int(r["ambiguous"]), f"{net:.2f}", res_src])
        n = len(trades)
        say(f"Operaciones: {n} | sin operar porque la estructura supera el stop más amplio: {skipped}")
        for t in trades:
            r = t["res"]
            changed = t["src"] == "SEGUNDOS" and (r["reason"] != t["res_min"]["reason"] or abs(t["net"] - t["net_min"]) > 1e-9)
            say(f"  {t['fecha']} {t['side']:6} {t['tpl'].name:12} -> {r['reason']:11} {r['ticks']:+5d} ticks x {t['tpl'].qty:2d} = "
                f"USD {t['net']:+8.2f} neto (peor flotante {t['worst']:+.2f}){' ambiguo' if r['ambiguous'] else ''} | espejo {t['mnet']:+.2f}"
                + (" [seg]" if t["src"] == "SEGUNDOS" else " [min]")
                + (f" | con minutos: {t['res_min']['reason']}{' ambiguo' if t['res_min']['ambiguous'] else ''} USD {t['net_min']:+.2f}" if changed else ""))
        if n:
            n_sec = sum(1 for t in trades if t["src"] == "SEGUNDOS")
            amb_min = sum(1 for t in trades if t["res_min"]["ambiguous"])
            say(f"Resolución: {n_sec} de {n} con segundos | ambiguos con minutos {amb_min} -> ahora {sum(1 for t in trades if t['res']['ambiguous'])} | "
                f"resultados que cambian con segundos {sum(1 for t in trades if t['src'] == 'SEGUNDOS' and abs(t['net'] - t['net_min']) > 1e-9)} | "
                f"total con minutos USD {sum(t['net_min'] for t in trades):+.2f}")
        if n:
            wins = sum(1 for t in trades if t["net"] > 0)
            say(f"Resumen: ganadoras {wins}/{n} | total USD {sum(t['net'] for t in trades):+.2f} | media USD {sum(t['net'] for t in trades) / n:+.2f} | "
                f"objetivo {sum(1 for t in trades if t['res']['reason'] == 'OBJETIVO')} | stop {sum(1 for t in trades if t['res']['reason'] == 'STOP')} | "
                f"stop movido {sum(1 for t in trades if t['res']['reason'] == 'STOP_MOVIDO')} | tiempo {sum(1 for t in trades if t['res']['reason'] == 'TIEMPO')} | "
                f"ambiguos {sum(1 for t in trades if t['res']['ambiguous'])}")
        full = run_account(acct, seq)
        say(f"a) Desde el primer día: {full['result']} en el día {full['day']} con {full['trades']} operaciones | saldo {full['balance']:,.2f}"
            + (f" | cortes por DLL {full['dll_hits']}" if full["dll_hits"] else ""))
        outs = [run_account(acct, seq[k:]) for k in range(len(seq))]
        if outs:
            cnt = {k: sum(1 for o in outs if o["result"] == k) for k in ("PASA", "QUEMADA", "SIN_TERMINAR")}
            passed = sorted(o["day"] for o in outs if o["result"] == "PASA")
            say(f"b) Empezando en cada uno de los {len(outs)} días (ventanas solapadas, NO independientes): pasa {cnt['PASA']} | "
                f"quema {cnt['QUEMADA']} | sin terminar {cnt['SIN_TERMINAR']}"
                + (f" | días hasta pasar (mediana) {passed[len(passed) // 2]}" if passed else ""))
        ctrl_ge = None
        if n:
            ctrl = {"PASA": 0, "QUEMADA": 0, "SIN_TERMINAR": 0}
            tot_real = sum(t["net"] for t in trades)
            ge = 0
            for _ in range(CONTROL_REPS):
                pick = [None if x is None else (x[0] if rng.random() < 0.5 else x[1]) for x in seq_mirror]
                ctrl[run_account(acct, pick)["result"]] += 1
                ge += sum(p[0] for p in pick if p is not None) >= tot_real - 1e-9
            say(f"c) Control con dirección al azar ({CONTROL_REPS} repeticiones, desde el primer día): pasa {ctrl['PASA'] / CONTROL_REPS:.0%} | "
                f"quema {ctrl['QUEMADA'] / CONTROL_REPS:.0%} | sin terminar {ctrl['SIN_TERMINAR'] / CONTROL_REPS:.0%} | "
                f"fracción del control con total >= real: {ge / CONTROL_REPS:.2f}")
            ctrl_ge = ge / CONTROL_REPS
            if vol_cls is not None:
                seq_v = [x if x is not None and vol_cls.get(d["fecha"], (None, ""))[1] == "POCO" else None for d, x in zip(evaluated, seq)]
                nv = sum(1 for x in seq_v if x is not None)
                fv = run_account(acct, seq_v)
                outs_v = [run_account(acct, seq_v[k:]) for k in range(len(seq_v))]
                say(f"d) Variante H1-V (solo sondas con POCO volumen; VOL-v1): {nv} operaciones, total USD {sum(x[0] for x in seq_v if x is not None):+.2f} | "
                    f"desde el primer día: {fv['result']} en el día {fv['day']} | empezando en cada día: pasa "
                    f"{sum(1 for o in outs_v if o['result'] == 'PASA')} / quema {sum(1 for o in outs_v if o['result'] == 'QUEMADA')} / "
                    f"sin terminar {sum(1 for o in outs_v if o['result'] == 'SIN_TERMINAR')} | sondas sin clase (pocas sesiones previas): "
                    f"{sum(1 for t in trades if vol_cls.get(t['fecha'], (None, 'NO_EVALUABLE'))[1] == 'NO_EVALUABLE')}")
            if n < MIN_N:
                say(f"MUESTRA INSUFICIENTE: {n} operaciones (< {MIN_N}). Es descriptivo y no permite ninguna conclusión.")
        else:
            say("Sin operaciones: no hay nada que medir todavía.")
        wcnt = {k: sum(1 for o in outs if o["result"] == k) for k in ("PASA", "QUEMADA", "SIN_TERMINAR")}
        summary_rows.append([VERSION, setup_name, acct["name"], len(evaluated), len(sigs), n, skipped, sum(1 for t in trades if t["net"] > 0),
                             f"{sum(t['net'] for t in trades):.2f}", full["result"], full["day"], wcnt["PASA"], wcnt["QUEMADA"], wcnt["SIN_TERMINAR"],
                             "" if ctrl_ge is None else f"{ctrl_ge:.2f}"])
        wins = [t["net"] for t in trades if t["net"] > 0]
        losses = [-t["net"] for t in trades if t["net"] <= 0]
        aw = sum(wins) / len(wins) if wins else 0.0
        al = sum(losses) / len(losses) if losses else 0.0
        stats_out.append(dict(setup=setup_name, acct=acct["name"], move_at=move_at, n=n, wins=len(wins), total=sum(t["net"] for t in trades),
                              avg_win=aw, avg_loss=al, breakeven=(al / (aw + al) if aw + al > 0 else None), result=full["result"], day=full["day"],
                              burned_windows=wcnt["QUEMADA"], windows=len(outs), ctrl=ctrl_ge,
                              moved_win=sum(1 for t in trades if t["res"]["reason"] == "STOP_MOVIDO" and t["net"] > 0)))
    return stats_out


if __name__ == "__main__":
    sys.exit(main(sys.argv))
