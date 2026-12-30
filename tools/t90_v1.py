"""T90-v1 — ¿mover el stop a entrada + 1 recién al 90 % del objetivo? NO envía órdenes, NO toca el bot ni NinjaTrader.

Ficha: evidencia/t90_v1_ficha.md, congelada el 2026-12-16 11:09:16 -0300 antes de escribir este código
(sha256 b52eddbd8388d9d9982f751d40a1cdf118da642cf309f8dd87ea99b09013e366, en evidencia/t90_v1_ficha.sha256.txt).
  HOY: plantilla con el disparador al 50 % (backtest_lucid.templates_for(cuenta)).
  T90: la misma plantilla con el disparador al 90 % (templates_for(cuenta, 0.9)): mismo stop, objetivo y cantidad.
  Fase A: minutos hasta el 31/12/2024 (CAMINO). Fase B: minutos 2025 (CAMINO). Los 217 días con segundos: descriptivos.
  Planes que deciden: 50K 250/350 y 25K 125/175. Regla completa en la ficha.

Mismo código que TRAIL-v1 (sus cargadores de días, cuentas y ticks) y que E2S-M-v1 / NOT-v1 (simulate_atm, run_protected, run_account).

Uso (python -I -X utf8):
  t90_v1.py --autoprueba
  t90_v1.py --dir evidencia [--db <db>] [--ticks <db\\tick>] [--salida evidencia]   -> t90_v1_resultados.txt, t90_v1_operaciones.csv
"""
import collections
import csv
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import confirmacion as conf  # noqa: E402
import e2s_minutos as em  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import trail_v1 as tv  # noqa: E402

VERSION = "T90-v1"
FICHA_SHA256 = "b52eddbd8388d9d9982f751d40a1cdf118da642cf309f8dd87ea99b09013e366"
MOVE_AT = 0.9
MODES = ("HOY", "T90")
MIN_DIFF = 20
ACCT50, ACCT25, ACCT150, ACCT200 = tv.ACCT50, tv.ACCT25, tv.ACCT150, tv.ACCT200
DECIDE = (ACCT50, ACCT25)
ACCTS = tv.ACCTS


# ---------------------------------------------------------------- regla
def tpl90(acct, tpl):
    """La plantilla de hoy (misma cantidad) con el disparador al 90 %."""
    return bt.Template(acct["prefix"], acct["risk"], acct["reward"], tpl.qty, MOVE_AT)


def run_modes(sig, acct, tpl, sim):
    """{modo: dict(r, net, worst)} con HOY (tpl) y T90 (tpl90) y True si T90 solo cambia el disparador."""
    d = sig["direction"]
    if sim == "CAMINO":
        bars, kw = em.path_after_entry(sig), dict(entry_tk=sig["entry"])
    else:
        bars, kw = sig["after_all"], dict(entry_tk=sig["entry"], fill_bar=sig["fill"])
    t9 = tpl90(acct, tpl)
    ok = (t9.stop, t9.target, t9.qty, t9.freq) == (tpl.stop, tpl.target, tpl.qty, tpl.freq) and t9.trigger > tpl.trigger
    out = {}
    for mode, t in (("HOY", tpl), ("T90", t9)):
        r = bt.simulate_atm(bars, d, None, t, **kw)
        net, worst, _ = bt.usd_result(r, t, em.COMMISSION)
        out[mode] = dict(r=r, net=net, worst=worst)
    return out, ok


def decide(res_a, res_b, min_diff=MIN_DIFF):
    """res_x: dict(d50, d25, ndiff50, guards={cuenta: bool})."""
    if res_a["ndiff50"] < min_diff or res_b["ndiff50"] < min_diff:
        return "MUESTRA INSUFICIENTE", {}
    det = {f"(a) Δ > 0 fase {p}": r["d50"] > 0 and r["d25"] > 0 for p, r in (("A", res_a), ("B", res_b))}
    det.update({f"(b) cuentas fase {p}": all(r["guards"].values()) for p, r in (("A", res_a), ("B", res_b))})
    return ("SE ADOPTA" if all(det.values()) else "NO SE ADOPTA"), det


