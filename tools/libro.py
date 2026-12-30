"""Libro de órdenes (profundidad de mercado) registrado en vivo por MNQBigTrades: ¿qué entrega el proveedor?

MNQBigTrades (0.2.2 o posterior) guarda una foto por segundo en evidencia\\bigtrades_libro_<instrumento>_<fecha>.csv:
niveles de cada lado, hasta 10 niveles por lado (precio:contratos, del mejor precio hacia afuera) y la mayor orden en
espera vista en ese segundo. Este informe mide, sin dibujar nada:
  - cuántos niveles llegan por lado y hasta qué distancia del precio;
  - de qué tamaño son las órdenes que esperan en cada nivel;
  - cuántas órdenes "grandes" hay con distintos umbrales, y cuánto duran en el mismo precio.
No es una medida de resultado. Solo lectura.

Uso (python -I -X utf8):
  libro.py --autoprueba
  libro.py --informe <bigtrades_libro_*.csv> [<otro.csv> ...] [--report <txt>]
"""
import collections
import csv
import os
import sys
from datetime import datetime

TICK = 0.25
SIZES = (20, 50, 100, 200, 500)


def parse_levels(text):
    """'26000.25:3|26000:12' -> [(precio en ticks, contratos), ...]"""
    out = []
    if text:
        for part in text.split("|"):
            px, _, vol = part.partition(":")
            out.append((round(float(px) / TICK), int(vol)))
    return out


def load(paths):
    rows = []
    for path in paths:
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    rows.append(dict(t=datetime.strptime(r["nt_time"][:19], "%Y-%m-%dT%H:%M:%S"), utc=r["utc"], nb=int(r["niveles_bid"]), na=int(r["niveles_ask"]),
                                     pb=int(r["pico_bid_contratos"] or 0), pa=int(r["pico_ask_contratos"] or 0),
                                     pbx=round(float(r["pico_bid_precio"]) / TICK) if r["pico_bid_precio"] else None,
                                     pax=round(float(r["pico_ask_precio"]) / TICK) if r["pico_ask_precio"] else None,
                                     bids=parse_levels(r["bids"]), asks=parse_levels(r["asks"])))
                except (KeyError, ValueError):
                    continue          # fila cortada (el archivo se está escribiendo)
    rows.sort(key=lambda r: r["t"])
    return rows


def pct(sorted_vals, q):
    if not sorted_vals:
        return 0
    return sorted_vals[min(len(sorted_vals) - 1, int(q * len(sorted_vals)))]


def runs(rows, threshold):
    """Órdenes en espera de 'threshold' contratos o más: tramos de fotos seguidas (a 2 s como mucho) con ese tamaño en el mismo
    precio y lado. Devuelve [(lado, precio en ticks, primera foto, última foto, tamaño máximo, fotos)]."""
    open_runs, out = {}, []
    for r in rows:
        seen = set()
        for side, levels in (("BID", r["bids"]), ("ASK", r["asks"])):
            for px, vol in levels:
                if vol >= threshold:
                    k = (side, px)
                    seen.add(k)
                    x = open_runs.get(k)
                    if x is not None and (r["t"] - x[3]).total_seconds() <= 2:
                        x[3] = r["t"]
                        x[4] = max(x[4], vol)
                        x[5] += 1
                    else:
                        if x is not None:
                            out.append(tuple(x))
                        open_runs[k] = [side, px, r["t"], r["t"], vol, 1]
        for k in [k for k, x in open_runs.items() if k not in seen and (r["t"] - x[3]).total_seconds() > 2]:
            out.append(tuple(open_runs.pop(k)))
    out.extend(tuple(x) for x in open_runs.values())
    return out


