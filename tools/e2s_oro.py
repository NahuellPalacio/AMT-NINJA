"""E2S EN EL ORO, DE NOCHE (E2S-ORO-v1) — prueba ciega de E2S-v1 en el GC/MGC entre las 20:30 y las 23:00 hora argentina.
Ficha: evidencia/e2s_oro_ficha.md, congelada el 2026-12-08 14:05:42 -0300 antes de escribir este código
(sha256 54f87e5ea4462855605e2127d4a6d691ba4f8a69b3c1891d70a1397fd6881001, en evidencia/e2s_oro_ficha.sha256.txt).
NO envía órdenes, NO toca el bot ni NinjaTrader: lee las barras de minuto de la base de NinjaTrader (solo lectura).

Es el MISMO código de E2S-v1 (CAND-v1 / E2S-M-v1): estudios.e2_side, candidatos.first_event / make_signal, fase_b.unit_ticks,
backtest_lucid.templates_for / choose_template / simulate_atm / usd_result / run_account y los simuladores CAMINO y PESIMISTA de
e2s_minutos.py. Cambian solo las constantes del oro (use_gold_constants): la ventana empieza en el segundo 0 = 20:30 hora argentina,
las entradas valen hasta las 22:30 (segundo 7.200), la salida por tiempo es al cierre del minuto que termina a las 22:55 (minuto 145)
y el tick vale USD 1 por contrato (MGC). La única función propia de la señal (gold_signal) es e2s_signal con el segundo del evento
tomado de la barra en vez de la hora de Nueva York (la ventana no empieza a las 09:30): la autoprueba comprueba que da lo mismo que
candidatos.e2s_signal en barras de MNQ.

Uso (python -I -X utf8):
  e2s_oro.py --autoprueba                 escenarios SINTÉTICOS (antes de correr la prueba)
  e2s_oro.py [--db <db>] [--salida <dir>] la prueba ciega -> e2s_oro_resultados.txt y e2s_oro_operaciones.csv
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
import candidatos as cand  # noqa: E402
import e2s_minutos as em  # noqa: E402
import estudios  # noqa: E402
import fase_b  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import setups  # noqa: E402

VERSION = "E2S-ORO-v1"
FICHA_SHA256 = "54f87e5ea4462855605e2127d4a6d691ba4f8a69b3c1891d70a1397fd6881001"
TICK = 0.10                          # GC y MGC
USD_PER_TICK_MGC = 1.0               # MGC: 10 onzas x 0,10
WIN_START_MIN = 20 * 60 + 30         # 20:30 hora argentina (UTC-3)
WIN_LEN_MIN = 150                    # hasta las 22:59 inclusive
ENTRY_LAST_S = 120 * 60              # 22:30: entradas con inicio antes de esta hora
EXIT_END_MIN = 145                   # 22:55: salida por tiempo al cierre de ese minuto
REF_START_NY_MIN = 8 * 60 + 20       # sesión de día de COMEX 08:20-13:29 de Nueva York
REF_LEN_MIN = 310
REF_MIN_BARS = 279                   # 90 % de 310
WIN_MIN_BARS = 120                   # 80 % de 150
COMMISSION = 1.00
COMMISSION_ALT = 1.50                # descriptivo
BIAS_PER_TRADE = 6.50                # sesgo CAMINO calibrado en MNQ (06/12/2026), mismo plan en dólares
FULL_NIGHTS = 40
MIN_TRADES, MIN_QUARTERS = 30, 6
LAST_NIGHT = date(2026, 12, 7)
NIGHT_WEEKDAYS = (6, 0, 1, 2, 3)     # domingo a jueves
SIMULATORS = ("CAMINO", "PESIMISTA")


def use_gold_constants():
    """Las constantes del oro en los módulos de E2S (el resto del código no cambia)."""
    estudios.E2_LAST_S = ENTRY_LAST_S
    estudios.EXIT_S = EXIT_END_MIN * 60
    cand.EXIT_S = EXIT_END_MIN * 60
    fase_b.EXIT_END = EXIT_END_MIN
    bt.EXIT_END = EXIT_END_MIN
    setups.EXIT_END = EXIT_END_MIN
    bt.USD_PER_TICK = USD_PER_TICK_MGC


def accounts():
    a50, a25 = dict(bt.ACCOUNTS[0]), dict(bt.ACCOUNTS[1])
    a50["prefix"], a25["prefix"] = "MGC50K", "MGC25K"
    return a50, a25


# ---------------------------------------------------------------- señal
def gold_signal(win, ref_high, ref_low, u):
    """candidatos.e2s_signal con el segundo del evento tomado de la barra (b.s) en vez de segundos.rth_second(hora NY)."""
    by_ny = {b.ny: b.s for b in win}
    cands = []
    for dd, lvl in ((+1, ref_high), (-1, ref_low)):
        ev, _ = estudios.e2_side(win, lvl, dd, u)
        if ev:
            cands.append(dict(s=by_ny[ev["evento_ny"]], level=lvl, d=dd, study=ev["resultado"]))
    ev, why = cand.first_event(cands)
    if ev is None:
        return None, why
    two_u = fase_b.scaled(u, cand.RACE_U)
    d, lvl = ev["d"], ev["level"]
    return cand.make_signal(VERSION, win, ev["s"], d, lvl + d * (1 + cand.SLIP), lvl - d * two_u, lvl + d * two_u, ev["s"] + cand.RACE_S,
                            True, note=f"{'máximo' if d > 0 else 'mínimo'} de la sesión de día; estudio {ev['study']}"), "evento"


def night_trades(win, ref, accts, commission=COMMISSION, sims=SIMULATORS):
    """(señal o None, motivo, {(cuenta, simulador): operación o None}) de una noche."""
    u = fase_b.unit_ticks(ref)
    hi, lo = max(b.h for b in ref), min(b.l for b in ref)
    sig, why = gold_signal(win, hi, lo, u)
    out = {}
    if sig is None:
        return None, why, out
    for acct in accts:
        tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
        for sim in sims:
            if tpl is None:
                out[(acct["name"], sim)] = None
                continue
            r, net, worst, mnet = em.sim_result(sig, tpl, commission, sim)
            alt, _, _ = bt.usd_result(r, tpl, COMMISSION_ALT)
            out[(acct["name"], sim)] = dict(tpl=tpl, r=r, net=net, worst=worst, mnet=mnet, net_alt=alt)
    return sig, "evento", out


# ---------------------------------------------------------------- datos
def ref_date_for(night):
    """Día hábil más reciente igual o anterior a la noche (domingo -> viernes)."""
    d = night
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def load_gold(db_root):
    """{contrato: (ref {fecha NY: [barras]}, win {fecha AR: [barras]}, ref_vol {fecha: vol}, fechas malas)}, errores."""
    out, errors = {}, []
    for folder in sorted(glob.glob(os.path.join(db_root, "minute", "GC *"))):
        c = os.path.basename(folder)
        ref, win, vol, bad = collections.defaultdict(list), collections.defaultdict(list), collections.Counter(), set()
        for path in sorted(glob.glob(os.path.join(folder, "*.Last.ncd"))):
            try:
                _, bars = nm.read_minutes(path, True)
            except nm.NcdError as e:
                errors.append(f"{c}: {e}")
                loc = datetime.strptime(os.path.basename(path)[:8], "%Y%m%d").date()
                bad.update({loc, loc + timedelta(days=1)})
                continue
            for t, o, h, l, cl, v in bars:
                start_local = nm.EPOCH + timedelta(microseconds=(t - nm.UNIT_MIN) // 10)    # hora argentina (NinjaTrader en UTC-3)
                ny = nm.ny_of_local(t - nm.UNIT_MIN)
                m_ny = ny.hour * 60 + ny.minute
                if REF_START_NY_MIN <= m_ny < REF_START_NY_MIN + REF_LEN_MIN:
                    b = nm.MBar()
                    b.o, b.h, b.l, b.c, b.v = o, h, l, cl, v
                    b.ny = ny.strftime("%Y-%m-%d %H:%M:%S")
                    b.s = (m_ny - REF_START_NY_MIN) * 60
                    b.m, b.end_s = b.s // 60, b.s + 60
                    ref[ny.date()].append(b)
                    vol[ny.date()] += v
                m_ar = start_local.hour * 60 + start_local.minute
                if WIN_START_MIN <= m_ar < WIN_START_MIN + WIN_LEN_MIN:
                    b = nm.MBar()
                    b.o, b.h, b.l, b.c, b.v = o, h, l, cl, v
                    b.ny = start_local.strftime("%Y-%m-%d %H:%M:%S")      # en la ventana: hora ARGENTINA
                    b.s = (m_ar - WIN_START_MIN) * 60
                    b.m, b.end_s = b.s // 60, b.s + 60
                    win[start_local.date()].append(b)
        for dct in (ref, win):
            for k in dct:
                dct[k].sort(key=lambda b: b.s)
        out[c] = (ref, win, vol, bad)
    return out, errors


def evaluable_nights(data, last=LAST_NIGHT):
    """[(noche, contrato, ventana, referencia)] y motivos de las noches que no cuentan."""
    first = None
    for c, (ref, win, vol, bad) in data.items():
        for d in win:
            first = d if first is None or d < first else first
    nights, why = [], collections.Counter()
    if first is None:
        return nights, why
    d = first
    while d <= last:
        if d.weekday() in NIGHT_WEEKDAYS:
            r = ref_date_for(d)
            best = None
            for c, (ref, win, vol, bad) in data.items():
                if r in ref and (best is None or vol[r] > data[best][2][r]):
                    best = c
            if best is None:
                why["sin_sesion_de_referencia"] += 1
            else:
                ref, win, vol, bad = data[best]
                if r in bad or d in bad:
                    why["archivo_de_minutos_ilegible"] += 1
                elif len(ref[r]) < REF_MIN_BARS:
                    why["sesion_de_referencia_incompleta"] += 1
                elif len(win.get(d, [])) < WIN_MIN_BARS:
                    why["ventana_incompleta"] += 1
                else:
                    nights.append((d, best, win[d], ref[r]))
                    why["evaluable"] += 1
        d += timedelta(days=1)
    return nights, why


# ---------------------------------------------------------------- decisión
def quarter_of(d):
    return f"{d.year}-T{(d.month - 1) // 3 + 1}"


def decide(n_trades, total, per_q, burned_q):
    """per_q: {trimestre: (noches evaluables, neto)}; burned_q: {trimestre: True/False}. (veredicto, detalle)."""
    full = [q for q, (n, _) in per_q.items() if n >= FULL_NIGHTS]
    if n_trades < MIN_TRADES or len(full) < MIN_QUARTERS:
        return "MUESTRA INSUFICIENTE", dict(trades=n_trades, full=len(full))
    adj = total - BIAS_PER_TRADE * n_trades
    wins = sum(1 for q in full if per_q[q][1] > 0)
    need = math.ceil(2 * len(full) / 3)
    burns = sum(1 for q in full if burned_q.get(q))
    max_burn = (2 * len(full)) // 12
    ok = dict(a=adj > 0, b=wins >= need, c=burns <= max_burn, adj=adj, wins=wins, need=need, full=len(full), burns=burns, max_burn=max_burn,
              trades=n_trades)
    return ("CONFIRMA" if ok["a"] and ok["b"] and ok["c"] else "NO SE CONFIRMA"), ok


# ---------------------------------------------------------------- estudio
def run_study(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    use_gold_constants()
    a50, a25 = accounts()
    data, errors = load_gold(db)
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · contratos GC leídos: {len(data)} · archivos ilegibles (sus noches no cuentan): {len(errors)}")
    for e in errors:
        say("   " + e)
    nights, why_n = evaluable_nights(data)
    say(f"Noches de domingo a jueves hasta el {LAST_NIGHT}: " + ", ".join(f"{a} {b}" for a, b in sorted(why_n.items())))
    if not nights:
        say("Sin noches evaluables.")
        return "SIN DATOS"
    say(f"Noches evaluables: {len(nights)} ({nights[0][0]} a {nights[-1][0]}), contratos {len({c for _, c, _, _ in nights})}")
    sigs, why_s = {}, collections.Counter()
    for d, c, win, ref in nights:
        sig, w, tr = night_trades(win, ref, (a50, a25))
        why_s[w] += 1
        if sig is not None:
            sigs[d] = (sig, tr, c)
    say("Señal por noche: " + ", ".join(f"{a} {b}" for a, b in sorted(why_s.items())))
    days = [d for d, _, _, _ in nights]
    quarters = sorted({quarter_of(d) for d in days})
    blocks = [(a50, "CAMINO", "1) PLAN 50K 250/350 (2/5/10 MGC), simulador CAMINO (decide)"),
              (a50, "PESIMISTA", "3) PLAN 50K 250/350, simulador PESIMISTA (cota de abajo; descriptivo)"),
              (a25, "CAMINO", "4) PLAN 25K 125/175 (1/2/5 MGC), simulador CAMINO (descriptivo)")]
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else "-"
    verdict = "SIN DATOS"
    rows_csv = []
    for acct, sim, title in blocks:
        key = (acct["name"], sim)
        seq = [None if d not in sigs or sigs[d][1].get(key) is None else (sigs[d][1][key]["net"], sigs[d][1][key]["worst"]) for d in days]
        trades = [(d, sigs[d][2], sigs[d][0], sigs[d][1][key]) for d in days if d in sigs and sigs[d][1].get(key) is not None]
        skipped = sum(1 for d in days if d in sigs and sigs[d][1].get(key) is None)
        total = sum(t[3]["net"] for t in trades)
        say("")
        say(f"{title}: {len(trades)} operaciones | sin operar porque la estructura supera el stop más amplio: {skipped}")
        say(f"   {'trimestre':10} {'noches':>6} {'oper.':>5} {'ganan':>10} {'neto USD':>10}  50K/25K desde su primera noche")
        per_q, burned_q = {}, {}
        for q in quarters:
            qd = [d for d in days if quarter_of(d) == q]
            sub = [t for t in trades if quarter_of(t[0]) == q]
            net = sum(t[3]["net"] for t in sub)
            wins = sum(1 for t in sub if t[3]["net"] > 0)
            acc = bt.run_account(acct, [seq[i] for i, d in enumerate(days) if quarter_of(d) == q])
            per_q[q], burned_q[q] = (len(qd), net), acc["result"] == "QUEMADA"
            full = "" if len(qd) >= FULL_NIGHTS else "  (incompleto)"
            say(f"   {q:10} {len(qd):6d} {len(sub):5d} {wins:4d} ({wins / len(sub) if sub else 0:3.0%}) {net:+10.2f}  {acc['result']:12} saldo {acc['balance']:9.2f}{full}")
        wins = sum(1 for t in trades if t[3]["net"] > 0)
        reasons = collections.Counter(t[3]["r"]["reason"] for t in trades)
        amb = sum(1 for t in trades if t[3]["r"]["ambiguous"])
        say(f"   TOTAL: {len(trades)} operaciones, ganan {wins} ({wins / len(trades) if trades else 0:.0%}), neto {total:+.2f} USD | "
            + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())) + f" | orden desconocido dentro del minuto (en contra): {amb}")
        if trades:
            say(f"   Por operación: {total / len(trades):+.2f} USD | con comisión {COMMISSION_ALT:.2f}: total {sum(t[3]['net_alt'] for t in trades):+.2f}")
            tq = collections.Counter(t[3]["tpl"].name for t in trades)
            say("   Plantillas: " + ", ".join(f"{a} {b}" for a, b in sorted(tq.items())))
        for y in sorted({d.year for d in days}):
            sub = [t for t in trades if t[0].year == y]
            say(f"   año {y}: {len(sub)} operaciones, neto {sum(t[3]['net'] for t in sub):+.2f}")
        st = em.start_days(acct, seq)
        say(f"   {acct['name']} empezando en cada una de las {len(seq)} noches: pasa {st['PASA']} | quema {st['QUEMADA']} | sin terminar {st['SIN_TERMINAR']}"
            f" | noches hasta pasar: mediana {med(st['dias_pasa'])}")
        pc = collections.Counter()
        for i in range(len(seq)):
            pc[em.run_protected(acct, seq[i:])["result"]] += 1
        say(f"   Con la protección del bot (no abre si margen < riesgo x {em.PROTECT}): pasa {pc['PASA']} | quema {pc['QUEMADA']} | frenada {pc['FRENADA']}"
            f" | sin terminar {pc['SIN_TERMINAR']}")
        dd, wr, wu = em.drawdown(trades)
        say(f"   Peor caída del acumulado: {dd:+.2f} | peor racha de pérdidas: {wr} operaciones, {wu:+.2f}")
        if key == (a50["name"], "CAMINO"):
            verdict, ok = decide(len(trades), total, per_q, burned_q)
            say("")
            if verdict == "MUESTRA INSUFICIENTE":
                say(f"2) DECISIÓN (ficha): MUESTRA INSUFICIENTE [operaciones {ok['trades']} (mínimo {MIN_TRADES}) | trimestres completos {ok['full']} (mínimo {MIN_QUARTERS})]")
            else:
                say(f"2) DECISIÓN (ficha): {verdict}   [(a) total − {BIAS_PER_TRADE:.2f} × {ok['trades']} = {ok['adj']:+.2f} > 0: {'sí' if ok['a'] else 'no'} | "
                    f"(b) gana en {ok['wins']} de {ok['full']} trimestres completos (hacen falta {ok['need']}): {'sí' if ok['b'] else 'no'} | "
                    f"(c) la 50K desde la primera noche de cada trimestre completo se quema en {ok['burns']} (máximo {ok['max_burn']}): {'sí' if ok['c'] else 'no'}]")
        for d, c, sig, t in trades:
            r = t["r"]
            rows_csv.append([VERSION, acct["name"], sim, d.isoformat(), c, sig["side"], sig["entry_ny"], f"{sig['entry'] * TICK:.1f}", sig["risk"],
                             t["tpl"].name, t["tpl"].qty, r["ny"], f"{r['exit'] * TICK:.1f}", r["reason"], int(bool(r["ambiguous"])), r["ticks"],
                             f"{t['net']:.2f}", f"{t['worst']:.2f}", f"{t['mnet']:.2f}"])
    with open(os.path.join(out_dir, "e2s_oro_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "cuenta", "simulador", "noche", "contrato", "lado", "entrada_hora_ar", "entrada", "riesgo_ticks", "plantilla",
                    "cantidad", "salida_hora_ar", "salida", "motivo", "orden_desconocido", "ticks_por_contrato", "usd_neto", "peor_usd", "usd_espejo"])
        w.writerows(rows_csv)
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails = []

    def check(cond, name):
        if not cond:
            fails.append(name)

    def mb(s, o, h, l, c, ny):
        b = nm.MBar()
        b.s, b.m, b.end_s, b.o, b.h, b.l, b.c, b.v, b.ny = s, s // 60, s + 60, o, h, l, c, 1, ny
        return b

    # 1) Con las constantes de MNQ, gold_signal da lo mismo que candidatos.e2s_signal en barras de minuto de MNQ (09:30 = segundo 0).
    def mnq_bars(path):
        out = []
        for i, (o, h, l, c) in enumerate(path):
            t = datetime(2026, 3, 2, 9, 30) + timedelta(minutes=i)
            out.append(mb(i * 60, o, h, l, c, t.strftime("%Y-%m-%d %H:%M:%S")))
        return out
    import random
    rng = random.Random(1357)
    same = 0
    for k in range(200):
        px, path = 1000, []
        for i in range(390):
            o = px
            px += rng.choice((-3, -2, -1, 0, 1, 2, 3))
            h, l = max(o, px) + rng.randint(0, 2), min(o, px) - rng.randint(0, 2)
            path.append((o, h, l, px))
        bars = mnq_bars(path)
        hi, lo, u = 1000 + rng.randint(5, 40), 1000 - rng.randint(5, 40), rng.choice((3, 4, 5, 6))
        a, wa = cand.e2s_signal(bars, hi, lo, u)
        b, wb = gold_signal(bars, hi, lo, u)
        if (a is None) == (b is None) and wa == wb and (a is None or (a["entry"], a["direction"], a["entry_s"], a["risk"], a["ticks"]) ==
                                                       (b["entry"], b["direction"], b["entry_s"], b["risk"], b["ticks"])):
            same += 1
    check(same == 200, f"gold_signal = candidatos.e2s_signal en 200 días SINTÉTICOS de MNQ ({same}/200)")

    # 2) Constantes del oro.
    use_gold_constants()
    a50, a25 = accounts()
    t50 = {t.qty: t for t in bt.templates_for(a50)}
    t25 = {t.qty: t for t in bt.templates_for(a25)}
    check((t50[2].stop, t50[2].target, t50[5].stop, t50[10].stop, t50[10].target, t50[10].trigger, t50[10].trail) == (125, 175, 50, 25, 35, 17, 16),
          "plantillas 50K con MGC: stops 125/50/25 ticks, objetivo x10 35, trigger 17, trail 16")
    check((t25[1].stop, t25[1].target, t25[5].stop) == (125, 175, 25), "plantillas 25K con MGC: x1 125/175, x5 stop 25")
    net, worst, comm = bt.usd_result(dict(ticks=10, mae=4), t50[2], 1.0)
    check(abs(net - 18.0) < 1e-9 and abs(worst + 10.0) < 1e-9, "USD con MGC: 10 ticks x 2 contratos x USD 1 - 2 de comisión = 18; peor -4x2-2 = -10")
    check(estudios.E2_LAST_S == 7200 and cand.EXIT_S == 8700 and bt.EXIT_END == 145 and setups.EXIT_END == 145, "horarios del oro: entradas hasta 22:30, salida 22:55")

    # 3) Una noche SINTÉTICA: referencia 1000-1100 (U = 4 ticks), la ventana abre en 1090 y rompe el máximo en el minuto 10.
    ref = [mb(i * 60, 1050, 1052, 1048, 1050, "2026-03-02 08:20:00") for i in range(300)]
    ref[0].h, ref[1].l = 1100, 1000
    u = fase_b.unit_ticks(ref)
    check(u == 4, f"U de la referencia = rango mediano de 1 minuto (4 ticks) [{u}]")

    def night(path):
        out = []
        for i, (o, h, l, c) in enumerate(path):
            t = datetime(2026, 3, 2, 20, 30) + timedelta(minutes=i)
            out.append(mb(i * 60, o, h, l, c, t.strftime("%Y-%m-%d %H:%M:%S")))
        return out
    path = [(1090, 1092, 1089, 1091)] * 10 + [(1095, 1101, 1094, 1100)] + [(1099 + k, 1100 + k, 1099 + k, 1100 + k) for k in range(1, 60)]
    sig, w, tr = night_trades(night(path), ref, (a50, a25), sims=("CAMINO",))
    check(sig is not None and sig["direction"] == 1 and sig["entry"] == 1102 and sig["risk"] == 2 * 4 + 2 and sig["entry_ny"].endswith("20:40:00"),
          "noche SINTÉTICA: compra a 1102 (nivel 1100 + 1 + 1) a las 20:40, estructura 2U + 2 = 10 ticks")
    t = tr[("50K", "CAMINO")]
    check(t["tpl"].qty == 10 and t["r"]["reason"] == "OBJETIVO" and t["r"]["exit"] == 1102 + 35,
          f"noche SINTÉTICA: plantilla x10 (stop 25 >= 10) y sale en el objetivo +35 ticks [{t['tpl'].name} {t['r']['reason']} {t['r']['exit']}]")
    flat = [(1090, 1092, 1089, 1091)] * 10 + [(1095, 1101, 1094, 1100)] + [(1103, 1104, 1102, 1103)] * 139
    sig, w, tr = night_trades(night(flat), ref, (a50,), sims=("CAMINO",))
    r = tr[("50K", "CAMINO")]["r"]
    check(r["reason"] == "TIEMPO" and r["ny"].endswith("22:54:00") and r["exit"] == 1103 - 1,
          f"noche SINTÉTICA plana: sale por tiempo al cierre del minuto que termina a las 22:55, con 1 tick de deslizamiento [{r['reason']} {r['ny']} {r['exit']}]")
    late = [(1090, 1092, 1089, 1091)] * 120 + [(1095, 1101, 1094, 1100)] * 30
    sig, w, tr = night_trades(night(late), ref, (a50,), sims=("CAMINO",))
    check(sig is None and w == "sin_evento", "ruptura a las 22:30 o después: no hay señal")
    outside = [(1105, 1106, 1104, 1105)] * 150
    sig, w, tr = night_trades(night(outside), ref, (a50,), sims=("CAMINO",))
    check(sig is None, "la ventana abre arriba del máximo de referencia: ese lado no cuenta (control negativo)")
    both = [(1050, 1050, 1050, 1050)] * 5 + [(1050, 1101, 999, 1050)] + [(1050, 1050, 1050, 1050)] * 144
    sig, w, tr = night_trades(night(both), ref, (a50,), sims=("CAMINO",))
    check(sig is None and w == "dos_lados_en_el_mismo_segundo", "los dos lados en el mismo minuto: la noche no tiene señal")

    # 4) Noches y referencia.
    check(ref_date_for(date(2026, 12, 6)) == date(2026, 12, 4) and ref_date_for(date(2026, 12, 7)) == date(2026, 12, 7),
          "noche del domingo -> sesión del viernes; lunes -> lunes")
    check(4 not in NIGHT_WEEKDAYS and 5 not in NIGHT_WEEKDAYS and 6 in NIGHT_WEEKDAYS, "viernes y sábado no hay noche; domingo sí")

    def fake_data(ref_n, win_n, bad=()):
        r = collections.defaultdict(list)
        wv = collections.defaultdict(list)
        r[date(2026, 3, 2)] = [mb(i * 60, 1, 1, 1, 1, "x") for i in range(ref_n)]
        wv[date(2026, 3, 2)] = [mb(i * 60, 1, 1, 1, 1, f"y{i}") for i in range(win_n)]
        return {"GC 04-26": (r, wv, collections.Counter({date(2026, 3, 2): 10}), set(bad))}
    n, why = evaluable_nights(fake_data(279, 120), last=date(2026, 3, 2))
    check(len(n) == 1, "referencia 279 minutos y ventana 120: evaluable")
    n, why = evaluable_nights(fake_data(278, 150), last=date(2026, 3, 2))
    check(not n and why["sesion_de_referencia_incompleta"] == 1, "referencia 278 minutos: no evaluable")
    n, why = evaluable_nights(fake_data(310, 119), last=date(2026, 3, 2))
    check(not n and why["ventana_incompleta"] == 1, "ventana 119 minutos: no evaluable")
    n, why = evaluable_nights(fake_data(310, 150, bad=(date(2026, 3, 2),)), last=date(2026, 3, 2))
    check(not n and why["archivo_de_minutos_ilegible"] == 1, "archivo ilegible: no evaluable")

    # 5) Decisión.
    per = {f"Q{i}": (50, 100.0 if i < 8 else -50.0) for i in range(12)}
    v, ok = decide(100, 1000.0, per, {"Q0": True, "Q1": True})
    check(v == "CONFIRMA" and ok["need"] == 8 and ok["max_burn"] == 2, "12 trimestres: gana 8 (hacen falta 8), 2 quemas (máximo 2), total ajustado 350 > 0 -> CONFIRMA")
    v, ok = decide(100, 1000.0, per, {"Q0": True, "Q1": True, "Q2": True})
    check(v == "NO SE CONFIRMA" and not ok["c"], "3 quemas en 12 -> NO SE CONFIRMA")
    v, ok = decide(100, 600.0, per, {})
    check(v == "NO SE CONFIRMA" and not ok["a"], "total 600 - 6,50 x 100 = -50 -> NO SE CONFIRMA")
    per7 = dict(per)
    per7["Q7"] = (50, -1.0)
    v, ok = decide(100, 1000.0, per7, {})
    check(v == "NO SE CONFIRMA" and not ok["b"], "gana en 7 de 12 -> NO SE CONFIRMA")
    v, ok = decide(29, 1000.0, per, {})
    check(v == "MUESTRA INSUFICIENTE", "29 operaciones -> MUESTRA INSUFICIENTE")
    v, ok = decide(100, 1000.0, {f"Q{i}": (50 if i < 5 else 39, 10.0) for i in range(12)}, {})
    check(v == "MUESTRA INSUFICIENTE", "5 trimestres completos -> MUESTRA INSUFICIENTE")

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
    with open(os.path.join(out_dir, "e2s_oro_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if verdict != "SIN DATOS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
