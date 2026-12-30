"""BARRIDO (BARR-v1) — cuando el precio perfora un máximo o mínimo obvio y vuelve, ¿sigue volviendo? ¿Y la orden grande lo confirma?

Medición de tasas: NO simula entradas, NO envía órdenes, NO usa plantillas ni cuentas, NO toca el bot. Ficha fijada ANTES de
calcular frecuencias y desenlaces (README, sección «Barrido — BARR-v1»). Cambiarla después de ver resultados es sobreajuste.

Días: los evaluables de los otros estudios (RTH COMPLETO con segundos, día hábil anterior COMPLETO y del mismo contrato).
  MNQ 03-26, 06-26, 09-26 y 12-26. MNQ 03-26 es el contrato ciego (CONF-v1 no lo vio).
Niveles: máximo y mínimo de la RTH anterior; máximo y mínimo de la noche (ON-v1, noche completa).
Lado: un máximo se barre desde abajo y un mínimo desde arriba; la RTH tiene que abrir ADENTRO (estrictamente abajo del máximo o
  arriba del mínimo). Si abre en el nivel o ya del otro lado, ese nivel no da evento ese día.
Perforación (t0): primer segundo RTH (09:30:00 a 15:29:59 ET) que opera al menos 1 tick más allá del nivel. Una por nivel y día.
Después, durante 300 s [t0, t0 + 300), lo primero que ocurra:
  VUELTA = vuelve adentro del nivel al menos R = 0,25 U (piso(x + 0,5), mínimo 1 tick). En el segundo de la perforación solo
           cuenta el CIERRE de ese segundo; en los siguientes, cualquier precio negociado.
  TOPE   = llega a 2U más allá del nivel. En el segundo de la perforación, tope y cierre adentro = TOPE (ocurrió antes).
  Vuelta y tope en un mismo segundo posterior = AMBIGUO.
  Clases: BARRIDO (vuelta) · RUPTURA (tope) · SIN_VUELTA (nada en 300 s) · AMBIGUO. Solo BARRIDO da evento.
t1 = segundo de la vuelta + 1 s; p1 = cierre del segundo de la vuelta (último precio antes de t1).
Desenlace (el de CONF-v1), desde t1 y desde p1, barras de 1 segundo, 60 minutos y hasta las 15:55 ET: GANA si primero llega a
  p1 + 2U en el sentido de la vuelta; PIERDE si primero llega a 2U en el sentido de la perforación; los dos en el mismo segundo =
  AMBIGUO; ninguno = SIN_RESOLVER. U = rango mediano de 1 minuto de la RTH anterior.
Flujo de la ventana [t0, t1), ticks del disco de NinjaTrader con su cotización asociada (rutas de confirmacion.py):
  F1 órdenes agrupadas BIG-v0.2 (pausa 50 ms, >= 200 contratos) que EMPIEZAN en la ventana; neto = al ask - al bid.
     A_FAVOR (neto en el sentido de la vuelta) / EN_CONTRA / SIN_ORDEN / MIXTA.
  F2 r = (compras - ventas) en el sentido de la vuelta / (compras + ventas). A_FAVOR r >= +0,10; EN_CONTRA r <= -0,10; si no, PAREJO.
Hipótesis: (0) el barrido gana más del 50 %; (a) F1 A_FAVOR gana más que SIN_ORDEN; (b) F2 A_FAVOR gana más que EN_CONTRA.
Veredicto estricto: CONFIRMA solo con el sentido fijado en los CUATRO contratos, >= 30 resueltos por contrato (en a y b, por grupo
  y contrato) y p del conjunto < 0,0167. Con menos de 30: MUESTRA INSUFICIENTE. Si no: NO VALIDADO.
Lectura ciega: SIGUE si en MNQ 03-26 solo va en el sentido fijado ((0): > 50 % con >= 30 resueltos; (a) y (b): >= 10 resueltos por
  grupo) Y el conjunto de los cuatro contratos da p < 0,05 en ese sentido. Sin esos mínimos: MUESTRA INSUFICIENTE. Si no: NO SIGUE.
  La base además se lee con un barrido por día y por lado (el de t0 más temprano; con el mismo t0, el de ayer): si esa lectura no
  queda del mismo lado del 50 %, la base no puede dar SIGUE.
Secundario (solo descriptivo): plazo de la vuelta de 120 y de 600 s; cada nivel; ayer contra noche; F1 con >= 100; primera hora
  (perforación antes de las 10:30 ET) contra el resto; mecha corta (lo más lejos <= 0,5 U) contra larga.
Enmiendas del 05/12/2026, entre las 15:43 y las 15:47 ART (después de las frecuencias, ANTES de calcular ningún desenlace; README):
  (c) con F1 EN_CONTRA (orden grande empujando la perforación, y el precio volvió igual) gana más que con SIN_ORDEN. Mismas reglas;
      el estricto exige p < 0,0125 (cuatro hipótesis) y la lectura ciega además se mira sin repetidos.
  Secundario «vuelta firme»: la misma medición con R = 1 U en vez de 0,25 U (ventana, p1 y carrera propios). Solo descriptivo.

Uso (python -I -X utf8; corre con prioridad baja para no quitarle procesador a NinjaTrader):
  barrido.py --autoprueba                                              escenarios SINTÉTICOS
  barrido.py --frecuencias --historia evidencia/historia_niveles.csv [--db <db\\tick>] [--dir evidencia] [--salida evidencia]
      Solo cobertura y frecuencias (perforaciones, clases, flujo): NO calcula desenlaces. -> barrido_frecuencias.txt
  barrido.py --historia evidencia/historia_niveles.csv [--db <db\\tick>] [--dir evidencia] [--salida evidencia] [--procesos 4]
      El estudio: barrido_resultados.txt, barrido_eventos.csv, barrido_resumen.csv, barrido_verificacion.txt
"""
import collections
import csv
import math
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import bigtrades  # noqa: E402
import confirmacion as conf  # noqa: E402
import contexto  # noqa: E402
import fase_b  # noqa: E402
import ncd_ticks  # noqa: E402
import noche  # noqa: E402
import rafagas  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "BARR-v1"
TICK = fase_b.TICK
SEC = ncd_ticks.SEC
MS = rafagas.MS
PIERCE_TK = 1                          # ticks más allá del nivel para perforar
WINDOW_S = 300                         # plazo principal de la vuelta
OTHER_WINDOWS = (120, 600)             # secundario
SCAN_S = max((WINDOW_S,) + OTHER_WINDOWS)
RET_MULT = 0.25                        # R = 0,25 U adentro del nivel
CAP_U = conf.RACE_U                    # tope: 2U más allá del nivel
RACE_U, RACE_S, LAST_S, EXIT_S = conf.RACE_U, conf.RACE_S, conf.LAST_S, conf.EXIT_S
BIG, BIG_ALT, PAUSE_MS = conf.BIG, conf.BIG_ALT, conf.PAUSE_MS
MIN_N = fase_b.MIN_N                   # 30 resueltos por contrato (y por grupo en a y b)
MIN_BLIND = 10                         # resueltos por grupo en el contrato ciego para leer (a) y (b)
ALPHA = 0.0167                         # Bonferroni por tres hipótesis (veredicto estricto)
ALPHA_GO = 0.05                        # lectura ciega: p del conjunto
OPEN_HOUR_S = 3600                     # primera hora: perforación antes de las 10:30 ET
SHORT_WICK = 0.5                       # mecha corta: lo más lejos <= 0,5 U
LEVELS = ("MAX_AYER", "MIN_AYER", "MAX_NOCHE", "MIN_NOCHE")
SIDE = {"MAX_AYER": +1, "MAX_NOCHE": +1, "MIN_AYER": -1, "MIN_NOCHE": -1}
CONTRACTS = ("MNQ_MAR26", "MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26")
BLIND = "MNQ_MAR26"
LAST_DAY = "2026-11-25"                # último día de BARR-v1: la muestra queda congelada (los días nuevos son de MECHA-v1, tools\mecha.py)
RESOLVED = ("GANA", "PIERDE")
OUTCOME = {"RECHAZA": "GANA", "ATRAVIESA": "PIERDE", "AMBIGUO": "AMBIGUO", "SIN_RESOLVER": "SIN_RESOLVER"}
FIRM_MULT = 1.0                        # enmienda: «vuelta firme» = 1 U adentro del nivel (secundario)
ALPHA_C = 0.0125                       # enmienda: estricto de (c), Bonferroni por cuatro hipótesis
HYPS = (("a", "Orden grande a favor de la vuelta (F1)", "f1", "A_FAVOR", "SIN_ORDEN"),
        ("b", "Delta de la ventana (F2)", "f2", "A_FAVOR", "EN_CONTRA"),
        ("c", "Orden grande empujando la perforación (F1) — enmienda", "f1", "EN_CONTRA", "SIN_ORDEN"))


# ---------------------------------------------------------------- reglas (funciones puras, probadas en --autoprueba)
def in_sample(d, contract):
    """Día de la muestra de BARR-v1: uno de los cuatro contratos y hasta LAST_DAY. Lo demás no entra (es de MECHA-v1 o de nadie)."""
    return contract in CONTRACTS and d <= LAST_DAY


