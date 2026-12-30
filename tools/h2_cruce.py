"""CONTRASTE H2: C# (src/H2Core.cs, el indicador MNQH2) contra Python (tools/setups.py h2_day, el backtest).

1) Días SINTÉTICOS al azar (semilla fija), con tramos de tendencia para que haya aceptaciones y retrocesos, y minutos faltantes:
     python -I -X utf8 tools/h2_cruce.py --generar build/h2_cruce [--dias 1000] [--semilla 20261129]
     build/H2Check.exe build/h2_cruce
     python -I -X utf8 tools/h2_cruce.py --comparar build/h2_cruce
   Compara por día: U, distancias (episodio, entrada, stop), resultado, lado, minuto de la ejecución y de la aceptación,
   entrada, stop, objetivo, riesgo y recompensa. Exige al menos 20 señales de cada lado para que la prueba diga algo.
2) La gráfica real contra el backtest (días que el indicador registró completos y que la historia tiene COMPLETOS):
     python -I -X utf8 tools/h2_cruce.py --grafica evidencia/h2_grafica_<instrumento>.csv --historia evidencia/historia_niveles.csv --dir evidencia
"""
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402
import setups  # noqa: E402
from h1_cruce import CHART_DATA_NOTES, fmt_u, m_of, mk  # noqa: E402

COLS = ["id", "u", "episodio", "entrada_off", "stop_off", "resultado", "lado", "entrada_m", "entrada", "stop", "objetivo", "riesgo",
        "recompensa", "aceptacion_m"]


