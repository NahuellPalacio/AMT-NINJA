"""P200-v0 — plan 200/450 de E2S-v1 en la 50K de evaluación, con 250/350 como vara (lectura DESCRIPTIVA, no decide nada).
Ficha: evidencia/p200_ficha.md, congelada el 2026-12-16 10:38:55 -0300 antes de escribir este código
(sha256 1eded6fd93781b6a0efc77e13e72d58567eaffb8e7938e4370516acedfe8bca2, en evidencia/p200_ficha.sha256.txt).
NO envía órdenes, NO toca el bot ni NinjaTrader: lee las barras de minuto de la base de NinjaTrader (solo lectura).

Es el MISMO código de PRO25-v0, E2S-M-v1 y E2S-ASIA-v1: e2s_minutos.day_trades (día, NY) y e2s_asia.night_trades (noche,
21:00-03:00 hora argentina), backtest_lucid.templates_for / choose_template / simulate_atm / usd_result y e2s_asia.run_days.
Cambian solo los montos (200/450) y las cantidades (1/2/4/8, la regla de PASE-v1). La cuenta es la 50K de backtest_lucid.

Uso (python -I -X utf8):
  p200.py --autoprueba                 escenarios SINTÉTICOS
  p200.py [--db <db>] [--salida <dir>] la lectura -> p200_resultados.txt y p200_operaciones.csv
"""
import collections
import csv
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import e2s_asia as ea  # noqa: E402
import e2s_minutos as em  # noqa: E402
import fase_b  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "P200-v0"
FICHA_SHA256 = "1eded6fd93781b6a0efc77e13e72d58567eaffb8e7938e4370516acedfe8bca2"
DAY = timedelta(days=1)
LAST = ea.LAST_NIGHT                 # 2026-12-10, como E2S-ASIA-v1 y PRO25-v0
INF = float("inf")
WITHIN = (5, 10, 20, 40, 60)
BURN_WITHIN = 20
TICK = 0.25

# La 50K de evaluación con 200/450: los mismos números que BotPlans (P200_450) y bot_contraste.P200.
A200 = dict(bt.ACCOUNTS[0], name="50K-200/450", risk=200.0, reward=450.0, qtys=(1, 2, 4, 8), prefix="P200")
A250 = bt.ACCOUNTS[0]                # 250/350, Only50K x2/x5/x10 (la vara)
PLANS = (A200, A250)


def label(acct):
    return f"{acct['risk']:.0f}/{acct['reward']:.0f}"


