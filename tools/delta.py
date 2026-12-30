"""Delta y delta acumulado (regla DELTA-v0.1). Contraparte independiente, en Python, de src/DeltaCore.cs, que es lo que dibuja el
indicador MNQDelta.

Regla: cada evento Last se suma en la vela que lo contiene. Lado según la cotización asociada al evento: precio <= bid -> venta
agresiva ; precio >= ask -> compra agresiva ; si falta, está fuera de la grilla, bid >= ask, el precio queda adentro del spread o la
cotización es sintética -> sin lado. Δ de la vela = compras − ventas. Delta acumulado (CVD) = suma corrida de las compras − ventas,
evento por evento, desde el inicio de su tramo. Tramos, en hora de Nueva York y con la fecha operativa CME (desde las 18:00 ET es
del día siguiente):
  modo 0 (AperturaYGlobex): GLOBEX de 18:00 a 09:30 y RTH de 09:30 a 17:00 -> vuelve a cero a las 18:00 y a las 09:30.
  modo 1 (SoloGlobex):      un tramo de 18:00 a 17:00 -> vuelve a cero solo a las 18:00.
Un tramo nuevo (más tarde que el actual) se detecta por el evento; un evento con hora de un tramo anterior se suma en el actual.
Por vela: acumulado de apertura, máximo, mínimo y cierre, corrido evento por evento. Es un dato, no una señal.

Uso (todo con python -I -X utf8):
  delta.py --autoprueba
  delta.py --captura <_trades.csv> --minutos N [--modo 0|1] --salida <csv>
      Una fila por vela (mismo formato que el registro del indicador), con velas de N minutos alineadas al reloj.
  delta.py --cruzar <a.csv> <b.csv> [--report <txt>] [--nombre-a X] [--nombre-b Y]
      Comparación estricta, vela por vela y campo por campo (C# contra Python sobre los mismos eventos).
  delta.py --generar <dir>
      Captura SINTÉTICA con casos de borde (límites de las 09:30 y las 18:00 de Nueva York en invierno y en verano, hora que
      retrocede, sin cotización, cotización sintética) para cruzarla con DeltaCheck.
  delta.py --grafica <registro del indicador .csv> --estado <_estado.txt> --db <Documents\\NinjaTrader 8\\db\\tick>
           [--report <txt>] [--detalle <csv>]
      Las velas que escribió la gráfica contra las que salen de los ticks del disco con las mismas velas.
"""
import collections
import csv
import os
import random
import sys
from datetime import date, datetime, time, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import bigtrades as bt  # noqa: E402
import ncd_ticks  # noqa: E402
import rafagas  # noqa: E402

RULE = "DELTA-v0.1"
TICK = bt.TICK
SEC = ncd_ticks.SEC
MS = 10000
COLS = ("cierre_nt,cierre_utc,trade_date,tramo,segmento,ventas,compras,sin_lado,delta,cvd_apertura,cvd_maximo,cvd_minimo,cvd_cierre,operaciones,fuente,"
        "volumen_vela").split(",")
MODES = {0: "AperturaYGlobex", 1: "SoloGlobex"}


# ---------------------------------------------------------------- tiempo (propio, sin pasar por el C#)
def ny_of_nt(t):
    """Hora de NinjaTrader en unidades de 100 ns (las de ncd_ticks) -> datetime de Nueva York."""
    utc = ncd_ticks.to_dt(t) - timedelta(hours=ncd_ticks.NT_UTC_OFFSET_H)
    return utc + timedelta(hours=amt_levels.ny_offset_hours(utc))


def key_of(t, mode):
    """Tramo de un instante: (fecha operativa como número de día, fase). Fase 1 = RTH (09:30 a 17:00 ET) solo en el modo 0."""
    ny = ny_of_nt(t)
    tod = ny.time()
    day = (ny.date() + timedelta(days=1) if tod >= time(18, 0) else ny.date()).toordinal()
    phase = 1 if (mode == 0 and time(9, 30) <= tod < time(17, 0)) else 0
    return (day, phase)


