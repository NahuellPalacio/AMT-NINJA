"""CONTRASTE H1: C# (src/H1Core.cs, el indicador MNQH1) contra Python (tools/fase_b.py, el backtest).

1) Días SINTÉTICOS al azar (semilla fija), mitad H1-v1 y mitad H1-v2, con minutos faltantes:
     python -I -X utf8 tools/h1_cruce.py --generar build/h1_cruce [--dias 1000] [--semilla 20261127]
     build/H1Check.exe build/h1_cruce
     python -I -X utf8 tools/h1_cruce.py --comparar build/h1_cruce
   Compara por día: U, sonda, colchón, resultado, lado, minuto del gatillo, entrada, stop, objetivo, riesgo, recompensa,
   minuto de la sonda y del rechazo. Exige al menos 20 señales por versión para que la prueba diga algo.
2) La gráfica real contra el backtest (días que el indicador registró completos y que la historia tiene COMPLETOS):
     python -I -X utf8 tools/h1_cruce.py --grafica evidencia/h1_grafica_<instrumento>.csv --historia evidencia/historia_niveles.csv --dir evidencia
"""
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402

# Notas de MNQH1.cs cuando el gráfico no tiene datos suficientes (no es un resultado de la regla)
CHART_DATA_NOTES = ("el día anterior no está cargado", "el día empezó a cargarse tarde")
COLS = ["id", "u", "sonda", "colchon", "resultado", "lado", "gatillo_m", "entrada", "stop", "objetivo", "riesgo", "recompensa", "sonda_m", "rechazo_m"]


def ny_of(m):
    return f"2026-01-05 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"


def m_of(ny):
    return int(ny[11:13]) * 60 + int(ny[14:16]) - (9 * 60 + 30)


def mk(m, o, h, l, c):
    b = fase_b.Bar()
    b.m, b.ny, b.o, b.h, b.l, b.c = m, ny_of(m), o, h, l, c
    b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"SINTETICO"}
    return b


def fmt_u(u):
    if u is None:
        return ""
    return str(int(u)) if float(u).is_integer() else f"{u:.1f}"


def gen_day(rng):
    rmax = rng.choice((24, 40, 80, 200))           # escala del día anterior variable: U chico, mediano y grande
    prev = [(m, 0, r, 0, r // 2) for m in range(390) if rng.random() >= 0.02 for r in [rng.randint(4, rmax)]]
    o0 = 100000
    vah, val, poc = o0 + rng.randint(40, 300), o0 - rng.randint(40, 300), o0 + rng.randint(-30, 30)
    sigma = rng.choice((20, 35, 50))
    c = o0 + rng.randint(-100, 100)
    mins = []
    for m in range(390):
        if rng.random() < 0.03:
            continue
        o = c
        c = o + int(round(rng.gauss(0, sigma)))
        c += int(round((poc - c) * 0.02))           # leve vuelta al POC para que haya rechazos
        mins.append((m, o, max(o, c) + rng.randint(0, sigma), min(o, c) - rng.randint(0, sigma), c))
    return prev, vah, val, poc, mins


def generate(out, n_days, seed):
    rng = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "dias.csv"), "w", newline="", encoding="utf-8") as fd, \
         open(os.path.join(out, "minutos.csv"), "w", newline="", encoding="utf-8") as fm, \
         open(os.path.join(out, "esperado.csv"), "w", newline="", encoding="utf-8") as fe:
        wd, wm, we = csv.writer(fd, lineterminator="\n"), csv.writer(fm, lineterminator="\n"), csv.writer(fe, lineterminator="\n")
        wd.writerow(["id", "version", "vah", "val", "poc"])
        wm.writerow(["id", "tipo", "m", "o", "h", "l", "c"])
        we.writerow(COLS)
        for i in range(n_days):
            version = "H1-v2" if i % 2 == 0 else "H1-v1"
            prev, vah, val, poc, mins = gen_day(rng)
            wd.writerow([i, version, vah, val, poc])
            for row in prev:
                wm.writerow([i, "P"] + list(row))
            for row in mins:
                wm.writerow([i, "D"] + list(row))
            prm = fase_b.params_for(version, [mk(*r) for r in prev])
            if prm is None:
                we.writerow([i, "", "", "", "sin_escala_de_referencia"] + [""] * 9)
                continue
            t, reason, _ = fase_b.simulate_day([mk(*r) for r in mins], vah, val, poc, prm[0], prm[1])
            u = fmt_u(prm[2]) if version == "H1-v2" else ""
            if t is None:
                we.writerow([i, u, prm[0], prm[1], reason] + [""] * 9)
            else:
                we.writerow([i, u, prm[0], prm[1], "operacion", t["side"], t["trig_bar"].m, t["entry"], t["stop"], t["target"], t["risk"], t["reward"],
                             m_of(t["probe_ny"]), m_of(t["rej_ny"])])
    print(f"h1_cruce: {n_days} días SINTÉTICOS generados (semilla {seed}) y evaluados con fase_b.py -> {out}")
    return 0


