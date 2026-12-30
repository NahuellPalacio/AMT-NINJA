"""MECHA (MECHA-v1) — ¿el largo de la mecha del barrido dice para qué lado sigue el precio? Seguimiento con días NUEVOS.

Medición hacia adelante de la única pista de BARR-v1 (1 de 31 comparaciones secundarias). NO simula entradas con plantillas, NO envía
órdenes, NO toca el bot. Ficha fijada el 05/12/2026 antes de que exista ningún día nuevo (README, «Mecha — MECHA-v1»).

Evento: el barrido de BARR-v1 sin cambiar nada (mismas funciones de barrido.py), un evento por día y por lado.
Mecha: LARGA si lo más lejos que llegó el precio más allá del nivel, hasta la vuelta, es mayor que 0,5 U; si no, CORTA.
Apuesta: mecha LARGA -> en contra de la perforación; mecha CORTA -> a favor de la perforación.
Acierto: la carrera de BARR-v1 (+/- 2U desde p1, 60 minutos, hasta las 15:55 ET) en el sentido de la apuesta. AMBIGUO y SIN_RESOLVER
  no cuentan.
Días que cuentan: evaluables y NUEVOS: fecha operativa desde el 07/12/2026, o cualquier día de un contrato que no sea MNQ 03-26,
  06-26, 09-26 ni 12-26. Los días de MNQ 12-26 del 26/11 al 04/12/2026 no cuentan.
Decisión: prueba secuencial de Wald (SPRT) entre 50 % y 57 % de aciertos, con alfa 5 % y beta 20 %. Cada acierto suma
  ln(0,57/0,50) = +0,1310; cada fallo, ln(0,43/0,50) = -0,1508. SE SOSTIENE al llegar a ln(16) = +2,7726; SE DESCARTA al bajar a
  ln(0,2/0,95) = -1,5581; con 300 eventos resueltos sin cruce: NO CONCLUYE. Termina en el primer cruce; lo posterior no cuenta.
  El total se puede mirar las veces que se quiera. El detalle por mitad y por contrato solo se muestra al terminar.

Uso (python -I -X utf8):
  mecha.py --autoprueba                                                    escenarios SINTÉTICOS
  mecha.py --historia evidencia/historia_niveles.csv [--dir evidencia] [--salida evidencia] [--muestra evidencia/barrido_eventos.csv]
      El seguimiento: mecha_seguimiento.txt y mecha_eventos.csv
  mecha.py --verificar-muestra --historia evidencia/historia_niveles.csv --muestra evidencia/barrido_eventos.csv [--dir evidencia]
      Control de la ruta del seguimiento con los días YA VISTOS de BARR-v1 (no cuenta para la decisión): -> mecha_control_muestra.txt
"""
import collections
import csv
import math
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import barrido as barr  # noqa: E402

VERSION = "MECHA-v1"
START = "2026-12-07"                   # primer día nuevo posible de los contratos ya vistos
P0, P1 = 0.50, 0.57                    # sin ventaja / lo que dio la muestra de BARR-v1
ALPHA, BETA = 0.05, 0.20               # riesgo de sostener algo que no existe / de descartar algo que sí
UP = math.log((1 - BETA) / ALPHA)      # +2,7726: SE SOSTIENE
DOWN = math.log(BETA / (1 - ALPHA))    # -1,5581: SE DESCARTA
STEP_WIN = math.log(P1 / P0)           # +0,1310 por acierto
STEP_LOSS = math.log((1 - P1) / (1 - P0))   # -0,1508 por fallo
N_MAX = 300                            # eventos resueltos sin cruce: NO CONCLUYE


# ---------------------------------------------------------------- reglas (funciones puras, probadas en --autoprueba)
def is_new(d, contract):
    """Día que cuenta para MECHA-v1: de un contrato que BARR-v1 no vio, o desde START en los que sí vio."""
    return bool(contract) and (contract not in barr.CONTRACTS or d >= START)


def hit(mecha, desenlace):
    """True = acierto, False = fallo, None = no cuenta. desenlace es el de BARR-v1: GANA = ganó ir EN CONTRA de la perforación."""
    if desenlace not in barr.RESOLVED:
        return None
    return (desenlace == "GANA") if mecha == "LARGA" else (desenlace == "PIERDE")


def sequence(events):
    """Barridos principales -> uno por día y lado, en orden de fecha y hora de la perforación (misma hora: primero el del máximo),
    cada uno con su 'acierto'."""
    one = barr.dedupe([e for e in events if e.get(f"clase_{barr.WINDOW_S}") == "BARRIDO"])
    one.sort(key=lambda e: (e["fecha"], e["t0"], -e["lado"]))
    for e in one:
        e["acierto"] = hit(e["mecha"], e.get("desenlace"))
    return one


