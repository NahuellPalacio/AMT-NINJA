"""CONTRASTE DEL MAPA: nodos HVN/LVN en C# (src/MapaCore.cs, el indicador MNQMapa) contra Python (tools/volumen_amt.py, VOL-v1).

  python -I -X utf8 tools/mapa_cruce.py --generar build/mapa_cruce [--perfiles 300] [--semilla 20261127]
                                        [--historia evidencia/historia_niveles.csv --dir evidencia]
  build/MapaCheck.exe build/mapa_cruce
  python -I -X utf8 tools/mapa_cruce.py --comparar build/mapa_cruce

--generar crea perfiles SINTÉTICOS al azar (rangos de 60 a 1.500 puntos, 1 a 4 concentraciones, huecos y picos) y calcula los
nodos esperados con volumen_amt.find_nodes. Con --historia agrega además los perfiles RTH REALES de las sesiones COMPLETAS
(sirven de control con datos reales; no se usan en "probar"). --comparar exige coincidencia exacta de ancho, HVN, LVN y neutros.

Desde MNQMapa 0.4.0 contrasta además las FILAS DEL PERFIL que se dibuja (ProfileRows en src/MapaCore.cs): filas de alto fijo
alineadas a múltiplos absolutos, la fila con más volumen (el POC que se dibuja; empate: la más cercana al centro, después la más
baja), el área de valor por filas del 70 % y las mismas filas agrupadas. El cálculo de acá es propio (diccionarios), no una copia
del C#. El alto de fila y el agrupado de cada perfil salen de su número de orden (ROW_TICKS y MULTS, iguales en MapaCheck.cs).
  python -I -X utf8 tools/mapa_cruce.py --comparar build/mapa_cruce --negativo-filas
      control negativo: corre en una fila el POC esperado del primer perfil; tiene que dar exactamente 1 diferencia.
"""
import csv
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import volumen_amt  # noqa: E402


def synthetic(rng):
    span = rng.choice((240, 400, 800, 1600, 2600, 4400, 6000)) + rng.randint(0, 199)     # ticks
    low = rng.randint(80000, 120000)
    base = rng.choice((0, 5, 40))
    peaks = [(rng.uniform(0, span), rng.uniform(0.03, 0.15) * span, rng.uniform(200, 3000)) for _ in range(rng.randint(1, 4))]
    vol = []
    for i in range(span + 1):
        v = base + sum(a * math.exp(-0.5 * ((i - c) / s) ** 2) for c, s, a in peaks)
        v *= rng.uniform(0.6, 1.4)
        if rng.random() < 0.03:
            v = 0
        if rng.random() < 0.01:
            v *= rng.uniform(3, 8)
        vol.append(int(v))
    vol[0] = max(vol[0], 1)
    vol[-1] = max(vol[-1], 1)
    return low, vol


ROW_TICKS = (20, 8, 4, 40, 1)
MULTS = (1, 2, 4, 10)
MOD = 1000000007


def rows_of(low, vol, row_ticks):
    """Filas alineadas a múltiplos absolutos de row_ticks: (índice de la primera fila, volúmenes)."""
    d = {}
    for i, v in enumerate(vol):
        k = (low + i) // row_ticks
        d[k] = d.get(k, 0) + v
    first, last = low // row_ticks, (low + len(vol) - 1) // row_ticks
    return first, [d.get(k, 0) for k in range(first, last + 1)]


def poc_row(arr):
    """Fila con más volumen; empate: la más cercana al centro del rango de filas; si persiste, la más baja."""
    n = len(arr)
    return min(range(n), key=lambda i: (-arr[i], abs(2 * i - (n - 1)), i))


def value_area_rows(arr, poc, pct=70):
    lo = hi = poc
    va, tot = arr[poc], sum(arr)
    while va * 100 < pct * tot:
        can_up, can_dn = hi < len(arr) - 1, lo > 0
        if not can_up and not can_dn:
            break
        up = arr[hi + 1] if can_up else -1
        dn = arr[lo - 1] if can_dn else -1
        if up > dn:
            hi += 1
            va += up
        elif dn > up:
            lo -= 1
            va += dn
        else:
            hi += 1
            lo -= 1
            va += up + dn
    return lo, hi


def checksum(arr):
    return sum((i + 1) * v for i, v in enumerate(arr)) % MOD


def expected_rows(order, low, vol):
    """Lo que tiene que escribir MapaCheck en obtenido_filas.csv para el perfil número 'order' (desde 0)."""
    rt, mult = ROW_TICKS[order % len(ROW_TICKS)], MULTS[order % len(MULTS)]
    first, arr = rows_of(low, vol, rt)
    poc = poc_row(arr)
    lo, hi = value_area_rows(arr, poc)
    gfirst, garr = rows_of(low, vol, rt * mult)          # agrupar de a mult = filas de rt * mult ticks
    gpoc = poc_row(garr)
    return [rt, mult, first, len(arr), max(arr), sum(arr), (first + poc) * rt, (first + lo) * rt, (first + hi) * rt + rt - 1, checksum(arr),
            gfirst, len(garr), max(garr), (gfirst + gpoc) * rt * mult, checksum(garr)]


ROW_COLS = ("fila_ticks", "mult", "primera", "filas", "max", "total", "poc_bajo", "va_bajo", "va_alto", "suma", "g_primera", "g_filas", "g_max", "g_poc_bajo", "g_suma")


def expected(low, vol):
    prof = {low + i: v for i, v in enumerate(vol) if v > 0}
    nd = volumen_amt.find_nodes(prof)
    return nd["width"], nd["HVN"], nd["LVN"], nd["NEUTRO"]


