"""SETUPS AMT H2 y H3 — reglas fijadas el 27/11/2026 ANTES de cargar la historia (sin operaciones medidas todavía).

Son mediciones sobre datos pasados, no estrategias validadas. No envían órdenes. Cambiar estos parámetros después de ver
resultados es sobreajuste. Escala: U = rango mediano de 1 minuto de la RTH del día anterior (igual que H1-v2); redondeo
piso(x + 0,5), mínimo 1 tick (fase_b.scaled). Referencia: RTH del día hábil anterior P y RTH del día D, ambas COMPLETO.
Deslizamiento: 1 tick en entradas a mercado y en stops. Cierre por tiempo 15:55 ET. Máximo 1 operación por día y por setup.
Barras de 1 minuto: si en un minuto se tocan stop y objetivo, cuenta el stop.

H2-v1 "ACEPTACIÓN AFUERA" (lo opuesto de H1: el valor se mueve y se sigue en esa dirección)
- Episodio: una barra de 5 min (alineadas a 09:30, terminando <= 15:30) con máximo >= VAH + 1,0 x U (arriba) o
  mínimo <= VAL - 1,0 x U (abajo), como la sonda de H1-v2.
- Si la barra del episodio o una de las 6 siguientes cierra de nuevo dentro del VA: rechazo, el lado vuelve a esperar.
- ACEPTACIÓN: 7 barras de 5 min seguidas cierran afuera. Desde el minuto siguiente queda una orden límite en el borde del
  valor (lo que era resistencia ahora es soporte): COMPRA en VAH + 0,25 x U (VENTA en VAL - 0,25 x U), válida hasta 15:30.
  Se ejecuta solo si el precio la atraviesa por 1 tick, al precio de la orden.
- Stop: VAH - 0,5 x U (VENTA: VAL + 0,5 x U): de nuevo adentro del valor = la aceptación falló. Objetivo: 2 x el riesgo.
  En el minuto de la ejecución se cuenta el stop si el mínimo (máximo) lo toca; el objetivo recién desde el minuto siguiente.
H3-v1 "ROTACIÓN EN EL VALOR DE HOY" (días de balance: volver desde un extremo del valor en desarrollo al POC)
- Solo barras de 5 min que empiezan >= 10:30 ET (terminó el rango inicial, IB) y terminan <= 15:00 ET.
- Valor de hoy en desarrollo: perfil RTH de D desde 09:30 hasta el cierre de esa barra (volumen por precio de cada minuto),
  área de valor del 70 % y POC con el mismo cálculo de los niveles (tools/amt_levels.py).
- Balance: el rango de D hasta ese momento es <= 2 x el rango del IB (09:30-10:30). Si no, es día de tendencia: no se opera.
- VENTA: la barra llega a >= VAH de hoy + 0,5 x U y cierra < VAH de hoy. COMPRA: llega a <= VAL de hoy - 0,5 x U y cierra > VAL.
- Entrada al cierre de esa barra +/- 1 tick. Stop: extremo de la barra +/- 0,25 x U. Objetivo: POC de hoy en ese momento.
  Se descarta si la recompensa es menor que el riesgo (R:R >= 1).
Control: las mismas entradas y distancias con dirección contraria (2000 repeticiones al azar). Con menos de 30 operaciones
por setup es descriptivo.

Uso:
  python -I -X utf8 tools/setups.py --historia evidencia/historia_niveles.csv --dir evidencia [--salida evidencia]
  python -I -X utf8 tools/setups.py --autoprueba
"""
import csv
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import fase_b  # noqa: E402
import segundos  # noqa: E402

SETUPS = ("H2-v1", "H3-v1")
TICK = fase_b.TICK
SLIP = fase_b.SLIPPAGE_TICKS
LAST_ENTRY_END = fase_b.ENTRY_LAST_END    # 15:30
EXIT_END = fase_b.EXIT_END                # 15:55
ACCEPT_BARS = fase_b.ACCEPT_BARS
H2_PROBE_U, H2_ENTRY_U, H2_STOP_U, H2_TARGET_R = 1.0, 0.25, 0.5, 2.0
H3_FROM, H3_TO = 60, 330                  # barras que empiezan >= 10:30 y terminan <= 15:00
H3_PROBE_U, H3_STOP_U, H3_BALANCE = 0.5, 0.25, 2.0
IB_END = 60
CONTROL_REPS = 2000
MIN_N = fase_b.MIN_N


