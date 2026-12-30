"""E2S CON UNA REENTRADA (REENT-v1) — después de un stop completo de E2S, ¿conviene volver a entrar si el precio rompe otra vez el
mismo nivel? NO envía órdenes, NO toca el bot.

Ficha: evidencia/reent_v1_ficha.md, congelada el 2026-12-09 14:52:37 -0300 antes de escribir este código
(sha256 aaef6b176c515257c522c2f55f1aa9bead0eba8b59ab071f2c06c3b4492cf26e, en evidencia/reent_v1_ficha.sha256.txt).
  Regla: si la primera operación E2S del día (plantilla de esa cuenta) termina en STOP completo, una sola reentrada en la misma
  dirección cuando un precio POSTERIOR al stop vuelve a romper el mismo nivel por 1 tick, en una barra que empieza antes de las
  15:30 ET; misma entrada teórica (nivel ± 1 tick + 1 de deslizamiento), misma plantilla, misma gestión BT-v1.
  Fase A (elegir): minutos de E2S-M-v1 hasta el 31/12/2024. Fase B (confirmar): minutos 2025 + los 217 días con segundos.
  SE ADOPTA si en las dos fases: >= 10 reentradas; R (neto de las reentradas, 50K 250/350, menos 6,50 por reentrada en minutos) > 0;
  y la 50K con la protección del bot, desde cada día, pasa al menos igual y (quema + frenada) no más que sin reentrada.

Uso (python -I -X utf8):
  e2s_reentrada.py --autoprueba                       escenarios SINTÉTICOS
  e2s_reentrada.py --dir evidencia [--db <db>] [--salida evidencia]   -> reent_v1_resultados.txt, reent_v1_operaciones.csv
"""
import collections
import csv
import os
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import confirmacion as conf  # noqa: E402
import e2s_minutos as em  # noqa: E402
import estudios  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "REENT-v1"
FICHA_SHA256 = "aaef6b176c515257c522c2f55f1aa9bead0eba8b59ab071f2c06c3b4492cf26e"
A_LAST = "2024-12-31"
MIN_TRADES = 10
BIAS = em.BIAS_PER_TRADE               # 6,50 USD por operación con CAMINO (calibración de E2S-M-v1)
PROTECT = em.PROTECT                   # 1,2
LAST_S = estudios.E2_LAST_S            # 15:30 ET
ACCT50, ACCT25 = em.ACCT50, em.ACCT25
CONTROL_REPS = 2000
KEYS = (("50K", "CAMINO"), ("50K", "PESIMISTA"), ("25K", "CAMINO"), ("25K", "PESIMISTA"))
# Controles fijados en la ficha (NOT-v1 «sin la mutación»)
CONTROL = {"A": dict(n=264, total=7142.00, pasa=191, frenada=0, quema=0), "B": dict(n=202, total=6259.50, pasa=143, frenada=199, quema=0)}


# ---------------------------------------------------------------- regla
def crosses(b, d, px):
    """La barra (o punto) llega a px en la dirección d (compra: máximo >= px; venta: mínimo <= px)."""
    return b.h >= px if d > 0 else b.l <= px


def stop_hit(b, d, stop):
    return b.l <= stop if d > 0 else b.h >= stop


def rebreak_index(bars, after, d, lvl1, last_s=LAST_S):
    """Primer índice > after cuya barra empieza antes de last_s y llega a lvl1 (nivel ± 1 tick), o None."""
    for j in range(after + 1, len(bars)):
        if bars[j].s >= last_s:
            return None
        if crosses(bars[j], d, lvl1):
            return j
    return None


def usd(r, tpl, commission):
    net, worst, _ = bt.usd_result(r, tpl, commission)
    return net, worst