def find_pierce(secs, level, side, last_s=LAST_S, pierce=PIERCE_TK):
    """Primera perforación del día: (índice del segundo o None, motivo). side = +1 máximo (se perfora hacia arriba), -1 mínimo."""
    if not secs:
        return None, "sin_datos"
    o = secs[0].o
    if side * (o - level) >= 0:
        return None, ("abre_en_el_nivel" if o == level else "abre_pasado")
    lim = level + side * pierce
    for i, b in enumerate(secs):
        if b.s >= last_s:
            break
        if (b.h >= lim) if side > 0 else (b.l <= lim):
            return i, "perfora"
    return None, "sin_perforacion"


def after_pierce(secs, i0, level, side, u, scan_s=SCAN_S, ret_mult=RET_MULT, cap_u=CAP_U, close_only_first=True):
    """Lo primero que ocurre desde la perforación (secs[i0]) dentro de scan_s segundos: VUELTA, TOPE, AMBIGUO o NADA.
    dict(que, i, s, dur, extremo): extremo = lo más lejos que llegó más allá del nivel (ticks) hasta ese segundo inclusive."""
    t0 = secs[i0].s
    r = fase_b.scaled(u, ret_mult)
    far_cap = cap_u * u
    ext = 0
    for j in range(i0, len(secs)):
        b = secs[j]
        if b.s >= t0 + scan_s:
            break
        far = side * ((b.h if side > 0 else b.l) - level)
        if far > ext:
            ext = far
        hit_cap = far >= far_cap
        if j == i0 and close_only_first:
            hit_back = side * (level - b.c) >= r
        else:
            hit_back = side * (level - (b.l if side > 0 else b.h)) >= r
        if hit_cap and hit_back:
            # En el segundo de la perforación el tope (más allá del nivel) ocurrió antes del cierre; después, el orden no se conoce.
            return dict(que="TOPE" if j == i0 else "AMBIGUO", i=j, s=b.s, dur=b.s - t0, extremo=ext)
        if hit_cap:
            return dict(que="TOPE", i=j, s=b.s, dur=b.s - t0, extremo=ext)
        if hit_back:
            return dict(que="VUELTA", i=j, s=b.s, dur=b.s - t0, extremo=ext)
    return dict(que="NADA", i=None, s=None, dur=None, extremo=ext)


def klass(que, dur, w=WINDOW_S):
    """Clase de la perforación con un plazo de w segundos: la vuelta o el tope cuentan si ocurren en [t0, t0 + w)."""
    if que == "NADA" or dur >= w:
        return "SIN_VUELTA"
    return {"VUELTA": "BARRIDO", "TOPE": "RUPTURA", "AMBIGUO": "AMBIGUO"}[que]


def pierce_event(secs, level, side, u, ret_mult=RET_MULT):
    """Perforación del día con lo que pasó después: (dict o None, motivo). d = sentido de la vuelta (convención de CONF-v1)."""
    i0, why = find_pierce(secs, level, side)
    if i0 is None:
        return None, why
    res = after_pierce(secs, i0, level, side, u, ret_mult=ret_mult)
    b0 = secs[i0]
    ev = dict(i0=i0, t0=b0.s, t0_ny=b0.ny, lado=side, d=-side, que=res["que"], dur=res["dur"], extremo=res["extremo"],
              r_ticks=fase_b.scaled(u, ret_mult))
    if res["que"] == "VUELTA":
        b = secs[res["i"]]
        ev.update(tc=b.s, t1=b.s + 1, p1=b.c, ventana=b.s + 1 - b0.s)
    return ev, "perfora"


def binom_p(k, n):
    """Binomial exacto bilateral contra 50 %: suma de las probabilidades <= la observada (aritmética entera). None si n = 0."""
    if n == 0:
        return None
    obs = math.comb(n, k)
    return min(1.0, sum(c for c in (math.comb(n, x) for x in range(n + 1)) if c <= obs) / 2 ** n)


def verdict_base(per_contract, p_all, contracts=CONTRACTS, min_n=MIN_N, alpha=ALPHA):
    """per_contract = {contrato: (gana, resueltos)}; hipótesis: tasa > 50 % en todos."""
    if any(c not in per_contract or per_contract[c][1] < min_n for c in contracts):
        return "MUESTRA INSUFICIENTE"
    if all(2 * k > n for k, n in (per_contract[c] for c in contracts)) and p_all is not None and p_all < alpha:
        return "CONFIRMA"
    return "NO VALIDADO"


def go_base(blind, pooled, p_all, dedup, min_n=MIN_N, alpha=ALPHA_GO):
    """Lectura ciega de la base: blind, pooled y dedup = (gana, resueltos) de MNQ 03-26, del conjunto y del conjunto sin repetidos."""
    k, n = blind
    if n < min_n:
        return "MUESTRA INSUFICIENTE"
    if 2 * k > n and 2 * pooled[0] > pooled[1] and p_all is not None and p_all < alpha and 2 * dedup[0] > dedup[1]:
        return "SIGUE"
    return "NO SIGUE"


def go_flow(blind_a, blind_b, all_a, all_b, p_all, min_n=MIN_BLIND, alpha=ALPHA_GO, dedup=None):
    """Lectura ciega de (a), (b) y (c): cada argumento = (gana, resueltos); hipótesis: tasa del grupo A > tasa del grupo B.
    dedup = ((gana A, resueltos A), (gana B, resueltos B)) del conjunto sin repetidos: si se da, tiene que ir en el mismo sentido."""
    (ka, na), (kb, nb) = blind_a, blind_b
    if na < min_n or nb < min_n:
        return "MUESTRA INSUFICIENTE"
    if dedup is not None and not dedup[0][0] * dedup[1][1] > dedup[1][0] * dedup[0][1]:
        return "NO SIGUE"
    if ka * nb > kb * na and all_a[0] * all_b[1] > all_b[0] * all_a[1] and p_all is not None and p_all < alpha:
        return "SIGUE"
    return "NO SIGUE"


def dedupe(events):
    """Un barrido por día y por lado: el de t0 más temprano; con el mismo t0, el del nivel de ayer."""
    best = {}
    for e in events:
        k = (e["fecha"], e["lado"])
        rank = (e["t0"], 0 if e["nivel"].endswith("AYER") else 1)
        if k not in best or rank < best[k][0]:
            best[k] = (rank, e)
    return [v[1] for v in best.values()]


def classify(e):
    """F1, F1 (100) y F2 del barrido (solo con ticks verificados); d = sentido de la vuelta."""
    tk = e.get("tk") or {}
    e["estado_ticks"] = tk.get("estado", "SIN_TICKS")
    if e["estado_ticks"] != "VERIFICADO":
        e.update(f1="", f1_100="", f2="", r=None)
        return
    d = e["d"]
    e["f1"] = conf.classify_f1(tk["o200"][0], tk["o200"][1], tk["o200"][2], d)
    e["f1_100"] = conf.classify_f1(tk["o100"][0], tk["o100"][1], tk["o100"][2], d)
    e["f2"] = conf.classify_f2(tk["compras"], tk["ventas"], d)
    e["r"] = conf.ratio(tk["compras"], tk["ventas"], d)


def tags(e):
    """Cortes del secundario."""
    e["hora"] = "PRIMERA_HORA" if e["t0"] < OPEN_HOUR_S else "RESTO"
    e["mecha"] = "CORTA" if e["extremo"] <= SHORT_WICK * e["u_ticks"] else "LARGA"
    e["origen"] = "AYER" if e["nivel"].endswith("AYER") else "NOCHE"


