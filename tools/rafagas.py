"""Big Trades, órdenes agrupadas (regla BIG-v0.2). Contraparte independiente, en Python, del detector del indicador
MNQBigTrades (src/BigTradesCore.cs) cuando marca órdenes agrupadas en vez de ejecuciones individuales.

Por qué: en MNQ el 97 % de los eventos Last es de 1 contrato; una orden agresiva grande llega partida en decenas o cientos de
eventos seguidos. Mirando cada evento por separado (BIG-v0.1) casi nunca se ve más de 20 a 50 contratos.

Regla: una marca = eventos CONSECUTIVOS de la serie con el mismo lado (ASK, BID o INDETERMINADO: el mismo que tendría cada uno
como marca individual) y cada uno a no más de 'pausa' ms del anterior. Se marca si la suma alcanza el umbral. Un evento del
otro lado, uno después de la pausa o un salto en la serie termina el grupo. Hora, tramo, bid/ask y fuente: los del primer
evento. Precio de la marca: medio ponderado por contratos, redondeado al tick (la mitad, hacia arriba). Forma:
BLOQUE = una sola ejecución · UN_PRECIO = varias en un único precio · BARRIDA = dos precios o más.

Uso (todo con python -I -X utf8):
  rafagas.py --autoprueba
  rafagas.py --captura <_trades.csv> --umbral N --pausa MS --salida <csv>
      Marcas agrupadas de una captura tick por tick (mismo formato que el registro del indicador + seq_captura).
  rafagas.py --cruzar <a.csv> <b.csv> [--report <txt>] [--nombre-a X] [--nombre-b Y]
      Comparación estricta, fila por fila y campo por campo (C# contra Python sobre los mismos eventos).
  rafagas.py --generar <dir> | --comparar <dir>
      Captura SINTÉTICA con casos de borde y marcas esperadas; --comparar las contrasta con las de BigTradesCheck --pausa.
  rafagas.py --tabla --db <Documents\\NinjaTrader 8\\db\\tick> --historia <historia_niveles.csv> --dir <evidencia> [--fechas N]
      evidencia\\bigtrades_rafagas.txt/.csv: marcas por hora (apertura y resto de la RTH) con cada umbral, sensibilidad a la
      pausa, forma de las marcas y las mayores de la última sesión. Lee los ticks del disco de NinjaTrader (solo lectura).
  rafagas.py --vivo-historico <_trades.csv con filas RT_LIVE> --db <carpeta del contrato> [--report <txt>]
      Los MISMOS eventos con su sello de hora en vivo (captura) y con el sello histórico (disco): ¿dan las mismas marcas?
  rafagas.py --grafica <registro del indicador .csv> --estado <_estado.txt> --db <Documents\\NinjaTrader 8\\db\\tick>
             [--report <txt>] [--detalle <csv>] [--fecha AAAA-MM-DD]
      Las marcas que escribió la gráfica contra las que salen de los ticks del disco en el mismo tramo.
  rafagas.py --eventos <hora UTC de la burbuja> --db <Documents\\NinjaTrader 8\\db\\tick> [--pausa MS]
      Los eventos (archivo, posición, hora, precio, contratos, bid, ask) de la marca agrupada que empieza en esa hora.
"""
import bisect
import collections
import csv
import os
import random
import sys
from datetime import date, datetime, time as dtime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import bigtrades as bt  # noqa: E402
import ncd_ticks  # noqa: E402

RULE = "BIG-v0.2"
TICK = bt.TICK
DEFAULT_T, DEFAULT_PAUSE = 200, 50
THRESHOLDS = (50, 100, 150, 200, 300)
PAUSES = (0, 4, 12, 20, 50, 100, 250)
MS = 10000                                                   # 1 ms en unidades de 100 ns
SEC = ncd_ticks.SEC
GCOLS = bt.COLS + "eventos,serie_idx_fin,nt_time_fin,precio_primero,precio_ultimo,precio_min,precio_max,niveles,mayor_evento,tipo,pausa_ms".split(",")
EXTRA = ("seq_captura", "seq_captura_fin")

_BASE = {}


def local_units(s):
    """'AAAA-MM-DDTHH:MM:SS.fffffff' (hora de NinjaTrader) -> unidades de 100 ns."""
    k = s[:19]
    b = _BASE.get(k)
    if b is None:
        if len(_BASE) > 500000:
            _BASE.clear()
        b = _BASE[k] = ncd_ticks.from_dt(datetime.strptime(k, "%Y-%m-%dT%H:%M:%S"))
    return b + int((s[20:27] + "0000000")[:7])


def nt_of_utc_text(s):
    """Hora UTC con el texto de las capturas ('...Z') -> hora de NinjaTrader en unidades de 100 ns de .NET (las de ncd_ticks)."""
    u = amt_levels.parse_utc(s)
    return ncd_ticks.from_dt(amt_levels.to_dt(u)) + u % 10 + ncd_ticks.NT_UTC_OFFSET_H * 3600 * SEC


# ---------------------------------------------------------------- regla (implementación propia)
class Grouper:
    """Marcas agrupadas desde filas de captura, en el orden del archivo."""

    def __init__(self, threshold, pause_ms):
        self.threshold, self.pause_ms, self.pause = threshold, pause_ms, pause_ms * MS
        self.ring = collections.deque()
        self.hits = 0
        self.events = self.invalid = 0
        self.last_idx = None
        self.g = None
        self.rows = []                       # marcas cerradas, en el orden en que se cierran
        self.n = 0
        self.per_day = collections.Counter()
        self.occ = collections.Counter()

    def add(self, idx, seq, src, nt_time, utc, p, vol, ab, aa, stream=None):
        """p, ab, aa = precio y cotización asociada (None si falta); stream = (bid, ask) del flujo de nivel 1 vigente, o None."""
        gap = self.last_idx is not None and idx != self.last_idx + 1
        self.last_idx = idx
        self.events += 1
        if vol <= 0 or not bt.on_grid(p):
            self.invalid += 1                # un evento inválido no corta el grupo ni suma
            return
        side_a, note_a = bt.side_of(p, ab, aa)
        if bt.on_grid(ab) and bt.on_grid(aa):
            hit = 1 if (round(ab / TICK) == round(p / TICK) and round(aa / TICK) == round(ab / TICK) + 1) else 0
            if len(self.ring) == bt.SYN_SIZE:
                self.hits -= self.ring.popleft()
            self.ring.append(hit)
            self.hits += hit
        synthetic = len(self.ring) == bt.SYN_SIZE and self.hits * 100 >= bt.SYN_PCT * bt.SYN_SIZE
        has_stream = src.startswith("RT_") and stream is not None
        side_s, note_s = bt.side_of(p, stream[0], stream[1]) if has_stream else ("INDETERMINADO", "SIN_BIDASK")
        if bt.usable(note_a):
            quote = "ASOCIADA"
            if synthetic:
                side, note = "INDETERMINADO", "BIDASK_SINTETICO"
            elif has_stream and bt.usable(note_s) and side_s != side_a:
                side, note = "INDETERMINADO", "DISCREPA_CON_FLUJO"
            else:
                side, note = side_a, note_a
        elif note_a in ("SIN_BIDASK", "BIDASK_INVALIDO") and has_stream and note_s == "OK":
            quote, side, note = "FLUJO_L1", side_s, "OK"
        else:
            quote, side, note = ("NINGUNA" if note_a == "SIN_BIDASK" else "ASOCIADA"), "INDETERMINADO", note_a
        t = local_units(nt_time)
        pt = round(p / TICK)
        g = self.g
        if g is None or gap or side != g["lado"] or abs(t - g["_t"]) > self.pause:
            self.close()
            g = self.g = dict(lado=side, nota=note, cotizacion=quote, fuente=src, serie_idx=idx, seq_captura=seq, nt_time=nt_time, utc=utc,
                              bid=bt.txt(ab if note_a != "SIN_BIDASK" else None), ask=bt.txt(aa if note_a != "SIN_BIDASK" else None),
                              flujo_bid=bt.txt(stream[0] if has_stream and note_s != "SIN_BIDASK" else None),
                              flujo_ask=bt.txt(stream[1] if has_stream and note_s != "SIN_BIDASK" else None),
                              volumen=0, eventos=0, _pv=0, _first=pt, _lo=pt, _hi=pt, _max=0, _prices={pt}, _marked=False)
        g["_t"], g["_last"], g["serie_idx_fin"], g["seq_captura_fin"], g["nt_time_fin"] = t, pt, idx, seq, nt_time
        g["volumen"] += vol
        g["eventos"] += 1
        g["_pv"] += pt * vol
        g["_prices"].add(pt)
        if pt < g["_lo"]:
            g["_lo"] = pt
        if pt > g["_hi"]:
            g["_hi"] = pt
        if vol > g["_max"]:
            g["_max"] = vol
        if not g["_marked"] and g["volumen"] >= self.threshold:
            # La marca nace cuando la suma cruza el umbral: ahí toma su número (los grupos no se superponen, así que es el orden de inicio).
            g["_marked"] = True
            ny, u = bt.ny_text(g["utc"])
            td, bucket = bt.bucket_of(u)
            self.n += 1
            self.per_day[td] += 1
            g.update(n=self.n, n_dia=self.per_day[td], trade_date=td, ny_time=ny, tramo=bucket)

    def close(self):
        g, self.g = self.g, None
        if g is None or not g["_marked"]:
            return
        vwap = (2 * g["_pv"] + g["volumen"]) // (2 * g["volumen"])
        k = (g["nt_time"], vwap, g["volumen"])
        self.occ[k] += 1
        levels = len(g["_prices"])
        g.update(precio=bt.txt(vwap * TICK), ocurrencia=self.occ[k], umbral=self.threshold, precio_primero=bt.txt(g["_first"] * TICK),
                 precio_ultimo=bt.txt(g["_last"] * TICK), precio_min=bt.txt(g["_lo"] * TICK), precio_max=bt.txt(g["_hi"] * TICK), niveles=levels,
                 mayor_evento=g["_max"], tipo="BLOQUE" if g["eventos"] == 1 else ("UN_PRECIO" if levels == 1 else "BARRIDA"), pausa_ms=self.pause_ms, _vwap=vwap)
        self.rows.append(g)


