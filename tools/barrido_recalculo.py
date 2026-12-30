"""RECÁLCULO INDEPENDIENTE de BARR-v1 (control de tools/barrido.py). NO importa barrido.py, confirmacion.py ni los módulos del
estudio: usa solo las piezas propias de confirmacion_recalculo.py (decodificador del .ncd, horario de verano, agrupación de órdenes,
lectura de minutos y segundos) y rehace desde cero, para TODOS los días evaluables: niveles, U, R, primera perforación, lo que pasa
después (vuelta / tope), clases con 120 / 300 / 600 s, t1, p1, desenlace y flujo de la ventana [t0, t1), en la variante principal
(R = 0,25 U) y en la de vuelta firme (R = 1 U). SOLO LECTURA.

Compara campo por campo con evidencia/barrido_eventos.csv y rehace las tablas que deciden (base y (c), por contrato y en conjunto)
contra evidencia/barrido_resumen.csv. Control negativo: mirar la vuelta en el segundo de la perforación con cualquier precio (en vez
del cierre) tiene que cambiar eventos.

Uso: python -I -X utf8 tools/barrido_recalculo.py --historia evidencia/historia_niveles.csv --eventos evidencia/barrido_eventos.csv
         --resumen evidencia/barrido_resumen.csv [--dir evidencia] [--db <db\\tick>] [--salida evidencia/barrido_recalculo.txt]
"""
import csv
import math
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import confirmacion_recalculo as ind  # noqa: E402  (independiente del estudio)

NET, TICKSZ, RTH0 = ind.NET, ind.TICKSZ, ind.RTH0
LAST_PIERCE, RACE_END = 6 * 3600, 6 * 3600 + 25 * 60      # 15:30 y 15:55 ET, en segundos desde las 09:30
SCAN, MAIN_W, WINDOWS = 600, 300, (300, 120, 600)
LEVELS = (("MAX_AYER", 1), ("MIN_AYER", -1), ("MAX_NOCHE", 1), ("MIN_NOCHE", -1))
CONTRACTS = ("MNQ_MAR26", "MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26")
LAST_DAY = "2026-11-25"                                    # último día de la muestra de BARR-v1


def hms(s):
    s += RTH0
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def ret_ticks(u, mult):
    return max(1, int(math.floor(mult * u + 0.5)))


def follow(S, order, k0, level, side, u, mult, any_price_first=False):
    """Desde la perforación (order[k0]): (qué, segundo, lo más lejos)."""
    t0, r, ext = order[k0], ret_ticks(u, mult), 0
    for k in range(k0, len(order)):
        s = order[k]
        if s >= t0 + SCAN:
            break
        o, h, l, c = S[s][:4]
        far = (h - level) if side > 0 else (level - l)
        ext = max(ext, far)
        cap = far >= 2 * u
        if k == k0 and not any_price_first:
            back = ((level - c) if side > 0 else (c - level)) >= r
        else:
            back = ((level - l) if side > 0 else (h - level)) >= r
        if cap and back:
            return ("TOPE" if k == k0 else "AMBIGUO"), s, ext
        if cap:
            return "TOPE", s, ext
        if back:
            return "VUELTA", s, ext
    return "NADA", None, ext


def klass(que, dur, w):
    if que == "NADA" or dur >= w:
        return "SIN_VUELTA"
    return {"VUELTA": "BARRIDO", "TOPE": "RUPTURA", "AMBIGUO": "AMBIGUO"}[que]


def race(S, order, t1, p1, side, u):
    win, lose = p1 - side * 2 * u, p1 + side * 2 * u
    for s in order:
        if s < t1:
            continue
        if s >= min(t1 + 3600, RACE_END):
            break
        h, l = S[s][1], S[s][2]
        a = (l <= win) if side > 0 else (h >= win)
        b = (h >= lose) if side > 0 else (l <= lose)
        if a or b:
            return ("AMBIGUO" if a and b else ("GANA" if a else "PIERDE")), s
    return "SIN_RESOLVER", None


