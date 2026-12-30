"""E2S EN LA SESIÓN DE ASIA (E2S-ASIA-v1) — prueba ciega de E2S-v1 en el MNQ entre las 21:00 y las 03:00 hora argentina.
Ficha: evidencia/e2s_asia_ficha.md, congelada el 2026-12-11 19:05:05 -0300 antes de escribir este código
(sha256 9a15e64bf85ac75a7c771b80807f5c823e54fa89b982cf54e31af09ca40d5b49, en evidencia/e2s_asia_ficha.sha256.txt).
NO envía órdenes, NO toca el bot ni NinjaTrader: lee las barras de minuto de la base de NinjaTrader (solo lectura).

Es el MISMO código de E2S-v1 (CAND-v1 / E2S-M-v1 / E2S-ORO-v1): estudios.e2_side, candidatos.first_event / make_signal,
fase_b.unit_ticks, backtest_lucid.templates_for / choose_template / simulate_atm / usd_result / run_account y los simuladores CAMINO y
PESIMISTA de e2s_minutos.py. Cambian solo los horarios (use_asia_constants): la franja empieza en el segundo 0 = 21:00 hora argentina,
las entradas valen hasta las 02:30 (segundo 19.800) y la salida por tiempo es al cierre del minuto que termina a las 02:55 (minuto
355). La única función propia de la señal (asia_signal) es e2s_signal con el segundo del evento tomado de la barra en vez de la hora
de Nueva York: la autoprueba comprueba que da lo mismo que candidatos.e2s_signal en barras de MNQ de día.

Uso (python -I -X utf8):
  e2s_asia.py --autoprueba                 escenarios SINTÉTICOS (antes de correr la prueba)
  e2s_asia.py [--db <db>] [--salida <dir>] la prueba ciega -> e2s_asia_resultados.txt y e2s_asia_operaciones.csv
"""
import collections
import csv
import glob
import math
import os
import random
import struct
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import e2s_minutos as em  # noqa: E402
import estudios  # noqa: E402
import fase_b  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import setups  # noqa: E402

VERSION = "E2S-ASIA-v1"
FICHA_SHA256 = "9a15e64bf85ac75a7c771b80807f5c823e54fa89b982cf54e31af09ca40d5b49"
TICK = 0.25                          # MNQ
WIN_START_MIN = 21 * 60              # 21:00 hora argentina (UTC-3)
WIN_LEN_MIN = 360                    # hasta las 02:59 inclusive
ENTRY_LAST_S = 330 * 60              # 02:30: entradas con inicio antes de esta hora
EXIT_END_MIN = 355                   # 02:55: salida por tiempo al cierre de ese minuto
REF_START_NY_MIN = 9 * 60 + 30       # RTH 09:30-15:59 de Nueva York
REF_LEN_MIN = 390
WIN_MIN_BARS = 324                   # 90 % de 360
COMMISSION = 1.00
COMMISSION_ALT = 1.50                # descriptivo
BIAS = {"25K": 3.25, "50K": 6.50}    # sesgo CAMINO por operación (50K calibrado en NY el 06/12/2026; 25K = la mitad)
FULL_NIGHTS = 40
MIN_TRADES, MIN_QUARTERS = 30, 6
LAST_NIGHT = date(2026, 12, 10)
NIGHT_WEEKDAYS = (6, 0, 1, 2, 3)     # domingo a jueves
SIMULATORS = ("CAMINO", "PESIMISTA")
CONTROL_REPS = 2000
DAY = timedelta(days=1)

NY_CONSTANTS = dict(e2_last=estudios.E2_LAST_S, est_exit=estudios.EXIT_S, cand_exit=cand.EXIT_S, fb_exit=fase_b.EXIT_END,
                    bt_exit=bt.EXIT_END, st_exit=setups.EXIT_END)


def use_asia_constants():
    """Los horarios de la franja de Asia en los módulos de E2S (el resto del código no cambia)."""
    estudios.E2_LAST_S = ENTRY_LAST_S
    estudios.EXIT_S = EXIT_END_MIN * 60
    cand.EXIT_S = EXIT_END_MIN * 60
    fase_b.EXIT_END = EXIT_END_MIN
    bt.EXIT_END = EXIT_END_MIN
    setups.EXIT_END = EXIT_END_MIN


def use_ny_constants():
    """Vuelve a los horarios de Nueva York (para la vara de comparación de día)."""
    estudios.E2_LAST_S = NY_CONSTANTS["e2_last"]
    estudios.EXIT_S = NY_CONSTANTS["est_exit"]
    cand.EXIT_S = NY_CONSTANTS["cand_exit"]
    fase_b.EXIT_END = NY_CONSTANTS["fb_exit"]
    bt.EXIT_END = NY_CONSTANTS["bt_exit"]
    setups.EXIT_END = NY_CONSTANTS["st_exit"]


def accounts():
    a50, a25 = bt.ACCOUNTS
    return a50, a25


def mbar(s, o, h, l, c, v, text):
    b = nm.MBar()
    b.s, b.m, b.end_s, b.o, b.h, b.l, b.c, b.v, b.ny = s, s // 60, s + 60, o, h, l, c, v, text
    return b


# ---------------------------------------------------------------- señal
def asia_signal(win, ref_high, ref_low, u):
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
                            True, note=f"{'máximo' if d > 0 else 'mínimo'} de la RTH de referencia; estudio {ev['study']}"), "evento"


def night_trades(win, ref_high, ref_low, u, accts, commission=COMMISSION, sims=SIMULATORS):
    """(señal o None, motivo, {(cuenta, simulador): operación o None}) de una noche."""
    sig, why = asia_signal(win, ref_high, ref_low, u)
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


# ---------------------------------------------------------------- horas
def slot_window(start_local):
    """(noche, segundo desde las 21:00) de una barra que empieza a esa hora argentina, o None si no es de la franja."""
    m = start_local.hour * 60 + start_local.minute
    if m >= WIN_START_MIN:                                  # 21:00-23:59
        return start_local.date(), (m - WIN_START_MIN) * 60
    if m < WIN_START_MIN + WIN_LEN_MIN - 1440:              # 00:00-02:59: la noche que empezó el día anterior
        return start_local.date() - DAY, (m + 1440 - WIN_START_MIN) * 60
    return None


def ref_date_for(night):
    """Día hábil más reciente igual o anterior a la noche (domingo -> viernes)."""
    d = night
    while d.weekday() >= 5:
        d -= DAY
    return d


def prev_night_for(night):
    """La noche posible anterior (domingo -> jueves)."""
    d = night - DAY
    while d.weekday() not in NIGHT_WEEKDAYS:
        d -= DAY
    return d


# ---------------------------------------------------------------- datos
class Contract:
    __slots__ = ("name", "ref", "win", "vol", "sess", "bad", "daily")

    def __init__(self, name):
        self.name = name
        self.ref = collections.defaultdict(list)     # fecha NY -> barras RTH (s desde las 09:30)
        self.win = collections.defaultdict(list)     # noche (fecha AR de las 21:00) -> barras de la franja (s desde las 21:00)
        self.vol = collections.Counter()             # fecha NY -> volumen RTH
        self.sess = {}                               # fecha operativa -> [máximo, mínimo] de todos sus minutos
        self.bad = set()                             # fechas locales de archivos ilegibles
        self.daily = {}