def bracket(entry, stop, target, d, bars_after, fill_bar=None):
    """Simulación con stop y objetivo fijos. fill_bar: minuto de ejecución de una orden límite (solo se mira el stop).
    Para llegar al stop el precio pasa antes por la entrada: si el minuto de ejecución toca el stop, salió ahí. Solo es ambiguo
    si ese minuto también tocó el objetivo (pudo ejecutarse, llegar al objetivo y recién después bajar)."""
    mfe = mae = 0
    if fill_bar is not None and (fill_bar.l <= stop if d > 0 else fill_bar.h >= stop):
        px = stop - d * SLIP
        tgt = fill_bar.h >= target + 1 if d > 0 else fill_bar.l <= target - 1
        return dict(exit=px, reason="STOP", ny=fill_bar.ny, ambiguous=tgt, ticks=(px - entry) * d, mfe=0, mae=(entry - px) * d)
    for b in bars_after:
        mfe = max(mfe, ((b.h - entry) if d > 0 else (entry - b.l)))
        mae = max(mae, ((entry - b.l) if d > 0 else (b.h - entry)))
        hit_stop = b.l <= stop if d > 0 else b.h >= stop
        hit_target = b.h >= target + 1 if d > 0 else b.l <= target - 1
        if hit_stop:
            px = stop - d * SLIP
            return dict(exit=px, reason="STOP", ny=b.ny, ambiguous=hit_target, ticks=(px - entry) * d, mfe=mfe, mae=mae)
        if hit_target:
            return dict(exit=target, reason="OBJETIVO", ny=b.ny, ambiguous=False, ticks=(target - entry) * d, mfe=mfe, mae=mae)
        if fase_b.bar_end_s(b) >= EXIT_END * 60:
            px = b.c - d * SLIP
            return dict(exit=px, reason="TIEMPO", ny=b.ny, ambiguous=False, ticks=(px - entry) * d, mfe=mfe, mae=mae)
    last = bars_after[-1] if bars_after else fill_bar
    px = (last.c if last else entry) - d * SLIP
    return dict(exit=px, reason="FIN_DATOS", ny=last.ny if last else "", ambiguous=False, ticks=(px - entry) * d, mfe=mfe, mae=mae)