def gen_day(rng):
    rmax = rng.choice((24, 40, 80, 200))           # escala del día anterior variable: U chico, mediano y grande
    prev = [(m, 0, r, 0, r // 2) for m in range(390) if rng.random() >= 0.02 for r in [rng.randint(4, rmax)]]
    u = sorted(x[2] for x in prev)[len(prev) // 2] if prev else 10
    o0 = 100000
    vah, val = o0 + rng.randint(2, 30) * u, o0 - rng.randint(2, 30) * u      # valor angosto (muchas salidas) o ancho (pocas)
    sigma = max(2, int(u * rng.choice((0.25, 0.4, 0.7, 1.0))))
    c = o0 + rng.randint(-2 * u, 2 * u)
    mins, drift, left = [], 0.0, 0
    for m in range(390):
        if left <= 0:                               # tramos de tendencia, de calma y de vuelta al valor
            kind = rng.random()
            left = rng.randint(15, 90)
            if kind < 0.45:
                drift = rng.choice((-1, 1)) * sigma * rng.uniform(0.15, 0.6)
            elif kind < 0.75:
                edge = vah if c > vah else (val if c < val else c)
                drift = (edge - c) / max(left, 1)
            else:
                drift = 0.0
        left -= 1
        if rng.random() < 0.03:
            continue
        o = c
        c = o + int(round(drift + rng.gauss(0, sigma)))
        mins.append((m, o, max(o, c) + rng.randint(0, sigma), min(o, c) - rng.randint(0, sigma), c))
    return prev, vah, val, mins


def generate(out, n_days, seed):
    rng = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "dias.csv"), "w", newline="", encoding="utf-8") as fd, \
         open(os.path.join(out, "minutos.csv"), "w", newline="", encoding="utf-8") as fm, \
         open(os.path.join(out, "esperado.csv"), "w", newline="", encoding="utf-8") as fe:
        wd, wm, we = csv.writer(fd, lineterminator="\n"), csv.writer(fm, lineterminator="\n"), csv.writer(fe, lineterminator="\n")
        wd.writerow(["id", "vah", "val"])
        wm.writerow(["id", "tipo", "m", "o", "h", "l", "c"])
        we.writerow(COLS)
        for i in range(n_days):
            prev, vah, val, mins = gen_day(rng)
            wd.writerow([i, vah, val])
            for row in prev:
                wm.writerow([i, "P"] + list(row))
            for row in mins:
                wm.writerow([i, "D"] + list(row))
            u = fase_b.unit_ticks([mk(*r) for r in prev])
            if u is None:
                we.writerow([i, "", "", "", "", "sin_escala_de_referencia"] + [""] * 8)
                continue
            dist = [fase_b.scaled(u, setups.H2_PROBE_U), fase_b.scaled(u, setups.H2_ENTRY_U), fase_b.scaled(u, setups.H2_STOP_U)]
            s, reason = setups.h2_day([mk(*r) for r in mins], vah, val, u)
            if s is None:
                we.writerow([i, fmt_u(u)] + dist + [reason] + [""] * 8)
            else:
                acc = m_of(s["note"].split("aceptación ", 1)[1])
                we.writerow([i, fmt_u(u)] + dist + ["operacion", s["side"], s["entry_m"], s["entry"], s["stop"], s["target"], s["risk"],
                                                    s["reward"], acc])
    print(f"h2_cruce: {n_days} días SINTÉTICOS generados (semilla {seed}) y evaluados con setups.py -> {out}")
    return 0


def compare(out):
    def load(name):
        with open(os.path.join(out, name), newline="", encoding="utf-8-sig") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("esperado.csv"), load("obtenido.csv")
    diffs = []
    for k in sorted(set(exp) | set(got), key=int):
        a, b = exp.get(k), got.get(k)
        if a is None or b is None:
            diffs.append(f"día {k}: falta en {'C#' if b is None else 'Python'}")
            continue
        bad = [c for c in COLS if a[c] != b[c]]
        if bad:
            diffs.append(f"día {k}: " + "; ".join(f"{c} Python={a[c]} C#={b[c]}" for c in bad))
    sides = {s: sum(1 for r in exp.values() if r["lado"] == s) for s in ("VENTA", "COMPRA")}
    reasons = {}
    for r in exp.values():
        reasons[r["resultado"]] = reasons.get(r["resultado"], 0) + 1
    print(f"Contraste H2 C# vs Python: {len(exp)} días SINTÉTICOS | señales VENTA {sides['VENTA']}, COMPRA {sides['COMPRA']} "
          f"| resultados {dict(sorted(reasons.items()))}")
    if diffs:
        print(f"Resultado: {len(diffs)} DIFERENCIAS")
        for d in diffs[:15]:
            print("  " + d)
        return 1
    if min(sides.values()) < 20 or min(reasons.get(x, 0) for x in ("sin_episodio", "sin_aceptacion", "sin_retroceso_al_borde")) < 20:
        print("Resultado: el generador dio menos de 20 casos de algún lado o resultado; la prueba no alcanza")
        return 1
    print("Resultado: COINCIDE en todos los días y en todos los campos")
    return 0


def compare_chart(log_path, hist_path, ev_dir, contract=None):
    """contract (por ejemplo MNQ_DEC26): solo se comparan los días que la historia tiene de ESE contrato. Sin esto, una gráfica de
    otro contrato (MNQ 06-26) se compararía con el contrato principal de la historia en la misma fecha: otros precios."""
    days, sigs = setups.evaluate(hist_path, ev_dir, "H2-v1")
    py_days = {d["fecha"]: d for d in days if "minutos_rth" in d and (contract is None or (d["ref"].get("contrato") or "") == contract)}
    py_sig = {s["fecha"]: s for s in sigs}
    px = lambda t: f"{t * fase_b.TICK:.2f}".rstrip("0").rstrip(".")
    with open(log_path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["dia_completo"] == "1" and r["fecha"] in py_days]
    if not rows:
        print("Gráfica vs backtest: no hay días completos en común todavía (la gráfica y la historia tienen que cubrir las mismas fechas"
              + (f" del contrato {contract}" if contract else "") + ").")
        return 0
    diffs, chart_short = [], []
    for r in list(rows):
        d = py_days[r["fecha"]]
        # La gráfica no tenía datos suficientes (motivos que escribe MNQH2.cs): no es una diferencia de cálculo, no se compara.
        if r["resultado"] == "sin_referencia" and r["nota"].startswith(CHART_DATA_NOTES) and d["motivo"] != "sin_referencia":
            chart_short.append(f"{r['fecha']} ({r['nota']})")
            rows.remove(r)
            continue
        ref = d["ref"]
        want = {"vah": px(fase_b.tk(ref["vah"])), "val": px(fase_b.tk(ref["val"])), "resultado": d["motivo"]}
        s = py_sig.get(r["fecha"])
        if s:
            want.update(lado=s["side"], entrada_ny=s["entry_ny"][:16], entrada=px(s["entry"]), stop=px(s["stop"]), objetivo=px(s["target"]))
        bad = [k for k, v in want.items() if r.get(k, "") != v]
        if bad:
            diffs.append(f"{r['fecha']}: " + "; ".join(f"{k} backtest={want[k]} gráfica={r.get(k, '')}" for k in bad))
    print(f"Gráfica (MNQH2) vs backtest (setups H2-v1): {len(rows)} días completos en común, {sum(1 for r in rows if r['lado'])} con señal")
    if chart_short:
        print(f"No comparados (a la gráfica le faltaban datos; el backtest sí los tiene): {', '.join(chart_short)}")
    if diffs:
        print(f"Resultado: {len(diffs)} días con DIFERENCIAS")
        for x in diffs[:15]:
            print("  " + x)
        return 1
    print("Resultado: COINCIDE (niveles, resultado y señales)")
    return 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "--generar":
        n, seed = 1000, 20261129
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
        contract = argv[argv.index("--contrato") + 1] if "--contrato" in argv else None
        return compare_chart(argv[2], hist, ev, contract)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