def load_mnq(db_root):
    """{contrato: Contract}, errores."""
    out, errors = {}, []
    for folder in sorted(glob.glob(os.path.join(db_root, "minute", "MNQ *"))):
        name = nm.contract_of_folder(os.path.basename(folder))
        if name is None:
            continue
        c = Contract(name)
        for path in sorted(glob.glob(os.path.join(folder, "*.Last.ncd"))):
            try:
                _, bars = nm.read_minutes(path, True)
            except nm.NcdError as e:
                errors.append(f"{name}: {e}")
                c.bad.add(datetime.strptime(os.path.basename(path)[:8], "%Y%m%d").date())
                continue
            for t, o, h, l, cl, v in bars:
                start_local = nm.EPOCH + timedelta(microseconds=(t - nm.UNIT_MIN) // 10)    # hora argentina (NinjaTrader en UTC-3)
                ny = nm.ny_of_local(t - nm.UNIT_MIN)
                td = nm.trade_date_of(ny)
                hl = c.sess.get(td)
                if hl is None:
                    c.sess[td] = [h, l]
                else:
                    if h > hl[0]:
                        hl[0] = h
                    if l < hl[1]:
                        hl[1] = l
                m_ny = ny.hour * 60 + ny.minute
                if REF_START_NY_MIN <= m_ny < REF_START_NY_MIN + REF_LEN_MIN:
                    c.ref[td].append(mbar((m_ny - REF_START_NY_MIN) * 60, o, h, l, cl, v, ny.strftime("%Y-%m-%d %H:%M:%S")))
                    c.vol[td] += v
                w = slot_window(start_local)
                if w is not None:
                    c.win[w[0]].append(mbar(w[1], o, h, l, cl, v, start_local.strftime("%Y-%m-%d %H:%M:%S")))   # hora ARGENTINA
        for dct in (c.ref, c.win):
            for k in dct:
                dct[k].sort(key=lambda b: b.s)
        c.daily = nm.load_days(os.path.join(db_root, "day", os.path.basename(folder)))
        out[name] = c
    return out, errors


def ref_status(c, r):
    """'OK' o el motivo por el que la RTH del día r no sirve de referencia (ncd_minutos.day_status, igual que E2S-M-v1)."""
    s = nm.Session(c.name, r)
    s.files_bad = r in c.bad or (r - DAY) in c.bad
    s.rth = c.ref.get(r, [])
    hl = c.sess.get(r)
    s.high, s.low = (hl[0], hl[1]) if hl else (None, None)
    return nm.day_status(s, c.daily)


def night_u(c, night):
    """U de la variante E2S-ASIA-N: rango mediano de 1 minuto de la franja de la noche posible anterior, o None."""
    pn = prev_night_for(night)
    w = c.win.get(pn, [])
    if pn in c.bad or (pn + DAY) in c.bad or len(w) < WIN_MIN_BARS:
        return None
    return fase_b.unit_ticks(w)


def evaluable_nights(data, last=LAST_NIGHT):
    """[(noche, contrato, franja, referencia, U nocturna o None)] y motivos de las noches que no cuentan."""
    first = None
    for c in data.values():
        for d in c.win:
            first = d if first is None or d < first else first
    nights, why = [], collections.Counter()
    if first is None:
        return nights, why
    d = first
    while d <= last:
        if d.weekday() in NIGHT_WEEKDAYS:
            r = ref_date_for(d)
            best = None
            for name, c in data.items():
                if r in c.ref and (best is None or c.vol[r] > data[best].vol[r]):
                    best = name
            if best is None:
                why["sin_sesion_de_referencia"] += 1
            else:
                c = data[best]
                st = ref_status(c, r)
                if st != "OK":
                    why["referencia: " + st] += 1
                elif d in c.bad or (d + DAY) in c.bad:
                    why["franja: archivo_de_minutos_ilegible"] += 1
                elif len(c.win.get(d, [])) < WIN_MIN_BARS:
                    why["franja_incompleta"] += 1
                else:
                    nights.append((d, best, c.win[d], c.ref[r], night_u(c, d)))
                    why["evaluable"] += 1
        d += DAY
    return nights, why


# ---------------------------------------------------------------- decisión
def quarter_of(d):
    return f"{d.year}-T{(d.month - 1) // 3 + 1}"


def decide(n_trades, total, per_q, burned_q, bias):
    """per_q: {trimestre: (noches evaluables, neto)}; burned_q: {trimestre: True/False}. (veredicto, detalle)."""
    full = [q for q, (n, _) in per_q.items() if n >= FULL_NIGHTS]
    adj = total - bias * n_trades
    wins = sum(1 for q in full if per_q[q][1] > 0)
    need = math.ceil(2 * len(full) / 3)
    burns = sum(1 for q in full if burned_q.get(q))
    max_burn = (2 * len(full)) // 12
    ok = dict(a=adj > 0, b=wins >= need, c=burns <= max_burn, adj=adj, wins=wins, need=need, full=len(full), burns=burns, max_burn=max_burn,
              trades=n_trades)
    if n_trades < MIN_TRADES or len(full) < MIN_QUARTERS:
        return "MUESTRA INSUFICIENTE", ok
    return ("CONFIRMA" if ok["a"] and ok["b"] and ok["c"] else "NO SE CONFIRMA"), ok


# ---------------------------------------------------------------- una cuenta con varias operaciones por día
def run_days(acct, days, margin=None):
    """backtest_lucid.run_account (margin=None) y e2s_minutos.run_protected (margin=1,2) para días con VARIAS operaciones en orden:
    days es una lista cronológica y cada día una lista ordenada de (neto, peor). El límite de pérdida es el del cierre anterior y no
    cambia en el día; lo peor se mira operación por operación sobre el saldo que lleva el día. Con un tope diario (DLL) tocado, el día
    queda en -DLL y no opera más. Con margin, antes de cada entrada: si saldo - límite < riesgo x margin, no abre y queda FRENADA."""
    start = acct["start"]
    balance, max_close, best_day = start, start, 0.0
    trades = 0
    need = None if margin is None else acct["risk"] * margin
    for i, day in enumerate(days):
        hi = min(max(max_close, start), acct["trail_lock"])
        mll = hi - acct["mll"]
        dll_level = balance - acct["dll"] if acct["dll"] > 0 else float("-inf")
        pnl = 0.0
        for net, worst in day:
            if need is not None and balance + pnl - mll < need:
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


def start_stats(acct, days, margin=None):
    """La cuenta empezando en cada día: Counter de resultados y mediana de días hasta pasar."""
    c, passed = collections.Counter(), []
    for i in range(len(days)):
        r = run_days(acct, days[i:], margin)
        c[r["result"]] += 1
        if r["result"] == "PASA":
            passed.append(r["day"])
    return c, (sorted(passed)[len(passed) // 2] if passed else "-")


# ---------------------------------------------------------------- informe de una lectura
def med(xs):
    return sorted(xs)[len(xs) // 2] if xs else "-"


def block(say, title, acct, sim, nights, sigs, variant, rows_csv, table=True):
    """nights: [(noche, contrato)] evaluables de esta lectura; sigs: {noche: (señal, {clave: operación}, contrato, U)}.
    Devuelve dict(total, n, per_q, burned_q, trades, seq)."""
    key = (acct["name"], sim)
    days = [d for d, _ in nights]
    seq = [None if d not in sigs or sigs[d][1].get(key) is None else (sigs[d][1][key]["net"], sigs[d][1][key]["worst"]) for d in days]
    trades = [(d, sigs[d][2], sigs[d][0], sigs[d][1][key]) for d in days if d in sigs and sigs[d][1].get(key) is not None]
    skipped = sum(1 for d in days if d in sigs and sigs[d][1].get(key) is None)
    total = sum(t[3]["net"] for t in trades)
    quarters = sorted({quarter_of(d) for d in days})
    say("")
    say(f"{title}: {len(trades)} operaciones en {len(days)} noches | sin operar porque la estructura supera el stop más amplio: {skipped}")
    per_q, burned_q = {}, {}
    if table:
        say(f"   {'trimestre':10} {'noches':>6} {'oper.':>5} {'ganan':>10} {'neto USD':>10}  la cuenta desde su primera noche")
    for q in quarters:
        qd = [d for d in days if quarter_of(d) == q]
        sub = [t for t in trades if quarter_of(t[0]) == q]
        net = sum(t[3]["net"] for t in sub)
        wins = sum(1 for t in sub if t[3]["net"] > 0)
        acc = bt.run_account(acct, [seq[i] for i, d in enumerate(days) if quarter_of(d) == q])
        per_q[q], burned_q[q] = (len(qd), net), acc["result"] == "QUEMADA"
        if table:
            full = "" if len(qd) >= FULL_NIGHTS else "  (incompleto)"
            say(f"   {q:10} {len(qd):6d} {len(sub):5d} {wins:4d} ({wins / len(sub) if sub else 0:3.0%}) {net:+10.2f}  {acc['result']:12} saldo {acc['balance']:9.2f}{full}")
    wins = sum(1 for t in trades if t[3]["net"] > 0)
    reasons = collections.Counter(t[3]["r"]["reason"] for t in trades)
    amb = sum(1 for t in trades if t[3]["r"]["ambiguous"])
    say(f"   TOTAL: {len(trades)} operaciones, ganan {wins} ({wins / len(trades) if trades else 0:.0%}), neto {total:+.2f} USD | "
        + " · ".join(f"{a} {b}" for a, b in sorted(reasons.items())) + f" | orden desconocido dentro del minuto (en contra): {amb}")
    bias = BIAS[acct["name"]]
    verdict, ok = decide(len(trades), total, per_q, burned_q, bias)
    say(f"   Regla de la ficha sobre esta lectura: total − {bias:.2f} × {len(trades)} = {ok['adj']:+.2f} | gana en {ok['wins']} de {ok['full']} trimestres "
        f"completos (hacen falta {ok['need']}) | quemas desde la primera noche de cada trimestre completo: {ok['burns']} (máximo {ok['max_burn']})")
    if trades:
        say(f"   Por operación: {total / len(trades):+.2f} USD | con comisión {COMMISSION_ALT:.2f}: total {sum(t[3]['net_alt'] for t in trades):+.2f}")
        tq = collections.Counter(t[3]["tpl"].name for t in trades)
        say("   Plantillas: " + ", ".join(f"{a} {b}" for a, b in sorted(tq.items())))
        say("   Por año: " + " | ".join(f"{y}: {len([t for t in trades if t[0].year == y])} oper. {sum(t[3]['net'] for t in trades if t[0].year == y):+.2f}"
                                        for y in sorted({d.year for d in days})))
        cs = sorted({c for _, c in nights}, key=lambda c: min(d for d, x in nights if x == c))
        say("   Por contrato: " + " | ".join(f"{c[4:]}: {len([t for t in trades if t[1] == c])} oper. {sum(t[3]['net'] for t in trades if t[1] == c):+.2f}"
                                             for c in cs))
        st = em.start_days(acct, seq)
        say(f"   {acct['name']} empezando en cada una de las {len(seq)} noches: pasa {st['PASA']} | quema {st['QUEMADA']} | sin terminar {st['SIN_TERMINAR']}"
            f" | noches hasta pasar: mediana {med(st['dias_pasa'])} | hasta quemar: mediana {med(st['dias_quema'])}")
        pc = collections.Counter()
        for i in range(len(seq)):
            pc[em.run_protected(acct, seq[i:])["result"]] += 1
        say(f"   Con la protección del bot (no abre si margen < riesgo x {em.PROTECT}): pasa {pc['PASA']} | quema {pc['QUEMADA']} | frenada {pc['FRENADA']}"
            f" | sin terminar {pc['SIN_TERMINAR']}")
        dd, wr, wu = em.drawdown(trades)
        say(f"   Peor caída del acumulado: {dd:+.2f} | peor racha de pérdidas: {wr} operaciones, {wu:+.2f}")
        rng = random.Random(24680)
        ge = 0
        for _ in range(CONTROL_REPS):
            pick = sum((t[3]["net"] if rng.random() < 0.5 else t[3]["mnet"]) for t in trades)
            ge += pick >= total - 1e-9
        say(f"   Control con dirección al azar ({CONTROL_REPS} repeticiones): fracción con total >= real {ge / CONTROL_REPS:.3f}")
    for d, c, sig, t in trades:
        r = t["r"]
        rows_csv.append([VERSION, variant, acct["name"], sim, d.isoformat(), c, sig["side"], sig["entry_ny"], f"{sig['entry'] * TICK:.2f}",
                         f"{sigs[d][3]:g}", sig["risk"], t["tpl"].name, t["tpl"].qty, r["ny"], f"{r['exit'] * TICK:.2f}", r["reason"],
                         int(bool(r["ambiguous"])), r["ticks"], f"{t['net']:.2f}", f"{t['worst']:.2f}", f"{t['mnet']:.2f}"])
    return dict(total=total, n=len(trades), per_q=per_q, burned_q=burned_q, trades=trades, seq=seq, verdict=verdict, ok=ok, wins=wins,
                reasons=reasons, days=days)


# ---------------------------------------------------------------- estudio
def run_study(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    a50, a25 = accounts()
    use_asia_constants()
    data, errors = load_mnq(db)
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · contratos MNQ leídos: {len(data)} · archivos ilegibles (sus noches no cuentan): {len(errors)}")
    for e in errors:
        say("   " + e)
    nights, why_n = evaluable_nights(data)
    say(f"Noches de domingo a jueves hasta el {LAST_NIGHT}: " + ", ".join(f"{a} {b}" for a, b in sorted(why_n.items())))
    if not nights:
        say("Sin noches evaluables.")
        return "SIN DATOS"
    say(f"Noches evaluables: {len(nights)} ({nights[0][0]} a {nights[-1][0]}), contratos {len({c for _, c, _, _, _ in nights})}")

    # --- todas las operaciones de noche (principal y variante N), con los horarios de Asia
    sigs, why_s = {}, collections.Counter()
    sigs_n, why_sn, nights_n = {}, collections.Counter(), []
    us, uns = [], []
    for d, c, win, ref, un in nights:
        u = fase_b.unit_ticks(ref)
        hi, lo = max(b.h for b in ref), min(b.l for b in ref)
        us.append(u)
        sig, w, tr = night_trades(win, hi, lo, u, (a25, a50))
        why_s[w.replace("segundo", "minuto")] += 1
        if sig is not None:
            sigs[d] = (sig, tr, c, u)
        if un is not None:
            nights_n.append((d, c))
            uns.append(un)
            sig, w, tr = night_trades(win, hi, lo, un, (a25, a50))
            why_sn[w.replace("segundo", "minuto")] += 1
            if sig is not None:
                sigs_n[d] = (sig, tr, c, un)
    say("Señal por noche: " + ", ".join(f"{a} {b}" for a, b in sorted(why_s.items())))
    if sigs:
        hours = collections.Counter(s[0]["entry_ny"][11:13] for s in sigs.values())
        say("   Hora argentina de la entrada: " + ", ".join(f"{h} h: {hours[h]}" for h in ("21", "22", "23", "00", "01", "02")))
        sides = collections.Counter(s[0]["side"] for s in sigs.values())
        say("   Lado: " + ", ".join(f"{a} {b}" for a, b in sorted(sides.items())))
    say(f"U (rango mediano de 1 minuto, en ticks): de la RTH de referencia, mediana {med(us)} | de la franja de la noche anterior, mediana "
        f"{med(uns)} ({len(uns)} noches con ese dato)")
    nights_p = [(d, c) for d, c, _, _, _ in nights]
    rows_csv = []

    main = block(say, "1) REGLA PRINCIPAL · PLAN 25K 125/175 (1/2/5 MNQ), simulador CAMINO (DECIDE)", a25, "CAMINO", nights_p, sigs, "PRINCIPAL", rows_csv)
    verdict, ok = main["verdict"], main["ok"]
    say("")
    if verdict == "MUESTRA INSUFICIENTE":
        say(f"2) DECISIÓN (ficha): MUESTRA INSUFICIENTE [operaciones {ok['trades']} (mínimo {MIN_TRADES}) | trimestres completos {ok['full']} (mínimo {MIN_QUARTERS})]")
    else:
        say(f"2) DECISIÓN (ficha): {verdict}   [(a) total − {BIAS['25K']:.2f} × {ok['trades']} = {ok['adj']:+.2f} > 0: {'sí' if ok['a'] else 'no'} | "
            f"(b) gana en {ok['wins']} de {ok['full']} trimestres completos (hacen falta {ok['need']}): {'sí' if ok['b'] else 'no'} | "
            f"(c) la 25K desde la primera noche de cada trimestre completo se quema en {ok['burns']} (máximo {ok['max_burn']}): {'sí' if ok['c'] else 'no'}]")
    pes25 = block(say, "3) REGLA PRINCIPAL · PLAN 25K 125/175, simulador PESIMISTA (cota de abajo; descriptivo)", a25, "PESIMISTA", nights_p, sigs,
                  "PRINCIPAL", rows_csv, table=False)
    main50 = block(say, "4) REGLA PRINCIPAL · PLAN 50K 250/350 (2/5/10 MNQ), simulador CAMINO (descriptivo)", a50, "CAMINO", nights_p, sigs, "PRINCIPAL",
                   rows_csv)
    block(say, "5) REGLA PRINCIPAL · PLAN 50K 250/350, simulador PESIMISTA (cota de abajo; descriptivo)", a50, "PESIMISTA", nights_p, sigs, "PRINCIPAL",
          rows_csv, table=False)

    # --- la vara de comparación: E2S de día en NY, mismo código y simulador CAMINO (días ya conocidos, no ciegos)
    use_ny_constants()
    contracts, dailies, _, front = nm.load_all(db)
    ny_days, ny = [], {}
    for td in mm.all_days(contracts, front, last=LAST_NIGHT.isoformat()):
        got, _ = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            continue
        c, s, sp = got
        sig, _, tr = em.day_trades(s, sp, accts=(a25, a50), sims=("CAMINO",))
        ny_days.append(td)
        if sig is not None:
            ny[td] = tr
    say("")
    say(f"6) COMPARACIÓN CON NUEVA YORK (descriptivo): E2S-v1 de día con el mismo código y el simulador CAMINO, {len(ny_days)} días evaluables"
        + (f" ({ny_days[0]} a {ny_days[-1]})" if ny_days else "") + ". Esos días de NY ya se conocían (no son ciegos).")
    say(f"   {'':24} {'días/noches':>11} {'oper.':>6} {'oper./día':>9} {'ganan':>6} {'USD/oper.':>10} {'total USD':>11}")
    for acct, asia in ((a25, main), (a50, main50)):
        key = (acct["name"], "CAMINO")
        plan = f"{acct['name']} {acct['risk']:.0f}/{acct['reward']:.0f}"
        nt = [ny[td][key] for td in ny_days if td in ny and ny[td].get(key) is not None]
        tot = sum(t["net"] for t in nt)
        w = sum(1 for t in nt if t["net"] > 0)
        n_ny, n_as = max(1, len(ny_days)), max(1, len(asia["days"]))
        say(f"   {'NY   ' + plan:24} {len(ny_days):11d} {len(nt):6d} {len(nt) / n_ny:9.2f} "
            f"{w / len(nt) if nt else 0:6.0%} {tot / len(nt) if nt else 0:+10.2f} {tot:+11.2f}")
        say(f"   {'Asia ' + plan:24} {len(asia['days']):11d} {asia['n']:6d} {asia['n'] / n_as:9.2f} "
            f"{asia['wins'] / asia['n'] if asia['n'] else 0:6.0%} {asia['total'] / asia['n'] if asia['n'] else 0:+10.2f} {asia['total']:+11.2f}")
        rs = collections.Counter(t["r"]["reason"] for t in nt)
        say(f"      salidas NY: " + " · ".join(f"{a} {b}" for a, b in sorted(rs.items())) + " | salidas Asia: "
            + " · ".join(f"{a} {b}" for a, b in sorted(asia["reasons"].items())))
        say("      NY por año: " + " | ".join(f"{y}: {sum(ny[td][key]['net'] for td in ny_days if td.year == y and td in ny and ny[td].get(key) is not None):+.2f}"
                                              for y in sorted({td.year for td in ny_days})))

    # --- una sola cuenta para todo: por fecha operativa, primero la noche que empieza el día anterior y después la RTH
    eval_nights = {d for d, _ in nights_p}
    dates = [td for td in ny_days if (td - DAY) in eval_nights]
    say("")
    say(f"7) UNA SOLA CUENTA PARA TODO (descriptivo): {len(dates)} fechas operativas con las dos partes evaluables"
        + (f" ({dates[0]} a {dates[-1]})" if dates else "") + ". Orden dentro del día de la cuenta: primero la noche, después NY. Simulador CAMINO.")
    for acct, asia in ((a25, main), (a50, main50)):
        key = (acct["name"], "CAMINO")
        aseq = dict(zip(asia["days"], asia["seq"]))
        legs = []
        for td in dates:
            a = aseq.get(td - DAY)
            t = ny[td].get(key) if td in ny else None
            legs.append((a, None if t is None else (t["net"], t["worst"])))
        modes = (("solo NY", [[n] if n else [] for a, n in legs]), ("solo Asia", [[a] if a else [] for a, n in legs]),
                 ("NY + Asia", [[x for x in (a, n) if x] for a, n in legs]))
        say(f"   Plan {acct['name']} {acct['risk']:.0f}/{acct['reward']:.0f}, empezando en cada una de las {len(dates)} fechas:")
        for name, days in modes:
            n_tr = sum(len(x) for x in days)
            tot = sum(t[0] for x in days for t in x)
            c0, m0 = start_stats(acct, days)
            c1, m1 = start_stats(acct, days, em.PROTECT)
            say(f"      {name:10} {n_tr:4d} oper. {tot:+10.2f} USD | sin protección: pasa {c0['PASA']} / quema {c0['QUEMADA']} / sin terminar {c0['SIN_TERMINAR']}, "
                f"mediana hasta pasar {m0} | con protección: pasa {c1['PASA']} / quema {c1['QUEMADA']} / frenada {c1['FRENADA']} / sin terminar "
                f"{c1['SIN_TERMINAR']}, mediana hasta pasar {m1}")

    # --- variante E2S-ASIA-N: U de la franja de la noche anterior (no decide)
    say("")
    say(f"8) VARIANTE E2S-ASIA-N (stops a la escala de la noche; NO DECIDE): {len(nights_n)} noches con U nocturna | señal por noche: "
        + ", ".join(f"{a} {b}" for a, b in sorted(why_sn.items())))
    block(say, "8a) VARIANTE N · PLAN 25K 125/175, simulador CAMINO", a25, "CAMINO", nights_n, sigs_n, "N", rows_csv)
    block(say, "8b) VARIANTE N · PLAN 25K 125/175, simulador PESIMISTA", a25, "PESIMISTA", nights_n, sigs_n, "N", rows_csv, table=False)
    block(say, "8c) VARIANTE N · PLAN 50K 250/350, simulador CAMINO", a50, "CAMINO", nights_n, sigs_n, "N", rows_csv, table=False)
    block(say, "8d) VARIANTE N · PLAN 50K 250/350, simulador PESIMISTA", a50, "PESIMISTA", nights_n, sigs_n, "N", rows_csv, table=False)

    with open(os.path.join(out_dir, "e2s_asia_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "variante", "cuenta", "simulador", "noche", "contrato", "lado", "entrada_hora_ar", "entrada", "u_ticks", "riesgo_ticks",
                    "plantilla", "cantidad", "salida_hora_ar", "salida", "motivo", "orden_desconocido", "ticks_por_contrato", "usd_neto", "peor_usd",
                    "usd_espejo"])
        w.writerows(rows_csv)
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def enc_minutes(tick, bars):
    """Bytes de un archivo de minutos SINTÉTICO: bars = [(cierre local, apertura, máximo, mínimo, cierre, volumen)] en ticks."""
    t0 = int((bars[0][0] - nm.EPOCH).total_seconds()) * 10_000_000
    out = struct.pack("<iddq", 1, tick, bars[0][1] * tick, t0)
    prev_t, prev_o = bars[0][0], bars[0][1]
    for t, o, h, l, c, v in bars:
        dt = int((t - prev_t).total_seconds() // 60)
        out += bytes([(5 << 5) | (2 << 2) | 2, (2 << 4) | (2 << 6) | 2])           # volumen, apertura, hora y los tres precios de 2 bytes
        out += dt.to_bytes(2, "big") + (o - prev_o + 32768).to_bytes(2, "big")
        out += (h - o).to_bytes(2, "big") + (o - l).to_bytes(2, "big") + (c - l).to_bytes(2, "big") + v.to_bytes(2, "big")
        prev_t, prev_o = t, o
    return out


def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    # 1) Con los horarios de NY, asia_signal da lo mismo que candidatos.e2s_signal en barras de minuto de MNQ (09:30 = segundo 0).
    use_ny_constants()

    def mnq_bars(path):
        return [mbar(i * 60, o, h, l, c, 1, (datetime(2026, 3, 2, 9, 30) + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"))
                for i, (o, h, l, c) in enumerate(path)]
    rng = random.Random(1357)
    same = n_sig = 0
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
        b, wb = asia_signal(bars, hi, lo, u)
        n_sig += a is not None
        if (a is None) == (b is None) and wa == wb and (a is None or (a["entry"], a["direction"], a["entry_s"], a["risk"], a["ticks"]) ==
                                                       (b["entry"], b["direction"], b["entry_s"], b["risk"], b["ticks"])):
            same += 1
    check(same == 200 and n_sig > 50, f"asia_signal = candidatos.e2s_signal en 200 días SINTÉTICOS de MNQ ({same}/200, {n_sig} con señal)")

    # 2) Horarios de Asia y plantillas del MNQ.
    use_asia_constants()
    a50, a25 = accounts()
    t50 = {t.qty: t for t in bt.templates_for(a50)}
    t25 = {t.qty: t for t in bt.templates_for(a25)}
    check((t25[1].stop, t25[1].target, t25[2].stop, t25[2].target, t25[5].stop, t25[5].target, t25[5].trigger, t25[5].trail) == (250, 350, 125, 175, 50, 70, 35, 34),
          "plantillas 25K con MNQ: stops 250/125/50 ticks, objetivos 350/175/70, x5 trigger 35 y trail 34")
    check((t50[2].stop, t50[5].stop, t50[10].stop, t50[2].target, t50[5].target, t50[10].target) == (250, 100, 50, 350, 140, 70),
          "plantillas 50K con MNQ: stops 250/100/50 ticks, objetivos 350/140/70")
    net, worst, comm = bt.usd_result(dict(ticks=10, mae=4), t25[2], 1.0)
    check(abs(net - 8.0) < 1e-9 and abs(worst + 6.0) < 1e-9, "USD con MNQ: 10 ticks x 2 contratos x USD 0,50 - 2 de comisión = 8; peor -4x2x0,5-2 = -6")
    check(estudios.E2_LAST_S == 19800 and cand.EXIT_S == 21300 and estudios.EXIT_S == 21300 and bt.EXIT_END == 355 and setups.EXIT_END == 355
          and fase_b.EXIT_END == 355, "horarios de Asia: entradas hasta 02:30 (segundo 19.800), salida 02:55 (minuto 355)")
    use_ny_constants()
    check(estudios.E2_LAST_S == 6 * 3600 and cand.EXIT_S == 385 * 60 and bt.EXIT_END == 385 and fase_b.EXIT_END == 385, "use_ny_constants devuelve los horarios de NY")
    use_asia_constants()

    # 3) Horas de la franja.
    check(slot_window(datetime(2026, 3, 2, 21, 0)) == (date(2026, 3, 2), 0), "21:00 -> segundo 0 de esa noche")
    check(slot_window(datetime(2026, 3, 2, 23, 59)) == (date(2026, 3, 2), 179 * 60), "23:59 -> minuto 179")
    check(slot_window(datetime(2026, 3, 3, 0, 0)) == (date(2026, 3, 2), 180 * 60), "00:00 -> minuto 180 de la noche que empezó el día anterior")
    check(slot_window(datetime(2026, 3, 3, 2, 59)) == (date(2026, 3, 2), 359 * 60), "02:59 -> minuto 359 (último de la franja)")
    check(slot_window(datetime(2026, 3, 3, 3, 0)) is None and slot_window(datetime(2026, 3, 2, 20, 59)) is None, "03:00 y 20:59 no son de la franja")
    check(ref_date_for(date(2026, 12, 6)) == date(2026, 12, 4) and ref_date_for(date(2026, 12, 7)) == date(2026, 12, 7),
          "noche del domingo -> RTH del viernes; lunes -> lunes")
    check(prev_night_for(date(2026, 12, 6)) == date(2026, 12, 3) and prev_night_for(date(2026, 12, 7)) == date(2026, 12, 6),
          "noche anterior: domingo -> jueves; lunes -> domingo")
    check(4 not in NIGHT_WEEKDAYS and 5 not in NIGHT_WEEKDAYS and 6 in NIGHT_WEEKDAYS, "viernes y sábado no hay noche; domingo sí")

    # 4) Una noche SINTÉTICA: referencia 1000-1100 (U = 4 ticks), la franja abre en 1090 y rompe el máximo en el minuto 10.
    ref = [mbar(i * 60, 1050, 1052, 1048, 1050, 1, "2026-03-02 09:30:00") for i in range(390)]
    ref[0].h, ref[1].l = 1100, 1000
    u = fase_b.unit_ticks(ref)
    check(u == 4, f"U de la referencia = rango mediano de 1 minuto (4 ticks) [{u}]")

    def night(path):
        return [mbar(i * 60, o, h, l, c, 1, (datetime(2026, 3, 2, 21, 0) + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"))
                for i, (o, h, l, c) in enumerate(path)]
    path = [(1090, 1092, 1089, 1091)] * 10 + [(1095, 1101, 1094, 1100)] + [(1099 + k, 1100 + k, 1099 + k, 1100 + k) for k in range(1, 120)]
    sig, w, tr = night_trades(night(path), 1100, 1000, u, (a50, a25), sims=("CAMINO",))
    check(sig is not None and sig["direction"] == 1 and sig["entry"] == 1102 and sig["risk"] == 2 * 4 + 2 and sig["entry_ny"].endswith("21:10:00"),
          "noche SINTÉTICA: compra a 1102 (nivel 1100 + 1 + 1) a las 21:10, estructura 2U + 2 = 10 ticks")
    t = tr[("25K", "CAMINO")]
    check(t["tpl"].qty == 5 and t["r"]["reason"] == "OBJETIVO" and t["r"]["exit"] == 1102 + 70 and abs(t["net"] - (70 * 0.5 * 5 - 5)) < 1e-9,
          f"noche SINTÉTICA: 25K x5 (stop 50 >= 10), objetivo +70 ticks, neto 175 - 5 [{t['tpl'].name} {t['r']['reason']} {t['r']['exit']} {t['net']}]")
    check(tr[("50K", "CAMINO")]["tpl"].qty == 10, "noche SINTÉTICA: 50K x10")
    sig40, _, tr40 = night_trades(night(path), 1100, 1000, 40, (a25,), sims=("CAMINO",))
    check(sig40["risk"] == 82 and tr40[("25K", "CAMINO")]["tpl"].qty == 2, "con U = 40 la estructura es 82 ticks y la 25K usa x2 (stop 125): la U solo cambia la plantilla")
    sig200, _, tr200 = night_trades(night(path), 1100, 1000, 200, (a25,), sims=("CAMINO",))
    check(tr200[("25K", "CAMINO")] is None, "con U = 200 la estructura (402) supera el stop más amplio (250): no se opera")
    flat = [(1090, 1092, 1089, 1091)] * 10 + [(1095, 1101, 1094, 1100)] + [(1103, 1104, 1102, 1103)] * 349
    sig, w, tr = night_trades(night(flat), 1100, 1000, u, (a25,), sims=SIMULATORS)
    for sim in SIMULATORS:
        r = tr[("25K", sim)]["r"]
        check(r["reason"] == "TIEMPO" and r["ny"].endswith("02:54:00") and r["exit"] == 1103 - 1,
              f"noche SINTÉTICA plana ({sim}): sale por tiempo al cierre del minuto que termina a las 02:55, con 1 tick de deslizamiento [{r['reason']} {r['ny']} {r['exit']}]")
    late = [(1090, 1092, 1089, 1091)] * 330 + [(1095, 1101, 1094, 1100)] * 30
    sig, w, tr = night_trades(night(late), 1100, 1000, u, (a25,), sims=("CAMINO",))
    check(sig is None and w == "sin_evento", "ruptura a las 02:30 o después: no hay señal")
    almost = [(1090, 1092, 1089, 1091)] * 329 + [(1095, 1101, 1094, 1100)] * 31
    sig, w, tr = night_trades(night(almost), 1100, 1000, u, (a25,), sims=("CAMINO",))
    check(sig is not None and sig["entry_ny"].endswith("02:29:00"), "ruptura en el minuto de las 02:29: hay señal")
    outside = [(1105, 1106, 1104, 1105)] * 360
    sig, w, tr = night_trades(night(outside), 1100, 1000, u, (a25,), sims=("CAMINO",))
    check(sig is None, "la franja abre arriba del máximo de referencia: ese lado no cuenta (control negativo)")
    both = [(1050, 1050, 1050, 1050)] * 5 + [(1050, 1101, 999, 1050)] + [(1050, 1050, 1050, 1050)] * 354
    sig, w, tr = night_trades(night(both), 1100, 1000, u, (a25,), sims=("CAMINO",))
    check(sig is None and w == "dos_lados_en_el_mismo_segundo", "los dos lados en el mismo minuto: la noche no tiene señal")
    down = [(1010, 1012, 1009, 1011)] * 10 + [(1005, 1006, 999, 1000)] + [(1001 - k, 1001 - k, 1000 - k, 1000 - k) for k in range(1, 120)]
    sig, w, tr = night_trades(night(down), 1100, 1000, u, (a25,), sims=("CAMINO",))
    check(sig is not None and sig["direction"] == -1 and sig["entry"] == 998 and tr[("25K", "CAMINO")]["r"]["reason"] == "OBJETIVO",
          "rompe el mínimo: venta a 998 (nivel 1000 - 1 - 1) y llega al objetivo")

    # 5) Lector: archivos de minutos SINTÉTICOS en una carpeta temporal (invierno y verano de Nueva York, y un archivo roto).
    with tempfile.TemporaryDirectory() as tmp:
        f1 = os.path.join(tmp, "minute", "MNQ 03-26")
        f2 = os.path.join(tmp, "minute", "MNQ 09-26")
        os.makedirs(f1)
        os.makedirs(f2)
        os.makedirs(os.path.join(tmp, "day", "MNQ 03-26"))
        os.makedirs(os.path.join(tmp, "minute", "MNQ ##-##"))
        dt = datetime
        day1 = [(dt(2026, 3, 2, 11, 31), 80000, 80010, 79990, 80005, 100),      # empieza 11:30 AR = 09:30 NY (invierno): RTH, segundo 0
                (dt(2026, 3, 2, 17, 0), 80020, 80040, 80010, 80030, 50),        # empieza 16:59 AR = 14:59 NY: RTH, minuto 329
                (dt(2026, 3, 2, 18, 1), 80030, 80031, 80029, 80030, 7),         # empieza 18:00 AR = 16:00 NY: fuera de la RTH
                (dt(2026, 3, 2, 21, 0), 80050, 80051, 80049, 80050, 3),         # empieza 20:59 AR: fuera de la franja; ya es la fecha operativa 03/03
                (dt(2026, 3, 2, 21, 1), 80060, 80070, 80055, 80065, 9),         # empieza 21:00 AR: franja de la noche 02/03, segundo 0
                (dt(2026, 3, 3, 0, 0), 80065, 80066, 80064, 80065, 2)]          # empieza 23:59 AR: minuto 179
        day2 = [(dt(2026, 3, 3, 0, 1), 80070, 80075, 80068, 80072, 4),          # empieza 00:00 AR: noche 02/03, minuto 180
                (dt(2026, 3, 3, 3, 0), 80080, 80081, 80079, 80080, 5),          # empieza 02:59 AR: minuto 359
                (dt(2026, 3, 3, 3, 1), 80090, 80091, 80089, 80090, 6)]          # empieza 03:00 AR: fuera de la franja
        with open(os.path.join(f1, "20260302.Last.ncd"), "wb") as f:
            f.write(enc_minutes(0.25, day1))
        with open(os.path.join(f1, "20260303.Last.ncd"), "wb") as f:
            f.write(enc_minutes(0.25, day2))
        with open(os.path.join(f1, "20260305.Last.ncd"), "wb") as f:
            f.write(enc_minutes(0.25, day1)[:-1])                               # registro cortado: ilegible
        with open(os.path.join(f2, "20260706.Last.ncd"), "wb") as f:
            f.write(enc_minutes(0.25, [(dt(2026, 7, 6, 10, 31), 90000, 90010, 89990, 90005, 11)]))   # verano: 10:30 AR = 09:30 NY
        t_day = int((dt(2026, 3, 2) - nm.EPOCH).total_seconds()) * 10_000_000
        with open(os.path.join(tmp, "day", "MNQ 03-26", "2026.Last.ncd"), "wb") as f:
            f.write(struct.pack("<iddq", 1, 0.25, 20000.0, t_day) + struct.pack("<qddddq", t_day, 20000.0, 20010.0, 19997.5, 20007.5, 157))
        data, errors = load_mnq(tmp)
        c = data.get("MNQ_MAR26")
        check(sorted(data) == ["MNQ_MAR26", "MNQ_SEP26"] and len(errors) == 1 and c is not None and c.bad == {date(2026, 3, 5)},
              "lector: dos contratos, la carpeta MNQ ##-## no cuenta, un archivo ilegible anotado por su fecha")
        if c is not None:
            r = c.ref.get(date(2026, 3, 2), [])
            check([b.s for b in r] == [0, 329 * 60] and c.vol[date(2026, 3, 2)] == 150 and r[0].ny == "2026-03-02 09:30:00" and (r[0].o, r[0].h, r[0].l, r[0].c) == (80000, 80010, 79990, 80005),
                  "lector: RTH del 02/03 (invierno) = barras de las 11:30 y 16:59 hora argentina, con sus precios y su volumen")
            w = c.win.get(date(2026, 3, 2), [])
            check([b.s for b in w] == [0, 179 * 60, 180 * 60, 359 * 60] and w[0].ny == "2026-03-02 21:00:00" and w[2].ny == "2026-03-03 00:00:00"
                  and len(c.win) == 1, "lector: franja de la noche 02/03 = 21:00, 23:59, 00:00 y 02:59 (cruza la medianoche); 20:59 y 03:00 afuera")
            check(c.sess.get(date(2026, 3, 2)) == [80040, 79990] and c.sess.get(date(2026, 3, 3)) == [80091, 80049],
                  "lector: máximo y mínimo por fecha operativa (desde las 18:00 de NY es el día siguiente)")
            check(c.daily.get(date(2026, 3, 2), (None,) * 3)[1:3] == (80040, 79990), "lector: barra diaria del 02/03")
        s9 = data.get("MNQ_SEP26")
        check(s9 is not None and [b.s for b in s9.ref.get(date(2026, 7, 6), [])] == [0], "lector: en verano las 10:30 hora argentina son las 09:30 de Nueva York")

    # 6) Noches evaluables (datos de mentira).
    def fake(ref_n, win_n, bad=(), daily=(1100, 1000), prev_win_n=360):
        c = Contract("MNQ_MAR26")
        r = date(2026, 3, 2)
        c.ref[r] = [mbar(i * 60, 1050, 1052, 1048, 1050, 1, "x") for i in range(ref_n)]
        c.vol[r] = 10
        c.sess[r] = [1100, 1000]
        c.win[r] = [mbar(i * 60, 1050, 1051, 1049, 1050, 1, f"y{i}") for i in range(win_n)]
        c.win[date(2026, 3, 1)] = [mbar(i * 60, 1050, 1056, 1050, 1050, 1, f"z{i}") for i in range(prev_win_n)]
        c.bad = set(bad)
        if daily:
            c.daily[r] = (1050, daily[0], daily[1], 1050, 1)
        return {"MNQ_MAR26": c}
    last = date(2026, 3, 2)
    n, why = evaluable_nights(fake(385, 324), last=last)
    check([x[0] for x in n] == [last] and n[0][4] == 6, "referencia 385 minutos, franja 324, diaria igual: evaluable; U nocturna = 6 (franja del domingo anterior)")
    n, why = evaluable_nights(fake(384, 360), last=last)
    check(not [x for x in n if x[0] == last] and why["referencia: sesion_regular_incompleta"] == 1, "referencia 384 minutos: no evaluable")
    n, why = evaluable_nights(fake(390, 323), last=last)
    check(not [x for x in n if x[0] == last] and why["franja_incompleta"] == 1, "franja 323 minutos: no evaluable")
    n, why = evaluable_nights(fake(390, 360, daily=(1101, 1000)), last=last)
    check(not [x for x in n if x[0] == last] and why["referencia: maximo_o_minimo_distinto_de_la_barra_diaria"] == 1, "un tick de diferencia con la barra diaria: no evaluable")
    n, why = evaluable_nights(fake(390, 360, daily=None), last=last)
    check(not [x for x in n if x[0] == last] and why["referencia: sin_barra_diaria"] == 1, "sin barra diaria: no evaluable")
    n, why = evaluable_nights(fake(390, 360, bad=(date(2026, 3, 3),)), last=last)
    check(not [x for x in n if x[0] == last] and why["franja: archivo_de_minutos_ilegible"] == 1, "archivo del día siguiente ilegible (la franja cruza la medianoche): no evaluable")
    n, why = evaluable_nights(fake(390, 360, bad=(date(2026, 3, 2),)), last=last)
    check(not [x for x in n if x[0] == last] and why["referencia: archivo_de_minutos_ilegible"] == 1, "archivo del día de la referencia ilegible: no evaluable")
    n, why = evaluable_nights(fake(390, 360, prev_win_n=323), last=last)
    check([x[0] for x in n] == [last] and n[0][4] is None, "franja de la noche anterior incompleta: la noche vale para la regla principal pero no para la variante N")

    # 7) Decisión.
    per = {f"Q{i}": (50, 100.0 if i < 8 else -50.0) for i in range(12)}
    v, ok = decide(100, 1000.0, per, {"Q0": True, "Q1": True}, 3.25)
    check(v == "CONFIRMA" and ok["need"] == 8 and ok["max_burn"] == 2 and abs(ok["adj"] - 675.0) < 1e-9,
          "12 trimestres: gana 8 (hacen falta 8), 2 quemas (máximo 2), total 1000 - 3,25 x 100 = 675 > 0 -> CONFIRMA")
    v, ok = decide(100, 1000.0, per, {"Q0": True, "Q1": True, "Q2": True}, 3.25)
    check(v == "NO SE CONFIRMA" and not ok["c"], "3 quemas en 12 -> NO SE CONFIRMA")
    v, ok = decide(100, 300.0, per, {}, 3.25)
    check(v == "NO SE CONFIRMA" and not ok["a"], "total 300 - 3,25 x 100 = -25 -> NO SE CONFIRMA")
    per7 = dict(per)
    per7["Q7"] = (50, -1.0)
    v, ok = decide(100, 1000.0, per7, {}, 3.25)
    check(v == "NO SE CONFIRMA" and not ok["b"], "gana en 7 de 12 -> NO SE CONFIRMA")
    check(decide(29, 1000.0, per, {}, 3.25)[0] == "MUESTRA INSUFICIENTE", "29 operaciones -> MUESTRA INSUFICIENTE")
    check(decide(100, 1000.0, {f"Q{i}": (50 if i < 5 else 39, 10.0) for i in range(12)}, {}, 3.25)[0] == "MUESTRA INSUFICIENTE",
          "5 trimestres completos -> MUESTRA INSUFICIENTE")
    check(quarter_of(date(2026, 3, 31)) == "2026-T1" and quarter_of(date(2026, 4, 1)) == "2026-T2" and quarter_of(date(2026, 12, 10)) == "2026-T4", "trimestres calendario")

    # 8) run_days: con una operación por día es run_account (sin protección) y run_protected (con protección).
    rng = random.Random(97531)
    same_a = same_p = 0
    kinds = collections.Counter()
    for k in range(400):
        acct = a25 if k % 2 else a50
        seq = []
        for i in range(rng.randint(20, 220)):
            x = rng.random()
            if x < 0.4:
                seq.append(None)
            elif x < 0.70:
                seq.append((-acct["risk"] - rng.randint(0, 10), -acct["risk"] - rng.randint(10, 20)))
            else:
                seq.append((acct["reward"] * rng.choice((0.5, 1.0, 1.0)), -rng.randint(0, int(acct["risk"]))))
        days = [[x] if x else [] for x in seq]
        ra, rb = bt.run_account(acct, seq), run_days(acct, days)
        same_a += (ra["result"], ra["day"], ra["trades"], round(ra["balance"], 6)) == (rb["result"], rb["day"], rb["trades"], round(rb["balance"], 6))
        pa, pb = em.run_protected(acct, seq), run_days(acct, days, em.PROTECT)
        same_p += (pa["result"], pa["day"], pa["trades"], round(pa["balance"], 6)) == (pb["result"], pb["day"], pb["trades"], round(pb["balance"], 6))
        kinds[ra["result"]] += 1
        kinds["P_" + pa["result"]] += 1
    check(same_a == 400 and same_p == 400 and kinds["QUEMADA"] > 20 and kinds["PASA"] > 20 and kinds["P_FRENADA"] > 20,
          f"run_days = run_account ({same_a}/400) y = run_protected ({same_p}/400) con una operación por día [{dict(kinds)}]")
    lose = (-126.0, -126.0)
    r = run_days(a25, [[lose, lose]] * 3 + [[lose, lose]])
    check(r["result"] == "QUEMADA" and r["day"] == 4 and r["trades"] == 8 and abs(r["balance"] - 23992.0) < 1e-9,
          "25K con dos pérdidas de 126 por día: la octava (segunda del cuarto día) quema (25.000 - 8 x 126 = 23.992 <= 24.000)")
    r = run_days(a25, [[lose, lose]] * 4, em.PROTECT)
    check(r["result"] == "FRENADA" and r["day"] == 4 and r["trades"] == 7 and abs(r["balance"] - (25000 - 7 * 126)) < 1e-9,
          f"con protección: la séptima abre (margen 244 >= 150) y la octava no (margen 118): FRENADA el día 4 con 7 operaciones [{r}]")
    r = run_days(a25, [[(700.0, -10.0), (-126.0, -126.0)], [(700.0, -10.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 26274.0) < 1e-9, "consistencia: 1.274 de ganancia con un mejor día de 700 (55 %) todavía no pasa")
    r = run_days(a25, [[(300.0, -5.0), (300.0, -5.0)], [(350.0, -5.0)], [(350.0, -5.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 26300.0) < 1e-9,
          "dos ganadoras el mismo día son UN día para la consistencia: mejor día 600 de 1.300 (46 %) no pasa")
    r = run_days(a25, [[(300.0, -5.0)], [(300.0, -5.0)], [(350.0, -5.0)], [(350.0, -5.0)]])
    check(r["result"] == "PASA" and r["day"] == 4, "CONTROL: las mismas cuatro en días separados (mejor día 350 de 1.300 = 27 %) pasan el día 4")
    nodll = dict(a25, dll=0.0)
    r = run_days(nodll, [[(-100.0, -990.0), (500.0, -20.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 25400.0) < 1e-9, "sin tope diario: lo peor de la primera (-990) no llega al límite (24.000) y sigue")
    r = run_days(a25, [[(-100.0, -100.0), (500.0, -900.0)]])
    check(r["result"] == "SIN_TERMINAR" and abs(r["balance"] - 24400.0) < 1e-9,
          "25K con tope diario 600: la segunda llega a -1.000 en el día -> corte por DLL, el día queda en -600 y no quema (24.400 > 24.000)")
    r = run_days(nodll, [[(-100.0, -100.0), (500.0, -900.0)]])
    check(r["result"] == "QUEMADA", "sin tope diario, el mismo día quema (25.000 - 100 - 900 = 24.000 <= 24.000): el ORDEN dentro del día cuenta")
    r = run_days(nodll, [[(500.0, -900.0), (-100.0, -100.0)]])
    check(r["result"] == "SIN_TERMINAR", "CONTROL NEGATIVO: en el otro orden (primero la que llega a -900 y cierra en +500) no quema")

    print(f"Autoprueba {VERSION} (escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + " | ".join(fails) if fails else ""))
    return 0 if not fails else 1


def synthetic_db(root, first=date(2025, 1, 5), last=date(2026, 6, 26), seed=2468):
    """Base de minutos y diarias SINTÉTICA (paseo al azar, sin ventaja) con el formato de NinjaTrader, para ensayar la corrida entera."""
    rng = random.Random(seed)
    folder = os.path.join(root, "minute", "MNQ 03-26")
    os.makedirs(folder)
    os.makedirs(os.path.join(root, "day", "MNQ 03-26"))
    px, sess, d = 80000, {}, first
    while d <= last:
        wd = d.weekday()
        mins = (list(range(0, 180)) if wd <= 4 else []) + (list(range(600, 1090)) if wd <= 4 else []) + (list(range(1260, 1440)) if wd in NIGHT_WEEKDAYS else [])
        bars = []
        for m in mins:
            k = 6 if 600 <= m < 1090 else 2
            o = px
            px = o + rng.randint(-k, k)
            h, l, v = max(o, px) + rng.randint(0, 2), min(o, px) - rng.randint(0, 2), rng.randint(1, 500)
            close_dt = datetime(d.year, d.month, d.day) + timedelta(minutes=m + 1)
            bars.append((close_dt, o, h, l, px, v))
            t = int((close_dt - nm.EPOCH).total_seconds()) * 10_000_000
            td = nm.trade_date_of(nm.ny_of_local(t - nm.UNIT_MIN))
            s = sess.get(td)
            if s is None:
                sess[td] = [o, h, l, px, v]
            else:
                s[1], s[2], s[3], s[4] = max(s[1], h), min(s[2], l), px, s[4] + v
        if bars:
            with open(os.path.join(folder, f"{d:%Y%m%d}.Last.ncd"), "wb") as f:
                f.write(enc_minutes(0.25, bars))
        d += DAY
    tds = sorted(sess)
    t0 = int((datetime(tds[0].year, tds[0].month, tds[0].day) - nm.EPOCH).total_seconds()) * 10_000_000
    out = struct.pack("<iddq", 1, 0.25, sess[tds[0]][0] * 0.25, t0)
    for td in tds:
        o, h, l, c, v = sess[td]
        t = int((datetime(td.year, td.month, td.day) - nm.EPOCH).total_seconds()) * 10_000_000
        out += struct.pack("<qddddq", t, o * 0.25, h * 0.25, l * 0.25, c * 0.25, v)
    with open(os.path.join(root, "day", "MNQ 03-26", "2025.Last.ncd"), "wb") as f:
        f.write(out)


def dry_run():
    """La corrida ENTERA (lector, noches, señales, simuladores, cuentas, comparación con NY, variante, archivos) sobre una base SINTÉTICA
    al azar: comprueba que el estudio corre de punta a punta sin tocar los datos reales."""
    lines = []
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "db")
        synthetic_db(db)
        verdict = run_study(["--db", db], lines.append, tmp)
        with open(os.path.join(tmp, "e2s_asia_operaciones.csv"), newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    use_ny_constants()
    for x in lines:
        print(x)
    ok = verdict in ("CONFIRMA", "NO SE CONFIRMA") and len(rows) > 100 and {r["variante"] for r in rows} == {"PRINCIPAL", "N"}
    print(f"ENSAYO {VERSION} sobre una base SINTÉTICA al azar (los números de arriba NO son resultados): veredicto de mentira {verdict}, "
          f"{len(rows)} filas de operaciones -> " + ("OK" if ok else "REVISAR"))
    return 0 if ok else 1


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--ensayo" in argv:
        return dry_run()
    out_dir =argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidencia")
    lines = []

    def say(x):
        print(x, flush=True)
        lines.append(x)
    say(f"{VERSION} — corrida {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local)")
    verdict = run_study(argv, say, out_dir)
    say("")
    say(f"VEREDICTO (ficha): {verdict}")
    with open(os.path.join(out_dir, "e2s_asia_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if verdict != "SIN DATOS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
