"""ESTUDIOS AMT (EST-v1) — qué pasa después de romper niveles clave. Medición descriptiva: NO valida una ventaja ni envía órdenes.

Reglas fijadas el 28/11 ANTES de mirar resultados. Se miden en MNQ 12-26 (contrato con el que ya se trabajó) y se confirman
en MNQ 09-26 (contrato que no se usó para pensarlas). Cambiarlas después de ver resultados es sobreajuste.

Datos: historia consolidada (tools/historia.py), solo sesiones RTH COMPLETAS con barras de 1 segundo verificadas. Todo en
hora de Nueva York. La ruptura y la carrera posterior se miden con barras de 1 segundo, así que casi no hay casos ambiguos.

E1 — Ruptura del rango inicial (IB = máximo y mínimo RTH de 09:30 a 10:30).
  Evento: el PRIMER segundo desde las 10:30 (y antes de las 15:55) que supera el IB por 1 tick (arriba o abajo). Uno por día.
  Carrera desde la ruptura: SIGUE si llega a la extensión de 1,5 x IB (borde roto + 0,5 x rango del IB) antes de volver a la
  mitad del IB; FALLA si vuelve antes a la mitad; NINGUNO si a las 15:55 no pasó ninguna. Las dos distancias son iguales
  (medio IB), así que sin ventaja se espera ~50 %.
  Contexto (exploratorio): apertura respecto del valor de ayer (a favor / en contra / desde adentro) y tamaño del IB contra
  la mediana de las 10 sesiones anteriores (angosto / ancho; hacen falta 5).
E2 — Ruptura del máximo o del mínimo RTH del día anterior (mismo contrato).
  Evento: el PRIMER segundo RTH antes de las 15:30 que supera el máximo de ayer por 1 tick (o el mínimo). Cada lado por
  separado. Si la RTH abre ya afuera de ese nivel, ese lado no cuenta ese día.
  Carrera desde la ruptura, 60 minutos (y hasta las 15:55): SIGUE si avanza 2U más allá del nivel antes de volver 2U hacia
  adentro; FALLA al revés; NINGUNO si no pasa ninguna. U = rango mediano de 1 minuto de la RTH de ayer (como H1-v2). Sin
  ventaja se espera ~50 %.
  Contexto (exploratorio): apertura respecto del valor de ayer, y si la ruptura fue durante el IB (antes de las 10:30) o después.
Segundo de la ruptura: si en ese mismo segundo se toca también la vuelta (mitad del IB o -2U), el orden no se conoce: AMBIGUO.

Uso:
  python -I -X utf8 tools/estudios.py --historia evidencia/historia_niveles.csv [--dir evidencia] [--salida evidencia]
  python -I -X utf8 tools/estudios.py --autoprueba
"""
import csv
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "EST-v1"
TICK = fase_b.TICK
IB_END_S = 3600                 # 10:30 ET, en segundos desde las 09:30
E2_LAST_S = 6 * 3600            # 15:30 ET
EXIT_S = fase_b.EXIT_END * 60   # 15:55 ET
E1_EXT = 0.5                    # extensión: borde roto + 0,5 x rango del IB (1,5 x IB en total)
E2_RACE_U = 2.0                 # carrera de E2: +/- 2U desde el nivel
E2_MAX_S = 3600                 # 60 minutos
IB_MED_N, IB_MED_MIN = 10, 5
MIN_N = fase_b.MIN_N


def resolve(secs, i, d, target, fail, end_s):
    """Carrera desde la ruptura en secs[i] (dirección d): SIGUE (target primero), FALLA (fail primero), NINGUNO o AMBIGUO.
    En el segundo de la ruptura solo se acepta el objetivo (está más allá del nivel roto, así que vino después de romper);
    si ese segundo también tocó la vuelta, el orden no se conoce."""
    b = secs[i]
    tgt = b.h >= target if d > 0 else b.l <= target
    back = b.l <= fail if d > 0 else b.h >= fail
    if tgt and back:
        return "AMBIGUO", b
    if tgt:
        return "SIGUE", b
    if back:
        return "AMBIGUO", b
    for x in secs[i + 1:]:
        if x.s >= end_s:
            break
        tgt = x.h >= target if d > 0 else x.l <= target
        back = x.l <= fail if d > 0 else x.h >= fail
        if tgt and back:
            return "AMBIGUO", x
        if tgt:
            return "SIGUE", x
        if back:
            return "FALLA", x
    return "NINGUNO", None


