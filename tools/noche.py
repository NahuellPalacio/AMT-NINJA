"""NOCHE (ON-v1) — ¿el precio rechaza el máximo y el mínimo de la noche? Medición descriptiva: NO valida una ventaja ni envía órdenes.

Ficha fijada el 03/12/2026 (09:20 ART) ANTES de correrla (README, sección «Noche — ON-v1»). Cambiarla después de ver resultados es
sobreajuste. Se informa por contrato: MNQ 12-26 y MNQ 09-26.

Noche: operaciones de la fecha operativa antes de las 09:30 ET (desde las 18:00 ET del día anterior). Noche completa = primera
  operación a las 18:05 o antes y última a las 09:25 o después (igual que CTX-v1). Sin noche completa el día no se evalúa.
Niveles: máximo y mínimo de la noche (minutos de la historia).
Evento (toque), por lado: el PRIMER segundo RTH antes de las 15:30 que opera en el nivel o más allá (máximo del segundo >= máximo de
  la noche; mínimo <= mínimo de la noche). Si la RTH abre más allá del nivel, ese lado no cuenta ese día.
Carrera (la de E2): desde el toque, 60 minutos (y hasta las 15:55). RECHAZA si vuelve 2U hacia adentro antes de avanzar 2U más allá;
  ROMPE al revés; NINGUNO si no pasa ninguna. U = rango mediano de 1 minuto de la RTH de ayer (ayer COMPLETO, mismo contrato).
Segundo del toque: si llega a +2U cuenta ROMPE (vino después del toque); si toca -2U (solo o con +2U), AMBIGUO.
Lectura: % de rechazo = RECHAZA / (RECHAZA + ROMPE). Distancias iguales: sin ventaja se espera ~50 %.
Validación (como EST-v1): 2 contratos o más, cada uno con 30+ casos resueltos y el IC 95 % del mismo lado del 50 %.
Contextos (exploratorios): lado, momento (durante el IB o después), apertura respecto del valor de ayer y orden del toque en el día.

Uso:
  python -I -X utf8 tools/noche.py --historia evidencia/historia_niveles.csv [--dir evidencia] [--salida evidencia]
  python -I -X utf8 tools/noche.py --autoprueba
"""
import csv
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import contexto  # noqa: E402
import estudios  # noqa: E402
import fase_b  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "ON-v1"
TICK = fase_b.TICK
IB_END_S = estudios.IB_END_S            # 10:30 ET
LAST_S = estudios.E2_LAST_S             # 15:30 ET: último momento para un toque
EXIT_S = estudios.EXIT_S                # 15:55 ET
RACE_U = estudios.E2_RACE_U             # +/- 2U desde el nivel, como E2
MAX_S = estudios.E2_MAX_S               # 60 minutos
MIN_N = fase_b.MIN_N


def night_levels(mins, d):
    """mins: [(ny 'YYYY-MM-DD HH:MM', apertura, máximo, mínimo)] de la noche, en orden. Devuelve (máximo, mínimo, completa) o None."""
    if not mins:
        return None
    prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    complete = mins[0][0] <= f"{prev} 18:05" and mins[-1][0] >= f"{d} 09:25"
    return max(b[2] for b in mins), min(b[3] for b in mins), complete


def on_side(secs, level, d, u):
    """Evento de un lado (d=+1 máximo de la noche, -1 mínimo de la noche) o None con motivo."""
    if not secs:
        return None, "sin_datos"
    o = secs[0].o
    if (o >= level + 1) if d > 0 else (o <= level - 1):
        return None, "abre_afuera"
    for i, b in enumerate(secs):
        if b.s >= LAST_S:
            break
        if (b.h >= level) if d > 0 else (b.l <= level):
            beyond = level + d * RACE_U * u
            back = level - d * RACE_U * u
            end_s = min(b.s + MAX_S, EXIT_S)
            res, at = estudios.resolve(secs, i, d, beyond, back, end_s)
            # Descriptivo: cuánto pasó del nivel entre el toque y el final de la carrera (en ticks)
            last_s = at.s if at is not None else end_s
            exc = 0
            for x in secs[i:]:
                if x.s > last_s or x.s >= end_s:
                    break
                exc = max(exc, (x.h - level) if d > 0 else (level - x.l))
            return dict(lado="MAXIMO" if d > 0 else "MINIMO", direction=d, evento_ny=b.ny, evento_s=b.s, nivel=level, mas_alla=beyond,
                        vuelta=back, resultado={"SIGUE": "ROMPE", "FALLA": "RECHAZA"}.get(res, res), fin_ny=at.ny if at else "",
                        cuando="en_IB" if b.s < IB_END_S else "despues_IB", exceso_ticks=exc), "evento"
    return None, "sin_toque"