def write_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(GCOLS + list(EXTRA))
        for r in rows:
            w.writerow([r[c] for c in GCOLS] + [r.get(c, "") for c in EXTRA])


def run_capture(path, threshold, pause_ms):
    """Pasa todas las filas de una captura por el agrupador (índice = n.º de fila, desde 0)."""
    gr = Grouper(threshold, pause_ms)
    bad = 0
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        header = fh.readline().rstrip("\r\n").split(",")
        ix = {n: i for i, n in enumerate(header)}
        need = ("seq", "source", "nt_time", "utc", "price", "volume", "quote_origin", "bid", "ask", "quote_age_ms", "attached_bid", "attached_ask")
        if any(n not in ix for n in need):
            return None
        i_seq, i_src, i_nt, i_utc, i_px, i_vol, i_qo, i_b, i_a, i_age, i_ab, i_aa = (ix[n] for n in need)
        ncol = len(header)
        idx = -1
        for line in fh:
            c = line.rstrip("\r\n").split(",")
            if len(c) < ncol:
                bad += 1
                continue
            idx += 1
            src = c[i_src]
            stream = None
            if src.startswith("RT_") and c[i_qo] == "STREAM" and c[i_b] and c[i_a] and c[i_age]:
                if 0 <= float(c[i_age]) <= bt.MAX_STREAM_AGE_MS:
                    stream = (float(c[i_b]), float(c[i_a]))
            gr.add(idx, c[i_seq], src, c[i_nt], c[i_utc], bt.num(c[i_px]), int(c[i_vol]), bt.num(c[i_ab]), bt.num(c[i_aa]), stream)
    gr.close()
    gr.bad_rows = bad
    return gr