def open_context(open_tk, vah, val):
    if vah is None or val is None:
        return "SIN_REF"
    return "ARRIBA" if open_tk > vah else ("ABAJO" if open_tk < val else "DENTRO")


def e1_day(secs, ibh, ibl, octx, ib_size):
    """Evento E1 del día (dict) o None con motivo."""
    first = None
    for i, b in enumerate(secs):
        if b.s < IB_END_S:
            continue
        if b.s >= EXIT_S:
            break
        up, dn = b.h >= ibh + 1, b.l <= ibl - 1
        if up and dn:
            return None, "ambos_lados_en_el_mismo_segundo"
        if up or dn:
            first = (i, +1 if up else -1)
            break
    if first is None:
        return None, "sin_ruptura"
    i, d = first
    half = (ibh - ibl) * E1_EXT
    mid = (ibh + ibl) / 2
    target = ibh + half if d > 0 else ibl - half
    res, at = resolve(secs, i, d, target, mid, EXIT_S)
    other = any((x.l <= ibl - 1 if d > 0 else x.h >= ibh + 1) for x in secs[i + 1:] if x.s < EXIT_S)
    dir_ctx = "desde_adentro" if octx == "DENTRO" else ("SIN_REF" if octx == "SIN_REF" else
                                                        ("a_favor" if (octx == "ARRIBA") == (d > 0) else "en_contra"))
    return dict(estudio="E1", lado="ARRIBA" if d > 0 else "ABAJO", direction=d, evento_ny=secs[i].ny, nivel=ibh if d > 0 else ibl,
                objetivo=target, vuelta=mid, resultado=res, fin_ny=at.ny if at else "", contexto_apertura=octx, contexto_dir=dir_ctx,
                tam_ib=ib_size, rompe_otro_lado=int(other), rango_ib=ibh - ibl), "evento"


def e2_side(secs, level, d, u):
    """Evento E2 de un lado (d=+1 máximo de ayer, -1 mínimo de ayer) o None con motivo."""
    if not secs:
        return None, "sin_datos"
    o = secs[0].o
    if (o >= level + 1) if d > 0 else (o <= level - 1):
        return None, "abre_afuera"
    for i, b in enumerate(secs):
        if b.s >= E2_LAST_S:
            break
        if (b.h >= level + 1) if d > 0 else (b.l <= level - 1):
            target = level + d * E2_RACE_U * u
            fail = level - d * E2_RACE_U * u
            res, at = resolve(secs, i, d, target, fail, min(b.s + E2_MAX_S, EXIT_S))
            return dict(estudio="E2", lado="ARRIBA" if d > 0 else "ABAJO", direction=d, evento_ny=b.ny, nivel=level, objetivo=target,
                        vuelta=fail, resultado=res, fin_ny=at.ny if at else "", cuando="en_IB" if b.s < IB_END_S else "despues_IB"), "evento"
    return None, "sin_ruptura"


def tally(evs):
    k = sum(1 for e in evs if e["resultado"] == "SIGUE")
    f = sum(1 for e in evs if e["resultado"] == "FALLA")
    return k, f, sum(1 for e in evs if e["resultado"] == "NINGUNO"), sum(1 for e in evs if e["resultado"] == "AMBIGUO")


def line(label, evs):
    k, f, nn, amb = tally(evs)
    n = k + f
    if n == 0:
        return f"   {label:28} sin casos resueltos (ninguno {nn}, ambiguos {amb})", None
    lo, hi = volumen_amt.wilson(k, n)
    flag = "" if n < MIN_N else (" <- distinto de 50 %" if lo > 0.5 or hi < 0.5 else " (compatible con 50 %)")
    return (f"   {label:28} SIGUE {k:3d} / {n:3d} = {k / n:4.0%} (IC 95 % {lo:.0%}-{hi:.0%}) | FALLA {f} | ninguno {nn} | ambiguos {amb}"
            + (" | MUESTRA CHICA" if n < MIN_N else flag)), (k, n, lo, hi)


