"""TRAIL-v1 — ¿el stop que sigue al precio (trailing) le quita ganancia al bot? NO envía órdenes, NO toca el bot ni NinjaTrader
(lee las barras de minuto y los ticks de la base de NinjaTrader en solo lectura).

Ficha: evidencia/trail_v1_ficha.md, congelada el 2026-12-16 10:49:05 -0300 antes de escribir este código
(sha256 f993f53aa48d9018f15030a66ac402f0895ba276a045ca475a4894ea271a1ddc, en evidencia/trail_v1_ficha.sha256.txt).
  HOY: al 50 % del objetivo el stop pasa a entrada + 1 tick y sigue al precio a (disparador - 1) ticks, en pasos de 4 (BT-v1).
  BE : al 50 % el stop pasa a entrada + 1 tick y se queda ahí.
  T75: al 50 % el stop pasa a entrada + 1 tick; después sigue a floor(0,75 x objetivo) ticks, en pasos de 4, sin bajar de entrada + 1.
  Fase A (elegir): minutos de E2S-M-v1 hasta el 31/12/2024 (CAMINO). Fase B (confirmar): minutos 2025 (CAMINO) + segundos de MNQ 03-26.
  Planes que deciden: 50K 250/350 y 25K 125/175. Regla completa en la ficha.

Mismo código que E2S-M-v1, NOT-v1 y REENT-v1: e2s_minutos.day_trades / path_after_entry / run_protected, candidatos.evaluate y
backtest_lucid.templates_for / choose_template / usd_result. La única función nueva es simulate_var, que es simulate_atm con el
paso del stop generalizado; con el modo HOY tiene que dar lo mismo que simulate_atm en todas las operaciones (control de código).

Uso (python -I -X utf8):
  trail_v1.py --autoprueba                                  escenarios SINTÉTICOS
  trail_v1.py --dir evidencia [--db <db>] [--ticks <db\\tick>] [--salida evidencia]  -> trail_v1_resultados.txt, trail_v1_operaciones.csv
"""
import collections
import csv
import glob
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import confirmacion as conf  # noqa: E402
import e2s_minutos as em  # noqa: E402
import fase_b  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "TRAIL-v1"
FICHA_SHA256 = "f993f53aa48d9018f15030a66ac402f0895ba276a045ca475a4894ea271a1ddc"
A_LAST = "2024-12-31"
B_SEC_CONTRACT = "MNQ_MAR26"          # los únicos días con segundos donde BE y T75 no se miraron
CAL_LAST = "2026-11-25"               # último día de los 217 con segundos (calibración)
LIVE_FIRST = "2026-12-07"
MODES = ("HOY", "BE", "T75")
VARIANTS = ("BE", "T75")
T75_FRAC = 0.75
MIN_DIFF = 20
TICK = 0.25
ACCT50, ACCT25 = em.ACCT50, em.ACCT25
ACCT150 = bt.ANALYSIS_ACCOUNTS[0]
# 200/450 (bot 0.11.0): los mismos números que p200.A200 (no se importa p200 para no arrastrar e2s_asia)
ACCT200 = dict(bt.ACCOUNTS[0], name="50K-200/450", risk=200.0, reward=450.0, qtys=(1, 2, 4, 8), prefix="P200")
DECIDE = (ACCT50, ACCT25)
ACCTS = (ACCT50, ACCT25, ACCT150, ACCT200)
# Controles fijados en la ficha (NOT-v1 «sin la mutación»)
NOT_A = dict(n=264, total=7142.00, pasa=191, frenada=0, quema=0)
NOT_B = dict(n=202, total=6259.50, pasa=143, frenada=199, quema=0)


# ---------------------------------------------------------------- regla
def trail_distance(tpl, mode):
    """Distancia del stop al mejor precio una vez activado (HOY: disparador - 1; T75: 3/4 del objetivo; BE: no sigue)."""
    if mode == "HOY":
        return tpl.trail
    if mode == "T75":
        return max(tpl.trail, int(tpl.target * T75_FRAC + 1e-9))
    return None