def segment_name(key, mode):
    return "SESION" if mode == 1 else ("RTH" if key[1] == 1 else "GLOBEX")


# ---------------------------------------------------------------- una pasada
class Deltas:
    """Delta de cada vela y delta acumulado, desde eventos en el orden de la serie. La vela de cada evento la decide quien llama."""

    def __init__(self, mode=0):
        self.mode = mode
        self.ring = collections.deque()
        self.hits = 0
        self.events = self.invalid = self.synthetic = self.resets = 0
        self.volume = self.buy = self.sell = self.neutral = 0
        self.cvd = 0
        self.cur = None
        self.bars = collections.OrderedDict()          # clave de la vela (cierre) -> dict

    def add(self, bar, src, p, vol, ab, aa, t):
        """p, ab, aa = precio y cotización asociada (None si falta); t = hora de NinjaTrader en unidades de 100 ns."""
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
        key = key_of(t, self.mode)
        if self.cur is None:
            self.cur = key
        elif key > self.cur:
            self.cur = key
            self.cvd = 0
            self.resets += 1
        b = self.bars.get(bar)
        if b is None:
            b = self.bars[bar] = dict(buy=0, sell=0, neu=0, n=0, rt=False, open=self.cvd, high=self.cvd, low=self.cvd, close=self.cvd, key=self.cur)
        if side == "ASK":
            b["buy"] += vol
            self.cvd += vol
            self.buy += vol
        elif side == "BID":
            b["sell"] += vol
            self.cvd -= vol
            self.sell += vol
        else:
            b["neu"] += vol
            self.neutral += vol
        b["n"] += 1
        b["key"] = self.cur
        b["close"] = self.cvd
        b["high"] = max(b["high"], self.cvd)
        b["low"] = min(b["low"], self.cvd)
        if src.startswith("RT_"):
            b["rt"] = True
        self.volume += vol
        return True


