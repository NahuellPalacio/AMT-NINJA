"""ACEPTACIÓN A MERCADO (ACE-v1) — ¿y si H2 entra cuando se confirma la aceptación, sin esperar la vuelta al borde del valor?
Simulación: NO valida una ventaja.

Ficha fijada el 03/12/2026 (20:18 ART) ANTES de correrla (README, sección «Aceptación a mercado — ACE-v1»). La pidió el usuario al
ver en Playback que la orden límite de H2 no se ejecuta: en 162 días hubo 149 aceptaciones y 51 ejecuciones. Sin parámetros nuevos:
la aceptación es la de H2-v1 (setups.h2_day); 2U y 60 minutos son los de E2 / E2S. Cambiarla después de ver resultados es sobreajuste.

  H2M-v1  evento: la PRIMERA aceptación del día de H2-v1 (episodio y 7 barras de 5 min seguidas cerrando fuera del área de valor de
          ayer; la barra termina a las 15:30 ET o antes). A FAVOR y a mercado en el primer precio posterior al cierre de esa barra
          (apertura del primer segundo con operaciones, dentro del minuto siguiente), con 1 tick de deslizamiento.
          Stop propio = entrada - 2U, objetivo propio = entrada + 2U, 60 minutos. Una por día. 2U en ticks = piso(2U + 0,5).
          En el segundo de la entrada solo se mira el stop. Días: los evaluables de BT-v1 (evidencia/backtest_dias.csv).

Lecturas:
  0) Estudio descriptivo: desde la entrada hasta las 15:55, recorrido máximo a favor y en contra y qué se toca primero (+2U / -2U en
     60 minutos), según si la orden límite de H2 se ejecutó o no ese día, y por contrato.
  1) Setup en R (propios), por contrato, con el espejo como control.
  2) Plantillas (gestión de BT-v1 sin cambios): 250/350 y 150/250; stop móvil al 50 %; salida 15:55.
  3) Cuenta 50K desde el primer día y Monte Carlo de PASE-v1: H2M solo y E2S + H2M, al lado de H2 solo y E2S + H2.
  4) Por contrato.
Regla: H2M pasa al bot (modo Observar) en lugar de la orden límite de H2 si con plantillas 250/350 gana en los TRES contratos y la
50K con E2S + H2M no se quema desde el primer día (suma de lo peor de cada operación). Si cumple, decide un contrato no visto
(MNQ 03-26). Con menos de 30 operaciones en algún contrato sigue NO VALIDADO.

Uso:
  python -I -X utf8 tools/aceptacion.py --historia evidencia/historia_niveles.csv [--dir evidencia] [--salida evidencia]
         [--dias evidencia/backtest_dias.csv] [--comision-mnq 1.0] [--caminos 10000]
  python -I -X utf8 tools/aceptacion.py --autoprueba
Necesita evidencia/candidatos_dias.csv y candidatos_operaciones.csv (los escribe mnq.ps1 candidatos) para sumar E2S.
"""
import csv
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cd  # noqa: E402
import fase_b  # noqa: E402
import pase_50k  # noqa: E402
import segundos  # noqa: E402
import setups  # noqa: E402

VERSION = "ACE-v1"
SETUP = "H2M-v1"
BASE = "H2-v1"
PARTNER = "E2S-v1"
TICK = fase_b.TICK
SLIP = fase_b.SLIPPAGE_TICKS
RACE_U, RACE_S, EXIT_S = cd.RACE_U, cd.RACE_S, cd.EXIT_S
ENTRY_WINDOW_S = 60                    # el primer precio tiene que estar dentro del minuto siguiente al cierre de la barra
MIN_N = fase_b.MIN_N
STUDY_COLS = ["version", "fecha", "contrato", "lado", "aceptacion_ny", "entrada_ny", "entrada", "u_ticks", "dos_u_ticks", "borde",
              "distancia_al_borde_ticks", "limite_h2_ejecutada", "carrera_60", "a_favor_ticks", "en_contra_ticks"]


# ---------------------------------------------------------------- señal
def h2m_signal(secs, direction, from_m, u, note=""):
    """H2M-v1 de un día: a mercado y a favor en la apertura del primer segundo con operaciones desde el cierre de la barra de
    aceptación (from_m = minutos desde las 09:30), dentro del minuto siguiente. Devuelve (señal o None, motivo)."""
    s0 = from_m * 60
    first = next((b for b in secs if b.s >= s0), None)
    if first is None or first.s >= s0 + ENTRY_WINDOW_S:
        return None, "sin_precio_tras_la_barra"
    two_u = fase_b.scaled(u, RACE_U)
    entry = first.o + direction * SLIP
    return cd.make_signal(SETUP, secs, first.s, direction, entry, entry - direction * two_u, entry + direction * two_u, first.s + RACE_S,
                          False, note=note), "evento"


