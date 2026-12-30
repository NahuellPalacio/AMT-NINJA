"""MECHA EN MINUTOS (MECHA-M-v1) — la pista de BARR-v1 medida con barras de 1 minuto en años que ningún estudio vio.

La idea: mecha LARGA del barrido -> en contra de la perforación; mecha CORTA -> a favor. BARR-v1 la encontró con barras de 1 segundo
(1 de 31 comparaciones secundarias) y MECHA-v1 la sigue hacia adelante con días nuevos. Ticks viejos no hay (el servidor guarda
alrededor de un año), pero minutos sí: estos años no los vio ningún estudio. NO simula entradas con plantillas, NO envía órdenes,
NO toca el bot. Ficha fijada antes de calcular ningún desenlace en estos años (README, «Mecha en minutos — MECHA-M-v1»).

Regla con minutos (la de BARR-v1 llevada a barras de 1 minuto; dentro de un minuto no se conoce el orden, así que la vuelta se
mira con el CIERRE de cada barra):
  Niveles: máximo y mínimo de la RTH anterior (minutos del mismo contrato) y de la noche (ON-v1 con minutos).
  Lado: la RTH tiene que abrir adentro (estrictamente abajo del máximo o arriba del mínimo).
  Perforación: la primera barra RTH que empieza antes de las 15:30 ET y opera 1 tick más allá del nivel (t0 = su inicio).
  Después, en las barras que empiezan antes de t0 + 5 minutos, lo primero: TOPE si la barra llega a 2U más allá del nivel (aunque
    cierre adentro: el extremo vino antes que el cierre); VUELTA si CIERRA al menos R = 0,25 U adentro. Si no, SIN_VUELTA.
  t1 = fin de la barra de la vuelta; p1 = su cierre. Mecha = lo más lejos más allá del nivel hasta esa barra: LARGA si > 0,5 U.
  Desenlace: la carrera de BARR-v1 (+/- 2U desde p1, barras que empiezan desde t1, 60 minutos, hasta las 15:55 ET; las dos en la
    misma barra = AMBIGUO). Un evento por día y por lado (el de t0 más temprano; con el mismo t0, el nivel de ayer).
Días: contrato principal = el de mayor volumen en la RTH ese día; el día y su día hábil anterior del mismo contrato, cada uno con
  la RTH completa (>= 385 minutos) y con el máximo y el mínimo de la sesión iguales a la barra diaria de NinjaTrader.
Días de prueba: fecha operativa hasta el 08/12/2025 (BARR-v1 empieza el 15/12/2025 y MECHA-v1 contó del 10 al 12/12/2025).

Uso (python -I -X utf8):
  mecha_minutos.py --autoprueba                       escenarios SINTÉTICOS
  mecha_minutos.py --concordancia --historia evidencia/historia_niveles.csv --muestra evidencia/barrido_eventos.csv [--db <db>] [--salida <dir>]
      SIN desenlaces: en los días de BARR-v1, ¿la regla con minutos encuentra los mismos barridos y la misma mecha que la de segundos?
      Y cuántos eventos hay en los días de prueba, por año y mitad (sin desenlace). -> mecha_minutos_concordancia.txt
  mecha_minutos.py --historia evidencia/historia_niveles.csv [--db <db>] [--salida <dir>]
      El estudio en los días de prueba -> mecha_minutos_resultados.txt y mecha_minutos_eventos.csv
"""
import collections
import csv
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import barrido as barr  # noqa: E402
import confirmacion as conf  # noqa: E402
import fase_b  # noqa: E402
import mecha  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import noche  # noqa: E402

VERSION = "MECHA-M-v1"
TEST_LAST = "2025-12-08"               # último día de prueba
FIRST_SEEN_MECHA = "2025-12-10"        # primer día que contó MECHA-v1 (MNQ 12-25; el 09/12 solo fue referencia)
FIRST_SEEN_BARR = "2025-12-16"         # primer día evaluable de BARR-v1 (y de los demás estudios con ticks)
WINDOW_S = 300                         # la vuelta: barras que empiezan antes de t0 + 5 minutos
RET_MULT, CAP_U, WICK = barr.RET_MULT, barr.CAP_U, barr.SHORT_WICK
LAST_S = barr.LAST_S                   # 15:30 ET
LEVELS, SIDE = barr.LEVELS, barr.SIDE
ALPHA = 0.05
MIN_YEAR = 30                          # un año cuenta para la regla de consistencia con >= 30 eventos resueltos


