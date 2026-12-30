"""E2S EN MINUTOS (E2S-M-v1) — prueba ciega de E2S-v1, el setup que opera el bot, con barras de 1 minuto en años que ningún
estudio vio (diciembre 2019 a diciembre 2025). NO envía órdenes, NO toca el bot. Ficha fijada antes de calcular ningún resultado en
esos días (README, «E2S en minutos — E2S-M-v1»).

Es el MISMO código de CAND-v1 y BT-v1 (candidatos.e2s_signal, candidatos.template_result, backtest_lucid.simulate_atm y
run_account), corrido sobre barras de 1 minuto en vez de barras de 1 segundo:
  E2S-v1: ruptura por 1 tick del máximo o mínimo de la RTH de ayer antes de las 15:30 ET, a favor; a mercado al nivel ± (1 tick + 1
    de deslizamiento); el lado que ya abre afuera no cuenta; si los dos lados rompen en la misma barra, ese día no hay señal.
  Plantillas BT-v1 (stop, objetivo, stop móvil al 50 % del objetivo, salida 15:55 ET), comisión USD 1,00 por MNQ, deslizamiento de
    1 tick en stops y salidas por tiempo. Plantilla = la de más contratos cuyo stop cubre la estructura (2U + 2 ticks).
  Con minutos no se conoce el orden dentro de una barra: en la barra de la entrada solo se mira el stop; si una barra toca stop y
    objetivo, sale por stop; si el stop movido se toca en la misma barra en que se movió, sale ahí. Todo eso es en contra.
Días: los de MECHA-M-v1 (contrato principal por volumen; el día y su anterior del mismo contrato, completos y con el máximo y el
  mínimo iguales a la barra diaria de NinjaTrader). Días de prueba: hasta el 08/12/2025.

Uso (python -I -X utf8):
  e2s_minutos.py --autoprueba                       escenarios SINTÉTICOS
  e2s_minutos.py --calibracion --historia evidencia/historia_niveles.csv --operaciones evidencia/candidatos_operaciones.csv [--db <db>] [--salida <dir>]
      En los días que ya se midieron con segundos (CAND-v1): las mismas señales y resultados con minutos, día por día. NO toca los
      días de prueba. -> e2s_minutos_calibracion.txt
  e2s_minutos.py --historia evidencia/historia_niveles.csv [--db <db>] [--salida <dir>]
      La prueba ciega en los días de prueba -> e2s_minutos_resultados.txt y e2s_minutos_operaciones.csv
"""
import collections
import csv
import math
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import confirmacion as conf  # noqa: E402
import fase_b  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "E2S-M-v1"
TEST_LAST = mm.TEST_LAST
COMMISSION = 1.00
ACCT50, ACCT25 = bt.ACCOUNTS
FULL_DAYS = 40                         # un contrato "completo" para la regla: al menos 40 días de prueba evaluables
MAX_BURN = 2                           # contratos completos en los que la 50K desde su primer día puede quemarse
CONTROL_REPS = 2000
BIAS_PER_TRADE = 6.50                  # sesgo del simulador CAMINO medido en los días conocidos (calibración del 06/12/2026 19:40)


# ---------------------------------------------------------------- reglas
SIMULATORS = ("PESIMISTA", "CAMINO")


def path_points(b, start_i=0):
    """Camino probable dentro de una barra de 1 minuto: si cierra arriba de su apertura (o igual), apertura -> mínimo -> máximo ->
    cierre; si cierra abajo, apertura -> máximo -> mínimo -> cierre. Devuelve barras-punto (máximo = mínimo = cierre = precio) desde
    el punto start_i; solo el último punto (el cierre) termina al final del minuto (así la salida de las 15:55 es al cierre)."""
    seq = (b.o, b.l, b.h, b.c) if b.c >= b.o else (b.o, b.h, b.l, b.c)
    out = []
    for k in range(start_i, 4):
        p = nm.MBar()
        p.o = p.h = p.l = p.c = seq[k]
        p.v, p.ny, p.m = 0, b.ny, b.m
        p.s = b.s + 15 * k
        p.end_s = b.end_s if k == 3 else b.s + 15 * k + 1
        out.append(p)
    return out, seq


