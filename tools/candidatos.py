"""CANDIDATOS (CAND-v1) — E2, E1-v2 y la noche (ON-v1) pasados a operaciones, solos y sumados a H2. Simulación: NO valida una ventaja.

Ficha fijada el 03/12/2026 (09:20 ART) ANTES de correrla (README, sección «Candidatos — CAND-v1»). Los niveles son los de cada
estudio; no hay parámetros nuevos. Cambiarla después de ver resultados es sobreajuste.

  E2S-v1  evento E2 (EST-v1): ruptura por 1 tick del máximo / mínimo RTH de ayer antes de las 15:30. A FAVOR: a mercado en ese
          segundo (nivel +/- 1 tick, más 1 de deslizamiento). Stop nivel - 2U, objetivo nivel + 2U, 60 minutos.
  E1S-v1  evento E1-v2: ruptura del IB por 1 tick desde las 10:30. A FAVOR: borde +/- 1 tick más 1 de deslizamiento.
          Stop A (borde - techo(0,6 x IB)), objetivo borde + techo(0,5 x IB), hasta las 15:55.
  ONR-v1  evento ON-v1: toque del máximo / mínimo de la noche antes de las 15:30. EN CONTRA: a mercado en el nivel con 1 tick
          de deslizamiento en contra. Stop nivel + 2U (más allá), objetivo nivel - 2U (adentro), 60 minutos.
  Uno por día y por setup: el primer evento. 2U en ticks = piso(2U + 0,5). Barras de 1 segundo; en el segundo de la entrada solo
  se mira el stop. Días: los evaluables de BT-v1 (los de evidencia/backtest_dias.csv), para sumarlos con H2 día por día.

Tres lecturas:
  1) Setup en R: stop, objetivo y tiempo propios, sin plantilla; por contrato, con el espejo (dirección contraria) como control.
  2) Plantillas (gestión de BT-v1 sin cambios): plan 250/350 (Only50K x2/x5/x10) y 150/250 (x1/x2/x3/x6), la de más contratos
     cuyo stop cubre el stop estructural; stop y objetivo de la plantilla; stop móvil al 50 %; salida 15:55. 50K desde el primer día.
  3) Juntos con H2: suma del día; lo peor del día = suma de lo peor de cada operación (conservador). Desde el primer día y con el
     Monte Carlo de PASE-v1 (misma semilla, días sueltos, escenario medido).
Regla para sumar un candidato al bot (modo Observar): que con plantillas gane en los DOS contratos y que la 50K con H2 + el
candidato no se queme desde el primer día. Con menos de 30 operaciones por contrato sigue NO VALIDADO.

Uso:
  python -I -X utf8 tools/candidatos.py --historia evidencia/historia_niveles.csv [--dir evidencia] [--salida evidencia]
         [--dias evidencia/backtest_dias.csv] [--comision-mnq 1.0] [--caminos 10000]
  python -I -X utf8 tools/candidatos.py --autoprueba
"""
import csv
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import contexto  # noqa: E402
import e1  # noqa: E402
import estudios  # noqa: E402
import fase_b  # noqa: E402
import noche  # noqa: E402
import pase_50k  # noqa: E402
import segundos  # noqa: E402
import setups  # noqa: E402

VERSION = "CAND-v1"
SETUPS = ("E2S-v1", "E1S-v1", "ONR-v1")
BASE = "H2-v1"
TICK = fase_b.TICK
SLIP = fase_b.SLIPPAGE_TICKS
RACE_S = estudios.E2_MAX_S            # 60 minutos
EXIT_S = fase_b.EXIT_END * 60         # 15:55 ET
RACE_U = estudios.E2_RACE_U           # 2U
E1_STOP = "A"                         # la opción de stop elegida por el usuario para E1-v2
MIN_N = fase_b.MIN_N
CONTROL_REPS = 2000
PLANS = [("50K", "250/350"), ("50K-150", "150/250")]
ABBR = {"MNQ_DEC26": "DEC", "MNQ_SEP26": "SEP", "MNQ_JUN26": "JUN", "MNQ_MAR26": "MAR"}


# ---------------------------------------------------------------- señales
def first_event(cands):
    """El primer evento del día (por segundo) entre los lados. Dos lados en el mismo segundo: ninguno."""
    cands = sorted((c for c in cands if c is not None), key=lambda c: c["s"])
    if not cands:
        return None, "sin_evento"
    if len(cands) > 1 and cands[0]["s"] == cands[1]["s"]:
        return None, "dos_lados_en_el_mismo_segundo"
    return cands[0], "evento"


def make_signal(setup, secs, ev_s, d, entry, stop, target, limit_s, breakout, note=""):
    """Señal común: entrada a mercado en el segundo ev_s (dirección d), con stop y objetivo propios y tiempo límite limit_s."""
    i = next(k for k, b in enumerate(secs) if b.s == ev_s)
    fill = secs[i]
    after_all = secs[i + 1:]
    limit_s = min(limit_s, EXIT_S)
    sig = dict(setup=setup, side="COMPRA" if d > 0 else "VENTA", direction=d, entry=entry, stop=stop, target=target,
               risk=(entry - stop) * d, reward=(target - entry) * d, entry_ny=fill.ny, entry_s=ev_s, fill=fill, after_all=after_all,
               after_own=[x for x in after_all if x.s < limit_s], limit_s=limit_s, breakout=breakout, note=note)
    sig.update(own_result(sig, d, stop, target))
    m = own_result(sig, -d, entry + d * sig["risk"], entry - d * sig["reward"])
    sig["R"], sig["R_espejo"] = sig["ticks"] / sig["risk"], m["ticks"] / sig["risk"]
    return sig