# ---------------------------------------------------------------- reglas (funciones puras, probadas en --autoprueba)
def minute_event(rth, level, side, u):
    """Barrido con minutos de un nivel: (dict o None, motivo). rth = barras MBar de la RTH en orden."""
    if not rth:
        return None, "sin_datos"
    o = rth[0].o
    if side * (o - level) >= 0:
        return None, ("abre_en_el_nivel" if o == level else "abre_pasado")
    lim = level + side * barr.PIERCE_TK
    i0 = next((i for i, b in enumerate(rth) if b.s < LAST_S and ((b.h >= lim) if side > 0 else (b.l <= lim))), None)
    if i0 is None:
        return None, "sin_perforacion"
    t0, r, ext = rth[i0].s, fase_b.scaled(u, RET_MULT), 0
    ev = dict(t0=t0, t0_ny=rth[i0].ny, lado=side, d=-side, r_ticks=r, u_ticks=u, precio_nivel=level, apertura=o)
    for b in rth[i0:]:
        if b.s >= t0 + WINDOW_S:
            break
        far = side * ((b.h if side > 0 else b.l) - level)
        ext = max(ext, far)
        if far >= CAP_U * u:
            ev.update(que="TOPE", extremo=ext, dur=b.s - t0)
            return ev, "perfora"
        if side * (level - b.c) >= r:
            ev.update(que="VUELTA", extremo=ext, dur=b.s - t0, tc=b.s, t1=b.s + 60, p1=b.c,
                      mecha="LARGA" if ext > WICK * u else "CORTA")
            return ev, "perfora"
    ev.update(que="SIN_VUELTA", extremo=ext, dur=None)
    return ev, "perfora"


def outcome(rth, ev):
    res, at = conf.race(rth, ev["t1"], ev["p1"], ev["d"], ev["u_ticks"])
    return barr.OUTCOME[res], at


def evaluable(contracts, dailies, front, td):
    """(contrato, sesión del día, sesión del día anterior) o (None, motivo)."""
    c = front.get(td)
    if c is None:
        return None, "sin_minutos"
    s = contracts[c][td]
    st = nm.day_status(s, dailies[c])
    if st != "OK":
        return None, st
    p = fase_b.prev_weekday(td)
    if front.get(p) != c or p not in contracts[c]:
        return None, "dia_anterior_de_otro_contrato_o_sin_minutos"
    sp = contracts[c][p]
    st = nm.day_status(sp, dailies[c])
    if st != "OK":
        return None, "dia_anterior: " + st
    return (c, s, sp), "evaluable"


def day_events(s, sp, with_outcome):
    """Barridos con minutos de un día (todos los niveles), y cuántos niveles perforaron."""
    u = fase_b.unit_ticks(sp.rth)
    levels = [("MAX_AYER", max(b.h for b in sp.rth)), ("MIN_AYER", min(b.l for b in sp.rth))]
    lv = noche.night_levels(s.night, s.td.isoformat())
    if lv and lv[2]:
        levels += [("MAX_NOCHE", lv[0]), ("MIN_NOCHE", lv[1])]
    out, why = [], {}
    for name, level in levels:
        ev, w = minute_event(s.rth, level, SIDE[name], u)
        why[name] = ev["que"] if ev else w
        if ev is None or ev["que"] != "VUELTA":
            continue
        ev.update(fecha=s.td.isoformat(), contrato=s.contract, nivel=name, clase_300="BARRIDO")
        if with_outcome:
            ev["desenlace"], at = outcome(s.rth, ev)
            ev["fin_ny"] = at.ny if at else ""
        out.append(ev)
    return out, why, lv


def decide(pooled, years, alpha=ALPHA, min_year=MIN_YEAR):
    """pooled = (aciertos, resueltos); years = {año: (aciertos, resueltos)}. SE SOSTIENE / NO SE SOSTIENE / SIN DATOS."""
    k, n = pooled
    if n == 0:
        return "SIN DATOS"
    p = barr.binom_p(k, n)
    big = {y: kn for y, kn in years.items() if kn[1] >= min_year}
    if 2 * k > n and p is not None and p < alpha and big and all(2 * a > b for a, b in big.values()):
        return "SE SOSTIENE"
    return "NO SE SOSTIENE"