def generate(out, n, seed, hist_path, ev_dir):
    rng = random.Random(seed)
    items = [("S%d" % i,) + synthetic(rng) for i in range(n)]
    real = 0
    if hist_path:
        with open(hist_path, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["perfil"] == "RTH" and r["estado"] == "COMPLETO"]
        files = {}
        for r in rows:
            files.setdefault(r["minutos"], set()).add(r["trade_date"])
        for fname, ds in files.items():
            for d, prof in sorted(volumen_amt.load_profiles(os.path.join(ev_dir, fname), ds).items()):
                if not prof:
                    continue
                lo, hi = min(prof), max(prof)
                items.append(("R" + d, lo, [prof.get(t, 0) for t in range(lo, hi + 1)]))
                real += 1
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "perfiles.csv"), "w", newline="", encoding="utf-8") as fp, \
         open(os.path.join(out, "esperado.csv"), "w", newline="", encoding="utf-8") as fe, \
         open(os.path.join(out, "esperado_filas.csv"), "w", newline="", encoding="utf-8") as fr:
        fp.write("id,low,volumenes\n")
        fe.write("id,ancho,hvn,lvn,neutro\n")
        fr.write("id," + ",".join(ROW_COLS) + "\n")
        for order, (pid, low, vol) in enumerate(items):
            fp.write(f"{pid},{low},{' '.join(map(str, vol))}\n")
            w, hvn, lvn, neu = expected(low, vol)
            fe.write(f"{pid},{w},{' '.join(map(str, hvn))},{' '.join(map(str, lvn))},{' '.join(map(str, neu))}\n")
            fr.write(pid + "," + ",".join(map(str, expected_rows(order, low, vol))) + "\n")
    print(f"mapa_cruce: {n} perfiles SINTÉTICOS (semilla {seed})" + (f" + {real} perfiles RTH REALES" if hist_path else "")
          + f" evaluados con volumen_amt.find_nodes -> {out}")
    return 0


def compare(out, negative_rows=False):
    def load(name):
        with open(os.path.join(out, name), newline="", encoding="utf-8-sig") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("esperado.csv"), load("obtenido.csv")
    diffs = []
    # Filas del perfil que se dibuja (MNQMapa 0.4.0)
    rexp, rgot = load("esperado_filas.csv"), load("obtenido_filas.csv")
    if negative_rows:
        k0 = sorted(rexp)[0]
        rexp[k0]["poc_bajo"] = str(int(rexp[k0]["poc_bajo"]) + int(rexp[k0]["fila_ticks"]))
    moved = 0
    for k in sorted(set(rexp) | set(rgot)):
        a, b = rexp.get(k), rgot.get(k)
        if a is None or b is None:
            diffs.append(f"filas del perfil {k}: falta en {'C#' if b is None else 'Python'}")
            continue
        bad = [c for c in ROW_COLS if a[c] != b[c]]
        if bad:
            diffs.append(f"filas del perfil {k}: " + "; ".join(f"{c} Python={a[c]} C#={b[c]}" for c in bad))
        g_height = int(a["fila_ticks"]) * int(a["mult"])
        if not int(a["g_poc_bajo"]) <= int(a["poc_bajo"]) < int(a["g_poc_bajo"]) + g_height:
            moved += 1                                    # la fila agrupada más larga no contiene a la fila del POC (dato, no una falla)
    print(f"Contraste de las filas del perfil C# vs Python: {len(rexp)} perfiles | altos de fila {sorted({int(r['fila_ticks']) for r in rexp.values()})} ticks, "
          f"agrupados de a {sorted({int(r['mult']) for r in rexp.values()})} | filas: {sum(int(r['filas']) for r in rexp.values())} | "
          f"perfiles donde la fila agrupada más larga no contiene al POC por fila: {moved}")
    for k in sorted(set(exp) | set(got)):
        a, b = exp.get(k), got.get(k)
        if a is None or b is None:
            diffs.append(f"perfil {k}: falta en {'C#' if b is None else 'Python'}")
            continue
        bad = [c for c in ("ancho", "hvn", "lvn", "neutro") if a[c] != b[c]]
        if bad:
            diffs.append(f"perfil {k}: " + "; ".join(f"{c} Python=[{a[c]}] C#=[{b[c]}]" for c in bad))
    cnt = lambda c: sum(len(r[c].split()) for r in exp.values())
    real = sum(1 for k in exp if k.startswith("R"))
    print(f"Contraste de nodos C# vs Python: {len(exp)} perfiles ({real} reales) | HVN {cnt('hvn')}, LVN {cnt('lvn')}, neutros {cnt('neutro')} | "
          f"anchos de tramo: {sorted({int(r['ancho']) for r in exp.values()})[0]} a {sorted({int(r['ancho']) for r in exp.values()})[-1]} ticks")
    if diffs:
        print(f"Resultado: {len(diffs)} DIFERENCIAS")
        for d in diffs[:10]:
            print("  " + d[:400])
        return 1
    if cnt("hvn") < 100 or cnt("lvn") < 30:
        print("Resultado: el generador dio muy pocos nodos; la prueba no alcanza")
        return 1
    if len(rexp) != len(exp) or len(rexp) < 100:
        print("Resultado: faltan filas del perfil para contrastar; la prueba no alcanza")
        return 1
    print("Resultado: COINCIDE en todos los perfiles (ancho, HVN, LVN, neutros y filas del perfil: POC por fila, área de valor por filas y agrupado)")
    return 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "--generar":
        opt = lambda name, default: argv[argv.index(name) + 1] if name in argv else default
        return generate(argv[2], int(opt("--perfiles", 300)), int(opt("--semilla", 20261127)), opt("--historia", None), opt("--dir", None))
    if len(argv) in (3, 4) and argv[1] == "--comparar" and (len(argv) == 3 or argv[3] == "--negativo-filas"):
        return compare(argv[2], len(argv) == 4)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
