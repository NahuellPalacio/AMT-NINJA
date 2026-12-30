"""Huella de las velas (regla FP-v0.1). Contraparte independiente, en Python, de src/FootprintCore.cs, que es lo que dibuja el
indicador MNQFootprint: en cada vela y en cada precio, cuántos contratos se negociaron contra el bid (ventas) y contra el ask
(compras).

Regla: cada evento Last se suma en la vela que lo contiene y en su precio. Lado según la cotización asociada al evento:
precio <= bid -> ventas ; precio >= ask -> compras ; si falta, está fuera de la grilla, bid >= ask, el precio queda adentro del
spread o la cotización es sintética -> sin lado. Σ = todo ; Δ = compras − ventas ; POC = precio con más volumen (empate: el más
bajo). Un evento justo en el límite entre dos velas pertenece a la vela siguiente (regla de NinjaTrader).

Uso (todo con python -I -X utf8):
  footprint.py --autoprueba
  footprint.py --captura <_trades.csv> --minutos N --salida <csv>
      Una fila por vela (mismo formato que el registro del indicador), con velas de N minutos alineadas al reloj.
  footprint.py --cruzar <a.csv> <b.csv> [--report <txt>] [--nombre-a X] [--nombre-b Y]
      Comparación estricta, vela por vela y campo por campo (C# contra Python sobre los mismos eventos).
  footprint.py --generar <dir> | --comparar <dir>
      Captura SINTÉTICA con casos de borde y huellas esperadas; --comparar las contrasta con las de FootprintCheck.
  footprint.py --grafica <registro del indicador .csv> --estado <_estado.txt> --db <Documents\\NinjaTrader 8\\db\\tick>
               [--report <txt>] [--detalle <csv>]
      Las huellas que escribió la gráfica contra las que salen de los ticks del disco con las mismas velas.
  footprint.py --vela "<cierre_nt>" --minutos N --db <carpeta del contrato>
      Muestra la huella de una vela (cada precio: ventas x compras) desde los ticks del disco.

Zonas de volumen grande (regla ZV-v0.1; la del indicador es ZoneTracker en src/FootprintCore.cs). Al cerrar cada minuto de reloj,
las filas de F ticks con total >= U contratos (y |compras − ventas| >= D) son filas grandes; las contiguas forman una zona. Vida:
CERCA -> ALEJADA con el primer minuto posterior cuyo rango queda entero fuera de la banda -> PROBADA con el primer minuto
posterior que vuelve a tocarla. Es un hecho (dónde se negoció mucho en poco tiempo), no una señal.
  footprint.py --zonas-captura <_trades.csv> [--minutos 1 --fila 4 --umbral-zona 700 --delta 0] --salida <csv>
               [--destacadas N --minutos-probada M]   además escribe <salida>_destacadas.txt: qué zonas quedan a la vista al cerrar cada ventana
  footprint.py --cruzar-zonas <a.csv> <b.csv> [--report <txt>]     (si los dos tienen su _destacadas.txt, también los compara)
  footprint.py --zonas-grafica <footprint_zonas_*.csv> --estado <_estado.txt> --db <db\\tick> [--report <txt>] [--detalle <csv>]
      Las zonas que escribió la gráfica contra las que salen de los ticks del disco, y las que dejó a la vista contra la cuenta
      hecha acá con su propio registro.

Zonas a la vista (regla ZS-v0.1; la del indicador es ZoneSelect en src/FootprintCore.cs). Al cierre de la última ventana: candidatas
= las zonas sin probar y las probadas hace menos de M minutos; por sesión (fecha operativa), de la de más contratos a la de menos
(empate: la más antigua), se descarta la que está sin probar y pisa a otra sin probar ya elegida, y se eligen hasta N.
  footprint.py --zonas-tabla --db <db\\tick> --historia <historia_niveles.csv> --dir <evidencia> [--fechas 15]
      Cuántas zonas hay con cada umbral y cuánto viven (frecuencias; no mide resultado) -> footprint_zonas.txt
"""
import bisect
import collections
import csv
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import bigtrades as bt  # noqa: E402
import ncd_ticks  # noqa: E402
import rafagas  # noqa: E402

RULE = "FP-v0.1"
TICK = bt.TICK
SEC = ncd_ticks.SEC
MS = 10000
CONTROL_RATIO, CONTROL_MIN = 3.0, 10
COLS = ("cierre_nt,cierre_utc,trade_date,tramo,sigma,delta,ventas,compras,sin_lado,operaciones,minimo,maximo,niveles,niveles_con_volumen,poc,poc4,"
        "deseq1_compra,deseq1_venta,deseq4_compra,deseq4_venta,huella,fuente,volumen_vela").split(",")
FNV_OFFSET, FNV_PRIME, MASK = 14695981039346656037, 1099511628211, (1 << 64) - 1
ZRULE = "ZV-v0.1"
Z_MINUTES, Z_ROW, Z_MINVOL, Z_MINDELTA = 1, 4, 700, 0          # los valores predeterminados del indicador
DOMINANCE = 10                                                 # % de lo que tiene lado para decir COMPRAS o VENTAS
ZCOLS = ("n,cierre_nt,cierre_utc,trade_date,tramo,minimo,maximo,filas,contratos,ventas,compras,sin_lado,delta,predominio,fila_mayor,estado,"
         "alejada_nt,precio_quedo,probada_nt,minutos_hasta_probada,fuente").split(",")
SRULE = "ZS-v0.1"
S_TOP, S_KEEP = 5, 15                                          # los valores predeterminados del indicador: zonas por sesión, minutos después de probada


# ---------------------------------------------------------------- una vela
def checksum(cells):
    """FNV-1a de 64 bits sobre (precio en ticks, ventas, compras, sin lado) de cada precio con volumen, del más bajo al más alto;
    cada número como 8 bytes, el menos significativo primero."""
    h = FNV_OFFSET
    for p in sorted(cells):
        c = cells[p]
        if c[0] + c[1] + c[2] == 0:
            continue
        for v in (p, c[0], c[1], c[2]):
            for k in range(8):
                h ^= (v >> (8 * k)) & 0xFF
                h = (h * FNV_PRIME) & MASK
    return h


