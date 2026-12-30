"""Barras de 1 segundo del horario RTH: verificación y uso en el backtest.

Para qué: con barras de 1 minuto no se sabe qué pasó primero dentro del minuto (¿tocó el stop o el objetivo?). El backtest
marca esos casos "ambiguo" y asume lo peor. Con barras de 1 segundo se vuelve a simular la operación desde la entrada y casi
todos esos casos se resuelven. Lo que siga ambiguo dentro de un segundo se trata igual que antes (supuesto conservador).

Archivos: <captura>_segundos.csv (MNQHistoria 0.2, o MnqOffline.exe segundos desde una captura de operaciones).
Columnas: segundo_utc,fuente,trade_date,ny,apertura,maximo,minimo,cierre,volumen,operaciones. Regla de armado (igual que los
minutos): barra nueva cuando cambia el segundo UTC o la fuente; volumen <= 0 o precio fuera de la grilla no entran; solo RTH.

Uso:
  python -I -X utf8 tools/segundos.py --verificar <segundos.csv> <minutos.csv> [--report salida.txt]
      Control interno de cada fila (grilla, OHLC, fecha operativa y hora NY con la regla de horario de verano propia, solo RTH)
      y suma de los segundos de cada minuto RTH contra la barra de 1 minuto de la misma captura (apertura, máximo, mínimo,
      cierre, volumen, operaciones y segundo de la primera y la última operación). Todos los minutos RTH deben estar.
  python -I -X utf8 tools/segundos.py --desde-operaciones <trades.csv> <segundos.csv> [--fechas 2026-11-24,2026-11-25] [--report salida.txt]
      Reconstrucción INDEPENDIENTE desde las operaciones. Sin --fechas compara fila por fila (misma fuente: caso sintético);
      con --fechas compara por segundo sin mirar la fuente (dos caminos distintos de NinjaTrader con las mismas operaciones).
  python -I -X utf8 tools/segundos.py --autoprueba
"""
import csv
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402

TICK = 0.25
RTH0 = 9 * 3600 + 30 * 60          # 09:30:00 en segundos del día NY


def tick(s):
    q = float(s) / TICK
    return int(round(q)) if abs(q - round(q)) < 1e-6 else None


def px(t):
    return f"{t * TICK:.2f}".rstrip("0").rstrip(".")


class SBar:
    """Barra de 1 segundo para los simuladores: m = minuto desde las 09:30 (como fase_b.Bar), s = segundo desde las 09:30,
    end_s = fin de la barra en segundos desde las 09:30 (lo usan los cierres por tiempo)."""
    __slots__ = ("m", "s", "end_s", "ny", "o", "h", "l", "c")


def rth_second(ny):
    """'yyyy-mm-dd HH:MM:SS' -> segundos desde las 09:30:00."""
    return int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - RTH0


# ---------------------------------------------------------------- carga para el backtest
def load(path, dates):
    """{fecha: [SBar, ...]} en orden de segundo, fusionando filas del mismo segundo (en orden de archivo)."""
    out = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            d = row["trade_date"]
            if d not in out:
                continue
            s = rth_second(row["ny"])
            b = out[d].get(s)
            o, h, l, c = tick(row["apertura"]), tick(row["maximo"]), tick(row["minimo"]), tick(row["cierre"])
            if b is None:
                b = SBar()
                b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, row["ny"], o, h, l, c
                out[d][s] = b
            else:
                b.h, b.l, b.c = max(b.h, h), min(b.l, l), c
    return {d: [bars[s] for s in sorted(bars)] for d, bars in out.items()}