def path_after_entry(sig):
    """Barras-punto desde la ruptura: en la barra de la entrada, desde el primer punto del camino que llega al nivel roto + 1 tick."""
    d, fill = sig["direction"], sig["fill"]
    lvl1 = sig["entry"] - d * cand.SLIP                     # nivel ± 1 tick: el precio de la ruptura
    _, seq = path_points(fill)
    k = next((i for i, x in enumerate(seq) if (x >= lvl1 if d > 0 else x <= lvl1)), 3)
    pts, _ = path_points(fill, k)
    for b in sig["after_all"]:
        pts += path_points(b)[0]
    return pts


def sim_result(sig, tpl, commission, sim):
    """(resultado, neto, peor, neto espejo) con el simulador pedido."""
    d = sig["direction"]
    if sim == "PESIMISTA":
        r, m, net, worst, mnet, mworst, comm = cand.template_result(sig, tpl, commission)
        return r, net, worst, mnet
    pts = path_after_entry(sig)
    r = bt.simulate_atm(pts, d, None, tpl, entry_tk=sig["entry"])
    m = bt.simulate_atm(pts, -d, None, tpl, entry_tk=sig["entry"])
    net, worst, _ = bt.usd_result(r, tpl, commission)
    mnet, _, _ = bt.usd_result(m, tpl, commission)
    return r, net, worst, mnet


def day_trades(s, sp, accts=(ACCT50, ACCT25), commission=COMMISSION, sims=SIMULATORS):
    """Señal E2S-v1 con minutos y su resultado con las plantillas de cada cuenta y cada simulador:
    (señal o None, motivo, {(cuenta, simulador): operación o None})."""
    u = fase_b.unit_ticks(sp.rth)
    hi, lo = max(b.h for b in sp.rth), min(b.l for b in sp.rth)
    sig, why = cand.e2s_signal(s.rth, hi, lo, u)
    out = {}
    if sig is None:
        return None, why.replace("segundo", "minuto"), out
    for acct in accts:
        tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
        for sim in sims:
            if tpl is None:
                out[(acct["name"], sim)] = None
                continue
            r, net, worst, mnet = sim_result(sig, tpl, commission, sim)
            out[(acct["name"], sim)] = dict(tpl=tpl, r=r, net=net, worst=worst, mnet=mnet)
    return sig, "evento", out


def decide(total, per_contract, burned, full_days=FULL_DAYS, max_burn=MAX_BURN):
    """total: neto USD de todo; per_contract: {contrato: (días evaluables, neto)}; burned: {contrato: True/False} (50K desde su primer día).
    CONFIRMA si total > 0, si gana en al menos 2/3 de los contratos completos y si la 50K se quema en a lo sumo max_burn de ellos."""
    full = [c for c, (n, _) in per_contract.items() if n >= full_days]
    if not full:
        return "SIN DATOS", {}
    wins = sum(1 for c in full if per_contract[c][1] > 0)
    need = math.ceil(2 * len(full) / 3)
    burns = sum(1 for c in full if burned.get(c))
    ok = dict(total=total > 0, contratos=wins >= need, quemas=burns <= max_burn, wins=wins, need=need, full=len(full), burns=burns)
    return ("CONFIRMA" if ok["total"] and ok["contratos"] and ok["quemas"] else "NO SE CONFIRMA"), ok


def start_days(acct, seq):
    """La cuenta empezando en cada día de la secuencia (hasta el final): {PASA, QUEMADA, SIN_TERMINAR} y, agregado después del
    primer resultado (06/12 19:43, solo descriptivo), los días hasta pasar o quemar."""
    c = collections.Counter()
    c["dias_pasa"], c["dias_quema"] = [], []
    for i in range(len(seq)):
        r = bt.run_account(acct, seq[i:])
        c[r["result"]] += 1
        if r["result"] == "PASA":
            c["dias_pasa"].append(r["day"])
        elif r["result"] == "QUEMADA":
            c["dias_quema"].append(r["day"])
    return c