# ---------------------------------------------------------------- datos
def minute_records(db, last=tv.CAL_LAST):
    contracts, dailies, errors, front = nm.load_all(db)
    out, bad = [], 0
    for td in mm.all_days(contracts, front, last=last):
        got, _ = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            continue
        c, s, sp = got
        sig, _, tr = em.day_trades(s, sp, accts=ACCTS, sims=em.SIMULATORS)
        rec = dict(fecha=td.isoformat(), fuente="minutos", contrato=c, lado=sig["side"] if sig else "",
                   entrada_ny=sig["entry_ny"] if sig else "", res={})
        if sig is not None:
            for acct in ACCTS:
                for sim in em.SIMULATORS:
                    t = tr.get((acct["name"], sim))
                    if t is None:
                        continue
                    modes, ok = run_modes(sig, acct, t["tpl"], sim)
                    if not ok or abs(modes["HOY"]["net"] - t["net"]) > 0.005:
                        bad += 1
                    rec["res"][(acct["name"], sim)] = (t["tpl"], modes)
        out.append(rec)
    return out, bad


def second_records(ev_dir):
    days, ref = [], {}
    with open(os.path.join(ev_dir, "candidatos_dias.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] == "E2S-v1" and r["cuenta"] == "50K" and r["variante"] == "T50":
                days.append(r["fecha"])
                ref[r["fecha"]] = float(r["neto"]) if r["estado"] == "OPERA" else None
    with open(os.path.join(ev_dir, "candidatos_operaciones.csv"), newline="", encoding="utf-8") as f:
        sig_days = sorted({r["fecha"] for r in csv.DictReader(f) if r["setup"] == "E2S-v1" and r["cuenta"] == "50K"})
    sigs, _, _ = cand.evaluate(os.path.join(ev_dir, "historia_niveles.csv"), ev_dir, sig_days)
    E = sigs["E2S-v1"]
    with open(os.path.join(ev_dir, "historia_niveles.csv"), newline="", encoding="utf-8") as f:
        contract = {r["trade_date"]: r.get("contrato", "") for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    out, bad = [], 0
    for d in days:
        sig = E.get(d)
        rec = dict(fecha=d, fuente="segundos", contrato=contract.get(d, ""), lado=sig["side"] if sig else "",
                   entrada_ny=sig["entry_ny"] if sig else "", res={})
        if sig is not None:
            for acct in ACCTS:
                tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
                if tpl is None:
                    continue
                modes, ok = run_modes(sig, acct, tpl, "SEGUNDOS")
                bad += not ok
                rec["res"][(acct["name"], "SEGUNDOS")] = (tpl, modes)
        mine = rec["res"].get(("50K", "SEGUNDOS"))
        mnet = None if mine is None else mine[1]["HOY"]["net"]
        if (mnet is None) != (ref[d] is None) or (mnet is not None and abs(mnet - ref[d]) > 0.005):
            bad += 1
        out.append(rec)
    return out, bad


# ---------------------------------------------------------------- lecturas
def exits(ts, mode):
    k = collections.Counter(x[1][mode]["r"]["reason"] for _, x in ts)
    return " · ".join(f"{a} {k[a]}" for a in ("OBJETIVO", "STOP_MOVIDO", "STOP", "TIEMPO", "FIN_DATOS") if k[a])


def worst_run(nets):
    run = worst_n = 0
    run_usd = worst_usd = 0.0
    for n in nets:
        if n < 0:
            run += 1
            run_usd += n
            if run_usd < worst_usd:
                worst_usd, worst_n = run_usd, run
        else:
            run, run_usd = 0, 0.0
    return worst_n, worst_usd


def unprotected(acct, s):
    c = collections.Counter()
    for i in range(len(s)):
        c[bt.run_account(acct, s[i:])["result"]] += 1
    return c


def phase_report(say, name, recs, accounts=True):
    say(f"{name}: {len(recs)} días ({recs[0]['fecha']} a {recs[-1]['fecha']})")
    res = dict(guards={})
    for acct in ACCTS:
        ts = tv.trades(recs, acct["name"])
        if not ts:
            continue
        main = acct in DECIDE
        hoy = sum(x[1]["HOY"]["net"] for _, x in ts)
        t9 = sum(x[1]["T90"]["net"] for _, x in ts)
        dl = [x[1]["T90"]["net"] - x[1]["HOY"]["net"] for _, x in ts]
        diff = [z for z in dl if abs(z) > 0.005]
        say(f"   {acct['name']} {acct['risk']:.0f}/{acct['reward']:.0f} ({'decide' if main else 'descriptivo'}): {len(ts)} operaciones")
        say(f"      HOY: total {hoy:+.2f} | salidas: {exits(ts, 'HOY')}")
        say(f"      T90: total {t9:+.2f} | Δ {t9 - hoy:+.2f} ({(t9 - hoy) / len(ts):+.2f} por operación) | distintas {len(diff)} (mejor "
            f"{sum(1 for z in diff if z > 0)}, peor {sum(1 for z in diff if z < 0)}) | salidas: {exits(ts, 'T90')}")
        tr, tu = collections.Counter(), collections.defaultdict(float)
        for _, x in ts:
            z = x[1]["T90"]["net"] - x[1]["HOY"]["net"]
            if abs(z) > 0.005:
                k = f"{x[1]['HOY']['r']['reason']} -> {x[1]['T90']['r']['reason']}"
                tr[k] += 1
                tu[k] += z
        if tr:
            say("           cambios (HOY -> T90): " + " · ".join(f"{k} {n} ({tu[k]:+.0f})" for k, n in tr.most_common()))
        if acct is ACCT50:
            res["d50"], res["ndiff50"] = t9 - hoy, len(diff)
        elif acct is ACCT25:
            res["d25"] = t9 - hoy
        if not main:
            continue
        years = sorted({r["fecha"][:4] for r, _ in ts})
        if len(years) > 1:
            say("      Δ por año: " + " · ".join(f"{y} {sum(x[1]['T90']['net'] - x[1]['HOY']['net'] for r, x in ts if r['fecha'][:4] == y):+.0f}" for y in years))
        for mode in MODES:
            n, u = worst_run([x[1][mode]["net"] for _, x in ts])
            say(f"      peor racha {mode}: {n} pérdidas seguidas, {u:+.2f} ({-u / acct['mll']:.0%} del MLL)")
        if accounts:
            ch = tv.starts(acct, tv.seq(recs, acct["name"], "HOY"))
            c9 = tv.starts(acct, tv.seq(recs, acct["name"], "T90"))
            res["guards"][acct["name"]] = tv.guard_ok(c9[0], ch[0])
            say(f"      cuenta CON la protección, desde cada día — HOY: {tv.fmt_c(*ch)}")
            say(f"      {'':45}T90: {tv.fmt_c(*c9)}")
            uh = unprotected(acct, tv.seq(recs, acct["name"], "HOY"))
            u9 = unprotected(acct, tv.seq(recs, acct["name"], "T90"))
            say(f"      SIN la protección (descriptivo) — HOY: pasa {uh['PASA']} | se quema {uh['QUEMADA']} | sin terminar {uh['SIN_TERMINAR']}"
                f"  ·  T90: pasa {u9['PASA']} | se quema {u9['QUEMADA']} | sin terminar {u9['SIN_TERMINAR']}")
    for acct in DECIDE:
        ts = tv.trades(recs, acct["name"], pes=True)
        if ts and any(r["fuente"] == "minutos" for r, _ in ts):
            say(f"   PESIMISTA {acct['name']} (cota, descriptiva): HOY {sum(x[1]['HOY']['net'] for _, x in ts):+.2f} | Δ T90 "
                f"{sum(x[1]['T90']['net'] - x[1]['HOY']['net'] for _, x in ts):+.2f}")
    return res


def calibration(say, mins, secs):
    by_min = {r["fecha"]: r for r in mins}
    for acct in DECIDE:
        n, ds, dm = 0, 0.0, 0.0
        for r in secs:
            xs = r["res"].get((acct["name"], "SEGUNDOS"))
            m = by_min.get(r["fecha"])
            xm = m["res"].get((acct["name"], "CAMINO")) if m else None
            if xs is None or xm is None or m["lado"] != r["lado"] or m["entrada_ny"][:16] != r["entrada_ny"][:16] or xs[0].name != xm[0].name:
                continue
            n += 1
            ds += xs[1]["T90"]["net"] - xs[1]["HOY"]["net"]
            dm += xm[1]["T90"]["net"] - xm[1]["HOY"]["net"]
        say(f"   {acct['name']}: {n} operaciones iguales en los dos | Δ T90 segundos {ds:+.2f} / minutos {dm:+.2f} (sesgo de CAMINO {dm - ds:+.2f})")


def live_report(say, ev_dir, tick_db):
    groups = tv.live_rows(ev_dir)
    cache = {}
    for (fecha, plan, qty, entrada, ejec, lado), g in groups.items():
        risk, reward = (float(x) for x in plan.split("/"))
        q = int(qty)
        d = 1 if lado == "COMPRA" else -1
        ck = (g["cont"], fecha)
        if ck not in cache:
            cache[ck] = tv.rth_seconds(os.path.join(tick_db, tv.TICK_FOLDER[g["cont"]]), fecha)
        secs, missing = cache[ck]
        real = " · ".join(f"{r['cuenta']} {r['motivo']} {float(r['usd_neto']):+.2f}" for r in g["rows"])
        head = f"   {fecha} {lado} {plan} x{q} entrada {entrada} {ejec[11:]} ET"
        k = next((i for i, b in enumerate(secs) if b.ny >= ejec), None)
        if k is None:
            say(f"{head} | real: {real} | sin ticks en el disco")
            continue
        out = []
        for mode, mv in (("HOY", bt.MOVE_AT), ("T90", MOVE_AT)):
            t = bt.Template("X", risk, reward, q, mv)
            r = bt.simulate_atm(secs[k + 1:], d, None, t, entry_tk=round(float(entrada) / tv.TICK), fill_bar=secs[k])
            net, _, _ = bt.usd_result(r, t, em.COMMISSION)
            out.append(f"{mode} {r['reason']} {r['exit'] * tv.TICK:.2f} {r['ny'][11:]} {net:+.2f}")
        say(f"{head}\n      real: {real}\n      recalculado con ticks: " + " | ".join(out))


# ---------------------------------------------------------------- corrida
def run(argv, say, out_dir):
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    tick_db = argv[argv.index("--ticks") + 1] if "--ticks" in argv else conf.DEFAULT_DB
    mins, bad_min = minute_records(db)
    secs, bad_sec = second_records(ev_dir)
    A = [r for r in mins if r["fecha"] <= tv.A_LAST]
    B = [r for r in mins if tv.A_LAST < r["fecha"] <= em.TEST_LAST]
    cal_min = [r for r in mins if r["fecha"] >= mm.FIRST_SEEN_BARR]

    say("")
    say("CONTROLES DE CÓDIGO (ficha):")
    ok = True
    for ph, recs, exp in (("A", A, tv.NOT_A), ("NOT-v1 B", B + secs, tv.NOT_B)):
        n, tot, c = tv.account_row(recs, lambda r: "CAMINO" if r["fuente"] == "minutos" else "SEGUNDOS", ACCT50)
        same = n == exp["n"] and abs(tot - exp["total"]) < 0.005 and c["PASA"] == exp["pasa"] and c["FRENADA"] == exp["frenada"] and c["QUEMADA"] == exp["quema"]
        ok &= same
        say(f"   fase {ph}, HOY, 50K = NOT-v1: {'OK' if same else 'FALLA'} ({n} operaciones {tot:+.2f}, pasa {c['PASA']} / frenada {c['FRENADA']} / "
            f"se quema {c['QUEMADA']}; esperado {exp['n']} {exp['total']:+.2f}, {exp['pasa']} / {exp['frenada']} / {exp['quema']})")
    say(f"   HOY = E2S-M-v1 y T90 solo cambia el disparador (minutos): {'OK' if bad_min == 0 else 'FALLA (' + str(bad_min) + ')'} | "
        f"segundos = candidatos_dias.csv y plantillas: {'OK' if bad_sec == 0 else 'FALLA (' + str(bad_sec) + ')'}")
    ok &= bad_min == 0 and bad_sec == 0
    say(f"   días: fase A {len(A)} | fase B {len(B)} | segundos (descriptivo) {len(secs)}")

    say("")
    res_a = phase_report(say, "FASE A (minutos hasta 2024, CAMINO)", A)
    say("")
    res_b = phase_report(say, "FASE B (minutos 2025, CAMINO)", B)
    say("")
    say("DESCRIPTIVO (no decide):")
    say("")
    phase_report(say, "   Los 217 días con segundos (ya vieron T80 y el stop fijo)", secs)
    say("")
    say("   Calibración del simulador para Δ (días de 2026 con segundos y minutos):")
    calibration(say, cal_min, secs)
    say("")
    say("   Operaciones E2S reales del bot desde el 07/12, recalculadas con los ticks del disco (salida, hora ET y USD con la entrada real):")
    try:
        live_report(say, ev_dir, tick_db)
    except Exception as e:
        say(f"   (no se pudo leer los ticks: {type(e).__name__}: {e})")

    rows = []
    for phase, recs in (("A", A), ("B", B), ("SEGUNDOS", secs)):
        for r in recs:
            for (an, sim), (tpl, modes) in r["res"].items():
                rows.append([VERSION, phase, r["fuente"], r["fecha"], r["contrato"], an, sim, r["lado"], tpl.name, r["entrada_ny"]]
                            + [z for m in MODES for z in (modes[m]["r"]["reason"], modes[m]["r"]["ny"], f"{modes[m]['net']:.2f}")])
    with open(os.path.join(out_dir, "t90_v1_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "fase", "fuente", "fecha", "contrato", "cuenta", "simulador", "lado", "plantilla", "entrada_ny"]
                   + [f"{c}_{m.lower()}" for m in MODES for c in ("motivo", "salida_ny", "usd")])
        w.writerows(rows)

    say("")
    if not ok:
        say("DECISIÓN (ficha): SIN VEREDICTO — falló un control de código.")
        return "SIN VEREDICTO"
    verdict, det = decide(res_a, res_b)
    say(f"DECISIÓN (ficha): {verdict}")
    say(f"   fase A: Δ 50K {res_a['d50']:+.2f} / 25K {res_a['d25']:+.2f} (distintas 50K {res_a['ndiff50']}) | cuentas {res_a['guards']}")
    say(f"   fase B: Δ 50K {res_b['d50']:+.2f} / 25K {res_b['d25']:+.2f} (distintas 50K {res_b['ndiff50']}) | cuentas {res_b['guards']}")
    if det:
        say("   " + " | ".join(f"{k}: {'sí' if v else 'no'}" for k, v in det.items()))
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    t = bt.choose_template(bt.templates_for(ACCT25), 200)
    t9 = tpl90(ACCT25, t)
    check((t.qty, t.stop, t.target, t.trigger) == (1, 250, 350, 175), "25K estructura 200 ticks -> Only25K x1 250/350, disparador 175")
    check((t9.stop, t9.target, t9.trigger, t9.trail, t9.freq) == (250, 350, 315, 314, 4), "T90 x1: disparador 315, distancia 314")
    t50 = bt.choose_template(bt.templates_for(ACCT50), 90)
    check(tpl90(ACCT50, t50).trigger == 126 and t50.qty == 5, "50K estructura 90 -> Only50K x5 (objetivo 140), T90 dispara a 126")

    def sim(prices, tpl, d=1):
        return bt.simulate_atm(tv.path(prices), d, None, tpl, entry_tk=1000)

    # llega al 84 % (+295) y vuelve al stop: HOY sale con ganancia, T90 pierde el stop entero
    h, n = sim([1200, 1295, 1100, 749], t), sim([1200, 1295, 1100, 749], t9)
    check(h["reason"] == "STOP_MOVIDO" and h["ticks"] == 120 and n["reason"] == "STOP" and n["ticks"] == -251,
          "84 % y vuelve: HOY ancla 295, stop 1121, sale +120; T90 stop completo (-251)")
    # llega al 84 %, vuelve a +80 y después objetivo
    h, n = sim([1200, 1295, 1080, 1351], t), sim([1200, 1295, 1080, 1351], t9)
    check(h["exit"] == 1120 and n["reason"] == "OBJETIVO" and n["ticks"] == 350, "84 %, retroceso y objetivo: HOY +120, T90 +350")
    # llega al 92 % (+322) y vuelve: T90 ancla 319, stop 1005, sale 1004
    n = sim([1322, 900], t9)
    check(n["reason"] == "STOP_MOVIDO" and n["ticks"] == 4, "92 % y vuelve: T90 sale +4")
    # antes del 50 % las dos son iguales
    h, n = sim([1100, 749], t), sim([1100, 749], t9)
    check(h == n and h["reason"] == "STOP", "antes del 50 %: iguales")
    # venta
    n = sim([700, 650], t9, d=-1)
    check(n["reason"] == "STOP_MOVIDO" or n["reason"] == "FIN_DATOS", "venta: corre sin error")
    # decisión
    g = {"50K": True, "25K": True}
    ra = dict(d50=10, d25=5, ndiff50=30, guards=g)
    check(decide(ra, dict(ra))[0] == "SE ADOPTA", "todo a favor: se adopta")
    check(decide(ra, dict(ra, d25=-1))[0] == "NO SE ADOPTA", "Δ 25K < 0 en B: no")
    check(decide(ra, dict(ra, guards={"50K": False, "25K": True}))[0] == "NO SE ADOPTA", "una cuenta peor: no")
    check(decide(ra, dict(ra, ndiff50=19))[0] == "MUESTRA INSUFICIENTE", "menos de 20 distintas: insuficiente")
    print(f"AUTOPRUEBA t90_v1 ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv or "--self-test" in argv:
        return 1 if self_test() else 0
    conf._low_priority()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else (argv[argv.index("--dir") + 1] if "--dir" in argv else
                                                                          os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia"))
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    say(f"STOP A ENTRADA + 1 AL 90 % {VERSION}   t90_v1.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say(f"Ficha: evidencia/t90_v1_ficha.md (sha256 {FICHA_SHA256[:16]}…), congelada antes de escribir el código. No toca el bot.")
    say("HOY: al 50 % del objetivo el stop pasa a entrada + 1 y sigue | T90: igual, pero recién al 90 % del objetivo")
    verdict = run(argv, say, out_dir)
    say("")
    say(f"VEREDICTO (ficha): {verdict}")
    with open(os.path.join(out_dir, "t90_v1_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