def flow(disk, folder, d, t0, t1, side, S, order):
    base = ind.base_0930(d)
    T0, T1 = base + t0 * NET, base + t1 * NET
    after = 600
    while True:
        tk = disk.ticks(folder, T0 - 60 * NET, T1 + after * NET)
        gs = ind.groups_of(tk)
        if gs and T0 <= gs[-1][0] < T1 and after < 20000:
            after *= 4
            continue
        break
    win = [r for r in tk if T0 <= r[0] < T1]
    buys = sum(r[2] for r in win if ind.side(r[1], r[3], r[4]) == 1)
    sells = sum(r[2] for r in win if ind.side(r[1], r[3], r[4]) == -1)
    none = sum(r[2] for r in win if ind.side(r[1], r[3], r[4]) == 0)
    mine = {}
    for t, px, v, b, a in win:
        s = (t - base) // NET
        x = mine.get(s)
        if x is None:
            mine[s] = [px, px, px, px, v, 1]
        else:
            x[1], x[2], x[3], x[4], x[5] = max(x[1], px), min(x[2], px), px, x[4] + v, x[5] + 1
    known = {s: S[s] for s in order if t0 <= s < t1}
    dd = -side                                     # sentido de la vuelta
    out = dict(compras=str(buys), ventas=str(sells), sin_lado=str(none))

    def cls(thr):
        sel = [g for g in gs if T0 <= g[0] < T1 and g[2] >= thr]
        a_, b_ = sum(g[2] for g in sel if g[1] == 1), sum(g[2] for g in sel if g[1] == -1)
        x = dd * (a_ - b_)
        return str(len(sel)), str(a_), str(b_), ("SIN_ORDEN" if not sel else ("A_FAVOR" if x > 0 else ("EN_CONTRA" if x < 0 else "MIXTA")))

    out["ordenes_200"], out["ask_200"], out["bid_200"], out["f1"] = cls(200)
    out["ordenes_100"], out["ask_100"], out["bid_100"], out["f1_100"] = cls(100)
    net, tot = dd * (buys - sells), buys + sells
    out["f2"] = "PAREJO" if tot == 0 else ("A_FAVOR" if 10 * net >= tot else ("EN_CONTRA" if 10 * net <= -tot else "PAREJO"))
    return out, mine == known