def reentry_camino(sig, tpl, commission=em.COMMISSION, last_s=LAST_S):
    """Minutos, simulador CAMINO: (primera, reentrada o None). Cada una: dict(r, net, worst, mnet, ny_entrada)."""
    d = sig["direction"]
    pts = em.path_after_entry(sig)
    r1 = bt.simulate_atm(pts, d, None, tpl, entry_tk=sig["entry"])
    n1, w1 = usd(r1, tpl, commission)
    first = dict(r=r1, net=n1, worst=w1, ny_entrada=sig["entry_ny"])
    if r1["reason"] != "STOP":
        return first, None
    stop = sig["entry"] - d * tpl.stop
    i = next(k for k, p in enumerate(pts) if stop_hit(p, d, stop))
    j = rebreak_index(pts, i, d, sig["entry"] - d * cand.SLIP, last_s)
    if j is None:
        return first, None
    r2 = bt.simulate_atm(pts[j:], d, None, tpl, entry_tk=sig["entry"])
    m2 = bt.simulate_atm(pts[j:], -d, None, tpl, entry_tk=sig["entry"])
    n2, w2 = usd(r2, tpl, commission)
    return first, dict(r=r2, net=n2, worst=w2, mnet=usd(m2, tpl, commission)[0], ny_entrada=pts[j].ny)


def reentry_bars(sig, tpl, commission=em.COMMISSION, last_s=LAST_S):
    """Barras completas (segundos, o minutos con la cota PESIMISTA): la primera con cand.template_result (en la barra de la entrada
    solo se mira el stop); la reentrada desde la barra SIGUIENTE a la del stop, con la misma convención."""
    d = sig["direction"]
    r1, _, n1, w1, _, _, _ = cand.template_result(sig, tpl, commission)
    first = dict(r=r1, net=n1, worst=w1, ny_entrada=sig["entry_ny"])
    if r1["reason"] != "STOP":
        return first, None
    bars = [sig["fill"]] + list(sig["after_all"])
    k = next(i for i, b in enumerate(bars) if b.ny == r1["ny"])
    j = rebreak_index(bars, k, d, sig["entry"] - d * cand.SLIP, last_s)
    if j is None:
        return first, None
    r2 = bt.simulate_atm(bars[j + 1:], d, None, tpl, entry_tk=sig["entry"], fill_bar=bars[j])
    m2 = bt.simulate_atm(bars[j + 1:], -d, None, tpl, entry_tk=sig["entry"], fill_bar=bars[j])
    n2, w2 = usd(r2, tpl, commission)
    return first, dict(r=r2, net=n2, worst=w2, mnet=usd(m2, tpl, commission)[0], ny_entrada=bars[j].ny)


# ---------------------------------------------------------------- cuenta con hasta dos operaciones por día
def run_multi(acct, days, protect=True, margin=PROTECT):
    """Como e2s_minutos.run_protected (protect=True) o backtest_lucid.run_account (protect=False), pero cada día es None o una lista
    de operaciones (neto, peor) en orden: la segunda empieza con la primera ya cerrada; la protección se mira antes de cada una."""
    start = acct["start"]
    balance, max_close, best_day = start, start, 0.0
    trades = 0
    need = acct["risk"] * margin
    for i, day in enumerate(days):
        hi = min(max(max_close, start), acct["trail_lock"])
        mll = hi - acct["mll"]
        dll_level = balance - acct["dll"] if acct["dll"] > 0 else float("-inf")
        pnl = 0.0
        if day:
            for net, worst in day:
                if protect and balance + pnl - mll < need:
                    return dict(result="FRENADA", day=i + 1, trades=trades, balance=balance + pnl)
                trades += 1
                if balance + pnl + worst <= max(mll, dll_level):
                    if mll >= dll_level:
                        return dict(result="QUEMADA", day=i + 1, trades=trades, balance=balance + pnl + worst)
                    pnl = -acct["dll"]
                    break
                pnl += net
            balance += pnl
        max_close = max(max_close, balance)
        best_day = max(best_day, pnl)
        profit = balance - start
        if profit >= acct["target"] and best_day <= acct["consistency"] * profit + 1e-9:
            return dict(result="PASA", day=i + 1, trades=trades, balance=balance)
    return dict(result="SIN_TERMINAR", day=len(days), trades=trades, balance=balance)


