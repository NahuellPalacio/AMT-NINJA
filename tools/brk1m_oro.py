"""RUPTURA EN 1 MINUTO EN EL ORO, DE NOCHE (BRK1M-ORO-v1) — la operativa manual del usuario, pasada a regla y probada.
Ficha: evidencia/brk1m_oro_ficha.md, congelada el 2026-12-08 14:53:42 -0300 antes de escribir este código
(sha256 39d7842294b025c5e4c83db0938916bc6a4c337ea44ff340c395fe05a3c0881d, en evidencia/brk1m_oro_ficha.sha256.txt).
NO envía órdenes, NO toca el bot ni NinjaTrader: lee las barras de minuto de la base de NinjaTrader (solo lectura).

Señal (en cada vela de 1 minuto con inicio entre las 20:30 y las 22:29 hora argentina): cierra al menos 1 tick afuera del máximo
(mínimo) de las N velas anteriores de la misma sesión, con cuerpo a favor >= 50 % del rango y volumen mayor que el promedio de esas
N. Entrada al cierre con 1 tick de deslizamiento; Only25K x1 tal cual (stop 250, objetivo 350, sigue desde 175 a 174 de a 4) con
USD 1 por tick (MGC); salida por tiempo al cierre del minuto que termina a las 22:55; una posición a la vez. Gestión, simuladores y
cuenta: backtest_lucid.simulate_atm / usd_result / run_account y e2s_minutos.path_points, con las constantes del oro de e2s_oro.py.
N se elige entre 5, 10, 15 y 20 SOLO con 2021-2024; 2025-2026 confirma el N elegido y nada más.

Uso (python -I -X utf8):
  brk1m_oro.py --autoprueba                 escenarios SINTÉTICOS
  brk1m_oro.py [--db <db>] [--salida <dir>] la prueba -> brk1m_oro_resultados.txt y brk1m_oro_operaciones.csv
"""
import collections
import csv
import glob
import math
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import e2s_minutos as em  # noqa: E402
import e2s_oro as eo  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "BRK1M-ORO-v1"
FICHA_SHA256 = "39d7842294b025c5e4c83db0938916bc6a4c337ea44ff340c395fe05a3c0881d"
TICK = eo.TICK
N_GRID = (5, 10, 15, 20)
SIG_LAST_S = 120 * 60                 # señales en velas con inicio antes de las 22:30
WIN_START_MIN, WIN_LEN_MIN, WIN_MIN_BARS = eo.WIN_START_MIN, eo.WIN_LEN_MIN, eo.WIN_MIN_BARS
SLIP = 1
DEV_FIRST, DEV_LAST = date(2021, 10, 28), date(2024, 12, 31)
CONF_FIRST, CONF_LAST = date(2025, 1, 1), date(2026, 12, 7)
MIN_DEV_TRADES = 100
MIN_CONF_TRADES, MIN_CONF_QUARTERS = 30, 4
FULL_NIGHTS = 40
BIAS_PER_TRADE = 6.50
COMMISSION, COMMISSION_ALT = 1.00, 1.50
NIGHT_WEEKDAYS = eo.NIGHT_WEEKDAYS
SIMULATORS = ("CAMINO", "PESIMISTA")


def template():
    """Only25K x1 tal cual (en ticks) con USD 1 por tick: stop 250, objetivo 350, trigger 175, trail 174, de a 4."""
    return bt.Template("Only25K", 250.0, 350.0, 1)