PROTECT = 1.2                          # bot 0.6.0: no abre si (saldo - límite de pérdida) < riesgo del plan x 1,2


def run_protected(acct, days, margin=PROTECT):
    """run_account con la protección de entrada del bot 0.6.0 (agregado el 06/12/2026 después del resultado; solo descriptivo): una
    operación no se abre si el margen al límite de pérdida del día es menor que riesgo x margin. Sin operar, el saldo y el límite no
    cambian: la cuenta queda FRENADA (lo devuelve en el primer día en que no puede abrir y ya no podrá)."""
    start = acct["start"]
    balance, max_close, best_day = start, start, 0.0
    trades = blocked = 0
    need = acct["risk"] * margin
    for i, day in enumerate(days):
        hi = min(max(max_close, start), acct["trail_lock"])
        mll = hi - acct["mll"]
        pnl = 0.0
        if day is not None:
            if balance - mll < need:
                blocked += 1
                return dict(result="FRENADA", day=i + 1, trades=trades, balance=balance, blocked=blocked)
            trades += 1
            net, worst = day
            dll_level = balance - acct["dll"] if acct["dll"] > 0 else float("-inf")
            if balance + worst <= max(mll, dll_level):
                if mll >= dll_level:
                    return dict(result="QUEMADA", day=i + 1, trades=trades, balance=balance + worst, blocked=blocked)
                net = -acct["dll"]
            pnl = net
            balance += pnl
        max_close = max(max_close, balance)
        best_day = max(best_day, pnl)
        profit = balance - start
        if profit >= acct["target"] and best_day <= acct["consistency"] * profit + 1e-9:
            return dict(result="PASA", day=i + 1, trades=trades, balance=balance, blocked=blocked)
    return dict(result="SIN_TERMINAR", day=len(days), trades=trades, balance=balance, blocked=blocked)


def drawdown(trades):
    """Peor caída del acumulado (USD) y peor racha de pérdidas seguidas (cantidad y USD), en orden de fecha."""
    cum = peak = 0.0
    dd = 0.0
    run = run_usd = worst_run = 0
    worst_usd = 0.0
    for t in trades:
        cum += t[3]["net"]
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
        if t[3]["net"] < 0:
            run += 1
            run_usd += t[3]["net"]
            if run_usd < worst_usd:
                worst_usd, worst_run = run_usd, run
        else:
            run, run_usd = 0, 0.0
    return dd, worst_run, worst_usd