def own_result(sig, d, stop, target):
    """Resultado con stop y objetivo propios (setups.bracket). Tiempo límite de 60 min: sale al cierre del último segundo con
    deslizamiento (TIEMPO_60). En una entrada por ruptura, tocar el stop en el segundo de la entrada no tiene orden conocido."""
    res = setups.bracket(sig["entry"], stop, target, d, sig["after_own"], fill_bar=sig["fill"])
    if res["reason"] == "FIN_DATOS" and sig["limit_s"] < EXIT_S:
        res["reason"] = "TIEMPO_60"
    if sig["breakout"] and res["reason"] == "STOP" and res["ny"] == sig["fill"].ny:
        res["ambiguous"] = True
    return dict(reason=res["reason"], exit=res["exit"], exit_ny=res["ny"], ticks=res["ticks"], ambiguous=bool(res["ambiguous"]))


def e2s_signal(secs, prev_high, prev_low, u):
    cands = []
    for dd, lvl in ((+1, prev_high), (-1, prev_low)):
        ev, _ = estudios.e2_side(secs, lvl, dd, u)
        if ev:
            cands.append(dict(s=segundos.rth_second(ev["evento_ny"]), level=lvl, d=dd, study=ev["resultado"]))
    ev, why = first_event(cands)
    if ev is None:
        return None, why
    two_u = fase_b.scaled(u, RACE_U)
    d, lvl = ev["d"], ev["level"]
    return make_signal("E2S-v1", secs, ev["s"], d, lvl + d * (1 + SLIP), lvl - d * two_u, lvl + d * two_u, ev["s"] + RACE_S, True,
                       note=f"E2 {'máximo' if d > 0 else 'mínimo'} de ayer; estudio {ev['study']}"), "evento"


def e1s_signal(secs, ibh, ibl):
    ev, why = e1.e1_day(secs, ibh, ibl, E1_STOP)
    if ev is None:
        return None, why
    d = ev["direction"]
    edge = ibh if d > 0 else ibl
    return make_signal("E1S-v1", secs, segundos.rth_second(ev["ruptura_ny"]), d, edge + d * (1 + SLIP), ev["stop"], ev["objetivo"], EXIT_S, True,
                       note=f"IB {(ibh - ibl) * TICK:.2f} pts; estudio {ev['resultado']}"), "evento"


def onr_signal(secs, night_high, night_low, u):
    cands = []
    for dd, lvl in ((+1, night_high), (-1, night_low)):
        ev, _ = noche.on_side(secs, lvl, dd, u)
        if ev:
            cands.append(dict(s=ev["evento_s"], level=lvl, d=dd, study=ev["resultado"]))
    ev, why = first_event(cands)
    if ev is None:
        return None, why
    two_u = fase_b.scaled(u, RACE_U)
    dd, lvl = ev["d"], ev["level"]
    d = -dd                                                   # en contra del toque: venta en el máximo, compra en el mínimo
    return make_signal("ONR-v1", secs, ev["s"], d, lvl - dd * SLIP, lvl + dd * two_u, lvl - dd * two_u, ev["s"] + RACE_S, False,
                       note=f"{'máximo' if dd > 0 else 'mínimo'} de la noche; estudio {ev['study']}"), "evento"


def template_result(sig, tpl, commission):
    """Gestión de BT-v1 con la plantilla tpl desde el segundo de la entrada: (resultado, espejo, neto, peor, neto espejo, peor espejo, comisión)."""
    d = sig["direction"]
    r = bt.simulate_atm(sig["after_all"], d, None, tpl, entry_tk=sig["entry"], fill_bar=sig["fill"])
    m = bt.simulate_atm(sig["after_all"], -d, None, tpl, entry_tk=sig["entry"], fill_bar=sig["fill"])
    net, worst, comm = bt.usd_result(r, tpl, commission)
    mnet, mworst, _ = bt.usd_result(m, tpl, commission)
    return r, m, net, worst, mnet, mworst, comm


def combine(parts):
    """Suma de las operaciones de un día: tuplas (neto, peor, neto_espejo, peor_espejo, cantidad, comisión) o None."""
    xs = [p for p in parts if p is not None]
    if not xs:
        return None
    return tuple(sum(x[k] for x in xs) for k in range(6))