def cross(a_path, b_path, report_path=None, label_a="C#", label_b="Python"):
    """Estricta: mismas filas, en el mismo orden, con todos los campos del registro iguales."""
    a, b = bt.load_marks(a_path), bt.load_marks(b_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"CRUCE DE MARCAS AGRUPADAS ({RULE})   rafagas.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   {label_a}: {a_path} ({len(a):,} marcas, {sum(int(r['volumen']) for r in a):,} contratos)")
    say(f"   {label_b}: {b_path} ({len(b):,} marcas, {sum(int(r['volumen']) for r in b):,} contratos)")
    diffs = collections.Counter()
    examples = []
    for i, (x, y) in enumerate(zip(a, b)):
        for c in GCOLS:
            if str(x.get(c, "")) != str(y.get(c, "")):
                diffs[c] += 1
                if len(examples) < 8:
                    examples.append(f"      fila {i + 1}, {c}: {x.get(c, '')!r} vs {y.get(c, '')!r} (utc {x.get('utc', '')}, volumen {x.get('volumen', '')})")
    ok = len(a) == len(b) and len(a) > 0 and not diffs
    if a:
        kinds = collections.Counter(r["tipo"] for r in a)
        sides = collections.Counter(r["lado"] for r in a)
        say(f"   umbral {a[0]['umbral']}, pausa {a[0]['pausa_ms']} ms · forma: " + ", ".join(f"{k} {v:,}" for k, v in sorted(kinds.items()))
            + " · lado: " + ", ".join(f"{k} {v:,}" for k, v in sorted(sides.items())) + f" · mayor: {max(int(r['volumen']) for r in a):,} contratos")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in examples:
            say(e)
    say(f"   Campos comparados por fila: {len(GCOLS)} ({', '.join(GCOLS)})")
    say("Resultado: " + ("COINCIDEN (mismas marcas, mismo orden y todos los campos)" if ok else "SIN MARCAS QUE COMPARAR" if not a and not b else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- agrupación rápida sobre ticks del disco (enteros)
def tick_side(p, b, a):
    if b >= a:
        return "N"
    return "A" if p >= a else ("B" if p <= b else "N")


def tick_groups(rows, pause_units):
    """rows = ticks en orden (hora, precio, volumen, bid, ask, ...), precios en ticks. Devuelve una lista de grupos
    [hora inicial, hora final, lado, contratos, eventos, mínimo, máximo, primero, último, mayor evento, posición del primero]."""
    out = []
    g = None
    pt = ps = None
    for i, r in enumerate(rows):
        t, p, v = r[0], r[1], r[2]
        s = tick_side(p, r[3], r[4])
        if g is None or s != ps or abs(t - pt) > pause_units:
            g = [t, t, s, v, 1, p, p, p, p, v, i]
            out.append(g)
        else:
            g[1] = t
            g[3] += v
            g[4] += 1
            if p < g[5]:
                g[5] = p
            if p > g[6]:
                g[6] = p
            g[8] = p
            if v > g[9]:
                g[9] = v
        pt, ps = t, s
    return out


def kind_of(g):
    return "BLOQUE" if g[4] == 1 else ("UN_PRECIO" if g[5] == g[6] else "BARRIDA")


def disk_grouper(folder, start, end, threshold, pause_ms):
    """El agrupador de capturas (Grouper) alimentado con los ticks del disco en [start, end) (hora de NinjaTrader)."""
    tick, rows, missing = ncd_ticks.ticks_between(folder, start, end)
    gr = Grouper(threshold, pause_ms)
    for i, r in enumerate(rows):
        gr.add(i, f"{r[5]}:{r[6]}", "HIST_TICKBAR", ncd_ticks.iso(r[0]), ncd_ticks.iso(ncd_ticks.utc_of(r[0])) + "Z", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK)
    gr.close()
    return gr, rows, missing


# ---------------------------------------------------------------- tabla de umbrales y pausa
def rth_dates(hist_path, db_root, last):
    """Las últimas 'last' fechas con RTH COMPLETO (día regular) en la historia y con carpeta de ticks en el disco."""
    hist = bt.history_rows(hist_path)
    out = []
    for d in sorted(hist, reverse=True):
        r = hist[d]
        if r["estado"] != "COMPLETO":
            continue
        inst = bt.db_instrument(r.get("contrato") or "")
        folder = os.path.join(db_root, inst) if inst else None
        if folder and os.path.isdir(folder):
            out.append((d, folder, r))
        if len(out) >= last:
            break
    return sorted(out)


def table(db_root, hist_path, ev_dir, last=10, pause_dates=3):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"BIG TRADES · ÓRDENES AGRUPADAS ({RULE})   rafagas.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say("Regla: eventos Last consecutivos con el mismo lado (cotización asociada a cada evento) y cada uno a no más de la pausa del anterior,")
    say("sumados. Marca si la suma alcanza el umbral. Datos: ticks individuales del disco de NinjaTrader (db\\tick, solo lectura), sesión regular")
    say("09:30-16:00 ET de días regulares completos según historia_niveles.csv. No es una medida de resultado: son frecuencias.")
    dates = rth_dates(hist_path, db_root, last)
    if not dates:
        say("Sin fechas con RTH completa y ticks en el disco.")
        return 1
    per = []       # (fecha, eventos, contratos, {pausa: grupos})
    csv_rows = []
    for d, folder, h in dates:
        t0, t1 = bt.nt_of_ny(d, 9, 30), bt.nt_of_ny(d, 16, 0)
        try:
            tick, rows, missing = ncd_ticks.ticks_between(folder, t0, t1)
        except ncd_ticks.NcdError as e:
            say(f"   {d}: archivo de ticks no interpretable ({e}); se omite")
            continue
        if missing or not rows:
            say(f"   {d}: faltan archivos de ticks ({', '.join(missing[:3])}); se omite")
            continue
        vol = sum(r[2] for r in rows)
        same = str(len(rows)) == h.get("operaciones") and str(vol) == h.get("volumen")
        pauses = PAUSES if (d, folder, h) in dates[-pause_dates:] else (DEFAULT_PAUSE,)
        groups = {p: tick_groups(rows, p * MS) for p in pauses}
        per.append(dict(fecha=d, eventos=len(rows), contratos=vol, igual_historia=same, groups=groups, open_end=t0 + 3600 * SEC, rows=rows if d == dates[-1][0] else None,
                        ones=sum(1 for r in rows if r[2] == 1), ev_ge={T: sum(1 for r in rows if r[2] >= T) for T in (20, 50, 100)}, max_ev=max(r[2] for r in rows)))
    if not per:
        return 1
    say()
    say(f"1) Sesiones medidas: {len(per)} ({per[0]['fecha']} a {per[-1]['fecha']})")
    say("   fecha         eventos   contratos   de 1 contrato   evento >=20 / >=50 / >=100   mayor evento   = historia_niveles")
    for x in per:
        say(f"   {x['fecha']}  {x['eventos']:>9,}  {x['contratos']:>10,}   {100.0 * x['ones'] / x['eventos']:>10.1f} %   {x['ev_ge'][20]:>10,} / {x['ev_ge'][50]:>4,} / {x['ev_ge'][100]:>4,}"
            f"   {x['max_ev']:>10,}   {'sí' if x['igual_historia'] else 'NO'}")
    say("   (= historia_niveles: la cantidad de eventos y de contratos de la RTH leída del disco es la que registró MNQHistoria)")
    say()
    say(f"2) Marcas por hora con pausa {DEFAULT_PAUSE} ms, por umbral (apertura 09:30-10:30 ET = 1 h · resto de la RTH = 5,5 h)")
    say("   fecha       " + "".join(f"  >={T:<4d} apert / resto" for T in THRESHOLDS) + "   mayor")
    tot = {T: [0, 0] for T in THRESHOLDS}
    for x in per:
        g = x["groups"][DEFAULT_PAUSE]
        cells = []
        for T in THRESHOLDS:
            a = sum(1 for q in g if q[3] >= T and q[0] < x["open_end"])
            b = sum(1 for q in g if q[3] >= T and q[0] >= x["open_end"])
            tot[T][0] += a
            tot[T][1] += b
            cells.append(f"  {a:>12,d} / {b / 5.5:>6.1f}")
            csv_rows.append(dict(fecha=x["fecha"], pausa_ms=DEFAULT_PAUSE, umbral=T, apertura=a, resto_rth=b, apertura_por_hora=a, resto_por_hora=round(b / 5.5, 2)))
        say(f"   {x['fecha']}" + "".join(cells) + f"   {max(q[3] for q in g):>5,}")
    n = len(per)
    say("   promedio  " + "".join(f"  {tot[T][0] / n:>12.1f} / {tot[T][1] / n / 5.5:>6.1f}" for T in THRESHOLDS))
    say(f"   Con el umbral individual de la 0.1 (un evento >= 20) había ≈67 marcas por hora en la apertura y ≈30 en el resto, casi todas de 20 a 50 contratos.")
    say()
    say(f"3) Sensibilidad a la pausa (umbral {DEFAULT_T}): marcas en la RTH entera, y cuántas son las mismas que con {DEFAULT_PAUSE} ms")
    say("   La pausa no se eligió por resultado. En el histórico los sellos vienen redondeados a 4 ms: con pausa 0 a 3 ms se agrupa solo lo que comparte")
    say("   sello; desde 4 ms se unen sellos vecinos. A partir de ~20 ms la cantidad casi no cambia: los grupos están separados por pausas más largas.")
    head = "   fecha       " + "".join(f"{p:>6d} ms" for p in PAUSES)
    say(head)
    for x in per:
        if len(x["groups"]) < len(PAUSES):
            continue
        ref = {(q[10], q[3]) for q in x["groups"][DEFAULT_PAUSE] if q[3] >= DEFAULT_T}
        cells = []
        for p in PAUSES:
            cur = {(q[10], q[3]) for q in x["groups"][p] if q[3] >= DEFAULT_T}
            cells.append(f"{len(cur):>5,d}/{len(cur & ref):<3d}")
            csv_rows.append(dict(fecha=x["fecha"], pausa_ms=p, umbral=DEFAULT_T, rth=len(cur), iguales_a_50ms=len(cur & ref)))
        say(f"   {x['fecha']}  " + " ".join(cells))
    say(f"   (cantidad / de esas, idénticas en primer evento y suma a las de {DEFAULT_PAUSE} ms)")
    say()
    say(f"4) Forma y lado de las marcas (umbral {DEFAULT_T}, pausa {DEFAULT_PAUSE} ms), contratos que reúnen y duración")
    for x in per:
        g = [q for q in x["groups"][DEFAULT_PAUSE] if q[3] >= DEFAULT_T]
        if not g:
            continue
        kinds = collections.Counter(kind_of(q) for q in g)
        sides = collections.Counter(q[2] for q in g)
        dur = sorted((q[1] - q[0]) // MS for q in g)
        lev = sorted(q[6] - q[5] + 1 for q in g)
        vol_g = sum(q[3] for q in g)
        say(f"   {x['fecha']}: {len(g):>4} marcas · barrida {kinds['BARRIDA']}, un precio {kinds['UN_PRECIO']}, bloque {kinds['BLOQUE']} · ask {sides['A']}, bid {sides['B']}, "
            f"s/lado {sides['N']} · {vol_g:,} contratos ({100.0 * vol_g / x['contratos']:.2f} % de la RTH) · duración mediana {dur[len(dur) // 2]} ms, máx {dur[-1]} ms · "
            f"rango mediano {lev[len(lev) // 2]} ticks")
    last_x = per[-1]
    g = sorted((q for q in last_x["groups"][DEFAULT_PAUSE] if q[3] >= DEFAULT_T), key=lambda q: -q[3])[:12]
    say()
    say(f"5) Las 12 mayores del {last_x['fecha']} (pausa {DEFAULT_PAUSE} ms)")
    for q in g:
        ny, _u = ncd_ticks.ny_of(q[0])
        say(f"   {ny.strftime('%H:%M:%S')}.{q[0] % SEC // MS:03d} ET  {'ASK' if q[2] == 'A' else 'BID' if q[2] == 'B' else 's/lado':6s} {q[3]:>5,} contratos en {q[4]:>4} ejecuciones · "
            f"{q[7] * TICK:.2f} → {q[8] * TICK:.2f} ({q[6] - q[5] + 1} ticks de rango, {(q[1] - q[0]) // MS} ms) · mayor ejecución {q[9]}")
    # Control: el agrupador de capturas (otra implementación, con textos) sobre la última fecha tiene que dar las mismas marcas.
    gr = Grouper(DEFAULT_T, DEFAULT_PAUSE)
    for i, r in enumerate(last_x["rows"]):
        gr.add(i, "", "HIST_TICKBAR", ncd_ticks.iso(r[0]), ncd_ticks.iso(ncd_ticks.utc_of(r[0])) + "Z", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK)
    gr.close()
    fast = [(q[10], q[3], q[4]) for q in last_x["groups"][DEFAULT_PAUSE] if q[3] >= DEFAULT_T]
    slow = [(r["serie_idx"], r["volumen"], r["eventos"]) for r in gr.rows]
    say()
    say(f"Control: las marcas >={DEFAULT_T} del {last_x['fecha']} con el agrupador de capturas (Grouper) y con la agrupación rápida de esta tabla: "
        + (f"iguales ({len(fast)})" if fast == slow else f"DISTINTAS ({len(slow)} vs {len(fast)})"))
    ok = fast == slow and all(x["igual_historia"] for x in per)
    say("Resultado: " + ("OK" if ok else "REVISAR (ver arriba)"))
    os.makedirs(ev_dir, exist_ok=True)
    with open(os.path.join(ev_dir, "bigtrades_rafagas.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    cols = ["fecha", "pausa_ms", "umbral", "apertura", "resto_rth", "apertura_por_hora", "resto_por_hora", "rth", "iguales_a_50ms"]
    with open(os.path.join(ev_dir, "bigtrades_rafagas.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in csv_rows:
            w.writerow([r.get(c, "") for c in cols])
    return 0 if ok else 1


# ---------------------------------------------------------------- vivo contra histórico: los mismos eventos, dos sellos de hora
def live_rows(capture):
    """Filas RT_LIVE de una captura: (hora NT, precio, volumen, bid asociado, ask asociado), precios en ticks; en el orden del archivo."""
    out = []
    with open(capture, "r", encoding="utf-8-sig", newline="") as fh:
        header = fh.readline().rstrip("\r\n").split(",")
        ix = {n: i for i, n in enumerate(header)}
        i_src, i_nt, i_px, i_vol, i_ab, i_aa = (ix[n] for n in ("source", "nt_time", "price", "volume", "attached_bid", "attached_ask"))
        for line in fh:
            if ",RT_LIVE," not in line:
                continue
            c = line.rstrip("\r\n").split(",")
            if len(c) < len(header) or c[i_src] != "RT_LIVE" or not c[i_ab] or not c[i_aa]:
                continue
            out.append((local_units(c[i_nt]), round(float(c[i_px]) / TICK), int(c[i_vol]), round(float(c[i_ab]) / TICK), round(float(c[i_aa]) / TICK)))
    return out


def live_vs_history(capture, db_dir, report_path=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ÓRDENES AGRUPADAS: VIVO CONTRA HISTÓRICO ({RULE})   rafagas.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   captura (sello de hora en vivo): {capture}")
    say(f"   disco (sello de hora histórico): {db_dir}")
    live = live_rows(capture)
    if len(live) < 1000:
        say("   La captura no tiene suficientes filas RT_LIVE.")
        say("Resultado: SIN DATOS")
        return 1
    # La primera fila en vivo puede quedar fuera de orden (transición): se descarta lo que retrocede al principio.
    while len(live) > 1 and live[1][0] < live[0][0]:
        live = live[1:]
    t0, t1 = min(r[0] for r in live) - 2 * SEC, max(r[0] for r in live) + 2 * SEC
    tick, disk, missing = ncd_ticks.ticks_between(db_dir, t0, t1, strict=False)
    if missing or not disk:
        say(f"   Faltan archivos de ticks en el disco para ese tramo: {', '.join(missing[:4])}")
        say("Resultado: SIN DATOS")
        return 1
    kl = [(r[1], r[2], r[3], r[4]) for r in live]
    kd = [(r[1], r[2], r[3], r[4]) for r in disk]
    off = next((o for o in range(0, min(20000, len(kd) - 300)) if kl[:300] == kd[o:o + 300]), None)
    if off is None:
        say("   No se pudo alinear el comienzo de la captura con los ticks del disco.")
        say("Resultado: SIN DATOS")
        return 1
    n = min(len(kl), len(kd) - off)
    m = next((i for i in range(n) if kl[i] != kd[off + i]), n)
    L, D = live[:m], disk[off:off + m]
    say(f"   Eventos en vivo: {len(live):,} ({ncd_ticks.iso(live[0][0])} → {ncd_ticks.iso(live[-1][0])}, hora de NinjaTrader)")
    say(f"   Los mismos eventos en el disco, en el mismo orden, con igual precio, volumen, bid y ask: {m:,} de {n:,}")
    mod_l = collections.Counter((r[0] // MS) % 4 for r in L)
    mod_d = collections.Counter((r[0] // MS) % 4 for r in D)
    say(f"   Sello en vivo: milisegundos, resto de dividir por 4 = {[mod_l[k] for k in range(4)]} · sello histórico: {[mod_d[k] for k in range(4)]} (múltiplos de 4 ms)")
    diff = sorted((L[i][0] - D[i][0]) // MS for i in range(m))
    say(f"   Diferencia vivo − histórico por evento: mediana {diff[m // 2]} ms · 5 % {diff[m // 20]} ms · 95 % {diff[m * 19 // 20]} ms · extremos {diff[0]} y {diff[-1]} ms")
    say()
    say("   Misma regla en los dos (pausa G, mismo lado). Por umbral: marcas histórico / vivo / idénticas en primer evento y suma / con suma a ±20 %")
    say("   pausa   " + "".join(f"   >={T:<4d}                " for T in (20, 50, 100)))
    res = {}
    for G in PAUSES:
        gl, gd = tick_groups(L, G * MS), tick_groups(D, G * MS)
        starts = [q[10] for q in gl]
        cells = []
        for T in (20, 50, 100):
            big_d = [q for q in gd if q[3] >= T]
            big_l = [q for q in gl if q[3] >= T]
            exact = near = 0
            for q in big_d:
                h = gl[bisect.bisect_right(starts, q[10]) - 1]
                if h[10] == q[10] and h[3] == q[3]:
                    exact += 1
                if abs(h[3] - q[3]) <= 0.2 * q[3]:
                    near += 1
            res[(G, T)] = (len(big_d), len(big_l), exact, near)
            cells.append(f"   {len(big_d):>4} / {len(big_l):>4} / {exact:>4} / {near:>4}")
        say(f"   {G:>4} ms" + "".join(cells))
    a = res[(DEFAULT_PAUSE, 50)]
    b = res[(0, 50)]
    say()
    say(f"   Con pausa {DEFAULT_PAUSE} ms: de {a[0]} marcas >=50 del histórico, {a[2]} salen idénticas en vivo ({100.0 * a[2] / max(1, a[0]):.0f} %) y {a[3]} con la suma a ±20 %.")
    say(f"   Con pausa 0 (solo mismo sello): {b[2]} idénticas de {b[0]} ({100.0 * b[2] / max(1, b[0]):.0f} %): los dos relojes no coinciden al milisegundo.")
    say("   Alcance: es UNA muestra, de sesión nocturna. En la sesión regular hay que medirlo con el registro de la gráfica (mnq.ps1 bigtrades).")
    say("Resultado: MEDIDO")
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------- registro de la gráfica contra los ticks del disco
def chart_contrast(csv_path, status_path, db_root, report_path=None, detail_path=None, fecha=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"MARCAS AGRUPADAS DE LA GRÁFICA CONTRA LOS TICKS DEL DISCO ({RULE})   rafagas.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st = bt.read_status(status_path)
    a = bt.load_marks(csv_path)
    say(f"   gráfica: {csv_path} ({len(a):,} marcas) · versión {st.get('version', '?')} · regla {st.get('regla', '?')}")
    if st.get("regla") != RULE or not st.get("pausa_ms") or not st.get("primer_tick_utc"):
        say("   El registro no es de órdenes agrupadas (o le falta el estado).")
        say("Resultado: SIN DATOS")
        return 1
    threshold, pause = int(st["umbral"]), int(st["pausa_ms"])
    inst = bt.db_instrument(st.get("instrumento", "").replace(" ", "_"))
    folder = os.path.join(db_root, inst) if inst else None
    if not folder or not os.path.isdir(folder):
        say(f"   No hay carpeta de ticks para {st.get('instrumento', '?')} en {db_root}")
        say("Resultado: SIN DATOS")
        return 1
    first = nt_of_utc_text(st["primer_tick_utc"])
    last_hist = nt_of_utc_text(st["ultimo_historico_utc"]) if st.get("ultimo_historico_utc") else None
    last = nt_of_utc_text(st["ultimo_tick_utc"])
    say(f"   umbral {threshold}, pausa {pause} ms · ticks que miró el indicador: {st['primer_tick_utc']} → {st['ultimo_tick_utc']} "
        f"({st.get('eventos_historicos', '?')} históricos + {st.get('eventos_vivo', '?')} en vivo)")
    try:
        gr, rows, missing = disk_grouper(folder, first, last + 1, threshold, pause)
    except ncd_ticks.NcdError as e:
        say(f"   Ticks del disco no interpretables: {e}")
        say("Resultado: SIN DATOS")
        return 1
    b = gr.rows
    say(f"   disco: {len(rows):,} ticks en ese tramo → {len(b):,} marcas" + (f" · {len(missing)} horas sin archivo (mercado cerrado o sin bajar; la primera, {missing[0]})" if missing else ""))
    if fecha:
        a = [r for r in a if r["trade_date"] == fecha]
        b = [r for r in b if r["trade_date"] == fecha]
        say(f"   solo la fecha operativa {fecha}: {len(a):,} y {len(b):,} marcas")
    disk_end = rows[-1][0] if rows else first
    seam = last_hist if last_hist is not None else last
    # Parte histórica: los mismos ticks y la misma regla -> tienen que ser las mismas marcas. Se deja afuera 1 s a cada lado del paso a vivo.
    lim = min(seam, disk_end) - SEC
    ah = [r for r in a if not r["fuente"].startswith("RT_") and local_units(r["nt_time_fin"]) < lim]
    bh = [r for r in b if local_units(r["nt_time_fin"]) < lim]
    fields = ["volumen", "eventos", "precio", "lado", "nota", "bid", "ask", "trade_date", "tramo", "nt_time_fin", "precio_primero", "precio_ultimo", "precio_min", "precio_max",
              "niveles", "mayor_evento", "tipo", "ocurrencia"]
    kb = collections.defaultdict(list)
    for r in bh:
        kb[r["utc"]].append(r)
    pairs, only_a = [], []
    for r in ah:
        lst = kb.get(r["utc"])
        hit = next((y for y in lst if str(y["volumen"]) == r["volumen"] and str(y["ocurrencia"]) == r["ocurrencia"]), None) if lst else None
        if hit is None and lst:
            hit = lst[0]
        if hit is not None:
            lst.remove(hit)
            pairs.append((r, hit))
        else:
            only_a.append(r)
    only_b = [y for lst in kb.values() for y in lst]
    diffs = collections.Counter()
    for x, y in pairs:
        for f in fields:
            if str(x.get(f, "")) != str(y.get(f, "")):
                diffs[f] += 1
    say()
    say(f"   HISTÓRICO (hasta 1 s antes del paso a vivo): gráfica {len(ah):,} marcas, disco {len(bh):,} · misma hora de inicio: {len(pairs):,} · solo en la gráfica: {len(only_a):,} · "
        f"solo en el disco: {len(only_b):,}")
    say(f"   Contratos: {sum(int(r['volumen']) for r in ah):,} y {sum(int(r['volumen']) for r in bh):,}")
    if diffs:
        say("   Campos distintos en marcas con la misma hora de inicio: " + ", ".join(f"{f} {n:,}" for f, n in sorted(diffs.items())))
    elif pairs:
        say(f"   Campos comparados ({', '.join(fields)}): todos iguales")
    for title, lst in (("solo en la gráfica", only_a), ("solo en el disco", only_b)):
        for r in lst[:6]:
            say(f"      {title}: utc {r['utc']} · {r['volumen']} contratos en {r['eventos']} ejecuciones · {r['lado']} ({r['tramo']})")
    by_a = collections.Counter((r["trade_date"], r["tramo"]) for r in ah)
    by_b = collections.Counter((r["trade_date"], r["tramo"]) for r in bh)
    say("   Por fecha operativa y tramo (gráfica / disco):")
    for k in sorted(set(by_a) | set(by_b)):
        say(f"      {k[0]} {k[1]:10s} {by_a.get(k, 0):>6,d} / {by_b.get(k, 0):>6,d}")
    ids = collections.Counter((r["trade_date"], r["n_dia"]) for r in a)
    say(f"   Identificación: {len(ids):,} números #n del día para {len(a):,} marcas de la gráfica: " + ("uno por marca" if all(v == 1 for v in ids.values()) else "HAY REPETIDOS"))
    hist_ok = bool(pairs) and not only_a and not only_b and not diffs
    # Parte en vivo: las marcas que la gráfica formó con el sello de hora en vivo quedan en <registro>_vivo.csv (no se reescribe al
    # recargar). Los mismos eventos, ya bajados como histórico, tienen otro sello: se mide cuánto se parecen (no se exige igualdad).
    live_note = ""
    live_path = csv_path[:-4] + "_vivo.csv"
    say()
    if not os.path.exists(live_path):
        say(f"   EN VIVO: todavía no existe {os.path.basename(live_path)} (lo escribe la versión 0.2.1 o posterior con cada marca formada en vivo)")
    else:
        lv = bt.load_marks(live_path)
        if fecha:
            lv = [r for r in lv if r["trade_date"] == fecha]
        al = [r for r in lv if local_units(r["nt_time"]) >= first and local_units(r["nt_time_fin"]) < disk_end - SEC]
        later = sum(1 for r in lv if local_units(r["nt_time_fin"]) >= disk_end - SEC)
        say(f"   EN VIVO ({os.path.basename(live_path)}): {len(lv):,} marcas formadas en vivo · {len(al):,} en un tramo que el disco ya tiene como histórico · "
            f"{later:,} posteriores al último tick del disco ({ncd_ticks.iso(disk_end)[:19].replace('T', ' ')}, hora de NinjaTrader)")
        if later and not al:
            say("   El histórico de ese tramo se baja cuando NinjaTrader vuelve a cargar la gráfica; después de eso, volver a ejecutar mnq.ps1 bigtrades.")
        if al:
            tb = sorted((local_units(r["nt_time"]), int(r["volumen"]), r["lado"]) for r in gr.rows)
            ts = [x[0] for x in tb]
            same = near = none = 0
            for r in al:
                t, v = local_units(r["nt_time"]), int(r["volumen"])
                lo, hi = bisect.bisect_left(ts, t - 250 * MS), bisect.bisect_right(ts, t + 250 * MS)
                cand = [x for x in tb[lo:hi] if x[2] == r["lado"]]
                if any(x[1] == v for x in cand):
                    same += 1
                if any(abs(x[1] - v) <= 0.2 * v for x in cand):
                    near += 1
                if not cand:
                    none += 1
                    if none <= 6:
                        say(f"      sin marca histórica del mismo lado a ±250 ms: utc {r['utc']} · {r['volumen']} contratos en {r['eventos']} ejecuciones · {r['lado']} ({r['tramo']})")
            by_l = collections.Counter(r["tramo"] for r in al)
            say(f"   De esas {len(al):,} ({', '.join(f'{k} {v}' for k, v in sorted(by_l.items()))}), con una marca histórica del mismo lado a ±250 ms: misma suma {same:,} "
                f"({100.0 * same / len(al):.0f} %) · suma a ±20 % {near:,} ({100.0 * near / len(al):.0f} %) · ninguna {none:,}")
            say("   (en vivo y en histórico los sellos de hora salen de relojes distintos: al recargar la gráfica algunas marcas cambian de suma o se parten)")
            live_note = f" · en vivo: {same:,} de {len(al):,} con la misma suma, {near:,} a ±20 %"
    say("Resultado: " + ("SIN MARCAS HISTÓRICAS QUE COMPARAR" if not ah and not bh else ("HISTÓRICO COINCIDE" if hist_ok else "HISTÓRICO CON DIFERENCIAS") + live_note))
    if detail_path:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["trade_date", "n_dia", "ny_time", "utc", "precio", "volumen", "eventos", "lado", "tipo", "niveles", "fuente", "archivo_y_posicion_del_primer_tick", "estado"])
            for x, y in pairs:
                w.writerow([x["trade_date"], x["n_dia"], x["ny_time"], x["utc"], x["precio"], x["volumen"], x["eventos"], x["lado"], x["tipo"], x["niveles"], x["fuente"],
                            y.get("seq_captura", ""), "COINCIDE" if all(str(x.get(f, "")) == str(y.get(f, "")) for f in fields) else "DISTINTA"])
            for r in only_a:
                w.writerow([r["trade_date"], r["n_dia"], r["ny_time"], r["utc"], r["precio"], r["volumen"], r["eventos"], r["lado"], r["tipo"], r["niveles"], r["fuente"], "", "SOLO_EN_GRAFICA"])
            for r in only_b:
                w.writerow([r["trade_date"], "", r["ny_time"], r["utc"], r["precio"], r["volumen"], r["eventos"], r["lado"], r["tipo"], r["niveles"], r["fuente"],
                            r.get("seq_captura", ""), "SOLO_EN_DISCO"])
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if hist_ok else 1


# ---------------------------------------------------------------- de una burbuja a sus eventos
def events(db_root, utc_text, pause_ms=DEFAULT_PAUSE, limit=400):
    """Muestra, desde los ticks del disco, los eventos de la marca agrupada que empieza en esa hora UTC (la que da la burbuja al
    señalarla y la columna 'utc' del registro). Busca en todas las carpetas de contrato que tengan esa hora."""
    try:
        t = nt_of_utc_text(utc_text if utc_text.endswith("Z") else utc_text + "Z")
    except Exception:
        print(f"hora UTC no reconocida: {utc_text!r} (ejemplo: 2026-11-25T15:08:45.2320000Z)")
        return 2
    found = 0
    for inst in sorted(os.listdir(db_root)) if os.path.isdir(db_root) else []:
        folder = os.path.join(db_root, inst)
        if not os.path.isdir(folder) or not os.path.exists(os.path.join(folder, ncd_ticks.file_name(t))):
            continue
        try:
            tick, rows, missing = ncd_ticks.ticks_between(folder, t - 2 * SEC, t + 10 * SEC)
        except ncd_ticks.NcdError as e:
            print(f"{inst}: ticks no interpretables ({e})")
            continue
        for g in tick_groups(rows, pause_ms * MS):
            if g[0] != t:
                continue
            found += 1
            ev = rows[g[10]:g[10] + g[4]]
            ny, _u = ncd_ticks.ny_of(g[0])
            print(f"{inst} · {ny.strftime('%d/%m %H:%M:%S')}.{g[0] % SEC // MS:03d} ET · {'ASK' if g[2] == 'A' else 'BID' if g[2] == 'B' else 's/lado'} · {g[3]:,} contratos en "
                  f"{g[4]} ejecuciones · {g[7] * tick:.2f} → {g[8] * tick:.2f} (mínimo {g[5] * tick:.2f}, máximo {g[6] * tick:.2f}) · {(g[1] - g[0]) // MS} ms · {kind_of(g)} "
                  f"(pausa {pause_ms} ms)")
            print("   archivo                   posición  hora NT                       precio   contratos   bid        ask")
            for r in ev[:limit]:
                print(f"   {r[5]:24s} {r[6]:>9,d}  {ncd_ticks.iso(r[0])}  {r[1] * tick:>9.2f}  {r[2]:>9,d}   {r[3] * tick:<9.2f}  {r[4] * tick:<9.2f}")
            if len(ev) > limit:
                print(f"   … y {len(ev) - limit} más")
    print(f"{found} grupo(s) de eventos que empiezan en {utc_text} (todos los tamaños; el de la burbuja es el que tiene su suma)")
    return 0 if found else 1


# ---------------------------------------------------------------- captura sintética
def synth_rows(seed=20261201, n=30000):
    """Filas con el formato de _trades.csv pensadas para la agrupación: barridas, pausas justo en el borde, cambios de lado, sellos
    que retroceden, eventos inválidos y tramo en vivo con flujo. SINTÉTICO: solo para controlar el cálculo."""
    rng = random.Random(seed)
    rows = []
    state = dict(seq=0, t=amt_levels.parse_utc("2026-11-24T14:29:58.0000000Z"), px=26000.0)

    def emit(src, p, v, ab, aa, stream=None, age=None):
        state["seq"] += 1
        t = state["t"]
        dt = amt_levels.to_dt(t)
        frac = f"{t % amt_levels.UNIT:07d}"
        utc = dt.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac + "Z"
        nt = (dt - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
        ny = amt_levels.ny_from_utc(t)
        td, seg, ib, _ = amt_levels.describe(t)
        c = [""] * 26
        c[0], c[1], c[2], c[3], c[4] = str(state["seq"]), src, nt, utc, ny.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
        c[7], c[8] = bt.txt(p), str(v)
        c[9] = "STREAM" if stream else ("ATTACHED" if ab is not None else "NONE")
        if stream:
            c[10], c[11], c[14] = bt.txt(stream[0]), bt.txt(stream[1]), bt.txt(age)
        c[15], c[16] = bt.txt(ab), bt.txt(aa)
        c[17], c[18], c[19], c[20] = "NA", "UNCLASSIFIED", "SINTETICO", "NONE"
        c[21], c[22], c[23], c[24] = td.isoformat(), seg, "1" if ib else "0", "REGULAR"
        rows.append(",".join(c))

    while len(rows) < n:
        live = len(rows) >= n * 0.75
        src = "RT_LIVE" if live else "HIST_TICKBAR"
        # pausa antes del próximo bloque: justo en los bordes de las pausas que se prueban (0, 12 y 50 ms), y algún sello que retrocede
        state["t"] += rng.choice((0, 0, 4, 8, 12, 13, 40, 50, 51, 120, 400, 2500, -3, -60)) * MS
        buy = rng.random() < 0.5
        px = state["px"] = state["px"] + rng.choice((-0.5, -0.25, 0, 0, 0.25, 0.5))
        kind = rng.random()
        if kind < 0.45:                                    # barrida: muchos eventos chicos, precio que avanza, sellos iguales o vecinos
            for j in range(rng.choice((3, 8, 20, 45, 120))):
                state["t"] += rng.choice((0, 0, 0, 0, 1, 4)) * MS
                if rng.random() < 0.4:
                    px += 0.25 if buy else -0.25
                v = rng.choice((1, 1, 1, 1, 2, 3, 5, 10, 30))
                ab, aa = (px - 0.25, px) if buy else (px, px + 0.25)
                st = age = None
                if live:
                    r = rng.random()
                    st = (ab, aa) if r < 0.9 else ((px - 0.25, px + 0.25) if r < 0.95 else None)
                    age = rng.choice((0.5, 30.0, 60001.0)) if st else None
                emit(src, px, v, ab, aa, st, age)
                bad = rng.random()
                if bad < 0.01:
                    emit(src, px, 0, ab, aa)               # volumen inválido en medio del grupo
                elif bad < 0.02:
                    emit(src, px + 0.1, 7, ab, aa)         # precio fuera de la grilla
                elif bad < 0.05:
                    emit(src, px, rng.choice((1, 2)), px - 0.25, px + 0.25)   # uno dentro del spread: corta
            state["px"] = px
        elif kind < 0.65:                                  # todo en un precio (alguien absorbe): muchas ejecuciones sin mover el precio
            ab, aa = (px - 0.25, px) if buy else (px, px + 0.25)
            for j in range(rng.choice((2, 15, 60, 150))):
                state["t"] += rng.choice((0, 0, 0, 2, 12)) * MS
                emit(src, px, rng.choice((1, 1, 2, 4, 20)), ab, aa, (ab, aa) if live else None, 1.0 if live else None)
        elif kind < 0.80:                                  # bloque: una ejecución grande sola
            ab, aa = (px - 0.25, px) if buy else (px, px + 0.25)
            emit(src, px, rng.choice((19, 20, 21, 49, 50, 99, 100, 101, 250)), ab, aa, (ab, aa) if live else None, 2.0 if live else None)
            if rng.random() < 0.3:                         # dos idénticas separadas por una del otro lado, misma hora
                emit(src, px - 0.25 if buy else px + 0.25, 1, *((px - 0.25, px) if not buy else (px - 0.25, px)))
                emit(src, px, rows and int(rows[-2].split(",")[8]) or 20, ab, aa, (ab, aa) if live else None, 2.0 if live else None)
        elif kind < 0.90:                                  # lados alternados con la misma hora: nada se suma
            for j in range(rng.choice((6, 14, 40))):
                b2 = j % 2 == 0
                emit(src, px, rng.choice((1, 9, 10, 19)), *((px - 0.25, px) if b2 else (px, px + 0.25)))
        elif kind < 0.97:                                  # sin cotización, bloqueada o cruzada: lado indeterminado (también se agrupan entre sí)
            for j in range(rng.choice((1, 4, 30))):
                q = rng.random()
                ab, aa = (None, None) if q < 0.4 else ((px, px) if q < 0.7 else ((px + 0.25, px) if q < 0.9 else (px - 0.25, None)))
                emit(src, px, rng.choice((1, 5, 25)), ab, aa, (px - 0.25, px) if live and rng.random() < 0.5 else None, 5.0 if live else None)
        else:                                              # tramo con la firma de sustitución (bid = last, ask = bid + 1 tick) en todos los eventos
            for j in range(rng.choice((480, 520, 700))):
                state["t"] += rng.choice((0, 1, 5)) * MS
                emit(src, px, 3 if j % 50 == 49 else 1, px, px + 0.25, (px, px + 0.25) if live else None, 1.0 if live else None)
    return rows


SYNTH_CASES = ((20, 0), (20, 12), (20, 50), (100, 50))      # (umbral, pausa)


def generate(out, n=30000):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "SYNTHETIC_rafagas_trades.csv")
    rows = synth_rows(n=n)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(bt.TRADE_HEADER + "\n" + "\n".join(rows) + "\n")
    parts = []
    for T, P in SYNTH_CASES:
        gr = run_capture(path, T, P)
        write_rows(os.path.join(out, f"SYNTHETIC_rafagas_py_u{T}_p{P}.csv"), gr.rows)
        kinds = collections.Counter(r["tipo"] for r in gr.rows)
        notes = collections.Counter(r["nota"] for r in gr.rows)
        parts.append(f"umbral {T} pausa {P}: {len(gr.rows)} ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))}; notas {', '.join(f'{k} {v}' for k, v in sorted(notes.items()))})")
    print(f"rafagas.py: captura SINTÉTICA de {len(rows):,} filas | marcas esperadas: " + " | ".join(parts))
    return 0


def compare_synth(out):
    code = 0
    for T, P in SYNTH_CASES:
        got = os.path.join(out, f"obtenido_u{T}_p{P}.csv")
        exp = os.path.join(out, f"SYNTHETIC_rafagas_py_u{T}_p{P}.csv")
        if not os.path.exists(got):
            print(f"falta {got}")
            return 1
        a, b = bt.load_marks(got), bt.load_marks(exp)
        diffs = sum(1 for x, y in zip(a, b) for c in GCOLS if str(x.get(c, "")) != str(y.get(c, "")))
        ok = len(a) == len(b) and len(a) > 0 and diffs == 0
        print(f"   umbral {T}, pausa {P} ms: C# {len(a)} marcas, Python {len(b)} | campos distintos {diffs}" + ("" if ok else "   <-- DIFERENCIAS"))
        if not ok:
            code = 1
    print("Resultado: " + ("COINCIDEN (todas las marcas agrupadas y todos los campos, en los 4 casos)" if code == 0 else "DIFERENCIAS"))
    return code


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails = []
    done = [0]

    def check(cond, name):
        done[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    T0 = datetime(2026, 11, 24, 11, 31, 7, 124000)           # hora de NinjaTrader (Argentina) = 09:31:07.124 ET

    def run(events, threshold=20, pause=50):
        """events = [(ms desde T0, precio, volumen, bid, ask[, fuente[, flujo]])] -> marcas."""
        gr = Grouper(threshold, pause)
        for i, e in enumerate(events):
            dt = T0 + timedelta(milliseconds=e[0])
            nt = dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{dt.microsecond * 10:07d}"
            u = dt + timedelta(hours=3)
            utc = u.strftime("%Y-%m-%dT%H:%M:%S") + f".{u.microsecond * 10:07d}Z"
            gr.add(e[7] if len(e) > 7 else i, i + 1, e[5] if len(e) > 5 else "HIST_TICKBAR", nt, utc, e[1], e[2], e[3], e[4], e[6] if len(e) > 6 else None)
        gr.close()
        return gr.rows

    buy = lambda ms, p, v: (ms, p, v, p - 0.25, p)
    sell = lambda ms, p, v: (ms, p, v, p, p + 0.25)
    check(local_units("2026-11-24T11:31:07.1240000") - local_units("2026-11-24T11:31:07.0740000") == 50 * MS and local_units("2026-11-24T11:31:07") % SEC == 0,
          "hora de NinjaTrader a unidades de 100 ns")
    check(nt_of_utc_text("2026-11-24T14:31:07.1240001Z") == local_units("2026-11-24T11:31:07.1240001") and ncd_ticks.iso(nt_of_utc_text("2026-11-25T14:43:11.2400000Z"))
          == "2026-11-25T11:43:11.2400000", "hora UTC del registro a hora de NinjaTrader (la de los ticks del disco)")
    m = run([buy(0, 26000.25, 1)] * 20)
    check(len(m) == 1 and m[0]["volumen"] == 20 and m[0]["eventos"] == 20 and m[0]["tipo"] == "UN_PRECIO" and m[0]["lado"] == "ASK" and m[0]["niveles"] == 1
          and m[0]["tramo"] == "APERTURA" and m[0]["ny_time"] == "2026-11-24T09:31:07.1240000" and m[0]["serie_idx"] == 0 and m[0]["serie_idx_fin"] == 19,
          "veinte ejecuciones de 1 seguidas al ask = una marca de 20")
    check(len(run([buy(0, 26000.25, 1)] * 19 + [buy(51, 26000.25, 1)])) == 0, "19 seguidas + 1 después de la pausa: ninguna marca")
    check(len(run([buy(0, 26000.25, 10), buy(50, 26000.25, 10)])) == 1 and len(run([buy(0, 26000.25, 10), buy(51, 26000.25, 10)])) == 0,
          "50 ms exactos con pausa 50 = mismo grupo; 51 ms, no")
    m = run([buy(0, 26000.25, 10), buy(40, 26000.25, 10), buy(80, 26000.25, 10)], 30)
    check(len(m) == 1 and m[0]["nt_time_fin"] == "2026-11-24T11:31:07.2040000", "la pausa se mide entre eventos seguidos, no contra el primero")
    check(len(run([buy(0, 26000.25, 10), buy(1, 26000.25, 10), buy(1, 26000.25, 10)], 20, 0)) == 1, "pausa 0 = solo eventos con la misma hora")
    check(len(run([buy(0, 26000.25, 15), sell(0, 26000.0, 1), buy(0, 26000.25, 15), (0, 26000.25, 1, None, None), buy(0, 26000.25, 15)])) == 0,
          "un evento del otro lado o sin lado corta el grupo")
    m = run([(0, 26000.25, 15, None, None), (0, 26000.5, 15, 26000.5, 26000.5)])
    check(len(m) == 1 and m[0]["lado"] == "INDETERMINADO" and m[0]["nota"] == "SIN_BIDASK" and m[0]["bid"] == "" and m[0]["volumen"] == 30, "eventos seguidos sin lado se agrupan entre sí")
    m = run([buy(0, 26000.25, 10), buy(0, 26000.5, 10), buy(4, 26000.75, 20)], 40)
    check(len(m) == 1 and m[0]["tipo"] == "BARRIDA" and m[0]["niveles"] == 3 and m[0]["precio"] == "26000.5" and m[0]["precio_primero"] == "26000.25"
          and m[0]["precio_ultimo"] == "26000.75" and m[0]["mayor_evento"] == 20 and m[0]["bid"] == "26000" and m[0]["ask"] == "26000.25", "barrida de 3 precios: medio, primero, último")
    m = run([sell(0, 26000.5, 10), sell(0, 26000.25, 10)])
    check(m[0]["precio"] == "26000.5" and m[0]["lado"] == "BID", "precio medio justo entre dos ticks redondea hacia arriba")
    m = run([buy(0, 26000.25, 150)], 100)
    check(len(m) == 1 and m[0]["tipo"] == "BLOQUE" and m[0]["eventos"] == 1, "una sola ejecución de 150 = bloque")
    m = run([buy(0, 26000.25, 15), (0, 26000.25, 0, 26000.0, 26000.25), (0, 26000.1, 40, 26000.0, 26000.25), buy(0, 26000.25, 15)])
    check(len(m) == 1 and m[0]["volumen"] == 30 and m[0]["eventos"] == 2, "los eventos inválidos se ignoran (no cortan ni suman)")
    e = buy(0, 26000.25, 15)
    check(len(run([e + ("HIST_TICKBAR", None, 0), e + ("HIST_TICKBAR", None, 5)])) == 0, "un salto en la serie corta el grupo")
    check(len(run([buy(0, 26000.25, 10), buy(-3, 26000.25, 10)])) == 1 and len(run([buy(0, 26000.25, 10), buy(-51, 26000.25, 10)])) == 0,
          "sello apenas anterior no corta; uno 51 ms anterior, sí")
    m = run([buy(0, 26000.25, 30), sell(0, 26000.0, 1), buy(0, 26000.25, 30)], 30)
    check(len(m) == 2 and [r["ocurrencia"] for r in m] == [1, 2] and [r["n_dia"] for r in m] == [1, 2], "dos marcas agrupadas idénticas: ocurrencia 1 y 2")
    m = run([buy(0, 26000.25, 10), buy(2, 26000.25, 10) + ("RT_LIVE", (26000.0, 26000.25))])
    check(len(m) == 1 and m[0]["fuente"] == "HIST_TICKBAR", "un grupo puede empezar en el histórico y terminar en vivo")
    m = run([buy(0, 26000.25, 10) + ("RT_LIVE", (26000.0, 26000.25)), buy(0, 26000.25, 10) + ("RT_LIVE", (26000.0, 26000.5)), buy(0, 26000.25, 10) + ("RT_LIVE", (26000.0, 26000.25))], 10)
    check([r["lado"] for r in m] == ["ASK", "INDETERMINADO", "ASK"] and m[1]["nota"] == "DISCREPA_CON_FLUJO", "vivo: un evento cuyo bid/ask asociado discrepa con el flujo corta el grupo")
    m = run([(0, 26000.0, 1, 26000.0, 26000.25)] * 520, 20)
    check(len(m) == 2 and m[0]["lado"] == "BID" and m[0]["volumen"] == 499 and m[1]["lado"] == "INDETERMINADO" and m[1]["nota"] == "BIDASK_SINTETICO"
          and m[1]["volumen"] == 21 and m[1]["serie_idx"] == 499, "firma de sustitución: desde el evento 500 el lado pasa a indeterminado (otro grupo)")
    # la agrupación rápida sobre ticks (enteros) contra el agrupador de capturas, sin tramos sintéticos
    rng = random.Random(5)
    ticks, evs, t = [], [], 0
    for i in range(5000):
        t += rng.choice((0, 0, 0, 4, 8, 60, 300))
        p = 104000 + rng.randint(-6, 6)
        v = rng.choice((1, 1, 1, 2, 5, 40))
        q = rng.random()
        b, a = (p - 1, p) if q < 0.45 else ((p, p + 1) if q < 0.9 else ((p, p) if q < 0.95 else (p - 1, p + 1)))
        if q < 0.9 and rng.random() < 0.5:
            b, a = (b - 1, a) if q < 0.45 else (b, a + 1)        # spread de 2 ticks: sin la firma de sustitución
        ticks.append((local_units("2026-11-24T11:31:07") + t * MS, p, v, b, a))
        evs.append((1000 * 0 + t - 124, p * TICK, v, b * TICK, a * TICK))
    for pause in (0, 12, 50):
        fast = [(g[10], g[3], g[4], kind_of(g)) for g in tick_groups(ticks, pause * MS) if g[3] >= 25]
        slow = [(r["serie_idx"], r["volumen"], r["eventos"], r["tipo"]) for r in run(evs, 25, pause)]
        check(len(fast) > 20 and fast == slow, f"agrupación rápida sobre ticks = agrupador de capturas (pausa {pause} ms, {len(fast)} marcas)")
    rows = synth_rows(n=4000)
    check(rows == synth_rows(n=4000) and len(rows) >= 4000, "captura sintética determinista")
    print(f"rafagas.py autoprueba: {done[0] - len(fails)} ok, {len(fails)} fallas")
    return 1 if fails else 0


# ---------------------------------------------------------------- entrada
def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--captura" in argv:
        T, P = int(arg(argv, "--umbral", str(DEFAULT_T))), int(arg(argv, "--pausa", str(DEFAULT_PAUSE)))
        gr = run_capture(arg(argv, "--captura"), T, P)
        if gr is None:
            print("captura sin las columnas necesarias")
            return 1
        write_rows(arg(argv, "--salida"), gr.rows)
        print(f"rafagas.py: {gr.events:,} filas ({gr.invalid} inválidas) | umbral {T}, pausa {P} ms: {len(gr.rows):,} marcas, {sum(r['volumen'] for r in gr.rows):,} contratos")
        return 0
    if "--cruzar" in argv:
        i = argv.index("--cruzar")
        return cross(argv[i + 1], argv[i + 2], arg(argv, "--report"), arg(argv, "--nombre-a", "C#"), arg(argv, "--nombre-b", "Python"))
    if "--generar" in argv:
        return generate(arg(argv, "--generar"))
    if "--comparar" in argv:
        return compare_synth(arg(argv, "--comparar"))
    if "--tabla" in argv:
        return table(arg(argv, "--db"), arg(argv, "--historia"), arg(argv, "--dir"), int(arg(argv, "--fechas", "10")))
    if "--vivo-historico" in argv:
        return live_vs_history(arg(argv, "--vivo-historico"), arg(argv, "--db"), arg(argv, "--report"))
    if "--eventos" in argv:
        return events(arg(argv, "--db"), arg(argv, "--eventos"), int(arg(argv, "--pausa", str(DEFAULT_PAUSE))))
    if "--grafica" in argv:
        return chart_contrast(arg(argv, "--grafica"), arg(argv, "--estado"), arg(argv, "--db"), arg(argv, "--report"), arg(argv, "--detalle"), arg(argv, "--fecha"))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