def close_of(t, minutes):
    """Cierre de la vela de 'minutes' minutos (alineada al reloj) que contiene la hora t; un evento justo en el límite es de la siguiente."""
    period = minutes * 60 * SEC
    return (t // period + 1) * period


def bar_row(close, b, mode, bar_volume=None):
    ny = ny_of_nt(close - MS)                            # el instante anterior al cierre: la vela 09:30-09:31 es de la apertura
    tod = ny.time()
    if not (time(9, 30) <= tod < time(16, 0)):
        tramo = "ETH"
    else:
        tramo = "APERTURA" if tod < time(10, 30) else "RESTO_RTH"
    utc = ncd_ticks.iso(close - ncd_ticks.NT_UTC_OFFSET_H * 3600 * SEC) + "Z"
    key = b["key"]
    return {
        "cierre_nt": ncd_ticks.iso(close), "cierre_utc": utc, "trade_date": date.fromordinal(key[0]).isoformat(), "tramo": tramo,
        "segmento": segment_name(key, mode), "ventas": str(b["sell"]), "compras": str(b["buy"]), "sin_lado": str(b["neu"]), "delta": str(b["buy"] - b["sell"]),
        "cvd_apertura": str(b["open"]), "cvd_maximo": str(b["high"]), "cvd_minimo": str(b["low"]), "cvd_cierre": str(b["close"]), "operaciones": str(b["n"]),
        "fuente": "RT" if b["rt"] else "HIST", "volumen_vela": "" if bar_volume is None else str(bar_volume),
    }


def run_capture(path, minutes, mode=0):
    d = Deltas(mode)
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
            d.add(last, c[i_src], bt.num(c[i_px]), int(c[i_vol]), bt.num(c[i_ab]), bt.num(c[i_aa]), t)
    d.backwards, d.bad_rows = back, bad
    return d


def rows_of(d):
    return [bar_row(close, b, d.mode) for close, b in d.bars.items()]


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
    say(f"CRUCE DE DELTA ({RULE})   delta.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   {label_a}: {a_path} ({len(a):,} velas, {sum(int(r['ventas']) + int(r['compras']) + int(r['sin_lado']) for r in a):,} contratos)")
    say(f"   {label_b}: {b_path} ({len(b):,} velas, {sum(int(r['ventas']) + int(r['compras']) + int(r['sin_lado']) for r in b):,} contratos)")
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
        segs = collections.Counter(r["segmento"] for r in a)
        resets = sum(1 for p, q in zip(a, a[1:]) if (q["trade_date"], q["segmento"]) != (p["trade_date"], p["segmento"]))
        say(f"   velas por tramo: {dict(segs)} · cambios de tramo entre velas: {resets} · acumulado final de la última vela: {a[-1]['cvd_cierre']}")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in examples:
            say(e)
    say(f"   Campos comparados por vela: {len(cols)} ({', '.join(cols)}).")
    say("Resultado: " + ("COINCIDEN (mismas velas y todos los campos, acumulados incluidos)" if ok else "SIN VELAS QUE COMPARAR" if not a and not b else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- registro de la gráfica contra los ticks del disco
def disk_deltas(folder, start, end, closes, mode):
    """Deltas desde los ticks del disco en [start, end): cada tick va a la primera vela de 'closes' (ordenadas) que cierra DESPUÉS de su hora."""
    tick, rows, missing = ncd_ticks.ticks_between(folder, start, end)
    d = Deltas(mode)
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
        d.add(closes[k], "HIST_TICKBAR", r[1] * TICK, r[2], r[3] * TICK, r[4] * TICK, t)
    return d, rows, missing, orphan


def chart_contrast(csv_path, status_path, db_root, report_path=None, detail_path=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"DELTA DE LA GRÁFICA CONTRA LOS TICKS DEL DISCO ({RULE})   delta.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st = bt.read_status(status_path)
    a = bt.load_marks(csv_path)
    say(f"   gráfica: {csv_path} ({len(a):,} velas) · versión {st.get('version', '?')} · regla {st.get('regla', '?')} · velas de {st.get('serie_principal', '?')} · reinicio {st.get('reinicio', '?')}")
    mode = 1 if st.get("reinicio") == "SoloGlobex" else 0
    if st.get("regla") != RULE or not st.get("primer_tick_utc") or not a:
        say("   El registro no es de MNQDelta, está vacío o le falta el estado.")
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
        d, rows, missing, orphan = disk_deltas(folder, first, last + 1, closes, mode)
    except ncd_ticks.NcdError as e:
        say(f"   Ticks del disco no interpretables: {e}")
        say("Resultado: SIN DATOS")
        return 1
    disk_end = rows[-1][0] if rows else first
    say(f"   disco: {len(rows):,} ticks en ese tramo → {len(d.bars):,} velas con volumen"
        + (f" · {len(missing)} horas sin archivo (mercado cerrado o sin bajar; la primera, {missing[0]})" if missing else "")
        + (f" · {orphan:,} ticks posteriores a la última vela del registro" if orphan else ""))
    # Se comparan las velas armadas solo con histórico y ya cerradas tanto para la gráfica como para el disco.
    lim = min(last_hist, disk_end) - SEC
    ah = [r for r in a if r["fuente"] == "HIST" and rafagas.local_units(r["cierre_nt"]) <= lim]
    fields = ["ventas", "compras", "sin_lado", "delta", "cvd_apertura", "cvd_maximo", "cvd_minimo", "cvd_cierre", "operaciones", "trade_date", "tramo", "segmento", "cierre_utc"]
    diffs, bad, missing_disk, vol_same, vol_known = collections.Counter(), [], 0, 0, 0
    detail = []
    for r in ah:
        c = rafagas.local_units(r["cierre_nt"])
        b = d.bars.get(c)
        if r["volumen_vela"] != "":
            vol_known += 1
            vol_same += r["volumen_vela"] == str(int(r["ventas"]) + int(r["compras"]) + int(r["sin_lado"]))
        if b is None:
            missing_disk += 1
            detail.append((r, None, "SOLO_EN_GRAFICA"))
            continue
        y = bar_row(c, b, mode)
        dif = [f for f in fields if str(r.get(f, "")) != str(y[f])]
        for f in dif:
            diffs[f] += 1
        if dif and len(bad) < 8:
            bad.append(f"      vela {r['cierre_nt']}: " + ", ".join(f"{f} {r.get(f, '')} vs {y[f]}" for f in dif[:5]))
        detail.append((r, y, "DISTINTA" if dif else "COINCIDE"))
    keys = {rafagas.local_units(r["cierre_nt"]) for r in ah}
    only_disk = [c for c in d.bars if c <= lim and c not in keys]
    same = sum(1 for _r, _y, s in detail if s == "COINCIDE")
    say()
    say(f"   HISTÓRICO (velas cerradas hasta 1 s antes del paso a vivo): gráfica {len(ah):,} velas · iguales al disco en todos los campos: {same:,} · "
        f"distintas: {sum(1 for _r, _y, s in detail if s == 'DISTINTA'):,} · sin ticks en el disco: {missing_disk:,} · solo en el disco: {len(only_disk):,}")
    tot = sum(int(r["ventas"]) + int(r["compras"]) + int(r["sin_lado"]) for r in ah)
    if tot:
        say(f"   Contratos en la gráfica {tot:,} · ventas {100.0 * sum(int(r['ventas']) for r in ah) / tot:.2f} % · compras {100.0 * sum(int(r['compras']) for r in ah) / tot:.2f} % · "
            f"sin lado {100.0 * sum(int(r['sin_lado']) for r in ah) / tot:.3f} %")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{f} {n:,}" for f, n in sorted(diffs.items())))
        for e in bad:
            say(e)
    elif same:
        say(f"   Campos comparados ({', '.join(fields)}): todos iguales")
    if vol_known:
        say(f"   Otro camino de datos de NinjaTrader: Σ de la vela = volumen de la vela de la gráfica en {vol_same:,} de {vol_known:,} velas"
            + ("" if vol_same == vol_known else " (las velas de la gráfica salen de las barras de minuto del proveedor; el delta, de los ticks)"))
    segs = collections.Counter((r["trade_date"], r["segmento"]) for r in ah)
    say("   Velas por fecha operativa y tramo: " + " · ".join(f"{k[0][5:]} {k[1]} {v}" for k, v in sorted(segs.items())))
    live = [r for r in a if r["fuente"] != "HIST"]
    if live:
        say(f"   Velas con eventos en vivo: {len(live):,} (no se comparan: en vivo el sello de hora es otro y un evento puede caer en la vela vecina)")
    ok = same > 0 and same == len(ah) and not only_disk
    say("Resultado: " + ("SIN VELAS HISTÓRICAS QUE COMPARAR" if not ah else "HISTÓRICO COINCIDE" if ok else "HISTÓRICO CON DIFERENCIAS"))
    if detail_path:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["cierre_nt", "trade_date", "segmento", "ventas", "compras", "sin_lado", "delta", "cvd_cierre", "cvd_cierre_disco", "estado"])
            for r, y, s in detail:
                w.writerow([r["cierre_nt"], r["trade_date"], r["segmento"], r["ventas"], r["compras"], r["sin_lado"], r["delta"], r["cvd_cierre"], y["cvd_cierre"] if y else "", s])
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- captura sintética
TRADE_COLS = bt.TRADE_HEADER.split(",")


def _row(seq, nt, src, price, vol, ab, aa):
    r = [""] * len(TRADE_COLS)
    r[0], r[1], r[2] = str(seq), src, ncd_ticks.iso(nt)
    r[7], r[8] = f"{price:.2f}".rstrip("0").rstrip("."), str(vol)
    r[15] = "" if ab is None else f"{ab:.2f}".rstrip("0").rstrip(".")
    r[16] = "" if aa is None else f"{aa:.2f}".rstrip("0").rstrip(".")
    return r


def synth_rows(seed=20261206):
    """Eventos sintéticos: tramos de 10 minutos alrededor de cada límite, con lado, sin lado, saltos de hora, un bloque sin cotización
    y un bloque de cotización sintética. Hora de NinjaTrader (Argentina, UTC-3)."""
    rnd = random.Random(seed)
    # En orden cronológico (un tramo más tarde reinicia; uno anterior se suma en el actual).
    windows = [
        (datetime(2026, 7, 14, 10, 25), 10),      # 09:25 a 09:35 ET: límite de las 09:30 (verano de Nueva York, UTC-4: la gráfica está 1 h adelante)
        (datetime(2026, 7, 14, 18, 55), 10),      # 17:55 a 18:05 ET: límite de las 18:00 en verano (19:00 en la gráfica)
        (datetime(2026, 11, 24, 11, 25), 10),     # 09:25 a 09:35 ET: límite de las 09:30 (invierno, UTC-5: la gráfica está 2 h adelante)
        (datetime(2026, 11, 24, 18, 55), 8),      # 16:55 a 17:03 ET: la hora siguiente al cierre de la regular y los primeros minutos de la pausa
        (datetime(2026, 11, 24, 19, 55), 10),     # 17:55 a 18:05 ET: límite de las 18:00 (los eventos de 17:55 a 18:00 son de la pausa)
        (datetime(2026, 11, 25, 11, 28), 5),      # al día siguiente, otra vez la apertura
    ]
    rows, seq = [], 0
    price = 26000.0
    for start, minutes in windows:
        t = ncd_ticks.from_dt(start)
        end = t + minutes * 60 * SEC
        syn_left = 0
        while t < end:
            seq += 1
            t += rnd.randint(5, 120) * MS                       # entre 5 y 120 ms
            step = rnd.choice((-1, -1, 0, 1, 1)) * TICK
            price = max(1000.0, price + step)
            vol = rnd.choice((1, 1, 1, 1, 2, 3, 5, 12, 40))
            r = rnd.random()
            ab = price - TICK
            aa = price
            if r < 0.45:                                         # compra al ask
                ab, aa = price - TICK, price
            elif r < 0.90:                                       # venta al bid
                ab, aa = price, price + TICK
            elif r < 0.94:                                       # adentro del spread
                ab, aa = price - TICK, price + TICK
            elif r < 0.97:
                ab = aa = None                                   # sin cotización
            else:
                ab, aa = price + TICK, price                     # cruzada
            tt = t
            if rnd.random() < 0.01:
                tt = t - rnd.randint(30, 400) * SEC              # la hora retrocede (también a través de un límite)
            rows.append(_row(seq, tt, "HIST_TICKBAR", price, vol, ab, aa))
        if start == datetime(2026, 11, 24, 11, 25):              # bloque de cotización sintética pegado a la apertura
            for _ in range(560):
                seq += 1
                t += 3 * MS
                rows.append(_row(seq, t, "HIST_TICKBAR", price, 1, price, price + TICK))
    return rows


def generate(out):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "SYNTHETIC_delta_trades.csv")
    rows = synth_rows()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(TRADE_COLS)
        w.writerows(rows)
    print(f"Captura sintética: {path} ({len(rows):,} eventos)")
    return 0


# ---------------------------------------------------------------- autoprueba
def self_test():
    ok = fails = 0

    def check(cond, name):
        nonlocal ok, fails
        if cond:
            ok += 1
        else:
            fails += 1
            print("FALLA:", name)

    def nt(day, h, m, s=0, ms=0, month=11):
        return ncd_ticks.from_dt(datetime(2026, month, day, h, m, s)) + ms * MS

    def buy(d, bar, t, p, v):
        return d.add(bar, "HIST_TICKBAR", p, v, p - TICK, p, t)

    def sell(d, bar, t, p, v):
        return d.add(bar, "HIST_TICKBAR", p, v, p, p + TICK, t)

    t0 = nt(24, 11, 31, 7, 124)
    # 1) lado, delta y acumulado
    d = Deltas(0)
    buy(d, 0, t0, 26000.25, 5), buy(d, 0, t0, 26000.25, 7), sell(d, 0, t0, 26000.25, 4), sell(d, 0, t0, 26000.00, 9)
    d.add(0, "HIST_TICKBAR", 26000.50, 2, 26000.25, 26000.75, t0)
    b = d.bars[0]
    check((b["buy"], b["sell"], b["neu"], b["n"]) == (12, 13, 2, 5) and d.cvd == -1, "compras 12, ventas 13, 2 sin lado, Δ −1")
    check((b["open"], b["high"], b["low"], b["close"]) == (0, 12, -1, -1), "acumulado: abre 0, máximo 12, mínimo −1, cierra −1")
    buy(d, 1, t0 + 60 * SEC, 26000.25, 20)
    b1 = d.bars[1]
    check((b1["open"], b1["close"], b1["high"], b1["low"]) == (-1, 19, 19, -1) and d.cvd == 19, "segunda vela: abre en el cierre de la anterior")
    # 2) reinicio a las 09:30 ET y 18:00 ET
    r = Deltas(0)
    buy(r, 0, nt(24, 11, 29, 59, 900), 26000.25, 10)
    buy(r, 1, nt(24, 11, 30), 26000.25, 3)
    sell(r, 1, nt(24, 11, 30, 0, 100), 26000.25, 1)
    check(r.bars[0]["close"] == 10 and r.bars[1]["open"] == 0 and r.bars[1]["close"] == 2 and r.bars[1]["high"] == 3 and r.resets == 1, "09:30:00 ET vuelve a cero")
    check(segment_name(r.bars[0]["key"], 0) == "GLOBEX" and segment_name(r.bars[1]["key"], 0) == "RTH", "tramos GLOBEX y RTH")
    q = Deltas(0)
    buy(q, 0, nt(24, 17, 59), 26000.25, 4)
    buy(q, 1, nt(24, 18, 30), 26000.25, 6)
    check(q.resets == 0 and q.bars[1]["open"] == 4 and q.bars[1]["close"] == 10, "16:30 ET sigue en el tramo de la regular")
    sell(q, 2, nt(24, 20, 0), 26000.25, 2)
    check(q.resets == 1 and q.bars[2]["open"] == 0 and q.bars[2]["close"] == -2 and date.fromordinal(q.bars[2]["key"][0]) == date(2026, 11, 25), "18:00 ET: sesión del día siguiente, vuelve a cero")
    # 3) modo 1
    g = Deltas(1)
    buy(g, 0, nt(24, 11, 29, 59, 900), 26000.25, 10)
    buy(g, 1, nt(24, 11, 30), 26000.25, 3)
    check(g.resets == 0 and g.bars[1]["open"] == 10 and g.bars[1]["close"] == 13, "SoloGlobex: a las 09:30 sigue de largo")
    sell(g, 2, nt(24, 20, 0), 26000.25, 2)
    check(g.resets == 1 and g.bars[2]["close"] == -2 and segment_name(g.bars[2]["key"], 1) == "SESION", "SoloGlobex: a las 18:00 vuelve a cero")
    # 4) verano de Nueva York
    v = Deltas(0)
    buy(v, 0, nt(14, 10, 29, 59, 900, month=7), 26000.25, 5)
    buy(v, 1, nt(14, 10, 30, month=7), 26000.25, 2)
    check(v.resets == 1 and v.bars[1]["open"] == 0 and v.bars[1]["close"] == 2, "verano: el límite de las 09:30 ET sale a las 10:30 de la gráfica")
    # 5) hora que retrocede
    bk = Deltas(0)
    buy(bk, 0, nt(24, 11, 31), 26000.25, 5)
    buy(bk, 0, nt(24, 11, 29), 26000.25, 3)
    check(bk.resets == 0 and bk.cvd == 8 and bk.bars[0]["close"] == 8, "hora que retrocede: no reinicia ni se pierde")
    # 6) inválidos
    iv = Deltas(0)
    check(not buy(iv, 0, t0, 26000.25, 0) and not iv.add(0, "HIST_TICKBAR", 26000.10, 5, 26000.00, 26000.25, t0) and iv.invalid == 2 and not iv.bars, "volumen cero o precio fuera de la grilla: ignorados")
    # 7) cotización sintética
    syn = Deltas(0)
    for _ in range(520):
        syn.add(0, "HIST_TICKBAR", 26000.00, 1, 26000.00, 26000.25, t0)
    sb = syn.bars[0]
    check(sb["sell"] == 499 and sb["neu"] == 21 and syn.synthetic == 21 and syn.cvd == -499, "cotización sintética: desde el evento 500 sin lado")
    # 8) sin cotización, bloqueada o cruzada
    nq = Deltas(0)
    nq.add(0, "HIST_TICKBAR", 26000.25, 3, None, None, t0)
    nq.add(0, "HIST_TICKBAR", 26000.25, 4, 26000.25, 26000.25, t0)
    nq.add(0, "HIST_TICKBAR", 26000.25, 5, 26000.50, 26000.25, t0)
    nq.add(0, "HIST_TICKBAR", 26000.75, 6, 26000.00, 26000.25, t0)
    nq.add(0, "HIST_TICKBAR", 25999.50, 7, 26000.00, 26000.25, t0)
    nb = nq.bars[0]
    check(nb["neu"] == 12 and nb["buy"] == 6 and nb["sell"] == 7 and nq.cvd == -1, "sin cotización, bloqueada o cruzada: sin lado")
    # 9) fila del registro, a mano (la misma de DeltaCheck)
    row = bar_row(nt(24, 11, 32), d.bars[0], 0, 27)
    text = ",".join(row[c] for c in COLS)
    check(text == "2026-11-24T11:32:00.0000000,2026-11-24T14:32:00.0000000Z,2026-11-24,APERTURA,RTH,13,12,2,-1,0,12,-1,-1,5,HIST,27", "fila del registro: " + text)
    rt = ",".join(bar_row(nt(24, 20, 1), q.bars[2], 0).values())
    check(rt.startswith("2026-11-24T20:01:00.0000000,2026-11-24T23:01:00.0000000Z,2026-11-25,ETH,GLOBEX,") and rt.endswith(",HIST,"), "fila de la noche: " + rt)
    # 10) vela de cierre de 5 minutos alineada al reloj; un evento justo en el límite es de la vela siguiente
    c5 = close_of(nt(24, 11, 30), 5)
    check(c5 == nt(24, 11, 35) and close_of(nt(24, 11, 29, 59, 999), 5) == nt(24, 11, 30), "vela de 5 minutos: el límite exacto es de la vela siguiente")
    # 11) control negativo: con otro modo, el resultado cambia
    alt = Deltas(1)
    buy(alt, 0, nt(24, 11, 29, 59, 900), 26000.25, 10)
    buy(alt, 1, nt(24, 11, 30), 26000.25, 3)
    check(alt.bars[1]["open"] != r.bars[1]["open"], "control negativo: SoloGlobex da otro acumulado que AperturaYGlobex en el mismo límite")
    print(f"AUTOPRUEBA delta (DELTA-v0.1, escenarios SINTÉTICOS): {ok} ok, {fails} fallas")
    return 0 if fails == 0 else 1


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--generar" in argv:
        return generate(arg(argv, "--generar"))
    if "--cruzar" in argv:
        i = argv.index("--cruzar")
        return cross(argv[i + 1], argv[i + 2], arg(argv, "--report"), arg(argv, "--nombre-a", "C#"), arg(argv, "--nombre-b", "Python"))
    if "--captura" in argv:
        minutes = int(arg(argv, "--minutos", "1"))
        mode = int(arg(argv, "--modo", "0"))
        d = run_capture(arg(argv, "--captura"), minutes, mode)
        if d is None:
            print("La captura no tiene las columnas esperadas.")
            return 2
        out = arg(argv, "--salida")
        write_rows(out, rows_of(d))
        print(f"delta.py captura: regla={RULE} modo={MODES[mode]} minutos={minutes} filas={d.events} velas={len(d.bars)} contratos={d.volume} ventas={d.sell} compras={d.buy} "
              f"sin_lado={d.neutral} invalidos={d.invalid} sinteticos={d.synthetic} reinicios={d.resets} cvd_final={d.cvd} hora_que_retrocede={d.backwards}")
        return 0
    if "--grafica" in argv:
        return chart_contrast(arg(argv, "--grafica"), arg(argv, "--estado"), arg(argv, "--db"), arg(argv, "--report"), arg(argv, "--detalle"))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