def match(sec_events, min_events):
    """Concordancia por (fecha, lado). sec_events / min_events: {(fecha, lado): (nivel, minuto de t0 'HH:MM', mecha)}."""
    both = set(sec_events) & set(min_events)
    same_level = sum(1 for k in both if sec_events[k][0] == min_events[k][0])
    same_minute = sum(1 for k in both if sec_events[k][1] == min_events[k][1])
    same_wick = sum(1 for k in both if sec_events[k][2] == min_events[k][2])
    return dict(segundos=len(sec_events), minutos=len(min_events), ambos=len(both), mismo_nivel=same_level,
                mismo_minuto=same_minute, misma_mecha=same_wick, solo_segundos=len(set(sec_events) - both),
                solo_minutos=len(set(min_events) - both))


# ---------------------------------------------------------------- corridas
def all_days(contracts, front, last=None, first=None):
    tds = sorted(td for td in front if td.weekday() < 5)
    return [td for td in tds if (last is None or td.isoformat() <= last) and (first is None or td.isoformat() >= first)]


def run_concordance(argv, say):
    hist_path = argv[argv.index("--historia") + 1]
    sample = argv[argv.index("--muestra") + 1]
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    contracts, dailies, errors, front = nm.load_all(db)
    say(f"Archivos de minutos ilegibles (sus días no se usan): {len(errors)}")
    for e in errors:
        say("   " + e)
    # 1) días de BARR-v1: eventos únicos de segundos (sin leer desenlaces) contra la regla con minutos
    sec = {}
    with open(sample, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["variante"] == "PRINCIPAL" and r["clase_300"] == "BARRIDO" and r["unico_dia_lado"] == "1":
                sec[(r["fecha"], +1 if r["lado"] == "MAXIMO" else -1)] = (r["nivel"], r["t0_ny"][11:16], r["mecha"])
    sample_days = sorted({k[0] for k in sec})
    with open(sample, newline="", encoding="utf-8") as f:
        sample_days = sorted({r["fecha"] for r in csv.DictReader(f)} | set(sample_days))
    hist = {}
    with open(hist_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["perfil"] == "RTH":
                hist[r["trade_date"]] = r
    barr_days = sorted(d for d, r in hist.items() if r["estado"] == "COMPLETO" and r.get("segundos") and barr.in_sample(d, r.get("contrato", "")))
    mins, why_days = {}, collections.Counter()
    usable = []
    for d in barr_days:
        td = date.fromisoformat(d)
        got, why = evaluable(contracts, dailies, front, td)
        if got is None:
            why_days[why] += 1
            continue
        c, s, sp = got
        if c != hist[d].get("contrato"):
            why_days["otro_contrato_principal_por_volumen"] += 1
            continue
        usable.append(d)
        evs, _, _ = day_events(s, sp, with_outcome=False)
        for e in mecha.sequence(evs):
            mins[(d, e["lado"])] = (e["nivel"], e["t0_ny"][11:16], e["mecha"])
    sec_u = {k: v for k, v in sec.items() if k[0] in set(usable)}
    say("")
    say(f"1) CONCORDANCIA en los días de BARR-v1 (sin desenlaces): días de BARR-v1 con segundos {len(barr_days)} | evaluables también con minutos "
        f"{len(usable)} | no evaluables con minutos: " + (", ".join(f"{k} {v}" for k, v in sorted(why_days.items())) or "-"))
    m = match(sec_u, mins)
    say(f"   Barridos únicos (uno por día y lado) — con segundos {m['segundos']} | con minutos {m['minutos']} | en los dos {m['ambos']} "
        f"| solo con segundos {m['solo_segundos']} | solo con minutos {m['solo_minutos']}")
    if m["ambos"]:
        say(f"   De los {m['ambos']} que están en los dos: mismo nivel {m['mismo_nivel']} ({100 * m['mismo_nivel'] / m['ambos']:.0f} %) | perforación en el "
            f"mismo minuto {m['mismo_minuto']} ({100 * m['mismo_minuto'] / m['ambos']:.0f} %) | misma mecha, o sea la misma apuesta, {m['misma_mecha']} "
            f"({100 * m['misma_mecha'] / m['ambos']:.0f} %)")
    if m["segundos"]:
        say(f"   Barridos de segundos reproducidos con la misma apuesta: {m['misma_mecha']} de {m['segundos']} = {100 * m['misma_mecha'] / m['segundos']:.0f} %")
    tab = collections.Counter((sec_u[k][2], mins[k][2]) for k in set(sec_u) & set(mins))
    say("   Mecha con segundos (filas) contra con minutos: " + " | ".join(f"{a}->{b} {v}" for (a, b), v in sorted(tab.items())))
    # 2) días de prueba: cantidades, sin desenlaces
    say("")
    test, why_t, n_ev = [], collections.Counter(), collections.Counter()
    for td in all_days(contracts, front, last=TEST_LAST):
        got, why = evaluable(contracts, dailies, front, td)
        if got is None:
            why_t[why] += 1
            continue
        c, s, sp = got
        test.append(td)
        evs, _, _ = day_events(s, sp, with_outcome=False)
        for e in mecha.sequence(evs):
            n_ev[(td.year, e["mecha"])] += 1
    say(f"2) DÍAS DE PRUEBA (hasta el {TEST_LAST}; sin desenlaces): días hábiles con minutos {len(all_days(contracts, front, last=TEST_LAST))} | evaluables "
        f"{len(test)}" + (f" ({test[0]} a {test[-1]})" if test else "") + " | no evaluables: " + ", ".join(f"{k} {v}" for k, v in sorted(why_t.items())))
    for y in sorted({k[0] for k in n_ev}):
        say(f"   {y}: días {sum(1 for t in test if t.year == y)} | barridos únicos {n_ev[(y, 'LARGA')] + n_ev[(y, 'CORTA')]} "
            f"(mecha larga {n_ev[(y, 'LARGA')]}, corta {n_ev[(y, 'CORTA')]})")
    say(f"   Total: barridos únicos {sum(n_ev.values())} (mecha larga {sum(v for k, v in n_ev.items() if k[1] == 'LARGA')}, "
        f"corta {sum(v for k, v in n_ev.items() if k[1] == 'CORTA')})")
    return 0


def run_study(argv, say):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    contracts, dailies, errors, front = nm.load_all(db)
    seq_all, why_t, days = [], collections.Counter(), []
    for td in all_days(contracts, front, last=TEST_LAST):
        got, why = evaluable(contracts, dailies, front, td)
        if got is None:
            why_t[why] += 1
            continue
        c, s, sp = got
        days.append(td)
        evs, _, _ = day_events(s, sp, with_outcome=True)
        seq_all += mecha.sequence(evs)
    seq_all.sort(key=lambda e: (e["fecha"], e["t0"], -e["lado"]))
    res = [e for e in seq_all if e["acierto"] is not None]
    k, n = sum(1 for e in res if e["acierto"]), len(res)
    years = {}
    for y in sorted({e["fecha"][:4] for e in res}):
        sub = [e for e in res if e["fecha"][:4] == y]
        years[y] = (sum(1 for e in sub if e["acierto"]), len(sub))
    verdict = decide((k, n), years)
    say(f"Archivos de minutos ilegibles (sus días no se usan): {len(errors)}")
    say(f"Días de prueba evaluables: {len(days)}" + (f" ({days[0]} a {days[-1]})" if days else "") + " | no evaluables: "
        + ", ".join(f"{a} {b}" for a, b in sorted(why_t.items())))
    out = collections.Counter(e.get("desenlace") for e in seq_all if e["acierto"] is None)
    say(f"Barridos únicos (uno por día y lado): {len(seq_all)} | resueltos {n}" + "".join(f" | {a} {b} (no cuenta)" for a, b in sorted(out.items())))
    say("")
    say("1) DECISIÓN (ficha): aciertos de la regla (mecha larga -> en contra de la perforación; corta -> a favor)")
    p = barr.binom_p(k, n)
    say(f"   Conjunto: {conf.rate_txt(k, n).strip()} | binomial contra 50 %: p = {p:.4f}" if p is not None else "   Conjunto: sin eventos")
    for y, (a, b) in years.items():
        say(f"   {y}: {conf.rate_txt(a, b).strip()}" + ("" if b >= MIN_YEAR else f"   (menos de {MIN_YEAR}: no cuenta para la consistencia)"))
    say(f"   VEREDICTO: {verdict}   [conjunto > 50 % con p < {ALPHA}: {'sí' if n and 2 * k > n and p < ALPHA else 'no'} | cada año con >= {MIN_YEAR} "
        f"resueltos > 50 %: {'sí' if all(2 * a > b for a, b in years.values() if b >= MIN_YEAR) else 'no'}]")
    say("")
    say("2) DESCRIPTIVO (no cambia el veredicto)")
    for half, txt in (("LARGA", "mecha larga, en contra de la perforación"), ("CORTA", "mecha corta, a favor de la perforación")):
        sub = [e for e in res if e["mecha"] == half]
        a = sum(1 for e in sub if e["acierto"])
        say(f"   {txt}: {conf.rate_txt(a, len(sub)).strip()}" + (f" | p = {barr.binom_p(a, len(sub)):.4f}" if sub else ""))
    for c in sorted({e["contrato"] for e in res}, key=lambda c: min(e["fecha"] for e in res if e["contrato"] == c)):
        sub = [e for e in res if e["contrato"] == c]
        say(f"   {c}: {conf.rate_txt(sum(1 for e in sub if e['acierto']), len(sub)).strip()}")
    for name in LEVELS:
        sub = [e for e in res if e["nivel"] == name]
        say(f"   {name}: {conf.rate_txt(sum(1 for e in sub if e['acierto']), len(sub)).strip()}")
    # como recorrido secuencial de MECHA-v1 (solo para comparar; no decide)
    r2 = mecha.sprt([e["acierto"] for e in res])
    say(f"   Pasado por la prueba secuencial de MECHA-v1 (solo comparativo): {r2['estado']} en el evento {r2['n']} ({pts(r2['puntos'])} puntos)")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "mecha_minutos_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "fecha", "contrato", "nivel", "lado", "t0_ny", "precio_nivel", "u_ticks", "r_ticks", "extremo_ticks", "mecha",
                    "apuesta", "t1_s", "p1", "desenlace_barrido", "fin_ny", "acierto"])
        for e in seq_all:
            w.writerow([VERSION, e["fecha"], e["contrato"], e["nivel"], "MAXIMO" if e["lado"] > 0 else "MINIMO", e["t0_ny"], f"{e['precio_nivel'] * 0.25:.2f}",
                        f"{e['u_ticks']:g}", e["r_ticks"], e["extremo"], e["mecha"],
                        "EN_CONTRA_DE_LA_PERFORACION" if e["mecha"] == "LARGA" else "A_FAVOR_DE_LA_PERFORACION", e["t1"], f"{e['p1'] * 0.25:.2f}",
                        e.get("desenlace", ""), e.get("fin_ny", ""), "" if e["acierto"] is None else ("1" if e["acierto"] else "0")])
    return verdict