def combine_ordered(trades):
    """Un día con el ORDEN REAL de sus operaciones: [(segundo de entrada, segundo de salida, neto, peor)] -> (neto, peor del día) o
    None. Operaciones que no se pisan en el tiempo van una después de la otra: lo peor del día es el punto más bajo del recorrido
    (lo ya cerrado más lo peor de la que está abierta). Las que estuvieron abiertas a la vez siguen sumando su peor (conservador).
    Lectura agregada el 03/12/2026 DESPUÉS de ver la prueba ciega (no reemplaza a la suma fijada en la ficha): la suma quemó la 50K
    por USD 8,50 un día en que las dos operaciones estuvieron separadas por más de tres horas."""
    xs = sorted(t for t in trades if t is not None)
    if not xs:
        return None
    cum, low, i = 0.0, 0.0, 0
    while i < len(xs):
        end, net, worst = xs[i][1], xs[i][2], xs[i][3]
        j = i + 1
        while j < len(xs) and xs[j][0] <= end:          # se pisa con el grupo abierto: se suma
            end, net, worst = max(end, xs[j][1]), net + xs[j][2], worst + xs[j][3]
            j += 1
        low = min(low, cum + worst)
        cum += net
        i = j
    return cum, min(low, cum)


def clock_s(text):
    """'HH:MM', 'HH:MM:SS' o 'yyyy-mm-dd HH:MM:SS' (hora de Nueva York) -> segundos desde las 09:30."""
    p = [int(x) for x in text.strip().split(" ")[-1].split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0) - segundos.RTH0