def five_minute(bars):
    buckets = {}
    for b in bars:
        buckets.setdefault(b.m // 5, []).append(b)
    return [(bi, buckets[bi]) for bi in sorted(buckets)]


def h2_day(bars, vah, val, u, accepted=None):
    """H2-v1 sobre un día. Devuelve (señal o None, motivo).
    accepted: lista opcional que recibe cada ACEPTACIÓN en orden (direction, level, from_m, acc_ny), se ejecute o no la orden
    límite; la usa tools/aceptacion.py (ACE-v1). No cambia el resultado de H2."""
    probe, off_e, off_s = fase_b.scaled(u, H2_PROBE_U), fase_b.scaled(u, H2_ENTRY_U), fase_b.scaled(u, H2_STOP_U)
    sides = {d: dict(state="IDLE", count=0) for d in (-1, +1)}      # -1: aceptación abajo (VENTA), +1: arriba (COMPRA)
    accepted_any = probed_any = False
    for bi, mins in five_minute(bars):
        # minutos de esta barra: órdenes límite armadas (VENTA primero, como H1)
        for b in mins:
            if b.m + 1 > LAST_ENTRY_END:
                break
            for d in (-1, +1):
                s = sides[d]
                if s["state"] != "ARMED" or b.m < s["from_m"]:
                    continue
                level = s["level"]
                if (d > 0 and b.l <= level - 1) or (d < 0 and b.h >= level + 1):
                    stop = (vah - off_s) if d > 0 else (val + off_s)
                    risk = (level - stop) * d
                    target = level + d * int(H2_TARGET_R * risk)
                    after = [x for x in bars if x.m > b.m]
                    res = bracket(level, stop, target, d, after, fill_bar=b)
                    return dict(setup="H2-v1", side="COMPRA" if d > 0 else "VENTA", direction=d, entry=level, stop=stop, target=target,
                                risk=risk, reward=target * d - level * d, entry_ny=b.ny, entry_m=b.m, fill_bar=b, after=after,
                                note=f"aceptación {s['acc_ny']}", **res), "operacion"
        end5 = (bi + 1) * 5
        if end5 > LAST_ENTRY_END:
            continue
        h5, l5, c5 = max(x.h for x in mins), min(x.l for x in mins), mins[-1].c
        for d in (-1, +1):
            s = sides[d]
            if s["state"] in ("ARMED", "DONE"):
                continue
            outside = (d > 0 and h5 >= vah + probe) or (d < 0 and l5 <= val - probe)
            if s["state"] == "IDLE":
                if not outside:
                    continue
                s.update(state="EPISODE", count=0)
                probed_any = True
            back = (d > 0 and c5 < vah) or (d < 0 and c5 > val)
            if back:
                s.update(state="IDLE", count=0)
            else:
                s["count"] += 1
                if s["count"] > ACCEPT_BARS:
                    s.update(state="ARMED", level=(vah + off_e) if d > 0 else (val - off_e), from_m=end5, acc_ny=mins[-1].ny)
                    accepted_any = True
                    if accepted is not None:
                        accepted.append(dict(direction=d, level=s["level"], from_m=end5, acc_ny=mins[-1].ny))
    reason = "sin_episodio" if not probed_any else ("sin_retroceso_al_borde" if accepted_any else "sin_aceptacion")
    return None, reason


def h3_day(bars, minute_profiles, u):
    """H3-v1 sobre un día. minute_profiles: {m: {tick: volumen}}. Devuelve (señal o None, motivo)."""
    probe, off_s = fase_b.scaled(u, H3_PROBE_U), fase_b.scaled(u, H3_STOP_U)
    ib = [b for b in bars if b.m < IB_END]
    if not ib:
        return None, "sin_rango_inicial"
    ib_range = max(b.h for b in ib) - min(b.l for b in ib)
    prof = amt_levels.Profile()
    hi = lo = None
    seen_m = -1
    touched = balance_fail = rr_fail = False
    for bi, mins in five_minute(bars):
        for b in mins:                                   # el perfil y el rango incluyen esta barra completa
            for tk_, v in minute_profiles.get(b.m, {}).items():
                prof.add_bulk(((tk_, v),), 0, 0, "", 0, "")
            hi = b.h if hi is None else max(hi, b.h)
            lo = b.l if lo is None else min(lo, b.l)
            seen_m = b.m
        start5, end5 = bi * 5, (bi + 1) * 5
        if start5 < H3_FROM or end5 > H3_TO or prof.total == 0:
            continue
        dval, dvah, _ = prof.value_area()
        dpoc = prof.poc()
        h5, l5, c5 = max(x.h for x in mins), min(x.l for x in mins), mins[-1].c
        for d in (-1, +1):                               # VENTA primero
            hit = (d < 0 and h5 >= dvah + probe and c5 < dvah) or (d > 0 and l5 <= dval - probe and c5 > dval)
            if not hit:
                continue
            touched = True
            if (hi - lo) > H3_BALANCE * ib_range:
                balance_fail = True
                continue
            entry = c5 + d * SLIP
            stop = (h5 + off_s) if d < 0 else (l5 - off_s)
            risk = (stop - entry) * -d
            reward = (dpoc - entry) * d
            if risk <= 0 or reward <= 0 or reward < risk:
                rr_fail = True
                continue
            after = [x for x in bars if x.m > seen_m]
            res = bracket(entry, stop, dpoc, d, after)
            return dict(setup="H3-v1", side="VENTA" if d < 0 else "COMPRA", direction=d, entry=entry, stop=stop, target=dpoc,
                        risk=risk, reward=reward, entry_ny=mins[-1].ny, entry_m=seen_m, fill_bar=None, after=after,
                        note=f"VA de hoy {fase_b.TICK * dval:.2f}-{fase_b.TICK * dvah:.2f}", **res), "operacion"
    reason = "sin_toque" if not touched else ("dia_de_tendencia" if balance_fail and not rr_fail else ("rr_insuficiente" if rr_fail else "sin_toque"))
    return None, reason


def load_minute_profiles(path, dates):
    """{fecha: {minuto RTH: {tick: volumen}}} desde la columna 'perfil' de *_minutos.csv (suma las filas del mismo minuto)."""
    out = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["segmento"] != "RTH" or row["trade_date"] not in out:
                continue
            ny = row["ny"]
            m = int(ny[11:13]) * 60 + int(ny[14:16]) - (9 * 60 + 30)
            prof = out[row["trade_date"]].setdefault(m, {})
            for item in (row.get("perfil") or "").split():
                p, v = item.split(":")
                k = fase_b.tk(p)
                prof[k] = prof.get(k, 0) + int(v)
    return out


def apply_seconds(sigs, secs):
    """Vuelve a simular cada señal con barras de 1 segundo cuando la fecha las tiene y reproducen exactamente sus minutos
    (segundos.refine). Guarda el resultado con minutos en s['con_minutos'] y marca s['resolucion'] (SEGUNDOS o MINUTOS)."""
    for s in sigs:
        s["con_minutos"] = dict(reason=s["reason"], ambiguous=s["ambiguous"], ticks=s["ticks"], R=s["R"], R_espejo=s["R_espejo"])
        s["resolucion"] = "MINUTOS"
        ref = segundos.refine(secs.get(s["fecha"]), s["after"], s["fill_bar"], s["entry"], s["direction"])
        if ref is None:
            continue
        d = s["direction"]
        res = bracket(s["entry"], s["stop"], s["target"], d, ref[1], ref[0])
        m = bracket(s["entry"], s["entry"] + d * s["risk"], s["entry"] - d * s["reward"], -d, ref[1], ref[0])
        s.update(res)
        s["R"], s["R_espejo"], s["resolucion"] = s["ticks"] / s["risk"], m["ticks"] / s["risk"], "SEGUNDOS"


def evaluate(hist_path, ev_dir, setup, accepted=None):
    """Aplica H2-v1 o H3-v1 a toda la historia. Devuelve (días con motivo, señales). Misma selección de días que H1.
    accepted (solo H2-v1): dict opcional que recibe {fecha: primera aceptación del día + u, vah, val} (para ACE-v1)."""
    if setup not in SETUPS:
        raise ValueError("setup desconocido: " + setup)
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    days, files = [], {}
    for d in sorted(rth):
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        if p not in rth:
            days.append(dict(fecha=d, referencia=p, motivo="sin_referencia")); continue
        if fase_b.other_contract(rth[d], rth[p]):
            days.append(dict(fecha=d, referencia=p, motivo="cambio_de_contrato")); continue
        if rth[p]["estado"] != "COMPLETO":
            days.append(dict(fecha=d, referencia=p, motivo="referencia_" + rth[p]["estado"].lower())); continue
        if rth[d]["estado"] != "COMPLETO":
            days.append(dict(fecha=d, referencia=p, motivo="dia_" + rth[d]["estado"].lower())); continue
        days.append(dict(fecha=d, referencia=p, motivo=None, ref=rth[p]))
        files.setdefault(rth[d]["minutos"], set()).add(d)
        files.setdefault(rth[p]["minutos"], set()).add(p)
    bars, mprof = {}, {}
    for fname, ds in files.items():
        for dd, bb in fase_b.load_minutes(os.path.join(ev_dir, fname), ds).items():
            if bb or dd not in bars:
                bars[dd] = bb
        if setup == "H3-v1":
            for dd, pp in load_minute_profiles(os.path.join(ev_dir, fname), ds).items():
                if pp or dd not in mprof:
                    mprof[dd] = pp
    signals = []
    for day in days:
        if day["motivo"] is not None:
            continue
        u = fase_b.unit_ticks(bars.get(day["referencia"], []))
        if u is None:
            day["motivo"] = "sin_escala_de_referencia"; continue
        b = bars.get(day["fecha"], [])
        day["minutos_rth"] = len(b)
        if setup == "H2-v1":
            acc = []
            sig, reason = h2_day(b, fase_b.tk(day["ref"]["vah"]), fase_b.tk(day["ref"]["val"]), u, acc)
            if accepted is not None and acc:
                accepted[day["fecha"]] = dict(acc[0], u=u, vah=fase_b.tk(day["ref"]["vah"]), val=fase_b.tk(day["ref"]["val"]))
        else:
            sig, reason = h3_day(b, mprof.get(day["fecha"], {}), u)
        day["motivo"] = reason
        if sig:
            sig.update(fecha=day["fecha"], referencia=day["referencia"], u_ticks=u)
            sig["R"] = sig["ticks"] / sig["risk"]
            m = bracket(sig["entry"], sig["entry"] + sig["direction"] * sig["risk"], sig["entry"] - sig["direction"] * sig["reward"],
                        -sig["direction"], sig["after"], sig["fill_bar"])
            sig["R_espejo"] = m["ticks"] / sig["risk"]
            signals.append(sig)
    return days, signals


def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def bar(m, h, l, c):
        b = fase_b.Bar()
        b.m, b.ny = m, f"2026-11-24 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"
        b.o, b.h, b.l, b.c = fase_b.tk(c), fase_b.tk(h), fase_b.tk(l), fase_b.tk(c)
        b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"SINTETICO"}
        return b

    T = fase_b.tk
    vah, val = T(100.0), T(95.0)
    u = 4                                                     # U = 4 ticks: sonda 4, entrada +1, stop -2 (H2)
    # H2: arriba de 101 desde 09:30 y 7 barras de 5 min cerrando afuera (35 min) -> límite COMPRA en 100,25 desde las 10:05
    acc = [bar(m, 101.5, 100.75, 101.0) for m in range(35)]
    # 10:05-10:09 baja y atraviesa 100,25 (mínimo 100,0) -> se ejecuta en 100,25; stop 99,5; riesgo 3 ticks; objetivo 101,75
    pull = [bar(35, 101.0, 100.5, 100.75), bar(36, 100.75, 100.0, 100.5), bar(37, 101.0, 100.25, 100.75), bar(38, 102.0, 100.75, 101.75)]
    s, r = h2_day(acc + pull, vah, val, u)
    check(s is not None and s["side"] == "COMPRA" and s["entry"] == T(100.25) and s["stop"] == T(99.5) and s["risk"] == 3
          and s["target"] == T(101.75) and s["entry_ny"].endswith("10:06") and s["reason"] == "OBJETIVO" and s["ticks"] == 6, "H2 aceptación arriba, retroceso y objetivo 2R")
    s, r = h2_day(acc + [bar(m, 103.0, 101.5, 102.5) for m in range(35, 60)], vah, val, u)
    check(s is None and r == "sin_retroceso_al_borde", "H2 aceptación sin retroceso: no opera")
    rej = [bar(m, 101.5, 100.75, 101.0) for m in range(20)] + [bar(m, 100.5, 99.0, 99.5) for m in range(20, 60)]
    s, r = h2_day(rej, vah, val, u)
    check(s is None and r == "sin_aceptacion", "H2 vuelve adentro a los 20 min: no hay aceptación")
    s, r = h2_day(acc + [bar(35, 101.0, 99.25, 99.5)], vah, val, u)
    check(s is not None and s["reason"] == "STOP" and not s["ambiguous"] and s["exit"] == T(99.25), "H2 el minuto de la ejecución toca el stop (no el objetivo): STOP seguro")
    s, r = h2_day(acc + [bar(35, 102.0, 99.25, 99.5)], vah, val, u)
    check(s is not None and s["reason"] == "STOP" and s["ambiguous"], "H2 el minuto de la ejecución toca stop y objetivo: STOP ambiguo")
    below = [bar(m, 94.25, 93.0, 93.5) for m in range(35)] + [bar(35, 95.0, 93.5, 94.5), bar(36, 94.5, 92.0, 92.25)]
    s, r = h2_day(below, vah, val, u)
    check(s is not None and s["side"] == "VENTA" and s["entry"] == T(94.75) and s["stop"] == T(95.5) and s["target"] == T(93.25)
          and s["reason"] == "OBJETIVO", "H2 aceptación abajo: VENTA en 94,75, stop 95,5, objetivo 93,25")

    # H3: IB 09:30-10:30 entre 100 y 110; perfil con mucho volumen en 104-106 -> VA de hoy angosta alrededor de 105
    ibb = [bar(m, 110.0 if m == 10 else 106.0, 100.0 if m == 20 else 104.0, 105.0) for m in range(60)]
    prof = {m: {T(105.0): 100, T(104.0): 30, T(106.0): 30} for m in range(60)}
    prof[10], prof[20] = {T(110.0): 1, T(105.0): 100}, {T(100.0): 1, T(105.0): 100}
    probe5 = [bar(60, 106.0, 105.0, 105.5), bar(61, 107.5, 105.5, 107.0), bar(62, 107.0, 105.5, 106.0), bar(63, 106.0, 105.0, 105.5),
              bar(64, 105.5, 104.75, 105.25)]
    for b in probe5:
        prof[b.m] = {T(105.0): 10}
    rest = [bar(65, 105.25, 104.5, 104.75), bar(66, 104.75, 104.0, 104.5), bar(67, 104.5, 103.5, 104.0)]
    s, r = h3_day(ibb + probe5 + rest, prof, u)
    # VA de hoy 104-106 (POC 105); la barra 10:30-10:35 llega a 107,5 >= 106 + 0,5 y cierra 105,25 < 106 -> VENTA en 105,0
    # stop 107,5 + 0,25 = 107,75 (riesgo 11), objetivo POC 105,0 -> recompensa 0 < riesgo -> descartada por R:R
    check(s is None and r == "rr_insuficiente", "H3 rechazo arriba con POC demasiado cerca: R:R insuficiente")
    # Perfil por minuto del IB: POC 96 y VA de hoy calculada a mano = [94,5 ; 98,0] (expansión de a un tick desde el POC)
    prof4 = {m: {T(96.0): 300, T(97.0): 100, T(98.0): 100, T(99.0): 100, T(100.0): 100, T(95.0): 50, T(101.0): 10, T(94.0): 10} for m in range(60)}
    ibb4 = [bar(m, 99.5 if m == 10 else 98.25, 94.0 if m == 20 else 95.0, 96.0) for m in range(60)]     # IB 94,0-99,5 (22 ticks)
    sell5 = [bar(60, 98.0, 97.5, 97.75), bar(61, 98.5, 97.75, 98.25), bar(62, 98.25, 97.75, 98.0), bar(63, 98.25, 97.5, 97.75),
             bar(64, 98.0, 97.5, 97.75)]                                                            # llega a 98,5 = VAH + 0,5; cierra 97,75
    after4 = [bar(65, 97.75, 97.0, 97.25), bar(66, 97.25, 95.5, 95.75)]
    s, r = h3_day(ibb4 + sell5 + after4, prof4, u)
    # VENTA en 97,75 - 1 tick = 97,5; stop 98,5 + 0,25 = 98,75 (riesgo 5); objetivo POC 96,0 (recompensa 6); 95,5 <= 95,75 -> objetivo
    check(s is not None and s["side"] == "VENTA" and s["entry"] == T(97.5) and s["stop"] == T(98.75) and s["target"] == T(96.0)
          and s["risk"] == 5 and s["reward"] == 6 and s["entry_ny"].endswith("10:34") and s["reason"] == "OBJETIVO" and s["ticks"] == 6,
          "H3 VENTA en 97,5, stop 98,75, objetivo POC 96")
    s, r = h3_day(ibb4 + [bar(60, 98.0, 97.5, 97.75), bar(61, 99.0, 97.75, 98.25)] + sell5[2:] + after4, prof4, u)
    # mismo caso con máximo 99,0: stop 99,25 (riesgo 7) > recompensa 6 -> descartada
    check(s is None and r == "rr_insuficiente", "H3 recompensa 6 < riesgo 7: descartada")
    trend = [bar(m, 101.0, 99.0, 100.0) for m in range(60)] + [bar(m, 100 + (m - 59) * 0.5 + 1, 100 + (m - 59) * 0.5 - 1, 100 + (m - 59) * 0.5)
                                                            for m in range(60, 100)]
    profT = {m: {T(100.0): 100} for m in range(100)}
    s, r = h3_day(trend, profT, u)
    check(s is None, "H3 día de tendencia (rango > 2 x IB): no opera")
    print(f"AUTOPRUEBA setups (H2-v1, H3-v1; escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas"
          + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    hist_path = argv[argv.index("--historia") + 1] if "--historia" in argv else None
    if not hist_path:
        print(__doc__); return 2
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    rows = []
    px = lambda t: f"{t * TICK:.2f}"
    for setup in SETUPS:
        days, sigs = evaluate(hist_path, ev_dir, setup)
        apply_seconds(sigs, segundos.load_for(hist_path, ev_dir, {s["fecha"] for s in sigs}) if sigs else {})
        ev = [d for d in days if "minutos_rth" in d]
        say(f"{setup} — {'aceptación afuera (continuación)' if setup == 'H2-v1' else 'rotación en el valor de hoy (balance)'} | días evaluables {len(ev)} | señales {len(sigs)}")
        motivos = {}
        for d in days:
            motivos[d["motivo"]] = motivos.get(d["motivo"], 0) + 1
        say("  Días por resultado: " + ", ".join(f"{k}={v}" for k, v in sorted(motivos.items(), key=lambda kv: str(kv[0]))))
        for s in sigs:
            cm = s["con_minutos"]
            changed = s["resolucion"] == "SEGUNDOS" and (cm["reason"] != s["reason"] or cm["ticks"] != s["ticks"])
            say(f"  {s['fecha']} {s['side']:6} entrada {px(s['entry'])} {s['entry_ny'][11:]} stop {px(s['stop'])} objetivo {px(s['target'])} -> "
                f"{s['reason']:9} {s['ticks']:+5d} ticks ({s['R']:+.2f} R){' ambiguo' if s['ambiguous'] else ''} | espejo {s['R_espejo']:+.2f} R"
                + (" [seg]" if s["resolucion"] == "SEGUNDOS" else " [min]")
                + (f" | con minutos: {cm['reason']}{' ambiguo' if cm['ambiguous'] else ''} {cm['R']:+.2f} R" if changed else ""))
            rows.append([setup, s["fecha"], s["side"], s["entry_ny"], px(s["entry"]), px(s["stop"]), px(s["target"]), s["risk"], s["reward"],
                         s["reason"], int(s["ambiguous"]), s["ticks"], f"{s['R']:.3f}", f"{s['R_espejo']:.3f}", s["note"],
                         s["resolucion"], cm["reason"], int(cm["ambiguous"]), f"{cm['R']:.3f}"])
        if sigs:
            st = fase_b.stats([s["R"] for s in sigs])
            rng = random.Random(97531)
            ctrl = [sum(s["R"] if rng.random() < 0.5 else s["R_espejo"] for s in sigs) / len(sigs) for _ in range(CONTROL_REPS)]
            say(f"  Resumen: media {st['mean']:+.3f} R (IC 95 % {st['ci'][0]:+.2f} a {st['ci'][1]:+.2f}) | total {st['total']:+.2f} R | "
                f"control al azar >= real: {sum(1 for c in ctrl if c >= st['mean']) / CONTROL_REPS:.2f}")
            n_sec = sum(1 for s in sigs if s["resolucion"] == "SEGUNDOS")
            st_min = fase_b.stats([s["con_minutos"]["R"] for s in sigs])
            say(f"  Resolución: {n_sec} de {len(sigs)} con segundos | ambiguos con minutos {sum(1 for s in sigs if s['con_minutos']['ambiguous'])} -> ahora "
                f"{sum(1 for s in sigs if s['ambiguous'])} | media con minutos {st_min['mean']:+.3f} R")
            if len(sigs) < MIN_N:
                say(f"  MUESTRA INSUFICIENTE: {len(sigs)} operaciones (< {MIN_N}). Descriptivo.")
        say("")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "setups_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["setup", "fecha", "lado", "entrada_ny", "entrada", "stop", "objetivo", "riesgo_ticks", "recompensa_ticks", "motivo",
                    "ambiguo", "resultado_ticks", "R", "R_espejo", "nota", "resolucion", "motivo_con_minutos", "ambiguo_con_minutos", "R_con_minutos"])
        w.writerows(rows)
    with open(os.path.join(out_dir, "setups_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"setups.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
