"""RIESGO DE E2S (E2S-R-v1) — tres lecturas DESCRIPTIVAS de E2S-v1 en los días de la prueba ciega con minutos (E2S-M-v1):
  1) Monte Carlo: 10.000 caminos de 250 días hábiles armados con los días reales (bloques de 10 días seguidos, que respetan las
     rachas, y días sueltos), en la 50K (250/350) y la 25K (125/175), sin y con la protección del bot 0.6.0, con la ventaja medida y
     con la ventaja menos el sesgo calibrado del simulador (6,50 USD por operación).
  2) Estrés de costos: deslizamiento de 1 (el de siempre), 2, 4 y 8 ticks en la entrada, los stops y la salida por tiempo, y
     comisión de USD 2,00 por MNQ. Cambia el costo, no la regla.
  3) Estabilidad: semestres y ventanas móviles de 6 meses.
No decide nada y no toca el bot: las operaciones son las de E2S-M-v1 (simulador CAMINO, mismo código).

Uso (python -I -X utf8):
  e2s_riesgo.py --autoprueba
  e2s_riesgo.py [--db <db de NinjaTrader>] [--salida <dir>] [--caminos 10000]   -> e2s_riesgo_resultados.txt
"""
import collections
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import confirmacion as conf  # noqa: E402
import e2s_minutos as em  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import pase_50k as pz  # noqa: E402

VERSION = "E2S-R-v1"
PATHS = 10000
HORIZON = 250
CHECKS = (30, 60, 120, 250)
SEED = 20261206
SLIPS = (1, 2, 4, 8)
ACCTS = (em.ACCT50, em.ACCT25)


# ---------------------------------------------------------------- datos
def compute(contracts, dailies, front, slip=1, commission=em.COMMISSION):
    """[(fecha, contrato, señal o None, {(cuenta, 'CAMINO'): operación o None})] de los días de prueba evaluables, con el
    deslizamiento pedido (se restituye el de siempre al terminar)."""
    old = (cand.SLIP, bt.SLIP)
    cand.SLIP = bt.SLIP = slip
    try:
        out = []
        for td in mm.all_days(contracts, front, last=em.TEST_LAST):
            got, _ = mm.evaluable(contracts, dailies, front, td)
            if got is None:
                continue
            c, s, sp = got
            sig, _, tr = em.day_trades(s, sp, accts=ACCTS, commission=commission, sims=("CAMINO",))
            out.append((td, c, sig, tr))
        return out
    finally:
        cand.SLIP, bt.SLIP = old


def day_seq(rows, acct_name, shift=0.0):
    """Secuencia de días para la cuenta: None o (neto, peor), con `shift` sumado a las dos (por operación)."""
    out = []
    for _, _, _, tr in rows:
        t = tr.get((acct_name, "CAMINO"))
        out.append(None if t is None else (t["net"] + shift, t["worst"] + shift))
    return out


def trades_of(rows, acct_name):
    return [(td, c, tr[(acct_name, "CAMINO")]) for td, c, _, tr in rows if tr.get((acct_name, "CAMINO")) is not None]


# ---------------------------------------------------------------- 1) Monte Carlo
def monte_carlo(seq, acct, protected, method, paths=PATHS, horizon=HORIZON, seed=SEED, key=""):
    run = em.run_protected if protected else bt.run_account
    outs = []
    n = len(seq)
    for p in range(paths):
        rng = random.Random(f"{VERSION}|{seed}|{key}|{method}|{p}")
        idx = pz.draw_path(rng, n, horizon, method)
        outs.append(run(acct, [seq[i] for i in idx]))
    return outs