def sprt(hits, n_max=N_MAX):
    """hits: aciertos (True) y fallos (False) en orden. Devuelve estado, eventos usados, aciertos, fallos, puntos y el camino."""
    pts, w, l, path = 0.0, 0, 0, []
    state = "EN CURSO"
    for x in hits:
        pts += STEP_WIN if x else STEP_LOSS
        w += 1 if x else 0
        l += 0 if x else 1
        path.append(pts)
        if pts >= UP:
            state = "SE SOSTIENE"
        elif pts <= DOWN:
            state = "SE DESCARTA"
        elif w + l >= n_max:
            state = "NO CONCLUYE"
        if state != "EN CURSO":
            break
    return dict(estado=state, n=w + l, aciertos=w, fallos=l, puntos=pts, camino=path)


def sample_events(path):
    """Barridos únicos de la muestra de BARR-v1 desde barrido_eventos.csv (YA VISTOS: solo referencia y control), en orden."""
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["variante"] == "PRINCIPAL" and r["clase_300"] == "BARRIDO" and r["unico_dia_lado"] == "1":
                out.append(dict(fecha=r["fecha"], contrato=r["contrato"], nivel=r["nivel"], lado=+1 if r["lado"] == "MAXIMO" else -1,
                                t0_ny=r["t0_ny"], mecha=r["mecha"], desenlace=r["desenlace"], acierto=hit(r["mecha"], r["desenlace"])))
    out.sort(key=lambda e: (e["t0_ny"], -e["lado"]))
    return out


# ---------------------------------------------------------------- informe
def pts_txt(x):
    return f"{x:+.4f}".replace(".", ",")


def kn(evs):
    xs = [e for e in evs if e["acierto"] is not None]
    return sum(1 for e in xs if e["acierto"]), len(xs)


def rate(evs):
    k, n = kn(evs)
    return barr.conf.rate_txt(k, n).strip()


def halves(say, evs, indent="   "):
    say(f"{indent}mecha LARGA, en contra de la perforación: {rate([e for e in evs if e['mecha'] == 'LARGA'])}")
    say(f"{indent}mecha CORTA, a favor de la perforación:   {rate([e for e in evs if e['mecha'] == 'CORTA'])}")
    for c in sorted({e["contrato"] for e in evs}):
        say(f"{indent}{c}: {rate([e for e in evs if e['contrato'] == c])}")