def load_for(hist_path, ev_dir, dates):
    """Segundos de las fechas pedidas según la columna 'segundos' de historia_niveles.csv (fila RTH). {fecha: [SBar]}; las
    fechas sin archivo de segundos no aparecen."""
    files = {}
    with open(hist_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("perfil") == "RTH" and r.get("segundos") and r["trade_date"] in dates:
                files.setdefault(r["segundos"], set()).add(r["trade_date"])
    out = {}
    for name, ds in files.items():
        path = os.path.join(ev_dir, name)
        if os.path.exists(path):
            out.update({d: v for d, v in load(path, ds).items() if v})
    return out


def minute_ohlc(secs):
    agg = {}
    for b in secs:
        a = agg.get(b.m)
        if a is None:
            agg[b.m] = [b.o, b.h, b.l, b.c]
        else:
            a[1], a[2], a[3] = max(a[1], b.h), min(a[2], b.l), b.c
    return agg


def refine(secs, after, fill_bar, entry_tk, d, agg=None):
    """Pasa una operación de barras de 1 minuto a barras de 1 segundo.
    secs: segundos del día (load); after: minutos posteriores a la entrada; fill_bar: minuto en que se ejecutó una orden
    límite (None si la entrada fue al cierre de una barra). Devuelve (segundo_de_ejecución o None, segundos_posteriores), o
    None si los segundos no reproducen EXACTAMENTE esos minutos (apertura, máximo, mínimo y cierre): entonces se usa el
    resultado con minutos. Orden límite: misma regla que H2 con minutos (se ejecuta cuando el precio la atraviesa por 1 tick):
    el primer segundo del minuto de ejecución que la atraviesa; en ese segundo solo se mira el stop (igual que con minutos,
    pero dentro de un segundo)."""
    if not secs:
        return None
    mins = ([fill_bar] if fill_bar is not None else []) + list(after)
    if not mins:
        return None
    agg = agg if agg is not None else minute_ohlc(secs)
    for b in mins:
        if agg.get(b.m) != [b.o, b.h, b.l, b.c]:
            return None
    if fill_bar is not None:
        fill = next((x for x in secs if x.m == fill_bar.m and (x.l <= entry_tk - 1 if d > 0 else x.h >= entry_tk + 1)), None)
        if fill is None:
            return None
        return fill, [x for x in secs if x.s > fill.s]
    start = after[0].m * 60
    return None, [x for x in secs if x.s >= start]


# ---------------------------------------------------------------- verificación contra los minutos
class _NyCache:
    """Hora NY por minuto con la regla propia de horario de verano (amt_levels): dentro de un minuto el desfase no cambia."""

    def __init__(self):
        self.key, self.val = None, None

    def get(self, utc_iso):
        k = utc_iso[:16]
        if k != self.key:
            t = amt_levels.parse_utc(k + ":00Z")
            td, seg, _, _ = amt_levels.describe(t)
            self.key, self.val = k, (amt_levels.ny_from_utc(t), td.isoformat(), seg)
        ny_min, td, seg = self.val
        return ny_min + timedelta(seconds=int(utc_iso[17:19])), td, seg


def iter_rows(path):
    """Filas completas como diccionarios, sin cargar el archivo entero (los segundos de un contrato superan el millón de filas)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        h = next(r)
        for row in r:
            if len(row) == len(h):
                yield dict(zip(h, row))


def verify(sec_path, min_path):
    """Devuelve (lista de problemas, resumen)."""
    problems = []
    nyc = _NyCache()
    by_min = {}
    n_rows, dates = 0, set()
    for r in iter_rows(sec_path):
        n_rows += 1
        dates.add(r["trade_date"])
        o, h, l, c = tick(r["apertura"]), tick(r["maximo"]), tick(r["minimo"]), tick(r["cierre"])
        vol, n = int(r["volumen"]), int(r["operaciones"])
        ny, td, seg = nyc.get(r["segundo_utc"])
        bad = None
        if None in (o, h, l, c) or not (l <= o <= h and l <= c <= h) or vol <= 0 or n <= 0 or n > vol:
            bad = "fila incoherente (grilla, OHLC, volumen u operaciones)"
        elif r["ny"] != ny.strftime("%Y-%m-%d %H:%M:%S") or r["trade_date"] != td:
            bad = f"hora NY o fecha operativa distinta de la regla propia (esperado {ny:%Y-%m-%d %H:%M:%S} {td})"
        elif seg != "RTH":
            bad = f"segundo fuera de RTH ({seg})"
        elif not r["segundo_utc"].endswith("Z") or len(r["segundo_utc"]) != 20:
            bad = "segundo_utc mal formado"
        if bad and len(problems) < 30:
            problems.append(f"{r['segundo_utc']}: {bad}")
        mk = r["segundo_utc"][:16] + ":00Z"
        a = by_min.get(mk)
        if a is None:
            by_min[mk] = dict(o=o, h=h, l=l, c=c, vol=vol, n=n, first=r["segundo_utc"], last=r["segundo_utc"])
        else:
            a["h"], a["l"], a["c"] = max(a["h"], h), min(a["l"], l), c
            a["vol"] += vol
            a["n"] += n
            a["first"], a["last"] = min(a["first"], r["segundo_utc"]), max(a["last"], r["segundo_utc"])
    mins = {}
    for r in iter_rows(min_path):
        if r["segmento"] != "RTH":
            continue
        k = r["minuto_utc"]
        o, h, l, c = tick(r["apertura"]), tick(r["maximo"]), tick(r["minimo"]), tick(r["cierre"])
        a = mins.get(k)
        if a is None:
            mins[k] = dict(o=o, h=h, l=l, c=c, vol=int(r["volumen"]), n=int(r["operaciones"]),
                           first=r["primera_utc"][:19] + "Z", last=r["ultima_utc"][:19] + "Z")
        else:
            a["h"], a["l"], a["c"] = max(a["h"], h), min(a["l"], l), c
            a["vol"] += int(r["volumen"])
            a["n"] += int(r["operaciones"])
            a["first"], a["last"] = min(a["first"], r["primera_utc"][:19] + "Z"), max(a["last"], r["ultima_utc"][:19] + "Z")
    only_s, only_m = sorted(set(by_min) - set(mins)), sorted(set(mins) - set(by_min))
    if only_s:
        problems.append(f"{len(only_s)} minutos con segundos y sin barra de minuto (primero {only_s[0]})")
    if only_m:
        problems.append(f"{len(only_m)} minutos RTH sin segundos (primero {only_m[0]})")
    diffs = 0
    for k in sorted(set(by_min) & set(mins)):
        a, b = by_min[k], mins[k]
        bad = [f for f in ("o", "h", "l", "c", "vol", "n", "first", "last") if a[f] != b[f]]
        if bad:
            diffs += 1
            if len(problems) < 30:
                problems.append(f"minuto {k}: difiere {', '.join(bad)} (segundos {[a[f] for f in bad]} vs minuto {[b[f] for f in bad]})")
    dates = sorted(dates)
    summary = (f"filas de segundos: {n_rows} | fechas: {len(dates)}" + (f" ({dates[0]} → {dates[-1]})" if dates else "")
               + f" | minutos RTH comparados: {len(set(by_min) & set(mins))} | minutos distintos: {diffs}")
    return problems, summary


# ---------------------------------------------------------------- reconstrucción independiente desde operaciones
def bars_from_trades(path, dates=None):
    """Filas de segundos desde un _trades.csv con la regla documentada, solo RTH (regla propia de horario de verano)."""
    out, cur = [], None
    nyc = _NyCache()
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {k: i for i, k in enumerate(h)}
        for row in r:
            if len(row) != len(h):
                continue
            if dates is not None and row[ix["trade_date"]] not in dates:
                continue
            utc = row[ix["utc"]]
            ny, td, seg = nyc.get(utc)
            if seg != "RTH":
                continue
            vol = int(row[ix["volume"]])
            t = tick(row[ix["price"]])
            if vol <= 0 or t is None or t <= 0:
                continue
            sec, src = utc[:19] + "Z", row[ix["source"]]
            if cur is None or cur["segundo_utc"] != sec or cur["fuente"] != src:
                if cur is not None:
                    out.append(cur)
                cur = dict(segundo_utc=sec, fuente=src, trade_date=td, ny=ny.strftime("%Y-%m-%d %H:%M:%S"), o=t, h=t, l=t, c=t, vol=0, n=0)
            cur["h"], cur["l"], cur["c"] = max(cur["h"], t), min(cur["l"], t), t
            cur["vol"] += vol
            cur["n"] += 1
    if cur is not None:
        out.append(cur)
    return out


def as_row(b):
    return dict(segundo_utc=b["segundo_utc"], fuente=b["fuente"], trade_date=b["trade_date"], ny=b["ny"], apertura=px(b["o"]),
                maximo=px(b["h"]), minimo=px(b["l"]), cierre=px(b["c"]), volumen=str(b["vol"]), operaciones=str(b["n"]))


def merged_by_second(rows):
    m = {}
    for r in rows:
        k = r["segundo_utc"]
        o, h, l, c = tick(r["apertura"]), tick(r["maximo"]), tick(r["minimo"]), tick(r["cierre"])
        a = m.get(k)
        if a is None:
            m[k] = [o, h, l, c, int(r["volumen"]), int(r["operaciones"]), r["trade_date"], r["ny"]]
        else:
            a[1], a[2], a[3] = max(a[1], h), min(a[2], l), c
            a[4] += int(r["volumen"])
            a[5] += int(r["operaciones"])
    return m


def compare_trades(trades_path, sec_path, dates=None):
    mine = [as_row(b) for b in bars_from_trades(trades_path, dates)]
    theirs = [r for r in iter_rows(sec_path) if dates is None or r["trade_date"] in dates]
    problems = []
    if dates is None:
        if len(mine) != len(theirs):
            problems.append(f"cantidad de filas distinta: desde operaciones {len(mine)} vs archivo {len(theirs)}")
        diffs = 0
        for a, b in zip(mine, theirs):
            bad = [k for k, v in a.items() if b.get(k) != v]
            if bad:
                diffs += 1
                if len(problems) < 30:
                    problems.append(f"{a['segundo_utc']} {a['fuente']}: difiere {', '.join(bad)} (esperado {[a[k] for k in bad]} archivo {[b.get(k) for k in bad]})")
        summary = f"filas reconstruidas: {len(mine)} | filas en archivo: {len(theirs)} | filas distintas: {diffs} (comparación fila por fila)"
        return problems, summary
    a, b = merged_by_second(mine), merged_by_second(theirs)
    only_a, only_b = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    if only_a:
        problems.append(f"{len(only_a)} segundos solo en la reconstrucción (primero {only_a[0]})")
    if only_b:
        problems.append(f"{len(only_b)} segundos solo en el archivo (primero {only_b[0]})")
    diffs = 0
    for k in sorted(set(a) & set(b)):
        if a[k] != b[k]:
            diffs += 1
            if len(problems) < 30:
                problems.append(f"{k}: reconstrucción {a[k][:6]} archivo {b[k][:6]}")
    vol = sum(v[4] for v in b.values())
    summary = (f"fechas {', '.join(sorted(dates))} | segundos reconstruidos: {len(a)} | en archivo: {len(b)} | en común: {len(set(a) & set(b))} | "
               f"distintos: {diffs} | volumen del archivo: {vol} (comparación por segundo, sin mirar la fuente)")
    return problems, summary


# ---------------------------------------------------------------- autoprueba
def self_test():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fase_b
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def mbar(m, o, h, l, c):
        b = fase_b.Bar()
        b.m, b.ny, b.o, b.h, b.l, b.c = m, f"2026-11-24 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}", o, h, l, c
        b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"SINTETICO"}
        return b

    def sbar(s, o, h, l, c):
        b = SBar()
        hh, rem = divmod(RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", o, h, l, c
        return b

    # Minuto 10 (09:40): orden límite COMPRA en 1000 (stop 992, objetivo 1016). El minuto toca stop y objetivo: con minutos es
    # "STOP ambiguo". Segundos: en :02 toca 1000 sin atravesarla (no se ejecuta), en :05 la atraviesa (999), sube a 1017 en :20
    # y recién en :40 cae a 990 -> OBJETIVO.
    secs_win = [sbar(600, 1010, 1012, 1008, 1008), sbar(602, 1008, 1008, 1000, 1001), sbar(605, 1001, 1001, 999, 1002),
                sbar(620, 1002, 1017, 1002, 1015), sbar(640, 1015, 1015, 990, 995), sbar(659, 995, 996, 994, 995)]
    fill_m = mbar(10, 1010, 1017, 990, 995)
    after = [mbar(11, 995, 999, 993, 996)]
    secs_win += [sbar(660, 995, 999, 993, 996)]
    import setups
    r_min = setups.bracket(1000, 992, 1016, +1, after, fill_bar=fill_m)
    check(r_min["reason"] == "STOP" and r_min["ambiguous"], "minutos: el minuto de ejecución toca stop y objetivo -> STOP ambiguo")
    ref = refine(secs_win, after, fill_m, 1000, +1)
    check(ref is not None and ref[0].s == 605 and [x.s for x in ref[1]] == [620, 640, 659, 660],
          "segundos: tocar 1000 no ejecuta; atravesarla en :05 sí, y sigue desde :20")
    r_sec = setups.bracket(1000, 992, 1016, +1, ref[1], fill_bar=ref[0])
    check(r_sec["reason"] == "OBJETIVO" and not r_sec["ambiguous"] and r_sec["ticks"] == 16, "segundos: llega al objetivo antes que al stop -> OBJETIVO +16")
    # Mismo minuto, pero el orden real es el contrario: primero cae al stop
    secs_loss = [sbar(600, 1010, 1012, 1008, 1008), sbar(605, 1008, 1008, 999, 1001), sbar(606, 1001, 1001, 990, 991),
                 sbar(630, 991, 1017, 991, 1010), sbar(659, 1010, 1010, 995, 995), sbar(660, 995, 999, 993, 996)]
    ref = refine(secs_loss, after, fill_m, 1000, +1)
    r_sec = setups.bracket(1000, 992, 1016, +1, ref[1], fill_bar=ref[0])
    check(r_sec["reason"] == "STOP" and not r_sec["ambiguous"] and r_sec["ticks"] == -9, "segundos: cae al stop primero -> STOP seguro (-9 con deslizamiento)")
    # Si los segundos no reproducen el minuto (otro máximo), no se usan
    bad = [sbar(600, 1010, 1012, 1008, 1008), sbar(605, 1008, 1008, 990, 995), sbar(660, 995, 999, 993, 996)]   # máximo 1012, no 1017
    check(refine(bad, after, fill_m, 1000, +1) is None, "segundos que no coinciden con el minuto -> se usan los minutos")
    check(refine([], after, fill_m, 1000, +1) is None, "sin segundos -> se usan los minutos")
    # Entrada al cierre (H1/H3): los segundos empiezan en el minuto siguiente al gatillo
    trig_after = [mbar(11, 995, 999, 993, 996)]
    ref = refine(secs_win, trig_after, None, 995, -1)
    check(ref is not None and ref[0] is None and [x.s for x in ref[1]] == [660], "entrada al cierre: segundos desde el minuto siguiente")
    # Cierre por tiempo 15:55 con segundos: el último segundo de 15:54 cierra en 15:55:00
    s_last = sbar(384 * 60 + 59, 1000, 1001, 999, 1000)
    check(s_last.end_s == 385 * 60 and fase_b.bar_end_s(s_last) >= fase_b.EXIT_END * 60
          and fase_b.bar_end_s(sbar(384 * 60 + 58, 1, 1, 1, 1)) < fase_b.EXIT_END * 60
          and fase_b.bar_end_s(mbar(384, 1, 1, 1, 1)) == 385 * 60, "fin de barra: segundos y minutos llegan juntos a las 15:55")
    r = setups.bracket(1000, 900, 1100, +1, [sbar(384 * 60 + 58, 1000, 1001, 999, 1000), s_last])
    check(r["reason"] == "TIEMPO" and r["ny"].endswith("15:54:59"), "segundos: cierre por tiempo en el segundo 15:54:59")
    print(f"AUTOPRUEBA segundos (escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    report = argv[argv.index("--report") + 1] if "--report" in argv else None
    lines = []

    def say(s=""):
        lines.append(s)
        print(s)

    if len(argv) > 3 and argv[1] == "--verificar":
        problems, summary = verify(argv[2], argv[3])
        say(f"Segundos: {argv[2]}")
        say(f"Minutos:  {argv[3]}")
    elif len(argv) > 3 and argv[1] == "--desde-operaciones":
        dates = set(argv[argv.index("--fechas") + 1].split(",")) if "--fechas" in argv else None
        problems, summary = compare_trades(argv[2], argv[3], dates)
        say(f"Operaciones: {argv[2]}")
        say(f"Segundos:    {argv[3]}")
    else:
        print(__doc__)
        return 2
    say(summary)
    say("Resultado: " + ("COINCIDEN" if not problems else "DIFERENCIAS"))
    for p in problems:
        say("  - " + p)
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"segundos.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