# ---------------------------------------------------------------- historia
def build(hist_path, ev_dir, with_outcome, say=print, day_filter=in_sample):
    """Días con motivo, perforaciones (todas las clases) y barridos (vuelta dentro de SCAN_S). Los segundos se leen archivo por
    archivo; el desenlace (si se pide) se calcula mientras están en memoria. day_filter(fecha, contrato) decide qué días entran:
    por defecto los de BARR-v1; el día anterior que sirve de referencia puede estar fuera del filtro."""
    rth = bigtrades.history_rows(hist_path)
    complete = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    days, ok = [], {}
    skipped = 0
    for d in complete:
        r = rth[d]
        if not day_filter(d, r.get("contrato", "")):
            skipped += 1
            continue
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        rp = rth.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or fase_b.other_contract(r, rp):
            days.append(dict(fecha=d, contrato=r.get("contrato", ""), motivo="sin_referencia_del_mismo_contrato"))
        else:
            day = dict(fecha=d, contrato=r.get("contrato", ""), motivo="evaluable", ref=p)
            days.append(day)
            ok[d] = day
    if skipped:
        say(f"   sesiones COMPLETO que esta ficha no toma (otra fecha u otro contrato): {skipped}")
    say(f"   leyendo minutos (U de ayer y noche) de {len(ok)} días evaluables...")
    bar_files, night_files, sec_files = {}, {}, {}
    for d, day in ok.items():
        bar_files.setdefault(rth[day["ref"]]["minutos"], set()).add(day["ref"])
        night_files.setdefault(rth[d]["minutos"], set()).add(d)
        sec_files.setdefault(rth[d]["segundos"], set()).add(d)
    bars, night = {}, {}
    for fname, ds in bar_files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    for fname, ds in night_files.items():
        night.update(contexto.load_night_and_open(os.path.join(ev_dir, fname), ds))
    pierces, events, firm = [], [], []

    def finish(ev, d, s, starts, u):
        ev["t1_ny"] = conf.ny_of_s(d, ev["t1"])
        tags(ev)
        if with_outcome:
            res, at = conf.race(s, ev["t1"], ev["p1"], ev["d"], u, starts=starts)
            ev.update(desenlace=OUTCOME[res], fin_ny=at.ny if at else "", seg_hasta=(at.s - ev["t1"]) if at else "")

    for fname, ds in sorted(sec_files.items()):
        say(f"   leyendo segundos de {fname} ({len(ds)} días)...")
        secs = segundos.load(os.path.join(ev_dir, fname), ds)
        for d in sorted(ds):
            day = ok[d]
            s = secs.get(d)
            if not s:
                day["motivo"] = "sin_segundos"
                continue
            if not bars.get(day["ref"]):
                day["motivo"] = "sin_minutos_de_ayer"
                continue
            rp = rth[day["ref"]]
            u = fase_b.unit_ticks(bars[day["ref"]])
            lv = noche.night_levels(night.get(d, ([], None))[0], d)
            day.update(u_ticks=u, apertura=s[0].o, noche="completa" if lv and lv[2] else ("incompleta" if lv else "sin_noche"))
            levels = [("MAX_AYER", fase_b.tk(rp["maximo"])), ("MIN_AYER", fase_b.tk(rp["minimo"]))]
            if lv and lv[2]:
                levels += [("MAX_NOCHE", lv[0]), ("MIN_NOCHE", lv[1])]
            day["niveles"] = {}
            starts = [b.s for b in s]
            for name, level in levels:
                ev, why = pierce_event(s, level, SIDE[name], u)
                day["niveles"][name] = why
                if ev is None:
                    continue
                common = dict(fecha=d, contrato=day["contrato"], nivel=name, precio_nivel=level, apertura=s[0].o, u_ticks=u)
                ev.update(common, variante="PRINCIPAL")
                for w in (WINDOW_S,) + OTHER_WINDOWS:
                    ev[f"clase_{w}"] = klass(ev["que"], ev["dur"], w)
                # Enmienda: «vuelta firme» (R = 1 U), la misma perforación con otra exigencia de vuelta.
                evf, _ = pierce_event(s, level, SIDE[name], u, ret_mult=FIRM_MULT)
                evf.update(common, variante="FIRME")
                for w in (WINDOW_S,) + OTHER_WINDOWS:
                    evf[f"clase_{w}"] = klass(evf["que"], evf["dur"], w)
                ev["clase_firme"] = evf[f"clase_{WINDOW_S}"]
                pierces.append(ev)
                if evf[f"clase_{WINDOW_S}"] == "BARRIDO":
                    finish(evf, d, s, starts, u)
                    firm.append(evf)
                if ev["que"] != "VUELTA":
                    continue
                finish(ev, d, s, starts, u)
                events.append(ev)
        del secs
    return days, pierces, events, firm, rth


# ---------------------------------------------------------------- informe
def kn(evs):
    xs = [e for e in evs if e.get("desenlace") in RESOLVED]
    return sum(1 for e in xs if e["desenlace"] == "GANA"), len(xs)


def base_rows(evs):
    """{contrato | TODOS: (gana, resueltos, p binomial contra 50 %)}"""
    out = {}
    for c in list(CONTRACTS) + ["TODOS"]:
        k, n = kn(evs if c == "TODOS" else [e for e in evs if e["contrato"] == c])
        out[c] = (k, n, binom_p(k, n))
    return out


def hyp_rows(evs, key, ga, gb):
    """{contrato | TODOS: ((gana A, resueltos A), (gana B, resueltos B), p de Fisher)}"""
    out = {}
    for c in list(CONTRACTS) + ["TODOS"]:
        sub = evs if c == "TODOS" else [e for e in evs if e["contrato"] == c]
        (ka, na), (kb, nb) = kn([e for e in sub if e[key] == ga]), kn([e for e in sub if e[key] == gb])
        out[c] = ((ka, na), (kb, nb), conf.fisher(ka, na - ka, kb, nb - kb))
    return out


def ptxt(p):
    return f"{p:.4f}" if p is not None else "-"


def print_base(say, rows, indent="      "):
    say(f"{indent}{'contrato':10}  {'gana/resueltos (IC 95 %)':32}  binomial p (contra 50 %)")
    for c in list(CONTRACTS) + ["TODOS"]:
        k, n, p = rows[c]
        say(f"{indent}{c:10}  {conf.rate_txt(k, n):32}  {ptxt(p)}" + ("   <- contrato ciego" if c == BLIND else ""))


def print_hyp(say, rows, ga, gb, indent="      "):
    say(f"{indent}{'contrato':10}  {ga + ': gana/resueltos (IC 95 %)':36}  {gb + ': gana/resueltos (IC 95 %)':36}  diferencia  Fisher p")
    for c in list(CONTRACTS) + ["TODOS"]:
        (ka, na), (kb, nb), p = rows[c]
        diff = f"{100 * (ka / na - kb / nb):+6.1f} pp" if na and nb else "     -   "
        say(f"{indent}{c:10}  {conf.rate_txt(ka, na):36}  {conf.rate_txt(kb, nb):36}  {diff:10}  {ptxt(p)}" + ("   <- contrato ciego" if c == BLIND else ""))


def classes_line(evs, key):
    parts = []
    for v in sorted({e[key] for e in evs}):
        k, n = kn([e for e in evs if e[key] == v])
        parts.append(f"{v or '(sin ticks)'} {conf.rate_txt(k, n).strip()}")
    return " | ".join(parts)


def outcome_counts(evs):
    c = collections.Counter(e.get("desenlace", "") for e in evs)
    return " | ".join(f"{k} {c.get(k, 0)}" for k in ("GANA", "PIERDE", "AMBIGUO", "SIN_RESOLVER"))


def srow(bloque, hyp, c, ga, a, gb, b, p, ver=""):
    (ka, na), (kb, nb) = a, b
    wa, wb = volumen_amt.wilson(ka, na), (volumen_amt.wilson(kb, nb) if nb else None)
    f = lambda x: f"{x:.4f}" if x is not None else ""
    return [VERSION, bloque, hyp, c, ga, na, ka, f(ka / na) if na else "", f(wa[0]) if wa else "", f(wa[1]) if wa else "",
            gb, nb if gb else "", kb if gb else "", f(kb / nb) if nb else "", f(wb[0]) if wb else "", f(wb[1]) if wb else "",
            f(ka / na - kb / nb) if na and nb else "", f"{p:.6f}" if p is not None else "", ver]


def base_block(say, evs, bloque, summary, decide=False, dedup_kn=None):
    rows = base_rows(evs)
    print_base(say, rows)
    ver = go = ""
    if decide:
        ver = verdict_base({c: rows[c][:2] for c in CONTRACTS}, rows["TODOS"][2])
        go = go_base(rows[BLIND][:2], rows["TODOS"][:2], rows["TODOS"][2], dedup_kn)
        say(f"      VEREDICTO ESTRICTO (0): {ver}   [> 50 % en los 4 contratos: {'sí' if all(2 * rows[c][0] > rows[c][1] for c in CONTRACTS) else 'no'} | "
            f">= {MIN_N} resueltos por contrato: {'sí' if all(rows[c][1] >= MIN_N for c in CONTRACTS) else 'no'} | "
            f"p del conjunto < {ALPHA}: {'sí' if rows['TODOS'][2] is not None and rows['TODOS'][2] < ALPHA else 'no'}]")
        say(f"      LECTURA CIEGA (0): {go}   [{BLIND} > 50 % con >= {MIN_N} resueltos: {'sí' if rows[BLIND][1] >= MIN_N and 2 * rows[BLIND][0] > rows[BLIND][1] else 'no'} | "
            f"conjunto > 50 % con p < {ALPHA_GO}: {'sí' if 2 * rows['TODOS'][0] > rows['TODOS'][1] and rows['TODOS'][2] is not None and rows['TODOS'][2] < ALPHA_GO else 'no'} | "
            f"sin repetidos > 50 %: {'sí' if 2 * dedup_kn[0] > dedup_kn[1] else 'no'}]")
    for c in list(CONTRACTS) + ["TODOS"]:
        k, n, p = rows[c]
        summary.append(srow(bloque, "0", c, "BARRIDO", (k, n), "", (0, 0), p, (f"{ver} / {go}" if decide and c == "TODOS" else ("" if decide else "descriptivo"))))
    return ver, go