def pts(x):
    return f"{x:+.4f}".replace(".", ",")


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

    L, U = 1000, 8                     # R = 2 (vuelta en 998), tope 1016, mecha larga > 4 ticks
    day = [mb(0, 990, 995, 988, 994), mb(1, 994, 999, 993, 998), mb(2, 998, 1003, 997, 1001), mb(3, 1001, 1002, 996, 997)]
    ev, why = minute_event(day, L, +1, U)
    check(why == "perfora" and ev["que"] == "VUELTA" and ev["t0"] == 120 and ev["tc"] == 180 and ev["t1"] == 240 and ev["p1"] == 997
          and ev["extremo"] == 3 and ev["mecha"] == "CORTA" and ev["d"] == -1,
          "máximo: perfora en el minuto 2 (1003), la barra 3 cierra en 997 (R = 2 adentro) -> VUELTA, t1 = fin de esa barra, mecha 3 ticks = corta")
    ev, _ = minute_event([mb(0, 990, 995, 988, 994), mb(1, 994, 1006, 996, 998)], L, +1, U)
    check(ev["que"] == "VUELTA" and ev["tc"] == 60 and ev["mecha"] == "LARGA" and ev["extremo"] == 6,
          "perfora y cierra adentro en la misma barra -> VUELTA en esa barra; 6 ticks más allá = mecha larga (> 0,5 U)")
    ev, _ = minute_event([mb(0, 990, 995, 988, 994), mb(1, 994, 1004, 996, 999)], L, +1, U)
    check(ev["que"] == "SIN_VUELTA", "cierra 1 tick adentro (R = 2): no es vuelta")
    ev, _ = minute_event([mb(0, 990, 995, 988, 994), mb(1, 994, 1004, 990, 1003), mb(2, 1003, 1003, 990, 1001)], L, +1, U)
    check(ev["que"] == "SIN_VUELTA", "el mínimo de la barra vuelve adentro pero el cierre no: no cuenta (en un minuto no se conoce el orden)")
    check(minute_event([mb(0, 990, 995, 988, 994), mb(1, 994, 1016, 990, 992)], L, +1, U)[0]["que"] == "TOPE",
          "llega a 2U (1016) y cierra adentro en la misma barra -> TOPE (el extremo vino antes del cierre)")
    check(minute_event([mb(0, 990, 995, 988, 994), mb(1, 994, 1015, 990, 992)], L, +1, U)[0]["que"] == "VUELTA", "1015 no llega al tope -> VUELTA")
    w = [mb(0, 990, 995, 988, 994), mb(1, 994, 1002, 999, 1001)] + [mb(k, 1001, 1002, 999, 1001) for k in range(2, 6)] + [mb(6, 1001, 1001, 990, 991)]
    check(minute_event(w, L, +1, U)[0]["que"] == "SIN_VUELTA", "la vuelta en la barra que empieza a t0 + 5 minutos ya no cuenta")
    w2 = w[:5] + [mb(5, 1001, 1001, 990, 991)]
    check(minute_event(w2, L, +1, U)[0]["que"] == "VUELTA", "la vuelta en la barra que empieza a t0 + 4 minutos cuenta")
    check(minute_event([mb(0, 1000, 1005, 999, 1001)], L, +1, U) == (None, "abre_en_el_nivel")
          and minute_event([mb(0, 1003, 1005, 999, 1001)], L, +1, U) == (None, "abre_pasado"), "abre en el nivel o pasado: sin evento")
    check(minute_event([mb(0, 990, 995, 988, 994), mb(360, 994, 1003, 990, 991)], L, +1, U) == (None, "sin_perforacion"), "perforar en la barra de las 15:30 no cuenta")
    check(minute_event([mb(0, 990, 1000, 988, 994)], L, +1, U) == (None, "sin_perforacion"), "tocar el nivel no es perforar")
    dn = [mb(0, 1010, 1012, 1005, 1008), mb(1, 1008, 1009, 999, 1003)]
    ev, _ = minute_event(dn, L, -1, U)
    check(ev["que"] == "VUELTA" and ev["d"] == +1 and ev["p1"] == 1003 and ev["mecha"] == "CORTA", "mínimo: espejo (perfora 999, cierra 1003 = 3 adentro)")
    # carrera desde p1 con barras de minuto (máximo: vuelta hacia abajo, 2U = 16)
    race = day + [mb(4, 997, 1000, 985, 986), mb(5, 986, 990, 981, 982)]
    ev, _ = minute_event(race, L, +1, U)
    out, at = outcome(race, ev)
    check(out == "GANA" and at.s == 300, "carrera: desde p1 = 997, 981 en la barra 5 -> GANA (la barra de la vuelta no entra)")
    lose = day + [mb(4, 997, 1013, 990, 1012)]
    check(outcome(lose, minute_event(lose, L, +1, U)[0])[0] == "PIERDE", "vuelve a subir a p1 + 2U = 1013 -> PIERDE")
    amb = day + [mb(4, 997, 1013, 981, 1000)]
    check(outcome(amb, minute_event(amb, L, +1, U)[0])[0] == "AMBIGUO", "las dos en la misma barra -> AMBIGUO")
    # acierto según la mecha (reusa mecha.hit) y un evento por día y lado
    check(mecha.hit("CORTA", "PIERDE") is True and mecha.hit("LARGA", "GANA") is True, "apuesta: corta a favor, larga en contra")
    # decisión
    check(decide((300, 500), {"2023": (100, 170), "2024": (100, 165), "2025": (100, 165)}) == "SE SOSTIENE", "60 % con p chico y los tres años arriba -> SE SOSTIENE")
    check(decide((300, 500), {"2023": (80, 170), "2024": (110, 165), "2025": (110, 165)}) == "NO SE SOSTIENE", "un año con >= 30 abajo de 50 % -> NO SE SOSTIENE")
    check(decide((300, 500), {"2019": (1, 3), "2023": (100, 165), "2024": (100, 165), "2025": (99, 167)}) == "SE SOSTIENE", "un año con menos de 30 no cuenta")
    check(decide((260, 500), {"2024": (130, 250), "2025": (130, 250)}) == "NO SE SOSTIENE", "52 % con 500: p > 0,05 -> NO SE SOSTIENE")
    check(decide((0, 0), {}) == "SIN DATOS" and decide((50, 100), {"2024": (50, 100)}) == "NO SE SOSTIENE", "sin datos; 50 % justo")
    check(decide((300, 500), {"2024": (100, 165), "2025": (200, 335)}, alpha=0.0) == "NO SE SOSTIENE", "CONTROL NEGATIVO: con alfa 0 nunca se sostiene")
    # concordancia
    s = {("d1", 1): ("MAX_AYER", "09:31", "CORTA"), ("d1", -1): ("MIN_NOCHE", "10:00", "LARGA"), ("d2", 1): ("MAX_NOCHE", "09:45", "CORTA")}
    mm = {("d1", 1): ("MAX_AYER", "09:31", "LARGA"), ("d2", 1): ("MAX_NOCHE", "09:46", "CORTA"), ("d3", -1): ("MIN_AYER", "11:00", "CORTA")}
    m = match(s, mm)
    check((m["ambos"], m["mismo_nivel"], m["mismo_minuto"], m["misma_mecha"], m["solo_segundos"], m["solo_minutos"]) == (2, 2, 1, 1, 1, 1),
          "concordancia: en los dos 2, mismo nivel 2, mismo minuto 1, misma mecha 1, solo segundos 1, solo minutos 1")
    # días evaluables
    def sess(c, td, n=390, h=4100, l=3900, vol=1000):
        x = nm.Session(c, td)
        x.rth = [mb(k, 4000, 4000, 4000, 4000) for k in range(n)]
        x.high, x.low, x.rth_volume = h, l, vol
        return x
    d1, d0 = date(2024, 3, 7), date(2024, 3, 6)
    contracts = {"MNQ_JUN24": {d1: sess("MNQ_JUN24", d1), d0: sess("MNQ_JUN24", d0)}, "MNQ_MAR24": {d1: sess("MNQ_MAR24", d1, vol=10)}}
    dailies = {"MNQ_JUN24": {d1: (0, 4100, 3900, 0, 0), d0: (0, 4100, 3900, 0, 0)}, "MNQ_MAR24": {}}
    front = {d1: "MNQ_JUN24", d0: "MNQ_JUN24"}
    got, why = evaluable(contracts, dailies, front, d1)
    check(why == "evaluable" and got[0] == "MNQ_JUN24", "día y día anterior del mismo contrato, completos e iguales a la diaria -> evaluable")
    front2 = dict(front)
    front2[d0] = "MNQ_MAR24"
    check(evaluable(contracts, dailies, front2, d1)[1] == "dia_anterior_de_otro_contrato_o_sin_minutos", "día anterior de otro contrato -> no evaluable")
    dailies2 = {"MNQ_JUN24": {d1: (0, 4100, 3900, 0, 0), d0: (0, 4101, 3900, 0, 0)}}
    check(evaluable(contracts, dailies2, front, d1)[1] == "dia_anterior: maximo_o_minimo_distinto_de_la_barra_diaria", "día anterior distinto de su diaria -> no evaluable")
    check(TEST_LAST < FIRST_SEEN_MECHA and TEST_LAST < FIRST_SEEN_BARR, "los días de prueba terminan antes del primer día de MECHA-v1 y de BARR-v1")
    print(f"AUTOPRUEBA mecha_minutos ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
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
    if "--concordancia" in argv:
        say(f"MECHA EN MINUTOS {VERSION} — CONCORDANCIA Y CANTIDADES (NO se calcularon desenlaces)   mecha_minutos.py {t:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        rc = run_concordance(argv, say)
        name = "mecha_minutos_concordancia.txt"
    else:
        say(f"MECHA EN MINUTOS {VERSION} — años que ningún estudio vio   mecha_minutos.py {t:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        say("Ficha fijada antes de calcular desenlaces en estos días: README, «Mecha en minutos — MECHA-M-v1». No simula entradas ni toca el bot.")
        if "--salida" not in argv:
            argv = argv + ["--salida", out_dir]
        verdict = run_study(argv, say)
        say("")
        say(f"VEREDICTO (ficha): {verdict}")
        rc = 0
        name = "mecha_minutos_resultados.txt"
    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