def evaluate(hist_path, ev_dir):
    """Devuelve (días con motivo, eventos E1, eventos E2)."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    complete = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO")
    with_sec = [d for d in complete if rth[d].get("segundos")]
    secs = segundos.load_for(hist_path, ev_dir, set(with_sec))
    files = {}
    for d in complete:
        files.setdefault(rth[d]["minutos"], set()).add(d)
    bars = {}
    for fname, ds in files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    ib_ranges = {d: fase_b.tk(rth[d]["ibh"]) - fase_b.tk(rth[d]["ibl"]) for d in complete if rth[d]["ibh"] and rth[d]["ibl"]}
    days, e1, e2 = [], [], []
    for d in with_sec:
        s = secs.get(d)
        r = rth[d]
        if not s or not r["ibh"] or not r["ibl"]:
            days.append(dict(fecha=d, motivo="sin_segundos_o_ib")); continue
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        rp = rth.get(p)
        ref_ok = rp is not None and rp["estado"] == "COMPLETO" and not fase_b.other_contract(r, rp)
        vah, val = (fase_b.tk(rp["vah"]), fase_b.tk(rp["val"])) if ref_ok else (None, None)
        octx = open_context(s[0].o, vah, val)
        prev_ranges = [ib_ranges[x] for x in complete if x < d and x in ib_ranges][-IB_MED_N:]
        if len(prev_ranges) >= IB_MED_MIN:
            ib_size = "ANGOSTO" if ib_ranges.get(d, 0) <= volumen_amt.median(prev_ranges) else "ANCHO"
        else:
            ib_size = "NO_EVALUABLE"
        contract = r.get("contrato", "")
        ev, why = e1_day(s, fase_b.tk(r["ibh"]), fase_b.tk(r["ibl"]), octx, ib_size)
        day = dict(fecha=d, contrato=contract, e1=why)
        if ev:
            ev.update(fecha=d, contrato=contract)
            e1.append(ev)
        if ref_ok and p in bars:
            u = fase_b.unit_ticks(bars[p])
            for dd, lvl in ((+1, fase_b.tk(rp["maximo"])), (-1, fase_b.tk(rp["minimo"]))):
                ev2, why2 = e2_side(s, lvl, dd, u)
                day["e2_" + ("max" if dd > 0 else "min")] = why2
                if ev2:
                    ev2.update(fecha=d, contrato=contract, contexto_apertura=octx, u_ticks=u)
                    e2.append(ev2)
        else:
            day["e2_max"] = day["e2_min"] = "sin_referencia_del_mismo_contrato"
        days.append(day)
    return days, e1, e2


def validation_state(per_contract):
    """VALIDADO_SIGUE / VALIDADO_FALLA solo si hay 2 contratos o más y en TODOS hay MIN_N+ casos resueltos con el IC 95 % del
    mismo lado del 50 %. Si no, NO_VALIDADO. per_contract: lista de (sigue, resueltos, ic_bajo, ic_alto) o None."""
    if len(per_contract) < 2 or any(p is None or p[1] < MIN_N for p in per_contract):
        return "NO_VALIDADO"
    if all(p[2] > 0.5 for p in per_contract):
        return "VALIDADO_SIGUE"
    if all(p[3] < 0.5 for p in per_contract):
        return "VALIDADO_FALLA"
    return "NO_VALIDADO"


def report(say, days, e1, e2, summary):
    contracts = sorted({e["contrato"] for e in e1 + e2})
    say(f"Días evaluados: {len(days)} (sesiones RTH COMPLETAS con segundos) | contratos: {', '.join(contracts) or '-'}")

    def block(name, evs, splits):
        txt, st = line("TODOS", evs)
        say(txt)
        summary.append([VERSION, name, "TODOS", "TODOS"] + (list(st) if st else [0, 0, "", ""]))
        per = []
        for c in contracts:
            txt, stc = line(f"contrato {c}", [e for e in evs if e["contrato"] == c])
            say(txt)
            summary.append([VERSION, name, "contrato", c] + (list(stc) if stc else [0, 0, "", ""]))
            per.append(stc)
        state = validation_state(per)
        say(f"   ESTADO: {state} (regla: 2 contratos o más, cada uno con {MIN_N}+ casos resueltos e IC 95 % del mismo lado del 50 %)")
        summary.append([VERSION, name, "estado", state] + (list(st) if st else [0, 0, "", ""]))
        say("   Por contexto (EXPLORATORIO: muchas divisiones con pocos casos; sirve para pensar, no para concluir):")
        for key, label in splits:
            for v in sorted({e[key] for e in evs}):
                txt, st = line(f"{label}={v}", [e for e in evs if e[key] == v])
                say(txt)
                summary.append([VERSION, name, key, v] + (list(st) if st else [0, 0, "", ""]))

    say("")
    say("E1 — Ruptura del rango inicial (IB 09:30-10:30): ¿llega a 1,5 x IB antes de volver a la mitad? (sin ventaja ~50 %)")
    n_e1 = len([d for d in days if "e1" in d])
    say(f"   Días con ruptura: {len(e1)} de {n_e1} ({len(e1) / n_e1:.0%}) | rompen después el otro lado (día neutral): "
        f"{sum(e['rompe_otro_lado'] for e in e1)} | motivos sin evento: "
        + ", ".join(f"{k}={v}" for k, v in sorted(_count(d.get("e1") for d in days if d.get("e1") != "evento").items())) if n_e1 else "   Sin días.")
    block("E1", e1, [("lado", "lado"), ("contexto_dir", "apertura"), ("tam_ib", "IB")])
    say("")
    say("E2 — Ruptura del máximo / mínimo RTH de ayer: ¿sigue 2U antes de volver 2U adentro, en 60 min? (sin ventaja ~50 %)")
    say("   Lados sin evento: " + ", ".join(f"{k}={v}" for k, v in sorted(_count(
        [d.get("e2_max") for d in days if d.get("e2_max") != "evento"] + [d.get("e2_min") for d in days if d.get("e2_min") != "evento"]).items())))
    block("E2", e2, [("lado", "lado"), ("contexto_apertura", "apertura"), ("cuando", "momento")])


def _count(xs):
    out = {}
    for x in xs:
        if x is not None:
            out[x] = out.get(x, 0) + 1
    return out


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

    ib = [sb(0, 1050, 1060, 1040, 1050), sb(600, 1050, 1100, 1050, 1090), sb(1200, 1090, 1090, 1000, 1010), sb(3599, 1010, 1050, 1010, 1050)]
    # IB 1000-1100: mitad 1050, extensión arriba 1150, abajo 950
    up_win = ib + [sb(3700, 1050, 1099, 1050, 1099), sb(3800, 1099, 1101, 1095, 1100), sb(4000, 1100, 1150, 1100, 1140), sb(4100, 1140, 1140, 1040, 1045)]
    ev, why = e1_day(up_win, 1100, 1000, "ARRIBA", "ANGOSTO")
    check(ev is not None and ev["lado"] == "ARRIBA" and ev["resultado"] == "SIGUE" and ev["evento_ny"].endswith("10:33:20") and ev["contexto_dir"] == "a_favor",
          "E1: rompe arriba 10:33:20, llega a 1150 antes de 1050 -> SIGUE (a favor de la apertura)")
    up_fail = ib + [sb(3800, 1099, 1101, 1095, 1100), sb(4000, 1100, 1149, 1060, 1070), sb(4100, 1070, 1070, 1050, 1055), sb(4200, 1055, 1160, 1055, 1160)]
    ev, _ = e1_day(up_fail, 1100, 1000, "ABAJO", "ANCHO")
    check(ev["resultado"] == "FALLA" and ev["contexto_dir"] == "en_contra", "E1: 1149 no alcanza 1150; vuelve a 1050 -> FALLA (en contra)")
    dn = ib + [sb(3700, 1010, 1010, 999, 1000), sb(3900, 1000, 1000, 950, 960), sb(4000, 960, 1101, 960, 1101)]
    ev, _ = e1_day(dn, 1100, 1000, "DENTRO", "ANCHO")
    check(ev["lado"] == "ABAJO" and ev["resultado"] == "SIGUE" and ev["rompe_otro_lado"] == 1 and ev["contexto_dir"] == "desde_adentro",
          "E1: rompe abajo, llega a 950 -> SIGUE; después rompe arriba (día neutral)")
    ev, why = e1_day(ib + [sb(3700, 1050, 1080, 1020, 1060)], 1100, 1000, "DENTRO", "ANCHO")
    check(ev is None and why == "sin_ruptura", "E1: no sale del IB -> sin ruptura")
    ev, _ = e1_day(ib + [sb(3700, 1099, 1101, 1040, 1045)], 1100, 1000, "DENTRO", "ANCHO")
    check(ev["resultado"] == "AMBIGUO", "E1: el segundo de la ruptura también toca la mitad -> AMBIGUO")
    ev, _ = e1_day(ib + [sb(3700, 1099, 1101, 1090, 1100)], 1100, 1000, "DENTRO", "ANCHO")
    check(ev["resultado"] == "NINGUNO", "E1: ni extensión ni mitad hasta el final -> NINGUNO")
    ev, _ = e1_day(ib + [sb(3700, 1099, 1101, 1090, 1100), sb(EXIT_S, 1100, 1200, 1100, 1200)], 1100, 1000, "DENTRO", "ANCHO")
    check(ev["resultado"] == "NINGUNO", "E1: la extensión a las 15:55 ya no cuenta")
    # E2: máximo de ayer 1200, U = 10 -> sigue en 1220, vuelve en 1180
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1201, 1190, 1200), sb(4100, 1200, 1220, 1195, 1215)]
    ev, _ = e2_side(day, 1200, +1, 10)
    check(ev is not None and ev["resultado"] == "SIGUE" and ev["cuando"] == "despues_IB", "E2: rompe el máximo de ayer y sigue 2U -> SIGUE")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(1000, 1190, 1201, 1190, 1200), sb(1100, 1200, 1219, 1180, 1185)]
    ev, _ = e2_side(day, 1200, +1, 10)
    check(ev["resultado"] == "FALLA" and ev["cuando"] == "en_IB", "E2: 1219 no llega a 1220 y toca 1180 -> FALLA (durante el IB)")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(100, 1105, 1105, 1099, 1100), sb(5000, 1100, 1100, 1080, 1085)]
    ev, _ = e2_side(day, 1100, -1, 10)
    check(ev["resultado"] == "NINGUNO", "E2: rompe el mínimo; en 60 min no llega a 1080 ni vuelve a 1120 -> NINGUNO (lo de después no cuenta)")
    ev, why = e2_side([sb(0, 1210, 1215, 1205, 1210)], 1200, +1, 10)
    check(ev is None and why == "abre_afuera", "E2: la RTH abre arriba del máximo de ayer -> ese lado no cuenta")
    ev, why = e2_side([sb(0, 1150, 1160, 1140, 1150), sb(E2_LAST_S, 1190, 1201, 1190, 1200)], 1200, +1, 10)
    check(ev is None and why == "sin_ruptura", "E2: una ruptura a las 15:30 ya no cuenta")
    check(validation_state([(26, 41, 0.48, 0.76)]) == "NO_VALIDADO" and validation_state([(30, 40, 0.6, 0.85), (25, 35, 0.55, 0.84)]) == "VALIDADO_SIGUE"
          and validation_state([(30, 40, 0.6, 0.85), (20, 35, 0.4, 0.73)]) == "NO_VALIDADO" and validation_state([(30, 40, 0.6, 0.85), (20, 29, 0.6, 0.8)]) == "NO_VALIDADO"
          and validation_state([(5, 40, 0.05, 0.27), (6, 35, 0.08, 0.33)]) == "VALIDADO_FALLA" and validation_state([(30, 40, 0.6, 0.85), None]) == "NO_VALIDADO",
          "estado: un contrato no alcanza; hacen falta los dos con 30+ casos y el IC del mismo lado del 50 %")
    check(open_context(1101, 1100, 1000) == "ARRIBA" and open_context(1000, 1100, 1000) == "DENTRO" and open_context(999, 1100, 1000) == "ABAJO"
          and open_context(5, None, None) == "SIN_REF", "contexto de apertura respecto del valor de ayer")
    print(f"AUTOPRUEBA estudios ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


SUMMARY_COLS = ["version", "estudio", "division", "valor", "sigue", "resueltos", "ic_bajo", "ic_alto"]
EVENT_COLS = ["version", "estudio", "fecha", "contrato", "lado", "evento_ny", "nivel", "objetivo", "vuelta", "resultado", "fin_ny",
              "contexto_apertura", "contexto_dir", "tam_ib", "cuando", "rompe_otro_lado"]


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

    say(f"ESTUDIOS AMT {VERSION} — qué pasa después de romper niveles clave (medición descriptiva; NO valida una ventaja)")
    days, e1, e2 = evaluate(hist_path, ev_dir)
    summary = []
    report(say, days, e1, e2, summary)
    px = lambda t: f"{t * TICK:.2f}" if isinstance(t, (int, float)) else ""
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "estudios_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(EVENT_COLS)
        for e in e1 + e2:
            w.writerow([VERSION, e["estudio"], e["fecha"], e["contrato"], e["lado"], e["evento_ny"], px(e["nivel"]), px(e["objetivo"]), px(e["vuelta"]),
                        e["resultado"], e["fin_ny"], e.get("contexto_apertura", ""), e.get("contexto_dir", ""), e.get("tam_ib", ""), e.get("cuando", ""),
                        e.get("rompe_otro_lado", "")])
    with open(os.path.join(out_dir, "estudios_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_COLS)
        for r in summary:
            w.writerow(r[:4] + [r[4], r[5], f"{r[6]:.3f}" if r[6] != "" else "", f"{r[7]:.3f}" if r[7] != "" else ""])
    with open(os.path.join(out_dir, "estudios_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"estudios.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    say("Archivos: evidencia\\estudios_resultados.txt, estudios_eventos.csv, estudios_resumen.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