def hyp_block(say, evs, bloque, summary, decide=False, hyps=HYPS, f1_key="f1"):
    out = {}
    for h, title, key, ga, gb in hyps:
        key = f1_key if key == "f1" else key
        rows = hyp_rows(evs, key, ga, gb)
        say(f"   ({h}) {title}: ¿{ga} gana más que {gb}?")
        print_hyp(say, rows, ga, gb)
        say(f"      todas las clases (TODOS): {classes_line(evs, key)}")
        same = all(rows[c][0][1] and rows[c][1][1] and rows[c][0][0] * rows[c][1][1] > rows[c][1][0] * rows[c][0][1] for c in CONTRACTS)
        ver = go = ""
        if decide:
            alpha = ALPHA_C if h == "c" else ALPHA
            ver = conf.verdict({c: rows[c][:2] for c in CONTRACTS}, rows["TODOS"][2], contracts=CONTRACTS, min_n=MIN_N, alpha=alpha)
            dd = hyp_rows(dedupe(evs), key, ga, gb) if h == "c" else None
            go = go_flow(rows[BLIND][0], rows[BLIND][1], rows["TODOS"][0], rows["TODOS"][1], rows["TODOS"][2], dedup=dd["TODOS"][:2] if dd else None)
            out[h] = (ver, go)
            say(f"      VEREDICTO ESTRICTO ({h}): {ver}   [sentido fijado en los 4 contratos: {'sí' if same else 'no'} | "
                f">= {MIN_N} resueltos por grupo y contrato: {'sí' if all(rows[c][0][1] >= MIN_N and rows[c][1][1] >= MIN_N for c in CONTRACTS) else 'no'} | "
                f"p del conjunto < {alpha}: {'sí' if rows['TODOS'][2] is not None and rows['TODOS'][2] < alpha else 'no'}]")
            (ka, na), (kb, nb), _ = rows[BLIND]
            say(f"      LECTURA CIEGA ({h}): {go}   [{BLIND}: >= {MIN_BLIND} resueltos por grupo: {'sí' if na >= MIN_BLIND and nb >= MIN_BLIND else 'no'} | "
                f"sentido fijado en {BLIND}: {'sí' if na and nb and ka * nb > kb * na else 'no'} | conjunto en ese sentido con p < {ALPHA_GO}: "
                f"{'sí' if rows['TODOS'][0][1] and rows['TODOS'][1][1] and rows['TODOS'][0][0] * rows['TODOS'][1][1] > rows['TODOS'][1][0] * rows['TODOS'][0][1] and rows['TODOS'][2] is not None and rows['TODOS'][2] < ALPHA_GO else 'no'}"
                + (f" | sin repetidos en ese sentido: {'sí' if dd['TODOS'][0][0] * dd['TODOS'][1][1] > dd['TODOS'][1][0] * dd['TODOS'][0][1] else 'no'}" if dd else "") + "]")
            if dd:
                say(f"      Sin repetidos (un barrido por día y por lado):")
                print_hyp(say, dd, ga, gb)
                for c in list(CONTRACTS) + ["TODOS"]:
                    summary.append(srow(bloque + "_SIN_REPETIDOS", h, c, ga, dd[c][0], gb, dd[c][1], dd[c][2], "control"))
        else:
            say(f"      (descriptivo) sentido fijado en los 4 contratos: {'sí' if same else 'no'}")
        for c in list(CONTRACTS) + ["TODOS"]:
            summary.append(srow(bloque, h, c, ga, rows[c][0], gb, rows[c][1], rows[c][2], (f"{ver} / {go}" if decide and c == "TODOS" else ("" if decide else "descriptivo"))))
    return out


def split_block(say, evs, bloque, key, ga, gb, summary):
    """Descriptivo: la base en dos grupos de un corte y su diferencia (Fisher)."""
    rows = hyp_rows(evs, key, ga, gb)
    print_hyp(say, rows, ga, gb)
    for c in list(CONTRACTS) + ["TODOS"]:
        summary.append(srow(bloque, key, c, ga, rows[c][0], gb, rows[c][1], rows[c][2], "descriptivo"))


def quantiles(xs):
    s = sorted(xs)
    if not s:
        return "-"
    q = lambda f: s[min(len(s) - 1, int(f * len(s)))]
    return f"p25 {q(0.25):g} · mediana {volumen_amt.median(s):g} · p75 {q(0.75):g} · máx {s[-1]:g}"


def coverage(say, days, pierces, events, info):
    ev_days = [d for d in days if d["motivo"] != "sin_referencia_del_mismo_contrato"]
    bad = collections.Counter(d["motivo"] for d in days if d["motivo"] != "evaluable")
    say(f"Sesiones RTH COMPLETO con segundos: {len(days)} | evaluables (ayer COMPLETO y del mismo contrato): {len(ev_days)}"
        + ("".join(f" | {k} {v}" for k, v in sorted(bad.items()))))
    say("   por contrato: " + ", ".join(f"{c} {sum(1 for d in ev_days if d['contrato'] == c)}" for c in CONTRACTS)
        + f" | noche completa: {sum(1 for d in ev_days if d.get('noche') == 'completa')}")
    say("Primera perforación por nivel (MAR / JUN / SEP / DEC) y motivos sin perforación:")
    for name in LEVELS:
        cnt = [sum(1 for e in pierces if e["nivel"] == name and e["contrato"] == c) for c in CONTRACTS]
        whys = collections.Counter(d["niveles"][name] for d in ev_days if name in d.get("niveles", {}) and d["niveles"][name] != "perfora")
        whys += collections.Counter("noche_no_completa" for d in ev_days if "niveles" in d and name not in d["niveles"])
        say(f"   {name:9} {' / '.join(f'{x:3d}' for x in cnt)} | total {sum(cnt):3d} | sin perforación: "
            + (", ".join(f"{k} {v}" for k, v in sorted(whys.items())) or "-"))
    for w, key, label in [(w, f"clase_{w}", f"plazo de {w} s{' (PRINCIPAL)' if w == WINDOW_S else ' (secundario)'}") for w in (WINDOW_S,) + OTHER_WINDOWS] \
            + [(WINDOW_S, "clase_firme", f"vuelta firme de {FIRM_MULT:g} U y plazo de {WINDOW_S} s (secundario, enmienda)")]:
        say(f"Clase de la perforación con {label}:")
        for c in list(CONTRACTS) + ["TODOS"]:
            sub = pierces if c == "TODOS" else [e for e in pierces if e["contrato"] == c]
            cc = collections.Counter(e[key] for e in sub)
            say(f"   {c:10} perforaciones {len(sub):3d} | " + " | ".join(f"{k} {cc.get(k, 0)}" for k in ("BARRIDO", "RUPTURA", "SIN_VUELTA", "AMBIGUO")))
    main = [e for e in events if e["clase_300"] == "BARRIDO"]
    say(f"Barridos principales (plazo de {WINDOW_S} s): {len(main)} | por nivel: "
        + ", ".join(f"{n} {sum(1 for e in main if e['nivel'] == n)}" for n in LEVELS)
        + f" | un barrido por día y lado: {len(dedupe(main))}")
    say(f"   segundos de la perforación a la vuelta: {quantiles([e['dur'] for e in main])}")
    say(f"   lo más lejos más allá del nivel, en U: {quantiles([round(e['extremo'] / e['u_ticks'], 2) for e in main])}")
    say(f"   U (ticks): {quantiles([e['u_ticks'] for e in main])} | R (ticks): {quantiles([e['r_ticks'] for e in main])}")
    st = collections.Counter(e["estado_ticks"] for e in events)
    say(f"Ticks del disco (barridos con vuelta dentro de {SCAN_S} s: {len(events)}): " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())))
    for e in events:
        if e["estado_ticks"] != "VERIFICADO":
            tk = e.get("tk") or {}
            say(f"      {e['fecha']} {e['nivel']} {e['t0_ny'][11:]}: {e['estado_ticks']} {tk.get('motivo', '')}"
                + (f" segundos distintos {len(tk.get('segundos_distintos', []))} de {tk.get('segundos_ventana', '?')}" if tk.get("segundos_distintos") else ""))
    if info:
        say(f"   archivos por hora leídos: {sum(i['archivos_leidos'] for i in info.values())} | con horas no ordenadas: "
            f"{sum(i['no_monotonos'] for i in info.values())} | ticks con el código de volumen en centenas: {sum(i['codigo_centenas'] for i in info.values())}")


def frequencies(say, events, firm=()):
    """Solo frecuencias de clases de flujo y cortes (sin desenlaces)."""
    sets = [(f"Plazo de {w} s", [e for e in events if e[f"clase_{w}"] == "BARRIDO" and e["estado_ticks"] == "VERIFICADO"]) for w in (WINDOW_S,) + OTHER_WINDOWS]
    if firm:
        sets.append((f"Vuelta firme ({FIRM_MULT:g} U, plazo de {WINDOW_S} s; segundos hasta la vuelta: {quantiles([e['dur'] for e in firm])})",
                     [e for e in firm if e["estado_ticks"] == "VERIFICADO"]))
    for label, sub in sets:
        say(f"{label}: {len(sub)} barridos con ticks verificados")
        for c in list(CONTRACTS) + ["TODOS"]:
            s2 = sub if c == "TODOS" else [e for e in sub if e["contrato"] == c]
            n200 = collections.Counter(min(e["tk"]["o200"][0], 3) for e in s2)
            parts = []
            for key in ("f1", "f1_100", "f2", "hora", "mecha", "origen"):
                cc = collections.Counter(e[key] for e in s2)
                parts.append(f"{key}: " + ", ".join(f"{k} {v}" for k, v in sorted(cc.items())))
            say(f"   {c:10} n {len(s2):3d} | órdenes >=200 en la ventana (0/1/2/3+): {n200[0]}/{n200[1]}/{n200[2]}/{n200[3]}")
            say("              " + " · ".join(parts))