def med(xs):
    return sorted(xs)[len(xs) // 2] if xs else "-"


def pct(q, p):
    if not q:
        return "-"
    s = sorted(q)
    return s[min(len(s) - 1, int(len(s) * p))]


def start_table(acct, days, margin):
    """La cuenta nueva empezando en cada fecha: Counter de resultados, días hasta pasar y hasta quemar."""
    c, passed, burned = collections.Counter(), [], []
    for i in range(len(days)):
        r = ea.run_days(acct, days[i:], margin)
        c[r["result"]] += 1
        if r["result"] == "PASA":
            passed.append(r["day"])
        elif r["result"] == "QUEMADA":
            burned.append(r["day"])
    return c, passed, burned


def consistency_blocks(acct, days):
    """Lectura 3: fechas de inicio en las que la cuenta llega a +3.000 un día en que no pasa por la consistencia. Sin la regla
    el camino del saldo es el mismo hasta ese día, así que alcanza con comparar contra la misma cuenta con consistencia infinita.
    Devuelve (cantidad, días de demora de las que igual pasan después)."""
    free = dict(acct, consistency=INF)
    n, delays = 0, []
    for i in range(len(days)):
        f = ea.run_days(free, days[i:])
        if f["result"] != "PASA":
            continue
        r = ea.run_days(acct, days[i:])
        if r["result"] == "PASA" and r["day"] == f["day"]:
            continue
        n += 1
        if r["result"] == "PASA":
            delays.append(r["day"] - f["day"])
    return n, delays


def trade_block(say, title, trades, years):
    """trades: [(fecha, operación)]."""
    n = len(trades)
    tot = sum(t["net"] for _, t in trades)
    wins = sum(1 for _, t in trades if t["net"] > 0)
    rs = collections.Counter(t["r"]["reason"] for _, t in trades)
    say(f"   {title}: {n} oper. | ganan {wins} ({wins / n if n else 0:.0%}) | {tot / n if n else 0:+.2f} USD/oper. | total {tot:+.2f} | "
        + " · ".join(f"{a} {b}" for a, b in sorted(rs.items())))
    if n:
        best = max(t["net"] for _, t in trades)
        tq = collections.Counter(t["tpl"].name for _, t in trades)
        say(f"      llegan al objetivo: {rs.get('OBJETIVO', 0)} | mejor operación {best:+.2f} | plantillas: "
            + ", ".join(f"{a} {b}" for a, b in sorted(tq.items())))
        say("      por año: " + " | ".join(f"{y}: {len([1 for d, _ in trades if d.year == y])} oper. {sum(t['net'] for d, t in trades if d.year == y):+.2f}"
                                          for y in years))


def account_rows(say, acct, title, days, margin):
    c, passed, burned = start_table(acct, days, margin)
    n = len(days)
    within = " · ".join(f"{k} d {sum(1 for x in passed if x <= k) / n:.1%}" for k in WITHIN)
    say(f"   {title:34} pasa {c['PASA'] / n:5.1%} | quema {c['QUEMADA'] / n:5.1%} | frenada {c['FRENADA'] / n:5.1%} | sin terminar {c['SIN_TERMINAR'] / n:5.1%} | "
        f"días hasta pasar mediana {med(passed)} (p25 {pct(passed, 0.25)}, p75 {pct(passed, 0.75)})")
    say(f"   {'':34} pasa dentro de: {within} | se quema dentro de {BURN_WITHIN} d: {sum(1 for x in burned if x <= BURN_WITHIN) / n:.1%}"
        + (f" | días hasta quemar mediana {med(burned)}" if burned else ""))


def run(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · DESCRIPTIVO (el plan lo eligió el usuario; esto no decide)")
    say("Cuenta: 50K de evaluación — inicio 50.000, objetivo 3.000, MLL 2.000 por cierre (bloqueo 50.100 al superar 52.100), DLL 1.200, "
        "consistencia 40 %. Comisión 1,00 por MNQ, deslizamiento 1 tick. 200/450 con x1/x2/x4/x8; 250/350 con x2/x5/x10.")

    # --- noches (horarios de Asia)
    ea.use_asia_constants()
    data, errors = ea.load_mnq(db)
    nights, _ = ea.evaluable_nights(data, last=LAST)
    night = {}
    for d, c, win, ref, _un in nights:
        u = fase_b.unit_ticks(ref)
        hi, lo = max(b.h for b in ref), min(b.l for b in ref)
        sig, _, tr = ea.night_trades(win, hi, lo, u, PLANS, sims=("CAMINO",))
        if sig is not None:
            night[d] = (sig, tr, c)
    eval_nights = {d for d, *_ in nights}

    # --- días de NY (horarios de NY)
    ea.use_ny_constants()
    contracts, dailies, _, front = nm.load_all(db)
    ny_days, ny = [], {}
    for td in mm.all_days(contracts, front, last=LAST.isoformat()):
        got, _ = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            continue
        c, s, sp = got
        sig, _, tr = em.day_trades(s, sp, accts=PLANS, sims=("CAMINO", "PESIMISTA"))
        ny_days.append(td)
        if sig is not None:
            ny[td] = (sig, tr, c)
    say(f"Datos: {len(ny_days)} días de NY evaluables ({ny_days[0]} a {ny_days[-1]}) · {len(nights)} noches evaluables "
        f"({nights[0][0]} a {nights[-1][0]}) · archivos de minutos ilegibles: {len(errors)}")
    years = sorted({d.year for d in ny_days})

    def ny_trades(acct, sim):
        k = (acct["name"], sim)
        return [(td, ny[td][1][k]) for td in ny_days if td in ny and ny[td][1].get(k) is not None]

    def night_trades(acct):
        k = (acct["name"], "CAMINO")
        return [(d, night[d][1][k]) for d, *_ in nights if d in night and night[d][1].get(k) is not None]

    # --- 1) operaciones
    say("")
    say("1) OPERACIONES")
    for sim in ("CAMINO", "PESIMISTA"):
        for acct in PLANS:
            trade_block(say, f"NY {label(acct):7} {sim:9}", ny_trades(acct, sim), years)
    k2, k3 = (A200["name"], "CAMINO"), (A250["name"], "CAMINO")
    both = [td for td in ny if ny[td][1].get(k2) is not None and ny[td][1].get(k3) is not None]
    only2 = [td for td in ny if ny[td][1].get(k2) is not None and ny[td][1].get(k3) is None]
    only3 = [td for td in ny if ny[td][1].get(k2) is None and ny[td][1].get(k3) is not None]
    same_stop = sum(1 for td in both if ny[td][1][k2]["tpl"].stop == ny[td][1][k3]["tpl"].stop)
    say(f"   Señales de NY (CAMINO): las toman los dos {len(both)} (con el stop a la misma distancia {same_stop}) | solo 200/450 {len(only2)} | "
        f"solo 250/350 {len(only3)}")
    if only2:
        trade_block(say, "NY solo 200/450 CAMINO  ", [(td, ny[td][1][k2]) for td in sorted(only2)], years)
    nyears = sorted({d.year for d, *_ in nights})
    for acct in PLANS:
        trade_block(say, f"Noche {label(acct):7} CAMINO", night_trades(acct), nyears)

    # --- 2) la cuenta nueva empezando en cada fecha
    dates = [td for td in ny_days if (td - DAY) in eval_nights]
    say("")
    say(f"2) 50K NUEVA EMPEZANDO EN CADA FECHA: {len(dates)} fechas con día y noche evaluables ({dates[0]} a {dates[-1]}). "
        "Orden en el día de la cuenta: la noche anterior y después NY. Porcentajes sobre todas las fechas de inicio.")
    solo = {}
    for acct in PLANS:
        kc = (acct["name"], "CAMINO")
        kp = (acct["name"], "PESIMISTA")
        nmap = {d: night[d][1][kc] for d in night if night[d][1].get(kc) is not None}

        def leg(t):
            return None if t is None else (t["net"], t["worst"])
        ny_c = [leg(ny[td][1].get(kc)) if td in ny else None for td in dates]
        ny_p = [leg(ny[td][1].get(kp)) if td in ny else None for td in dates]
        nt_c = [leg(nmap.get(td - DAY)) for td in dates]
        solo_ny = [[x] if x else [] for x in ny_c]
        solo_ny_p = [[x] if x else [] for x in ny_p]
        ambos = [[x for x in (a, b) if x] for a, b in zip(nt_c, ny_c)]
        solo[acct["name"]] = solo_ny
        say(f" Plan {label(acct)} (protección: no abre con margen < {acct['risk'] * em.PROTECT:.0f}):")
        for title, days, margin in (("solo NY · CAMINO", solo_ny, None), ("solo NY · CAMINO · protección", solo_ny, em.PROTECT),
                                    ("NY + noche · CAMINO", ambos, None), ("NY + noche · CAMINO · protección", ambos, em.PROTECT),
                                    ("solo NY · PESIMISTA", solo_ny_p, None)):
            account_rows(say, acct, title, days, margin)

    # --- 3) consistencia
    say("")
    say("3) CONSISTENCIA (solo NY · CAMINO): fechas de inicio en las que la cuenta llega a +3.000 un día en que no pasa porque el mejor "
        "día supera el 40 % de la ganancia")
    for acct in PLANS:
        n, delays = consistency_blocks(acct, solo[acct["name"]])
        say(f"   {label(acct):7}: {n} de {len(dates)} ({n / len(dates):.1%}) | de esas, pasan más tarde {len(delays)} "
            f"(demora mediana {med(delays)} días)")

    # --- operaciones 200/450 a CSV (evidencia)
    rows = []
    for where, sim, lst in (("NY", "CAMINO", ny_trades(A200, "CAMINO")), ("NY", "PESIMISTA", ny_trades(A200, "PESIMISTA")),
                            ("NOCHE", "CAMINO", night_trades(A200))):
        for d, t in lst:
            src = (ny if where == "NY" else night)[d]
            sig, r = src[0], t["r"]
            rows.append([VERSION, where, sim, d.isoformat(), src[2], sig["side"], sig["entry_ny"], f"{sig['entry'] * TICK:.2f}", sig["risk"],
                         t["tpl"].name, t["tpl"].qty, r.get("ny", ""), f"{r['exit'] * TICK:.2f}", r["reason"], r["ticks"], f"{t['net']:.2f}",
                         f"{t['worst']:.2f}"])
    with open(os.path.join(out_dir, "p200_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "sesion", "simulador", "fecha", "contrato", "lado", "entrada_hora", "entrada", "riesgo_ticks", "plantilla",
                    "cantidad", "salida_hora", "salida", "motivo", "ticks_por_contrato", "usd_neto", "peor_usd"])
        w.writerows(rows)
    return 0


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    ok = fails = 0

    def check(cond, text):
        nonlocal ok, fails
        if cond:
            ok += 1
        else:
            fails += 1
            print("FALLA: " + text)

    tp = {t.qty: t for t in bt.templates_for(A200)}
    check(sorted(tp) == [1, 2, 4, 8], "200/450: x1/x2/x4/x8")
    check((tp[1].stop, tp[1].target, tp[1].trigger, tp[1].trail) == (400, 900, 450, 449), "x1: 400/900 ticks, se mueve a 450, sigue a 449")
    check((tp[2].stop, tp[2].target, tp[2].trigger, tp[2].trail) == (200, 450, 225, 224), "x2: 200/450/225/224")
    check((tp[4].stop, tp[4].target, tp[4].trigger, tp[4].trail) == (100, 225, 112, 111), "x4: 100/225/112/111")
    check((tp[8].stop, tp[8].target, tp[8].trigger, tp[8].trail) == (50, 112, 56, 55), "x8: 50/112/56/55")
    check(all(t.qty * t.stop * bt.USD_PER_TICK <= 200 + 1e-9 and t.qty * t.target * bt.USD_PER_TICK <= 450 + 1e-9 and t.qty <= 40
              for t in tp.values()), "ninguna plantilla pasa 200 de riesgo, 450 de objetivo ni 40 micros")
    t2, t3 = bt.templates_for(A200), bt.templates_for(A250)
    pick = {st: bt.choose_template(t2, st) for st in (1, 50, 51, 100, 101, 200, 201, 250, 251, 400, 401)}
    check([None if pick[st] is None else pick[st].qty for st in sorted(pick)] == [8, 8, 4, 4, 2, 2, 1, 1, 1, 1, None],
          "elección: 1-50 x8, 51-100 x4, 101-200 x2, 201-400 x1, 401 ninguna")
    check(all(bt.choose_template(t2, st) is not None for st in range(1, 251) if bt.choose_template(t3, st) is not None),
          "toda señal que toma 250/350 también la toma 200/450")
    check(all(bt.choose_template(t2, st).stop == bt.choose_template(t3, st).stop for st in range(1, 101)),
          "con estructura de hasta 100 ticks el stop queda a la misma distancia que con 250/350")
    check(bt.choose_template(t3, 251) is None and bt.choose_template(t2, 251).qty == 1, "CONTROL: 251 ticks: 250/350 no entra, 200/450 sí (x1)")
    check(all(A200[k] == A250[k] for k in ("start", "mll", "trail_lock", "target", "dll", "consistency", "max_micros")), "misma cuenta 50K")
    # cuenta: un stop de x8 = -(50 + 1) x 0,50 x 8 - 8 = -212
    r = ea.run_days(A200, [[(-212.0, -212.0)]] * 9 + [[(0.0, 0.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 48092) < 1e-9, "9 stops de -212: saldo 48.092, no quema")
    r = ea.run_days(A200, [[(-212.0, -212.0)]] * 10)
    check(r["result"] == "QUEMADA" and r["day"] == 10, "el 10º stop toca el MLL de 48.000")
    r = ea.run_days(A200, [[(-212.0, -212.0)]] * 10, em.PROTECT)
    check(r["result"] == "FRENADA" and r["day"] == 10, "con protección: margen 92 < 240, no abre la 10ª")
    r = ea.run_days(A200, [[(-212.0, -212.0)]] * 8 + [[(0.0, -100.0)]], em.PROTECT)
    check(r["result"] == "SIN_TERMINAR", "CONTROL: con margen 304 (8 stops) sí abre")
    r = ea.run_days(A200, [[(-300.0, -1300.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 48800) < 1e-9, "un día que toca la DLL queda en -1.200 y no quema")
    days = [[(2000.0, -50.0)], [(1100.0, -50.0)]]
    check(ea.run_days(A200, days)["result"] != "PASA", "+2.000 y +1.100: llega a 3.100 pero no pasa (consistencia 40 %)")
    check(consistency_blocks(A200, days) == (1, []), "lectura 3 cuenta ese caso (y no pasa después)")
    days2 = [[(1500.0, -50.0)], [(1600.0, -50.0)], [(1000.0, -50.0)], [(1000.0, -50.0)]]
    r = ea.run_days(A200, days2)
    check(r["result"] == "PASA" and r["day"] == 3 and consistency_blocks(A200, days2) == (2, [1]),
          "+1.500 +1.600 +1.000 +1.000: desde el día 1 llega a 3.100 el día 2 (1.600 > 40 %) y pasa el 3 (demora 1); desde el día 2 "
          "llega a 3.600 el día 4 de la cuenta pero 1.600 > 1.440 y no pasa; desde el 3 no llega")
    check(consistency_blocks(A200, [[(1000.0, -50.0)]] * 4) == (0, []), "CONTROL: 4 días de +1.000 pasan el día 3 sin demora (1.000 <= 1.200)")
    # trail: x4 a 200/450, sube a +130 ticks y vuelve
    pts = []
    for i, px in enumerate([1, 60, 112, 130, 125, 10, 5]):
        b = nm.MBar()
        b.o = b.h = b.l = b.c = 10000 + px
        b.s, b.end_s, b.ny, b.m, b.v = 60 * i, 60 * i + 1, f"10:{i:02d}", i, 0
        pts.append(b)
    res = bt.simulate_atm(pts, 1, None, tp[4], entry_tk=10000)
    check(res["reason"] == "STOP_MOVIDO" and res["ticks"] == 16,
          f"x4: llega a +130 ticks (stop a +17) y vuelve -> STOP_MOVIDO +16 (stop menos 1 tick de deslizamiento) ({res['reason']} {res['ticks']})")
    print(f"autoprueba {VERSION}: {ok} ok, {fails} fallas")
    return 0 if fails == 0 else 1


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidencia")
    lines = []

    def say(x=""):
        print(x, flush=True)
        lines.append(x)
    say(f"{VERSION} — corrida {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local)")
    rc = run(argv, say, out_dir)
    with open(os.path.join(out_dir, "p200_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