def report(say, days, seq, res, sample):
    ev_days = [d for d in days if d["motivo"] == "evaluable"]
    bad = collections.Counter(d["motivo"] for d in days if d["motivo"] != "evaluable")
    say("Regla: mecha LARGA (más de 0,5 U más allá del nivel antes de volver) -> en contra de la perforación; mecha CORTA -> a favor.")
    say(f"Acierto = +{STEP_WIN:.4f} puntos; fallo = {STEP_LOSS:.4f}. SE SOSTIENE en {pts_txt(UP)}; SE DESCARTA en {pts_txt(DOWN)}; "
        f"con {N_MAX} eventos sin cruce, NO CONCLUYE.")
    say("")
    say("1) DÍAS NUEVOS")
    if not days:
        say(f"   Todavía no hay ningún día nuevo en la historia (el primero posible es el {START[8:]}/{START[5:7]}/{START[:4]}, o un contrato que nunca se cargó).")
    else:
        say(f"   Sesiones COMPLETO nuevas: {len(days)} | evaluables: {len(ev_days)}" + "".join(f" | {k} {v}" for k, v in sorted(bad.items()))
            + f" | de {min(d['fecha'] for d in days)} a {max(d['fecha'] for d in days)}")
        say("   por contrato: " + ", ".join(f"{c} {sum(1 for d in ev_days if d['contrato'] == c)}" for c in sorted({d['contrato'] for d in ev_days})))
    counted = [e for e in seq if e["acierto"] is not None]
    out = collections.Counter(e.get("desenlace", "") for e in seq if e["acierto"] is None)
    say(f"   Barridos, uno por día y lado: {len(seq)} | resueltos: {len(counted)}" + "".join(f" | {k} {v} (no cuenta)" for k, v in sorted(out.items())))
    say("")
    say("2) RECORRIDO")
    say(f"   Eventos usados: {res['n']} | aciertos {res['aciertos']} | fallos {res['fallos']} | total {pts_txt(res['puntos'])} puntos")
    if res["estado"] == "EN CURSO":
        say(f"   ESTADO: EN CURSO — faltan {pts_txt(UP - res['puntos'])[1:]} puntos para sostener y {pts_txt(res['puntos'] - DOWN)[1:]} para descartar "
            f"(o llegar a {N_MAX} eventos; van {res['n']}).")
        say("   El detalle por mitad y por contrato se muestra cuando la prueba termine.")
    else:
        extra = len(counted) - res["n"]
        say(f"   ESTADO: {res['estado']} en el evento {res['n']}" + (f" ({counted[res['n'] - 1]['fecha']})" if res["n"] else "")
            + (f" — los {extra} eventos posteriores no cuentan." if extra > 0 else "."))
        if res["estado"] == "SE SOSTIENE":
            say("   Qué sigue: una ficha de setup con plantillas, costos y cuenta, y después observación en el bot. No es permiso para operar.")
        else:
            say("   Qué sigue: nada. La pista no se sostuvo con días nuevos; no va al bot.")
        say("   Detalle de los eventos usados (descriptivo):")
        halves(say, counted[:res["n"]])
    say("")
    say("3) REFERENCIA: la muestra de BARR-v1 (217 días YA VISTOS; de ahí salió la pista, así que NO cuenta para la decisión)")
    if sample is None:
        say("   (no se indicó barrido_eventos.csv)")
    else:
        sc = [e for e in sample if e["acierto"] is not None]
        say(f"   Barridos únicos {len(sample)}, resueltos {len(sc)}: aciertos {rate(sc)}")
        halves(say, sc)
        r2 = sprt([e["acierto"] for e in sc])
        say(f"   Ensayo del recorrido con esos mismos eventos (solo para ver cómo funciona la prueba): {r2['estado']}"
            + (f" en el evento {r2['n']} ({sc[r2['n'] - 1]['fecha']})" if r2["estado"] != "EN CURSO" else f" con {pts_txt(r2['puntos'])} puntos"))
    say("")
    say("Cómo se junta: MNQHistoria en la gráfica del contrato vigente -> mnq.ps1 historia -> mnq.ps1 mecha. No toca el bot.")


EVENT_COLS = ["version", "n", "fecha", "contrato", "nivel", "lado", "t0_ny", "t1_ny", "p1", "u_ticks", "extremo_ticks", "mecha", "apuesta",
              "desenlace_barrido", "acierto", "puntos", "cuenta"]


def event_rows(seq, res):
    rows, n, pts = [], 0, 0.0
    for e in seq:
        used = ""
        if e["acierto"] is not None:
            n += 1
            if n <= res["n"]:
                pts = res["camino"][n - 1]
                used = "1"
            else:
                used = "0"
        rows.append([VERSION, n if e["acierto"] is not None else "", e["fecha"], e["contrato"], e["nivel"], "MAXIMO" if e["lado"] > 0 else "MINIMO",
                     e["t0_ny"], e["t1_ny"], barr.px(e["p1"]), f"{e['u_ticks']:g}", e["extremo"], e["mecha"],
                     "EN_CONTRA_DE_LA_PERFORACION" if e["mecha"] == "LARGA" else "A_FAVOR_DE_LA_PERFORACION", e.get("desenlace", ""),
                     "" if e["acierto"] is None else ("1" if e["acierto"] else "0"), f"{pts:.4f}" if used == "1" else "", used])
    return rows