def main(argv):
    arg = lambda k, dflt=None: argv[argv.index(k) + 1] if k in argv else dflt
    hist_path, ev_path, sum_path = arg("--historia"), arg("--eventos"), arg("--resumen")
    ev_dir = arg("--dir", os.path.dirname(hist_path))
    db = arg("--db", os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db", "tick"))
    out_path = arg("--salida")
    with open(hist_path, newline="", encoding="utf-8") as f:
        hist = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    with open(ev_path, newline="", encoding="utf-8") as f:
        theirs = {(r["variante"], r["fecha"], r["nivel"]): r for r in csv.DictReader(f)}
    lines = []

    def say(s=""):
        print(s, flush=True)
        lines.append(s)

    say(f"RECÁLCULO INDEPENDIENTE DE BARR-v1   barrido_recalculo.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Sin importar barrido.py ni confirmacion.py: todos los días evaluables, variante principal (R = 0,25 U) y vuelta firme (R = 1 U).")
    days = []
    for d in sorted(hist):
        r = hist[d]
        if r["estado"] != "COMPLETO" or not r.get("segundos"):
            continue
        if r["contrato"] not in CONTRACTS or d > LAST_DAY:
            continue                               # la muestra de BARR-v1 quedó congelada (los días nuevos son de MECHA-v1)
        p = ind.prev_business_day(date.fromisoformat(d)).isoformat()
        rp = hist.get(p)
        if rp is None or rp["estado"] != "COMPLETO" or rp["contrato"] != r["contrato"]:
            continue
        days.append((d, p))
    say(f"Días evaluables: {len(days)} | " + ", ".join(f"{c} {sum(1 for d, _ in days if hist[d]['contrato'] == c)}" for c in CONTRACTS))
    disk = ind.Disk(db)
    mine = {}
    neg_changed = sec_bad = flows = 0
    for sec_name in sorted({hist[d]["segundos"] for d, _ in days}):
        ds = [(d, p) for d, p in days if hist[d]["segundos"] == sec_name]
        want = {d for d, _ in ds}
        prevs = {p for _, p in ds}
        secs = ind.seconds_of_days(os.path.join(ev_dir, sec_name), want)
        mins = {}
        for name in sorted({hist[x]["minutos"] for x in want | prevs}):
            mins.update(ind.minutes_of_days(os.path.join(ev_dir, name), {x for x in want | prevs if hist[x]["minutos"] == name}))
        for d, p in ds:
            S = secs[d]
            order = sorted(S)
            if not order:
                continue
            row, prow = hist[d], hist[p]
            u = ind.median([m[2] - m[3] for m in mins[p].values() if m[0] == "RTH"])
            night = sorted((k, m) for k, m in mins[d].items() if m[0] != "RTH" and k < f"{d} 09:30")
            cal_prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
            night_ok = bool(night) and night[0][0] <= f"{cal_prev} 18:05" and night[-1][0] >= f"{d} 09:25"
            folder = f"MNQ {ind.MONTHS[row['contrato'][4:7]]}-{row['contrato'][7:]}"
            for name, side in LEVELS:
                if name.endswith("NOCHE"):
                    if not night_ok:
                        continue
                    level = max(m[2] for _, m in night) if side > 0 else min(m[3] for _, m in night)
                else:
                    level = ind.q(prow["maximo" if side > 0 else "minimo"])
                op = S[order[0]][0]
                if (op - level) * side >= 0:
                    continue
                k0 = next((k for k, s in enumerate(order) if s < LAST_PIERCE and ((S[s][1] >= level + 1) if side > 0 else (S[s][2] <= level - 1))), None)
                if k0 is None or order[k0] >= LAST_PIERCE:
                    continue
                t0 = order[k0]
                for variante, mult in (("PRINCIPAL", 0.25), ("FIRME", 1.0)):
                    que, sc, ext = follow(S, order, k0, level, side, u, mult)
                    dur = None if sc is None else sc - t0
                    rec = dict(contrato=row["contrato"], lado="MAXIMO" if side > 0 else "MINIMO", precio_nivel=f"{level * TICKSZ:.2f}", u_ticks=f"{u:g}",
                               r_ticks=str(ret_ticks(u, mult)), t0_ny=f"{d} {hms(t0)}", que=que, duracion_s="" if dur is None else str(dur),
                               extremo_ticks=str(ext), clase_300=klass(que, dur, 300), clase_120=klass(que, dur, 120), clase_600=klass(que, dur, 600))
                    q2, _, _ = follow(S, order, k0, level, side, u, mult, any_price_first=True)
                    neg_changed += q2 != que or (que == "VUELTA" and follow(S, order, k0, level, side, u, mult, any_price_first=True)[1] != sc)
                    is_event = que == "VUELTA" and (variante == "PRINCIPAL" or dur < MAIN_W)
                    if variante == "FIRME" and not is_event:
                        continue                   # el CSV solo trae la vuelta firme cuando es BARRIDO con 300 s
                    if que == "VUELTA":
                        t1, p1 = sc + 1, S[sc][3]
                        res, at = race(S, order, t1, p1, side, u)
                        fl, sok = flow(disk, folder, date.fromisoformat(d), t0, t1, side, S, order)
                        flows += 1
                        sec_bad += not sok
                        rec.update(t1_ny=f"{d} {hms(t1)}", p1=f"{p1 * TICKSZ:.2f}", desenlace=res,
                                   segundos_hasta_desenlace="" if at is None else str(at - t1), **fl)
                    mine[(variante, d, name)] = rec
        del secs
    # ---- comparación campo por campo
    keys_m, keys_t = set(mine), set(theirs)
    say(f"Filas (variante, fecha, nivel): recálculo {len(keys_m)} | barrido_eventos.csv {len(keys_t)} | solo en el recálculo {len(keys_m - keys_t)} | "
        f"solo en el CSV {len(keys_t - keys_m)}")
    for k in sorted(keys_m ^ keys_t)[:10]:
        say(f"   solo en {'el recálculo' if k in keys_m else 'el CSV'}: {k}")
    same_rows = same_f = tot_f = 0
    shown = 0
    for k in sorted(keys_m & keys_t):
        a, b = mine[k], theirs[k]
        diff = [f for f in a if a[f] != b.get(f, "")]
        tot_f += len(a)
        same_f += len(a) - len(diff)
        same_rows += not diff
        if diff and shown < 15:
            shown += 1
            say(f"   DISTINTO {k}: " + ", ".join(f"{f} recálculo {a[f]!r} vs CSV {b.get(f, '')!r}" for f in diff))
    n_common = len(keys_m & keys_t)
    say(f"Filas iguales en todos los campos: {same_rows} de {n_common} | campos iguales {same_f:,} de {tot_f:,}")
    say(f"Ventanas de flujo recalculadas con el decodificador propio: {flows} | segundos de la ventana distintos del _segundos.csv: {sec_bad}")
    # ---- tablas que deciden, rehechas desde el recálculo, contra barrido_resumen.csv
    with open(sum_path, newline="", encoding="utf-8") as f:
        summ = {(r["bloque"], r["hipotesis"], r["contrato"]): r for r in csv.DictReader(f)}

    def kn(rows):
        res = [r for r in rows if r.get("desenlace") in ("GANA", "PIERDE")]
        return sum(1 for r in res if r["desenlace"] == "GANA"), len(res)

    tab_ok = True
    main_ev = [r for k, r in mine.items() if k[0] == "PRINCIPAL" and r["clase_300"] == "BARRIDO"]
    firm_ev = [r for k, r in mine.items() if k[0] == "FIRME"]
    for label, bloque, evs in (("BASE (0), principal", "PRINCIPAL", main_ev), ("BASE, vuelta firme", "SEC_FIRME", firm_ev)):
        parts = []
        for c in list(CONTRACTS) + ["TODOS"]:
            k, n = kn([r for r in evs if c == "TODOS" or r["contrato"] == c])
            s = summ[(bloque, "0", c)]
            okc = (str(k), str(n)) == (s["gana_a"], s["resueltos_a"])
            tab_ok = tab_ok and okc
            parts.append(f"{c[4:] if c != 'TODOS' else c} {k}/{n}{'' if okc else ' (CSV ' + s['gana_a'] + '/' + s['resueltos_a'] + ')'}")
        say(f"{label}: " + " | ".join(parts))
    parts = []
    for c in list(CONTRACTS) + ["TODOS"]:
        sub = [r for r in main_ev if c == "TODOS" or r["contrato"] == c]
        (ka, na), (kb, nb) = kn([r for r in sub if r["f1"] == "EN_CONTRA"]), kn([r for r in sub if r["f1"] == "SIN_ORDEN"])
        s = summ[("PRINCIPAL", "c", c)]
        okc = (str(ka), str(na), str(kb), str(nb)) == (s["gana_a"], s["resueltos_a"], s["gana_b"], s["resueltos_b"])
        tab_ok = tab_ok and okc
        parts.append(f"{c[4:] if c != 'TODOS' else c} {ka}/{na} contra {kb}/{nb}{'' if okc else ' (DISTINTO del CSV)'}")
    say("(c) F1 EN_CONTRA contra SIN_ORDEN, principal: " + " | ".join(parts))
    say(f"Tablas rehechas iguales a barrido_resumen.csv: {'sí' if tab_ok else 'NO'}")
    say(f"Control negativo (en el segundo de la perforación la vuelta se mira con cualquier precio, no con el cierre): cambia {neg_changed} "
        f"perforaciones-variante (tiene que ser > 0)")
    ok = keys_m == keys_t and same_rows == n_common and sec_bad == 0 and tab_ok and neg_changed > 0
    say("Resultado: " + ("COINCIDEN" if ok else "DIFERENCIAS"))
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