def report(paths, report_path=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    rows = load(paths)
    say(f"LIBRO DE ÓRDENES EN VIVO (profundidad de mercado)   libro.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    for p in paths:
        say(f"   {p}")
    if len(rows) < 30:
        say(f"   Solo {len(rows)} fotos: hace falta más tiempo en vivo.")
        say("Resultado: SIN DATOS SUFICIENTES")
        return 1
    span = (rows[-1]["t"] - rows[0]["t"]).total_seconds()
    say(f"   {len(rows):,} fotos (una por segundo con actividad en el libro) de {rows[0]['t']:%d/%m %H:%M:%S} a {rows[-1]['t']:%d/%m %H:%M:%S}, hora de NinjaTrader "
        f"({span / 60:.0f} minutos; {100.0 * len(rows) / max(1, span + 1):.0f} % de los segundos)")
    say()
    say("1) Cuántos niveles llegan por lado")
    nb, na = collections.Counter(r["nb"] for r in rows), collections.Counter(r["na"] for r in rows)
    say("   niveles de compra (bid): " + ", ".join(f"{k} niveles {100.0 * v / len(rows):.0f} %" for k, v in sorted(nb.items(), reverse=True)[:4]))
    say("   niveles de venta (ask):  " + ", ".join(f"{k} niveles {100.0 * v / len(rows):.0f} %" for k, v in sorted(na.items(), reverse=True)[:4]))
    reach_b = sorted(r["bids"][0][0] - r["bids"][-1][0] for r in rows if len(r["bids"]) >= 2)
    reach_a = sorted(r["asks"][-1][0] - r["asks"][0][0] for r in rows if len(r["asks"]) >= 2)
    spread = sorted(r["asks"][0][0] - r["bids"][0][0] for r in rows if r["bids"] and r["asks"])
    say(f"   Distancia del mejor precio al último nivel que llega: compra mediana {pct(reach_b, 0.5)} ticks (máx {reach_b[-1] if reach_b else 0}), "
        f"venta mediana {pct(reach_a, 0.5)} ticks (máx {reach_a[-1] if reach_a else 0}). Spread mediano {pct(spread, 0.5)} ticks.")
    say("   Lo que esté más lejos que eso no se ve: el proveedor no lo entrega.")
    say()
    say("2) Tamaño de las órdenes en espera, por nivel (contratos; mediana / percentil 90 / percentil 99 / máximo)")
    for side, key in (("compra", "bids"), ("venta", "asks")):
        for k in range(10):
            v = sorted(r[key][k][1] for r in rows if len(r[key]) > k)
            if not v:
                continue
            say(f"   {side} nivel {k + 1:>2}: {pct(v, 0.5):>4} / {pct(v, 0.9):>4} / {pct(v, 0.99):>5} / {v[-1]:>6}")
    allv = sorted(vol for r in rows for lv in (r["bids"], r["asks"]) for _, vol in lv)
    say(f"   Todos los niveles juntos: mediana {pct(allv, 0.5)}, percentil 90 {pct(allv, 0.9)}, percentil 99 {pct(allv, 0.99)}, percentil 99,9 {pct(allv, 0.999)}, máximo {allv[-1]}")
    say()
    say("3) Órdenes grandes en espera: cuántas hubo con cada umbral y cuánto duraron en el mismo precio")
    say("   (orden = tramo de fotos seguidas con ese tamaño o más en el mismo precio y lado; duración en segundos)")
    hours = max(span / 3600.0, 1e-9)
    for T in SIZES:
        rr = runs(rows, T)
        if not rr:
            say(f"   >= {T:>3}: ninguna")
            continue
        dur = sorted((x[3] - x[2]).total_seconds() + 1 for x in rr)
        long_ = sum(1 for d in dur if d >= 10)
        say(f"   >= {T:>3}: {len(rr):>5} ({len(rr) / hours:.0f} por hora) · duración mediana {pct(dur, 0.5):.0f} s, percentil 90 {pct(dur, 0.9):.0f} s, máxima {dur[-1]:.0f} s · "
            f"de 10 s o más: {long_} ({long_ / hours:.1f} por hora) · compra {sum(1 for x in rr if x[0] == 'BID')}, venta {sum(1 for x in rr if x[0] == 'ASK')}")
    say()
    pk = sorted((max(r["pb"], r["pa"]) for r in rows))
    say(f"4) Mayor orden vista dentro de cada segundo (aunque dure menos que la foto): mediana {pct(pk, 0.5)}, percentil 90 {pct(pk, 0.9)}, percentil 99 {pct(pk, 0.99)}, máximo {pk[-1]}")
    big = sorted(runs(rows, pct(allv, 0.999) or 1), key=lambda x: -x[4])[:12]
    say()
    say("5) Las 12 mayores órdenes en espera")
    for x in big:
        say(f"   {x[2]:%d/%m %H:%M:%S} {'compra' if x[0] == 'BID' else 'venta '} {x[4]:>5} contratos en {x[1] * TICK:.2f} · {(x[3] - x[2]).total_seconds() + 1:.0f} s en {x[5]} fotos")
    say()
    say("Resultado: MEDIDO")
    if report_path:
        os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0


def self_test():
    fails, done = [], [0]

    def check(cond, name):
        done[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    check(parse_levels("26000.25:3|26000:12") == [(104001, 3), (104000, 12)] and parse_levels("") == [], "niveles: precio:contratos separados por |")
    t = lambda s: datetime(2026, 11, 30, 16, 0, s)
    mk = lambda s, bids, asks: dict(t=t(s), nb=len(bids), na=len(asks), pb=0, pa=0, pbx=None, pax=None, bids=bids, asks=asks)
    rows = [mk(0, [(100, 5), (99, 60)], [(101, 4)]), mk(1, [(100, 5), (99, 80)], [(101, 4)]), mk(2, [(100, 70), (99, 3)], [(101, 55)]),
            mk(9, [(100, 5), (99, 60)], [(101, 4)])]
    r50 = sorted(runs(rows, 50))
    check(len(r50) == 4, "órdenes >= 50: cuatro tramos (99 dos veces, separado por más de 2 s; 100 y 101 una vez)")
    first99 = [x for x in r50 if x[1] == 99 and x[2] == t(0)][0]
    check(first99[3] == t(1) and first99[4] == 80 and first99[5] == 2 and first99[0] == "BID", "tramo: mismas fotos seguidas en el mismo precio, con su tamaño máximo")
    check(len(runs(rows, 75)) == 1 and runs(rows, 500) == [], "umbral más alto: menos órdenes")
    check(pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.5) == 6 and pct([], 0.5) == 0, "percentil")
    print(f"libro.py autoprueba: {done[0] - len(fails)} ok, {len(fails)} fallas")
    return 1 if fails else 0


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--informe" in argv:
        i = argv.index("--informe")
        paths = [a for a in argv[i + 1:] if not a.startswith("--")]
        rep = argv[argv.index("--report") + 1] if "--report" in argv else None
        paths = [a for a in paths if a != rep]
        return report(paths, rep)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