def starts(acct, seq, protect=True):
    c = collections.Counter()
    pdays = []
    for i in range(len(seq)):
        r = run_multi(acct, seq[i:], protect)
        c[r["result"]] += 1
        if r["result"] == "PASA":
            pdays.append(r["day"])
    pdays.sort()
    return c, (pdays[len(pdays) // 2] if pdays else None)


def decide(phases, min_n=MIN_TRADES):
    """phases: [dict(n, r_adj, pasa_con, pasa_sin, malas_con, malas_sin)]. Devuelve (veredicto, detalle por fase)."""
    if any(p["n"] < min_n for p in phases):
        return "MUESTRA INSUFICIENTE", [dict(a=p["n"] >= min_n) for p in phases]
    det = [dict(a=True, b=p["r_adj"] > 0, c=p["pasa_con"] >= p["pasa_sin"] and p["malas_con"] <= p["malas_sin"]) for p in phases]
    return ("SE ADOPTA" if all(x["b"] and x["c"] for x in det) else "NO SE ADOPTA"), det


# ---------------------------------------------------------------- datos
def minute_records(db):
    """[(fase, registro)] de los días de prueba con minutos (los mismos de NOT-v1)."""
    contracts, dailies, errors, front = nm.load_all(db)
    out = []
    for td in mm.all_days(contracts, front, last=em.TEST_LAST):
        got, _ = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            continue
        c, s, sp = got
        sig, _, tr = em.day_trades(s, sp, accts=(ACCT50, ACCT25), sims=em.SIMULATORS)
        rec = dict(fecha=td.isoformat(), fuente="minutos", contrato=c, lado=sig["side"] if sig else "", first={}, re={}, check=0)
        for acct in (ACCT50, ACCT25):
            for sim in ("CAMINO", "PESIMISTA"):
                key = (acct["name"], sim)
                t = tr.get(key)
                if sig is None or t is None:
                    continue
                f, r = (reentry_camino if sim == "CAMINO" else reentry_bars)(sig, t["tpl"])
                if f["r"]["reason"] != t["r"]["reason"] or abs(f["net"] - t["net"]) > 0.005:
                    rec["check"] += 1                       # la primera operación debe ser la misma de E2S-M-v1
                f["tpl"] = t["tpl"]
                rec["first"][key], rec["re"][key] = f, r
        out.append(("A" if rec["fecha"] <= A_LAST else "B", rec))
    return out


def second_records(ev_dir):
    """Registros de los 217 días con segundos (fase B) y la cantidad de primeras operaciones distintas de candidatos_dias.csv."""
    days, ref = [], {}
    with open(os.path.join(ev_dir, "candidatos_dias.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] == "E2S-v1" and r["cuenta"] == "50K" and r["variante"] == "T50":
                days.append(r["fecha"])
                ref[r["fecha"]] = float(r["neto"]) if r["estado"] == "OPERA" else None
    with open(os.path.join(ev_dir, "candidatos_operaciones.csv"), newline="", encoding="utf-8") as f:
        sig_days = sorted({r["fecha"] for r in csv.DictReader(f) if r["setup"] == "E2S-v1" and r["cuenta"] == "50K"})
    sigs, _, contract = cand.evaluate(os.path.join(ev_dir, "historia_niveles.csv"), ev_dir, sig_days)
    E = sigs["E2S-v1"]
    out, bad = [], 0
    for d in days:
        sig = E.get(d)
        rec = dict(fecha=d, fuente="segundos", contrato=contract.get(d, ""), lado=sig["side"] if sig else "", first={}, re={}, check=0)
        if sig is not None:
            for acct in (ACCT50, ACCT25):
                tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
                if tpl is None:
                    continue
                f, r = reentry_bars(sig, tpl)
                f["tpl"] = tpl
                for sim in ("CAMINO", "PESIMISTA"):       # con segundos no hay orden desconocido: las dos claves son la misma operación
                    rec["first"][(acct["name"], sim)], rec["re"][(acct["name"], sim)] = f, r
        mine = rec["first"].get(("50K", "CAMINO"))
        if (mine is None) != (ref[d] is None) or (mine is not None and abs(mine["net"] - ref[d]) > 0.005):
            bad += 1
        out.append(("B", rec))
    return out, bad


# ---------------------------------------------------------------- informe
def seq(recs, key, with_re):
    out = []
    for r in recs:
        f = r["first"].get(key)
        if f is None:
            out.append(None)
            continue
        day = [(f["net"], f["worst"])]
        x = r["re"].get(key)
        if with_re and x is not None:
            day.append((x["net"], x["worst"]))
        out.append(day)
    return out


def trades_in_order(recs, key, with_re):
    out = []
    for r in recs:
        f = r["first"].get(key)
        if f is None:
            continue
        out.append(f["net"])
        x = r["re"].get(key)
        if with_re and x is not None:
            out.append(x["net"])
    return out


def drawdown(nets):
    cum = peak = dd = 0.0
    run = run_usd = worst_run = 0
    worst_usd = 0.0
    for n in nets:
        cum += n
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
        if n < 0:
            run += 1
            run_usd += n
            if run_usd < worst_usd:
                worst_usd, worst_run = run_usd, run
        else:
            run, run_usd = 0, 0.0
    return dd, worst_run, worst_usd


def fmt_starts(c, med):
    return f"pasa {c['PASA']} | frenada {c['FRENADA']} | sin terminar {c['SIN_TERMINAR']} | se quema {c['QUEMADA']} | mediana días hasta pasar {med if med else '-'}"


def phase_report(say, name, recs, rows_csv, phase):
    say(f"{name}: {len(recs)} días ({recs[0]['fecha']} a {recs[-1]['fecha']})")
    key = ("50K", "CAMINO")
    firsts = [r for r in recs if r["first"].get(key) is not None]
    tot1 = sum(r["first"][key]["net"] for r in firsts)
    stops = [r for r in firsts if r["first"][key]["r"]["reason"] == "STOP"]
    res = [r for r in firsts if r["re"].get(key) is not None]
    n_min = sum(1 for r in res if r["fuente"] == "minutos")
    R = sum(r["re"][key]["net"] for r in res)
    R_adj = R - BIAS * n_min
    say(f"   Sin reentrada (E2S como hoy), 50K 250/350: {len(firsts)} operaciones, total {tot1:+.2f} | stops completos {len(stops)}")
    say(f"   REENTRADAS (50K 250/350, decide): {len(res)} (de {len(stops)} stops completos; {n_min} con minutos) | ganan "
        f"{sum(1 for r in res if r['re'][key]['net'] > 0)} | R = {R:+.2f}" + (f" ({R / len(res):+.2f} por reentrada)" if res else "")
        + f" | R ajustado (- {BIAS:.2f} x {n_min}) = {R_adj:+.2f}")
    if res:
        why = collections.Counter(r["re"][key]["r"]["reason"] for r in res)
        say("      salidas de las reentradas: " + " · ".join(f"{a} {b}" for a, b in sorted(why.items())))
        two = sum(1 for r in res if r["re"][key]["r"]["reason"] == "STOP")
        worst_with = min(r["first"][key]["net"] + r["re"][key]["net"] for r in res)
        say(f"      días con dos stops completos: {two} | peor día con reentrada {worst_with:+.2f} (sin reentrada el peor día es {min(r['first'][key]['net'] for r in firsts):+.2f})")
        for part in ("minutos", "segundos"):
            sub = [r for r in res if r["fuente"] == part]
            if sub and any(r["fuente"] != part for r in res):
                say(f"      parte {part}: {len(sub)} reentradas, {sum(r['re'][key]['net'] for r in sub):+.2f}")
        for y in sorted({r["fecha"][:4] for r in res}):
            sub = [r for r in res if r["fecha"][:4] == y]
            say(f"      año {y}: {len(sub)} reentradas, {sum(r['re'][key]['net'] for r in sub):+.2f}, ganan {sum(1 for r in sub if r['re'][key]['net'] > 0)}")
        per = collections.defaultdict(list)
        for r in res:
            per[r["contrato"]].append(r["re"][key]["net"])
        say("      por contrato: " + " · ".join(f"{c} {len(v)} {sum(v):+.0f}" for c, v in sorted(per.items(), key=lambda kv: min(r['fecha'] for r in res if r['contrato'] == kv[0]))))
        rng = random.Random(f"{VERSION}|{phase}")
        ge = sum(1 for _ in range(CONTROL_REPS) if sum((r["re"][key]["net"] if rng.random() < 0.5 else r["re"][key]["mnet"]) for r in res) >= R - 1e-9)
        say(f"      control con dirección al azar ({CONTROL_REPS} repeticiones): fracción con total >= R real {ge / CONTROL_REPS:.3f}")
    for w in (False, True):
        dd, wr, wu = drawdown(trades_in_order(recs, key, w))
        say(f"   {'con' if w else 'sin'} reentrada: total {sum(trades_in_order(recs, key, w)):+.2f} | peor caída del acumulado {dd:+.2f} | peor racha {wr} pérdidas, {wu:+.2f}")
    acc = {}
    for acct in (ACCT50, ACCT25):
        for w in (False, True):
            c, med = starts(acct, seq(recs, (acct["name"], "CAMINO"), w), True)
            acc[(acct["name"], w)] = c
            say(f"   {acct['name']} con la protección, empezando en cada día, {'CON' if w else 'sin'} reentrada: {fmt_starts(c, med)}")
    for w in (False, True):
        c, med = starts(ACCT50, seq(recs, key, w), False)
        say(f"   50K SIN protección (descriptivo), {'con' if w else 'sin'} reentrada: {fmt_starts(c, med)}")
    for acct in (ACCT50, ACCT25):
        k2 = (acct["name"], "PESIMISTA")
        rp = [r for r in recs if r["re"].get(k2) is not None]
        say(f"   PESIMISTA {acct['name']} (cota, descriptiva): {len(rp)} reentradas, {sum(r['re'][k2]['net'] for r in rp):+.2f} | total sin "
            f"{sum(trades_in_order(recs, k2, False)):+.2f} / con {sum(trades_in_order(recs, k2, True)):+.2f}")
    k25 = ("25K", "CAMINO")
    r25 = [r for r in recs if r["re"].get(k25) is not None]
    say(f"   25K 125/175 (descriptivo): {len(r25)} reentradas, {sum(r['re'][k25]['net'] for r in r25):+.2f}, ganan {sum(1 for r in r25 if r['re'][k25]['net'] > 0)}")
    for r in recs:
        for k in KEYS:
            x = r["re"].get(k)
            if x is None:
                continue
            f = r["first"][k]
            rows_csv.append([VERSION, phase, r["fuente"], r["fecha"], r["contrato"], k[0], k[1], r["lado"], f["tpl"].name, f["ny_entrada"], f["r"]["ny"],
                             f["r"]["reason"], f"{f['net']:.2f}", x["ny_entrada"], x["r"]["ny"], x["r"]["reason"], f"{x['net']:.2f}", f"{x['worst']:.2f}", f"{x['mnet']:.2f}"])
    c_sin, c_con = acc[("50K", False)], acc[("50K", True)]
    return dict(n=len(res), R=R, r_adj=R_adj, pasa_con=c_con["PASA"], pasa_sin=c_sin["PASA"], malas_con=c_con["QUEMADA"] + c_con["FRENADA"],
                malas_sin=c_sin["QUEMADA"] + c_sin["FRENADA"], n1=len(firsts), tot1=tot1, c_sin=c_sin)


def run(argv, say):
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    mins = minute_records(db)
    secs, bad_secs = second_records(ev_dir)
    A = [r for p, r in mins if p == "A"]
    B = [r for p, r in mins if p == "B"] + [r for _, r in secs]
    bad_min = sum(r["check"] for _, r in mins)
    # controles de código (ficha §5)
    single = [None if not d else [d[0]] for d in seq(A + B, ("50K", "CAMINO"), False)]
    mism_p = sum(1 for i in range(0, len(single), 7)
                 if (lambda a, b: (a["result"], a["day"]) != (b["result"], b["day"]))(run_multi(ACCT50, single[i:]), em.run_protected(ACCT50, [None if x is None else x[0] for x in single[i:]])))
    mism_a = sum(1 for i in range(0, len(single), 7)
                 if (lambda a, b: (a["result"], a["day"]) != (b["result"], b["day"]))(run_multi(ACCT50, single[i:], False), bt.run_account(ACCT50, [None if x is None else x[0] for x in single[i:]])))
    rows = []
    res = {}
    say("")
    res["A"] = phase_report(say, "FASE A (elegir, minutos, CAMINO)", A, rows, "A")
    say("")
    res["B"] = phase_report(say, "FASE B (confirmar, minutos 2025 + segundos 2026)", B, rows, "B")
    say("")
    ok_ctrl = True
    say("CONTROLES DE CÓDIGO (ficha §5):")
    for ph in ("A", "B"):
        exp, got = CONTROL[ph], res[ph]
        c = got["c_sin"]
        same = got["n1"] == exp["n"] and abs(got["tot1"] - exp["total"]) < 0.005 and c["PASA"] == exp["pasa"] and c["FRENADA"] == exp["frenada"] and c["QUEMADA"] == exp["quema"]
        ok_ctrl &= same
        say(f"   fase {ph} sin reentrada = NOT-v1: {'OK' if same else 'FALLA'} ({got['n1']} operaciones {got['tot1']:+.2f}, pasa {c['PASA']} / frenada {c['FRENADA']} / "
            f"se quema {c['QUEMADA']}; esperado {exp['n']} {exp['total']:+.2f}, {exp['pasa']} / {exp['frenada']} / {exp['quema']})")
    say(f"   primeras operaciones con minutos = E2S-M-v1: {'OK' if bad_min == 0 else 'FALLA (' + str(bad_min) + ')'} | con segundos = candidatos_dias.csv: "
        f"{'OK' if bad_secs == 0 else 'FALLA (' + str(bad_secs) + ')'}")
    say(f"   cuenta de dos operaciones con días de una = run_protected / run_account (muestra de arranques): {'OK' if mism_p == 0 and mism_a == 0 else f'FALLA ({mism_p}/{mism_a})'}")
    ok_ctrl &= bad_min == 0 and bad_secs == 0 and mism_p == 0 and mism_a == 0
    with open(os.path.join(out_dir, "reent_v1_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "fase", "fuente", "fecha", "contrato", "cuenta", "simulador", "lado", "plantilla", "entrada1_ny", "salida1_ny", "motivo1",
                    "usd1", "reentrada_ny", "salida2_ny", "motivo2", "usd2", "peor2_usd", "espejo2_usd"])
        w.writerows(rows)
    say("")
    if not ok_ctrl:
        say("DECISIÓN (ficha): SIN VEREDICTO — falló un control de código; hay que corregir antes de leer resultados.")
        return "SIN VEREDICTO"
    verdict, det = decide([res["A"], res["B"]])
    parts = []
    for ph, dd in zip(("A", "B"), det):
        p = res[ph]
        parts.append(f"fase {ph}: (a) {p['n']} reentradas {'sí' if dd.get('a') else 'no'} | (b) R ajustado {p['r_adj']:+.2f} {'sí' if dd.get('b') else 'no'} | "
                     f"(c) pasa {p['pasa_con']} vs {p['pasa_sin']}, quema+frenada {p['malas_con']} vs {p['malas_sin']} {'sí' if dd.get('c') else 'no'}")
    say(f"DECISIÓN (ficha): {verdict}")
    for x in parts:
        say("   " + x)
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    import segundos
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    L = 40000
    tpl = bt.choose_template(bt.templates_for(ACCT50), 138)          # Only50K x2: stop 250 ticks, objetivo 350

    def sbar(s, o, h, l, c):
        b = segundos.SBar()
        b.s, b.m, b.end_s = s, s // 60, s + 1
        b.ny = f"2026-01-05 {9 + (30 * 60 + s) // 3600:02d}:{((30 * 60 + s) // 60) % 60:02d}:{s % 60:02d}"
        b.o, b.h, b.l, b.c = L + o, L + h, L + l, L + c
        return b

    def sig_of(bars):
        return cand.make_signal("E2S-v1", bars, bars[0].s, 1, L + 1 + cand.SLIP, L - 68, L + 68, bars[0].s + 3600, True)

    check(tpl.name == "Only50K x2" and tpl.stop == 250 and tpl.target == 350, "plantilla sintética Only50K x2 (250/350 ticks)")
    base = [sbar(600, 0, 2, 0, 2), sbar(601, 10, 50, 10, 40), sbar(602, 40, 40, -249, -200), sbar(603, -200, 0, -210, 0)]
    good = base + [sbar(604, 0, 1, -5, 1), sbar(605, 1, 400, 0, 390)]
    f, r = reentry_bars(sig_of(good), tpl)
    check(f["r"]["reason"] == "STOP" and r is not None and r["ny_entrada"].endswith("09:40:04") and r["r"]["reason"] == "OBJETIVO" and r["r"]["ticks"] == 350,
          "segundos: stop, la reruptura por 1 tick (no la que llega justo al nivel) dispara la reentrada y llega al objetivo")
    check(abs(r["net"] - (350 * 0.5 * 2 - 2)) < 1e-9, "reentrada: 350 ticks x 2 MNQ - comisión 2,00 = +348,00")
    late = base + [sbar(estudios.E2_LAST_S, 0, 1, -5, 1), sbar(estudios.E2_LAST_S + 1, 1, 400, 0, 390)]
    check(reentry_bars(sig_of(late), tpl)[1] is None, "reruptura en una barra de las 15:30 o después: sin reentrada")
    moved = [sbar(600, 0, 2, 0, 2), sbar(601, 10, 180, 10, 170), sbar(602, 170, 170, -249, -200), sbar(603, -200, 1, -210, 0), sbar(604, 1, 400, 0, 390)]
    f, r = reentry_bars(sig_of(moved), tpl)
    check(f["r"]["reason"] == "STOP_MOVIDO" and r is None, "después de un stop movido no hay reentrada")
    twice = base + [sbar(604, 0, 1, -5, 1), sbar(605, 1, 5, -260, -250), sbar(606, -250, 3, -250, 3), sbar(607, 3, 400, 0, 390)]
    f, r = reentry_bars(sig_of(twice), tpl)
    check(r is not None and r["r"]["reason"] == "STOP" and r["net"] < 0, "una sola reentrada: si la reentrada también sale por stop, no hay una tercera")
    same_sec = [sbar(600, 0, 2, -260, 2), sbar(601, 2, 3, 0, 3), sbar(602, 3, 400, 0, 390)]
    f, r = reentry_bars(sig_of(same_sec), tpl)
    check(f["r"]["reason"] == "STOP" and r is not None and r["ny_entrada"].endswith("09:40:01"), "stop en la barra de la entrada: la reentrada puede ser desde la barra siguiente")

    # minutos, CAMINO: el camino dentro del minuto decide; la cota PESIMISTA espera al minuto siguiente
    def mbar(m, o, h, l, c):
        b = nm.MBar()
        b.s, b.m, b.end_s, b.v = m * 60, m, m * 60 + 60, 0
        b.ny = f"2026-01-05 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"
        b.o, b.h, b.l, b.c = L + o, L + h, L + l, L + c
        return b

    msame = [mbar(10, -4, 3, -6, 2), mbar(11, 2, 20, -260, -10), mbar(12, -10, 5, -20, 4), mbar(13, 4, 400, 0, 390)]
    for b in msame[1:2]:
        b.c = L + 10                                                   # cierra arriba de la apertura: apertura, mínimo, máximo, cierre
    sigm = cand.make_signal("E2S-v1", msame, msame[0].s, 1, L + 1 + cand.SLIP, L - 68, L + 68, msame[0].s + 3600, True)
    f, r = reentry_camino(sigm, tpl)
    check(f["r"]["reason"] == "STOP" and r is not None and r["ny_entrada"].endswith("09:41") and r["r"]["reason"] == "OBJETIVO",
          "CAMINO: stop en el mínimo y reruptura en el máximo del MISMO minuto (apertura-mínimo-máximo-cierre)")
    f, r = reentry_bars(sigm, tpl)
    check(r is not None and r["ny_entrada"].endswith("09:42"), "PESIMISTA: la reentrada recién desde el minuto siguiente al del stop")
    mdown = [mbar(10, -4, 3, -6, 2), mbar(11, 2, 20, -260, -10), mbar(12, -10, 5, -20, 4), mbar(13, 4, 400, 0, 390)]
    sigd = cand.make_signal("E2S-v1", mdown, mdown[0].s, 1, L + 1 + cand.SLIP, L - 68, L + 68, mdown[0].s + 3600, True)
    f, r = reentry_camino(sigd, tpl)
    check(f["r"]["reason"] == "STOP" and r is not None and r["ny_entrada"].endswith("09:42"),
          "CAMINO: minuto que cierra abajo (apertura-máximo-mínimo-cierre): el máximo es ANTES del stop, la reruptura es en el minuto siguiente")

    # cuenta
    days = [[(-253.0, -253.0)], None, [(347.0, -20.0)], [(-253.0, -253.0)], [(120.0, -60.0)]] * 30
    one = [None if d is None else d[0] for d in days]
    for i in (0, 3, 17, 60):
        a, b = run_multi(ACCT50, days[i:]), em.run_protected(ACCT50, one[i:])
        check((a["result"], a["day"]) == (b["result"], b["day"]), f"días de una operación = run_protected (desde el día {i})")
        a, b = run_multi(ACCT50, days[i:], False), bt.run_account(ACCT50, one[i:])
        check((a["result"], a["day"]) == (b["result"], b["day"]), f"sin protección = run_account (desde el día {i})")
    dbl = [[(-253.0, -253.0), (-253.0, -253.0)]] * 10
    r = run_multi(ACCT50, dbl)
    check(r["result"] == "FRENADA" and r["day"] == 4 and abs(r["balance"] - 48229.0) < 1e-9,
          "dos stops por día: 49.494, 48.988, 48.482; el día 4 la reentrada no abre (margen 229 < 300) -> FRENADA")
    r = run_multi(ACCT50, dbl, False)
    check(r["result"] == "QUEMADA" and r["day"] == 4, "sin protección los dos stops diarios queman el día 4 (48.229 - 253 <= 48.000)")
    check(decide([dict(n=12, r_adj=5, pasa_con=10, pasa_sin=9, malas_con=1, malas_sin=1)] * 2)[0] == "SE ADOPTA", "decide: todo cumple")
    check(decide([dict(n=12, r_adj=5, pasa_con=10, pasa_sin=9, malas_con=2, malas_sin=1), dict(n=12, r_adj=5, pasa_con=10, pasa_sin=9, malas_con=1, malas_sin=1)])[0]
          == "NO SE ADOPTA", "decide: más cuentas frenadas en una fase -> no")
    check(decide([dict(n=12, r_adj=-1, pasa_con=10, pasa_sin=9, malas_con=0, malas_sin=0), dict(n=12, r_adj=5, pasa_con=10, pasa_sin=9, malas_con=0, malas_sin=0)])[0]
          == "NO SE ADOPTA", "decide: R ajustado negativo en una fase -> no")
    check(decide([dict(n=9, r_adj=50, pasa_con=10, pasa_sin=9, malas_con=0, malas_sin=0), dict(n=12, r_adj=5, pasa_con=10, pasa_sin=9, malas_con=0, malas_sin=0)])[0]
          == "MUESTRA INSUFICIENTE", "decide: menos de 10 reentradas en una fase -> insuficiente")
    check(decide([dict(n=12, r_adj=0.0, pasa_con=10, pasa_sin=10, malas_con=0, malas_sin=0)] * 2)[0] == "NO SE ADOPTA", "decide: R = 0 no alcanza")
    print(f"AUTOPRUEBA e2s_reentrada ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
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

    say(f"E2S CON UNA REENTRADA {VERSION}   e2s_reentrada.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say(f"Ficha: evidencia/reent_v1_ficha.md (sha256 {FICHA_SHA256[:16]}…), congelada antes de escribir el código. No toca el bot.")
    verdict = run(argv, say)
    say("")
    say(f"VEREDICTO (ficha): {verdict}")
    with open(os.path.join(out_dir, "reent_v1_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