def run(argv):
    barr.conf._low_priority()
    hist_path = argv[argv.index("--historia") + 1]
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist_path)
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else ev_dir
    sample_path = argv[argv.index("--muestra") + 1] if "--muestra" in argv else None
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    t_start = datetime.now()
    if "--verificar-muestra" in argv:
        # Control: la ruta del seguimiento (build + sequence) con los días de BARR-v1 tiene que dar los barridos únicos del CSV.
        say(f"MECHA {VERSION} — control de la ruta del seguimiento con la muestra YA VISTA de BARR-v1 (no cuenta para la decisión)   "
            f"mecha.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        _, _, events, _, _ = barr.build(hist_path, ev_dir, True, print, day_filter=barr.in_sample)
        mine = [(e["fecha"], e["nivel"], e["t0_ny"], e["mecha"], e["desenlace"], e["acierto"]) for e in sequence(events)]
        theirs = [(e["fecha"], e["nivel"], e["t0_ny"], e["mecha"], e["desenlace"], e["acierto"]) for e in sample_events(sample_path)]
        same = mine == theirs
        say(f"Barridos únicos por la ruta del seguimiento: {len(mine)} | en barrido_eventos.csv: {len(theirs)} | "
            f"iguales y en el mismo orden (fecha, nivel, hora, mecha, desenlace y acierto): {'sí' if same else 'NO'}")
        if not same:
            a, b = set(mine), set(theirs)
            say(f"   solo en el seguimiento {sorted(a - b)[:5]} | solo en el CSV {sorted(b - a)[:5]}")
        k = sum(1 for m in mine if m[5])
        n = sum(1 for m in mine if m[5] is not None)
        say(f"Aciertos de la regla en la muestra ya vista: {k} de {n}")
        say("Resultado: " + ("COINCIDEN" if same else "DIFERENCIAS"))
        with open(os.path.join(out_dir, "mecha_control_muestra.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return 0 if same else 1
    say(f"MECHA {VERSION} — seguimiento con días nuevos   mecha.py {t_start:%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Ficha fijada el 05/12/2026, antes de que existiera ningún día nuevo: README, «Mecha — MECHA-v1». No simula entradas ni toca el bot.")
    days, _, events, _, _ = barr.build(hist_path, ev_dir, True, print, day_filter=is_new)
    seq = sequence(events)
    res = sprt([e["acierto"] for e in seq if e["acierto"] is not None])
    sample = sample_events(sample_path) if sample_path and os.path.exists(sample_path) else None
    report(say, days, seq, res, sample)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "mecha_seguimiento.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "mecha_eventos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(EVENT_COLS)
        w.writerows(event_rows(seq, res))
    print("Archivos: mecha_seguimiento.txt y mecha_eventos.csv en " + out_dir)
    return 0


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    check(abs(STEP_WIN - 0.131028) < 1e-6 and abs(STEP_LOSS + 0.150823) < 1e-6 and abs(UP - 2.772589) < 1e-6 and abs(DOWN + 1.558145) < 1e-6,
          "constantes: +0,1310 por acierto, -0,1508 por fallo, límites +2,7726 y -1,5581")
    # --- días que cuentan
    check(is_new("2026-12-07", "MNQ_DEC26") and not is_new("2026-12-04", "MNQ_DEC26") and not is_new("2026-11-25", "MNQ_DEC26")
          and not is_new("2026-03-02", "MNQ_MAR26"), "contratos ya vistos: cuentan desde el 07/12/2026; el 04/12 y lo anterior no")
    check(is_new("2025-10-01", "MNQ_DEC25") and is_new("2026-12-21", "MNQ_MAR27") and not is_new("2026-12-21", ""),
          "un contrato que BARR-v1 no vio cuenta con cualquier fecha; sin contrato no cuenta")
    check(not any(is_new(d, c) and barr.in_sample(d, c) for d in ("2025-12-16", "2026-11-25", "2026-11-30", "2026-12-07") for c in barr.CONTRACTS + ("MNQ_DEC25",)),
          "ningún día puede estar a la vez en la muestra de BARR-v1 y en los días nuevos")
    check(not is_new("2026-11-30", "MNQ_DEC26") and not barr.in_sample("2026-11-30", "MNQ_DEC26"), "del 26/11 al 04/12 de MNQ 12-26: no cuenta en ninguna de las dos")
    # --- apuesta y acierto
    check(hit("LARGA", "GANA") is True and hit("LARGA", "PIERDE") is False and hit("CORTA", "PIERDE") is True and hit("CORTA", "GANA") is False,
          "mecha larga: acierta si gana ir en contra de la perforación; mecha corta: acierta si eso pierde (el precio siguió)")
    check(hit("LARGA", "AMBIGUO") is None and hit("CORTA", "SIN_RESOLVER") is None and hit("LARGA", "") is None, "AMBIGUO, SIN_RESOLVER o sin desenlace: no cuenta")
    check([hit("CORTA", x) for x in ("GANA", "PIERDE")] != [x == "GANA" for x in ("GANA", "PIERDE")],
          "CONTROL NEGATIVO: apostar siempre en contra de la perforación da otros aciertos en la mecha corta")
    # --- orden y un evento por día y lado
    ev = lambda f, t0, lado, nivel, mecha, des: dict(fecha=f, t0=t0, lado=lado, nivel=nivel, mecha=mecha, desenlace=des, clase_300="BARRIDO")
    evs = [ev("2026-12-08", 500, -1, "MIN_NOCHE", "CORTA", "PIERDE"), ev("2026-12-07", 900, +1, "MAX_AYER", "LARGA", "GANA"),
           ev("2026-12-07", 40, +1, "MAX_NOCHE", "CORTA", "GANA"), ev("2026-12-08", 500, +1, "MAX_AYER", "LARGA", "AMBIGUO"),
           dict(fecha="2026-12-09", t0=5, lado=+1, nivel="MAX_AYER", mecha="LARGA", desenlace="GANA", clase_300="SIN_VUELTA")]
    seq = sequence(evs)
    check([(e["fecha"], e["nivel"], e["acierto"]) for e in seq] == [("2026-12-07", "MAX_NOCHE", False), ("2026-12-08", "MAX_AYER", None), ("2026-12-08", "MIN_NOCHE", True)],
          "orden por fecha y hora; del mismo día y lado queda el más temprano; a la misma hora primero el del máximo; lo que no es barrido de 300 s no entra")
    # --- recorrido
    r = sprt([True] * 21)
    check(r["estado"] == "EN CURSO" and r["n"] == 21 and r["aciertos"] == 21, "21 aciertos seguidos todavía no alcanzan (+2,7516)")
    r = sprt([True] * 30)
    check(r["estado"] == "SE SOSTIENE" and r["n"] == 22 and len(r["camino"]) == 22, "22 aciertos seguidos -> SE SOSTIENE en el evento 22; los 8 siguientes no cuentan")
    r = sprt([False] * 10)
    check(r["estado"] == "EN CURSO" and abs(r["puntos"] + 1.50823) < 1e-4, "10 fallos seguidos todavía no descartan (-1,5082)")
    r = sprt([False] * 20)
    check(r["estado"] == "SE DESCARTA" and r["n"] == 11 and r["fallos"] == 11, "11 fallos seguidos -> SE DESCARTA en el evento 11")
    r = sprt([False] * 11 + [True] * 100)
    check(r["estado"] == "SE DESCARTA" and r["n"] == 11, "después del primer cruce no se sigue: una racha posterior no revive la prueba")
    cyc = [True, False] * 7 + [True]                       # 8 aciertos de 15: 53,3 %, casi sin deriva
    r = sprt(cyc * 20)
    check(r["estado"] == "NO CONCLUYE" and r["n"] == 300 and r["aciertos"] == 160 and DOWN < r["puntos"] < UP, "300 eventos con 53 % sin cruzar -> NO CONCLUYE")
    r = sprt(cyc * 19 + cyc[:14])
    check(r["estado"] == "EN CURSO" and r["n"] == 299, "con 299 eventos sin cruce sigue EN CURSO")
    r = sprt([True, False] * 150)
    check(r["estado"] == "SE DESCARTA" and r["n"] < 300, "50 % justo (uno y uno) termina descartando antes de los 300")
    r = sprt([])
    check(r["estado"] == "EN CURSO" and r["n"] == 0 and r["puntos"] == 0.0, "sin eventos: EN CURSO con 0 puntos")
    r = sprt([True, True, False])
    check(abs(r["puntos"] - (2 * STEP_WIN + STEP_LOSS)) < 1e-12 and r["camino"][0] == STEP_WIN, "el total es la suma de los pasos")
    r5 = sprt([True] * 30, n_max=5)
    check(r5["estado"] == "NO CONCLUYE" and r5["n"] == 5, "CONTROL NEGATIVO: con un tope de 5 eventos la misma racha no llega a sostener")
    # --- filas del CSV: lo posterior al cruce queda marcado como que no cuenta
    full = lambda i, des: dict(fecha=f"2026-12-{7 + i:02d}", t0=10, lado=+1, nivel="MAX_AYER", mecha="LARGA", desenlace=des, clase_300="BARRIDO",
                               contrato="MNQ_DEC26", t0_ny="x", t1_ny="y", p1=100, u_ticks=8, extremo=5)
    seq = sequence([full(i, "PIERDE") for i in range(12)] + [full(12, "AMBIGUO")])
    res = sprt([e["acierto"] for e in seq if e["acierto"] is not None])
    rows = event_rows(seq, res)
    check(res["estado"] == "SE DESCARTA" and [r[-1] for r in rows] == ["1"] * 11 + ["0", ""] and rows[10][-2] == f"{res['puntos']:.4f}" and rows[11][-2] == "",
          "CSV: los 11 eventos usados con sus puntos; el 12 marcado como que no cuenta; el ambiguo sin número")
    print(f"AUTOPRUEBA mecha ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--self-test" in argv or "--autoprueba" in argv:
        return 1 if self_test() else 0
    if "--historia" not in argv:
        print(__doc__)
        return 2
    return run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