def mc_row(outs, checks=CHECKS):
    n = len(outs)
    row = {f"pasa_{h}": sum(1 for o in outs if o["result"] == "PASA" and o["day"] <= h) / n for h in checks}
    h = max(checks)
    row["quema"] = sum(1 for o in outs if o["result"] == "QUEMADA" and o["day"] <= h) / n
    row["frenada"] = sum(1 for o in outs if o["result"] == "FRENADA" and o["day"] <= h) / n
    days = sorted(o["day"] for o in outs if o["result"] == "PASA")
    row["mediana"] = days[len(days) // 2] if days else None
    return row


# ---------------------------------------------------------------- 3) estabilidad
def half_of(td):
    return f"{td.year}-{'S1' if td.month <= 6 else 'S2'}"


def stats(trades):
    v = [t[2]["net"] for t in trades]
    if not v:
        return dict(n=0, wins=0, total=0.0, exp=0.0, pf=None)
    w = sum(x for x in v if x > 0)
    l = -sum(x for x in v if x <= 0)
    return dict(n=len(v), wins=sum(1 for x in v if x > 0), total=sum(v), exp=sum(v) / len(v), pf=(w / l if l else None))


def rolling(trades, months=6):
    """Ventanas de `months` meses que empiezan cada mes: [(desde 'AAAA-MM', stats)] con al menos una operación."""
    if not trades:
        return []
    first = min(t[0] for t in trades)
    last = max(t[0] for t in trades)
    out = []
    y, m = first.year, first.month
    while (y, m) <= (last.year, last.month):
        ey, em_ = y + (m - 1 + months) // 12, (m - 1 + months) % 12 + 1
        sub = [t for t in trades if (y, m) <= (t[0].year, t[0].month) < (ey, em_)]
        if (ey, em_) > (last.year, last.month + 1) and (last.year, last.month) < (ey, em_):
            pass
        if sub and (ey, em_) <= (last.year + (last.month // 12), last.month % 12 + 1):
            out.append((f"{y}-{m:02d}", stats(sub)))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


# ---------------------------------------------------------------- informe
def pc(x):
    return pz.es_pc(x)


def run(argv, say):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    paths = int(argv[argv.index("--caminos") + 1]) if "--caminos" in argv else PATHS
    contracts, dailies, errors, front = nm.load_all(db)
    base = compute(contracts, dailies, front)
    n_tr = len(trades_of(base, "50K"))
    say(f"Días de prueba evaluables: {len(base)} ({base[0][0]} a {base[-1][0]}) | operaciones 50K {n_tr} | simulador CAMINO (el que decidió E2S-M-v1)")
    parts = argv[argv.index("--secciones") + 1] if "--secciones" in argv else "123"
    if "1" in parts:
        section_mc(say, base, paths)
    if "2" in parts:
        section_costs(say, base, contracts, dailies, front)
    if "3" in parts:
        section_stability(say, base)
    return 0


def section_mc(say, base, paths):
    say("")
    say(f"1) MONTE CARLO: {paths:,} caminos de {HORIZON} días hábiles armados con los {len(base)} días reales (con y sin operación). Bloques = "
        f"{pz.BLOCK} días seguidos (respeta rachas y épocas); sueltos = cada día al azar. Probabilidad de pasar ANTES de cada plazo; quemas y "
        f"frenadas dentro de los {HORIZON} días.")
    say(f"   {'cuenta':5} {'ventaja':22} {'protección':10} {'sorteo':7} | pasa 30 / 60 / 120 / 250 d     | se quema | frenada | mediana hasta pasar")
    for acct in ACCTS:
        for label, shift in (("medida", 0.0), (f"menos {em.BIAS_PER_TRADE:.2f} por oper.", -em.BIAS_PER_TRADE)):
            seq = day_seq(base, acct["name"], shift)
            for prot in (False, True):
                for method in (("B",) if shift else ("B", "A")):
                    row = mc_row(monte_carlo(seq, acct, prot, method, paths, key=f"{acct['name']}|{shift}|{prot}"))
                    say(f"   {acct['name']:5} {label:22} {'sí' if prot else 'no':10} {'bloques' if method == 'B' else 'sueltos':7} | "
                        + " / ".join(f"{pc(row[f'pasa_{h}']):>5}" for h in CHECKS)
                        + f" | {pc(row['quema']):>8} | {pc(row['frenada']) if prot else '-':>7} | {row['mediana'] if row['mediana'] else '-'} días")


def section_costs(say, base, contracts, dailies, front):
    say("")
    say("2) ESTRÉS DE COSTOS (la misma regla; cambia el deslizamiento en la entrada, los stops y la salida por tiempo, o la comisión). 50K y 25K, "
        "simulador CAMINO.")
    say(f"   {'costo':30} | {'50K: oper.':>10} {'ganan':>6} {'total':>10} {'por oper.':>9} | inicios: pasa/quema (con protección: pasa/frenada) | "
        f"{'25K total':>10} {'por oper.':>9}")
    cases = [(f"deslizamiento {k} tick{'s' if k > 1 else ''}" + (" (el de siempre)" if k == 1 else ""), k, em.COMMISSION) for k in SLIPS]
    cases.append(("deslizamiento 1, comisión USD 2,00", 1, 2.00))
    for label, slip, comm in cases:
        rows = base if (slip, comm) == (1, em.COMMISSION) else compute(contracts, dailies, front, slip, comm)
        t50, t25 = stats(trades_of(rows, "50K")), stats(trades_of(rows, "25K"))
        seq = day_seq(rows, "50K")
        st = em.start_days(em.ACCT50, seq)
        pr = collections.Counter(em.run_protected(em.ACCT50, seq[i:])["result"] for i in range(len(seq)))
        say(f"   {label:30} | {t50['n']:10d} {t50['wins'] / t50['n']:6.0%} {t50['total']:+10.2f} {t50['exp']:+9.2f} | {st['PASA']}/{st['QUEMADA']} "
            f"({pr['PASA']}/{pr['FRENADA']}) de {len(seq)} | {t25['total']:+10.2f} {t25['exp']:+9.2f}")


def section_stability(say, base):
    trades = trades_of(base, "50K")
    say("")
    say("3) ESTABILIDAD (50K, 250/350): por semestre y en ventanas de 6 meses que empiezan cada mes.")
    say(f"   {'semestre':9} {'oper.':>5} {'ganan':>6} {'total':>10} {'por oper.':>9} {'ganado/perdido':>14}")
    for h in sorted({half_of(t[0]) for t in trades}):
        s = stats([t for t in trades if half_of(t[0]) == h])
        pf = "-" if s["pf"] is None else f"{s['pf']:.2f}"
        say(f"   {h:9} {s['n']:5d} {s['wins'] / s['n']:6.0%} {s['total']:+10.2f} {s['exp']:+9.2f} {pf:>14}")
    win = [w for w in rolling(trades) if w[1]["n"] >= 20]
    if win:
        neg = [w for w in win if w[1]["total"] < 0]
        worst = min(win, key=lambda w: w[1]["total"])
        best = max(win, key=lambda w: w[1]["total"])
        say(f"   Ventanas de 6 meses con >= 20 operaciones: {len(win)} | en pérdida: {len(neg)}" + (f" ({', '.join(w[0] for w in neg)})" if neg else "")
            + f" | peor: desde {worst[0]}, {worst[1]['total']:+.2f} en {worst[1]['n']} oper. | mejor: desde {best[0]}, {best[1]['total']:+.2f} en {best[1]['n']} oper.")
        say("   Por oper., ventana por ventana: " + " ".join(f"{w[0][2:]}:{w[1]['exp']:+.0f}" for w in win))


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    t = lambda net: {("50K", "CAMINO"): dict(net=net, worst=min(net, -10.0))}
    rows = [(date(2024, 1, 2), "C", None, t(100.0)), (date(2024, 1, 3), "C", None, {}), (date(2024, 7, 1), "C", None, t(-50.0))]
    check(day_seq(rows, "50K") == [(100.0, -10.0), None, (-50.0, -50.0)], "secuencia de días: operación (neto, peor) o None")
    check(day_seq(rows, "50K", -6.5) == [(93.5, -16.5), None, (-56.5, -56.5)], "ventaja descontada: se resta a neto y peor de cada operación")
    st = stats(trades_of(rows, "50K"))
    check((st["n"], st["wins"], st["total"], st["exp"], st["pf"]) == (2, 1, 50.0, 25.0, 2.0), "estadísticas: 2 operaciones, 1 gana, +50, +25 por operación, 100/50")
    check(half_of(date(2024, 6, 30)) == "2024-S1" and half_of(date(2024, 7, 1)) == "2024-S2", "semestres")
    tr = [(date(2024, m, 10), "C", dict(net=10.0 * m)) for m in range(1, 13)]
    w = rolling(tr)
    check(w[0][0] == "2024-01" and w[0][1]["n"] == 6 and w[0][1]["total"] == 210.0 and all(x[1]["n"] == 6 for x in w) and w[-1][0] == "2024-07",
          "ventanas de 6 meses: enero a junio = 6 operaciones, +210; la última completa empieza en julio")
    old = (cand.SLIP, bt.SLIP)
    try:
        compute({}, {}, {}, slip=8)
    except Exception:
        pass
    check((cand.SLIP, bt.SLIP) == old, "el deslizamiento de siempre se restituye después del estrés")
    seq = [(400.0, -50.0)] * 20
    outs = monte_carlo(seq, em.ACCT50, False, "B", paths=50, horizon=30, key="t")
    row = mc_row(outs, checks=(30,))
    check(row["pasa_30"] == 1.0 and row["quema"] == 0.0 and row["mediana"] == 8, "Monte Carlo sintético: +400 por día pasa la 50K el día 8 (3.000 con consistencia 40 %)")
    outs2 = monte_carlo([(-300.0, -300.0)] * 20, em.ACCT50, True, "A", paths=20, horizon=30, key="t")
    r2 = mc_row(outs2, checks=(30,))
    check(r2["quema"] == 0.0 and r2["frenada"] == 1.0, "Monte Carlo con protección: pérdidas seguidas -> frenada, nunca quemada")
    r3 = mc_row(monte_carlo([(-300.0, -300.0)] * 20, em.ACCT50, False, "A", paths=20, horizon=30, key="t"), checks=(30,))
    check(r3["quema"] == 1.0, "CONTROL NEGATIVO: sin protección las mismas pérdidas queman")
    print(f"AUTOPRUEBA e2s_riesgo ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv or "--self-test" in argv:
        return 1 if self_test() else 0
    conf._low_priority()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    say(f"RIESGO DE E2S {VERSION} — Monte Carlo, estrés de costos y estabilidad (descriptivo; no decide ni toca el bot)   e2s_riesgo.py "
        f"{datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    rc = run(argv, say)
    with open(os.path.join(out_dir, "e2s_riesgo_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