def mark_order(evs):
    """Marca el orden del toque dentro del día: PRIMERO o SEGUNDO (los dos niveles en el mismo segundo: los dos PRIMERO)."""
    if not evs:
        return
    first = min(e["evento_s"] for e in evs)
    for e in evs:
        e["orden"] = "PRIMERO" if e["evento_s"] == first else "SEGUNDO"


def tally(evs):
    return tuple(sum(1 for e in evs if e["resultado"] == k) for k in ("RECHAZA", "ROMPE", "NINGUNO", "AMBIGUO"))


def line(label, evs):
    k, f, nn, amb = tally(evs)
    n = k + f
    if n == 0:
        return f"   {label:30} sin casos resueltos (ninguno {nn}, ambiguos {amb})", None
    lo, hi = volumen_amt.wilson(k, n)
    flag = " | MUESTRA CHICA" if n < MIN_N else (" <- distinto de 50 %" if lo > 0.5 or hi < 0.5 else " (compatible con 50 %)")
    return (f"   {label:30} RECHAZA {k:3d} / {n:3d} = {k / n:4.0%} (IC 95 % {lo:.0%}-{hi:.0%}) | ROMPE {f} | ninguno {nn} | ambiguos {amb}"
            + flag), (k, n, lo, hi)


def validation_state(per_contract):
    """VALIDADO_RECHAZA / VALIDADO_ROMPE solo con 2 contratos o más y en TODOS 30+ casos resueltos con el IC 95 % del mismo lado
    del 50 %. per_contract: lista de (rechaza, resueltos, ic_bajo, ic_alto) o None."""
    return {"VALIDADO_SIGUE": "VALIDADO_RECHAZA", "VALIDADO_FALLA": "VALIDADO_ROMPE"}.get(estudios.validation_state(per_contract), "NO_VALIDADO")