def simulate_var(bars_after, direction, close_tk, tpl, mode="HOY", entry_tk=None, fill_bar=None):
    """backtest_lucid.simulate_atm con el paso del stop según el modo (HOY, BE o T75). Mismas convenciones: en la barra de la
    entrada solo se mira el stop; en cada barra primero el stop vigente, después el objetivo (atravesado por 1 tick), la salida de
    las 15:55 y por último se mueve el stop; si el stop movido se toca en la misma barra en que se movió, sale ahí. Ticks por contrato."""
    d = direction
    entry = close_tk + d * bt.SLIP if entry_tk is None else entry_tk
    stop = entry - d * tpl.stop
    target = entry + d * tpl.target
    dist = trail_distance(tpl, mode)
    trail_on, anchor, mae = False, 0, 0

    def done(px, reason, b, ambiguous=False):
        nonlocal mae
        mae = max(mae, (entry - px) * d)
        return dict(entry=entry, exit=px, reason=reason, ny=b.ny if b else "", ambiguous=ambiguous,
                    ticks=(px - entry) * d, mae=mae, trailed=trail_on)

    if fill_bar is not None:
        if fill_bar.l <= stop if d > 0 else fill_bar.h >= stop:
            return done(stop - d * bt.SLIP, "STOP", fill_bar, ambiguous=(fill_bar.h >= target + 1 if d > 0 else fill_bar.l <= target - 1))
        mae = max(mae, (entry - (fill_bar.l if d > 0 else fill_bar.h)) * d)
    for b in bars_after:
        hit_stop = b.l <= stop if d > 0 else b.h >= stop
        hit_target = b.h >= target + 1 if d > 0 else b.l <= target - 1
        if hit_stop:
            return done(stop - d * bt.SLIP, "STOP_MOVIDO" if trail_on else "STOP", b, ambiguous=hit_target)
        mae = max(mae, (entry - (b.l if d > 0 else b.h)) * d)
        if hit_target:
            return done(target, "OBJETIVO", b)
        if fase_b.bar_end_s(b) >= bt.EXIT_END * 60:
            return done(b.c - d * bt.SLIP, "TIEMPO", b)
        fav = ((b.h if d > 0 else b.l) - entry) * d
        moved = False
        if not trail_on and fav >= tpl.trigger:
            trail_on, anchor = True, tpl.trigger
        if trail_on:
            if dist is None:
                new_stop = entry + d * bt.CUSHION
            else:
                while fav >= anchor + tpl.freq:
                    anchor += tpl.freq
                new_stop = entry + d * max(bt.CUSHION, anchor - dist)
            if (new_stop - stop) * d > 0:
                stop, moved = new_stop, True
        if moved and (b.l <= stop if d > 0 else b.h >= stop):
            return done(stop - d * bt.SLIP, "STOP_MOVIDO", b, ambiguous=True)
    last = bars_after[-1] if bars_after else None
    return done((last.c if last else close_tk) - d * bt.SLIP, "FIN_DATOS", last)


REF_KEYS = ("entry", "exit", "reason", "ny", "ambiguous", "ticks", "mae", "trailed")


def run_modes(sig, tpl, sim):
    """{modo: dict(r, net, worst)} con el simulador pedido (CAMINO: camino dentro del minuto; PESIMISTA o SEGUNDOS: barras completas)
    y True si HOY == backtest_lucid.simulate_atm en todos los campos."""
    d = sig["direction"]
    if sim == "CAMINO":
        bars, kw = em.path_after_entry(sig), dict(entry_tk=sig["entry"])
    else:
        bars, kw = sig["after_all"], dict(entry_tk=sig["entry"], fill_bar=sig["fill"])
    out = {}
    for mode in MODES:
        r = simulate_var(bars, d, None, tpl, mode=mode, **kw)
        net, worst, _ = bt.usd_result(r, tpl, em.COMMISSION)
        out[mode] = dict(r=r, net=net, worst=worst)
    ref = bt.simulate_atm(bars, d, None, tpl, **kw)
    return out, all(ref[k] == out["HOY"]["r"][k] for k in REF_KEYS)


# ---------------------------------------------------------------- decisión
def choose(res_a):
    """res_a: {variante: dict(d50, d25)}. La candidata de la fase A o None."""
    ok = [v for v in VARIANTS if res_a[v]["d50"] > 0 and res_a[v]["d25"] > 0]
    return max(ok, key=lambda v: res_a[v]["d50"] + res_a[v]["d25"]) if ok else None


def guard_ok(c_v, c_h):
    """La cuenta con la variante pasa al menos igual y quema + frenada no más que con HOY."""
    return c_v["PASA"] >= c_h["PASA"] and c_v["QUEMADA"] + c_v["FRENADA"] <= c_h["QUEMADA"] + c_h["FRENADA"]


def decide(res_a, res_b, min_diff=MIN_DIFF):
    """res_x: {variante: dict(d50, d25, ndiff50, guards={cuenta: bool})}. (veredicto, candidata, detalle)."""
    v = choose(res_a)
    if v is None:
        return "NO SE ADOPTA", None, dict(motivo="ninguna variante tiene Δ > 0 en la 50K y en la 25K en la fase A")
    if res_a[v]["ndiff50"] < min_diff or res_b[v]["ndiff50"] < min_diff:
        return "MUESTRA INSUFICIENTE", v, dict(motivo=f"menos de {min_diff} operaciones distintas en una fase")
    a = res_b[v]["d50"] > 0 and res_b[v]["d25"] > 0
    b = all(res_a[v]["guards"].values()) and all(res_b[v]["guards"].values())
    return ("SE ADOPTA" if a and b else "NO SE ADOPTA"), v, dict(a=a, b=b)