# ---------------------------------------------------------------- calibración en días conocidos
def run_calibration(argv, say):
    hist_path = argv[argv.index("--historia") + 1]
    ops = argv[argv.index("--operaciones") + 1]
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    contracts, dailies, errors, front = nm.load_all(db)
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    sec = {}
    with open(ops, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] == "E2S-v1" and r["cuenta"] == "50K":
                sec[r["fecha"]] = r
    days = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos") and d >= mm.FIRST_SEEN_BARR and d <= "2026-11-25")
    tot = collections.Counter()
    usd_s = usd_m = 0.0
    rows = []
    for d in days:
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        rp = rth.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or fase_b.other_contract(rth[d], rp):
            continue
        got, why = mm.evaluable(contracts, dailies, front, date.fromisoformat(d))
        if got is None or got[0] != rth[d].get("contrato"):
            tot["dia_sin_minutos_utilizables"] += 1
            continue
        tot["dias"] += 1
        c, s, sp = got
        sig, w, tr = day_trades(s, sp, accts=(ACCT50,))
        srow = sec.get(d)
        s_trade = srow is not None and srow["plantilla"] not in ("", "-")
        m_trade = sig is not None and tr.get(("50K", "PESIMISTA")) is not None
        if srow is None and sig is None:
            tot["ninguna_señal_en_los_dos"] += 1
            continue
        if srow is not None and sig is not None:
            same = srow["lado"] == sig["side"] and srow["entrada_ny"][:16] == sig["entry_ny"][:16]
            tot["señal_en_los_dos"] += 1
            tot["misma_señal_lado_y_minuto"] += same
            if not same:
                rows.append(f"   {d}: segundos {srow['lado']} {srow['entrada_ny'][11:19]} | minutos {sig['side']} {sig['entry_ny'][11:16]}")
        elif srow is not None:
            tot["señal_solo_con_segundos"] += 1
            rows.append(f"   {d}: señal solo con segundos ({srow['lado']} {srow['entrada_ny'][11:19]}); con minutos: {w}")
        else:
            tot["señal_solo_con_minutos"] += 1
            rows.append(f"   {d}: señal solo con minutos ({sig['side']} {sig['entry_ny'][11:16]})")
        if s_trade and m_trade:
            tot["operada_en_los_dos"] += 1
            usd_s += float(srow["usd_neto"])
            for sim in SIMULATORS:
                t = tr[("50K", sim)]
                tot[f"{sim}|misma_plantilla"] += t["tpl"].name == srow["plantilla"]
                tot[f"{sim}|mismo_motivo"] += t["r"]["reason"] == srow["motivo"]
                tot[f"{sim}|mismo_usd"] += abs(t["net"] - float(srow["usd_neto"])) < 0.005
                tot[f"{sim}|usd"] += t["net"]
                tot[f"{sim}|abs_dif"] += abs(t["net"] - float(srow["usd_neto"]))
                if t["r"]["reason"] != srow["motivo"]:
                    tot[f"{sim}|motivo {srow['motivo']} -> {t['r']['reason']}"] += 1
    say(f"Días conocidos (CAND-v1, del {mm.FIRST_SEEN_BARR} al 25/11/2026) evaluables también con minutos: {tot['dias']} | sin minutos utilizables: "
        f"{tot['dia_sin_minutos_utilizables']}")
    say(f"Señales: en los dos {tot['señal_en_los_dos']} (mismo lado y minuto de entrada {tot['misma_señal_lado_y_minuto']}) | solo con segundos "
        f"{tot['señal_solo_con_segundos']} | solo con minutos {tot['señal_solo_con_minutos']} | ninguna en los dos {tot['ninguna_señal_en_los_dos']}")
    n = tot["operada_en_los_dos"]
    say(f"Operadas en los dos (plantillas 250/350): {n} | USD con segundos (la referencia): {usd_s:+.2f}")
    for sim in SIMULATORS:
        u = tot[f"{sim}|usd"]
        say(f"   {sim:9}: misma plantilla {tot[f'{sim}|misma_plantilla']} | mismo motivo de salida {tot[f'{sim}|mismo_motivo']} | mismo USD {tot[f'{sim}|mismo_usd']} | "
            f"USD {u:+.2f} | sesgo {u - usd_s:+.2f} ({(u - usd_s) / n if n else 0:+.2f} por operación) | error medio por operación {tot[f'{sim}|abs_dif'] / n if n else 0:.2f}")
        for k in sorted(x for x in tot if x.startswith(sim + "|motivo ")):
            say(f"      {k.split('|')[1]}: {tot[k]}")
    say("Diferencias de señal, día por día:")
    for r in rows:
        say(r)
    return 0


