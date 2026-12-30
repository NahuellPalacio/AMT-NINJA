"""Consolida los niveles AMT de varias capturas en una sola tabla por fecha operativa (evidencia\\historia_niveles.csv).

Cada captura aporta un archivo de niveles (C#) y su archivo de barras de 1 minuto. Solo entran capturas cuya verificación
independiente pasó (lo decide mnq.ps1 historia). Para cada (fecha operativa, perfil) se elige UNA captura:
  1) mejor estado: COMPLETO > ESPECIAL > INCOMPLETO;  2) sin histórico (vivo o Market Replay);  3) más volumen;
  4) la captura más reciente.
Nunca se suman capturas entre sí (duplicaría operaciones).

Barras de 1 segundo (columna 'segundos'): para cada fecha se anota el archivo de segundos verificado de una captura cuyos
niveles de esa fecha son IGUALES a los de la captura elegida (todos los campos comparados); si hay varias, la más reciente.

Uso:
  python -I -X utf8 tools/historia.py --entrada <niveles.csv> <minutos.csv> <0|1 verificado> [--entrada ...]
                                      [--segundos <niveles.csv> <segundos.csv> ...] --salida <historia_niveles.csv> [--report historia.txt]
"""
import csv
import os
import sys
from datetime import date, datetime, timedelta

RANK = {"COMPLETO": 0, "ESPECIAL": 1, "INCOMPLETO": 2}
CROSS_FIELDS = ("operaciones", "volumen", "maximo", "minimo", "poc", "vah", "val", "vwap")


def capture_name(levels_path):
    base = os.path.basename(levels_path)
    for suffix in ("_niveles_nt.csv", "_niveles.csv"):
        if base.endswith(suffix):
            return base[: -len(suffix)]
    return base


def contract_of(capture):
    """'20261128T183901Z_MNQ_DEC26_146bd980' -> 'MNQ_DEC26' (instrumento con el que se hizo la captura)."""
    parts = capture.split("_")
    return "_".join(parts[1:-1]) if len(parts) >= 3 else ""


def main(argv):
    entries, out, report, sec_files = [], None, None, {}
    i = 1
    while i < len(argv):
        if argv[i] == "--entrada":
            entries.append((argv[i + 1], argv[i + 2], argv[i + 3] == "1")); i += 4
        elif argv[i] == "--segundos":
            sec_files[capture_name(argv[i + 1])] = os.path.basename(argv[i + 2]); i += 3
        elif argv[i] == "--salida":
            out = argv[i + 1]; i += 2
        elif argv[i] == "--report":
            report = argv[i + 1]; i += 2
        else:
            print(__doc__); return 2
    if not entries or not out:
        print(__doc__); return 2
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    candidates = {}
    header = None
    for levels, minutes, ok in entries:
        cap = capture_name(levels)
        if not ok:
            say(f"EXCLUIDA (verificación fallida o pendiente): {cap}")
            continue
        with open(levels, newline="", encoding="utf-8") as f:
            r = csv.DictReader(f)
            header = header or r.fieldnames
            for row in r:
                row["captura"] = cap
                row["minutos"] = os.path.basename(minutes)
                candidates.setdefault((row["trade_date"], row["perfil"]), []).append(row)
    if not candidates:
        say("No hay capturas verificadas con niveles."); return 1

    chosen = []
    for key in sorted(candidates, key=lambda k: (k[0], 0 if k[1] == "SESION" else 1)):
        rows = candidates[key]
        # mejor estado; luego sin histórico (vivo o Market Replay: única fuente con flujo validable); luego más volumen;
        # luego la captura más reciente (el nombre empieza con la fecha UTC)
        best = min(rows, key=lambda r: (RANK.get(r["estado"], 9), 1 if "HIST" in r["fuentes"] else 0, -int(r["volumen"]),
                                        [-ord(c) for c in r["captura"]]))
        best["alternativas"] = str(len(rows) - 1)
        # segundos: de una captura con los MISMOS niveles para esta fecha (los segundos se controlan contra sus propios minutos)
        same = [r for r in rows if r["captura"] in sec_files and all(r[c] == best[c] for c in CROSS_FIELDS)]
        best["segundos"] = sec_files[max(same, key=lambda r: r["captura"])["captura"]] if same else ""
        # contrato: los setups no comparan un día con el anterior si son de contratos distintos (el precio salta en el rollover)
        best["contrato"] = contract_of(best["captura"])
        chosen.append(best)

    # Fechas con más de una captura completa (por ejemplo Tick Replay y la carga automática de MNQHistoria): tienen que dar
    # los mismos números. Es el control con datos reales de que dos caminos distintos leen las mismas operaciones.
    same, diff = 0, []
    for key in sorted(candidates):
        full = [r for r in candidates[key] if r["estado"] in ("COMPLETO", "ESPECIAL")]
        if len(full) < 2:
            continue
        ref = full[0]
        bad = sorted({c for r in full[1:] for c in CROSS_FIELDS if r[c] != ref[c]})
        if bad:
            diff.append(f"{key[0]} {key[1]}: difieren {', '.join(bad)} entre " + " y ".join(r["captura"] for r in full))
        else:
            same += 1
    cross = (f"Fechas con más de una captura completa: {same + len(diff)} perfiles comparados -> "
             + ("COINCIDEN todos" if not diff else f"{len(diff)} con DIFERENCIAS") + f" ({', '.join(CROSS_FIELDS)})") if (same or diff) else None

    cols = list(header) + ["captura", "minutos", "alternativas", "segundos", "contrato"]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in chosen:
            w.writerow(row)

    say(f"Historia consolidada: {out}")
    say(f"{'fecha':10} {'perfil':6} {'estado':10} {'volumen':>9} {'POC':>9} {'VAH':>9} {'VAL':>9} {'VWAP':>10}  captura (alternativas)")
    for r in chosen:
        say(f"{r['trade_date']:10} {r['perfil']:6} {r['estado']:10} {int(r['volumen']):>9} {r['poc']:>9} {r['vah']:>9} {r['val']:>9} "
            f"{float(r['vwap']):>10.2f}  {r['captura']} ({r['alternativas']}){'  ' + r['motivos'] if r['motivos'] else ''}")
    rth = {date.fromisoformat(r["trade_date"]): r["estado"] for r in chosen if r["perfil"] == "RTH"}
    complete = sorted(d for d, s in rth.items() if s == "COMPLETO")
    say(f"Sesiones RTH: {len(rth)} | COMPLETO: {len(complete)}" + (f" ({complete[0]} → {complete[-1]})" if complete else ""))
    with_sec = sum(1 for r in chosen if r["perfil"] == "RTH" and r["estado"] == "COMPLETO" and r["segundos"])
    say(f"Barras de 1 segundo verificadas: {with_sec} de {len(complete)} sesiones RTH COMPLETO")
    if cross:
        say(cross)
        for d in diff[:20]:
            say("  " + d)
    # días hábiles sin RTH entre la primera y la última fecha (feriado o hueco de datos: no se puede distinguir acá)
    if rth:
        d, end, missing = min(rth), max(rth), []
        while d <= end:
            if d.weekday() < 5 and d not in rth:
                missing.append(d.isoformat())
            d += timedelta(days=1)
        if missing:
            say("Días hábiles sin RTH en la historia (feriado o falta de datos): " + ", ".join(missing))
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"historia.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