# ---------------------------------------------------------------- historia
def evaluate(hist_path, ev_dir, dates):
    """{setup: {fecha: señal}}, {setup: {fecha: motivo}}, {fecha: contrato} para las fechas pedidas (días evaluables de BT-v1)."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    secs = segundos.load_for(hist_path, ev_dir, set(dates))
    prev_of = {d: fase_b.prev_weekday(date.fromisoformat(d)).isoformat() for d in dates}
    night_files, bar_files = {}, {}
    for d in dates:
        night_files.setdefault(rth[d]["minutos"], set()).add(d)
        p = prev_of[d]
        if p in rth:
            bar_files.setdefault(rth[p]["minutos"], set()).add(p)
    night, bars = {}, {}
    for fname, ds in night_files.items():
        night.update(contexto.load_night_and_open(os.path.join(ev_dir, fname), ds))
    for fname, ds in bar_files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    sigs = {s: {} for s in SETUPS}
    why = {s: {} for s in SETUPS}
    contract = {}
    for d in dates:
        r = rth[d]
        contract[d] = r.get("contrato", "")
        s = secs.get(d)
        p = prev_of[d]
        rp = rth.get(p)
        u = fase_b.unit_ticks(bars.get(p) or []) if rp is not None and rp["estado"] == "COMPLETO" and not fase_b.other_contract(r, rp) else None
        if not s:
            for k in SETUPS:
                why[k][d] = "sin_segundos"
            continue
        out = {}
        out["E2S-v1"] = e2s_signal(s, fase_b.tk(rp["maximo"]), fase_b.tk(rp["minimo"]), u) if u is not None else (None, "sin_referencia")
        out["E1S-v1"] = e1s_signal(s, fase_b.tk(r["ibh"]), fase_b.tk(r["ibl"])) if r["ibh"] and r["ibl"] else (None, "sin_ib")
        lv = noche.night_levels(night.get(d, ([], None))[0], d)
        if u is None:
            out["ONR-v1"] = (None, "sin_referencia")
        elif lv is None or not lv[2]:
            out["ONR-v1"] = (None, "noche_incompleta")
        else:
            out["ONR-v1"] = onr_signal(s, lv[0], lv[1], u)
        for k, (sig, w) in out.items():
            why[k][d] = w
            if sig is not None:
                sig["fecha"] = d
                sigs[k][d] = sig
    return sigs, why, contract


# ---------------------------------------------------------------- informe
def es(x, dec=2, signed=True):
    return pase_50k.es_num(x, dec, signed)


def _count(xs):
    out = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def level1(say, name, sg, contracts, contract, summary):
    say(f"1) Setup en R (stop, objetivo y tiempo propios; sin plantilla). Señales: {len(sg)}")
    for label, sub in [("TODOS", list(sg.values()))] + [(ABBR.get(c, c), [s for d, s in sg.items() if contract[d] == c]) for c in contracts]:
        n = len(sub)
        if not n:
            say(f"   {label:6} sin señales")
            summary.append([VERSION, name, "setup_R", label, 0, "", "", "", "", ""])
            continue
        mean, mirror = sum(s["R"] for s in sub) / n, sum(s["R_espejo"] for s in sub) / n
        wins = sum(1 for s in sub if s["ticks"] > 0)
        rs = _count(s["reason"] for s in sub)
        say(f"   {label:6} {n:3d} señales | ganan {wins:3d} ({wins / n:4.0%}) | media {es(mean, 2)} R | espejo {es(mirror, 2)} R | "
            + " · ".join(f"{k} {v}" for k, v in sorted(rs.items())) + f" | ambiguas {sum(1 for s in sub if s['ambiguous'])}"
            + (" | MUESTRA CHICA" if n < MIN_N else ""))
        summary.append([VERSION, name, "setup_R", label, n, wins, f"{mean:.3f}", f"{mirror:.3f}", "", ""])


def level2(say, name, sg, dates, contracts, contract, acct, plan, commission, rows, days_rows, summary):
    """Plantillas del plan en la 50K. Devuelve {fecha: (neto, peor, neto_espejo, peor_espejo, cantidad, comisión)}."""
    tpls = bt.templates_for(acct)
    say(f"2) Plantillas {plan} ({', '.join(t.name for t in tpls)}), gestión BT-v1, cuenta {acct['name']}")
    day, skipped, trades, times = {}, [], [], {}
    for d in dates:
        s = sg.get(d)
        if s is None:
            days_rows.append([VERSION, name, acct["name"], "T50", d, "SIN_SENAL", "", "", "", "", "", "", ""])
            continue
        tpl = bt.choose_template(tpls, s["risk"])
        if tpl is None:
            skipped.append(d)
            days_rows.append([VERSION, name, acct["name"], "T50", d, "NO_OPERA_ESTRUCTURA", "-", "", "", "", "", "", ""])
            rows.append([VERSION, name, acct["name"], d, contract[d], s["side"], s["entry_ny"], f"{s['entry'] * TICK:.2f}", f"{s['stop'] * TICK:.2f}",
                         f"{s['target'] * TICK:.2f}", s["risk"], s["reason"], f"{s['R']:.3f}", f"{s['R_espejo']:.3f}", int(s["ambiguous"]), "-", "", "",
                         "", "NO_OPERA_ESTRUCTURA", "", "", "", "", s["note"]])
            continue
        r, m, net, worst, mnet, mworst, comm = template_result(s, tpl, commission)
        day[d] = (net, worst, mnet, mworst, tpl.qty, comm)
        times[d] = (s["entry_s"], clock_s(r["ny"]) if r["ny"] else EXIT_S)
        trades.append((d, s, tpl, r, net))
        days_rows.append([VERSION, name, acct["name"], "T50", d, "OPERA", tpl.name, tpl.qty, f"{net:.2f}", f"{worst:.2f}", f"{mnet:.2f}",
                          f"{mworst:.2f}", f"{comm:.2f}"])
        rows.append([VERSION, name, acct["name"], d, contract[d], s["side"], s["entry_ny"], f"{s['entry'] * TICK:.2f}", f"{s['stop'] * TICK:.2f}",
                     f"{s['target'] * TICK:.2f}", s["risk"], s["reason"], f"{s['R']:.3f}", f"{s['R_espejo']:.3f}", int(s["ambiguous"]), tpl.name, tpl.qty,
                     r["ny"], f"{r['exit'] * TICK:.2f}", r["reason"], r["ticks"], f"{net:.2f}", f"{worst:.2f}", f"{mnet:.2f}", s["note"]])
    n = len(trades)
    say(f"   Operaciones {n} | sin operar porque la estructura supera el stop más amplio: {len(skipped)}")
    per = {}
    for label, sub in [("TODOS", trades)] + [(ABBR.get(c, c), [t for t in trades if contract[t[0]] == c]) for c in contracts]:
        k = len(sub)
        tot = sum(t[4] for t in sub)
        wins = sum(1 for t in sub if t[4] > 0)
        per[label] = (k, tot)
        if not k:
            say(f"   {label:6} sin operaciones")
        else:
            rs = _count(t[3]["reason"] for t in sub)
            say(f"   {label:6} {k:3d} operaciones | ganan {wins:3d} ({wins / k:4.0%}) | total USD {es(tot)} | media {es(tot / k)} | "
                + " · ".join(f"{a} {b}" for a, b in sorted(rs.items())) + (" | MUESTRA CHICA" if k < MIN_N else ""))
        summary.append([VERSION, name, "plantillas_" + acct["name"], label, k, wins, f"{tot:.2f}", "", "", ""])
    seq = [None if d not in day else (day[d][0], day[d][1]) for d in dates]
    full = bt.run_account(acct, seq)
    say(f"   50K desde el primer día: {full['result']} en el día {full['day']} con {full['trades']} operaciones | saldo {es(full['balance'], 2, False)}")
    if n:
        rng = random.Random(24680)
        tot_real = sum(t[4] for t in trades)
        ge = 0
        ctrl = {"PASA": 0, "QUEMADA": 0, "SIN_TERMINAR": 0}
        for _ in range(CONTROL_REPS):
            pick = [None if d not in day else ((day[d][0], day[d][1]) if rng.random() < 0.5 else (day[d][2], day[d][3])) for d in dates]
            ctrl[bt.run_account(acct, pick)["result"]] += 1
            ge += sum(p[0] for p in pick if p is not None) >= tot_real - 1e-9
        say(f"   Control con dirección al azar ({CONTROL_REPS} repeticiones): quema {ctrl['QUEMADA'] / CONTROL_REPS:.0%} | "
            f"fracción del control con total >= real: {ge / CONTROL_REPS:.2f}")
        summary.append([VERSION, name, "plantillas_" + acct["name"], "cuenta", n, "", f"{tot_real:.2f}", full["result"], full["day"], f"{ge / CONTROL_REPS:.2f}"])
    return day, per, times


def load_times(ops_path, version, setup, cuenta):
    """{fecha: (segundo de entrada, segundo de salida)} de las operaciones de un setup en backtest_operaciones.csv."""
    out = {}
    if not os.path.exists(ops_path):
        return out
    with open(ops_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["version"] == version and r["setup"] == setup and r["cuenta"] == cuenta and r["usd_neto"] != "" and r["entrada_ny"] and r["salida_ny"]:
                out[r["fecha"]] = (clock_s(r["entrada_ny"]), clock_s(r["salida_ny"]))
    return out


def ordered_days(parts, dates):
    """Secuencia para run_account con el orden real de las operaciones de cada día. parts: [(días, horas)]. Una operación sin
    hora conocida se considera abierta todo el día (se suma con las demás)."""
    out = []
    for d in dates:
        ts = []
        for days, times in parts:
            x = days.get(d)
            if x is not None:
                t = times.get(d) or (0, 10 ** 9)
                ts.append((t[0], t[1], x[0], x[1]))
        out.append(combine_ordered(ts))
    return out


def level3(say, title, parts, dates, acct, paths, summary, key):
    """Suma de varios setups en la 50K: desde el primer día y Monte Carlo PASE-v1 (días sueltos, medido). parts: [(días, horas)]."""
    days = [combine([p.get(d) for p, _ in parts]) for d in dates]
    ops = sum(1 for p, _ in parts for d in dates if p.get(d) is not None)
    active = sum(1 for d in days if d is not None)
    tot = sum(d[0] for d in days if d is not None)
    full = bt.run_account(acct, [None if d is None else (d[0], d[1]) for d in days])
    real = bt.run_account(acct, ordered_days(parts, dates))
    outs = pase_50k.simulate(days, acct, "A", "E1", 0.0, paths, pase_50k.HORIZON, pase_50k.SEED, with_dd=False)
    row = pase_50k.summarize(outs)
    say(f"   {title:22} {ops:3d} oper. en {active:3d} de {len(dates)} días | total {es(tot):>10} | por día {es(tot / len(dates)):>7} | "
        f"desde el día 1: {full['result']:12} día {full['day']:3d}"
        + ("" if (real["result"], real["day"]) == (full["result"], full["day"]) else f" [con el orden real: {real['result']} día {real['day']}]")
        + " | pasa 60/120/250/500 d: " + " / ".join(pase_50k.es_pc(row[f'pasa_{h}']) for h in (60, 120, 250, 500))
        + f" | quema 500 d: {pase_50k.es_pc(row['quema_500'])} | mediana hasta pasar: {row['dias_mediana'] if row['dias_mediana'] is not None else '-'} días")
    summary.append([VERSION, key, "juntos_" + acct["name"], title, ops, "", f"{tot:.2f}", full["result"], full["day"],
                    ";".join(f"{row[f'pasa_{h}']:.4f}" for h in (60, 120, 250, 500)) + f";quema500={row['quema_500']:.4f};orden_real={real['result']}:{real['day']}"])
    return dict(total=tot, result=full["result"], day=full["day"], row=row, real=real)


SUMMARY_COLS = ["version", "setup", "lectura", "division", "n", "ganadoras", "total_o_media", "aux1", "aux2", "aux3"]
OPS_COLS = ["version", "setup", "cuenta", "fecha", "contrato", "lado", "entrada_ny", "entrada", "stop_propio", "objetivo_propio", "riesgo_ticks",
            "motivo_propio", "R_propio", "R_espejo", "ambiguo_propio", "plantilla", "cantidad", "salida_ny", "salida", "motivo", "ticks_por_contrato",
            "usd_neto", "peor_flotante_usd", "usd_espejo", "nota"]


def run(hist_path, ev_dir, out_dir, dias_path, commission, paths):
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    base = {}
    dates = None
    base_times = {}
    for cuenta, _ in PLANS:
        ds, days = pase_50k.load_days(dias_path, BASE, cuenta)
        if dates is not None and ds != dates:
            raise ValueError("backtest_dias.csv: las cuentas no tienen las mismas fechas")
        dates = ds
        base[cuenta] = {d: x for d, x in zip(ds, days) if x is not None}
        base_times[cuenta] = load_times(os.path.join(os.path.dirname(os.path.abspath(dias_path)), "backtest_operaciones.csv"), bt.VERSION, BASE, cuenta)
    say(f"CANDIDATOS {VERSION} — E2, E1-v2 y la noche como operaciones, solos y sumados a {BASE} (simulación; NO valida una ventaja)")
    say(f"Días: {len(dates)} evaluables de BT-v1 ({dates[0]} a {dates[-1]}) | comisión supuesta USD {commission:.2f} por MNQ | "
        "1 tick de deslizamiento en entradas, stops y salidas por tiempo | barras de 1 segundo")
    sigs, why, contract = evaluate(hist_path, ev_dir, dates)
    contracts = sorted(set(contract.values()))
    say("Contratos: " + ", ".join(f"{ABBR.get(c, c)} = {c} ({sum(1 for d in dates if contract[d] == c)} días)" for c in contracts))
    rows, days_rows, summary = [], [], []
    cand_days = {cuenta: {} for cuenta, _ in PLANS}
    cand_times = {cuenta: {} for cuenta, _ in PLANS}
    per_contract = {cuenta: {} for cuenta, _ in PLANS}
    for name in SETUPS:
        sg = sigs[name]
        say("")
        say(f"################ {name} ################")
        say("Días sin señal: " + (", ".join(f"{k}={v}" for k, v in sorted(_count(w for w in why[name].values() if w != "evento").items())) or "ninguno"))
        level1(say, name, sg, contracts, contract, summary)
        for cuenta, plan in PLANS:
            acct = pase_50k.account(cuenta)
            cand_days[cuenta][name], per_contract[cuenta][name], cand_times[cuenta][name] = level2(say, name, sg, dates, contracts, contract, acct, plan,
                                                                                                   commission, rows, days_rows, summary)
    say("")
    say(f"################ 3) JUNTOS CON {BASE} — 50K desde el primer día y Monte Carlo PASE-v1 ({paths} caminos de {pase_50k.HORIZON} días, "
        f"días sueltos, semilla {pase_50k.SEED}) ################")
    say("Lo peor del día = suma de lo peor de cada operación (conservador; es la regla de la ficha). Entre corchetes, si cambia, el resultado con el "
        "ORDEN REAL de las operaciones del día (lectura agregada el 03/12 después de la prueba ciega: no reemplaza a la de la ficha).")
    verdict = {}
    for cuenta, plan in PLANS:
        acct = pase_50k.account(cuenta)
        say(f"--- plan {plan} (cuenta {cuenta})")
        b = (base[cuenta], base_times[cuenta])
        cs = {n: (cand_days[cuenta][n], cand_times[cuenta][n]) for n in SETUPS}
        level3(say, f"{BASE} solo", [b], dates, acct, paths, summary, BASE)
        for name in SETUPS:
            level3(say, f"{name} solo", [cs[name]], dates, acct, paths, summary, name)
        for name in SETUPS:
            j = level3(say, f"{BASE} + {name}", [b, cs[name]], dates, acct, paths, summary, BASE + "+" + name)
            verdict[(cuenta, name)] = j
        level3(say, f"{BASE} + los tres", [b] + [cs[n] for n in SETUPS], dates, acct, paths, summary, BASE + "+todos")
    say("")
    say("################ 4) POR CONTRATO — la 50K empieza el primer día de cada contrato (así se lee un contrato nuevo, sin mezclarlo) ################")
    for cuenta, plan in PLANS:
        acct = pase_50k.account(cuenta)
        for c in contracts:
            ds = [d for d in dates if contract[d] == c]
            lab = ABBR.get(c, c)
            say(f"--- plan {plan} · {lab} ({c}): {len(ds)} días, {ds[0]} a {ds[-1]}" + (" | MENOS DE 30 DÍAS: insuficiente" if len(ds) < 30 else ""))
            b = (base[cuenta], base_times[cuenta])
            combos = [(f"{BASE} solo", [b])]
            for name in SETUPS:
                c2 = (cand_days[cuenta][name], cand_times[cuenta][name])
                combos += [(f"{name} solo", [c2]), (f"{BASE} + {name}", [b, c2])]
            for title, parts in combos:
                days = [combine([p.get(d) for p, _ in parts]) for d in ds]
                ops = sum(1 for p, _ in parts for d in ds if p.get(d) is not None)
                tot = sum(d[0] for d in days if d is not None)
                full = bt.run_account(acct, [None if d is None else (d[0], d[1]) for d in days])
                real = bt.run_account(acct, ordered_days(parts, ds))
                say(f"   {title:22} {ops:3d} oper. | total {es(tot):>10} | 50K: {full['result']:12} día {full['day']:3d} | saldo {es(full['balance'], 2, False)}"
                    + ("" if (real["result"], real["day"]) == (full["result"], full["day"])
                       else f" [con el orden real: {real['result']} día {real['day']}, saldo {es(real['balance'], 2, False)}]"))
                summary.append([VERSION, title, "contrato_" + cuenta, lab, ops, "", f"{tot:.2f}", full["result"], full["day"],
                                f"dias={len(ds)};orden_real={real['result']}:{real['day']}"])
    say("")
    say("################ REGLA PARA SUMAR UN CANDIDATO AL BOT (fijada antes de correr) ################")
    say("Con plantillas tiene que ganar en TODOS los contratos, y la 50K con H2 + el candidato no puede quemarse desde el primer día.")
    for cuenta, plan in PLANS:
        for name in SETUPS:
            per = per_contract[cuenta][name]
            parts = [(ABBR.get(c, c), per.get(ABBR.get(c, c), (0, 0.0))) for c in contracts]
            both = len(parts) >= 2 and all(k > 0 and tot > 0 for _, (k, tot) in parts)
            j = verdict[(cuenta, name)]
            ok = both and j["result"] != "QUEMADA"
            small = any(k < MIN_N for _, (k, tot) in parts)
            say(f"   plan {plan} · {name}: " + " | ".join(f"{lab} {k} oper. USD {es(tot)}" for lab, (k, tot) in parts)
                + f" | H2 + {name}: {j['result']} -> " + ("CUMPLE" if ok else "NO CUMPLE") + (" (NO VALIDADO: menos de 30 operaciones en algún contrato)" if ok and small else "")
                + ("" if j["real"]["result"] == j["result"] else f" [con el orden real de las operaciones: {j['real']['result']} día {j['real']['day']}]"))
            summary.append([VERSION, name, "regla_" + cuenta, "CUMPLE" if ok else "NO_CUMPLE", "", "", "", j["result"], "", ""])
    os.makedirs(out_dir, exist_ok=True)
    for fname, cols, data in (("candidatos_operaciones.csv", OPS_COLS, rows), ("candidatos_dias.csv", bt.DAYS_COLS, days_rows),
                              ("candidatos_resumen.csv", SUMMARY_COLS, summary)):
        with open(os.path.join(out_dir, fname), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(data)
    with open(os.path.join(out_dir, "candidatos_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"candidatos.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    say("Archivos: evidencia\\candidatos_resultados.txt, candidatos_operaciones.csv, candidatos_dias.csv, candidatos_resumen.csv")
    return 0


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def sb(s, o, h, l, c):
        b = segundos.SBar()
        hh, rem = divmod(segundos.RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", o, h, l, c
        return b

    # E2S: máximo de ayer 1200, U = 10 -> 2U = 20. Rompe a las 10:36:40 (1201): compra en 1202, stop 1180, objetivo 1220.
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1190, 1200), sb(4100, 1200, 1221, 1195, 1215)]
    s, why = e2s_signal(day, 1200, 1000, 10)
    check(s is not None and s["side"] == "COMPRA" and s["entry"] == 1202 and s["stop"] == 1180 and s["target"] == 1220 and s["risk"] == 22
          and s["reason"] == "OBJETIVO" and s["ticks"] == 18 and abs(s["R"] - 18 / 22) < 1e-12 and s["entry_ny"].endswith("10:36:40"),
          "E2S: compra en 1202 (nivel + 1 + deslizamiento), stop 1180, objetivo 1220 atravesado -> +18 ticks = 0,82 R")
    check(s["R_espejo"] < 0 and not s["ambiguous"], "E2S: el espejo (venta) pierde en ese camino")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1190, 1200), sb(4100, 1200, 1220, 1195, 1215), sb(4200, 1215, 1215, 1180, 1185)]
    s, _ = e2s_signal(day, 1200, 1000, 10)
    check(s["reason"] == "STOP" and s["ticks"] == -23, "E2S: 1220 justo no cuenta como objetivo; toca 1180 -> stop con 1 tick = -23")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1190, 1200), sb(4100, 1200, 1210, 1195, 1205), sb(4000 + RACE_S, 1205, 1300, 1205, 1300)]
    s, _ = e2s_signal(day, 1200, 1000, 10)
    check(s["reason"] == "TIEMPO_60" and s["exit"] == 1204 and s["ticks"] == 2, "E2S: a los 60 minutos sale en el último cierre (1205) - 1 = 1204; lo de después no cuenta")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1179, 1200)]
    s, _ = e2s_signal(day, 1200, 1000, 10)
    check(s["reason"] == "STOP" and s["ambiguous"], "E2S: el segundo de la ruptura también toca el stop -> stop, marcado ambiguo")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(900, 1010, 1010, 999, 1000), sb(4000, 1190, 1201, 1190, 1200)]
    s, _ = e2s_signal(day, 1200, 1000, 10)
    check(s["side"] == "VENTA" and s["entry"] == 998 and s["stop"] == 1020 and s["target"] == 980 and s["entry_ny"].endswith("09:45:00"),
          "E2S: el primer evento del día es el mínimo de ayer -> venta en 998")
    s, why = e2s_signal([sb(0, 1150, 1160, 1140, 1150)], 1200, 1000, 10)
    check(s is None and why == "sin_evento", "E2S: sin ruptura")
    # E1S: IB 1000-1100 (R = 100). Rompe arriba a las 10:33:20: compra en 1102, stop A 1040, objetivo 1150.
    ib = [sb(0, 1050, 1060, 1040, 1050), sb(600, 1050, 1100, 1050, 1090), sb(1200, 1090, 1090, 1000, 1010), sb(3599, 1010, 1050, 1010, 1050)]
    s, _ = e1s_signal(ib + [sb(3800, 1099, 1101, 1095, 1100), sb(4000, 1100, 1151, 1100, 1140)], 1100, 1000)
    check(s["side"] == "COMPRA" and s["entry"] == 1102 and s["stop"] == 1040 and s["target"] == 1150 and s["risk"] == 62 and s["reason"] == "OBJETIVO"
          and s["ticks"] == 48, "E1S: compra en 1102, stop A 1040 (60 % del IB), objetivo 1150 -> +48 ticks")
    s, _ = e1s_signal(ib + [sb(3800, 1001, 1001, 999, 1000), sb(4000, 1000, 1061, 1000, 1060)], 1100, 1000)
    check(s["side"] == "VENTA" and s["entry"] == 998 and s["stop"] == 1060 and s["target"] == 950 and s["reason"] == "STOP" and s["ticks"] == -63,
          "E1S: venta en 998, stop A 1060 -> -63 ticks")
    # ONR: máximo de la noche 1200, U = 10. Toque a las 10:36:40: venta en 1199, stop 1220, objetivo 1180.
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1200, 1190, 1195), sb(4100, 1195, 1210, 1179, 1185)]
    s, _ = onr_signal(day, 1200, 1000, 10)
    check(s["side"] == "VENTA" and s["entry"] == 1199 and s["stop"] == 1220 and s["target"] == 1180 and s["risk"] == 21 and s["reason"] == "OBJETIVO"
          and s["ticks"] == 19 and not s["breakout"], "ONR: venta en 1199 (nivel - deslizamiento), stop 1220, objetivo 1180 atravesado -> +19")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1225, 1190, 1220)]
    s, _ = onr_signal(day, 1200, 1000, 10)
    check(s["reason"] == "STOP" and s["ticks"] == -22 and not s["ambiguous"], "ONR: el segundo del toque llega al stop (pasó por el nivel antes) -> stop, no ambiguo")
    day = [sb(0, 1050, 1060, 1040, 1050), sb(500, 1005, 1005, 1000, 1002), sb(600, 1002, 1021, 1001, 1020)]
    s, _ = onr_signal(day, 1200, 1000, 10)
    check(s["side"] == "COMPRA" and s["entry"] == 1001 and s["stop"] == 980 and s["target"] == 1020 and s["reason"] == "OBJETIVO" and s["ticks"] == 19,
          "ONR: toque del mínimo de la noche -> compra en 1001, objetivo 1020")
    # Plantillas: E2S con estructura de 22 ticks -> Only50K x10 (stop 50, objetivo 70, mueve a +35)
    acct = bt.ACCOUNTS[0]
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1190, 1200), sb(4100, 1200, 1273, 1200, 1270)]
    s, _ = e2s_signal(day, 1200, 1000, 10)
    tpl = bt.choose_template(bt.templates_for(acct), s["risk"])
    r, m, net, worst, mnet, mworst, comm = template_result(s, tpl, 1.0)
    check(tpl.name == "Only50K x10" and r["reason"] == "OBJETIVO" and r["ticks"] == 70 and abs(net - 340.0) < 1e-9 and comm == 10.0,
          "plantilla: Only50K x10 desde 1202, objetivo 1272 atravesado -> 70 ticks x 10 x 0,50 - 10 = 340")
    check(m["reason"] == "STOP" and abs(mnet + 265.0) < 1e-9, "plantilla: el espejo (venta desde 1202) toca su stop 1252 -> -265")
    s2, _ = e1s_signal(ib * 1 + [sb(3800, 1099, 1101, 1095, 1100)], 1100, 1000)
    big = dict(s2, risk=251)
    check(bt.choose_template(bt.templates_for(acct), big["risk"]) is None and bt.choose_template(bt.templates_for(acct), 250).qty == 2,
          "plantilla: una estructura de 251 ticks no entra en ninguna Only50K; 250 entra en x2")
    # Suma del día
    check(combine([None, None]) is None and combine([(100.0, -50.0, -120.0, -130.0, 5, 5.0), None, (-30.0, -80.0, 20.0, -10.0, 2, 2.0)])
          == (70.0, -130.0, -100.0, -140.0, 7, 7.0), "juntos: suma del día y de lo peor")
    # Orden real de las operaciones de un día (el caso del 04/05/2026: E2S 10:39-10:53, +45 / -232,50; H2 14:03-14:08, +110 / -215)
    seq = combine_ordered([(16980, 17300, 110.0, -215.0), (4164, 5020, 45.0, -232.5)])
    check(seq == (155.0, -232.5), "orden real: una después de la otra -> lo peor del día es -232,50 (no la suma -447,50)")
    check(combine_ordered([(100, 300, 45.0, -232.5), (200, 400, 110.0, -215.0)]) == (155.0, -447.5), "orden real: abiertas a la vez -> se suma lo peor")
    check(combine_ordered([(100, 200, -265.0, -265.0), (300, 400, 50.0, -30.0)]) == (-215.0, -295.0), "orden real: pierde la primera; lo peor = -265 - 30")
    check(combine_ordered([(100, 200, 300.0, -10.0), (300, 400, -100.0, -120.0)]) == (200.0, -10.0) and combine_ordered([None]) is None,
          "orden real: gana la primera y la segunda no baja de lo ya ganado -> lo peor es el de la primera")
    check(clock_s("14:03") == 16380 and clock_s("14:08:24") == 16704 and clock_s("2026-05-04 10:39:24") == 4164, "horas de Nueva York a segundos desde las 09:30")
    days_o = ordered_days([({"a": (45.0, -232.5, 0, 0, 5, 5.0)}, {"a": (4164, 5020)}), ({"a": (110.0, -215.0, 0, 0, 10, 10.0), "b": (10.0, -5.0, 0, 0, 1, 1.0)}, {})], ["a", "b", "c"])
    check(days_o == [(155.0, -447.5), (10.0, -5.0), None], "orden real: una operación sin hora conocida se considera abierta todo el día (se suma)")
    ev, why = first_event([dict(s=10, k=1), dict(s=10, k=2)])
    check(ev is None and why == "dos_lados_en_el_mismo_segundo" and first_event([None, dict(s=30), dict(s=20)])[0]["s"] == 20 and first_event([])[1] == "sin_evento",
          "primer evento del día: el de menor segundo; dos en el mismo segundo, ninguno")
    print(f"AUTOPRUEBA candidatos ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    hist_path = argv[argv.index("--historia") + 1] if "--historia" in argv else None
    if not hist_path:
        print(__doc__); return 2
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    dias = argv[argv.index("--dias") + 1] if "--dias" in argv else os.path.join(ev_dir, "backtest_dias.csv")
    commission = float(argv[argv.index("--comision-mnq") + 1]) if "--comision-mnq" in argv else 1.0
    paths = int(argv[argv.index("--caminos") + 1]) if "--caminos" in argv else pase_50k.PATHS
    if not os.path.exists(dias):
        print(f"Falta {dias}: ejecutar primero mnq.ps1 pase (o backtest)"); return 2
    return run(hist_path, ev_dir, out_dir, dias, commission, paths)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