# ---------------------------------------------------------------- prueba ciega
def run_study(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    contracts, dailies, errors, front = nm.load_all(db)
    days, why_t, sigs, why_s = [], collections.Counter(), {}, collections.Counter()
    for td in mm.all_days(contracts, front, last=TEST_LAST):
        got, why = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            why_t[why] += 1
            continue
        c, s, sp = got
        sig, w, tr = day_trades(s, sp)
        days.append((td, c))
        why_s[w] += 1
        if sig is not None:
            sigs[td] = (sig, tr)
    cs = sorted({c for _, c in days}, key=lambda c: min(td for td, x in days if x == c))
    say(f"Días de prueba evaluables: {len(days)} ({days[0][0]} a {days[-1][0]}) | no evaluables: " + ", ".join(f"{a} {b}" for a, b in sorted(why_t.items())))
    say("Señal E2S por día: " + ", ".join(f"{a} {b}" for a, b in sorted(why_s.items())))
    out = {}
    blocks = [(ACCT50, "CAMINO", "1) PLANTILLAS 250/350 EN LA 50K, simulador CAMINO (decide)"),
              (ACCT50, "PESIMISTA", "3) PLANTILLAS 250/350 EN LA 50K, simulador PESIMISTA (cota de abajo; descriptivo)"),
              (ACCT25, "CAMINO", "4) PLANTILLAS 125/175 EN LA 25K, simulador CAMINO (descriptivo)")]
    for acct, sim, title in blocks:
        name = acct["name"]
        key = (name, sim)
        seq = [None if td not in sigs or sigs[td][1].get(key) is None else (sigs[td][1][key]["net"], sigs[td][1][key]["worst"]) for td, _ in days]
        trades = [(td, c, sigs[td][0], sigs[td][1][key]) for td, c in days if td in sigs and sigs[td][1].get(key) is not None]
        skipped = sum(1 for td, _ in days if td in sigs and sigs[td][1].get(key) is None)
        total = sum(t[3]["net"] for t in trades)
        per, burned = {}, {}
        say("")
        say(f"{title}: {len(trades)} operaciones | sin operar porque la estructura supera el stop más amplio: {skipped}")
        say(f"   {'contrato':10} {'días':>4} {'oper.':>5} {'ganan':>9} {'neto USD':>10}  50K/25K desde su primer día        salidas")
        for c in cs:
            cd = [td for td, x in days if x == c]
            sub = [t for t in trades if t[1] == c]
            net = sum(t[3]["net"] for t in sub)
            wins = sum(1 for t in sub if t[3]["net"] > 0)
            acc = bt.run_account(acct, [seq[i] for i, (td, x) in enumerate(days) if x == c])
            per[c], burned[c] = (len(cd), net), acc["result"] == "QUEMADA"
            reasons = collections.Counter(t[3]["r"]["reason"] for t in sub)
            say(f"   {c:10} {len(cd):4d} {len(sub):5d} {wins:4d} ({wins / len(sub) if sub else 0:3.0%}) {net:+10.2f}  {acc['result']:12} día {acc['day']:3d} "
                f"saldo {acc['balance']:9.2f}  " + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())))
        wins = sum(1 for t in trades if t[3]["net"] > 0)
        reasons = collections.Counter(t[3]["r"]["reason"] for t in trades)
        amb = sum(1 for t in trades if t[3]["r"]["ambiguous"])
        say(f"   {'TOTAL':10} {len(days):4d} {len(trades):5d} {wins:4d} ({wins / len(trades) if trades else 0:3.0%}) {total:+10.2f}  "
            + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())) + f" | salidas con orden desconocido dentro del minuto (en contra): {amb}")
        for y in sorted({td.year for td, _ in days}):
            sub = [t for t in trades if t[0].year == y]
            say(f"   año {y}: {len(sub)} operaciones, neto {sum(t[3]['net'] for t in sub):+.2f}")
        st = start_days(acct, seq)
        med = lambda xs: sorted(xs)[len(xs) // 2] if xs else "-"
        say(f"   {name} empezando en cada uno de los {len(seq)} días (hasta el final de la prueba): pasa {st['PASA']} | quema {st['QUEMADA']} | sin terminar "
            f"{st['SIN_TERMINAR']} | días hábiles hasta pasar: mediana {med(st['dias_pasa'])} | hasta quemar: mediana {med(st['dias_quema'])}")
        dd, wr, wu = drawdown(trades)
        say(f"   Peor caída del acumulado: {dd:+.2f} | peor racha de pérdidas seguidas: {wr} operaciones, {wu:+.2f}")
        pc = collections.Counter()
        pdays = collections.defaultdict(list)
        for i in range(len(seq)):
            r = run_protected(acct, seq[i:])
            pc[r["result"]] += 1
            pdays[r["result"]].append(r["day"])
        say(f"   CON LA PROTECCIÓN DEL BOT 0.6.0 (no abre si el margen al límite < {acct['risk'] * PROTECT:.0f}; agregado después del resultado, "
            f"descriptivo): empezando en cada día pasa {pc['PASA']} | se quema {pc['QUEMADA']} | queda frenada {pc['FRENADA']} | sin terminar "
            f"{pc['SIN_TERMINAR']} | días hábiles hasta pasar: mediana {med(pdays['PASA'])} | hasta frenarse: mediana {med(pdays['FRENADA'])}")
        firsts = [run_protected(acct, [seq[i] for i, (td, x) in enumerate(days) if x == c]) for c in cs]
        say("   Con la protección, desde el primer día de cada contrato: " + ", ".join(f"{c[4:]} {f['result']}" for c, f in zip(cs, firsts)))
        if trades:
            rng = random.Random(24680)
            ge = 0
            for _ in range(CONTROL_REPS):
                pick = sum((t[3]["net"] if rng.random() < 0.5 else t[3]["mnet"]) for t in trades)
                ge += pick >= total - 1e-9
            say(f"   Control con dirección al azar ({CONTROL_REPS} repeticiones): fracción con total >= real {ge / CONTROL_REPS:.3f}")
        out[key] = dict(total=total, per=per, burned=burned, trades=trades, n=len(trades))
        if key == ("50K", "CAMINO"):
            adj = total - BIAS_PER_TRADE * len(trades)
            verdict, ok = decide(adj, per, burned)
            say("")
            say(f"2) DECISIÓN (ficha): {verdict}   [total menos el sesgo calibrado ({BIAS_PER_TRADE:.2f} por operación) > 0: "
                f"{'sí' if ok.get('total') else 'no'} ({total:+.2f} - {BIAS_PER_TRADE * len(trades):.2f} = {adj:+.2f}) | gana en al menos 2/3 de los "
                f"contratos completos (>= {FULL_DAYS} días): {ok.get('wins')} de {ok.get('full')} (hacen falta {ok.get('need')}) | la 50K desde el primer "
                f"día de cada contrato completo se quema en {ok.get('burns')} (máximo {MAX_BURN})]")
            out["verdict"] = verdict
    with open(os.path.join(out_dir, "e2s_minutos_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "cuenta", "simulador", "fecha", "contrato", "lado", "entrada_ny", "entrada", "riesgo_ticks", "plantilla", "cantidad",
                    "salida_ny", "salida", "motivo", "orden_desconocido", "ticks_por_contrato", "usd_neto", "peor_usd", "usd_espejo"])
        for acct, sim, _ in blocks:
            for td, c, sig, t in out[(acct["name"], sim)]["trades"]:
                r = t["r"]
                w.writerow([VERSION, acct["name"], sim, td.isoformat(), c, sig["side"], sig["entry_ny"], f"{sig['entry'] * 0.25:.2f}", sig["risk"],
                            t["tpl"].name, t["tpl"].qty, r["ny"], f"{r['exit'] * 0.25:.2f}", r["reason"], int(bool(r["ambiguous"])), r["ticks"],
                            f"{t['net']:.2f}", f"{t['worst']:.2f}", f"{t['mnet']:.2f}"])
    return out.get("verdict", "SIN DATOS")


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    def mb(m, o, h, l, c):
        b = nm.MBar()
        b.s, b.m, b.end_s, b.o, b.h, b.l, b.c, b.v = m * 60, m, m * 60 + 60, o, h, l, c, 1
        b.ny = f"2024-03-07 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}:00"
        return b

    def sess(bars):
        x = nm.Session("MNQ_JUN24", date(2024, 3, 7))
        x.rth = bars
        return x

    # ayer: máximo 1100, mínimo 900, rango de cada minuto 40 ticks -> U = 40, 2U = 80, estructura 82 -> Only50K x5 (stop 100)
    prev = sess([mb(k, 1000, 1100 if k == 10 else 1020, 900 if k == 20 else 980, 1000) for k in range(390)])
    up = [mb(0, 1050, 1060, 1040, 1055), mb(1, 1055, 1102, 1050, 1100)] + [mb(k, 1100 + 10 * (k - 1), 1112 + 10 * (k - 1), 1098 + 10 * (k - 1), 1110 + 10 * (k - 1)) for k in range(2, 40)]
    sig, why, tr = day_trades(sess(up), prev)
    check(why == "evento" and sig["side"] == "COMPRA" and sig["entry"] == 1102 and sig["risk"] == 82 and sig["entry_ny"].endswith("09:31:00"),
          "rompe el máximo de ayer en la barra 09:31: compra a 1100 + 1 + 1 = 1102, estructura 2U + 2 = 82")
    for sim in SIMULATORS:
        t = tr[("50K", sim)]
        check(t["tpl"].name == "Only50K x5" and t["r"]["reason"] == "OBJETIVO" and t["r"]["ticks"] == 140 and abs(t["net"] - (140 * 0.5 * 5 - 5)) < 1e-9,
              f"50K ({sim}): Only50K x5; sube de a 10 ticks por minuto -> objetivo de 140 ticks; neto 350 - 5 de comisión")
    check(tr[("25K", "CAMINO")]["tpl"].name == "Only25K x2", "25K: la estructura de 82 entra en Only25K x2 (stop 125)")
    # camino probable dentro de la barra
    pts, seq = path_points(mb(3, 100, 110, 95, 108))
    check(seq == (100, 95, 110, 108) and [p.c for p in pts] == [100, 95, 110, 108] and pts[-1].end_s == 240 and pts[0].end_s < 240,
          "barra que cierra arriba: apertura -> mínimo -> máximo -> cierre; solo el cierre termina al final del minuto")
    check(path_points(mb(3, 100, 110, 95, 97))[1] == (100, 110, 95, 97), "barra que cierra abajo: apertura -> máximo -> mínimo -> cierre")
    both = [mb(0, 1000, 1010, 990, 1000), mb(1, 1000, 1101, 899, 1000)]
    check(day_trades(sess(both), prev)[1] == "dos_lados_en_el_mismo_minuto", "los dos lados en la misma barra: sin señal")
    out_open = [mb(0, 1101, 1120, 1095, 1110), mb(1, 1110, 1112, 1100, 1105)]
    check(day_trades(sess(out_open), prev)[1] == "sin_evento", "abre arriba del máximo: ese lado no cuenta; sin romper el mínimo no hay señal")
    amb = [mb(0, 1050, 1060, 1040, 1055), mb(1, 1055, 1102, 1050, 1100), mb(2, 1100, 1300, 1000, 1150)]
    tr = day_trades(sess(amb), prev)[2]
    t = tr[("50K", "PESIMISTA")]
    check(t["r"]["reason"] == "STOP" and t["r"]["ambiguous"], "PESIMISTA: una barra que toca stop y objetivo sale por stop y queda marcada")
    check(tr[("50K", "CAMINO")]["r"]["reason"] == "STOP", "CAMINO: la barra cierra arriba -> primero el mínimo (1000, stop 1002) -> STOP")
    amb2 = [mb(0, 1050, 1060, 1040, 1055), mb(1, 1055, 1102, 1050, 1100), mb(2, 1100, 1300, 1000, 1050)]
    check(day_trades(sess(amb2), prev)[2][("50K", "CAMINO")]["r"]["reason"] == "OBJETIVO",
          "CAMINO: la misma barra cerrando abajo -> primero el máximo (1300) -> OBJETIVO")
    fill = [mb(0, 1050, 1060, 1040, 1055), mb(1, 1055, 1250, 1000, 1100), mb(2, 1100, 1110, 1095, 1105)]
    tr = day_trades(sess(fill), prev)[2]
    check(tr[("50K", "PESIMISTA")]["r"]["reason"] == "STOP", "PESIMISTA: en la barra de la entrada solo se mira el stop")
    check(tr[("50K", "CAMINO")]["r"]["reason"] == "OBJETIVO",
          "CAMINO: barra de entrada que cierra arriba: apertura -> mínimo (1000, antes de romper) -> máximo (rompe y llega al objetivo 1242)")
    # decisión
    per = {f"C{k}": (60, 100.0 if k < 8 else -50.0) for k in range(12)}
    check(decide(450.0, per, {})[0] == "CONFIRMA", "12 contratos, 8 ganan, total > 0, sin quemas -> CONFIRMA")
    per7 = {f"C{k}": (60, 100.0 if k < 7 else -10.0) for k in range(12)}
    check(decide(650.0, per7, {})[0] == "NO SE CONFIRMA", "7 de 12 contratos ganando no alcanza (hacen falta 8)")
    check(decide(-1.0, per, {})[0] == "NO SE CONFIRMA", "total negativo -> NO SE CONFIRMA")
    check(decide(450.0, per, {"C0": True, "C1": True})[0] == "CONFIRMA" and decide(450.0, per, {"C0": True, "C1": True, "C2": True})[0] == "NO SE CONFIRMA",
          "quemas: 2 se toleran, 3 no")
    per_small = dict(per, X=(10, -1000.0))
    check(decide(450.0, per_small, {"X": True})[1]["full"] == 12, "un contrato con menos de 40 días no cuenta para la regla por contrato")
    check(decide(0.0, {}, {})[0] == "SIN DATOS", "sin contratos completos: SIN DATOS")
    check(decide(450.0, per, {}, max_burn=-1)[0] == "NO SE CONFIRMA", "CONTROL NEGATIVO: con quemas máximas -1 nunca confirma")
    # cuenta desde cada día
    seq = [(400.0, -50.0)] * 10
    st = start_days(ACCT50, seq)
    check(st["PASA"] + st["QUEMADA"] + st["SIN_TERMINAR"] == 10 and st["QUEMADA"] == 0, "cuenta desde cada día: 10 inicios, ninguno quemado")
    check(TEST_LAST == mm.TEST_LAST < mm.FIRST_SEEN_BARR, "los días de prueba terminan antes de los días de CAND-v1")
    # protección del bot 0.6.0 (50K: límite 48.000, hace falta margen 300)
    lose = (-253.0, -253.0)
    r = run_protected(ACCT50, [lose] * 7 + [(345.0, -10.0)])
    check(r["result"] == "FRENADA" and r["day"] == 8 and r["balance"] == 48229.0 and r["trades"] == 7,
          "siete pérdidas de 253: 48.229, margen 229 < 300 -> al día 8 no abre y queda FRENADA")
    check(bt.run_account(ACCT50, [lose] * 8)["result"] == "QUEMADA", "sin protección, la octava pérdida quema la 50K (48.229 - 253 <= 48.000)")
    half = (-850.0, -850.0)
    r = run_protected(ACCT50, [half, half, lose])
    check(r["result"] == "SIN_TERMINAR" and r["trades"] == 3 and r["balance"] == 48047.0, "48.300: margen 300 justo alcanza -> abre")
    check(run_protected(ACCT50, [half, (-851.0, -851.0), lose]) == dict(result="FRENADA", day=3, trades=2, balance=48299.0, blocked=1),
          "48.299: margen 299 no alcanza -> no abre y queda FRENADA ese día")
    check(run_protected(ACCT50, [half, (-851.0, -851.0), lose], margin=0.0)["result"] != "FRENADA", "CONTROL NEGATIVO: sin protección no se frena")
    check(run_protected(ACCT25, [(-125.0, -125.0)] * 7 + [lose])["result"] == "FRENADA", "25K: margen mínimo 150")
    print(f"AUTOPRUEBA e2s_minutos ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv or "--self-test" in argv:
        return 1 if self_test() else 0
    if "--historia" not in argv:
        print(__doc__)
        return 2
    conf._low_priority()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.dirname(argv[argv.index("--historia") + 1])
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    t = datetime.now()
    if "--calibracion" in argv:
        say(f"E2S EN MINUTOS {VERSION} — CALIBRACIÓN en días ya medidos con segundos (no toca los días de prueba)   e2s_minutos.py {t:%Y-%m-%d %H:%M:%S}")
        rc = run_calibration(argv, say)
        name = "e2s_minutos_calibracion.txt"
    else:
        say(f"E2S EN MINUTOS {VERSION} — prueba ciega en años que ningún estudio vio   e2s_minutos.py {t:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        say("Ficha fijada antes de calcular resultados en estos días: README, «E2S en minutos — E2S-M-v1». No envía órdenes ni toca el bot.")
        verdict = run_study(argv, say, out_dir)
        say("")
        say(f"VEREDICTO (ficha): {verdict}")
        rc = 0
        name = "e2s_minutos_resultados.txt"
    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