def excursion(sig):
    """Recorrido desde la entrada hasta las 15:55 ET: (máximo a favor, máximo en contra) en ticks."""
    d, e = sig["direction"], sig["entry"]
    fav = adv = 0
    for b in [sig["fill"]] + sig["after_all"]:
        if b.s >= EXIT_S:
            break
        fav = max(fav, (b.h - e) if d > 0 else (e - b.l))
        adv = max(adv, (e - b.l) if d > 0 else (b.h - e))
    return fav, adv


def quantile(xs, q):
    """Cuantil con interpolación lineal (q entre 0 y 1). None si no hay datos."""
    xs = sorted(xs)
    if not xs:
        return None
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


# ---------------------------------------------------------------- informe
def es(x, dec=2, signed=True):
    return pase_50k.es_num(x, dec, signed)


def study_line(say, label, evs):
    n = len(evs)
    if not n:
        say(f"   {label:28} sin aceptaciones")
        return
    win = sum(1 for e in evs if e["race"] == "OBJETIVO")
    lose = sum(1 for e in evs if e["race"] == "STOP")
    fav_u = [e["fav"] / e["u"] for e in evs]
    adv_u = [e["adv"] / e["u"] for e in evs]
    fav_p = [e["fav"] * TICK for e in evs]
    adv_p = [e["adv"] * TICK for e in evs]
    say(f"   {label:28} {n:3d} | primero +2U {win:3d} ({win / n:4.0%}) · primero -2U {lose:3d} ({lose / n:4.0%}) · ninguno en 60 min {n - win - lose:3d} | "
        f"a favor hasta 15:55: mediana {es(quantile(fav_u, .5), 1, False)} U = {es(quantile(fav_p, .5), 0, False)} pts "
        f"(p25 {es(quantile(fav_p, .25), 0, False)} · p75 {es(quantile(fav_p, .75), 0, False)}) | en contra: mediana {es(quantile(adv_u, .5), 1, False)} U = "
        f"{es(quantile(adv_p, .5), 0, False)} pts (p25 {es(quantile(adv_p, .25), 0, False)} · p75 {es(quantile(adv_p, .75), 0, False)})"
        + (" | MUESTRA CHICA" if n < MIN_N else ""))