# ---------------------------------------------------------------- datos
def minute_records(db, last=CAL_LAST):
    """Registros de los días con minutos (hasta last) y cuántas operaciones no coinciden con E2S-M-v1 / simulate_atm."""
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
                    modes, same = run_modes(sig, t["tpl"], sim)
                    if not same or abs(modes["HOY"]["net"] - t["net"]) > 0.005:
                        bad += 1
                    rec["res"][(acct["name"], sim)] = (t["tpl"], modes)
        out.append(rec)
    return out, bad


def second_records(ev_dir):
    """Los 217 días con segundos de CAND-v1: (registros, días distintos de candidatos_dias.csv, operaciones con HOY != simulate_atm)."""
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
    # Corrida 2 (16/12 10:57): el contrato de TODOS los días sale de historia_niveles.csv; en la corrida 1 salía de cand.evaluate, que
    # solo etiqueta los días con señal, y los 19 días sin señal de MNQ 03-26 quedaron entre los «ya vistos» (no cambia ninguna operación).
    with open(os.path.join(ev_dir, "historia_niveles.csv"), newline="", encoding="utf-8") as f:
        contract = {r["trade_date"]: r.get("contrato", "") for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    out, bad_ref, bad_sim = [], 0, 0
    for d in days:
        sig = E.get(d)
        rec = dict(fecha=d, fuente="segundos", contrato=contract.get(d, ""), lado=sig["side"] if sig else "",
                   entrada_ny=sig["entry_ny"] if sig else "", res={})
        if sig is not None:
            for acct in ACCTS:
                tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
                if tpl is None:
                    continue
                modes, same = run_modes(sig, tpl, "SEGUNDOS")
                bad_sim += not same
                rec["res"][(acct["name"], "SEGUNDOS")] = (tpl, modes)
        mine = rec["res"].get(("50K", "SEGUNDOS"))
        mnet = None if mine is None else mine[1]["HOY"]["net"]
        if (mnet is None) != (ref[d] is None) or (mnet is not None and abs(mnet - ref[d]) > 0.005):
            bad_ref += 1
        out.append(rec)
    return out, bad_ref, bad_sim


# ---------------------------------------------------------------- lecturas
def get(rec, acct_name, pes=False):
    sim = ("PESIMISTA" if pes else "CAMINO") if rec["fuente"] == "minutos" else "SEGUNDOS"
    return rec["res"].get((acct_name, sim))


def trades(recs, acct_name, pes=False):
    return [(r, x) for r in recs for x in [get(r, acct_name, pes)] if x is not None]


def seq(recs, acct_name, mode, pes=False):
    out = []
    for r in recs:
        x = get(r, acct_name, pes)
        out.append(None if x is None else (x[1][mode]["net"], x[1][mode]["worst"]))
    return out


def starts(acct, s):
    """La cuenta con la protección del bot empezando en cada día: Counter y mediana de días hasta pasar."""
    c, pdays = collections.Counter(), []
    for i in range(len(s)):
        r = em.run_protected(acct, s[i:])
        c[r["result"]] += 1
        if r["result"] == "PASA":
            pdays.append(r["day"])
    pdays.sort()
    return c, (pdays[len(pdays) // 2] if pdays else None)


def fmt_c(c, med):
    return f"pasa {c['PASA']} | frenada {c['FRENADA']} | sin terminar {c['SIN_TERMINAR']} | se quema {c['QUEMADA']} | mediana días hasta pasar {med if med else '-'}"


def exits(ts, mode):
    k = collections.Counter(x[1][mode]["r"]["reason"] for _, x in ts)
    return " · ".join(f"{a} {k[a]}" for a in ("OBJETIVO", "STOP_MOVIDO", "STOP", "TIEMPO", "FIN_DATOS") if k[a])


def delta_block(say, ts, v, indent="      "):
    """Δ de la variante v contra HOY en las operaciones ts; devuelve (Δ, distintas)."""
    dl = [x[1][v]["net"] - x[1]["HOY"]["net"] for _, x in ts]
    diff = [z for z in dl if abs(z) > 0.005]
    D = sum(dl)
    say(f"{indent}{v:3}: total {sum(x[1][v]['net'] for _, x in ts):+.2f} | Δ {D:+.2f} ({D / len(ts) if ts else 0:+.2f} por operación) | "
        f"distintas {len(diff)} (mejor {sum(1 for z in diff if z > 0)}, peor {sum(1 for z in diff if z < 0)}) | salidas: {exits(ts, v)}")
    tr = collections.Counter()
    tu = collections.defaultdict(float)
    for _, x in ts:
        z = x[1][v]["net"] - x[1]["HOY"]["net"]
        if abs(z) > 0.005:
            key = f"{x[1]['HOY']['r']['reason']} -> {x[1][v]['r']['reason']}"
            tr[key] += 1
            tu[key] += z
    if tr:
        say(f"{indent}     cambios (HOY -> {v}): " + " · ".join(f"{k} {n} ({tu[k]:+.0f})" for k, n in tr.most_common()))
    return D, len(diff)


def phase_report(say, name, recs, decide_accts=True):
    say(f"{name}: {len(recs)} días ({recs[0]['fecha']} a {recs[-1]['fecha']})")
    res = {v: dict(guards={}) for v in VARIANTS}
    ctr = {}
    for acct in ACCTS:
        ts = trades(recs, acct["name"])
        if not ts:
            continue
        main = acct in DECIDE
        tag = "decide" if main else "descriptivo"
        say(f"   {acct['name']} {acct['risk']:.0f}/{acct['reward']:.0f} ({tag}): {len(ts)} operaciones | HOY total {sum(x[1]['HOY']['net'] for _, x in ts):+.2f} | "
            f"salidas HOY: {exits(ts, 'HOY')}")
        for v in VARIANTS:
            D, nd = delta_block(say, ts, v)
            if acct is ACCT50:
                res[v]["d50"], res[v]["ndiff50"] = D, nd
            elif acct is ACCT25:
                res[v]["d25"] = D
        if not main:
            continue
        years = sorted({r["fecha"][:4] for r, _ in ts})
        if len(years) > 1:
            parts = []
            for y in years:
                sub = [(r, x) for r, x in ts if r["fecha"][:4] == y]
                parts.append(f"{y} " + "/".join(f"{sum(x[1][v]['net'] - x[1]['HOY']['net'] for _, x in sub):+.0f}" for v in VARIANTS))
            say(f"      Δ por año (BE/T75): " + " · ".join(parts))
        if any(r["fuente"] == "segundos" for r, _ in ts) and any(r["fuente"] == "minutos" for r, _ in ts):
            for src in ("minutos", "segundos"):
                sub = [(r, x) for r, x in ts if r["fuente"] == src]
                say(f"      parte {src}: {len(sub)} operaciones | Δ BE {sum(x[1]['BE']['net'] - x[1]['HOY']['net'] for _, x in sub):+.2f} | "
                    f"Δ T75 {sum(x[1]['T75']['net'] - x[1]['HOY']['net'] for _, x in sub):+.2f}")
        if decide_accts:
            ch = starts(acct, seq(recs, acct["name"], "HOY"))
            ctr[(acct["name"], "HOY")] = ch
            say(f"      cuenta con la protección, empezando en cada día — HOY: {fmt_c(*ch)}")
            for v in VARIANTS:
                cv = starts(acct, seq(recs, acct["name"], v))
                ctr[(acct["name"], v)] = cv
                res[v]["guards"][acct["name"]] = guard_ok(cv[0], ch[0])
                say(f"      {'':42}{v:3}: {fmt_c(*cv)}")
    for acct in DECIDE:
        ts = trades(recs, acct["name"], pes=True)
        if ts:
            say(f"   PESIMISTA {acct['name']} (cota, descriptiva): HOY {sum(x[1]['HOY']['net'] for _, x in ts):+.2f} | Δ BE "
                f"{sum(x[1]['BE']['net'] - x[1]['HOY']['net'] for _, x in ts):+.2f} | Δ T75 {sum(x[1]['T75']['net'] - x[1]['HOY']['net'] for _, x in ts):+.2f}")
    return res, ctr


def calibration(say, mins, secs):
    """Días de 2026 con segundos y con minutos, misma señal (lado y minuto de entrada) y misma plantilla: Δ con segundos contra Δ
    con minutos CAMINO. Mide al simulador; no decide."""
    by_min = {r["fecha"]: r for r in mins}
    for acct in DECIDE:
        n = 0
        ds = collections.Counter()
        dm = collections.Counter()
        hs = hm = 0.0
        for r in secs:
            xs = r["res"].get((acct["name"], "SEGUNDOS"))
            m = by_min.get(r["fecha"])
            xm = m["res"].get((acct["name"], "CAMINO")) if m else None
            if xs is None or xm is None or m["lado"] != r["lado"] or m["entrada_ny"][:16] != r["entrada_ny"][:16] or xs[0].name != xm[0].name:
                continue
            n += 1
            hs += xs[1]["HOY"]["net"]
            hm += xm[1]["HOY"]["net"]
            for v in VARIANTS:
                ds[v] += xs[1][v]["net"] - xs[1]["HOY"]["net"]
                dm[v] += xm[1][v]["net"] - xm[1]["HOY"]["net"]
        say(f"   {acct['name']}: {n} operaciones iguales en los dos | HOY segundos {hs:+.2f} / minutos {hm:+.2f} | "
            + " | ".join(f"Δ {v} segundos {ds[v]:+.2f} / minutos {dm[v]:+.2f} (sesgo de CAMINO {dm[v] - ds[v]:+.2f})" for v in VARIANTS))


# ---------------------------------------------------------------- operaciones reales del bot (descriptivo)
TICK_FOLDER = {"MNQ_DEC26": "MNQ 12-26", "MNQ_MAR27": "MNQ 03-27"}
REAL_EXITS = ("STOP", "STOP_MOVIDO", "OBJETIVO", "TIEMPO")


class SB:
    pass


def rth_seconds(tick_db, d):
    """Barras de 1 segundo de la RTH (09:30-16:00 ET) de la fecha d desde los ticks del disco (como tools/bot_disco.py)."""
    import ncd_ticks as ncd
    import segundos
    y, m, dd = map(int, d.split("-"))
    _, ticks, missing = ncd.ticks_between(tick_db, ncd.from_dt(datetime(y, m, dd, 8, 0)), ncd.from_dt(datetime(y, m, dd, 20, 0)))
    out = []
    for t, px, vol, _, _, _, _ in ticks:
        ny, _ = ncd.ny_of(t)
        if ny.date().isoformat() != d or vol <= 0:
            continue
        s = ny.hour * 3600 + ny.minute * 60 + ny.second - segundos.RTH0
        if s < 0 or s >= 23400:
            continue
        if out and out[-1].s == s:
            b = out[-1]
            b.h, b.l, b.c = max(b.h, px), min(b.l, px), px
        else:
            b = SB()
            b.s, b.m, b.end_s, b.ny = s, s // 60, s + 1, ny.strftime("%Y-%m-%d %H:%M:%S")
            b.o = b.h = b.l = b.c = px
            out.append(b)
    return out, missing


def live_rows(ev_dir):
    """Operaciones E2S de día con ejecución real (o repetida al habilitar) de las cuentas del bot desde LIVE_FIRST, agrupadas."""
    groups = collections.OrderedDict()
    for path in sorted(glob.glob(os.path.join(ev_dir, "bot_h2_operaciones_*_MNQ_*.csv"))):
        cont = "MNQ_" + os.path.basename(path).rsplit("_MNQ_", 1)[1][:-4]
        if cont not in TICK_FOLDER:
            continue
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if (r.get("setup") != "E2S-v1" or r["cuenta"] in ("OBSERVAR", "BLOQUEADA") or r["motivo"] not in REAL_EXITS
                        or r["fecha"] < LIVE_FIRST or not r["ejecucion_ny"].startswith(r["fecha"])):
                    continue
                key = (r["fecha"], r["plan"], r["cantidad"], r["entrada"], r["ejecucion_ny"], r["lado"])
                g = groups.setdefault(key, dict(cont=cont, rows=[]))
                g["rows"].append(r)
    return groups


def live_report(say, ev_dir, tick_db):
    groups = live_rows(ev_dir)
    if not groups:
        say("   (no hay operaciones E2S de día con ejecución desde el 07/12 en los CSV del bot)")
        return
    cache = {}
    for (fecha, plan, qty, entrada, ejec, lado), g in groups.items():
        risk, reward = (float(x) for x in plan.split("/"))
        q = int(qty)
        tpl = bt.Template("X", risk, reward, q)
        d = 1 if lado == "COMPRA" else -1
        ck = (g["cont"], fecha)
        if ck not in cache:
            cache[ck] = rth_seconds(os.path.join(tick_db, TICK_FOLDER[g["cont"]]), fecha)
        secs, missing = cache[ck]
        real = " · ".join(f"{r['cuenta']} {r['motivo']} {float(r['usd_neto']):+.2f}" for r in g["rows"])
        head = f"   {fecha} {lado} {plan} x{q} entrada {entrada} {ejec[11:]} ET"
        k = next((i for i, b in enumerate(secs) if b.ny >= ejec), None)
        if k is None:
            say(f"{head} | real: {real} | sin ticks en el disco ({len(missing)} archivos faltan)")
            continue
        e_tk = round(float(entrada) / TICK)
        out = []
        for mode in MODES:
            r = simulate_var(secs[k + 1:], d, None, tpl, mode=mode, entry_tk=e_tk, fill_bar=secs[k])
            net, _, _ = bt.usd_result(r, tpl, em.COMMISSION)
            out.append(f"{mode} {r['reason']} {r['exit'] * TICK:.2f} {r['ny'][11:]} {net:+.2f}")
        say(f"{head}\n      real: {real}\n      recalculado con ticks: " + " | ".join(out))


# ---------------------------------------------------------------- corrida
def account_row(recs, key_sim, acct):
    ts = [(r, r["res"].get((acct["name"], key_sim(r)))) for r in recs]
    ts = [(r, x) for r, x in ts if x is not None]
    s = [None if r["res"].get((acct["name"], key_sim(r))) is None else
         (r["res"][(acct["name"], key_sim(r))][1]["HOY"]["net"], r["res"][(acct["name"], key_sim(r))][1]["HOY"]["worst"]) for r in recs]
    return len(ts), sum(x[1]["HOY"]["net"] for _, x in ts), starts(acct, s)[0]


def run(argv, say, out_dir):
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    tick_db = argv[argv.index("--ticks") + 1] if "--ticks" in argv else conf.DEFAULT_DB
    mins, bad_min = minute_records(db)
    secs, bad_ref, bad_sec = second_records(ev_dir)
    A = [r for r in mins if r["fecha"] <= A_LAST]
    b_min = [r for r in mins if A_LAST < r["fecha"] <= em.TEST_LAST]
    b_sec = [r for r in secs if r["contrato"] == B_SEC_CONTRACT]
    seen = [r for r in secs if r["contrato"] != B_SEC_CONTRACT]
    B = b_min + b_sec
    cal_min = [r for r in mins if r["fecha"] >= mm.FIRST_SEEN_BARR]

    # controles de código (ficha)
    say("")
    say("CONTROLES DE CÓDIGO (ficha):")
    ok = True
    for ph, recs, exp in (("A", A, NOT_A), ("NOT-v1 B", b_min + secs, NOT_B)):
        n, tot, c = account_row(recs, lambda r: "CAMINO" if r["fuente"] == "minutos" else "SEGUNDOS", ACCT50)
        same = n == exp["n"] and abs(tot - exp["total"]) < 0.005 and c["PASA"] == exp["pasa"] and c["FRENADA"] == exp["frenada"] and c["QUEMADA"] == exp["quema"]
        ok &= same
        say(f"   fase {ph}, HOY, 50K = NOT-v1: {'OK' if same else 'FALLA'} ({n} operaciones {tot:+.2f}, pasa {c['PASA']} / frenada {c['FRENADA']} / "
            f"se quema {c['QUEMADA']}; esperado {exp['n']} {exp['total']:+.2f}, {exp['pasa']} / {exp['frenada']} / {exp['quema']})")
    say(f"   HOY = simulate_atm y = E2S-M-v1 con minutos: {'OK' if bad_min == 0 else 'FALLA (' + str(bad_min) + ')'} | HOY = simulate_atm con segundos: "
        f"{'OK' if bad_sec == 0 else 'FALLA (' + str(bad_sec) + ')'} | segundos = candidatos_dias.csv: {'OK' if bad_ref == 0 else 'FALLA (' + str(bad_ref) + ')'}")
    ok &= bad_min == 0 and bad_sec == 0 and bad_ref == 0
    say(f"   días: fase A {len(A)} | fase B minutos {len(b_min)} + segundos {B_SEC_CONTRACT} {len(b_sec)} | segundos ya vistos {len(seen)}")

    say("")
    res_a, ctr_a = phase_report(say, "FASE A (elegir, minutos hasta 2024, CAMINO)", A)
    say("")
    res_b, ctr_b = phase_report(say, f"FASE B (confirmar, minutos 2025 CAMINO + segundos {B_SEC_CONTRACT})", B)

    say("")
    say("DESCRIPTIVO (no decide):")
    say("")
    phase_report(say, "   Segundos ya vistos (MNQ 06-26 / 09-26 / 12-26; la variante BE se miró el 03/12)", seen)
    say("")
    say("   Calibración del simulador para Δ (días de 2026 con segundos y minutos; mide a CAMINO, no decide):")
    calibration(say, cal_min, secs)
    say("")
    say("   Operaciones E2S reales del bot desde el 07/12, recalculadas con los ticks del disco (salida, hora ET y USD con la entrada real):")
    try:
        live_report(say, ev_dir, tick_db)
    except Exception as e:  # los ticks pueden no estar: no cambia el veredicto
        say(f"   (no se pudo leer los ticks: {type(e).__name__}: {e})")

    rows = []
    for phase, recs in (("A", A), ("B", B), ("VISTOS", seen)):
        for r in recs:
            for (an, sim), (tpl, modes) in r["res"].items():
                rows.append([VERSION, phase, r["fuente"], r["fecha"], r["contrato"], an, sim, r["lado"], tpl.name, r["entrada_ny"]]
                            + [z for m in MODES for z in (modes[m]["r"]["reason"], modes[m]["r"]["ny"], f"{modes[m]['net']:.2f}")])
    with open(os.path.join(out_dir, "trail_v1_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "fase", "fuente", "fecha", "contrato", "cuenta", "simulador", "lado", "plantilla", "entrada_ny"]
                   + [f"{c}_{m.lower()}" for m in MODES for c in ("motivo", "salida_ny", "usd")])
        w.writerows(rows)

    say("")
    if not ok:
        say("DECISIÓN (ficha): SIN VEREDICTO — falló un control de código; hay que corregir antes de leer resultados.")
        return "SIN VEREDICTO"
    verdict, v, det = decide(res_a, res_b)
    say(f"DECISIÓN (ficha): {verdict}" + (f" — candidata elegida en la fase A: {v}" if v else ""))
    for x in VARIANTS:
        say(f"   {x}: fase A Δ 50K {res_a[x]['d50']:+.2f} / 25K {res_a[x]['d25']:+.2f} (distintas 50K {res_a[x]['ndiff50']}) | fase B Δ 50K "
            f"{res_b[x]['d50']:+.2f} / 25K {res_b[x]['d25']:+.2f} (distintas 50K {res_b[x]['ndiff50']}) | cuentas A {res_a[x]['guards']} B {res_b[x]['guards']}")
    if det:
        say("   detalle: " + ", ".join(f"{k} {'sí' if val is True else ('no' if val is False else val)}" for k, val in det.items()))
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
class P:
    def __init__(self, px, i):
        self.o = self.h = self.l = self.c = px
        self.s, self.m, self.end_s, self.ny = i, i // 60, i + 1, f"t{i}"


def path(prices):
    return [P(px, i + 1) for i, px in enumerate(prices)]


def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    t = bt.Template("Only25K", 125.0, 175.0, 1)
    check((t.stop, t.target, t.trigger, t.trail, t.freq) == (250, 350, 175, 174, 4), "plantilla 125/175 x1 = 250/350/175/174/4")
    check(trail_distance(t, "HOY") == 174 and trail_distance(t, "T75") == 262 and trail_distance(t, "BE") is None, "distancias HOY 174, T75 262, BE no sigue")

    def run3(prices, d=1, tpl=t):
        return {m: simulate_var(path(prices), d, None, tpl, mode=m, entry_tk=1000) for m in MODES}

    # A: llega a +260, vuelve a +80 y después atraviesa el objetivo
    r = run3([1100, 1260, 1080, 1351])
    check(r["HOY"]["reason"] == "STOP_MOVIDO" and r["HOY"]["exit"] == 1084 and r["HOY"]["ticks"] == 84, "A HOY: ancla 259, stop 1085, sale 1084 (+84)")
    check(r["BE"]["reason"] == "OBJETIVO" and r["BE"]["ticks"] == 350, "A BE: el stop queda en 1001 y llega al objetivo (+350)")
    check(r["T75"]["reason"] == "OBJETIVO" and r["T75"]["ticks"] == 350, "A T75: 259 - 262 < 1, stop en 1001, objetivo")
    # B: llega a +340, vuelve a +50 y después objetivo
    r = run3([1200, 1340, 1050, 1351])
    check(r["HOY"]["exit"] == 1164 and r["HOY"]["reason"] == "STOP_MOVIDO", "B HOY: ancla 339, stop 1165, sale 1164")
    check(r["T75"]["exit"] == 1076 and r["T75"]["reason"] == "STOP_MOVIDO", "B T75: stop 1000 + 339 - 262 = 1077, sale 1076")
    check(r["BE"]["reason"] == "OBJETIVO", "B BE: objetivo")
    # C: llega a +200 y vuelve a entrada - 1
    r = run3([1200, 999])
    check(r["HOY"]["exit"] == 1024 and r["BE"]["exit"] == 1000 and r["T75"]["exit"] == 1000 and r["BE"]["reason"] == "STOP_MOVIDO",
          "C: HOY sale 1024 (+24); BE y T75 en 1001 - 1 = 1000 (0 ticks)")
    # D: antes del disparador las tres son iguales (stop completo)
    r = run3([1100, 750])
    check(all(r[m]["reason"] == "STOP" and r[m]["exit"] == 749 for m in MODES), "D: stop completo igual en los tres (-251)")
    # E: venta, espejo de A
    r = {m: simulate_var(path([900, 740, 920, 649]), -1, None, t, mode=m, entry_tk=1000) for m in MODES}
    check(r["HOY"]["exit"] == 916 and r["HOY"]["ticks"] == 84 and r["BE"]["ticks"] == 350 and r["T75"]["ticks"] == 350, "E venta: espejo de A")
    # F: el stop movido tocado en la misma barra en que se movió
    b = P(1000, 1)
    b.h, b.l, b.c = 1300, 1100, 1200
    r = {m: simulate_var([b], 1, None, t, mode=m, entry_tk=1000) for m in MODES}
    check(r["HOY"]["reason"] == "STOP_MOVIDO" and r["HOY"]["ambiguous"] and r["HOY"]["exit"] == 1124,
          "F HOY: la barra mueve el stop a 1125 y su mínimo 1100 lo toca: sale 1124 (ambigua)")
    check(all(r[m]["reason"] == "FIN_DATOS" and r[m]["exit"] == 1199 for m in VARIANTS), "F BE y T75: el stop (1001 / 1037) no se toca")
    # G: con HOY = simulate_atm en caminos al azar; BE y T75 nunca peor antes del disparador
    rng = random.Random(20261216)
    same = worse_before = be_bad = 0
    for k in range(400):
        px, ps = 1000, []
        for _ in range(rng.randint(5, 300)):
            px += rng.choice((-12, -8, -4, -1, 0, 1, 4, 8, 12))
            ps.append(px)
        bars = path(ps)
        for i in range(0, len(bars), 3):
            bars[i].h += rng.randint(0, 6)
            bars[i].l -= rng.randint(0, 6)
        d = rng.choice((1, -1))
        out = {m: simulate_var(bars, d, None, t, mode=m, entry_tk=1000) for m in MODES}
        ref = bt.simulate_atm(bars, d, None, t, entry_tk=1000)
        same += all(ref[x] == out["HOY"][x] for x in REF_KEYS)
        if out["HOY"]["reason"] == "STOP":
            worse_before += any(out[m]["reason"] != "STOP" or out[m]["exit"] != out["HOY"]["exit"] for m in VARIANTS)
        if out["BE"]["reason"] == "STOP_MOVIDO":
            be_bad += out["BE"]["ticks"] != 0
    check(same == 400, f"HOY = simulate_atm en 400 caminos al azar ({same})")
    check(worse_before == 0, "un stop completo con HOY es el mismo stop completo con BE y T75")
    check(be_bad == 0, "BE solo sale por stop movido en entrada + 1 - 1 tick de deslizamiento = 0 ticks")
    # decisión
    g = {"50K": True, "25K": True}
    ra = {"BE": dict(d50=100, d25=50, ndiff50=30, guards=g), "T75": dict(d50=60, d25=40, ndiff50=30, guards=g)}
    rb = {"BE": dict(d50=10, d25=5, ndiff50=25, guards=g), "T75": dict(d50=-1, d25=5, ndiff50=25, guards=g)}
    check(choose(ra) == "BE" and decide(ra, rb)[0] == "SE ADOPTA", "elige la de mayor Δ_A y la confirma")
    ra2 = {"BE": dict(d50=100, d25=-1, ndiff50=30, guards=g), "T75": dict(d50=60, d25=40, ndiff50=30, guards=g)}
    check(choose(ra2) == "T75" and decide(ra2, rb)[0] == "NO SE ADOPTA", "BE con Δ 25K < 0 no es candidata; T75 cae en la fase B")
    ra3 = {"BE": dict(d50=-1, d25=5, ndiff50=30, guards=g), "T75": dict(d50=0, d25=4, ndiff50=30, guards=g)}
    check(choose(ra3) is None and decide(ra3, rb)[0] == "NO SE ADOPTA", "ninguna con Δ > 0 en las dos: no se adopta")
    rb2 = {"BE": dict(d50=10, d25=5, ndiff50=19, guards=g), "T75": rb["T75"]}
    check(decide(ra, rb2)[0] == "MUESTRA INSUFICIENTE", "menos de 20 distintas en la fase B: insuficiente")
    rb3 = {"BE": dict(d50=10, d25=5, ndiff50=25, guards={"50K": True, "25K": False}), "T75": rb["T75"]}
    check(decide(ra, rb3)[0] == "NO SE ADOPTA", "una cuenta pasa menos o frena más: no se adopta")
    c_h = collections.Counter(PASA=10, FRENADA=3, QUEMADA=0)
    check(guard_ok(collections.Counter(PASA=10, FRENADA=3), c_h) and not guard_ok(collections.Counter(PASA=9, FRENADA=2), c_h)
          and not guard_ok(collections.Counter(PASA=11, FRENADA=3, QUEMADA=1), c_h), "guarda: pasa >= y quema + frenada <=")
    print(f"AUTOPRUEBA trail_v1 ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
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

    say(f"STOP QUE SIGUE AL PRECIO {VERSION}   trail_v1.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say(f"Ficha: evidencia/trail_v1_ficha.md (sha256 {FICHA_SHA256[:16]}…), congelada antes de escribir el código. No toca el bot.")
    say("Variantes: HOY (al 50 % a entrada + 1 y sigue a disparador - 1) | BE (al 50 % a entrada + 1 y se queda) | T75 (al 50 % a entrada + 1, "
        "sigue a 3/4 del objetivo)")
    verdict = run(argv, say, out_dir)
    say("")
    say(f"VEREDICTO (ficha): {verdict}")
    with open(os.path.join(out_dir, "trail_v1_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