def rows_of(cells, n):
    """Filas de a n ticks, de abajo hacia arriba: (primera fila, [[ventas, compras, sin lado], ...])."""
    lo, hi = min(cells) // n, max(cells) // n
    out = [[0, 0, 0] for _ in range(hi - lo + 1)]
    for p, c in cells.items():
        r = out[p // n - lo]
        r[0] += c[0]
        r[1] += c[1]
        r[2] += c[2]
    return lo, out


def imbalances(rows, ratio, minv):
    """Desequilibrios en diagonal: (compradores, vendedores) como listas de posiciones de fila."""
    buy, sell = [], []
    if ratio > 0:
        for k, r in enumerate(rows):
            if k > 0 and r[1] >= minv and r[1] > 0 and r[1] >= ratio * rows[k - 1][0]:
                buy.append(k)
            if k < len(rows) - 1 and r[0] >= minv and r[0] > 0 and r[0] >= ratio * rows[k + 1][1]:
                sell.append(k)
    return buy, sell


def poc_row(rows):
    best, at = -1, 0
    for k, r in enumerate(rows):
        t = r[0] + r[1] + r[2]
        if t > best:
            best, at = t, k
    return at


def bar_row(close_units, bar, bar_volume=None):
    """Fila del registro para una vela. close_units = hora de cierre en la zona de NinjaTrader (unidades de 100 ns de .NET)."""
    cells = bar["cells"]
    utc_dt = ncd_ticks.to_dt(ncd_ticks.utc_of(close_units))
    frac = f"{close_units % SEC:07d}"
    u = amt_levels.from_dt(utc_dt) + close_units % 10
    td, seg, ib, _closed = amt_levels.describe(u - MS)          # el instante anterior al cierre
    first1, r1 = rows_of(cells, 1)
    first4, r4 = rows_of(cells, 4)
    b1, s1 = imbalances(r1, CONTROL_RATIO, CONTROL_MIN)
    b4, s4 = imbalances(r4, CONTROL_RATIO, CONTROL_MIN)
    ventas, compras, neu = (sum(c[k] for c in cells.values()) for k in range(3))
    lo, hi = min(cells), max(cells)
    return dict(cierre_nt=ncd_ticks.iso(close_units), cierre_utc=utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac + "Z", trade_date=td.isoformat(),
                tramo="ETH" if seg != "RTH" else ("APERTURA" if ib else "RESTO_RTH"), sigma=ventas + compras + neu, delta=compras - ventas, ventas=ventas, compras=compras,
                sin_lado=neu, operaciones=bar["n"], minimo=bt.txt(lo * TICK), maximo=bt.txt(hi * TICK), niveles=hi - lo + 1,
                niveles_con_volumen=sum(1 for c in cells.values() if c[0] + c[1] + c[2] > 0), poc=bt.txt((first1 + poc_row(r1)) * TICK),
                poc4=bt.txt((first4 + poc_row(r4)) * 4 * TICK), deseq1_compra=len(b1), deseq1_venta=len(s1), deseq4_compra=len(b4), deseq4_venta=len(s4),
                huella=f"{checksum(cells):016x}", fuente="RT" if bar["rt"] else "HIST", volumen_vela="" if bar_volume is None else bar_volume)


# ---------------------------------------------------------------- la serie (implementación propia)
class Footprints:
    """Huellas desde eventos en el orden de la serie. La vela de cada evento la decide quien llama (add recibe la clave de la vela)."""

    def __init__(self, zones=None, keep_bars=True):
        self.ring = collections.deque()
        self.hits = 0
        self.events = self.invalid = self.synthetic = 0
        self.volume = 0
        self.bars = collections.OrderedDict()          # clave de la vela -> dict(cells, n, rt)
        self.zones = zones                             # opcional: Zones, recibe los mismos eventos válidos con el mismo lado
        self.keep_bars = keep_bars

    def add(self, key, src, p, vol, ab, aa, t=None):
        """p, ab, aa = precio y cotización asociada (None si falta); t = hora de NinjaTrader en unidades de 100 ns (solo la usan
        las zonas). Devuelve False si el evento es inválido."""
        self.events += 1
        if vol <= 0 or not bt.on_grid(p):
            self.invalid += 1
            return False
        side, note = bt.side_of(p, ab, aa)
        if bt.on_grid(ab) and bt.on_grid(aa):
            hit = 1 if (round(ab / TICK) == round(p / TICK) and round(aa / TICK) == round(ab / TICK) + 1) else 0
            if len(self.ring) == bt.SYN_SIZE:
                self.hits -= self.ring.popleft()
            self.ring.append(hit)
            self.hits += hit
        if bt.usable(note) and len(self.ring) == bt.SYN_SIZE and self.hits * 100 >= bt.SYN_PCT * bt.SYN_SIZE:
            side = "INDETERMINADO"
            self.synthetic += 1
        pt = round(p / TICK)
        rt = src.startswith("RT_")
        if self.keep_bars:
            b = self.bars.get(key)
            if b is None:
                b = self.bars[key] = dict(cells={}, n=0, rt=False)
            c = b["cells"].setdefault(pt, [0, 0, 0])
            c[0 if side == "BID" else 1 if side == "ASK" else 2] += vol
            b["n"] += 1
            if rt:
                b["rt"] = True
        if self.zones is not None and t is not None:
            self.zones.add(t, pt, vol, side, rt)
        self.volume += vol
        return True


def close_of(t, minutes):
    """Cierre de la vela de 'minutes' minutos (alineada al reloj) que contiene la hora t; un evento justo en el límite es de la siguiente."""
    period = minutes * 60 * SEC
    return (t // period + 1) * period


def run_capture(path, minutes, zones=None):
    fp = Footprints(zones=zones, keep_bars=zones is None)
    last = None
    back = bad = 0
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        header = fh.readline().rstrip("\r\n").split(",")
        ix = {n: i for i, n in enumerate(header)}
        need = ("source", "nt_time", "price", "volume", "attached_bid", "attached_ask")
        if any(n not in ix for n in need):
            return None
        i_src, i_nt, i_px, i_vol, i_ab, i_aa = (ix[n] for n in need)
        ncol = len(header)
        for line in fh:
            c = line.rstrip("\r\n").split(",")
            if len(c) < ncol:
                bad += 1
                continue
            t = rafagas.local_units(c[i_nt])
            close = close_of(t, minutes)
            # La vela es la que cierra después de la hora del evento; si la hora retrocede a una vela ya cerrada, va a la última.
            if last is None or close > last:
                last = close
            elif close < last:
                back += 1
            fp.add(last, c[i_src], bt.num(c[i_px]), int(c[i_vol]), bt.num(c[i_ab]), bt.num(c[i_aa]), t)
    fp.backwards, fp.bad_rows = back, bad
    return fp


def write_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        for r in rows:
            w.writerow([r[c] for c in COLS])


def cross(a_path, b_path, report_path=None, label_a="C#", label_b="Python", skip=("volumen_vela",)):
    a, b = bt.load_marks(a_path), bt.load_marks(b_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"CRUCE DE HUELLAS ({RULE})   footprint.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   {label_a}: {a_path} ({len(a):,} velas, {sum(int(r['sigma']) for r in a):,} contratos)")
    say(f"   {label_b}: {b_path} ({len(b):,} velas, {sum(int(r['sigma']) for r in b):,} contratos)")
    cols = [c for c in COLS if c not in skip]
    diffs, examples = collections.Counter(), []
    for i, (x, y) in enumerate(zip(a, b)):
        for c in cols:
            if str(x.get(c, "")) != str(y.get(c, "")):
                diffs[c] += 1
                if len(examples) < 8:
                    examples.append(f"      vela {i + 1} ({x.get('cierre_nt', '')}), {c}: {x.get(c, '')!r} vs {y.get(c, '')!r}")
    ok = len(a) == len(b) and len(a) > 0 and not diffs
    if a:
        tot = sum(int(r["sigma"]) for r in a)
        neu = sum(int(r["sin_lado"]) for r in a)
        say(f"   ventas {sum(int(r['ventas']) for r in a):,} · compras {sum(int(r['compras']) for r in a):,} · sin lado {neu:,} ({100.0 * neu / max(1, tot):.2f} %) · "
            f"velas con desequilibrio (filas de 1 tick, razón {CONTROL_RATIO:g}, mínimo {CONTROL_MIN}): {sum(1 for r in a if int(r['deseq1_compra']) + int(r['deseq1_venta']) > 0):,}")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in examples:
            say(e)
    say(f"   Campos comparados por vela: {len(cols)} ({', '.join(cols)}). 'huella' resume todas las celdas (precio, ventas, compras, sin lado).")
    say("Resultado: " + ("COINCIDEN (mismas velas y todos los campos, celdas incluidas)" if ok else "SIN VELAS QUE COMPARAR" if not a and not b else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- registro de la gráfica contra los ticks del disco
def disk_footprints(folder, start, end, closes):
    """Huellas desde los ticks del disco en [start, end): cada tick va a la primera vela de 'closes' (ordenadas) que cierra DESPUÉS
    de su hora. Devuelve (Footprints con clave = cierre, ticks leídos, archivos que faltan, ticks sin vela)."""
    tick, rows, missing = ncd_ticks.ticks_between(folder, start, end)
    fp = Footprints()
    orphan = 0
    n = len(closes)
    k = 0
    for r in rows:
        t = r[0]
        while k < n and closes[k] <= t:
            k += 1
        if k >= n:
            orphan += 1
            continue
        fp.add(closes[k], "HIST_TICKBAR", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK)
    return fp, rows, missing, orphan


def chart_contrast(csv_path, status_path, db_root, report_path=None, detail_path=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"HUELLAS DE LA GRÁFICA CONTRA LOS TICKS DEL DISCO ({RULE})   footprint.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st = bt.read_status(status_path)
    a = bt.load_marks(csv_path)
    say(f"   gráfica: {csv_path} ({len(a):,} velas) · versión {st.get('version', '?')} · regla {st.get('regla', '?')} · velas de {st.get('serie_principal', '?')}")
    if st.get("regla") != RULE or not st.get("primer_tick_utc") or not a:
        say("   El registro no es de MNQFootprint, está vacío o le falta el estado.")
        say("Resultado: SIN DATOS")
        return 1
    inst = bt.db_instrument(st.get("instrumento", "").replace(" ", "_"))
    folder = os.path.join(db_root, inst) if inst else None
    if not folder or not os.path.isdir(folder):
        say(f"   No hay carpeta de ticks para {st.get('instrumento', '?')} en {db_root}")
        say("Resultado: SIN DATOS")
        return 1
    first = rafagas.nt_of_utc_text(st["primer_tick_utc"])
    last = rafagas.nt_of_utc_text(st["ultimo_tick_utc"])
    last_hist = rafagas.nt_of_utc_text(st["ultimo_historico_utc"]) if st.get("ultimo_historico_utc") else last
    closes = sorted({rafagas.local_units(r["cierre_nt"]) for r in a})
    say(f"   ticks que miró el indicador: {st['primer_tick_utc']} → {st['ultimo_tick_utc']} ({st.get('eventos_historicos', '?')} históricos + {st.get('eventos_vivo', '?')} en vivo)")
    try:
        fp, rows, missing, orphan = disk_footprints(folder, first, last + 1, closes)
    except ncd_ticks.NcdError as e:
        say(f"   Ticks del disco no interpretables: {e}")
        say("Resultado: SIN DATOS")
        return 1
    disk_end = rows[-1][0] if rows else first
    say(f"   disco: {len(rows):,} ticks en ese tramo → {len(fp.bars):,} velas con volumen"
        + (f" · {len(missing)} horas sin archivo (mercado cerrado o sin bajar; la primera, {missing[0]})" if missing else "")
        + (f" · {orphan:,} ticks posteriores a la última vela del registro" if orphan else ""))
    # Se comparan las velas armadas solo con histórico y ya cerradas tanto para la gráfica como para el disco.
    lim = min(last_hist, disk_end) - SEC
    ah = [r for r in a if r["fuente"] == "HIST" and rafagas.local_units(r["cierre_nt"]) <= lim]
    fields = ["sigma", "delta", "ventas", "compras", "sin_lado", "operaciones", "minimo", "maximo", "niveles", "niveles_con_volumen", "poc", "poc4",
              "deseq1_compra", "deseq1_venta", "deseq4_compra", "deseq4_venta", "huella", "trade_date", "tramo", "cierre_utc"]
    diffs, bad, missing_disk, vol_same, vol_known = collections.Counter(), [], 0, 0, 0
    detail = []
    for r in ah:
        c = rafagas.local_units(r["cierre_nt"])
        b = fp.bars.get(c)
        if r["volumen_vela"] != "":
            vol_known += 1
            vol_same += r["volumen_vela"] == r["sigma"]
        if b is None:
            missing_disk += 1
            detail.append((r, None, "SOLO_EN_GRAFICA"))
            continue
        y = bar_row(c, b)
        d = [f for f in fields if str(r.get(f, "")) != str(y[f])]
        for f in d:
            diffs[f] += 1
        if d and len(bad) < 8:
            bad.append(f"      vela {r['cierre_nt']}: " + ", ".join(f"{f} {r.get(f, '')} vs {y[f]}" for f in d[:5]))
        detail.append((r, y, "DISTINTA" if d else "COINCIDE"))
    keys = {rafagas.local_units(r["cierre_nt"]) for r in ah}
    only_disk = [c for c in fp.bars if c <= lim and c not in keys]
    same = sum(1 for _r, _y, s in detail if s == "COINCIDE")
    say()
    say(f"   HISTÓRICO (velas cerradas hasta 1 s antes del paso a vivo): gráfica {len(ah):,} velas · iguales al disco en todos los campos y celdas: {same:,} · "
        f"distintas: {sum(1 for _r, _y, s in detail if s == 'DISTINTA'):,} · sin ticks en el disco: {missing_disk:,} · solo en el disco: {len(only_disk):,}")
    say(f"   Contratos: gráfica {sum(int(r['sigma']) for r in ah):,} · disco {sum(sum(sum(c) for c in fp.bars[k]['cells'].values()) for k in fp.bars if k <= lim):,}")
    tot = sum(int(r["sigma"]) for r in ah)
    if tot:
        say(f"   Reparto en la gráfica: ventas {100.0 * sum(int(r['ventas']) for r in ah) / tot:.2f} % · compras {100.0 * sum(int(r['compras']) for r in ah) / tot:.2f} % · "
            f"sin lado {100.0 * sum(int(r['sin_lado']) for r in ah) / tot:.3f} %")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{f} {n:,}" for f, n in sorted(diffs.items())))
        for e in bad:
            say(e)
    elif same:
        say(f"   Campos comparados ({', '.join(fields)}): todos iguales")
    if vol_known:
        say(f"   Otro camino de datos de NinjaTrader: Σ de la huella = volumen de la vela de la gráfica en {vol_same:,} de {vol_known:,} velas"
            + ("" if vol_same == vol_known else " (las velas de la gráfica salen de las barras de minuto del proveedor; la huella, de los ticks)"))
    by = collections.Counter((r["trade_date"], r["tramo"]) for r in ah)
    say("   Velas por fecha operativa y tramo: " + " · ".join(f"{k[0][5:]} {k[1]} {v}" for k, v in sorted(by.items())))
    live = [r for r in a if r["fuente"] != "HIST"]
    if live:
        say(f"   Velas con eventos en vivo: {len(live):,} (no se comparan: en vivo el sello de hora es otro y un evento puede caer en la vela vecina)")
    ok = same > 0 and same == len(ah) and not only_disk
    say("Resultado: " + ("SIN VELAS HISTÓRICAS QUE COMPARAR" if not ah else "HISTÓRICO COINCIDE" if ok else "HISTÓRICO CON DIFERENCIAS"))
    if detail_path:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["cierre_nt", "trade_date", "tramo", "sigma", "delta", "ventas", "compras", "sin_lado", "poc", "huella", "huella_disco", "volumen_vela", "estado"])
            for r, y, s in detail:
                w.writerow([r["cierre_nt"], r["trade_date"], r["tramo"], r["sigma"], r["delta"], r["ventas"], r["compras"], r["sin_lado"], r["poc"], r["huella"],
                            y["huella"] if y else "", r["volumen_vela"], s])
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def show_bar(db, close_text, minutes):
    """La huella de una vela, precio por precio, desde los ticks del disco. db = carpeta de un contrato o la carpeta db/tick
    (en ese caso se muestran todos los contratos que tengan ticks de esa vela)."""
    try:
        close = rafagas.local_units(close_text)
    except ValueError:
        print(f"hora no reconocida: {close_text!r} (ejemplo: 2026-11-24T11:31:00, hora de NinjaTrader del cierre de la vela)")
        return 2
    start = close - minutes * 60 * SEC
    folders = [db] if any(n.endswith(".ncd") for n in os.listdir(db)) else [os.path.join(db, n) for n in sorted(os.listdir(db)) if os.path.isdir(os.path.join(db, n))]
    found = 0
    for folder in folders:
        try:
            tick, rows, missing = ncd_ticks.ticks_between(folder, start, close)
        except ncd_ticks.NcdError as e:
            print(f"{os.path.basename(folder)}: ticks no interpretables ({e})")
            continue
        fp = Footprints()
        for r in rows:
            fp.add(close, "HIST_TICKBAR", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK)
        b = fp.bars.get(close)
        if b is None:
            continue
        found += 1
        y = bar_row(close, b)
        ny, _u = ncd_ticks.ny_of(close)
        print(f"{os.path.basename(folder)} · vela de {minutes} min que cierra {close_text} (hora de NinjaTrader) = {ny:%d/%m %H:%M} ET · Σ {y['sigma']:,} · Δ {y['delta']:+,} · "
              f"ventas {y['ventas']:,} · compras {y['compras']:,} · sin lado {y['sin_lado']:,} · POC {y['poc']} · huella {y['huella']}")
        print("   precio      ventas x compras   (sin lado)")
        for p in sorted(b["cells"], reverse=True):
            c = b["cells"][p]
            print(f"   {p * TICK:>9.2f}  {c[0]:>7,} x {c[1]:<7,}" + (f"   ({c[2]})" if c[2] else "") + ("   <- POC" if bt.txt(p * TICK) == y["poc"] else ""))
    if not found:
        print(f"sin ticks en el disco para la vela de {minutes} min que cierra {close_text}")
    return 0 if found else 1


# ---------------------------------------------------------------- zonas de volumen grande (ZV-v0.1, implementación propia)
class Zones:
    """Zonas desde eventos en orden (add) o desde ventanas ya armadas (feed). Una zona es un dict: n, cierre (de su ventana), lo y hi
    (banda en ticks, extremos incluidos), filas, total, ventas, compras, neu, mayor, estado, alejada, quedo, probada, rt."""

    def __init__(self, minutes=Z_MINUTES, row_ticks=Z_ROW, min_volume=Z_MINVOL, min_delta=Z_MINDELTA):
        self.minutes = max(1, minutes)
        self.period = self.minutes * 60 * SEC
        self.row = max(1, row_ticks)
        self.minv = max(1, min_volume)
        self.mind = max(0, min_delta)
        self.zones, self.live = [], []
        self.cells, self.close, self.rt = None, None, False
        self.windows = self.backwards = 0
        self.last_close = None                         # cierre de la última ventana cerrada
        self.on_window = None                          # opcional: se llama después de cerrar cada ventana

    def add(self, t, p, vol, side, rt=False):
        """Un evento válido: hora de NinjaTrader (100 ns), precio en ticks, contratos, lado ('BID', 'ASK' u otro) y si llegó en vivo."""
        c = (t // self.period + 1) * self.period
        if self.cells is None or c > self.close:
            self.close_window()
            self.cells, self.close, self.rt = {}, c, False
        elif c < self.close:
            self.backwards += 1                        # la hora retrocedió: se suma en la ventana en curso
        cell = self.cells.get(p)
        if cell is None:
            cell = self.cells[p] = [0, 0, 0]
        cell[0 if side == "BID" else 1 if side == "ASK" else 2] += vol
        if rt:
            self.rt = True

    def close_window(self):
        if self.cells:
            self.feed(self.close, self.cells, self.rt)
        self.cells = None

    def feed(self, close, cells, rt=False):
        """Una ventana completa: cells = {precio en ticks: [ventas, compras, sin lado]}. Primero la vida de las zonas anteriores
        con el rango de la ventana; después, las zonas que nacen de ella."""
        lo, hi = min(cells), max(cells)
        still = []
        for z in self.live:
            touches = lo <= z["hi"] and hi >= z["lo"]
            if z["estado"] == "CERCA":
                if not touches:
                    z["estado"], z["alejada"], z["quedo"] = "ALEJADA", close, "ARRIBA" if lo > z["hi"] else "ABAJO"
                still.append(z)
            elif touches:
                z["estado"], z["probada"] = "PROBADA", close
            else:
                still.append(z)
        self.live = still
        rows = {}
        for p, c in cells.items():
            r = rows.get(p // self.row)
            if r is None:
                r = rows[p // self.row] = [0, 0, 0]
            r[0] += c[0]
            r[1] += c[1]
            r[2] += c[2]
        z, prev = None, None
        for k in sorted(rows):
            r = rows[k]
            total = r[0] + r[1] + r[2]
            if total < self.minv or abs(r[1] - r[0]) < self.mind:
                continue
            if z is None or k != prev + 1:
                z = dict(n=len(self.zones) + 1, cierre=close, lo=k * self.row, hi=0, filas=0, total=0, ventas=0, compras=0, neu=0, mayor=0, estado="CERCA",
                         alejada=None, quedo="", probada=None, rt=rt)
                self.zones.append(z)
                self.live.append(z)
            prev = k
            z["hi"] = k * self.row + self.row - 1
            z["filas"] += 1
            z["total"] += total
            z["ventas"] += r[0]
            z["compras"] += r[1]
            z["neu"] += r[2]
            z["mayor"] = max(z["mayor"], total)
        self.windows += 1
        self.last_close = close
        if self.on_window is not None:
            self.on_window()


def close_fields(close_units):
    """(cierre_nt, cierre_utc, trade_date, tramo) de una hora de cierre en la zona de NinjaTrader, como en el registro del indicador."""
    utc_dt = ncd_ticks.to_dt(ncd_ticks.utc_of(close_units))
    u = amt_levels.from_dt(utc_dt) + close_units % 10
    td, seg, ib, _closed = amt_levels.describe(u - MS)          # el instante anterior al cierre
    return (ncd_ticks.iso(close_units), utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{close_units % SEC:07d}Z", td.isoformat(),
            "ETH" if seg != "RTH" else ("APERTURA" if ib else "RESTO_RTH"))


def predominio(ventas, compras):
    d, sided = compras - ventas, compras + ventas
    if sided <= 0 or abs(d) * 100 < DOMINANCE * sided:
        return "PAREJA"
    return "COMPRAS" if d > 0 else "VENTAS"


def zone_row(z):
    nt, utc, td, tramo = close_fields(z["cierre"])
    return dict(n=z["n"], cierre_nt=nt, cierre_utc=utc, trade_date=td, tramo=tramo, minimo=bt.txt(z["lo"] * TICK), maximo=bt.txt(z["hi"] * TICK), filas=z["filas"],
                contratos=z["total"], ventas=z["ventas"], compras=z["compras"], sin_lado=z["neu"], delta=z["compras"] - z["ventas"],
                predominio=predominio(z["ventas"], z["compras"]), fila_mayor=z["mayor"], estado=z["estado"],
                alejada_nt="" if z["alejada"] is None else ncd_ticks.iso(z["alejada"]), precio_quedo=z["quedo"],
                probada_nt="" if z["probada"] is None else ncd_ticks.iso(z["probada"]),
                minutos_hasta_probada="" if z["probada"] is None else (z["probada"] - z["cierre"]) // (60 * SEC), fuente="RT" if z["rt"] else "HIST")


def write_zone_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(ZCOLS)
        for r in rows:
            w.writerow([r[c] for c in ZCOLS])


def zone_label(minutes, row, minv, mind):
    return (f"filas de {row} tick{'s' if row != 1 else ''} ({bt.txt(row * TICK)} pts) con al menos {minv:,} contratos"
            + (f" y |compras − ventas| de al menos {mind:,}" if mind else "") + f" en {minutes} minuto{'s' if minutes != 1 else ''} de reloj")


# ---------------------------------------------------------------- zonas a la vista (ZS-v0.1, implementación propia)
def select_zones(items, now, top, keep):
    """items = [(sesión, contratos, n, mínimo, máximo, probada)]; 'probada' = cierre de la ventana en la que el precio volvió, o None;
    'now' = cierre de la última ventana cerrada. Devuelve los n que quedan a la vista: de la sesión más nueva a la más vieja y, en
    cada una, de la zona más grande a la más chica."""
    out = []
    if top <= 0:
        return out
    limit = max(0, keep) * 60 * SEC
    alive = [i for i in items if i[5] is None or now - i[5] < limit]
    for ses in sorted({i[0] for i in alive}, reverse=True):
        chosen = []
        for i in sorted((i for i in alive if i[0] == ses), key=lambda i: (-i[1], i[2])):
            if i[5] is None and any(c[5] is None and i[3] <= c[4] and i[4] >= c[3] for c in chosen):
                continue                               # sin probar y pisa a otra sin probar más grande: es el mismo lugar
            chosen.append(i)
            if len(chosen) == top:
                break
        out += [c[2] for c in chosen]
    return out


def items_of_rows(rows):
    """Las filas de un registro de zonas, como las necesita select_zones."""
    return [(r["trade_date"], int(r["contratos"]), int(r["n"]), round(float(r["minimo"]) / TICK), round(float(r["maximo"]) / TICK),
             rafagas.local_units(r["probada_nt"]) if r.get("probada_nt") else None) for r in rows]


def log_selection(zs, top, keep):
    """Conecta a un Zones un registro de la selección: una línea por ventana cerrada, 'cierre,n n n'. Devuelve la lista de líneas."""
    lines, memo = [], {}

    def session(z):
        d = memo.get(z["cierre"])
        if d is None:
            d = memo[z["cierre"]] = close_fields(z["cierre"])[2]
        return d

    def on_window():
        now = zs.last_close
        picked = select_zones([(session(z), z["total"], z["n"], z["lo"], z["hi"], z["probada"]) for z in zs.zones], now, top, keep)
        lines.append(ncd_ticks.iso(now) + "," + " ".join(str(k) for k in picked))

    zs.on_window = on_window
    return lines


def selection_path(zone_csv):
    return (zone_csv[:-4] if zone_csv.lower().endswith(".csv") else zone_csv) + "_destacadas.txt"


def write_selection(path, top, keep, lines):
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(f"{SRULE},{top},{keep}\n" + "".join(x + "\n" for x in lines))


def read_selection(path):
    """(encabezado, líneas) de un registro de selección; (None, []) si no existe."""
    if not os.path.exists(path):
        return None, []
    with open(path, "r", encoding="utf-8-sig") as f:
        rows = [x.rstrip("\r\n") for x in f]
    return (rows[0] if rows else None), rows[1:]


def compare_selection(a_path, b_path):
    """(comparables, ventanas a, ventanas b, líneas distintas, primer ejemplo)."""
    ha, a = read_selection(a_path)
    hb, b = read_selection(b_path)
    if ha is None or hb is None:
        return False, len(a), len(b), 0, ""
    bad = [(x, y) for x, y in zip(a, b) if x != y]
    extra = abs(len(a) - len(b)) + (1 if ha != hb else 0)
    example = f"{bad[0][0]!r} vs {bad[0][1]!r}" if bad else (f"encabezados {ha!r} vs {hb!r}" if ha != hb else "")
    return True, len(a), len(b), len(bad) + extra, example


def zones_capture(path, minutes, row, minv, mind, out_path, top=0, keep=S_KEEP):
    zs = Zones(minutes, row, minv, mind)
    sel = log_selection(zs, top, keep) if top > 0 else None
    fp = run_capture(path, minutes, zs)
    if fp is None:
        print("captura sin las columnas necesarias")
        return 1
    rows = [zone_row(z) for z in zs.zones]       # la última ventana queda sin cerrar, como en el indicador
    write_zone_rows(out_path, rows)
    if sel is not None:
        write_selection(selection_path(out_path), top, keep, sel)
    by = collections.Counter(r["estado"] for r in rows)
    print(f"footprint.py zonas: {fp.events:,} filas ({fp.invalid} inválidas) | {zone_label(minutes, row, minv, mind)}: {len(rows):,} zonas "
          f"({by['CERCA']} cerca, {by['ALEJADA']} alejadas, {by['PROBADA']} probadas), {zs.windows:,} ventanas cerradas, {zs.backwards} eventos con hora que retrocede"
          + (f" | a la vista ({SRULE}, hasta {top} por sesión, {keep} min después de probada): {len(sel):,} ventanas registradas" if sel is not None else ""))
    return 0


def cross_zones(a_path, b_path, report_path=None, label_a="C#", label_b="Python"):
    a, b = bt.load_marks(a_path), bt.load_marks(b_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"CRUCE DE ZONAS DE VOLUMEN ({ZRULE})   footprint.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    for label, path, rows in ((label_a, a_path, a), (label_b, b_path, b)):
        by = collections.Counter(r["estado"] for r in rows)
        say(f"   {label}: {path} ({len(rows):,} zonas, {sum(int(r['contratos']) for r in rows):,} contratos; {by['CERCA']} cerca, {by['ALEJADA']} alejadas, {by['PROBADA']} probadas)")
    diffs, examples = collections.Counter(), []
    for i, (x, y) in enumerate(zip(a, b)):
        for c in ZCOLS:
            if str(x.get(c, "")) != str(y.get(c, "")):
                diffs[c] += 1
                if len(examples) < 8:
                    examples.append(f"      zona {i + 1} ({x.get('cierre_nt', '')} {x.get('minimo', '')}-{x.get('maximo', '')}), {c}: {x.get(c, '')!r} vs {y.get(c, '')!r}")
    ok = len(a) == len(b) and len(a) > 0 and not diffs
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in examples:
            say(e)
    if a:
        pred = collections.Counter(r["predominio"] for r in a)
        say(f"   Predominio: {pred['COMPRAS']} compras · {pred['VENTAS']} ventas · {pred['PAREJA']} parejas (la diferencia no llega al {DOMINANCE} % de lo que tiene lado)")
    say(f"   Campos comparados por zona: {len(ZCOLS)} ({', '.join(ZCOLS)})")
    sel_ok = True
    if os.path.exists(selection_path(a_path)) or os.path.exists(selection_path(b_path)):
        both, wa, wb, bad, example = compare_selection(selection_path(a_path), selection_path(b_path))
        head = read_selection(selection_path(a_path))[0] or read_selection(selection_path(b_path))[0] or ""
        sel_ok = both and bad == 0 and wa > 0
        hp = (head.split(",") + ["?", "?", "?"])[:3]
        say(f"   Zonas a la vista al cerrar cada minuto ({hp[0]}: hasta {hp[1]} por sesión, {hp[2]} min después de probada): "
            f"{label_a} {wa:,} minutos · {label_b} {wb:,} · distintos: {bad:,}" + ("" if both else " · falta uno de los dos registros") + (f" · ejemplo: {example}" if example else ""))
        ok = ok and sel_ok
    say("Resultado: " + ("COINCIDEN (mismas zonas, misma banda, mismos contratos y misma vida)" if ok else "SIN ZONAS QUE COMPARAR" if not a and not b else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def zones_chart_contrast(csv_path, status_path, db_root, report_path=None, detail_path=None):
    """Las zonas que escribió MNQFootprint contra las que salen de los ticks del disco, hasta el último minuto completo del histórico."""
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ZONAS DE LA GRÁFICA CONTRA LOS TICKS DEL DISCO ({ZRULE})   footprint.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st = bt.read_status(status_path)
    a = bt.load_marks(csv_path)

    def done(result, code=1):
        say("Resultado: " + result)
        if report_path:
            with open(report_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        return code

    if st.get("regla") != ZRULE or not st.get("primer_tick_utc"):
        say("   El registro no es de zonas de MNQFootprint o le falta el estado.")
        return done("SIN DATOS")
    minutes, row, minv, mind = (int(st.get(k, "0") or 0) for k in ("minutos", "ticks_por_fila", "minimo_contratos", "minimo_diferencia"))
    say(f"   gráfica: {csv_path} ({len(a):,} zonas) · versión {st.get('version', '?')} · {zone_label(minutes, row, minv, mind)}")
    inst = bt.db_instrument(st.get("instrumento", "").replace(" ", "_"))
    folder = os.path.join(db_root, inst) if inst else None
    if not folder or not os.path.isdir(folder) or minutes < 1 or row < 1 or minv < 1:
        say(f"   No hay carpeta de ticks para {st.get('instrumento', '?')} en {db_root}, o el estado no trae los parámetros.")
        return done("SIN DATOS")
    first = rafagas.nt_of_utc_text(st["primer_tick_utc"])
    last = rafagas.nt_of_utc_text(st["ultimo_tick_utc"])
    last_hist = rafagas.nt_of_utc_text(st["ultimo_historico_utc"]) if st.get("ultimo_historico_utc") else last
    say(f"   ticks que miró el indicador: {st['primer_tick_utc']} → {st['ultimo_tick_utc']} ({st.get('eventos_historicos', '?')} históricos + {st.get('eventos_vivo', '?')} en vivo)")
    try:
        tick, rows, missing = ncd_ticks.ticks_between(folder, first, last + 1)
    except ncd_ticks.NcdError as e:
        say(f"   Ticks del disco no interpretables: {e}")
        return done("SIN DATOS")
    disk_end = rows[-1][0] if rows else first
    period = minutes * 60 * SEC
    cut = ((min(last_hist, disk_end) - SEC) // period) * period      # límite de ventana: lo que cierra hasta acá es histórico y completo
    zs = Zones(minutes, row, minv, mind)
    fp = Footprints(zones=zs, keep_bars=False)
    used = 0
    for r in rows:
        if r[0] >= cut:
            break
        fp.add(None, "HIST_TICKBAR", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK, r[0])
        used += 1
    zs.close_window()                                                # en la gráfica la cerró el primer evento posterior al límite
    exp = [zone_row(z) for z in zs.zones]
    say(f"   disco: {used:,} ticks hasta {ncd_ticks.iso(cut)} (hora de NinjaTrader; último minuto completo del histórico) → {len(exp):,} zonas en {zs.windows:,} minutos con negocios"
        + (f" · {len(missing)} horas sin archivo (mercado cerrado o sin bajar)" if missing else ""))

    def as_of(r):
        """La fila de la gráfica como estaba en el límite: lo que pasó después (en vivo) no se compara."""
        r = dict(r)
        if r.get("probada_nt") and rafagas.local_units(r["probada_nt"]) > cut:
            r["probada_nt"], r["minutos_hasta_probada"], r["estado"] = "", "", "ALEJADA"
        if r.get("alejada_nt") and rafagas.local_units(r["alejada_nt"]) > cut:
            r["alejada_nt"], r["precio_quedo"], r["estado"] = "", "", "CERCA"
        return r

    ah = [as_of(r) for r in a if rafagas.local_units(r["cierre_nt"]) <= cut]
    later = len(a) - len(ah)
    diffs, bad, same = collections.Counter(), [], 0
    detail = []
    for i in range(max(len(ah), len(exp))):
        x = ah[i] if i < len(ah) else None
        y = exp[i] if i < len(exp) else None
        if x is None or y is None:
            detail.append((x, y, "SOLO_EN_DISCO" if x is None else "SOLO_EN_GRAFICA"))
            continue
        d = [c for c in ZCOLS if str(x.get(c, "")) != str(y[c])]
        for c in d:
            diffs[c] += 1
        if d and len(bad) < 8:
            bad.append(f"      zona {x.get('n', '')} ({x.get('cierre_nt', '')}): " + ", ".join(f"{c} {x.get(c, '')} vs {y[c]}" for c in d[:5]))
        same += not d
        detail.append((x, y, "DISTINTA" if d else "COINCIDE"))
    say()
    say(f"   HISTÓRICO (zonas nacidas hasta el límite, con su vida hasta el límite): gráfica {len(ah):,} · disco {len(exp):,} · iguales en todos los campos: {same:,} · "
        f"distintas: {sum(1 for _x, _y, s in detail if s == 'DISTINTA'):,} · solo en la gráfica: {max(0, len(ah) - len(exp)):,} · solo en el disco: {max(0, len(exp) - len(ah)):,}")
    if exp:
        by = collections.Counter(r["estado"] for r in exp)
        pred = collections.Counter(r["predominio"] for r in exp)
        say(f"   En el límite: {by['CERCA']} cerca · {by['ALEJADA']} alejadas (el precio todavía no volvió) · {by['PROBADA']} probadas · "
            f"predominio: {pred['COMPRAS']} compras, {pred['VENTAS']} ventas, {pred['PAREJA']} parejas")
        per = collections.Counter((r["trade_date"], r["tramo"]) for r in exp)
        say("   Zonas por fecha operativa y tramo: " + " · ".join(f"{k[0][5:]} {k[1]} {v}" for k, v in sorted(per.items())))
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in bad:
            say(e)
    elif same:
        say(f"   Campos comparados ({', '.join(ZCOLS)}): todos iguales")
    if later:
        say(f"   Zonas nacidas después del límite: {later:,} (con eventos en vivo; no se comparan: en vivo el sello de hora es otro)")
    sel_ok, sel_note = chart_selection(st, a, say)
    if detail_path:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(ZCOLS + ["comparacion"])
            for x, y, s in detail:
                src = x if x is not None else y
                w.writerow([src.get(c, "") for c in ZCOLS] + [s])
    ok = same > 0 and same == len(ah) == len(exp)
    return done(("SIN ZONAS HISTÓRICAS QUE COMPARAR" if not ah and not exp else "HISTÓRICO COINCIDE" if ok else "HISTÓRICO CON DIFERENCIAS") + sel_note,
                0 if (ok or (not ah and not exp)) and sel_ok else 1)


def chart_selection(st, rows, say):
    """Las zonas que el indicador dejó a la vista (las anota en el estado, del mismo instante que el registro) contra las que salen de
    aplicar ZS-v0.1 acá a las filas de ese registro. Devuelve (bien, texto para el resultado)."""
    if "destacadas_por_sesion" not in st:
        return True, ""
    say()
    top, keep = int(st.get("destacadas_por_sesion") or 0), int(st.get("destacadas_minutos") or 0)
    if st.get("destacadas_regla") != SRULE:
        say(f"   A LA VISTA: el estado trae la regla {st.get('destacadas_regla', '?')!r} y esta herramienta conoce {SRULE}.")
        return False, " · A LA VISTA SIN COMPARAR"
    if top <= 0:
        say("   A LA VISTA: el indicador está mostrando todas las zonas (zonas a la vista por sesión = 0); no hay selección que comparar.")
        return True, ""
    if str(len(rows)) != st.get("zonas", ""):
        say(f"   A LA VISTA: el registro tiene {len(rows)} zonas y el estado dice {st.get('zonas', '?')}: son de momentos distintos (el indicador estaba escribiendo). Volver a correr.")
        return False, " · A LA VISTA SIN COMPARAR"
    if not st.get("destacadas_al"):
        say("   A LA VISTA: todavía no cerró ninguna ventana.")
        return True, ""
    now = rafagas.local_units(st["destacadas_al"])
    got = [int(x) for x in st.get("destacadas", "").split(";") if x]
    exp = select_zones(items_of_rows(rows), now, top, keep)
    same = got == exp
    by_n = {int(r["n"]): r for r in rows}
    say(f"   A LA VISTA ({SRULE}: hasta {top} por sesión entre las que el precio todavía no volvió a tocar, más {keep} min después de probadas), al cierre de {st['destacadas_al']} "
        f"(hora de NinjaTrader): el indicador dejó {len(got)} de {len(rows)} · la cuenta hecha acá con su registro: {len(exp)} · " + ("LAS MISMAS, EN EL MISMO ORDEN" if same else "DISTINTAS"))
    if not same:
        say(f"      indicador: {got}")
        say(f"      acá:       {exp}")
    for k in got:
        r = by_n.get(k)
        if r is None:
            say(f"      zona {k}: no está en el registro")
            same = False
            continue
        say(f"      {r['trade_date'][5:]} {r['cierre_nt'][11:16]}  {r['minimo']}-{r['maximo']}  {int(r['contratos']):>6,} contratos  Δ {int(r['delta']):+,}  {r['predominio']:<7}  "
            + ("sin probar" if r["estado"] != "PROBADA" else f"probada {r['probada_nt'][11:16]} (queda como contorno)"))
    return same, " · A LA VISTA COINCIDE" if same else " · A LA VISTA CON DIFERENCIAS"


Z_TABLE = (400, 500, 600, 700, 800, 1000, 1200)
Z_DELTAS = (100, 150, 200, 250, 300)


def session_windows(folder, d, minutes=Z_MINUTES):
    """Ventanas de la fecha operativa d (de 18:00 ET del día anterior a 17:00 ET) desde los ticks del disco, en orden:
    ([(cierre, {precio en ticks: [ventas, compras, sin lado]})], ticks leídos, archivos que faltan). Camino rápido para las tablas:
    el lado sale de la cotización de cada tick, sin la ventana de cotización sintética."""
    prev = (datetime.strptime(d, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    tick, rows, missing = ncd_ticks.ticks_between(folder, bt.nt_of_ny(prev, 18, 0), bt.nt_of_ny(d, 17, 0))
    period = minutes * 60 * SEC
    wins, order = {}, []
    for r in rows:
        c = (r[0] // period + 1) * period
        w = wins.get(c)
        if w is None:
            w = wins[c] = {}
            order.append(c)
        cell = w.get(r[1])
        if cell is None:
            cell = w[r[1]] = [0, 0, 0]
        s = rafagas.tick_side(r[1], r[3], r[4])
        cell[0 if s == "B" else 1 if s == "A" else 2] += r[2]
    order.sort()
    return [(c, wins[c]) for c in order], len(rows), missing


def pctl(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0


def zones_table(db_root, hist_path, ev_dir, last=15, minutes=Z_MINUTES, row=Z_ROW):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ZONAS DE VOLUMEN GRANDE ({ZRULE}): CUÁNTAS HAY SEGÚN EL UMBRAL Y CUÁNTO VIVEN   footprint.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"Regla: al cerrar cada minuto de reloj, las filas de {row} ticks ({bt.txt(row * TICK)} pts) con total >= umbral son filas grandes; las contiguas forman una zona.")
    say("Vida: CERCA -> ALEJADA con el primer minuto posterior cuyo rango queda entero fuera de la banda -> PROBADA con el primer minuto posterior que la toca.")
    say("Datos: ticks individuales del disco de NinjaTrader (db\\tick, solo lectura), fechas con sesión regular completa según historia_niveles.csv. Cada fecha")
    say("operativa se mira entera (18:00 ET del día anterior a 17:00 ET) y por separado: acá ninguna zona pasa de un día al siguiente (en la gráfica sí).")
    say("Son frecuencias y tiempos. NO es una medida de resultado: no dice qué hace el precio cuando vuelve a una zona.")
    dates = rafagas.rth_dates(hist_path, db_root, last)
    if not dates:
        say("Sin fechas con RTH completa y ticks en el disco.")
        return 1
    sessions = []
    folders = {}
    row_tot, row_max, row_delta = [], [], []
    delta_counts = collections.Counter()
    for d, folder, _h in dates:
        try:
            wins, n, missing = session_windows(folder, d, minutes)
        except ncd_ticks.NcdError as e:
            say(f"   {d}: archivo de ticks no interpretable ({e}); se omite")
            continue
        a, b = bt.nt_of_ny(d, 9, 30), bt.nt_of_ny(d, 16, 0)
        if not any(a < c <= b for c, _w in wins):
            say(f"   {d}: sin ticks de la sesión regular en el disco; se omite")
            continue
        sessions.append((d, wins, a, b))
        folders[d] = folder
        for c, w in wins:
            if not (a < c <= b):
                continue
            rows = {}
            for p, x in w.items():
                r = rows.setdefault(p // row, [0, 0, 0])
                r[0] += x[0]; r[1] += x[1]; r[2] += x[2]
            tots = [r[0] + r[1] + r[2] for r in rows.values()]
            row_tot += tots
            row_max.append(max(tots))
            for r in rows.values():
                dd = abs(r[1] - r[0])
                row_delta.append(dd)
                for k in Z_DELTAS:
                    if dd >= k:
                        delta_counts[k] += 1
    ns = len(sessions)
    if not ns:
        say("Sin sesiones para medir.")
        return 1
    say(f"Sesiones: {ns} ({sessions[0][0]} a {sessions[-1][0]}).")
    say()
    say(f"Cuánto se negocia en una fila de {bt.txt(row * TICK)} pts en un minuto (sesión regular, {len(row_tot):,} filas con negocios):")
    say(f"   mediana {pctl(row_tot, .5):,} · 9 de cada 10 tienen menos de {pctl(row_tot, .9):,} · 99 de cada 100, menos de {pctl(row_tot, .99):,} · 999 de cada 1.000, menos de {pctl(row_tot, .999):,} · la mayor, {max(row_tot):,}")
    say(f"   la fila más grande de cada minuto: mediana {pctl(row_max, .5):,} · p90 {pctl(row_max, .9):,} · p99 {pctl(row_max, .99):,}")
    say(f"   |compras − ventas| de una fila: mediana {pctl(row_delta, .5):,} · p90 {pctl(row_delta, .9):,} · p99 {pctl(row_delta, .99):,} · filas por sesión con al menos "
        + " / ".join(f"{k}: {delta_counts[k] / ns:.0f}" for k in Z_DELTAS))
    say()
    say("umbral   zonas por sesión regular      por hora           en ETH    ancho en filas   predominio (%)           de las nacidas en la sesión regular (%)                            minutos hasta      zonas sin probar a la vez")
    say("         mín / mediana / máx      apertura   resto       (mediana)  mediana / p90   compras/ventas/pareja    probada en <=5 / <=15 / <=60 min / en el día   no volvió ese día   volver med / p90    mediana / p90 / máx")
    out_rows = []
    for t in Z_TABLE:
        per, ape, res, eth, widths = [], 0, 0, [], []
        pred = collections.Counter()
        w5 = w15 = w60 = tested = noreturn = never = total = 0
        waits, alive = [], []
        for d, wins, a, b in sessions:
            zs = Zones(minutes, row, t, 0)
            for c, w in wins:
                zs.feed(c, w)
                if a < c <= b:
                    alive.append(len(zs.live))
            born = [z for z in zs.zones if a < z["cierre"] <= b]
            per.append(len(born))
            eth.append(len(zs.zones) - len(born))
            for z in born:
                total += 1
                if z["cierre"] <= a + 3600 * SEC:
                    ape += 1
                else:
                    res += 1
                widths.append(z["filas"])
                pred[predominio(z["ventas"], z["compras"])] += 1
                if z["estado"] == "PROBADA":
                    m = (z["probada"] - z["cierre"]) // (60 * SEC)
                    tested += 1
                    waits.append(m)
                    w5 += m <= 5
                    w15 += m <= 15
                    w60 += m <= 60
                elif z["estado"] == "ALEJADA":
                    noreturn += 1
                else:
                    never += 1
        pc = lambda x: 100.0 * x / max(1, total)
        med = sorted(per)[len(per) // 2] if len(per) % 2 else (sorted(per)[len(per) // 2 - 1] + sorted(per)[len(per) // 2]) / 2
        say(f"{t:>6,}   {min(per):>4} / {med:>6g} / {max(per):>4}     {ape / ns:>7.1f}   {res / ns / 5.5:>6.1f}     {pctl(eth, .5):>6}       {pctl(widths, .5):>3} / {pctl(widths, .9):<3}     "
            f"{pc(pred['COMPRAS']):>4.0f} / {pc(pred['VENTAS']):>3.0f} / {pc(pred['PAREJA']):>3.0f}          {pc(w5):>4.0f} / {pc(w15):>3.0f} / {pc(w60):>3.0f} / {pc(tested):>3.0f}"
            f"                          {pc(noreturn):>4.0f}             {pctl(waits, .5):>3} / {pctl(waits, .9):<3}         {pctl(alive, .5):>3} / {pctl(alive, .9):>3} / {max(alive) if alive else 0:>3}")
        out_rows.append([t, ns, min(per), med, max(per), round(ape / ns, 2), round(res / ns / 5.5, 2), pctl(eth, .5), pctl(widths, .5), pctl(widths, .9),
                         round(pc(pred["COMPRAS"]), 1), round(pc(pred["VENTAS"]), 1), round(pc(pred["PAREJA"]), 1), round(pc(w5), 1), round(pc(w15), 1), round(pc(w60), 1),
                         round(pc(tested), 1), round(pc(noreturn), 1), round(pc(never), 1), pctl(waits, .5), pctl(waits, .9), pctl(alive, .5), pctl(alive, .9), max(alive) if alive else 0])
    say()
    say(f"Lectura: 'apertura' = 09:30-10:30 ET; 'resto' = 10:30-16:00 ET. 'Predominio': COMPRAS o VENTAS si la diferencia llega al {DOMINANCE} % de lo que tiene lado.")
    say("'No volvió ese día': se alejó y el precio no volvió a tocarla antes de las 17:00 ET. 'Zonas sin probar a la vez': las que están CERCA o ALEJADAS")
    say("al cierre de cada minuto de la sesión regular (lo que habría dibujado relleno en la gráfica en ese momento).")
    say(f"Zonas por fecha con umbral {Z_MINVOL:,}: " + " · ".join(f"{d[5:]} {sum(1 for z in _zones_of(wins, minutes, row, Z_MINVOL) if a < z['cierre'] <= b)}" for d, wins, a, b in sessions))
    selection_table(sessions, folders, minutes, row, say)
    os.makedirs(ev_dir, exist_ok=True)
    with open(os.path.join(ev_dir, "footprint_zonas.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["umbral", "sesiones", "zonas_rth_min", "zonas_rth_mediana", "zonas_rth_max", "apertura_por_hora", "resto_por_hora", "eth_mediana", "filas_mediana", "filas_p90",
                    "pct_compras", "pct_ventas", "pct_pareja", "pct_probada_5min", "pct_probada_15min", "pct_probada_60min", "pct_probada_dia", "pct_no_volvio", "pct_nunca_se_alejo",
                    "minutos_volver_mediana", "minutos_volver_p90", "sin_probar_a_la_vez_mediana", "sin_probar_a_la_vez_p90", "sin_probar_a_la_vez_max"])
        w.writerows(out_rows)
    with open(os.path.join(ev_dir, "footprint_zonas.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


S_LOOK = 5          # sesiones cargadas en la gráfica para medir las zonas a la vista


def selection_table(sessions, folders, minutes, row, say, minv=Z_MINVOL, top=S_TOP, keep=S_KEEP, look=S_LOOK):
    """Cuántos rectángulos quedan en la gráfica con la regla ZS-v0.1. Para cada sesión que tiene look-1 anteriores en la lista (del
    mismo contrato) arma las zonas de cero con esas look sesiones, como una gráfica que las tuviera cargadas, y cuenta al cierre de
    cada minuto de la sesión regular de la última. Solo cuenta rectángulos: no mide resultado."""
    say()
    say(f"ZONAS A LA VISTA ({SRULE}) con umbral {minv:,}: hasta {top} por sesión entre las que el precio todavía no volvió a tocar, más {keep} min después de probadas.")
    say(f"Gráfica armada con {look} sesiones seguidas de la lista (las fechas que la lista no trae no se miran); se cuenta al cierre de cada minuto de la sesión regular de la última.")
    limit = keep * 60 * SEC
    per = []
    for si in range(look - 1, len(sessions)):
        group = sessions[si - look + 1: si + 1]
        if len({folders[g[0]] for g in group}) != 1:
            continue                                     # cambio de contrato dentro del grupo: los precios no son comparables
        d, _wins, a, b = group[-1]
        zs = Zones(minutes, row, minv, 0)
        ses_of = {}
        n_all, n_live, n_sel, n_today, seen, changes, prev, mins = [], [], [], [], set(), 0, None, 0
        for gd, wins, _a, _b in group:
            for c, w in wins:
                ses_of[c] = gd
                zs.feed(c, w)
                if gd != d or not (a < c <= b):
                    continue
                items = [(ses_of[z["cierre"]], z["total"], z["n"], z["lo"], z["hi"], z["probada"]) for z in zs.zones if z["probada"] is None or c - z["probada"] < limit]
                sel = select_zones(items, c, top, keep)
                today = {z["n"] for z in zs.zones if ses_of[z["cierre"]] == d}
                n_all.append(len(zs.zones))
                n_live.append(len(zs.live))
                n_sel.append(len(sel))
                n_today.append(sum(1 for k in sel if k in today))
                seen.update(k for k in sel if k in today)
                mins += 1
                if prev is not None and set(sel) != prev:
                    changes += 1
                prev = set(sel)
        born = sum(1 for z in zs.zones if ses_of[z["cierre"]] == d and a < z["cierre"] <= b)
        per.append(dict(d=d, all=n_all, live=n_live, sel=n_sel, today=n_today, seen=len(seen), born=born, changes=changes, mins=mins))
    if not per:
        say(f"   Sin {look} sesiones seguidas del mismo contrato: no se mide.")
        return
    flat = lambda k: [x for o in per for x in o[k]]
    med = lambda xs: pctl(xs, .5)
    say(f"Sesiones medidas: {len(per)} ({per[0]['d']} a {per[-1]['d']}), {sum(o['mins'] for o in per):,} minutos.")
    say("   rectángulos en la gráfica a la vez            mediana /  p90 /  máx")
    say(f"   todas las zonas (zonas a la vista = 0)          {med(flat('all')):>5} / {pctl(flat('all'), .9):>4} / {max(flat('all')):>4}")
    say(f"   solo las que el precio todavía no volvió a tocar {med(flat('live')):>4} / {pctl(flat('live'), .9):>4} / {max(flat('live')):>4}")
    say(f"   con la regla ({top} por sesión)                    {med(flat('sel')):>5} / {pctl(flat('sel'), .9):>4} / {max(flat('sel')):>4}     de ellas, de la sesión del día: "
        f"{med(flat('today'))} / {pctl(flat('today'), .9)} / {max(flat('today'))}")
    say(f"   Zonas de la sesión regular del día que llegan a estar a la vista en algún minuto: mediana {med([o['seen'] for o in per])} de {med([o['born'] for o in per])} "
        f"(entre {min(o['seen'] for o in per)} y {max(o['seen'] for o in per)}): cuando el precio vuelve a una, su lugar lo toma la siguiente más grande.")
    say(f"   Minutos de la sesión regular en los que cambia el conjunto a la vista: mediana {med([o['changes'] for o in per])} de {med([o['mins'] for o in per])}.")
    say("   Por fecha (zonas del día → llegaron a estar a la vista · rectángulos a la vez, mediana): "
        + " · ".join(f"{o['d'][5:]} {o['born']}→{o['seen']} · {med(o['sel'])}" for o in per))
    say("Los rectángulos de sesiones anteriores suelen quedar lejos del precio: están en la cuenta aunque no entren en la pantalla.")


def _zones_of(wins, minutes, row, minv):
    zs = Zones(minutes, row, minv, 0)
    for c, w in wins:
        zs.feed(c, w)
    return zs.zones


# ---------------------------------------------------------------- captura sintética
def synth_rows(seed=20261202, n=30000):
    """Filas con el formato de _trades.csv pensadas para la huella: muchas velas de 1 minuto, eventos justo en el límite, horas que
    retroceden, los tres lados, inválidos y un tramo con cotización sintética. SINTÉTICO: solo para controlar el cálculo."""
    rng = random.Random(seed)
    rows = []
    t = amt_levels.parse_utc("2026-11-24T14:28:57.0000000Z")
    px = 26000.0
    seq = 0

    def emit(src, t, p, v, ab, aa):
        nonlocal seq
        seq += 1
        dt = amt_levels.to_dt(t)
        frac = f"{t % amt_levels.UNIT:07d}"
        utc = dt.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac + "Z"
        nt = (dt - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
        ny = amt_levels.ny_from_utc(t)
        td, seg, ib, _ = amt_levels.describe(t)
        c = [""] * 26
        c[0], c[1], c[2], c[3], c[4] = str(seq), src, nt, utc, ny.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
        c[7], c[8] = bt.txt(p), str(v)
        c[9] = "ATTACHED" if ab is not None else "NONE"
        c[15], c[16] = bt.txt(ab), bt.txt(aa)
        c[17], c[18], c[19], c[20] = "NA", "UNCLASSIFIED", "SINTETICO", "NONE"
        c[21], c[22], c[23], c[24] = td.isoformat(), seg, "1" if ib else "0", "REGULAR"
        rows.append(",".join(c))

    minute = 60 * amt_levels.UNIT
    while len(rows) < n:
        src = "RT_LIVE" if len(rows) >= n * 0.8 else "HIST_TICKBAR"
        r = rng.random()
        if r < 0.50:
            pass                                               # misma hora
        elif r < 0.93:
            t += rng.choice((1, 4, 12, 40, 250, 900)) * MS
        elif r < 0.96:
            t = (t // minute + 1) * minute                     # justo en el límite: es de la vela siguiente
        elif r < 0.98:
            t = (t // minute + 1) * minute - 1                 # una unidad antes del límite: todavía es de esta vela
        else:
            t -= rng.choice((3, 60, 2500)) * MS                # la hora retrocede (a veces a la vela anterior)
        px += rng.choice((-0.5, -0.25, 0, 0, 0, 0.25, 0.5))
        if rng.random() < 0.01:
            px += rng.choice((-12.0, 9.5))                     # salto de precio: la vela crece lejos
        v = rng.choice((1, 1, 1, 1, 2, 3, 5, 12, 40))
        k = rng.random()
        if k < 0.46:
            ab, aa = px - 0.25, px                             # compra (al ask)
        elif k < 0.92:
            ab, aa = px, px + 0.25                             # venta (al bid)
        elif k < 0.94:
            ab, aa = px - 0.5, px - 0.25                       # por encima del ask
        elif k < 0.96:
            ab, aa = px - 0.25, px + 0.25                      # dentro del spread
        elif k < 0.975:
            ab, aa = px, px                                    # bloqueada
        elif k < 0.985:
            ab, aa = None, None                                # sin cotización
        elif k < 0.992:
            ab, aa = px - 0.1, px                              # fuera de la grilla
        else:
            ab, aa = px + 0.25, px                             # cruzada
        bad = rng.random()
        emit(src, t, px + (0.1 if bad < 0.003 else 0), 0 if 0.003 <= bad < 0.006 else v, ab, aa)
        if rng.random() < 0.0007:                              # tramo con la firma de sustitución en todos los eventos
            for j in range(rng.choice((510, 640))):
                t += rng.choice((0, 2, 30)) * MS
                emit(src, t, px, 1 + j % 3, px, px + 0.25)
    return rows


def generate(out, n=30000):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "SYNTHETIC_footprint_trades.csv")
    rows = synth_rows(n=n)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(bt.TRADE_HEADER + "\n" + "\n".join(rows) + "\n")
    parts = []
    for minutes in (1, 5):
        fp = run_capture(path, minutes)
        out_rows = [bar_row(k, b) for k, b in fp.bars.items()]
        write_rows(os.path.join(out, f"SYNTHETIC_footprint_py_m{minutes}.csv"), out_rows)
        parts.append(f"{minutes} min: {len(out_rows)} velas, {fp.volume:,} contratos, {sum(r['sin_lado'] for r in out_rows):,} sin lado, {fp.synthetic} sintéticos, "
                     f"{fp.backwards} con hora que retrocede, {sum(1 for r in out_rows if r['deseq1_compra'] + r['deseq1_venta'] > 0)} con desequilibrio")
    print(f"footprint.py: captura SINTÉTICA de {len(rows):,} filas | " + " | ".join(parts))
    parts = []
    for case in ZSYNTH:
        zs = Zones(*case)
        top, keep = SSYNTH[ZSYNTH.index(case)]
        sel = log_selection(zs, top, keep)
        run_capture(path, case[0], zs)
        zr = [zone_row(z) for z in zs.zones]
        write_zone_rows(os.path.join(out, f"SYNTHETIC_zonas_py_{zname(case)}.csv"), zr)
        write_selection(selection_path(os.path.join(out, f"SYNTHETIC_zonas_py_{zname(case)}.csv")), top, keep, sel)
        by = collections.Counter(r["estado"] for r in zr)
        parts.append(f"{zname(case)}: {len(zr)} zonas ({by['CERCA']} cerca, {by['ALEJADA']} alejadas, {by['PROBADA']} probadas; {sum(1 for r in zr if r['filas'] > 1)} de varias filas, "
                     f"{sum(1 for r in zr if r['predominio'] != 'PAREJA')} con predominio)")
    print("footprint.py: zonas esperadas (minutos_fila_umbral_diferencia) | " + " | ".join(parts))
    return 0


ZSYNTH = ((1, 4, 20, 0), (1, 4, 30, 10), (1, 1, 15, 0), (5, 4, 60, 0))      # (minutos, ticks por fila, mínimo de contratos, mínimo de diferencia)
SSYNTH = ((3, 4), (5, 15), (2, 0), (4, 10))                                 # para cada caso: (zonas a la vista por sesión, minutos después de probada)


def zname(case):
    return "m%d_f%d_u%d_d%d" % case


def compare_synth(out):
    code = 0
    for case in ZSYNTH:
        got = os.path.join(out, f"obtenido_zonas_{zname(case)}.csv")
        exp = os.path.join(out, f"SYNTHETIC_zonas_py_{zname(case)}.csv")
        if not os.path.exists(got):
            print(f"falta {got}")
            return 1
        a, b = bt.load_marks(got), bt.load_marks(exp)
        diffs = sum(1 for x, y in zip(a, b) for c in ZCOLS if str(x.get(c, "")) != str(y.get(c, "")))
        ok = len(a) == len(b) and len(a) > 0 and diffs == 0
        print(f"   zonas {zname(case)}: C# {len(a)} zonas, Python {len(b)} | campos distintos {diffs}" + ("" if ok else "   <-- DIFERENCIAS"))
        if not ok:
            code = 1
        both, wa, wb, bad, example = compare_selection(selection_path(got), selection_path(exp))
        ok = both and bad == 0 and wa > 0
        top, keep = SSYNTH[ZSYNTH.index(case)]
        print(f"   a la vista {zname(case)} (hasta {top} por sesión, {keep} min): C# {wa} ventanas, Python {wb} | distintas {bad}"
              + ("" if ok else "   <-- DIFERENCIAS" + ("" if both else " (falta un registro)") + (f" · {example}" if example else "")))
        if not ok:
            code = 1
    for minutes in (1, 5):
        got = os.path.join(out, f"obtenido_m{minutes}.csv")
        exp = os.path.join(out, f"SYNTHETIC_footprint_py_m{minutes}.csv")
        if not os.path.exists(got):
            print(f"falta {got}")
            return 1
        a, b = bt.load_marks(got), bt.load_marks(exp)
        diffs = sum(1 for x, y in zip(a, b) for c in COLS if str(x.get(c, "")) != str(y.get(c, "")))
        ok = len(a) == len(b) and len(a) > 0 and diffs == 0
        print(f"   velas de {minutes} min: C# {len(a)} velas, Python {len(b)} | campos distintos {diffs}" + ("" if ok else "   <-- DIFERENCIAS"))
        if not ok:
            code = 1
    print("Resultado: " + ("COINCIDEN (todas las velas, todos los campos y todas las celdas, con velas de 1 y de 5 minutos; todas las zonas con su vida; "
                           "y las zonas a la vista al cerrar cada ventana)" if code == 0 else "DIFERENCIAS"))
    return code


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails, done = [], [0]

    def check(cond, name):
        done[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    fp = Footprints()
    for p, v, ab, aa in ((26000.25, 5, 26000.0, 26000.25), (26000.25, 7, 26000.0, 26000.25), (26000.25, 4, 26000.25, 26000.5), (26000.0, 9, 26000.0, 26000.25),
                         (26000.5, 2, 26000.25, 26000.75)):
        fp.add("a", "HIST_TICKBAR", p, v, ab, aa)
    c = fp.bars["a"]["cells"]
    check(c[104001] == [4, 12, 0] and c[104000] == [9, 0, 0] and c[104002] == [0, 0, 2] and fp.volume == 27, "celdas: ventas, compras y sin lado por precio")
    check(not fp.add("a", "HIST_TICKBAR", 26000.25, 0, 26000.0, 26000.25) and not fp.add("a", "HIST_TICKBAR", 26000.1, 5, 26000.0, 26000.25) and fp.invalid == 2 and fp.volume == 27,
          "volumen cero o precio fuera de la grilla: ignorados")
    cells = {100: [10, 2, 0], 101: [5, 30, 0], 102: [40, 29, 0], 103: [9, 13, 0]}
    first, r1 = rows_of(cells, 1)
    check(first == 100 and imbalances(r1, 3.0, 10) == ([1, 2], [2]) and imbalances(r1, 3.01, 10)[0] == [2] and imbalances(r1, 0, 10) == ([], []), "desequilibrios en diagonal")
    check(imbalances([[0, 12, 0], [0, 12, 0], [15, 0, 0]], 3.0, 10) == ([1], []), "desequilibrios contra cero y en los extremos")
    g = {103: [1, 0, 0], 104: [0, 10, 0], 105: [20, 0, 0], 107: [0, 0, 3], 108: [0, 7, 0]}
    first4, r4 = rows_of(g, 4)
    check(first4 == 25 and r4 == [[1, 0, 0], [20, 10, 3], [0, 7, 0]] and poc_row(r4) == 1, "filas de 4 ticks")
    check(poc_row(rows_of({100: [0, 5, 0], 101: [0, 4, 0], 102: [5, 0, 0]}, 1)[1]) == 0, "POC con empate: el precio más bajo")
    h = lambda cells: checksum(cells)
    check(h({100: [0, 7, 0], 101: [3, 0, 0]}) == h({101: [3, 0, 0], 100: [0, 7, 0]}) and h({100: [0, 7, 0], 101: [3, 0, 0]}) != h({100: [7, 0, 0], 101: [3, 0, 0]})
          and h({}) == FNV_OFFSET and h({100: [0, 7, 0], 101: [3, 0, 0], 99: [0, 0, 0]}) == h({100: [0, 7, 0], 101: [3, 0, 0]}), "huella digital: depende solo de las celdas con volumen")
    check(f"{h({100: [0, 7, 0], 101: [3, 0, 0]}):016x}" == "3ce157053bdf2fc0", "huella digital: valor de referencia (el mismo que comprueba FootprintCheck en C#)")
    m = 60 * SEC
    t = rafagas.local_units("2026-11-24T11:31:00.0000000")
    check(close_of(t, 1) == t + m and close_of(t - 1, 1) == t and close_of(t + m - 1, 1) == t + m and close_of(rafagas.local_units("2026-11-24T11:35:00.0000000"), 5)
          == rafagas.local_units("2026-11-24T11:40:00.0000000"), "un evento justo en el límite es de la vela siguiente")
    row = bar_row(t, dict(cells=cells, n=8, rt=False), 138)
    check(row["cierre_nt"] == "2026-11-24T11:31:00.0000000" and row["cierre_utc"] == "2026-11-24T14:31:00.0000000Z" and row["trade_date"] == "2026-11-24" and row["tramo"] == "APERTURA"
          and row["sigma"] == 138 and row["delta"] == 10 and row["ventas"] == 64 and row["compras"] == 74 and row["minimo"] == "25" and row["maximo"] == "25.75" and row["poc"] == "25.5"
          and row["poc4"] == "25" and row["deseq1_compra"] == 2 and row["deseq1_venta"] == 1 and row["deseq4_compra"] == 0 and row["fuente"] == "HIST" and row["volumen_vela"] == 138,
          "fila del registro de una vela")
    check(bar_row(t - m, dict(cells=cells, n=8, rt=True))["tramo"] == "ETH" and bar_row(t - m, dict(cells=cells, n=8, rt=True))["fuente"] == "RT", "la vela que cierra 09:30:00 ET no es de la sesión regular")
    s = Footprints()
    for i in range(520):
        s.add("a", "HIST_TICKBAR", 26000.0, 1, 26000.0, 26000.25)
    check(s.bars["a"]["cells"][104000] == [499, 0, 21] and s.synthetic == 21, "cotización sintética: desde el evento 500, sin lado")
    rows = synth_rows(n=3000)
    check(rows == synth_rows(n=3000) and len(rows) >= 3000, "captura sintética determinista")

    # Zonas de volumen grande (ZV-v0.1). t = 11:31:00 de NinjaTrader: la primera ventana cierra 11:32.
    s1 = SEC
    z = Zones(1, 4, 20, 0)
    for dt, p, v, side in ((1, 400, 30, "ASK"), (2, 401, 5, "BID"), (3, 404, 25, "BID"), (4, 408, 3, "ASK"), (5, 416, 22, "ASK")):
        z.add(t + dt * s1, p, v, side)
    check(z.zones == [] and z.windows == 0, "zonas: la ventana en curso no produce zonas hasta cerrar")
    z.add(t + m, 430, 1, "BID")                           # justo en el límite: ya es de la ventana siguiente, y cierra la primera
    a1, a2 = z.zones[0], z.zones[1]
    check(len(z.zones) == 2 and (a1["n"], a1["lo"], a1["hi"], a1["filas"], a1["total"], a1["ventas"], a1["compras"], a1["mayor"], a1["estado"]) == (1, 400, 407, 2, 60, 30, 30, 35, "CERCA")
          and (a2["n"], a2["lo"], a2["hi"], a2["filas"], a2["total"], a2["compras"], a2["estado"]) == (2, 416, 419, 1, 22, 22, "CERCA") and z.windows == 1,
          "zonas: filas grandes contiguas forman una zona; una fila chica en el medio las separa")
    z.add(t + 2 * m + s1, 419, 1, "ASK")                  # cierra la ventana 2 (rango 430-430): las dos quedan alejadas, con el precio arriba
    check(a1["estado"] == "ALEJADA" and a1["quedo"] == "ARRIBA" and a1["alejada"] == t + 2 * m and a2["estado"] == "ALEJADA", "zonas: un minuto entero fuera de la banda -> ALEJADA")
    z.add(t + 2 * m + 2 * s1, 412, 1, "BID")
    z.add(t + 3 * m + s1, 407, 1, "BID")                  # cierra la ventana 3 (rango 412-419): toca la segunda, no la primera
    check(a2["estado"] == "PROBADA" and a2["probada"] == t + 3 * m and a1["estado"] == "ALEJADA" and len(z.live) == 1, "zonas: el primer minuto que vuelve a tocar la banda -> PROBADA")
    z.add(t + 4 * m + s1, 500, 1, "ASK")                  # cierra la ventana 4 (rango 407-407): toca el borde de la primera
    z.add(t + s1, 500, 1, "ASK")                          # hora que retrocede: se suma en la ventana en curso
    check(a1["estado"] == "PROBADA" and a1["probada"] == t + 4 * m and z.live == [] and z.windows == 4 and z.backwards == 1 and len(z.zones) == 2,
          "zonas: tocar el borde de la banda cuenta; la hora que retrocede no abre una ventana vieja")
    zr = zone_row(a1)
    check([str(zr[c]) for c in ZCOLS] == ["1", "2026-11-24T11:32:00.0000000", "2026-11-24T14:32:00.0000000Z", "2026-11-24", "APERTURA", "100", "101.75", "2", "60", "30", "30", "0", "0",
                                          "PAREJA", "35", "PROBADA", "2026-11-24T11:33:00.0000000", "ARRIBA", "2026-11-24T11:35:00.0000000", "3", "HIST"], "zonas: fila del registro")
    zr = zone_row(a2)
    check((zr["predominio"], zr["estado"], zr["probada_nt"], zr["minutos_hasta_probada"], zr["minimo"], zr["maximo"]) == ("COMPRAS", "PROBADA", "2026-11-24T11:34:00.0000000", 2, "104", "104.75"),
          "zonas: segunda zona, probada a los 2 minutos")
    z = Zones(1, 4, 20, 0)
    z.add(t + s1, 400, 20, "BID", True)
    z.add(t + m + s1, 403, 1, "ASK")                      # el minuto siguiente toca la banda: sigue CERCA
    z.add(t + 2 * m + s1, 399, 1, "ASK")
    b1 = z.zones[0]
    check(b1["estado"] == "CERCA" and b1["rt"] and zone_row(b1)["fuente"] == "RT" and zone_row(b1)["predominio"] == "VENTAS", "zonas: mientras los minutos siguientes tocan la banda sigue CERCA")
    z.add(t + 3 * m + s1, 410, 1, "ASK")                  # cierra la ventana 3 (399): fuera, por debajo
    check(b1["estado"] == "ALEJADA" and b1["quedo"] == "ABAJO" and b1["alejada"] == t + 3 * m, "zonas: alejada con el precio por debajo")
    z.add(t + 4 * m + s1, 390, 1, "ASK")                  # cierra la ventana 4 (410): fuera por arriba; no cambia nada
    z.add(t + 5 * m + s1, 395, 1, "ASK")                  # cierra la ventana 5 (390)
    z.add(t + 5 * m + 2 * s1, 404, 1, "ASK")              # ventana 6: rango 395-404, cruza la banda sin negociar adentro
    z.close_window()
    check(b1["quedo"] == "ABAJO" and b1["estado"] == "PROBADA" and b1["probada"] == t + 6 * m and z.windows == 6, "zonas: un minuto cuyo rango cruza la banda la da por probada")
    z = Zones(1, 4, 20, 10)
    for p, v, side in ((400, 15, "BID"), (400, 20, "ASK"), (404, 5, "BID"), (404, 30, "ASK"), (408, 40, "BID"), (409, 29, "ASK"), (416, 30, "BID"), (417, 20, "ASK"), (418, 9, "INDETERMINADO")):
        z.add(t + s1, p, v, side)
    z.close_window()
    check([(q["lo"], q["hi"], q["total"], q["ventas"], q["compras"], q["neu"]) for q in z.zones] == [(404, 411, 104, 45, 59, 0), (416, 419, 59, 30, 20, 9)],
          "zonas: con mínimo de diferencia, la fila grande pero pareja no cuenta")
    check(predominio(45, 55) == "COMPRAS" and predominio(46, 55) == "PAREJA" and predominio(55, 45) == "VENTAS" and predominio(0, 0) == "PAREJA" and predominio(0, 7) == "COMPRAS",
          "zonas: predominio desde el 10 % justo")
    z = Zones(5, 1, 10, 0)
    t35 = rafagas.local_units("2026-11-24T11:35:00.0000000")
    z.add(t35 - 1, 400, 10, "ASK")
    z.add(t35, 401, 10, "BID")
    z.add(t35 + 5 * m, 500, 1, "BID")
    check([(q["cierre"], q["lo"], q["hi"]) for q in z.zones] == [(t35, 400, 400), (t35 + 5 * m, 401, 401)] and z.zones[0]["estado"] == "ALEJADA" and z.zones[0]["quedo"] == "ARRIBA",
          "zonas: ventanas de 5 minutos y filas de 1 tick")
    rng = random.Random(7)
    za, zb = Zones(1, 4, 25, 0), Zones(1, 4, 25, 0)
    wins, tt, px = collections.OrderedDict(), t, 400
    for _ in range(6000):
        tt += rng.choice((0, 0, 3, 40, 900, 4000)) * MS
        px += rng.choice((-2, -1, 0, 0, 1, 2))
        if rng.random() < 0.01:
            px += rng.choice((-40, 35))
        v, side = rng.choice((1, 1, 2, 5, 14)), rng.choice(("BID", "ASK", "ASK", "BID", "INDETERMINADO"))
        za.add(tt, px, v, side)
        cell = wins.setdefault((tt // (60 * SEC) + 1) * 60 * SEC, {}).setdefault(px, [0, 0, 0])
        cell[0 if side == "BID" else 1 if side == "ASK" else 2] += v
    za.close_window()
    for c, w in wins.items():
        zb.feed(c, w)
    by = collections.Counter(q["estado"] for q in za.zones)
    check([zone_row(q) for q in za.zones] == [zone_row(q) for q in zb.zones] and len(za.zones) > 50 and by["PROBADA"] > 10 and by["ALEJADA"] > 0 and any(q["filas"] > 1 for q in za.zones),
          "zonas: evento por evento y por ventanas ya armadas dan lo mismo")

    # Zonas a la vista (ZS-v0.1). Los mismos casos, con los mismos números, están en FootprintCheck (C#). Momento: 24/11 12:00 de NinjaTrader.
    u = rafagas.local_units
    now = u("2026-11-24T12:00:00.0000000")
    d24, d23 = "2026-11-24", "2026-11-23"
    it = [(d24, 900, 1, 400, 403, None), (d24, 1500, 2, 402, 407, None), (d24, 900, 3, 500, 503, None),
          (d24, 2000, 4, 600, 603, u("2026-11-24T11:46:00.0000000")), (d24, 800, 5, 700, 703, u("2026-11-24T11:45:00.0000000")),
          (d24, 700, 6, 601, 602, None), (d24, 900, 7, 800, 803, None), (d23, 650, 8, 900, 903, None), (d23, 3000, 9, 902, 905, None),
          (d24, 1200, 10, 1000, 1003, None)]
    check(select_zones(it, now, 5, 15) == [4, 2, 10, 3, 7, 9], "a la vista: las más grandes de cada sesión; la que pisa a otra sin probar más grande no cuenta; empate, la más antigua")
    check(select_zones(it, now, 2, 15) == [4, 2, 9] and select_zones(it, now, 0, 15) == [] and select_zones([], now, 5, 15) == [], "a la vista: el máximo es por sesión; con 0 no hay selección")
    check(select_zones(it, now, 6, 15) == [4, 2, 10, 3, 7, 6, 9], "a la vista: una probada reciente no tapa a una sin probar que la pisa")
    check(select_zones(it, now, 5, 14) == [2, 10, 3, 7, 6, 9] and select_zones(it, now, 7, 16) == [4, 2, 10, 3, 7, 5, 6, 9] and select_zones(it, now, 3, 0) == [2, 10, 3, 9],
          "a la vista: la probada queda mientras pasaron menos de M minutos (14 < 15, 15 no)")
    rows10 = [dict(trade_date=d24, contratos="900", n="1", minimo="100", maximo="100.75", probada_nt=""),
              dict(trade_date=d24, contratos="2000", n="4", minimo="150", maximo="150.75", probada_nt="2026-11-24T11:46:00.0000000")]
    check(items_of_rows(rows10) == [(d24, 900, 1, 400, 403, None), (d24, 2000, 4, 600, 603, u("2026-11-24T11:46:00.0000000"))], "a la vista: lectura de las filas del registro")
    check(close_fields(u("2026-11-23T20:01:00.0000000"))[2] == d24 and close_fields(u("2026-11-23T19:00:00.0000000"))[2] == d23 and close_fields(u("2026-11-23T20:00:00.0000000"))[2] == d23,
          "a la vista: la sesión cambia a las 18:00 de Nueva York (la ventana que cierra 18:01 ya es del día siguiente)")
    zs = Zones(1, 4, 20, 0)
    sel = log_selection(zs, 1, 5)
    zs.add(t + s1, 400, 30, "ASK")
    zs.add(t + s1, 416, 22, "ASK")
    zs.add(t + m + s1, 440, 25, "BID")                    # cierra 11:32: nacen 1 (30) y 2 (22)
    zs.add(t + 2 * m + s1, 400, 1, "BID")                 # cierra 11:33 (rango 440): las dos alejadas; nace 3 (25)
    zs.add(t + 3 * m + s1, 470, 1, "BID")                 # cierra 11:34 (rango 400): la 1 probada, la 3 alejada
    zs.add(t + 9 * m + s1, 470, 1, "BID")                 # cierra 11:35 (470)
    zs.add(t + 10 * m + s1, 470, 1, "BID")                # cierra 11:41 (470): la 1 lleva 7 minutos probada
    check(sel == ["2026-11-24T11:32:00.0000000,1", "2026-11-24T11:33:00.0000000,1", "2026-11-24T11:34:00.0000000,1", "2026-11-24T11:35:00.0000000,1", "2026-11-24T11:41:00.0000000,3"]
          and zs.last_close == t + 10 * m, "a la vista: registro ventana por ventana; la probada deja su lugar cuando pasan los minutos")
    check(compare_selection(os.devnull + "_no_existe_a", os.devnull + "_no_existe_b")[0] is False, "a la vista: sin registros no hay comparación")
    print(f"footprint.py autoprueba: {done[0] - len(fails)} ok, {len(fails)} fallas")
    return 1 if fails else 0


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--captura" in argv:
        minutes = int(arg(argv, "--minutos", "1"))
        fp = run_capture(arg(argv, "--captura"), minutes)
        if fp is None:
            print("captura sin las columnas necesarias")
            return 1
        rows = [bar_row(k, b) for k, b in fp.bars.items()]
        write_rows(arg(argv, "--salida"), rows)
        print(f"footprint.py: {fp.events:,} filas ({fp.invalid} inválidas) | velas de {minutes} min: {len(rows):,}, {fp.volume:,} contratos, {fp.synthetic} eventos con cotización sintética")
        return 0
    if "--cruzar" in argv:
        i = argv.index("--cruzar")
        return cross(argv[i + 1], argv[i + 2], arg(argv, "--report"), arg(argv, "--nombre-a", "C#"), arg(argv, "--nombre-b", "Python"))
    if "--generar" in argv:
        return generate(arg(argv, "--generar"))
    if "--comparar" in argv:
        return compare_synth(arg(argv, "--comparar"))
    if "--grafica" in argv:
        return chart_contrast(arg(argv, "--grafica"), arg(argv, "--estado"), arg(argv, "--db"), arg(argv, "--report"), arg(argv, "--detalle"))
    if "--vela" in argv:
        return show_bar(arg(argv, "--db"), arg(argv, "--vela"), int(arg(argv, "--minutos", "1")))
    if "--zonas-captura" in argv:
        return zones_capture(arg(argv, "--zonas-captura"), int(arg(argv, "--minutos", str(Z_MINUTES))), int(arg(argv, "--fila", str(Z_ROW))), int(arg(argv, "--umbral-zona", str(Z_MINVOL))),
                             int(arg(argv, "--delta", str(Z_MINDELTA))), arg(argv, "--salida"), int(arg(argv, "--destacadas", "0")), int(arg(argv, "--minutos-probada", str(S_KEEP))))
    if "--cruzar-zonas" in argv:
        i = argv.index("--cruzar-zonas")
        return cross_zones(argv[i + 1], argv[i + 2], arg(argv, "--report"), arg(argv, "--nombre-a", "C#"), arg(argv, "--nombre-b", "Python"))
    if "--zonas-grafica" in argv:
        return zones_chart_contrast(arg(argv, "--zonas-grafica"), arg(argv, "--estado"), arg(argv, "--db"), arg(argv, "--report"), arg(argv, "--detalle"))
    if "--zonas-tabla" in argv:
        return zones_table(arg(argv, "--db"), arg(argv, "--historia"), arg(argv, "--dir"), int(arg(argv, "--fechas", "15")))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