def report(say, days, pierces, events, firm, info, summary):
    say("")
    say("1) COBERTURA")
    coverage(say, days, pierces, events, info)
    main = [e for e in events if e["clase_300"] == "BARRIDO"]
    flow = [e for e in main if e["estado_ticks"] == "VERIFICADO"]
    say("Desenlace de los barridos principales, por contrato:")
    for c in list(CONTRACTS) + ["TODOS"]:
        sub = main if c == "TODOS" else [e for e in main if e["contrato"] == c]
        say(f"   {c:10} {len(sub):3d} barridos | {outcome_counts(sub)}")
    say("")
    say(f"2) HIPÓTESIS (0) — BASE: el barrido gana más del 50 % (carrera pareja de +/- {RACE_U:g}U desde p1). Tasa = GANA / (GANA + PIERDE).")
    one = dedupe(main)
    ver0, go0 = base_block(say, main, "PRINCIPAL", summary, decide=True, dedup_kn=kn(one))
    say(f"   Sin repetidos (un barrido por día y por lado, {len(one)} eventos):")
    base_block(say, one, "SIN_REPETIDOS", summary)
    say("")
    say(f"3) HIPÓTESIS (a), (b) y (c) — FLUJO de la ventana [t0, t1) ({len(flow)} barridos con ticks verificados; F1 >= {BIG})")
    vf = hyp_block(say, flow, "PRINCIPAL", summary, decide=True)
    say("")
    say("4) SECUNDARIO (declarado antes de ver desenlaces; solo descriptivo, no cambia ningún veredicto)")
    for n, w in enumerate(OTHER_WINDOWS, 1):
        sub = [e for e in events if e[f"clase_{w}"] == "BARRIDO"]
        say(f"4.{n}) Plazo de la vuelta de {w} s: {len(sub)} barridos | {outcome_counts(sub)}")
        base_block(say, sub, f"SEC_PLAZO_{w}", summary)
        hyp_block(say, [e for e in sub if e["estado_ticks"] == "VERIFICADO"], f"SEC_PLAZO_{w}", summary)
    say("4.3) Cada nivel por separado (plazo de 300 s)")
    for name in LEVELS:
        sub = [e for e in main if e["nivel"] == name]
        say(f"   {name}: {len(sub)} barridos | {outcome_counts(sub)}")
        base_block(say, sub, f"SEC_NIVEL_{name}", summary)
        hyp_block(say, [e for e in sub if e["estado_ticks"] == "VERIFICADO"], f"SEC_NIVEL_{name}", summary)
    say("4.4) Niveles de ayer contra niveles de la noche (base)")
    split_block(say, main, "SEC_ORIGEN", "origen", "AYER", "NOCHE", summary)
    say(f"4.5) F1 con umbral >= {BIG_ALT}")
    hyp_block(say, flow, "SEC_F1_100", summary, hyps=HYPS[:1], f1_key="f1_100")
    say("4.6) Perforación en la primera hora (antes de las 10:30 ET) contra el resto (base)")
    split_block(say, main, "SEC_HORA", "hora", "PRIMERA_HORA", "RESTO", summary)
    say(f"4.7) Mecha corta (lo más lejos <= {SHORT_WICK:g} U) contra larga (base)")
    split_block(say, main, "SEC_MECHA", "mecha", "CORTA", "LARGA", summary)
    say(f"4.8) Vuelta firme (enmienda): el precio vuelve {FIRM_MULT:g} U adentro del nivel dentro de {WINDOW_S} s: {len(firm)} barridos | {outcome_counts(firm)} | "
        f"un barrido por día y lado: {len(dedupe(firm))}")
    base_block(say, firm, "SEC_FIRME", summary)
    say("   Sin repetidos:")
    base_block(say, dedupe(firm), "SEC_FIRME_SIN_REPETIDOS", summary)
    hyp_block(say, [e for e in firm if e["estado_ticks"] == "VERIFICADO"], "SEC_FIRME", summary)
    nsec =sum(1 for r in summary if r[3] == "TODOS" and r[18] == "descriptivo" and r[17] != "")
    say(f"   Comparaciones secundarias del conjunto con p: {nsec} (al 5 % se espera alrededor de {nsec * 0.05:.1f} con p < 0,05 por azar).")
    return ver0, go0, vf


