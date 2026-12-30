"""Verificación INDEPENDIENTE de las barras de 1 minuto (_minutos.csv) contra las operaciones de la misma captura (_trades.csv).

Reconstruye las barras desde las operaciones con la regla documentada (barra nueva cuando cambia el minuto UTC o la fuente;
operaciones con volumen <= 0 o precio fuera de la grilla no entran; flujo = compra/venta estricta y, si no clasificó, barrido)
y compara campo por campo. Solo se comparan las fuentes presentes en el archivo de operaciones (el indicador v0.5 escribe
el histórico de Tick Replay solo en minutos).

Uso:
  python -I -X utf8 tools/minutes_check.py <captura_trades.csv> <captura_minutos.csv> [--cerrada] [--report salida.txt]
Sin --cerrada (captura todavía abierta) se ignora la última barra de cada archivo.
"""
import csv
import sys
from datetime import datetime

TICK = 0.25


def tick(s):
    q = float(s) / TICK
    return int(round(q)) if abs(q - round(q)) < 1e-6 else None


def px(t):
    return f"{t * TICK:.2f}".rstrip("0").rstrip(".")


def bars_from_trades(path):
    out, cur, sources = [], None, set()
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {k: i for i, k in enumerate(h)}
        isw = ix.get("sweep")
        for row in r:
            if len(row) != len(h):
                continue
            src = row[ix["source"]]
            sources.add(src)
            vol = int(row[ix["volume"]])
            t = tick(row[ix["price"]])
            if vol <= 0 or t is None or t <= 0:
                continue
            utc = row[ix["utc"]]
            minute = utc[:16] + ":00Z"
            if cur is None or cur["minuto_utc"] != minute or cur["fuente"] != src:
                if cur is not None:
                    out.append(cur)
                cur = {"minuto_utc": minute, "fuente": src, "o": t, "h": t, "l": t, "c": t, "vol": 0, "n": 0,
                       "first": utc, "last": utc, "b": 0, "s": 0, "bs": 0, "ss": 0, "prof": {}}
            cur["h"] = max(cur["h"], t)
            cur["l"] = min(cur["l"], t)
            cur["c"] = t
            cur["vol"] += vol
            cur["n"] += 1
            cur["first"] = min(cur["first"], utc)   # ISO de ancho fijo: el orden de texto es el orden temporal
            cur["last"] = max(cur["last"], utc)
            cur["prof"][t] = cur["prof"].get(t, 0) + vol
            side = row[ix["side"]]
            sweep = row[isw] if isw is not None else "NONE"
            if side == "BUY_AT_ASK":
                cur["b"] += vol
            elif side == "SELL_AT_BID":
                cur["s"] += vol
            elif sweep == "BUY_SWEEP":
                cur["bs"] += vol
            elif sweep == "SELL_SWEEP":
                cur["ss"] += vol
    if cur is not None:
        out.append(cur)
    return out, sources


def expected_row(b):
    return {
        "minuto_utc": b["minuto_utc"], "fuente": b["fuente"],
        "apertura": px(b["o"]), "maximo": px(b["h"]), "minimo": px(b["l"]), "cierre": px(b["c"]),
        "volumen": str(b["vol"]), "operaciones": str(b["n"]), "primera_utc": b["first"], "ultima_utc": b["last"],
        "compra_estricta": str(b["b"]), "venta_estricta": str(b["s"]), "barrido_compra": str(b["bs"]), "barrido_venta": str(b["ss"]),
        "perfil": " ".join(f"{px(t)}:{v}" for t, v in sorted(b["prof"].items())),
    }


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    trades, minutes = argv[1], argv[2]
    closed = "--cerrada" in argv
    report = argv[argv.index("--report") + 1] if "--report" in argv else None
    lines = []

    def say(s=""):
        lines.append(s)
        print(s)

    mine, sources = bars_from_trades(trades)
    with open(minutes, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        h = next(r)
        theirs = [dict(zip(h, row)) for row in r if len(row) == len(h)]
    theirs_all = len(theirs)
    theirs = [t for t in theirs if t["fuente"] in sources]
    if not closed:
        mine, theirs = mine[:-1], theirs[:-1]
    n = min(len(mine), len(theirs))
    if not closed:
        mine, theirs = mine[:n], theirs[:n]
    problems = []
    if len(mine) != len(theirs):
        problems.append(f"cantidad de barras distinta: desde operaciones {len(mine)} vs archivo {len(theirs)}")
    diffs = 0
    for a, b in zip(mine, theirs):
        e = expected_row(a)
        for k, v in e.items():
            if b.get(k) != v:
                diffs += 1
                if len(problems) < 30:
                    problems.append(f"{a['minuto_utc']} {a['fuente']}: {k} esperado={v[:60]} archivo={b.get(k, '')[:60]}")
                break
    vol_m = sum(int(x["volumen"]) for x in theirs)
    say(f"Operaciones: {trades}")
    say(f"Minutos:     {minutes}")
    say(f"Fuentes en operaciones: {'+'.join(sorted(sources))} | barras en archivo: {theirs_all} (comparables: {len(theirs)}) | "
        f"barras reconstruidas: {len(mine)} | volumen comparado: {vol_m} | barras distintas: {diffs}")
    say("Resultado: " + ("COINCIDEN" if not problems else "DIFERENCIAS"))
    for p in problems:
        say("  - " + p)
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"minutes_check.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