def evaluate(hist_path, ev_dir):
    """Devuelve (días con motivo, eventos)."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    complete = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO")
    with_sec = [d for d in complete if rth[d].get("segundos")]
    secs = segundos.load_for(hist_path, ev_dir, set(with_sec))
    prev_of = {d: fase_b.prev_weekday(date.fromisoformat(d)).isoformat() for d in with_sec}
    night_files, bar_files = {}, {}
    for d in with_sec:
        night_files.setdefault(rth[d]["minutos"], set()).add(d)
        p = prev_of[d]
        if p in rth and rth[p]["estado"] == "COMPLETO":
            bar_files.setdefault(rth[p]["minutos"], set()).add(p)
    night, bars = {}, {}
    for fname, ds in night_files.items():
        night.update(contexto.load_night_and_open(os.path.join(ev_dir, fname), ds))
    for fname, ds in bar_files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    days, events = [], []
    for d in with_sec:
        r = rth[d]
        contract = r.get("contrato", "")
        day = dict(fecha=d, contrato=contract)
        days.append(day)
        s = secs.get(d)
        if not s:
            day["motivo"] = "sin_segundos"; continue
        lv = night_levels(night.get(d, ([], None))[0], d)
        if lv is None:
            day["motivo"] = "sin_noche"; continue
        hi, lo, ok = lv
        if not ok:
            day["motivo"] = "noche_incompleta"; continue
        p = prev_of[d]
        rp = rth.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or fase_b.other_contract(r, rp) or not bars.get(p):
            day["motivo"] = "sin_referencia_del_mismo_contrato"; continue
        u = fase_b.unit_ticks(bars[p])
        octx = estudios.open_context(s[0].o, fase_b.tk(rp["vah"]), fase_b.tk(rp["val"]))
        day.update(motivo="evaluado", maximo_noche=hi, minimo_noche=lo, u_ticks=u)
        evs = []
        for dd, lvl in ((+1, hi), (-1, lo)):
            ev, why = on_side(s, lvl, dd, u)
            day["max" if dd > 0 else "min"] = why
            if ev:
                ev.update(fecha=d, contrato=contract, contexto_apertura=octx, u_ticks=u)
                evs.append(ev)
        mark_order(evs)
        events += evs
    return days, events


def _count(xs):
    out = {}
    for x in xs:
        if x is not None:
            out[x] = out.get(x, 0) + 1
    return out


def report(say, days, events, summary):
    ok = [d for d in days if d.get("motivo") == "evaluado"]
    contracts = sorted({e["contrato"] for e in events})
    say(f"Sesiones RTH COMPLETAS con segundos: {len(days)} | evaluadas (noche completa y ayer del mismo contrato): {len(ok)} | "
        "sin evaluar: " + (", ".join(f"{k}={v}" for k, v in sorted(_count(d["motivo"] for d in days if d.get("motivo") != "evaluado").items())) or "ninguna"))
    if not ok:
        say("Sin días evaluados.")
        return
    t_max = sum(1 for d in ok if d.get("max") == "evento")
    t_min = sum(1 for d in ok if d.get("min") == "evento")
    both = sum(1 for d in ok if d.get("max") == "evento" and d.get("min") == "evento")
    none = sum(1 for d in ok if d.get("max") != "evento" and d.get("min") != "evento")
    say(f"Días que tocan en la RTH (antes de las 15:30): el máximo de la noche {t_max} ({t_max / len(ok):.0%}) | el mínimo {t_min} "
        f"({t_min / len(ok):.0%}) | los dos {both} | ninguno {none} ({none / len(ok):.0%})")
    say("Lados sin evento: " + ", ".join(f"{k}={v}" for k, v in sorted(_count(
        [d.get("max") for d in ok if d.get("max") != "evento"] + [d.get("min") for d in ok if d.get("min") != "evento"]).items())))
    say("")
    say("¿RECHAZA (vuelve 2U adentro) antes de ROMPER (avanza 2U más allá), en 60 min desde el toque? (sin ventaja ~50 %)")
    txt, st = line("TODOS", events)
    say(txt)
    summary.append([VERSION, "ON", "TODOS", "TODOS"] + (list(st) if st else [0, 0, "", ""]))
    per = []
    for c in contracts:
        txt, stc = line(f"contrato {c}", [e for e in events if e["contrato"] == c])
        say(txt)
        summary.append([VERSION, "ON", "contrato", c] + (list(stc) if stc else [0, 0, "", ""]))
        per.append(stc)
    state = validation_state(per)
    say(f"   ESTADO: {state} (regla: 2 contratos o más, cada uno con {MIN_N}+ casos resueltos e IC 95 % del mismo lado del 50 %)")
    summary.append([VERSION, "ON", "estado", state] + (list(st) if st else [0, 0, "", ""]))
    say("   Por contexto (EXPLORATORIO: muchas divisiones con pocos casos; sirve para pensar, no para concluir):")
    for key, label in (("lado", "lado"), ("cuando", "momento"), ("contexto_apertura", "apertura"), ("orden", "orden")):
        for v in sorted({e[key] for e in events}):
            sub = [e for e in events if e[key] == v]
            txt, stv = line(f"{label}={v}", sub)
            say(txt)
            summary.append([VERSION, "ON", key, v] + (list(stv) if stv else [0, 0, "", ""]))
            for c in contracts:
                txt, _ = line(f"   {c}", [e for e in sub if e["contrato"] == c])
                say(txt)
    say("")
    say("Descriptivo (no es una regla): cuánto pasó del nivel antes de terminar la carrera, en U")
    for res in ("RECHAZA", "ROMPE", "NINGUNO"):
        xs = sorted(e["exceso_ticks"] / e["u_ticks"] for e in events if e["resultado"] == res and e["u_ticks"])
        if xs:
            say(f"   {res:8} {len(xs):3d} casos | mediana {volumen_amt.median(xs):.2f} U | máximo {xs[-1]:.2f} U")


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

    # Noche: martes 24/11 (empieza el lunes 23 a las 18:00) y lunes 23/11 (empieza el domingo 22)
    n = [("2026-11-23 18:00", 1150, 1160, 1140), ("2026-11-24 03:00", 1150, 1200, 1100), ("2026-11-24 09:29", 1150, 1155, 1145)]
    check(night_levels(n, "2026-11-24") == (1200, 1100, True), "noche completa: máximo 1200, mínimo 1100")
    check(night_levels(n[1:], "2026-11-24")[2] is False and night_levels(n[:2], "2026-11-24")[2] is False and night_levels([], "2026-11-24") is None,
          "noche que empieza tarde o termina temprano: incompleta; sin minutos: None")
    check(night_levels([("2026-11-22 18:05", 1, 2, 1), ("2026-11-23 09:25", 1, 2, 1)], "2026-11-23")[2] is True, "lunes: la noche empieza el domingo a las 18:00")
    # Máximo de la noche 1200, U = 10 -> rompe en 1220, rechaza en 1180
    day = [sb(0, 1150, 1160, 1140, 1150), sb(4000, 1190, 1200, 1190, 1195), sb(4100, 1195, 1210, 1180, 1185)]
    ev, why = on_side(day, 1200, +1, 10)
    check(ev is not None and ev["resultado"] == "RECHAZA" and ev["cuando"] == "despues_IB" and ev["evento_ny"].endswith("10:36:40") and ev["exceso_ticks"] == 10,
          "toca 1200 justo (sin pasarlo) y vuelve a 1180 antes de 1220 -> RECHAZA; pasó 10 ticks del nivel")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(1000, 1190, 1199, 1190, 1195), sb(1100, 1195, 1203, 1190, 1200), sb(1200, 1200, 1220, 1180, 1215)]
    ev, _ = on_side(day, 1200, +1, 10)
    check(ev["resultado"] == "AMBIGUO" and ev["cuando"] == "en_IB" and ev["evento_ny"].endswith("09:48:20"),
          "1199 no es toque; toca a las 09:48:20; un segundo posterior toca 1220 y 1180 a la vez -> AMBIGUO")
    day = [sb(0, 1150, 1160, 1140, 1150), sb(1100, 1195, 1203, 1190, 1200), sb(1200, 1200, 1220, 1181, 1215)]
    ev, _ = on_side(day, 1200, +1, 10)
    check(ev["resultado"] == "ROMPE", "1181 no llega a 1180 y toca 1220 -> ROMPE")
    ev, _ = on_side([sb(0, 1150, 1160, 1140, 1150), sb(500, 1190, 1225, 1190, 1220)], 1200, +1, 10)
    check(ev["resultado"] == "ROMPE", "el segundo del toque llega a +2U -> ROMPE (vino después del toque)")
    ev, _ = on_side([sb(0, 1150, 1160, 1140, 1150), sb(500, 1185, 1200, 1180, 1190)], 1200, +1, 10)
    check(ev["resultado"] == "AMBIGUO", "el segundo del toque también toca -2U -> AMBIGUO")
    ev, why = on_side([sb(0, 1201, 1215, 1195, 1210)], 1200, +1, 10)
    check(ev is None and why == "abre_afuera", "la RTH abre arriba del máximo de la noche -> ese lado no cuenta")
    ev, _ = on_side([sb(0, 1200, 1205, 1195, 1200), sb(60, 1200, 1200, 1180, 1185)], 1200, +1, 10)
    check(ev is not None and ev["evento_ny"].endswith("09:30:00") and ev["resultado"] == "RECHAZA", "abre justo en el nivel: toque en el primer segundo")
    ev, why = on_side([sb(0, 1150, 1160, 1140, 1150), sb(5000, 1190, 1199, 1150, 1160)], 1200, +1, 10)
    check(ev is None and why == "sin_toque", "1199 no toca el nivel")
    ev, why = on_side([sb(0, 1150, 1160, 1140, 1150), sb(LAST_S, 1190, 1201, 1190, 1200)], 1200, +1, 10)
    check(ev is None and why == "sin_toque", "un toque a las 15:30 ya no cuenta")
    ev, _ = on_side([sb(0, 1150, 1160, 1140, 1150), sb(100, 1195, 1201, 1195, 1200), sb(100 + MAX_S, 1200, 1200, 1100, 1100)], 1200, +1, 10)
    check(ev["resultado"] == "NINGUNO", "lo que pasa 60 minutos después del toque no cuenta -> NINGUNO")
    # Mínimo de la noche 1100, U = 10 -> rechaza en 1120, rompe en 1080
    day = [sb(0, 1150, 1160, 1140, 1150), sb(2000, 1105, 1105, 1100, 1102), sb(2100, 1102, 1120, 1090, 1118)]
    ev, _ = on_side(day, 1100, -1, 10)
    check(ev["lado"] == "MINIMO" and ev["resultado"] == "RECHAZA" and ev["exceso_ticks"] == 10 and ev["cuando"] == "en_IB",
          "mínimo: toca 1100, baja hasta 1090 (10 ticks más allá) y vuelve a 1120 antes de 1080 -> RECHAZA")
    day =[sb(0, 1150, 1160, 1140, 1150), sb(2000, 1105, 1105, 1100, 1102), sb(2100, 1102, 1110, 1080, 1085)]
    ev, _ = on_side(day, 1100, -1, 10)
    check(ev["resultado"] == "ROMPE" and ev["exceso_ticks"] == 20, "mínimo: llega a 1080 antes de 1120 -> ROMPE; pasó 20 ticks")
    a, b = dict(evento_s=100), dict(evento_s=900)
    mark_order([b, a])
    one = dict(evento_s=5)
    mark_order([one])
    check(a["orden"] == "PRIMERO" and b["orden"] == "SEGUNDO" and one["orden"] == "PRIMERO", "orden del toque en el día")
    check(validation_state([(30, 40, 0.6, 0.85), (25, 35, 0.55, 0.84)]) == "VALIDADO_RECHAZA" and validation_state([(5, 40, 0.05, 0.27), (6, 35, 0.08, 0.33)]) == "VALIDADO_ROMPE"
          and validation_state([(30, 40, 0.6, 0.85), (20, 29, 0.6, 0.8)]) == "NO_VALIDADO" and validation_state([(26, 41, 0.48, 0.76)]) == "NO_VALIDADO",
          "estado: hacen falta los dos contratos con 30+ casos y el IC del mismo lado del 50 %")
    txt, st = line("x", [dict(resultado="RECHAZA")] * 3 + [dict(resultado="ROMPE")] + [dict(resultado="NINGUNO")] * 2)
    check(st[0] == 3 and st[1] == 4 and "RECHAZA   3 /   4 =  75%" in txt and "MUESTRA CHICA" in txt, "renglón: 3 de 4 resueltos = 75 %, ninguno aparte")
    print(f"AUTOPRUEBA noche ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


SUMMARY_COLS = ["version", "estudio", "division", "valor", "rechaza", "resueltos", "ic_bajo", "ic_alto"]
EVENT_COLS = ["version", "fecha", "contrato", "lado", "evento_ny", "nivel", "mas_alla", "vuelta", "u_ticks", "resultado", "fin_ny", "cuando",
              "contexto_apertura", "orden", "exceso_ticks"]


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

    say(f"NOCHE {VERSION} — ¿el precio rechaza el máximo y el mínimo de la noche? (medición descriptiva; NO valida una ventaja)")
    days, events = evaluate(hist_path, ev_dir)
    summary = []
    report(say, days, events, summary)
    px = lambda t: f"{t * TICK:.2f}"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "noche_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(EVENT_COLS)
        for e in events:
            w.writerow([VERSION, e["fecha"], e["contrato"], e["lado"], e["evento_ny"], px(e["nivel"]), px(e["mas_alla"]), px(e["vuelta"]),
                        f"{e['u_ticks']:g}", e["resultado"], e["fin_ny"], e["cuando"], e["contexto_apertura"], e["orden"], e["exceso_ticks"]])
    with open(os.path.join(out_dir, "noche_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SUMMARY_COLS)
        for r in summary:
            w.writerow(r[:4] + [r[4], r[5], f"{r[6]:.3f}" if r[6] != "" else "", f"{r[7]:.3f}" if r[7] != "" else ""])
    with open(os.path.join(out_dir, "noche_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"noche.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    say("Archivos: evidencia\\noche_resultados.txt, noche_eventos.csv, noche_resumen.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