# ---------------------------------------------------------------- comprobaciones con datos reales
def verification(say, events, db_root):
    ok = True
    say("COMPROBACIONES CON DATOS REALES")
    read = [e for e in events if (e.get("tk") or {}).get("estado") in ("VERIFICADO", "SEGUNDOS_DISTINTOS")]
    same = sum(1 for e in read if e["tk"]["estado"] == "VERIFICADO")
    nsec = sum(e["tk"]["segundos_ventana"] for e in read)
    nsame = sum(e["tk"]["segundos_iguales"] for e in read)
    say(f"1) Ventanas [t0, t1) leídas (barridos con vuelta dentro de {SCAN_S} s y barridos de vuelta firme): {len(events)} | sin ticks {len(events) - len(read)} | con ticks {len(read)}: segundos de la ventana "
        f"[t0, t1) iguales al _segundos.csv (apertura, máximo, mínimo, cierre, volumen y operaciones) en {same} eventos, distintos en {len(read) - same} | "
        f"segundos comparados {nsec:,}, iguales {nsame:,}, distintos {nsec - nsame:,}")
    ok = ok and len(read) == len(events) and len(read) == same
    p1_bad = sum(1 for e in read if e["tk"]["estado"] == "VERIFICADO" and e["tk"]["segundos"][max(e["tk"]["segundos"])][3] != e["p1"])
    say(f"   p1 desde los ticks (último tick antes de t1) = p1 desde los segundos: {same - p1_bad} de {same} verificados")
    ok = ok and p1_bad == 0
    marg = collections.Counter(e["tk"]["margen_s"] for e in read)
    say("   margen leído después de la ventana para no cortar órdenes (s): " + ", ".join(f"{k} s en {v}" for k, v in sorted(marg.items())))
    for c in CONTRACTS:
        ds = sorted({e["fecha"] for e in read if e["contrato"] == c})
        if not ds:
            continue
        d = ds[len(ds) // 2]
        folder = os.path.join(db_root, bigtrades.db_instrument(c))
        mine, missing, nrows = conf.full_rth_groups(folder, d)
        theirs = conf.grouper_rth(folder, d)
        eq = mine == theirs
        say(f"2) {d} ({c}, RTH, {nrows:,} ticks leídos): órdenes >= {BIG} con la ruta del estudio {len(mine)} ({sum(x[2] for x in mine):,} contratos) | "
            f"rafagas.py (Grouper) {len(theirs)} | iguales en hora de inicio, lado, contratos y ejecuciones: {'sí' if eq else 'NO'}")
        ok = ok and eq and not missing
        n = good = 0
        base = bigtrades.nt_of_ny(d, 9, 30)
        for e in read:
            if e["fecha"] != d:
                continue
            T0, T1 = base + e["t0"] * SEC, base + e["t1"] * SEC
            sel = [x for x in mine if T0 <= x[0] < T1]
            exp = (len(sel), sum(x[2] for x in sel if x[1] == "A"), sum(x[2] for x in sel if x[1] == "B"), sum(x[2] for x in sel if x[1] == "N"))
            n += 1
            good += exp == tuple(e["tk"]["o200"])
        say(f"   {d}: órdenes >= {BIG} de cada ventana (lectura con margen) contra las de la RTH entera: {good} de {n} ventanas iguales")
        ok = ok and good == n
    return ok


# ---------------------------------------------------------------- salida
EVENT_COLS = ["version", "variante", "nivel", "lado", "fecha", "contrato", "precio_nivel", "apertura_rth", "u_ticks", "r_ticks", "t0_ny", "que", "duracion_s",
              "extremo_ticks", "clase_300", "clase_120", "clase_600", "t1_ny", "p1", "gana_en", "pierde_en", "estado_ticks", "motivo_ticks",
              "ticks_ventana", "segundos_ventana", "segundos_iguales", "compras", "ventas", "sin_lado", "r", "ordenes_200", "ask_200", "bid_200",
              "sin_lado_200", "neto_200_sentido", "f1", "ordenes_100", "ask_100", "bid_100", "sin_lado_100", "neto_100_sentido", "f1_100", "f2",
              "hora", "mecha", "origen", "unico_dia_lado", "desenlace", "fin_ny", "segundos_hasta_desenlace", "margen_s", "archivos"]
SUMMARY_COLS = ["version", "bloque", "hipotesis", "contrato", "grupo_a", "resueltos_a", "gana_a", "tasa_a", "ic_a_bajo", "ic_a_alto",
                "grupo_b", "resueltos_b", "gana_b", "tasa_b", "ic_b_bajo", "ic_b_alto", "diferencia", "p", "veredicto"]


def px(t):
    return f"{t * TICK:.2f}" if t is not None else ""


def event_row(e, unique_ids):
    d = e["d"]
    base = [VERSION, e["variante"], e["nivel"], "MAXIMO" if e["lado"] > 0 else "MINIMO", e["fecha"], e["contrato"], px(e["precio_nivel"]), px(e["apertura"]),
            f"{e['u_ticks']:g}", e["r_ticks"], e["t0_ny"], e["que"], "" if e["dur"] is None else e["dur"], e["extremo"],
            e["clase_300"], e["clase_120"], e["clase_600"]]
    if e["que"] != "VUELTA":
        return base + [""] * (len(EVENT_COLS) - len(base))
    tk = e.get("tk") or {}
    o2, o1 = tk.get("o200", ("", "", "", "")), tk.get("o100", ("", "", "", ""))
    ver = e.get("estado_ticks") in ("VERIFICADO", "SEGUNDOS_DISTINTOS")
    return base + [e["t1_ny"], px(e["p1"]), f"{(e['p1'] + d * RACE_U * e['u_ticks']) * TICK:.2f}", f"{(e['p1'] - d * RACE_U * e['u_ticks']) * TICK:.2f}",
                   e.get("estado_ticks", ""), tk.get("motivo", ""), tk.get("ticks", ""), tk.get("segundos_ventana", ""), tk.get("segundos_iguales", ""),
                   tk.get("compras", ""), tk.get("ventas", ""), tk.get("sin_lado", ""), f"{e['r']:.4f}" if e.get("r") is not None else "",
                   o2[0], o2[1], o2[2], o2[3], d * (o2[1] - o2[2]) if ver else "", e.get("f1", ""), o1[0], o1[1], o1[2], o1[3],
                   d * (o1[1] - o1[2]) if ver else "", e.get("f1_100", ""), e.get("f2", ""), e["hora"], e["mecha"], e["origen"],
                   ("1" if id(e) in unique_ids else "0") if e[f"clase_{WINDOW_S}"] == "BARRIDO" else "", e.get("desenlace", ""), e.get("fin_ny", ""),
                   e.get("seg_hasta", ""), tk.get("margen_s", ""), "|".join(tk.get("archivos", []))]


def run(argv, freq_only):
    conf._low_priority()
    hist_path = argv[argv.index("--historia") + 1]
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    db_root = argv[argv.index("--db") + 1] if "--db" in argv else conf.DEFAULT_DB
    procs = int(argv[argv.index("--procesos") + 1]) if "--procesos" in argv else 4
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    def note(s=""):
        print(s, flush=True)

    t_start = datetime.now()
    note(f"barrido.py {VERSION} — {'FRECUENCIAS (sin desenlaces)' if freq_only else 'estudio'} — {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    days, pierces, events, firm, rth = build(hist_path, ev_dir, not freq_only, note)
    both = events + firm
    info = conf.attach_ticks(both, rth, db_root, procs, note)
    note("   comparando los segundos de cada ventana con el _segundos.csv...")
    conf.check_seconds(both, rth, ev_dir)
    for e in both:
        classify(e)
    os.makedirs(out_dir, exist_ok=True)
    if freq_only:
        say(f"BARRIDO {VERSION} — COBERTURA Y FRECUENCIAS (NO se calcularon desenlaces)   barrido.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        coverage(say, days, pierces, events, info)
        say("")
        frequencies(say, events, firm)
        with open(os.path.join(out_dir, "barrido_frecuencias.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"Archivo: {os.path.join(out_dir, 'barrido_frecuencias.txt')}")
        return 0
    say(f"BARRIDO {VERSION} — cuando el precio perfora un máximo o mínimo obvio y vuelve, ¿sigue volviendo? ¿Y la orden grande lo confirma?   "
        f"barrido.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Ficha fijada ANTES de calcular frecuencias y desenlaces: README, «Barrido — BARR-v1». Medición de tasas; no simula entradas.")
    summary = []
    ver0, go0, vf = report(say, days, pierces, events, firm, info, summary)
    say("")
    say(f"VEREDICTOS (ficha) — estricto / lectura ciega: (0) {ver0} / {go0}" + "".join(f" | ({h}) {vf[h][0]} / {vf[h][1]}" for h, *_ in HYPS))
    vlines = []

    def vsay(s=""):
        vlines.append(s)
        print(s, flush=True)

    vsay(f"BARRIDO {VERSION} — comprobaciones   barrido.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    vok = verification(vsay, both, db_root)
    vsay("Resultado: " + ("OK" if vok else "REVISAR"))
    unique_ids = {id(e) for e in dedupe([e for e in events if e[f"clase_{WINDOW_S}"] == "BARRIDO"])} | {id(e) for e in dedupe(firm)}
    with open(os.path.join(out_dir, "barrido_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(EVENT_COLS)
        order = {n: i for i, n in enumerate(LEVELS)}
        for e in sorted(pierces + firm, key=lambda e: (e["variante"] != "PRINCIPAL", e["fecha"], order[e["nivel"]])):
            w.writerow(event_row(e, unique_ids))
    with open(os.path.join(out_dir, "barrido_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SUMMARY_COLS)
        w.writerows(summary)
    with open(os.path.join(out_dir, "barrido_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "barrido_verificacion.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(vlines) + "\n")
    print("Archivos: barrido_resultados.txt, barrido_eventos.csv, barrido_resumen.csv, barrido_verificacion.txt en " + out_dir)
    return 0 if vok else 1


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    def sb(s, o, h, l, c):
        b = segundos.SBar()
        hh, rem = divmod(segundos.RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", o, h, l, c
        return b

    L, U = 1000, 8                      # nivel 1000; U = 8 -> R = 2 (vuelta en 998), tope = 16 (1016)
    # --- perforación de un máximo (side +1)
    day = [sb(0, 990, 995, 988, 994), sb(50, 994, 1000, 994, 999), sb(70, 999, 1001, 999, 1001)]
    i, why = find_pierce(day, L, +1)
    check(i == 2 and why == "perfora", "máximo: tocar 1000 no perfora; el primer segundo con 1001 sí")
    check(find_pierce([sb(0, 1000, 1005, 999, 1004)], L, +1) == (None, "abre_en_el_nivel"), "abre justo en el nivel: sin evento")
    check(find_pierce([sb(0, 1003, 1005, 999, 1004)], L, +1) == (None, "abre_pasado"), "máximo: abre arriba del nivel: sin evento")
    check(find_pierce([sb(0, 997, 999, 990, 995)], L, -1) == (None, "abre_pasado"), "mínimo: abre abajo del nivel: sin evento")
    check(find_pierce([sb(0, 990, 995, 988, 994), sb(LAST_S - 1, 994, 1001, 994, 1001)], L, +1)[0] == 1, "perforar a las 15:29:59 cuenta")
    check(find_pierce([sb(0, 990, 995, 988, 994), sb(LAST_S, 994, 1001, 994, 1001)], L, +1) == (None, "sin_perforacion"), "perforar a las 15:30:00 no cuenta")
    check(find_pierce([sb(0, 990, 999, 988, 994), sb(10, 994, 1000, 990, 992)], L, +1) == (None, "sin_perforacion"), "nunca pasa del nivel: sin perforación")
    check(find_pierce([sb(0, 990, 995, 988, 994), sb(9, 994, 1002, 994, 1001)], L, +1, pierce=3) == (None, "sin_perforacion"),
          "CONTROL NEGATIVO: exigir 3 ticks para perforar deja afuera una perforación de 2")
    check(find_pierce([], L, +1) == (None, "sin_datos"), "día sin segundos: sin datos")
    # --- vuelta, tope y plazo
    P = sb(70, 999, 1003, 999, 1002)    # perfora y cierra afuera
    r = after_pierce([P, sb(100, 1002, 1002, 998, 999)], 0, L, +1, U)
    check(r["que"] == "VUELTA" and r["dur"] == 30 and r["extremo"] == 3, "vuelve a 998 (R = 2) a los 30 s -> VUELTA; lo más lejos = 3 ticks")
    r = after_pierce([P, sb(100, 1002, 1002, 999, 999)], 0, L, +1, U)
    check(r["que"] == "NADA", "llega a 999 (1 tick adentro, R = 2): todavía no es vuelta")
    r = after_pierce([sb(70, 999, 1001, 998, 998)], 0, L, +1, U)
    check(r["que"] == "VUELTA" and r["dur"] == 0, "perfora y CIERRA en 998 en el mismo segundo -> VUELTA con duración 0")
    same = [sb(70, 998, 1001, 998, 1001), sb(400, 1001, 1002, 1001, 1002)]
    check(after_pierce(same, 0, L, +1, U)["que"] == "NADA", "en el segundo de la perforación el mínimo (998) no cuenta: pudo ser antes de perforar")
    check(after_pierce(same, 0, L, +1, U, close_only_first=False)["que"] == "VUELTA",
          "CONTROL NEGATIVO: usar el mínimo del segundo de la perforación daría una vuelta que no se puede ordenar")
    r = after_pierce([P, sb(90, 1002, 1016, 1002, 1010)], 0, L, +1, U)
    check(r["que"] == "TOPE" and r["dur"] == 20 and r["extremo"] == 16, "llega a 1016 (2U) antes de volver -> TOPE")
    check(after_pierce([P, sb(90, 1002, 1015, 1002, 1010)], 0, L, +1, U)["que"] == "NADA", "1015 no llega al tope de 1016")
    check(after_pierce([P, sb(90, 1002, 1016, 998, 1000)], 0, L, +1, U)["que"] == "AMBIGUO", "tope y vuelta en un mismo segundo posterior -> AMBIGUO")
    check(after_pierce([sb(70, 999, 1016, 998, 998)], 0, L, +1, U)["que"] == "TOPE", "segundo de la perforación: llegó al tope y cerró adentro -> TOPE (fue antes)")
    check(after_pierce([P, sb(90, 1002, 1017, 1002, 1010)], 0, L, +1, 8.5)["que"] == "TOPE" and after_pierce([P, sb(90, 1002, 1016, 1002, 1010)], 0, L, +1, 8.5)["que"] == "NADA",
          "U con medio tick: 2U = 17; 1016 no llega y 1017 sí")
    check(fase_b.scaled(8.5, RET_MULT) == 2 and fase_b.scaled(2, RET_MULT) == 1 and fase_b.scaled(1, RET_MULT) == 1 and fase_b.scaled(10, RET_MULT) == 3,
          "R = piso(0,25 U + 0,5), mínimo 1: U 8,5 -> 2; 2 -> 1; 1 -> 1; 10 -> 3")
    for dur, k120, k300, k600 in ((119, "BARRIDO", "BARRIDO", "BARRIDO"), (120, "SIN_VUELTA", "BARRIDO", "BARRIDO"), (299, "SIN_VUELTA", "BARRIDO", "BARRIDO"),
                                  (300, "SIN_VUELTA", "SIN_VUELTA", "BARRIDO"), (599, "SIN_VUELTA", "SIN_VUELTA", "BARRIDO")):
        r = after_pierce([P, sb(70 + dur, 1002, 1002, 997, 998)], 0, L, +1, U)
        check(r["que"] == "VUELTA" and (klass(r["que"], r["dur"], 120), klass(r["que"], r["dur"], 300), klass(r["que"], r["dur"], 600)) == (k120, k300, k600),
              f"plazo: vuelta a los {dur} s -> {k120} / {k300} / {k600} con 120 / 300 / 600 s")
    r = after_pierce([P, sb(70 + 600, 1002, 1002, 997, 998)], 0, L, +1, U)
    check(r["que"] == "NADA" and klass(r["que"], r["dur"], 600) == "SIN_VUELTA", "una vuelta a los 600 s ya no se mira -> SIN_VUELTA")
    check(klass("TOPE", 10) == "RUPTURA" and klass("TOPE", 300) == "SIN_VUELTA" and klass("AMBIGUO", 10) == "AMBIGUO" and klass("NADA", None) == "SIN_VUELTA",
          "clases: tope dentro del plazo = RUPTURA; fuera = SIN_VUELTA; ambiguo; nada")
    # --- mínimo (side -1): espejo
    dn = [sb(0, 1010, 1012, 1005, 1008), sb(40, 1008, 1008, 999, 1000), sb(55, 1000, 1002, 999, 1002)]
    ev, why = pierce_event(dn, L, -1, U)
    check(why == "perfora" and ev["t0"] == 40 and ev["que"] == "VUELTA" and ev["tc"] == 55 and ev["t1"] == 56 and ev["p1"] == 1002 and ev["d"] == +1
          and ev["ventana"] == 16 and ev["extremo"] == 1 and ev["r_ticks"] == 2,
          "mínimo: perfora en 999, vuelve a 1002 a los 15 s -> t1 = vuelta + 1 s, p1 = cierre de ese segundo, sentido de la vuelta hacia arriba")
    check(after_pierce([sb(40, 1008, 1008, 984, 990)], 0, L, -1, U)["que"] == "TOPE", "mínimo: 984 = 2U más allá -> TOPE")
    # --- evento completo y carrera desde p1 (máximo: vuelta hacia abajo, d = -1; U = 8 -> 2U = 16)
    hi = [sb(0, 990, 995, 988, 994), sb(70, 999, 1003, 999, 1002), sb(100, 1002, 1002, 997, 997), sb(101, 997, 1005, 984, 990), sb(200, 990, 990, 981, 982)]
    ev, _ = pierce_event(hi, L, +1, U)
    check(ev["t0"] == 70 and ev["tc"] == 100 and ev["t1"] == 101 and ev["p1"] == 997 and ev["d"] == -1 and ev["ventana"] == 31 and ev["dur"] == 30,
          "máximo: perfora a los 70 s, vuelve a los 100 s -> ventana [70, 101), p1 = 997, sentido de la vuelta hacia abajo")
    st = [b.s for b in hi]
    res, at = conf.race(hi, ev["t1"], ev["p1"], ev["d"], U, starts=st)
    check(OUTCOME[res] == "GANA" and at.s == 200, "carrera desde p1 = 997: 984 no llega a 981 ni 1005 a 1013; después 981 -> GANA")
    res2, _ = conf.race(hi, ev["t1"], L, ev["d"], U, starts=st)
    check(OUTCOME[res2] == "GANA" and conf.race(hi, ev["t1"], L, ev["d"], U, starts=st)[1].s == 101,
          "CONTROL NEGATIVO: medir desde el nivel (1000) en vez de p1 resuelve en otro segundo (984 ya alcanza)")
    lose = hi[:3] + [sb(150, 997, 1013, 990, 1010)]
    check(OUTCOME[conf.race(lose, 101, 997, -1, U)[0]] == "PIERDE", "vuelve a pasar: llega a p1 + 2U = 1013 -> PIERDE")
    check(OUTCOME[conf.race(hi[:3] + [sb(150, 997, 1013, 981, 1000)], 101, 997, -1, U)[0]] == "AMBIGUO", "los dos en el mismo segundo -> AMBIGUO")
    check(OUTCOME[conf.race(hi[:3] + [sb(101 + RACE_S, 997, 997, 900, 900)], 101, 997, -1, U)[0]] == "SIN_RESOLVER", "pasados 60 minutos de t1 no cuenta -> SIN_RESOLVER")
    check(pierce_event([sb(0, 990, 995, 988, 994), sb(70, 999, 1003, 999, 1002), sb(90, 1002, 1016, 1002, 1012)], L, +1, U)[0]["que"] == "TOPE"
          and "p1" not in pierce_event([sb(0, 990, 995, 988, 994), sb(70, 999, 1003, 999, 1002), sb(90, 1002, 1016, 1002, 1012)], L, +1, U)[0],
          "una RUPTURA no tiene t1 ni p1: no da evento")
    # --- flujo en el sentido de la vuelta (máximo: d = -1)
    base = ncd_ticks.from_dt(datetime(2026, 11, 24, 11, 30))
    T0, T1 = base + 70 * SEC, base + 101 * SEC
    A = lambda t, p, v: (t, p, v, p - 1, p)       # al ask: compra
    B = lambda t, p, v: (t, p, v, p, p + 1)       # al bid: venta
    g = rafagas.tick_groups([B(T0 + SEC, 1001, 250)], PAUSE_MS * MS)
    o = conf.orders_in(g, T0, T1, BIG)
    check(o == (1, 0, 250, 0) and conf.classify_f1(*o[:3], -1) == "A_FAVOR" and conf.classify_f1(*o[:3], +1) == "EN_CONTRA",
          "F1: 250 vendidos en el barrido de un máximo = A_FAVOR de la vuelta (en un mínimo serían EN_CONTRA)")
    g = rafagas.tick_groups([A(T0 + SEC, 1002, 300)], PAUSE_MS * MS)
    check(conf.classify_f1(*conf.orders_in(g, T0, T1, BIG)[:3], -1) == "EN_CONTRA", "F1: 300 comprados arriba del máximo = EN_CONTRA de la vuelta")
    g = rafagas.tick_groups([B(T0 - 1, 1001, 250), B(T1, 999, 250)], PAUSE_MS * MS)
    check(conf.classify_f1(*conf.orders_in(g, T0, T1, BIG)[:3], -1) == "SIN_ORDEN", "F1: órdenes que empiezan antes de t0 o en t1 no cuentan -> SIN_ORDEN")
    fl = conf.flow_of([A(T0, 1001, 45), B(T0 + SEC, 1000, 55)])
    check(conf.classify_f2(fl["compras"], fl["ventas"], -1) == "A_FAVOR" and conf.classify_f2(fl["compras"], fl["ventas"], +1) == "EN_CONTRA"
          and conf.classify_f2(46, 54, -1) == "PAREJO", "F2: 55 vendidos contra 45 comprados en un máximo: r = +0,10 -> A_FAVOR; 0,08 -> PAREJO")
    e = dict(d=-1, tk=dict(estado="VERIFICADO", o200=(1, 0, 250, 0), o100=(2, 120, 250, 0), compras=45, ventas=55))
    classify(e)
    check((e["f1"], e["f1_100"], e["f2"]) == ("A_FAVOR", "A_FAVOR", "A_FAVOR") and abs(e["r"] - 0.10) < 1e-12, "clasificación del evento con ticks verificados")
    e = dict(d=-1, tk=dict(estado="SEGUNDOS_DISTINTOS"))
    classify(e)
    check(e["f1"] == "" and e["f2"] == "" and e["estado_ticks"] == "SEGUNDOS_DISTINTOS", "sin ticks verificados no hay clases de flujo")
    # --- cortes del secundario
    e = dict(t0=3599, extremo=4, u_ticks=8, nivel="MAX_AYER")
    tags(e)
    e2 = dict(t0=3600, extremo=5, u_ticks=8, nivel="MIN_NOCHE")
    tags(e2)
    check((e["hora"], e["mecha"], e["origen"]) == ("PRIMERA_HORA", "CORTA", "AYER") and (e2["hora"], e2["mecha"], e2["origen"]) == ("RESTO", "LARGA", "NOCHE"),
          "cortes: 10:29:59 primera hora y 10:30:00 resto; mecha de 0,5 U corta y de más larga; ayer / noche")
    # --- un barrido por día y por lado
    evs = [dict(fecha="d1", lado=+1, t0=50, nivel="MAX_NOCHE"), dict(fecha="d1", lado=+1, t0=50, nivel="MAX_AYER"), dict(fecha="d1", lado=-1, t0=900, nivel="MIN_AYER"),
           dict(fecha="d1", lado=-1, t0=300, nivel="MIN_NOCHE"), dict(fecha="d2", lado=+1, t0=10, nivel="MAX_NOCHE")]
    dd = dedupe(evs)
    check(sorted((x["fecha"], x["nivel"]) for x in dd) == [("d1", "MAX_AYER"), ("d1", "MIN_NOCHE"), ("d2", "MAX_NOCHE")],
          "sin repetidos: por día y lado queda el de t0 más temprano; con el mismo t0, el de ayer")
    # --- estadística y veredictos
    check(binom_p(5, 10) == 1.0 and abs(binom_p(0, 10) - 2 / 1024) < 1e-15 and abs(binom_p(8, 10) - 112 / 1024) < 1e-15 and binom_p(0, 0) is None
          and abs(binom_p(2, 10) - binom_p(8, 10)) < 1e-15, "binomial exacto bilateral contra 50 %: 5/10 -> 1; 0/10 -> 0,00195; 8/10 -> 0,109; simétrico")
    check(abs(binom_p(60, 100) - 0.056887933) < 1e-8, "binomial: 60/100 -> p = 0,0569")
    four = lambda k, n=40: {c: (k, n) for c in CONTRACTS}
    check(verdict_base(four(26), 0.01) == "CONFIRMA" and verdict_base(four(26), 0.02) == "NO VALIDADO", "base estricta: > 50 % en los 4, n >= 30 y p < 0,0167 -> CONFIRMA; p 0,02 -> NO VALIDADO")
    pc = four(26)
    pc["MNQ_SEP26"] = (20, 40)
    check(verdict_base(pc, 0.001) == "NO VALIDADO", "base estricta: 50 % justo en un contrato -> NO VALIDADO")
    pc["MNQ_SEP26"] = (25, 29)
    check(verdict_base(pc, 0.001) == "MUESTRA INSUFICIENTE", "base estricta: 29 resueltos en un contrato -> MUESTRA INSUFICIENTE")
    check(go_base((18, 30), (120, 200), 0.004, (80, 140)) == "SIGUE", "lectura ciega de la base: ciego > 50 % con 30, conjunto > 50 % con p < 0,05 y sin repetidos > 50 % -> SIGUE")
    check(go_base((18, 29), (120, 200), 0.004, (80, 140)) == "MUESTRA INSUFICIENTE", "lectura ciega de la base: 29 resueltos en el ciego -> MUESTRA INSUFICIENTE")
    check(go_base((15, 30), (120, 200), 0.004, (80, 140)) == "NO SIGUE" and go_base((18, 30), (120, 200), 0.05, (80, 140)) == "NO SIGUE"
          and go_base((18, 30), (120, 200), 0.004, (70, 140)) == "NO SIGUE" and go_base((18, 30), (80, 200), 0.004, (80, 140)) == "NO SIGUE",
          "lectura ciega de la base: ciego en 50 %, p = 0,05, sin repetidos en 50 % o conjunto abajo de 50 % -> NO SIGUE")
    check(go_flow((8, 10), (5, 10), (30, 40), (40, 80), 0.01) == "SIGUE" and go_flow((8, 9), (5, 10), (30, 40), (40, 80), 0.01) == "MUESTRA INSUFICIENTE"
          and go_flow((5, 10), (5, 10), (30, 40), (40, 80), 0.01) == "NO SIGUE" and go_flow((8, 10), (5, 10), (30, 40), (40, 80), 0.06) == "NO SIGUE"
          and go_flow((8, 10), (5, 10), (20, 40), (40, 80), 0.01) == "NO SIGUE",
          "lectura ciega del flujo: sentido en el ciego con 10 por grupo y p < 0,05 en el conjunto -> SIGUE; 9 -> INSUFICIENTE; empate, p alto o conjunto sin sentido -> NO SIGUE")
    big = {c: ((28, 40), (18, 40)) for c in CONTRACTS}
    check(conf.verdict(big, 0.01, contracts=CONTRACTS, min_n=MIN_N, alpha=ALPHA) == "CONFIRMA"
          and conf.verdict({c: big[c] for c in CONTRACTS[:3]}, 0.01, contracts=CONTRACTS, min_n=MIN_N, alpha=ALPHA) == "MUESTRA INSUFICIENTE",
          "flujo estricto con cuatro contratos: falta uno -> MUESTRA INSUFICIENTE")
    # --- enmiendas: vuelta firme (R = 1 U = 8 -> 992) y lectura ciega de (c) con el control sin repetidos
    check(after_pierce([P, sb(100, 1002, 1002, 993, 995)], 0, L, +1, U, ret_mult=FIRM_MULT)["que"] == "NADA"
          and after_pierce([P, sb(100, 1002, 1002, 992, 995)], 0, L, +1, U, ret_mult=FIRM_MULT)["que"] == "VUELTA", "vuelta firme: 993 no alcanza; 992 (1 U adentro) sí")
    evp, _ = pierce_event(hi, L, +1, U)
    evf, _ = pierce_event(hi, L, +1, U, ret_mult=FIRM_MULT)
    check(evp["tc"] == 100 and evf["tc"] == 101 and evf["p1"] == 990 and evf["r_ticks"] == 8 and evf["t0"] == evp["t0"] and evf["ventana"] == 32,
          "vuelta firme: la misma perforación; la vuelta de 1 U llega un segundo después (984) -> otro t1, otro p1 y otra ventana")
    check(go_flow((8, 10), (5, 10), (30, 40), (40, 80), 0.01, dedup=((20, 30), (30, 60))) == "SIGUE"
          and go_flow((8, 10), (5, 10), (30, 40), (40, 80), 0.01, dedup=((15, 30), (30, 60))) == "NO SIGUE",
          "lectura ciega de (c): si sin repetidos el sentido no se mantiene (empate) -> NO SIGUE")
    evs = [dict(contrato=BLIND, f1="EN_CONTRA", desenlace="GANA"), dict(contrato=BLIND, f1="EN_CONTRA", desenlace="PIERDE"),
           dict(contrato=BLIND, f1="SIN_ORDEN", desenlace="PIERDE"), dict(contrato="MNQ_JUN26", f1="A_FAVOR", desenlace="GANA")]
    rows = hyp_rows(evs, HYPS[2][2], HYPS[2][3], HYPS[2][4])
    check(HYPS[2][0] == "c" and HYPS[2][3:] == ("EN_CONTRA", "SIN_ORDEN") and rows[BLIND][:2] == ((1, 2), (0, 1)) and rows["TODOS"][:2] == ((1, 2), (0, 1))
          and rows["MNQ_JUN26"][:2] == ((0, 0), (0, 0)), "(c) compara F1 EN_CONTRA contra SIN_ORDEN; A_FAVOR no entra en ninguno de los dos grupos")
    check(in_sample("2026-11-25", "MNQ_DEC26") and not in_sample("2026-11-26", "MNQ_DEC26") and not in_sample("2025-10-01", "MNQ_DEC25")
          and in_sample("2025-12-16", "MNQ_MAR26") and not in_sample("2026-12-21", "MNQ_MAR27"),
          "muestra congelada: los cuatro contratos hasta el 25/11/2026; días posteriores u otros contratos no entran")
    evs = [dict(contrato=BLIND, desenlace="GANA"), dict(contrato=BLIND, desenlace="PIERDE"), dict(contrato=BLIND, desenlace="AMBIGUO"),
           dict(contrato="MNQ_DEC26", desenlace="GANA"), dict(contrato="MNQ_DEC26", desenlace="SIN_RESOLVER")]
    rows = base_rows(evs)
    check(rows[BLIND][:2] == (1, 2) and rows["MNQ_DEC26"][:2] == (1, 1) and rows["TODOS"][:2] == (2, 3) and rows["MNQ_JUN26"][:2] == (0, 0),
          "tasa = GANA / (GANA + PIERDE): AMBIGUO y SIN_RESOLVER no entran")
    print(f"AUTOPRUEBA barrido ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--self-test" in argv or "--autoprueba" in argv:
        return 1 if self_test() else 0
    if "--historia" not in argv:
        print(__doc__)
        return 2
    return run(argv, "--frecuencias" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