# ---------------------------------------------------------------- datos
def load_sessions(db_root):
    """{contrato: {noche (fecha AR): [barras desde las 18:00 de Nueva York hasta las 22:59 AR]}}, {contrato: fechas malas}, errores.
    En cada barra: s = segundos desde las 20:30 hora argentina (negativo antes), ny = hora ARGENTINA de inicio."""
    out, bad, errors = {}, {}, []
    for folder in sorted(glob.glob(os.path.join(db_root, "minute", "GC *"))):
        c = os.path.basename(folder)
        sess, b_dates = collections.defaultdict(list), set()
        for path in sorted(glob.glob(os.path.join(folder, "*.Last.ncd"))):
            try:
                _, bars = nm.read_minutes(path, True)
            except nm.NcdError as e:
                errors.append(f"{c}: {e}")
                loc = datetime.strptime(os.path.basename(path)[:8], "%Y%m%d").date()
                b_dates.update({loc, loc + timedelta(days=1)})
                continue
            for t, o, h, l, cl, v in bars:
                ny = nm.ny_of_local(t - nm.UNIT_MIN)
                if ny.hour < 18:
                    continue
                start_local = nm.EPOCH + timedelta(microseconds=(t - nm.UNIT_MIN) // 10)
                m_ar = start_local.hour * 60 + start_local.minute
                if start_local.date() != ny.date() or m_ar >= WIN_START_MIN + WIN_LEN_MIN:
                    continue
                b = nm.MBar()
                b.o, b.h, b.l, b.c, b.v = o, h, l, cl, v
                b.ny = start_local.strftime("%Y-%m-%d %H:%M:%S")
                b.s = (m_ar - WIN_START_MIN) * 60
                b.m, b.end_s = b.s // 60, b.s + 60
                sess[start_local.date()].append(b)
        for k in sess:
            sess[k].sort(key=lambda b: b.s)
        out[c], bad[c] = sess, b_dates
    return out, bad, errors


def evaluable_nights(sessions, bad, first, last):
    """[(noche, contrato, barras de la sesión)] entre first y last, y los motivos de las que no cuentan."""
    nights, why = [], collections.Counter()
    dates = sorted({d for s in sessions.values() for d in s if first <= d <= last})
    for d in dates:
        if d.weekday() not in NIGHT_WEEKDAYS:
            continue
        best, best_v = None, -1
        for c, s in sessions.items():
            if d in s:
                v = sum(b.v for b in s[d] if b.s >= 0)
                if v > best_v:
                    best, best_v = c, v
        bars = sessions[best][d]
        if d in bad[best]:
            why["archivo_de_minutos_ilegible"] += 1
        elif sum(1 for b in bars if 0 <= b.s < WIN_LEN_MIN * 60) < WIN_MIN_BARS:
            why["ventana_incompleta"] += 1
        else:
            nights.append((d, best, bars))
            why["evaluable"] += 1
    return nights, why


# ---------------------------------------------------------------- regla
def signal(b, prev):
    """+1 compra, -1 venta, 0 nada: cierra >= 1 tick afuera del máximo / mínimo de prev, cuerpo a favor >= 50 % del rango, volumen >
    promedio de prev. Precios en ticks (enteros): cuerpo >= 50 % se compara como 2 x cuerpo >= rango."""
    rng = b.h - b.l
    if rng <= 0 or not prev:
        return 0
    hi, lo = max(x.h for x in prev), min(x.l for x in prev)
    vol_ok = b.v * len(prev) > sum(x.v for x in prev)
    if not vol_ok:
        return 0
    if b.c >= hi + 1 and b.c > b.o and 2 * (b.c - b.o) >= rng:
        return 1
    if b.c <= lo - 1 and b.o > b.c and 2 * (b.o - b.c) >= rng:
        return -1
    return 0


def simulate(after, d, entry, tpl, sim):
    """Desde la vela siguiente a la entrada: PESIMISTA con las barras de minuto (stop primero si un minuto toca los dos), CAMINO con
    el camino probable dentro de cada minuto."""
    if sim == "PESIMISTA":
        return bt.simulate_atm(after, d, None, tpl, entry_tk=entry)
    pts = []
    for b in after:
        pts += em.path_points(b)[0]
    return bt.simulate_atm(pts, d, None, tpl, entry_tk=entry)


def night_trades(bars, n, sim, tpl, commission=COMMISSION):
    """Las operaciones de una noche con una posición a la vez."""
    trades = []
    idx = {b.ny: i for i, b in enumerate(bars)}
    i = 0
    while i < len(bars):
        b = bars[i]
        if b.s >= SIG_LAST_S:
            break
        if b.s >= 0 and i >= n:
            d = signal(b, bars[i - n:i])
            after = bars[i + 1:]
            if d and after:
                entry = b.c + d * SLIP
                r = simulate(after, d, entry, tpl, sim)
                net, worst, _ = bt.usd_result(r, tpl, commission)
                alt, _, _ = bt.usd_result(r, tpl, COMMISSION_ALT)
                trades.append(dict(d=d, entry=entry, entry_ny=b.ny, r=r, net=net, worst=worst, net_alt=alt))
                j = idx.get(r["ny"])
                if j is None or j <= i:
                    break
                i = j + 1
                continue
        i += 1
    return trades


def run_nights(nights, n, sim, tpl):
    """{noche: [operaciones]}."""
    return {d: night_trades(bars, n, sim, tpl) for d, c, bars in nights}


def choose_n(dev):
    """dev: {N: (operaciones, neto)}. (N elegido o None, motivo)."""
    ok = [(n, t, net) for n, (t, net) in dev.items() if t >= MIN_DEV_TRADES]
    if not ok:
        return None, "MUESTRA INSUFICIENTE"
    best = max(ok, key=lambda x: (round(x[2], 2), -x[0]))
    return best[0], "elegido"


def quarter_of(d):
    return f"{d.year}-T{(d.month - 1) // 3 + 1}"


def decide(n_trades, total, per_q, burned_q):
    full = [q for q, (nn, _) in per_q.items() if nn >= FULL_NIGHTS]
    if n_trades < MIN_CONF_TRADES or len(full) < MIN_CONF_QUARTERS:
        return "MUESTRA INSUFICIENTE", dict(trades=n_trades, full=len(full))
    adj = total - BIAS_PER_TRADE * n_trades
    wins = sum(1 for q in full if per_q[q][1] > 0)
    need = math.ceil(2 * len(full) / 3)
    burns = sum(1 for q in full if burned_q.get(q))
    max_burn = (2 * len(full)) // 12
    ok = dict(a=adj > 0, b=wins >= need, c=burns <= max_burn, adj=adj, wins=wins, need=need, full=len(full), burns=burns,
              max_burn=max_burn, trades=n_trades)
    return ("CONFIRMA" if ok["a"] and ok["b"] and ok["c"] else "NO SE CONFIRMA"), ok


# ---------------------------------------------------------------- estudio
def summary(by_night):
    tr = [t for ts in by_night.values() for t in ts]
    return len(tr), sum(t["net"] for t in tr), tr


def run_study(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    eo.use_gold_constants()
    tpl = template()
    acct = dict(bt.ACCOUNTS[0])
    sessions, bad, errors = load_sessions(db)
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · contratos GC: {len(sessions)} · archivos ilegibles: {len(errors)}")
    for e in errors:
        say("   " + e)
    say(f"Plantilla: {tpl.name} stop {tpl.stop} · objetivo {tpl.target} · trigger {tpl.trigger} · trail {tpl.trail} · paso {tpl.freq} ticks (USD 1/tick)")
    dev_n, why_d = evaluable_nights(sessions, bad, DEV_FIRST, DEV_LAST)
    say(f"DESARROLLO {DEV_FIRST} a {DEV_LAST}: " + ", ".join(f"{a} {b}" for a, b in sorted(why_d.items())))
    rows_csv = []
    dev = {}
    say("")
    say("1) ELEGIR N (solo desarrollo, simulador CAMINO decide; PESIMISTA descriptivo)")
    say(f"   {'N':>3} {'oper.':>6} {'ganan':>6} {'neto CAMINO':>12} {'por oper.':>10} {'neto − sesgo':>13} | {'neto PESIMISTA':>15} | salidas CAMINO")
    for n in N_GRID:
        cam = run_nights(dev_n, n, "CAMINO", tpl)
        pes = run_nights(dev_n, n, "PESIMISTA", tpl)
        k, tot, tr = summary(cam)
        kp, totp, _ = summary(pes)
        dev[n] = (k, tot)
        wins = sum(1 for t in tr if t["net"] > 0)
        reasons = collections.Counter(t["r"]["reason"] for t in tr)
        say(f"   {n:3d} {k:6d} {wins / k if k else 0:6.0%} {tot:+12.2f} {tot / k if k else 0:+10.2f} {tot - BIAS_PER_TRADE * k:+13.2f} | {totp:+15.2f} | "
            + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())))
        for d, ts in cam.items():
            for t in ts:
                rows_csv.append([VERSION, "desarrollo", n, "CAMINO", d.isoformat(), "COMPRA" if t["d"] > 0 else "VENTA", t["entry_ny"],
                                 f"{t['entry'] * TICK:.1f}", t["r"]["ny"], f"{t['r']['exit'] * TICK:.1f}", t["r"]["reason"], t["r"]["ticks"],
                                 f"{t['net']:.2f}", f"{t['worst']:.2f}"])
    chosen, why = choose_n(dev)
    verdict = None
    if chosen is None:
        verdict = "MUESTRA INSUFICIENTE"
        say(f"   Ningún N con {MIN_DEV_TRADES} operaciones o más en el desarrollo: {verdict}. La confirmación no se calcula.")
    else:
        k, tot = dev[chosen]
        say(f"   N elegido: {chosen} (mayor neto CAMINO con >= {MIN_DEV_TRADES} operaciones; empate -> el más chico). "
            f"Neto − 6,50 × {k} = {tot - BIAS_PER_TRADE * k:+.2f}")
        if tot - BIAS_PER_TRADE * k <= 0:
            verdict = "NO SE CONFIRMA"
            say(f"2) DECISIÓN (ficha): {verdict} EN EL DESARROLLO: el mejor N no gana descontando el sesgo. La confirmación 2025-2026 NO se calcula (queda sin mirar).")
    if verdict is None:
        conf_n, why_c = evaluable_nights(sessions, bad, CONF_FIRST, CONF_LAST)
        say("")
        say(f"CONFIRMACIÓN {CONF_FIRST} a {CONF_LAST}, N = {chosen}: " + ", ".join(f"{a} {b}" for a, b in sorted(why_c.items())))
        days = [d for d, _, _ in conf_n]
        quarters = sorted({quarter_of(d) for d in days})
        for sim in SIMULATORS:
            by = run_nights(conf_n, chosen, sim, tpl)
            k, tot, tr = summary(by)
            seq = [None if not by[d] else (sum(t["net"] for t in by[d]), sum(t["worst"] for t in by[d])) for d in days]
            say("")
            say(f"{'3' if sim == 'CAMINO' else '4'}) N = {chosen}, simulador {sim}{' (decide)' if sim == 'CAMINO' else ' (descriptivo)'}: {k} operaciones")
            per_q, burned_q = {}, {}
            for q in quarters:
                qi = [i for i, d in enumerate(days) if quarter_of(d) == q]
                sub = [t for i in qi for t in by[days[i]]]
                net = sum(t["net"] for t in sub)
                acc = bt.run_account(acct, [seq[i] for i in qi])
                per_q[q], burned_q[q] = (len(qi), net), acc["result"] == "QUEMADA"
                say(f"   {q:8} noches {len(qi):3d} oper. {len(sub):4d} ganan {sum(1 for t in sub if t['net'] > 0):4d} neto {net:+9.2f}  50K {acc['result']}"
                    + ("" if len(qi) >= FULL_NIGHTS else "  (incompleto)"))
            wins = sum(1 for t in tr if t["net"] > 0)
            reasons = collections.Counter(t["r"]["reason"] for t in tr)
            say(f"   TOTAL: ganan {wins} ({wins / k if k else 0:.0%}), neto {tot:+.2f} USD ({tot / k if k else 0:+.2f} por operación) | con comisión "
                f"{COMMISSION_ALT:.2f}: {sum(t['net_alt'] for t in tr):+.2f} | " + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())))
            st = em.start_days(acct, seq)
            pc = collections.Counter(em.run_protected(acct, seq[i:])["result"] for i in range(len(seq)))
            say(f"   50K empezando en cada noche: pasa {st['PASA']} | quema {st['QUEMADA']} | sin terminar {st['SIN_TERMINAR']} · con la protección del bot: "
                f"pasa {pc['PASA']} | frenada {pc['FRENADA']} | quema {pc['QUEMADA']}")
            if sim == "CAMINO":
                verdict, ok = decide(k, tot, per_q, burned_q)
                say("")
                if verdict == "MUESTRA INSUFICIENTE":
                    say(f"5) DECISIÓN (ficha): MUESTRA INSUFICIENTE [operaciones {ok['trades']} (mínimo {MIN_CONF_TRADES}) | trimestres completos {ok['full']} (mínimo {MIN_CONF_QUARTERS})]")
                else:
                    say(f"5) DECISIÓN (ficha): {verdict}   [(a) {tot:+.2f} − {BIAS_PER_TRADE:.2f} × {ok['trades']} = {ok['adj']:+.2f} > 0: {'sí' if ok['a'] else 'no'} | "
                        f"(b) gana en {ok['wins']} de {ok['full']} trimestres completos (hacen falta {ok['need']}): {'sí' if ok['b'] else 'no'} | "
                        f"(c) la 50K desde la primera noche de cada trimestre completo se quema en {ok['burns']} (máximo {ok['max_burn']}): {'sí' if ok['c'] else 'no'}]")
            for d in days:
                for t in by[d]:
                    rows_csv.append([VERSION, "confirmacion", chosen, sim, d.isoformat(), "COMPRA" if t["d"] > 0 else "VENTA", t["entry_ny"],
                                     f"{t['entry'] * TICK:.1f}", t["r"]["ny"], f"{t['r']['exit'] * TICK:.1f}", t["r"]["reason"], t["r"]["ticks"],
                                     f"{t['net']:.2f}", f"{t['worst']:.2f}"])
    with open(os.path.join(out_dir, "brk1m_oro_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "tramo", "n", "simulador", "noche", "lado", "entrada_hora_ar", "entrada", "salida_hora_ar", "salida", "motivo",
                    "ticks", "usd_neto", "peor_usd"])
        w.writerows(rows_csv)
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails = []

    def check(cond, name):
        if not cond:
            fails.append(name)

    eo.use_gold_constants()
    tpl = template()
    check((tpl.stop, tpl.target, tpl.trigger, tpl.trail, tpl.freq) == (250, 350, 175, 174, 4),
          "Only25K x1 con USD 1/tick = la plantilla de NinjaTrader: stop 250, objetivo 350, trigger 175, trail 174, paso 4")

    def mb(s, o, h, l, c, v):
        b = nm.MBar()
        b.s, b.m, b.end_s, b.o, b.h, b.l, b.c, b.v = s, s // 60, s + 60, o, h, l, c, v
        t = datetime(2026, 3, 2, 20, 30) + timedelta(seconds=s)
        b.ny = t.strftime("%Y-%m-%d %H:%M:%S")
        return b
    prev = [mb(-600 + 60 * i, 1005, 1010, 1000, 1005, 100) for i in range(10)]
    check(signal(mb(0, 1009, 1015, 1008, 1014, 150), prev) == 1, "compra: cierra 1014 >= 1010 + 1, cuerpo 5 de 7, volumen 150 > 100")
    check(signal(mb(0, 1009, 1015, 1008, 1010, 150), prev) == 0, "no cierra afuera (1010 = máximo): sin señal")
    check(signal(mb(0, 1011, 1020, 1010, 1014, 150), prev) == 0, "cuerpo 3 de 10 (< 50 %): sin señal")
    check(signal(mb(0, 1009, 1015, 1008, 1014, 100), prev) == 0, "volumen igual al promedio: sin señal (tiene que ser mayor)")
    check(signal(mb(0, 1001, 1002, 994, 995, 150), prev) == -1, "venta simétrica: cierra 995 <= 1000 - 1, cuerpo 6 de 8, volumen 150")
    check(signal(mb(0, 1009, 1015, 1008, 1014, 150), prev[:0]) == 0, "sin velas anteriores: sin señal")
    check(signal(mb(0, 1010, 1014, 1008, 1013, 150), prev) == 1 and signal(mb(0, 1010, 1016, 1008, 1013, 150), prev) == 0,
          "cuerpo justo 50 % (3 de 6) vale; 3 de 8 no")

    # Una noche SINTÉTICA: 30 velas planas antes de las 20:30 (lookback), ruptura válida a las 20:40, después plano hasta el final.
    pre = [mb(-1800 + 60 * i, 1005, 1010, 1000, 1005, 100) for i in range(30)]
    flat = [mb(60 * i, 1005, 1010, 1000, 1005, 100) for i in range(10)]
    brk = [mb(600, 1009, 1015, 1008, 1014, 300)]
    rest = [mb(660 + 60 * i, 1014, 1016, 1012, 1014, 50) for i in range(139)]
    bars = pre + flat + brk + rest
    ts = night_trades(bars, 10, "CAMINO", tpl)
    check(len(ts) == 1 and ts[0]["entry"] == 1015 and ts[0]["entry_ny"].endswith("20:40:00"), "noche SINTÉTICA: una compra a 1015 (cierre 1014 + 1) a las 20:40")
    r = ts[0]["r"] if ts else {}
    check(r.get("reason") == "TIEMPO" and r.get("ny", "").endswith("22:54:00") and r.get("exit") == 1013,
          f"sin stop ni objetivo: sale por tiempo al cierre del minuto que termina a las 22:55 (1014 - 1) [{r.get('reason')} {r.get('ny')} {r.get('exit')}]")
    check(abs(ts[0]["net"] - (-2 * 1.0 - 1.0)) < 1e-9 if ts else False, "resultado: -2 ticks x USD 1 - 1 de comisión = -3")
    # La ruptura de las 20:40 con N = 5 usa velas de antes de las 20:30 si hace falta; con menos de N velas en la sesión, nada.
    ts5 = night_trades(pre[:3] + [mb(0, 1009, 1015, 1008, 1014, 300)] + rest, 5, "CAMINO", tpl)
    check(not ts5, "con menos de N velas desde la apertura: sin señal")
    # Una posición a la vez: una segunda ruptura mientras la primera está abierta no entra; después de un stop, la siguiente sí.
    up2 = [mb(660 + 60 * i, 1014, 1016, 1012, 1014, 50) for i in range(9)] + [mb(1200, 1015, 1030, 1014, 1029, 900)]
    crash = [mb(1260, 1029, 1030, 700, 701, 50)]
    after = [mb(1320 + 60 * i, 701, 705, 699, 701, 40) for i in range(10)] + [mb(1920, 701, 720, 700, 718, 900)] + \
        [mb(1980 + 60 * i, 718, 719, 717, 718, 40) for i in range(100)]
    ts2 = night_trades(pre + flat + brk + up2 + crash + after, 10, "PESIMISTA", tpl)
    check(len(ts2) == 2 and ts2[0]["r"]["reason"] == "STOP" and ts2[1]["entry_ny"].endswith("21:02:00"),
          f"una a la vez: la ruptura de las 20:50 no entra (posición abierta); tras el stop de las 20:51, entra la de las 21:02 [{[(t['entry_ny'][11:16], t['r']['reason']) for t in ts2]}]")
    # Objetivo con el camino probable.
    run = [mb(660 + 60 * i, 1014 + 10 * i, 1014 + 10 * i + 10, 1014 + 10 * i, 1014 + 10 * i + 10, 50) for i in range(60)]
    ts3 = night_trades(pre + flat + brk + run, 10, "CAMINO", tpl)
    check(ts3 and ts3[0]["r"]["reason"] == "OBJETIVO" and ts3[0]["r"]["exit"] == 1015 + 350, "subida larga: objetivo a entrada + 350")

    # Elegir N.
    check(choose_n({5: (120, 500.0), 10: (130, 800.0), 15: (90, 2000.0), 20: (130, 800.0)}) == (10, "elegido"),
          "elegir N: 15 queda afuera (< 100 operaciones); 10 y 20 empatan -> 10")
    check(choose_n({5: (99, 1.0), 10: (50, 1.0)}) == (None, "MUESTRA INSUFICIENTE"), "ningún N con 100 operaciones -> MUESTRA INSUFICIENTE")
    # Decidir.
    per = {f"Q{i}": (50, 100.0 if i < 6 else -10.0) for i in range(8)}
    v, ok = decide(200, 2000.0, per, {"Q0": True})
    check(v == "CONFIRMA" and ok["need"] == 6 and ok["max_burn"] == 1, "8 trimestres: gana 6 (hacen falta 6), 1 quema (máximo 1) -> CONFIRMA")
    v, ok = decide(200, 2000.0, per, {"Q0": True, "Q1": True})
    check(v == "NO SE CONFIRMA", "2 quemas en 8 -> NO SE CONFIRMA")
    v, ok = decide(200, 1300.0, per, {})
    check(v == "NO SE CONFIRMA" and not ok["a"], "1.300 - 6,50 x 200 = 0 -> no supera -> NO SE CONFIRMA")
    v, ok = decide(29, 2000.0, per, {})
    check(v == "MUESTRA INSUFICIENTE", "29 operaciones -> MUESTRA INSUFICIENTE")

    print(f"Autoprueba {VERSION} (escenarios SINTÉTICOS): " + ("OK" if not fails else "FALLAS: " + " | ".join(fails)))
    return 0 if not fails else 1


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidencia")
    lines = []

    def say(x):
        print(x)
        lines.append(x)
    say(f"{VERSION} — corrida {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local)")
    verdict = run_study(argv, say, out_dir)
    with open(os.path.join(out_dir, "brk1m_oro_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