def compare(out):
    def load(name):
        with open(os.path.join(out, name), newline="", encoding="utf-8-sig") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("esperado.csv"), load("obtenido.csv")
    with open(os.path.join(out, "dias.csv"), newline="", encoding="utf-8-sig") as f:
        ver = {r["id"]: r["version"] for r in csv.DictReader(f)}
    diffs = []
    for k in sorted(set(exp) | set(got), key=int):
        a, b = exp.get(k), got.get(k)
        if a is None or b is None:
            diffs.append(f"día {k}: falta en {'C#' if b is None else 'Python'}")
            continue
        bad = [c for c in COLS if a[c] != b[c]]
        if bad:
            diffs.append(f"día {k} ({ver.get(k)}): " + "; ".join(f"{c} Python={a[c]} C#={b[c]}" for c in bad))
    sig = {v: sum(1 for k, r in exp.items() if r["resultado"] == "operacion" and ver[k] == v) for v in ("H1-v1", "H1-v2")}
    sides = {s: sum(1 for r in exp.values() if r["lado"] == s) for s in ("VENTA", "COMPRA")}
    reasons = {}
    for r in exp.values():
        reasons[r["resultado"]] = reasons.get(r["resultado"], 0) + 1
    print(f"Contraste H1 C# vs Python: {len(exp)} días SINTÉTICOS | señales v1 {sig['H1-v1']}, v2 {sig['H1-v2']} "
          f"(VENTA {sides['VENTA']}, COMPRA {sides['COMPRA']}) | resultados {dict(sorted(reasons.items()))}")
    if diffs:
        print(f"Resultado: {len(diffs)} DIFERENCIAS")
        for d in diffs[:15]:
            print("  " + d)
        return 1
    if min(sig.values()) < 20:
        print("Resultado: el generador dio menos de 20 señales en alguna versión; la prueba no alcanza")
        return 1
    print("Resultado: COINCIDE en todos los días y en todos los campos")
    return 0


def compare_chart(log_path, hist_path, ev_dir):
    _, days, trades, _ = fase_b.evaluate(hist_path, ev_dir, version="H1-v2")
    py_days = {d["fecha"]: d for d in days if "minutos_rth" in d}
    py_tr = {t["fecha"]: t for t in trades}
    px = lambda t: f"{t * fase_b.TICK:.2f}".rstrip("0").rstrip(".")
    with open(log_path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["dia_completo"] == "1" and r["fecha"] in py_days]
    if not rows:
        print("Gráfica vs backtest: no hay días completos en común todavía (la gráfica y la historia tienen que cubrir las mismas fechas).")
        return 0
    diffs, chart_short = [], []
    for r in list(rows):
        d = py_days[r["fecha"]]
        # La gráfica no tenía datos suficientes (motivos que escribe MNQH1.cs): no es una diferencia de cálculo, no se compara.
        if r["resultado"] == "sin_referencia" and r["nota"].startswith(CHART_DATA_NOTES) and d["motivo"] != "sin_referencia":
            chart_short.append(f"{r['fecha']} ({r['nota']})")
            rows.remove(r)
            continue
        ref = d["ref"]
        want = {"vah": px(fase_b.tk(ref["vah"])), "val": px(fase_b.tk(ref["val"])), "poc": px(fase_b.tk(ref["poc"])),
                "sonda_ticks": str(d["sonda_ticks"]), "colchon_ticks": str(d["colchon_ticks"]), "resultado": d["motivo"]}
        t = py_tr.get(r["fecha"])
        if t:
            want.update(lado=t["side"], gatillo_ny=t["trig_ny"][:16], entrada=px(t["entry"]), stop=px(t["stop"]), objetivo=px(t["target"]))
        bad = [k for k, v in want.items() if r.get(k, "") != v]
        if bad:
            diffs.append(f"{r['fecha']}: " + "; ".join(f"{k} backtest={want[k]} gráfica={r.get(k, '')}" for k in bad))
    print(f"Gráfica (MNQH1) vs backtest (fase_b H1-v2): {len(rows)} días completos en común, {sum(1 for r in rows if r['lado'])} con señal")
    if chart_short:
        print(f"No comparados (a la gráfica le faltaban datos; el backtest sí los tiene): {', '.join(chart_short)}")
    if diffs:
        print(f"Resultado: {len(diffs)} días con DIFERENCIAS")
        for x in diffs[:15]:
            print("  " + x)
        return 1
    print("Resultado: COINCIDE (niveles, escala, resultado y señales)")
    return 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "--generar":
        n, seed = 1000, 20261127
        if "--dias" in argv:
            n = int(argv[argv.index("--dias") + 1])
        if "--semilla" in argv:
            seed = int(argv[argv.index("--semilla") + 1])
        return generate(argv[2], n, seed)
    if len(argv) == 3 and argv[1] == "--comparar":
        return compare(argv[2])
    if len(argv) >= 3 and argv[1] == "--grafica":
        hist = argv[argv.index("--historia") + 1] if "--historia" in argv else None
        ev = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(argv[2])
        if not hist:
            print(__doc__); return 2
        return compare_chart(argv[2], hist, ev)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