def run(hist_path, ev_dir, out_dir, dias_path, commission, paths):
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    folder = os.path.dirname(os.path.abspath(dias_path))
    cand_dias, cand_ops = os.path.join(folder, "candidatos_dias.csv"), os.path.join(folder, "candidatos_operaciones.csv")
    for p in (cand_dias, cand_ops):
        if not os.path.exists(p):
            print(f"Falta {p}: ejecutar primero mnq.ps1 candidatos"); return 2
    base, base_times, partner, partner_times, dates = {}, {}, {}, {}, None
    for cuenta, _ in cd.PLANS:
        ds, days = pase_50k.load_days(dias_path, BASE, cuenta)
        ds2, days2 = pase_50k.load_days(cand_dias, PARTNER, cuenta)
        if (dates is not None and ds != dates) or ds2 != ds:
            raise ValueError("backtest_dias.csv / candidatos_dias.csv: las cuentas o los setups no tienen las mismas fechas")
        dates = ds
        base[cuenta] = {d: x for d, x in zip(ds, days) if x is not None}
        partner[cuenta] = {d: x for d, x in zip(ds2, days2) if x is not None}
        base_times[cuenta] = cd.load_times(os.path.join(folder, "backtest_operaciones.csv"), bt.VERSION, BASE, cuenta)
        partner_times[cuenta] = cd.load_times(cand_ops, cd.VERSION, PARTNER, cuenta)
    with open(hist_path, newline="", encoding="utf-8") as f:
        contract = {r["trade_date"]: r.get("contrato", "") for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    contracts = sorted({contract[d] for d in dates})
    abbr = lambda c: cd.ABBR.get(c, c)

    accepted = {}
    h2_days, h2_sigs = setups.evaluate(hist_path, ev_dir, BASE, accepted)
    motive = {x["fecha"]: x["motivo"] for x in h2_days}
    filled = {s["fecha"] for s in h2_sigs}
    secs = segundos.load_for(hist_path, ev_dir, set(dates))
    sigs, why, study = {}, {}, []
    for d in dates:
        a = accepted.get(d)
        if a is None:
            why[d] = motive.get(d) or "sin_aceptacion"
            continue
        s = secs.get(d)
        if not s:
            why[d] = "sin_segundos"
            continue
        edge = a["vah"] if a["direction"] > 0 else a["val"]
        sig, w = h2m_signal(s, a["direction"], a["from_m"], a["u"],
                            note=f"aceptación {a['acc_ny'][11:16]} {'arriba del VAH' if a['direction'] > 0 else 'abajo del VAL'} {edge * TICK:.2f}; "
                                 f"límite de H2 {'ejecutada' if d in filled else 'sin ejecutar'}")
        why[d] = w
        if sig is None:
            continue
        sig["fecha"] = d
        sigs[d] = sig
        fav, adv = excursion(sig)
        study.append(dict(fecha=d, contract=contract[d], side=sig["side"], acc_ny=a["acc_ny"], entry_ny=sig["entry_ny"], entry=sig["entry"], u=a["u"],
                          two_u=sig["risk"], edge=edge, dist=(sig["entry"] - edge) * a["direction"], filled=d in filled, race=sig["reason"],
                          fav=fav, adv=adv))

    say(f"ACEPTACIÓN A MERCADO {VERSION} — {SETUP}: entrar en la aceptación de {BASE} sin esperar la vuelta al borde (simulación; NO valida una ventaja)")
    say(f"Días: {len(dates)} evaluables de BT-v1 ({dates[0]} a {dates[-1]}) | comisión supuesta USD {commission:.2f} por MNQ | "
        "1 tick de deslizamiento en entradas, stops y salidas por tiempo | barras de 1 segundo")
    say("Contratos: " + ", ".join(f"{abbr(c)} = {c} ({sum(1 for d in dates if contract[d] == c)} días)" for c in contracts))
    n_acc = sum(1 for d in dates if d in accepted)
    say(f"Aceptaciones de {BASE}: {n_acc} días | orden límite de H2 ejecutada: {sum(1 for d in dates if d in filled)} | "
        f"sin ejecutar: {sum(1 for d in dates if d in accepted and d not in filled)} | señales {SETUP}: {len(sigs)}")
    say("Días sin señal: " + (", ".join(f"{k}={v}" for k, v in sorted(cd._count(w for w in why.values() if w != "evento").items())) or "ninguno"))

    say("")
    say("################ 0) ESTUDIO: qué hace el precio desde la entrada (descriptivo) ################")
    say("'primero +2U / -2U' = qué toca antes dentro de los 60 minutos (la carrera propia del setup). Recorridos desde la entrada hasta las 15:55 ET.")
    study_line(say, "TODAS", study)
    study_line(say, "límite de H2 SIN ejecutar", [e for e in study if not e["filled"]])
    study_line(say, "límite de H2 ejecutada", [e for e in study if e["filled"]])
    for c in contracts:
        study_line(say, abbr(c), [e for e in study if e["contract"] == c])
        study_line(say, abbr(c) + " · sin ejecutar", [e for e in study if e["contract"] == c and not e["filled"]])
    if study:
        dist_u = [e["dist"] / e["u"] for e in study]
        say(f"   Distancia de la entrada al borde del valor: mediana {es(quantile(dist_u, .5), 1, False)} U "
            f"(p25 {es(quantile(dist_u, .25), 1, False)} · p75 {es(quantile(dist_u, .75), 1, False)}); 2U mediana "
            f"{es(quantile([e['two_u'] * TICK for e in study], .5), 2, False)} pts")

    rows, days_rows, summary = [], [], []
    say("")
    say(f"################ {SETUP} ################")
    cd.level1(say, SETUP, sigs, contracts, contract, summary)
    h2m_days, h2m_times, per_contract = {}, {}, {}
    for cuenta, plan in cd.PLANS:
        acct = pase_50k.account(cuenta)
        h2m_days[cuenta], per_contract[cuenta], h2m_times[cuenta] = cd.level2(say, SETUP, sigs, dates, contracts, contract, acct, plan, commission,
                                                                              rows, days_rows, summary)
    say("")
    say(f"################ 3) CUENTA — 50K desde el primer día y Monte Carlo PASE-v1 ({paths} caminos de {pase_50k.HORIZON} días, días sueltos, "
        f"semilla {pase_50k.SEED}) ################")
    say("Lo peor del día = suma de lo peor de cada operación (conservador; es la regla de la ficha). Entre corchetes, si cambia, el resultado con el "
        "ORDEN REAL de las operaciones del día.")
    verdict = {}
    for cuenta, plan in cd.PLANS:
        acct = pase_50k.account(cuenta)
        say(f"--- plan {plan} (cuenta {cuenta})")
        b, e2, m = (base[cuenta], base_times[cuenta]), (partner[cuenta], partner_times[cuenta]), (h2m_days[cuenta], h2m_times[cuenta])
        cd.level3(say, f"{BASE} solo (límite)", [b], dates, acct, paths, summary, BASE)
        cd.level3(say, f"{SETUP} solo", [m], dates, acct, paths, summary, SETUP)
        cd.level3(say, f"{PARTNER} solo", [e2], dates, acct, paths, summary, PARTNER)
        cd.level3(say, f"{PARTNER} + {BASE}", [e2, b], dates, acct, paths, summary, PARTNER + "+" + BASE)
        verdict[cuenta] = cd.level3(say, f"{PARTNER} + {SETUP}", [e2, m], dates, acct, paths, summary, PARTNER + "+" + SETUP)
    say("")
    say("################ 4) POR CONTRATO — la 50K empieza el primer día de cada contrato ################")
    for cuenta, plan in cd.PLANS:
        acct = pase_50k.account(cuenta)
        b, e2, m = (base[cuenta], base_times[cuenta]), (partner[cuenta], partner_times[cuenta]), (h2m_days[cuenta], h2m_times[cuenta])
        for c in contracts:
            ds = [d for d in dates if contract[d] == c]
            say(f"--- plan {plan} · {abbr(c)} ({c}): {len(ds)} días, {ds[0]} a {ds[-1]}" + (" | MENOS DE 30 DÍAS: insuficiente" if len(ds) < 30 else ""))
            for title, parts in ((f"{BASE} solo (límite)", [b]), (f"{SETUP} solo", [m]), (f"{PARTNER} solo", [e2]), (f"{PARTNER} + {BASE}", [e2, b]),
                                 (f"{PARTNER} + {SETUP}", [e2, m])):
                days = [cd.combine([p.get(d) for p, _ in parts]) for d in ds]
                ops = sum(1 for p, _ in parts for d in ds if p.get(d) is not None)
                tot = sum(d[0] for d in days if d is not None)
                full = bt.run_account(acct, [None if d is None else (d[0], d[1]) for d in days])
                real = bt.run_account(acct, cd.ordered_days(parts, ds))
                say(f"   {title:22} {ops:3d} oper. | total {es(tot):>10} | 50K: {full['result']:12} día {full['day']:3d} | saldo {es(full['balance'], 2, False)}"
                    + ("" if (real["result"], real["day"]) == (full["result"], full["day"])
                       else f" [con el orden real: {real['result']} día {real['day']}, saldo {es(real['balance'], 2, False)}]"))
                summary.append([VERSION, title, "contrato_" + cuenta, abbr(c), ops, "", f"{tot:.2f}", full["result"], full["day"],
                                f"dias={len(ds)};orden_real={real['result']}:{real['day']}"])
    say("")
    say("################ REGLA (fijada antes de correr) ################")
    say(f"Con plantillas 250/350 {SETUP} tiene que ganar en TODOS los contratos, y la 50K con {PARTNER} + {SETUP} no puede quemarse desde el primer día.")
    for cuenta, plan in cd.PLANS:
        per = per_contract[cuenta]
        parts = [(abbr(c), per.get(abbr(c), (0, 0.0))) for c in contracts]
        every = len(parts) >= 2 and all(k > 0 and tot > 0 for _, (k, tot) in parts)
        j = verdict[cuenta]
        ok = every and j["result"] != "QUEMADA"
        small = any(k < MIN_N for _, (k, tot) in parts)
        say(f"   plan {plan}" + (" (el que decide)" if plan == "250/350" else " (informativo)") + ": "
            + " | ".join(f"{lab} {k} oper. USD {es(tot)}" for lab, (k, tot) in parts)
            + f" | {PARTNER} + {SETUP}: {j['result']} -> " + ("CUMPLE" if ok else "NO CUMPLE")
            + (" (NO VALIDADO: menos de 30 operaciones en algún contrato)" if ok and small else "")
            + ("" if j["real"]["result"] == j["result"] else f" [con el orden real de las operaciones: {j['real']['result']} día {j['real']['day']}]"))
        summary.append([VERSION, SETUP, "regla_" + cuenta, "CUMPLE" if ok else "NO_CUMPLE", "", "", "", j["result"], "", ""])

    relabel = lambda data: [[VERSION] + list(r[1:]) for r in data]
    os.makedirs(out_dir, exist_ok=True)
    for fname, cols, data in (("aceptacion_operaciones.csv", cd.OPS_COLS, relabel(rows)), ("aceptacion_dias.csv", bt.DAYS_COLS, relabel(days_rows)),
                              ("aceptacion_resumen.csv", cd.SUMMARY_COLS, relabel(summary))):
        with open(os.path.join(out_dir, fname), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(data)
    with open(os.path.join(out_dir, "aceptacion_estudio.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(STUDY_COLS)
        for e in study:
            w.writerow([VERSION, e["fecha"], e["contract"], e["side"], e["acc_ny"], e["entry_ny"], f"{e['entry'] * TICK:.2f}", e["u"], e["two_u"],
                        f"{e['edge'] * TICK:.2f}", e["dist"], int(e["filled"]), e["race"], e["fav"], e["adv"]])
    with open(os.path.join(out_dir, "aceptacion_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"aceptacion.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    say("Archivos: evidencia\\aceptacion_resultados.txt, aceptacion_estudio.csv, aceptacion_operaciones.csv, aceptacion_dias.csv, aceptacion_resumen.csv")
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

    def mb(m, h, l, c):
        b = fase_b.Bar()
        b.m, b.h, b.l, b.c, b.ny = m, h, l, c, f"2026-11-24 {(570 + m) // 60:02d}:{(570 + m) % 60:02d}"
        return b

    # Aceptación (setups.h2_day con la lista 'accepted'): VAH 404, VAL 400, U = 4 -> sonda 4, entrada +1. 35 minutos arriba de 408.
    up = [mb(m, 409, 405, 406) for m in range(35)]
    acc = []
    sig, why = setups.h2_day(up + [mb(m, 409, 406, 407) for m in range(35, 60)], 404, 400, 4, acc)
    check(sig is None and why == "sin_retroceso_al_borde" and len(acc) == 1 and acc[0]["direction"] == 1 and acc[0]["level"] == 405
          and acc[0]["from_m"] == 35 and acc[0]["acc_ny"].endswith("10:04"), "aceptación arriba sin vuelta al borde: se informa (lado +1, límite 405, desde el minuto 35)")
    acc = []
    sig, why = setups.h2_day(up + [mb(35, 407, 404, 406), mb(36, 420, 406, 419)], 404, 400, 4, acc)
    check(sig is not None and len(acc) == 1 and acc[0]["from_m"] == 35, "aceptación con vuelta al borde: H2 opera y la aceptación es la misma")
    acc = []
    sig, why = setups.h2_day([mb(m, 409, 405, 406) for m in range(30)] + [mb(m, 406, 402, 403) for m in range(30, 60)], 404, 400, 4, acc)
    check(sig is None and why == "sin_aceptacion" and acc == [], "6 barras afuera y vuelve adentro: no hay aceptación ni lista")
    check(setups.h2_day(up, 404, 400, 4)[1] == "sin_retroceso_al_borde", "h2_day sin la lista opcional no cambia")
    down = [mb(m, 399, 391, 398) for m in range(35)]
    acc = []
    setups.h2_day(down, 404, 400, 4, acc)
    check(len(acc) == 1 and acc[0]["direction"] == -1 and acc[0]["level"] == 399, "aceptación abajo: lado -1, límite 399")

    # H2M: barra de aceptación termina en el minuto 35 (10:05:00 = segundo 2100). U = 10 -> 2U = 20.
    day = [sb(0, 1000, 1010, 990, 1000), sb(2099, 1099, 1100, 1098, 1099), sb(2100, 1100, 1101, 1099, 1100), sb(2200, 1100, 1122, 1095, 1120)]
    s, why = h2m_signal(day, +1, 35, 10)
    check(s is not None and why == "evento" and s["side"] == "COMPRA" and s["entry"] == 1101 and s["stop"] == 1081 and s["target"] == 1121
          and s["risk"] == 20 and s["entry_ny"].endswith("10:05:00") and s["reason"] == "OBJETIVO" and s["ticks"] == 20 and abs(s["R"] - 1.0) < 1e-12,
          "H2M compra: apertura del primer segundo (1100) + 1 = 1101, stop 1081, objetivo 1121 atravesado -> +20 ticks = 1 R")
    check(s["R_espejo"] < 0 and not s["breakout"] and not s["ambiguous"], "H2M: el espejo (venta) pierde en ese camino")
    day = [sb(0, 1000, 1010, 990, 1000), sb(2105, 1100, 1101, 1099, 1100), sb(2200, 1100, 1121, 1081, 1090)]
    s, _ = h2m_signal(day, +1, 35, 10)
    check(s["entry_ny"].endswith("10:05:05") and s["reason"] == "STOP" and s["ticks"] == -21,
          "H2M: sin operaciones a las 10:05:00, entra en el primer segundo que las tiene; 1121 justo no es objetivo; toca 1081 -> -21")
    s, why = h2m_signal([sb(0, 1000, 1010, 990, 1000), sb(2160, 1100, 1101, 1099, 1100)], +1, 35, 10)
    check(s is None and why == "sin_precio_tras_la_barra", "H2M: el primer precio llega un minuto después del cierre de la barra -> sin señal")
    s, why = h2m_signal([sb(0, 1000, 1010, 990, 1000)], +1, 35, 10)
    check(s is None and why == "sin_precio_tras_la_barra", "H2M: no hay precios después de la barra -> sin señal")
    day = [sb(2100, 900, 901, 899, 900), sb(2300, 900, 905, 878, 880)]
    s, _ = h2m_signal(day, -1, 35, 10)
    check(s["side"] == "VENTA" and s["entry"] == 899 and s["stop"] == 919 and s["target"] == 879 and s["reason"] == "OBJETIVO" and s["ticks"] == 20,
          "H2M venta: 900 - 1 = 899, stop 919, objetivo 879 atravesado -> +20")
    day = [sb(2100, 1100, 1101, 1099, 1100), sb(2500, 1100, 1110, 1095, 1105), sb(2100 + RACE_S, 1105, 1300, 1105, 1300)]
    s, _ = h2m_signal(day, +1, 35, 10)
    check(s["reason"] == "TIEMPO_60" and s["exit"] == 1104 and s["ticks"] == 3, "H2M: a los 60 minutos sale en el último cierre (1105) - 1; lo de después no cuenta")
    # Recorrido hasta las 15:55 (segundo 23100): lo de después no cuenta
    day = [sb(2100, 1100, 1101, 1099, 1100), sb(3000, 1100, 1150, 1070, 1100), sb(23099, 1100, 1160, 1100, 1100), sb(23100, 1100, 1400, 900, 1100)]
    s, _ = h2m_signal(day, +1, 35, 10)
    check(excursion(s) == (59, 31), "recorrido: a favor 1160 - 1101 = 59, en contra 1101 - 1070 = 31; el segundo 15:55:00 queda afuera")
    day = [sb(2100, 900, 901, 899, 900), sb(3000, 900, 930, 850, 900)]
    s, _ = h2m_signal(day, -1, 35, 10)
    check(excursion(s) == (49, 31), "recorrido de una venta: a favor 899 - 850 = 49, en contra 930 - 899 = 31")
    check(quantile([1, 2, 3, 4], .5) == 2.5 and quantile([5], .25) == 5 and quantile([], .5) is None and quantile([0, 10], .25) == 2.5,
          "cuantiles con interpolación lineal")
    # Plantilla: riesgo de 20 ticks -> Only50K x10 (stop 50, objetivo 70)
    acct = bt.ACCOUNTS[0]
    day = [sb(2100, 1100, 1101, 1099, 1100), sb(2200, 1100, 1172, 1100, 1170)]
    s, _ = h2m_signal(day, +1, 35, 10)
    tpl = bt.choose_template(bt.templates_for(acct), s["risk"])
    r, m, net, worst, mnet, mworst, comm = cd.template_result(s, tpl, 1.0)
    check(tpl.name == "Only50K x10" and r["reason"] == "OBJETIVO" and r["ticks"] == 70 and abs(net - 340.0) < 1e-9,
          "plantilla: Only50K x10 desde 1101, objetivo 1171 atravesado -> 70 ticks x 10 x 0,50 - 10 = 340")
    s2, _ = h2m_signal(day, +1, 35, 130)
    check(s2["risk"] == 260 and bt.choose_template(bt.templates_for(acct), s2["risk"]) is None, "plantilla: 2U de 260 ticks no entra en ninguna Only50K")
    print(f"AUTOPRUEBA aceptacion ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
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
