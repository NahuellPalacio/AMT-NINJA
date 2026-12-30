"""PRO25-v0 — plan 125/1000 de E2S-v1 en una LucidPro 25K de evaluación (lectura DESCRIPTIVA, no decide nada).
Ficha: evidencia/pro25k_ficha.md, congelada el 2026-12-15 10:42:06 -0300 antes de escribir este código
(sha256 613bd3451e8719988c325b5d2b6b6460190fb4e7e2f89e37f9c75d211652156e, en evidencia/pro25k_ficha.sha256.txt).
NO envía órdenes, NO toca el bot ni NinjaTrader: lee las barras de minuto de la base de NinjaTrader (solo lectura).

Es el MISMO código de E2S-M-v1 y E2S-ASIA-v1: e2s_minutos.day_trades (día, NY) y e2s_asia.night_trades (noche, 21:00-03:00
hora argentina), backtest_lucid.templates_for / choose_template / simulate_atm / usd_result y e2s_asia.run_days (varias
operaciones por día de la cuenta, con o sin la protección del bot). Cambian solo los montos (125/1000) y las reglas de la cuenta
(LucidPro 25K: objetivo 1.250, MLL 1.000 por cierre con bloqueo en 25.100, SIN DLL y SIN consistencia en la evaluación).

Uso (python -I -X utf8):
  pro25k.py --autoprueba                 escenarios SINTÉTICOS
  pro25k.py [--db <db>] [--salida <dir>] la lectura -> pro25k_resultados.txt y pro25k_operaciones.csv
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

VERSION = "PRO25-v0"
FICHA_SHA256 = "613bd3451e8719988c325b5d2b6b6460190fb4e7e2f89e37f9c75d211652156e"
DAY = timedelta(days=1)
LAST = ea.LAST_NIGHT                 # 2026-12-10, como E2S-ASIA-v1
INF = float("inf")
WITHIN = (1, 2, 5, 10, 20)
BURN_WITHIN = 20
TICK = 0.25


def pro_account(reward, name):
    """LucidPro 25K de evaluación: la 25K de backtest_lucid sin DLL y sin consistencia, con el objetivo por operación pedido."""
    a = dict(bt.ACCOUNTS[1])
    a.update(name=name, dll=0.0, consistency=INF, reward=float(reward), prefix="Pro25K")
    return a


P1000 = pro_account(1000, "PRO-125/1000")
P175 = pro_account(175, "PRO-125/175")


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
        big = sum(1 for _, t in trades if t["net"] >= 500)
        tq = collections.Counter(t["tpl"].name for _, t in trades)
        say(f"      llegan al objetivo: {rs.get('OBJETIVO', 0)} | ganan 500 o más: {big} | mejor operación {best:+.2f} | plantillas: "
            + ", ".join(f"{a} {b}" for a, b in sorted(tq.items())))
        say("      por año: " + " | ".join(f"{y}: {len([1 for d, _ in trades if d.year == y])} oper. {sum(t['net'] for d, t in trades if d.year == y):+.2f}"
                                          for y in years))


def account_rows(say, acct, label, days, margin):
    c, passed, burned = start_table(acct, days, margin)
    n = len(days)
    within = " · ".join(f"{k} d {sum(1 for x in passed if x <= k) / n:.1%}" for k in WITHIN)
    prot = c["FRENADA"]
    say(f"   {label:34} pasa {c['PASA'] / n:5.1%} | quema {c['QUEMADA'] / n:5.1%} | frenada {prot / n:5.1%} | sin terminar {c['SIN_TERMINAR'] / n:5.1%} | "
        f"días hasta pasar mediana {med(passed)} (p25 {pct(passed, 0.25)}, p75 {pct(passed, 0.75)})")
    say(f"   {'':34} pasa dentro de: {within} | se quema dentro de {BURN_WITHIN} d: {sum(1 for x in burned if x <= BURN_WITHIN) / n:.1%}"
        + (f" | días hasta quemar mediana {med(burned)}" if burned else ""))


def run(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · DESCRIPTIVO (el plan lo eligió el usuario; esto no decide)")
    say("Cuenta: LucidPro 25K de evaluación — inicio 25.000, objetivo 1.250, MLL 1.000 por cierre (bloqueo 25.100 al superar 26.100), "
        "sin DLL, sin consistencia. Comisión 1,00 por MNQ, deslizamiento 1 tick.")

    # --- noches (horarios de Asia)
    ea.use_asia_constants()
    data, errors = ea.load_mnq(db)
    nights, _ = ea.evaluable_nights(data, last=LAST)
    night = {}
    for d, c, win, ref, _un in nights:
        u = fase_b.unit_ticks(ref)
        hi, lo = max(b.h for b in ref), min(b.l for b in ref)
        sig, _, tr = ea.night_trades(win, hi, lo, u, (P1000, P175), sims=("CAMINO",))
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
        sig, _, tr = em.day_trades(s, sp, accts=(P1000, P175), sims=("CAMINO", "PESIMISTA"))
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
    say("1) OPERACIONES (las entradas de 125/1000 son las mismas que las de 125/175; cambia la salida)")
    for sim in ("CAMINO", "PESIMISTA"):
        for acct in (P1000, P175):
            trade_block(say, f"NY {acct['name'][4:]:9} {sim:9}", ny_trades(acct, sim), years)
    trade_block(say, f"Noche {P1000['name'][4:]:6} CAMINO   ", night_trades(P1000), sorted({d.year for d, *_ in nights}))

    # --- 2) la cuenta nueva empezando en cada fecha
    dates = [td for td in ny_days if (td - DAY) in eval_nights]
    say("")
    say(f"2) CUENTA PRO 25K NUEVA EMPEZANDO EN CADA FECHA: {len(dates)} fechas con día y noche evaluables ({dates[0]} a {dates[-1]}). "
        "Orden en el día de la cuenta: la noche anterior y después NY. Porcentajes sobre todas las fechas de inicio.")
    for acct in (P1000, P175):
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
        say(f" Plan {acct['name'][4:]}:")
        for label, days, margin in (("solo NY · CAMINO", solo_ny, None), ("solo NY · CAMINO · protección", solo_ny, em.PROTECT),
                                    ("NY + noche · CAMINO", ambos, None), ("NY + noche · CAMINO · protección", ambos, em.PROTECT),
                                    ("solo NY · PESIMISTA", solo_ny_p, None)):
            account_rows(say, acct, label, days, margin)
        if acct is P1000:
            one = [d for d in ambos if ea.run_days(acct, [d])["result"] == "PASA"]
            sums = sorted((sum(x[0] for x in d) for d in ambos if d), reverse=True)
            say("")
            say(f"3) PASAR EN UN DÍA con 125/1000 (NY + noche, CAMINO): {len(one)} de {len(dates)} fechas suman 1.250 o más en el mismo día "
                f"({len(one) / len(dates):.1%}). Mejores días: " + ", ".join(f"{x:+.0f}" for x in sums[:5])
                + ". Con NY solo no se puede: una operación da como mucho 1.000 menos comisión.")
            say("")

    # --- operaciones 125/1000 a CSV (evidencia)
    rows = []
    for where, sim, lst in (("NY", "CAMINO", ny_trades(P1000, "CAMINO")), ("NY", "PESIMISTA", ny_trades(P1000, "PESIMISTA")),
                            ("NOCHE", "CAMINO", night_trades(P1000))):
        for d, t in lst:
            src = (ny if where == "NY" else night)[d]
            sig, r = src[0], t["r"]
            rows.append([VERSION, where, sim, d.isoformat(), src[2], sig["side"], sig["entry_ny"], f"{sig['entry'] * TICK:.2f}", sig["risk"],
                         t["tpl"].name, t["tpl"].qty, r.get("ny", ""), f"{r['exit'] * TICK:.2f}", r["reason"], r["ticks"], f"{t['net']:.2f}",
                         f"{t['worst']:.2f}"])
    with open(os.path.join(out_dir, "pro25k_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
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

    tp = {t.qty: t for t in bt.templates_for(P1000)}
    check(sorted(tp) == [1, 2, 5], "125/1000: x1/x2/x5")
    check((tp[1].stop, tp[1].target, tp[1].trigger, tp[1].trail) == (250, 2000, 1000, 999), "x1: 250/2000 ticks, se mueve a 1000, sigue a 999")
    check((tp[2].stop, tp[2].target, tp[2].trigger, tp[2].trail) == (125, 1000, 500, 499), "x2: 125/1000/500/499")
    check((tp[5].stop, tp[5].target, tp[5].trigger, tp[5].trail) == (50, 400, 200, 199), "x5: 50/400/200/199")
    t175 = {t.qty: t.stop for t in bt.templates_for(P175)}
    check(t175 == {q: t.stop for q, t in tp.items()}, "mismo stop que 125/175: mismas entradas")
    check(P1000["dll"] == 0 and P1000["consistency"] == INF and P1000["target"] == 1250 and P1000["mll"] == 1000 and P1000["trail_lock"] == 26100,
          "reglas LucidPro 25K")
    flex = bt.ACCOUNTS[1]
    two = [[(995.0, -60.0)], [(270.0, -30.0)]]
    check(ea.run_days(P1000, two)["result"] == "PASA" and ea.run_days(P1000, two)["day"] == 2, "PRO: +995 y +270 pasa el día 2 (sin consistencia)")
    check(ea.run_days(flex, two)["result"] != "PASA", "Flex 25K (consistencia 40 %, DLL 600) no pasa con lo mismo")
    check(ea.run_days(P1000, [[(995.0, -40.0), (260.0, -20.0)]])["result"] == "PASA", "PRO: noche + NY el mismo día suman 1.255 -> pasa en 1 día")
    check(ea.run_days(P1000, [[(-126.0, -126.0)]] * 7 + [[(0.0, 0.0)]])["result"] == "SIN_TERMINAR", "7 stops: saldo 24.118, no quema")
    r = ea.run_days(P1000, [[(-126.0, -126.0)]] * 8)
    check(r["result"] == "QUEMADA" and r["day"] == 8, "el 8º stop toca el MLL de 24.000 (sin DLL)")
    r = ea.run_days(P1000, [[(-126.0, -126.0)]] * 8, em.PROTECT)
    check(r["result"] == "FRENADA" and r["day"] == 8, "con protección: 118 < 150, no abre la 8ª")
    check(ea.run_days(P1000, [[(-700.0, -900.0)]])["result"] == "SIN_TERMINAR", "un día de -700 no corta (sin DLL) ni quema")
    # trail: x5 a 125/1000, el precio sube 220 ticks y vuelve -> stop movido
    pts = []
    for i, px in enumerate([1, 100, 205, 220, 210, 20, 15]):
        b = nm.MBar()
        b.o = b.h = b.l = b.c = 10000 + px
        b.s, b.end_s, b.ny, b.m, b.v = 60 * i, 60 * i + 1, f"10:{i:02d}", i, 0
        pts.append(b)
    res = bt.simulate_atm(pts, 1, None, tp[5], entry_tk=10000)
    check(res["reason"] == "STOP_MOVIDO" and res["ticks"] == 20,
          f"x5: llega a +220 ticks (stop a +21) y vuelve a +20 -> STOP_MOVIDO +20 ({res['reason']} {res['ticks']})")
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
    with open(os.path.join(out_dir, "pro25k_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
