"""Big Trades (regla BIG-v0.1): ejecuciones INDIVIDUALES grandes del MNQ. Contraparte independiente, en Python, del detector
del indicador MNQBigTrades (src/BigTradesCore.cs).

Regla: Big Trade = UN evento Last informado por el proveedor (una fila de la captura tick por tick) con volumen >= umbral.
No se suma nada: veinte filas de 1 contrato en el mismo precio y segundo no producen ninguna marca. Dos filas distintas con
la misma hora, precio y volumen producen dos marcas (ocurrencia 1 y 2). Lado = precio contra la cotización asociada a la fila:
>= ask -> ASK ; <= bid -> BID ; si falta, está fuera de la grilla, bid >= ask, el precio queda adentro del spread, la cotización
es sintética (firma bid = last, ask = bid + 1 tick en 98 % o más de los últimos 500 eventos) o, en vivo, no coincide con el
flujo de nivel 1 -> INDETERMINADO.

Uso (todo con python -I -X utf8):
  bigtrades.py --autoprueba
  bigtrades.py --analizar <_trades.csv> --trabajo <dir> [--umbrales 5,10,20,50]
      Una pasada por la captura: <captura>_resumen.json (tamaños por evento, marcas por tramo, cotización asociada) y
      <captura>_marcas_py_u<N>.csv (las marcas, con el mismo formato que el registro del indicador + seq_captura).
  bigtrades.py --informe --trabajo <dir> --dir <evidencia> [--historia historia_niveles.csv]
      evidencia\\bigtrades_umbrales.txt/.csv (marcas por hora con cada umbral: apertura 09:30-10:30 ET y resto de la RTH)
      y evidencia\\bigtrades_bidask.txt (¿es confiable el bid/ask asociado?).
  bigtrades.py --contrastar --marcas <csv> --referencia <csv> [--estricto] [--estado <_estado.txt>] [--resumen <_resumen.json>]
               [--fecha AAAA-MM-DD] [--solo-rth] [--tolerancia-ms N] [--report <txt>] [--detalle <csv>]
      Compara dos archivos de marcas (C# o registro del indicador contra las de Python desde la captura): cantidad total,
      hora, precio, volumen, lado. --estricto exige además la misma numeración (mismo tramo de datos en los dos).
  bigtrades.py --segundos --marcas <csv> --historia <historia_niveles.csv> --dir <evidencia> [--report <txt>]
      Cada marca RTH contra la barra de 1 segundo de MNQHistoria (otro camino de datos de NinjaTrader: la serie de 1 tick
      que usa el indicador): el precio tiene que estar entre el mínimo y el máximo del segundo, y el segundo tiene que
      admitir un evento de ese tamaño (volumen - operaciones + 1 >= contratos de la marca).
  bigtrades.py --generar <dir> | --comparar <dir>
      Captura SINTÉTICA con casos de borde y marcas esperadas; --comparar las contrasta con las que escribió BigTradesCheck.
  bigtrades.py --buscar <texto de la hora UTC> --capturas <a.csv> [<b.csv> ...] [--precio P] [--volumen V]
      Muestra las filas de las capturas cuya hora UTC empieza con ese texto (el que da la burbuja al señalarla).
  bigtrades.py --estudio --historia <historia_niveles.csv> --dir <evidencia> --trabajo <dir> [--umbral 20]
               [--db <Documents\\NinjaTrader 8\\db\\tick>] [--fechas AAAA-MM-DD,...]
      Primer toque del VAL de ayer (09:30-10:30 ET) en sesiones que abrieron debajo: ¿el evento del toque fue un Big Trade?
      Con --db el evento se lee de los ticks del disco de NinjaTrader (tools/ncd_ticks.py): el primer Last negociado
      exactamente en el VAL, en el orden del archivo, verificado contra las barras de 1 segundo de MNQHistoria.
      --fechas limita el estudio a esas sesiones (piloto) y no reescribe los archivos de evidencia.
"""
import collections
import csv
import json
import os
import random
import sys
from datetime import date, datetime, time as dtime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import ncd_ticks  # noqa: E402

RULE = "BIG-v0.1"
TICK = 0.25
THRESHOLDS = (5, 10, 20, 50)
DEFAULT_T = 20
SYN_SIZE, SYN_PCT = 500, 98
MAX_STREAM_AGE_MS = 60000.0
COLS = ("n,trade_date,n_dia,ny_time,utc,nt_time,precio,volumen,lado,nota,bid,ask,cotizacion,fuente,ocurrencia,serie_idx,tramo,umbral,"
        "flujo_bid,flujo_ask").split(",")
TRADE_HEADER = ("seq,source,nt_time,utc,ny_time,tz_flags,recv_utc,price,volume,quote_origin,bid,ask,bid_size,ask_size,quote_age_ms,"
                "attached_bid,attached_ask,quote_position,side,reason,sweep,trade_date,segment,ib,day_type,missing")
NOTE_CODE = {"SIN_BIDASK": "X", "BIDASK_INVALIDO": "V", "BIDASK_CRUZADO": "C", "DENTRO_DEL_SPREAD": "I"}
HOURS = {"APERTURA": 1.0, "RESTO_RTH": 5.5, "ETH": 16.5}     # 09:30-10:30 | 10:30-16:00 | 18:00-09:30 + 16:00-17:00 (ET)


# ---------------------------------------------------------------- regla
def on_grid(x):
    if x is None or not (x > 0):
        return False
    q = x / TICK
    return abs(q - round(q)) < 1e-6


def side_of(p, b, a):
    """(lado, nota) de un precio contra una cotización."""
    if b is None or a is None or not (b > 0) or not (a > 0):
        return "INDETERMINADO", "SIN_BIDASK"
    if not (on_grid(b) and on_grid(a) and on_grid(p)):
        return "INDETERMINADO", "BIDASK_INVALIDO"
    tb, ta, tp = round(b / TICK), round(a / TICK), round(p / TICK)
    if tb >= ta:
        return "INDETERMINADO", "BIDASK_CRUZADO"
    if tp >= ta:
        return "ASK", "OK"
    if tp <= tb:
        return "BID", "OK"
    return "INDETERMINADO", "DENTRO_DEL_SPREAD"


def usable(note):
    return note in ("OK", "DENTRO_DEL_SPREAD")


def num(s):
    return float(s) if s else None


def txt(x):
    """Mismo texto que escribe C# con el formato 0.########."""
    if x is None:
        return ""
    s = f"{x:.8f}".rstrip("0").rstrip(".")
    return s if s else "0"


def ny_text(utc_s):
    """Hora de Nueva York (regla de horario de verano propia de amt_levels) con el mismo texto que las capturas."""
    u = amt_levels.parse_utc(utc_s)
    ny = amt_levels.ny_from_utc(u)
    return ny.strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{u % amt_levels.UNIT:07d}", u


def bucket_of(u):
    td, seg, ib, _closed = amt_levels.describe(u)
    return td.isoformat(), ("ETH" if seg != "RTH" else ("APERTURA" if ib else "RESTO_RTH"))


def size_bucket(v):
    return "<5" if v < 5 else "5-9" if v < 10 else "10-19" if v < 20 else "20-49" if v < 50 else ">=50"


class Marker:
    """Marcas desde filas de captura, en el orden del archivo. Guarda las de volumen >= umbral mínimo; numerate() las numera por umbral."""

    def __init__(self, tmin):
        self.tmin = tmin
        self.ring = collections.deque()
        self.hits = 0
        self.pattern = self.observed = 0
        self.events = self.invalid = 0
        self.rt_checked = self.rt_agree = self.rt_fallback = 0
        self.base = []

    def add(self, idx, seq, src, nt_time, utc, p, vol, ab, aa, stream):
        """p, ab, aa = precio y cotización asociada (None si falta); stream = (bid, ask) del flujo de nivel 1 vigente, o None.
        Devuelve (lado, nota) según la cotización asociada, o None si el evento es inválido. Las marcas quedan en self.base."""
        self.events += 1
        if vol <= 0 or not on_grid(p):
            self.invalid += 1
            return None
        side_a, note_a = side_of(p, ab, aa)
        if on_grid(ab) and on_grid(aa):
            hit = round(ab / TICK) == round(p / TICK) and round(aa / TICK) == round(ab / TICK) + 1
            self.observed += 1
            if hit:
                self.pattern += 1
            if len(self.ring) == SYN_SIZE:
                self.hits -= self.ring.popleft()
            self.ring.append(1 if hit else 0)
            self.hits += 1 if hit else 0
        synthetic = len(self.ring) == SYN_SIZE and self.hits * 100 >= SYN_PCT * SYN_SIZE
        rt = src.startswith("RT_")
        side_s, note_s = "INDETERMINADO", "SIN_BIDASK"
        has_stream = rt and stream is not None
        if has_stream:
            side_s, note_s = side_of(p, stream[0], stream[1])
            if usable(note_a) and usable(note_s):
                self.rt_checked += 1
                if side_a == side_s:
                    self.rt_agree += 1
        if vol < self.tmin:
            return side_a, note_a
        bid = ab if note_a != "SIN_BIDASK" else None
        ask = aa if note_a != "SIN_BIDASK" else None
        sb = stream[0] if has_stream and note_s != "SIN_BIDASK" else None
        sa = stream[1] if has_stream and note_s != "SIN_BIDASK" else None
        if usable(note_a):
            quote = "ASOCIADA"
            if synthetic:
                side, note = "INDETERMINADO", "BIDASK_SINTETICO"
            elif has_stream and usable(note_s) and side_s != side_a:
                side, note = "INDETERMINADO", "DISCREPA_CON_FLUJO"
            else:
                side, note = side_a, note_a
        elif note_a in ("SIN_BIDASK", "BIDASK_INVALIDO") and has_stream and note_s == "OK":
            quote, side, note = "FLUJO_L1", side_s, "OK"
            self.rt_fallback += 1
        else:
            quote = "NINGUNA" if note_a == "SIN_BIDASK" else "ASOCIADA"
            side, note = "INDETERMINADO", note_a
        ny, u = ny_text(utc)
        td, bucket = bucket_of(u)
        m = dict(trade_date=td, ny_time=ny, utc=utc, nt_time=nt_time, precio=txt(p), volumen=vol, lado=side, nota=note, bid=txt(bid), ask=txt(ask),
                 cotizacion=quote, fuente=src, serie_idx=idx, tramo=bucket, flujo_bid=txt(sb), flujo_ask=txt(sa), seq_captura=seq, _pt=round(p / TICK))
        self.base.append(m)
        return side_a, note_a


def numerate(base, threshold):
    """Filas del registro para un umbral: n, n_dia y ocurrencia se cuentan entre las marcas de ese umbral."""
    out, per_day, occ, n = [], collections.Counter(), collections.Counter(), 0
    for m in base:
        if m["volumen"] < threshold:
            continue
        n += 1
        per_day[m["trade_date"]] += 1
        k = (m["nt_time"], m["_pt"], m["volumen"])
        occ[k] += 1
        r = dict(m, n=n, n_dia=per_day[m["trade_date"]], ocurrencia=occ[k], umbral=threshold)
        out.append(r)
    return out


def write_marks(path, rows, extra=("seq_captura",)):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(list(COLS) + list(extra))
        for r in rows:
            w.writerow([r[c] for c in COLS] + [r.get(c, "") for c in extra])


def load_marks(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- una pasada por una captura
def capture_name(path):
    b = os.path.basename(path)
    return b[:-len("_trades.csv")] if b.endswith("_trades.csv") else os.path.splitext(b)[0]


def analyze(path, work, thresholds=THRESHOLDS, quiet=False):
    tmin = min(thresholds)
    name = capture_name(path)
    rows, vol, ge, sizes = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    att, conf = collections.Counter(), collections.Counter()
    first_last, rth_first_last = {}, {}
    mk = Marker(tmin)
    bad = 0
    idx = -1
    utc_first = utc_last = ""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        header = fh.readline().rstrip("\r\n").split(",")
        ix = {n: i for i, n in enumerate(header)}
        need = ("seq", "source", "nt_time", "utc", "ny_time", "price", "volume", "trade_date", "segment")
        if any(n not in ix for n in need):
            return None
        i_seq, i_src, i_nt, i_utc, i_ny, i_px, i_vol, i_td, i_seg = (ix[n] for n in need)
        i_ab, i_aa = ix.get("attached_bid"), ix.get("attached_ask")
        i_qo, i_b, i_a, i_age = ix.get("quote_origin"), ix.get("bid"), ix.get("ask"), ix.get("quote_age_ms")
        ncol = len(header)
        for line in fh:
            c = line.rstrip("\r\n").split(",")
            if len(c) < ncol:
                bad += 1
                continue
            idx += 1
            src, ny, td, seg = c[i_src], c[i_ny], c[i_td], c[i_seg]
            v = int(c[i_vol])
            if idx == 0:
                utc_first = c[i_utc]
            utc_last = c[i_utc]
            hh = ny[11:19]
            bk = "ETH" if seg != "RTH" else ("APERTURA" if hh < "10:30:00" else "RESTO_RTH")
            k = (td, src, bk)
            rows[k] += 1
            vol[k] += v
            fl = first_last.get((td, src))
            if fl is None:
                first_last[(td, src)] = [ny, ny]
            else:
                fl[1] = ny
            if seg == "RTH":
                fr = rth_first_last.get((td, src))
                if fr is None:
                    rth_first_last[(td, src)] = [ny, ny]
                else:
                    fr[1] = ny
            for t in thresholds:
                if v >= t:
                    ge[(td, src, bk, t)] += 1
            kind = "HIST" if src.startswith("HIST") else "RT"
            sizes[(kind, bk, v if v < 200 else 200)] += 1
            stream = None
            if kind == "RT" and i_qo is not None and c[i_qo] == "STREAM" and c[i_b] and c[i_a] and c[i_age]:
                age = float(c[i_age])
                if 0 <= age <= MAX_STREAM_AGE_MS:
                    stream = (float(c[i_b]), float(c[i_a]))
            p = num(c[i_px])
            ab = num(c[i_ab]) if i_ab is not None else None
            aa = num(c[i_aa]) if i_aa is not None else None
            # Cotización asociada con TODOS los eventos (no solo los grandes), para medir si es confiable.
            sa, na = mk.add(idx, c[i_seq], src, c[i_nt], c[i_utc], p, v, ab, aa, stream) or ("INDETERMINADO", "BIDASK_INVALIDO")
            code = sa[0] if na == "OK" else NOTE_CODE[na]
            pat = 1 if (ab is not None and aa is not None and ab == p and abs(aa - ab - TICK) < 1e-9) else 0
            sb = size_bucket(v)
            att[(src, sb, code, pat)] += 1
            if stream is not None:
                ss, ns = side_of(p, stream[0], stream[1])
                code_s = ss[0] if ns == "OK" else NOTE_CODE[ns]
                conf[(src, sb, code_s, code)] += 1
    os.makedirs(work, exist_ok=True)
    marks_by_t = {}
    for t in thresholds:
        rws = numerate(mk.base, t)
        marks_by_t[t] = rws
        write_marks(os.path.join(work, f"{name}_marcas_py_u{t}.csv"), rws)
    # Control cruzado: las marcas (hora NY y tramo calculados acá) contra las columnas de sesión que escribió la sonda.
    col_mismatch = 0
    for t in thresholds:
        mine = collections.Counter((r["trade_date"], r["fuente"], r["tramo"]) for r in marks_by_t[t])
        theirs = {(a, b, c): n for (a, b, c, tt), n in ge.items() if tt == t}
        col_mismatch += sum(1 for k in set(mine) | set(theirs) if mine.get(k, 0) != theirs.get(k, 0))
    res = dict(regla=RULE, captura=name, archivo=os.path.abspath(path), filas=idx + 1, filas_malas=bad, umbrales=list(thresholds),
               utc_primera=utc_first, utc_ultima=utc_last, eventos_invalidos=mk.invalid, firma_sustitucion=[mk.pattern, mk.observed], vivo_cotejados=mk.rt_checked, vivo_iguales=mk.rt_agree,
               vivo_lado_por_flujo=mk.rt_fallback, columnas_vs_regla_propia=col_mismatch,
               marcas={str(t): len(marks_by_t[t]) for t in thresholds},
               rows={"|".join(k): v for k, v in sorted(rows.items())}, vol={"|".join(k): v for k, v in sorted(vol.items())},
               ge={"|".join(map(str, k)): v for k, v in sorted(ge.items())},
               first_last={"|".join(k): v for k, v in sorted(first_last.items())},
               rth_first_last={"|".join(k): v for k, v in sorted(rth_first_last.items())},
               sizes={"|".join(map(str, k)): v for k, v in sorted(sizes.items())},
               att={"|".join(map(str, k)): v for k, v in sorted(att.items())},
               conf={"|".join(map(str, k)): v for k, v in sorted(conf.items())})
    with open(os.path.join(work, f"{name}_resumen.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    if not quiet:
        print(f"{name}: {idx + 1:,} filas | marcas " + ", ".join(f">={t}: {len(marks_by_t[t]):,}" for t in thresholds)
              + f" | columnas de sesión vs regla propia: {col_mismatch} diferencias")
    return res


def load_summaries(work):
    out = []
    for n in sorted(os.listdir(work)):
        if n.endswith("_resumen.json"):
            with open(os.path.join(work, n), encoding="utf-8") as f:
                out.append(json.load(f))
    return out


# ---------------------------------------------------------------- informe: umbrales y bid/ask
def complete_rth_dates(hist_path):
    """Fechas con RTH COMPLETO (día regular) según historia_niveles.csv; None si no hay historia."""
    if not hist_path or not os.path.exists(hist_path):
        return None
    with open(hist_path, newline="", encoding="utf-8") as f:
        return {r["trade_date"] for r in csv.DictReader(f) if r["perfil"] == "RTH" and r["estado"] == "COMPLETO"}


def threshold_table(summaries, complete):
    """Filas (captura, fecha, tramo, eventos, {umbral: marcas}) de las fechas con RTH histórica entera en una captura tick por tick."""
    out = []
    for s in summaries:
        for key, fl in s["rth_first_last"].items():
            td, src = key.split("|")
            if not src.startswith("HIST"):
                continue
            whole = fl[0][11:19] <= "09:30:05" and fl[1][11:19] >= "15:59:55"
            regular = complete is None or td in complete
            for bk in ("APERTURA", "RESTO_RTH", "ETH"):
                ev = s["rows"].get(f"{td}|{src}|{bk}", 0)
                counts = {t: s["ge"].get(f"{td}|{src}|{bk}|{t}", 0) for t in s["umbrales"]}
                out.append(dict(captura=s["captura"], fecha=td, fuente=src, tramo=bk, eventos=ev, marcas=counts, rth_entera=whole, regular=regular))
    return out


def report(work, ev_dir, hist_path):
    summaries = load_summaries(work)
    if not summaries:
        print("No hay resúmenes en " + work + " (ejecutar --analizar).")
        return 1
    complete = complete_rth_dates(hist_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    say(f"BIG TRADES {RULE} — ¿cuántas marcas produce cada umbral?   bigtrades.py {now} (hora local de la PC)")
    say("Big Trade = UN evento Last individual con volumen >= umbral (no se suman ejecuciones). Tramos en hora de Nueva York (ET):")
    say("apertura = 09:30-10:30 · resto RTH = 10:30-16:00 · ETH = 18:00-09:30 y 16:00-17:00.")
    say()
    say("1) Qué archivos conservan cada evento Last (hora, precio y contratos de cada ejecución)")
    for s in summaries:
        by = collections.defaultdict(lambda: [0, None, None])
        for key, n in s["rows"].items():
            td, src, bk = key.split("|")
            by[src][0] += n
        for key, fl in s["first_last"].items():
            td, src = key.split("|")
            b = by[src]
            b[1] = fl[0] if b[1] is None or fl[0] < b[1] else b[1]
            b[2] = fl[1] if b[2] is None or fl[1] > b[2] else b[2]
        say(f"   {s['captura']}_trades.csv — {s['filas']:,} eventos")
        for src, (n, a, b) in sorted(by.items()):
            say(f"      {src:16s} {n:>11,d} eventos · {a[:19].replace('T', ' ')} → {b[:19].replace('T', ' ')} ET")
    say("   Las capturas de MNQHistoria (*_minutos.csv y *_segundos.csv) son barras agregadas: guardan el volumen y la cantidad de")
    say("   operaciones de cada minuto o segundo, NO el tamaño de cada ejecución. No sirven para marcar Big Trades.")
    say()
    tab = threshold_table(summaries, complete)
    usable_dates = sorted({r["fecha"] for r in tab if r["rth_entera"] and r["regular"]})
    partial = sorted({r["fecha"] for r in tab if r["tramo"] != "ETH" and r["eventos"] > 0 and not (r["rth_entera"] and r["regular"])})
    say("2) Marcas por umbral — sesiones regulares con la RTH entera en una captura tick por tick: " + (", ".join(usable_dates) or "ninguna"))
    if partial:
        say("   Fuera de la tabla (RTH incompleta en la captura, feriado o cierre especial): " + ", ".join(partial))
    ths = summaries[0]["umbrales"]
    csv_rows = []
    agg = {bk: {t: [] for t in ths} for bk in HOURS}
    ev_rth = 0
    for d in usable_dates:
        say(f"   {d}")
        for bk in ("APERTURA", "RESTO_RTH", "ETH"):
            r = next((x for x in tab if x["fecha"] == d and x["tramo"] == bk and x["rth_entera"]), None)
            if r is None:
                continue
            if bk != "ETH":
                ev_rth += r["eventos"]
            cells = []
            for t in ths:
                n = r["marcas"][t]
                agg[bk][t].append(n)
                cells.append(f">={t}: {n:>5,d} ({n / HOURS[bk]:>7.1f}/h)")
                csv_rows.append([d, bk, r["eventos"], t, n, f"{n / HOURS[bk]:.2f}", r["captura"]])
            say(f"      {bk:10s} {r['eventos']:>9,d} eventos | " + " | ".join(cells))
    if usable_dates:
        say(f"   Eventos Last de la RTH en esas {len(usable_dates)} sesiones: {ev_rth:,}")
        say()
        say(f"   PROMEDIO de {len(usable_dates)} sesiones — marcas por hora (y por vela de 1 minuto)")
        say(f"      {'umbral':>8s} | {'apertura 09:30-10:30':>24s} | {'resto RTH 10:30-16:00':>24s} | {'ETH (referencia)':>18s}")
        for t in ths:
            cells = []
            for bk in ("APERTURA", "RESTO_RTH", "ETH"):
                per_h = sum(agg[bk][t]) / len(agg[bk][t]) / HOURS[bk] if agg[bk][t] else 0.0
                cells.append(per_h)
                csv_rows.append(["PROMEDIO", bk, "", t, f"{sum(agg[bk][t]) / max(1, len(agg[bk][t])):.2f}", f"{per_h:.2f}", ""])
            say(f"      {'>= ' + str(t):>8s} | {cells[0]:>10.1f}/h ({cells[0] / 60:>5.2f}/vela) | {cells[1]:>10.1f}/h ({cells[1] / 60:>5.2f}/vela) | {cells[2]:>12.1f}/h")
    say()
    sz = collections.Counter()
    for s in summaries:
        for key, n in s["sizes"].items():
            kind, bk, v = key.split("|")
            if kind == "HIST" and bk != "ETH":
                sz[int(v)] += n
    tot = sum(sz.values())
    if tot:
        say(f"3) Tamaño de cada evento Last en toda la RTH histórica de las capturas, incluidas las sesiones parciales o especiales ({tot:,} eventos)")
        for lo, hi, label in ((1, 1, "1 contrato"), (2, 4, "2 a 4"), (5, 9, "5 a 9"), (10, 19, "10 a 19"), (20, 49, "20 a 49"), (50, 10**9, "50 o más")):
            n = sum(c for v, c in sz.items() if lo <= v <= hi)
            say(f"      {label:>12s}: {n:>10,d}  ({n / tot * 100:8.4f} %)")
    with open(os.path.join(ev_dir, "bigtrades_umbrales.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["fecha", "tramo", "eventos", "umbral", "marcas", "marcas_por_hora", "captura"])
        w.writerows(csv_rows)
    with open(os.path.join(ev_dir, "bigtrades_umbrales.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # ---- bid/ask asociado
    lines2 = []
    say2 = lambda s="": (print(s), lines2.append(s))
    say2()
    say2(f"BIG TRADES {RULE} — ¿es confiable el bid/ask asociado a cada evento?   bigtrades.py {now}")
    say2("Regla de lado: precio >= ask -> ASK · precio <= bid -> BID · si no, INDETERMINADO.")
    say2("Códigos: A = en el ask o arriba · B = en el bid o abajo · I = dentro del spread · C = bid >= ask · V = fuera de grilla · X = falta.")
    say2()
    say2("a) Cotización asociada (attached_bid/attached_ask) por fuente y tamaño del evento")
    names = "ABICVX"
    for s in summaries:
        agg2, pat = collections.defaultdict(collections.Counter), collections.Counter()
        for key, n in s["att"].items():
            src, sb, code, p = key.split("|")
            agg2[(src, sb)][code] += n
            if p == "1":
                pat[(src, sb)] += n
        if not agg2:
            continue
        say2(f"   {s['captura']}")
        for (src, sb) in sorted(agg2, key=lambda k: (k[0], ["<5", "5-9", "10-19", "20-49", ">=50"].index(k[1]))):
            c = agg2[(src, sb)]
            t = sum(c.values())
            say2(f"      {src:16s} {sb:>6s} n={t:>10,d} | " + " ".join(f"{x}={c[x]:,d}" for x in names if c[x]) + f" | clasifica {((c['A'] + c['B']) / t * 100):.3f} %"
                 + f" | firma bid=last,ask=bid+1tick {pat[(src, sb)] / t * 100:.2f} %")
    say2()
    say2("b) En vivo: lado según el flujo de nivel 1 observado antes del evento (filas) contra lado según la cotización asociada")
    any_rt = False
    for s in summaries:
        cf = collections.defaultdict(collections.Counter)
        for key, n in s["conf"].items():
            src, sb, cs, ca = key.split("|")
            cf[(src, "todos")][(cs, ca)] += n
            if sb in ("20-49", ">=50"):
                cf[(src, ">=20")][(cs, ca)] += n
            if sb in ("10-19", "20-49", ">=50"):
                cf[(src, ">=10")][(cs, ca)] += n
        for (src, grp) in sorted(cf):
            c = cf[(src, grp)]
            t = sum(c.values())
            same = sum(n for (a, b), n in c.items() if a == b)
            any_rt = True
            diff = ", ".join(f"flujo {a} / asociada {b}: {n:,d}" for (a, b), n in sorted(c.items()) if a != b) or "ninguna"
            say2(f"   {s['captura']} {src} [{grp}] n={t:,d} · mismo lado {same:,d} ({same / t * 100:.3f} %) · diferencias: {diff}")
    if not any_rt:
        say2("   (ninguna captura con flujo de nivel 1)")
    say2()
    say2("Lectura: ver README (sección MNQBigTrades). La cotización asociada es la única disponible en el histórico; el flujo de nivel 1")
    say2("solo existe en vivo y en Market Replay, y el indicador lo usa como control continuo (panel Completo y _estado.txt).")
    with open(os.path.join(ev_dir, "bigtrades_bidask.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines2).lstrip("\n") + "\n")
    return 0


# ---------------------------------------------------------------- contraste de dos archivos de marcas
def utc_units(s):
    return amt_levels.parse_utc(s)


def read_status(path):
    out = {}
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            k, sep, v = line.rstrip("\r\n").partition("=")
            if sep:
                out[k] = v
    return out


def contrast(a_path, b_path, strict=False, status=None, fecha=None, tol_ms=None, report_path=None, detail_path=None, label_a="marcas", label_b="referencia",
             summary=None, rth_only=False):
    """Compara dos archivos de marcas. Primero por el texto exacto de la hora UTC + precio + volumen + ocurrencia; lo que sobra, si se
    pidió tolerancia, por precio y volumen con sellos de hora a no más de tol_ms (vivo contra histórico difieren en milisegundos)."""
    a, b = load_marks(a_path), load_marks(b_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"CONTRASTE DE MARCAS ({RULE})   bigtrades.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   {label_a}: {a_path} ({len(a):,} marcas)")
    say(f"   {label_b}: {b_path} ({len(b):,} marcas)")
    ta = {r["umbral"] for r in a} | {r["umbral"] for r in b}
    if len(ta) > 1:
        say(f"Resultado: DIFERENCIAS (umbrales distintos: {sorted(ta)})")
        return 1
    lo = hi = None
    if status:
        st = read_status(status)
        if st.get("primer_tick_utc") and st.get("ultimo_tick_utc"):
            lo, hi = utc_units(st["primer_tick_utc"]), utc_units(st["ultimo_tick_utc"])
            say(f"   ticks que miró el indicador: {st['primer_tick_utc']} → {st['ultimo_tick_utc']} ({st.get('eventos', '?')} eventos; "
                f"histórico→vivo: hueco de {st.get('hueco_historico_vivo_s') or '?'} s)")
    if summary:
        with open(summary, encoding="utf-8") as f:
            sm = json.load(f)
        if sm.get("utc_primera") and sm.get("utc_ultima"):
            l2, h2 = utc_units(sm["utc_primera"]), utc_units(sm["utc_ultima"])
            lo, hi = (l2 if lo is None else max(lo, l2)), (h2 if hi is None else min(hi, h2))
            say(f"   eventos de la captura: {sm['utc_primera']} → {sm['utc_ultima']} ({sm['filas']:,} filas)")
    if fecha:
        a = [r for r in a if r["trade_date"] == fecha]
        b = [r for r in b if r["trade_date"] == fecha]
        say(f"   solo la fecha operativa {fecha}: {len(a):,} y {len(b):,} marcas")
        if lo is not None:
            rth0 = amt_levels.utc_from_ny(datetime.combine(date.fromisoformat(fecha), dtime(9, 30)))
            rth1 = amt_levels.utc_from_ny(datetime.combine(date.fromisoformat(fecha), dtime(16, 0)))
            if lo > rth0 or hi < rth1:
                need = (date.today() - date.fromisoformat(fecha)).days + 1
                say(f"   La RTH del {fecha} NO está entera en el tramo común (empieza el {amt_levels.to_dt(lo):%d/%m %H:%M:%S} UTC): para contrastarla hay que cargar")
                say(f"   la gráfica con «Días a cargar» = {need} o más, o con un rango de fechas que la incluya, y volver a ejecutar.")
                say("Resultado: SESIÓN NO CARGADA EN LA GRÁFICA")
                if report_path:
                    with open(report_path, "w", encoding="utf-8") as f:
                        f.write("\n".join(lines) + "\n")
                return 1
    if rth_only:
        a = [r for r in a if r["tramo"] != "ETH"]
        b = [r for r in b if r["tramo"] != "ETH"]
        say(f"   solo la RTH (09:30-16:00 ET): {len(a):,} y {len(b):,} marcas")
    if lo is not None:
        if hi < lo:
            say("   Los dos tramos no se superponen: no hay nada que comparar.")
            say("Resultado: SIN MARCAS QUE COMPARAR")
            return 1
        b = [r for r in b if lo <= utc_units(r["utc"]) <= hi]
        a = [r for r in a if lo <= utc_units(r["utc"]) <= hi]
        say(f"   tramo común {amt_levels.to_dt(lo):%Y-%m-%d %H:%M:%S} → {amt_levels.to_dt(hi):%Y-%m-%d %H:%M:%S} UTC: {len(a):,} y {len(b):,} marcas")
    key = lambda r: (r["utc"], r["precio"], r["volumen"], r["ocurrencia"])
    mb = {}
    for r in b:
        mb.setdefault(key(r), []).append(r)
    pairs, rest_a = [], []
    for r in a:
        lst = mb.get(key(r))
        if lst:
            pairs.append((r, lst.pop(0)))
        else:
            rest_a.append(r)
    rest_b = [r for lst in mb.values() for r in lst]
    near, only_a = [], rest_a
    if tol_ms is not None and rest_a and rest_b:
        pool = collections.defaultdict(list)
        for r in rest_b:
            pool[(r["precio"], r["volumen"])].append(r)
        used, only_a = set(), []
        for r in rest_a:
            u = utc_units(r["utc"])
            best = None
            for x in pool.get((r["precio"], r["volumen"]), ()):
                if id(x) in used:
                    continue
                d = abs(utc_units(x["utc"]) - u)
                if d <= tol_ms * 10000 and (best is None or d < best[0]):
                    best = (d, x)
            if best:
                used.add(id(best[1]))
                near.append((r, best[1]))
            else:
                only_a.append(r)
        rest_b = [r for r in rest_b if id(r) not in used]
    only_b = rest_b
    fields = ["trade_date", "ny_time", "tramo", "nota", "bid", "ask"] + (["lado", "n", "n_dia", "nt_time", "cotizacion", "fuente", "flujo_bid", "flujo_ask"] if strict else [])
    diffs = collections.Counter()
    examples = []
    for x, y in pairs:
        for f in fields:
            if x.get(f, "") != y.get(f, ""):
                diffs[f] += 1
                if len(examples) < 8:
                    examples.append(f"      {f}: {x.get(f, '')!r} vs {y.get(f, '')!r} en utc {x['utc']} precio {x['precio']} volumen {x['volumen']}")
    side_diff = [(x, y) for x, y in pairs + near if x["lado"] != y["lado"]]
    near_side = sum(1 for x, y in near if x["lado"] != y["lado"])
    say(f"   Cantidad total: {len(a):,} y {len(b):,} | misma hora (texto UTC exacto), precio y volumen: {len(pairs):,}"
        + (f" | mismo precio y volumen con sellos a ±{tol_ms} ms: {len(near):,}" if tol_ms is not None else "")
        + f" | solo en {label_a}: {len(only_a):,} | solo en {label_b}: {len(only_b):,}")
    say(f"   Contratos en las marcas: {sum(int(r['volumen']) for r in a):,} y {sum(int(r['volumen']) for r in b):,}")
    dup = collections.Counter((r["utc"], r["precio"], r["volumen"]) for r in b)
    matched_b = {id(y) for _, y in pairs} | {id(y) for _, y in near}
    dup_rows = [r for r in b if dup[(r["utc"], r["precio"], r["volumen"])] > 1]
    say(f"   Ejecuciones idénticas (misma hora, precio y volumen) en {label_b}: {sum(1 for n in dup.values() if n > 1):,} grupos, {len(dup_rows):,} marcas; "
        f"presentes en {label_a}: {sum(1 for r in dup_rows if id(r) in matched_b):,} de {len(dup_rows):,}")
    ids = collections.Counter((r["trade_date"], r["n_dia"]) for r in a)
    seqs = [y.get("seq_captura", "") for _, y in pairs + near]
    one_to_one = all(n == 1 for n in ids.values()) and (not any(seqs) or len(set(seqs)) == len(seqs))
    say(f"   Identificación: cada marca de {label_a} tiene su propio #n del día ({len(ids):,} números para {len(a):,} marcas) y corresponde a una única fila de "
        f"{label_b}" + (f" ({len(set(seqs)):,} seq distintos)" if any(seqs) else "") + ": " + ("sí" if one_to_one else "NO"))
    dup_a = collections.defaultdict(list)
    for r in a:
        dup_a[(r["utc"], r["precio"], r["volumen"])].append(r["n_dia"])
    shown = 0
    for k, nums in dup_a.items():
        if len(nums) > 1 and shown < 6:
            shown += 1
            say(f"      idénticas en {label_a}: {len(nums)} marcas #{', #'.join(nums)} · {ny_text(k[0])[0][:23].replace('T', ' ')} ET · precio {k[1]} · {k[2]} contratos")
    side = collections.Counter((x["lado"], y["lado"]) for x, y in pairs + near)
    say("   LADO, aparte (" + label_a + " / " + label_b + "): " + (", ".join(f"{k[0]}/{k[1]} {n:,}" for k, n in sorted(side.items())) or "—")
        + f" → diferencias de lado: {len(side_diff)} de {len(pairs) + len(near):,}")
    for x, y in side_diff[:10]:
        say(f"      lado distinto: utc {x['utc']} precio {x['precio']} volumen {x['volumen']} · {label_a} {x['lado']} (bid {x['bid']} / ask {x['ask']}) · "
            f"{label_b} {y['lado']} (bid {y['bid']} / ask {y['ask']})")
    if diffs:
        say("   Campos distintos en marcas con la misma hora: " + ", ".join(f"{f} {n:,}" for f, n in sorted(diffs.items())))
        for e in examples:
            say(e)
    elif pairs:
        say("   Campos comparados en las de la misma hora (" + ", ".join(fields) + "): todos iguales")
    if near:
        d_ms = sorted(abs(utc_units(x["utc"]) - utc_units(y["utc"])) / 10000 for x, y in near)
        say(f"   Sellos de hora distintos en {len(near):,} marcas: mediana {d_ms[len(d_ms) // 2]:.1f} ms, máximo {d_ms[-1]:.1f} ms; lado distinto en {near_side:,}")
    for title, lst in ((f"solo en {label_a}", only_a), (f"solo en {label_b}", only_b)):
        for r in lst[:8]:
            say(f"      {title}: utc {r['utc']} precio {r['precio']} volumen {r['volumen']} ocurrencia {r['ocurrencia']} ({r['tramo']}, {r['fuente']})")
    by = collections.Counter((r["trade_date"], r["tramo"]) for r in b)
    bya = collections.Counter((r["trade_date"], r["tramo"]) for r in a)
    say("   Por fecha operativa y tramo (" + label_a + " / " + label_b + "):")
    for k in sorted(set(by) | set(bya)):
        say(f"      {k[0]} {k[1]:10s} {bya.get(k, 0):>6,d} / {by.get(k, 0):>6,d}")
    same_events = not only_a and not only_b and len(pairs) + len(near) > 0
    ok = same_events and not diffs and not side_diff
    say("Resultado: " + ("SIN MARCAS QUE COMPARAR" if not a and not b else
                         ("COINCIDEN" if same_events else "DIFERENCIAS") + " en hora, precio y cantidad · lado: "
                         + ("sin diferencias" if not side_diff else f"{len(side_diff)} diferencias")
                         + ("" if not diffs else " · otros campos distintos: " + ", ".join(sorted(diffs)))))
    if detail_path:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["trade_date", "n_dia", "ny_time", "utc", "precio", "volumen", "ocurrencia", "lado", "nota", "fuente", "seq_captura", "utc_referencia", "lado_referencia", "estado"])
            for kind, lst in (("COINCIDE", pairs), ("COINCIDE_CON_OTRO_SELLO", near)):
                for x, y in lst:
                    w.writerow([x["trade_date"], x["n_dia"], x["ny_time"], x["utc"], x["precio"], x["volumen"], x["ocurrencia"], x["lado"], x["nota"], x["fuente"],
                                y.get("seq_captura") or x.get("seq_captura", ""), y["utc"], y["lado"], kind])
            for r in only_a:
                w.writerow([r["trade_date"], r["n_dia"], r["ny_time"], r["utc"], r["precio"], r["volumen"], r["ocurrencia"], r["lado"], r["nota"], r["fuente"], "", "", "",
                            "SOLO_EN_" + label_a.upper()])
            for r in only_b:
                w.writerow([r["trade_date"], r["n_dia"], r["ny_time"], r["utc"], r["precio"], r["volumen"], r["ocurrencia"], r["lado"], r["nota"], r["fuente"],
                            r.get("seq_captura", ""), r["utc"], r["lado"], "SOLO_EN_" + label_b.upper()])
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- barras de 1 segundo (otro camino de datos)
def load_seconds(path, dates):
    """{fecha: {segundo desde 09:30: [o, h, l, c, volumen, operaciones]}} sumando filas del mismo segundo (en orden de archivo)."""
    out = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {n: i for i, n in enumerate(h)}
        i_td, i_ny, i_o, i_h, i_l, i_c, i_v, i_n = (ix[n] for n in ("trade_date", "ny", "apertura", "maximo", "minimo", "cierre", "volumen", "operaciones"))
        for row in r:
            d = out.get(row[i_td])
            if d is None:
                continue
            ny = row[i_ny]
            s = int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - (9 * 3600 + 30 * 60)
            o, hi, lo, c = (round(float(row[i]) / TICK) for i in (i_o, i_h, i_l, i_c))
            b = d.get(s)
            if b is None:
                d[s] = [o, hi, lo, c, int(row[i_v]), int(row[i_n])]
            else:
                b[1], b[2], b[3] = max(b[1], hi), min(b[2], lo), c
                b[4] += int(row[i_v])
                b[5] += int(row[i_n])
    return out


def history_rows(hist_path):
    with open(hist_path, newline="", encoding="utf-8") as f:
        return {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}


def seconds_check(marks_path, hist_path, ev_dir, report_path=None):
    marks = [m for m in load_marks(marks_path) if m["tramo"] != "ETH"]
    rth = history_rows(hist_path)
    files = collections.defaultdict(set)
    for m in marks:
        r = rth.get(m["trade_date"])
        if r and r.get("segundos"):
            files[r["segundos"]].add(m["trade_date"])
    secs = {}
    for name, ds in files.items():
        p = os.path.join(ev_dir, name)
        if os.path.exists(p):
            secs.update(load_seconds(p, ds))
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"MARCAS RTH CONTRA LAS BARRAS DE 1 SEGUNDO DE MNQHistoria ({RULE})   bigtrades.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   marcas: {marks_path}")
    say("   Las barras de 1 segundo salen de la serie de 1 tick (BarsRequest), el camino de datos que usa el indicador; las marcas, de la")
    say("   captura con Tick Replay. Un segundo con N operaciones y V contratos admite como mucho un evento de V - N + 1 contratos.")
    n = ok = no_sec = bad_px = bad_size = alone = alone_ok = 0
    by = collections.Counter()
    bad = []
    for m in marks:
        d = secs.get(m["trade_date"])
        if d is None:
            continue
        n += 1
        ny = m["ny_time"]
        s = int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - (9 * 3600 + 30 * 60)
        b = d.get(s)
        if b is None:
            no_sec += 1
            bad.append(f"      sin barra de ese segundo: {ny} precio {m['precio']} volumen {m['volumen']}")
            continue
        pt, v = round(float(m["precio"]) / TICK), int(m["volumen"])
        good = True
        if not (b[2] <= pt <= b[1]):
            bad_px += 1
            good = False
        if b[4] - b[5] + 1 < v:
            bad_size += 1
            good = False
        if b[5] == 1:
            alone += 1
            if b[4] == v and b[0] == pt == b[3]:
                alone_ok += 1
        if good:
            ok += 1
            by[m["trade_date"]] += 1
        elif len(bad) < 10:
            bad.append(f"      no admite la marca: {ny} precio {m['precio']} volumen {m['volumen']} | segundo: máx {b[1] * TICK} mín {b[2] * TICK} volumen {b[4]} operaciones {b[5]}")
    say(f"   marcas RTH con barras de 1 segundo disponibles: {n:,} | admitidas por su segundo: {ok:,} | sin barra: {no_sec:,} | precio fuera del rango: {bad_px:,} | "
        f"tamaño imposible: {bad_size:,}")
    say(f"   marcas que son la ÚNICA operación de su segundo: {alone:,} | con volumen y precio idénticos a la barra: {alone_ok:,}")
    for d in sorted(by):
        say(f"      {d}: {by[d]:,} admitidas")
    for x in bad:
        say(x)
    res = n > 0 and ok == n and alone_ok == alone
    say("Resultado: " + ("COINCIDEN" if res else "SIN DATOS" if n == 0 else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if res else 1


# ---------------------------------------------------------------- captura sintética para el cruce C# / Python
def synth_rows(seed=20261130, n=24000):
    """Filas con el formato de _trades.csv. Casos de borde mezclados al azar; SINTÉTICO, solo para controlar el cálculo."""
    rng = random.Random(seed)
    rows = []
    t = amt_levels.parse_utc("2026-07-21T13:29:58.0000000Z")     # horario de verano en NY (UTC-4): cruza la apertura 09:30
    px = 26000.0
    seq = 0

    def emit(src, t, p, v, ab, aa, stream=None, age=None):
        nonlocal seq
        seq += 1
        dt = amt_levels.to_dt(t)
        frac = f"{t % amt_levels.UNIT:07d}"
        utc = dt.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac + "Z"
        nt = (dt - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S") + "." + frac          # NinjaTrader en hora de Argentina (UTC-3)
        ny = amt_levels.ny_from_utc(t)
        td, seg, ib, _ = amt_levels.describe(t)
        c = [""] * 26
        c[0], c[1], c[2], c[3], c[4] = str(seq), src, nt, utc, ny.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
        c[7], c[8] = txt(p), str(v)
        c[9] = "STREAM" if stream else ("ATTACHED" if ab is not None else "NONE")
        if stream:
            c[10], c[11], c[14] = txt(stream[0]), txt(stream[1]), txt(age)
        c[15], c[16] = txt(ab), txt(aa)
        c[17], c[18], c[19], c[20] = "NA", "UNCLASSIFIED", "SINTETICO", "NONE"
        c[21], c[22], c[23], c[24] = td.isoformat(), seg, "1" if ib else "0", "REGULAR"
        rows.append(",".join(c))

    i = 0
    while i < n:
        live = i >= n * 0.7
        src = "RT_LIVE" if live else "HIST_TICKREPLAY"
        if i == int(n * 0.45):
            t = amt_levels.parse_utc("2026-11-24T14:29:57.5000000Z")   # horario de invierno (UTC-5): otra apertura
        if rng.random() < 0.55:
            t += rng.choice((0, 0, 10000, 30000, 250000, 1000000, 4000000, 20000000))
        px += rng.choice((-0.5, -0.25, 0, 0, 0, 0.25, 0.5))
        kind = rng.random()
        v = 1 if rng.random() < 0.9 else rng.choice((2, 3, 4, 5, 9, 10, 19, 20, 21, 49, 50, 51, 120))
        spread = rng.choice((0.25, 0.25, 0.5, 0.75))
        at_ask = rng.random() < 0.5
        ab, aa = (px - spread, px) if at_ask else (px, px + spread)
        if kind < 0.02:                                   # sin cotización asociada
            ab = aa = None
        elif kind < 0.03:                                 # falta un lado
            aa = None
        elif kind < 0.05:                                 # bloqueada o cruzada
            ab, aa = (px, px) if rng.random() < 0.5 else (px + 0.25, px)
        elif kind < 0.08:                                 # dentro del spread
            ab, aa = px - 0.25, px + 0.25
        elif kind < 0.11:                                 # fuera de la cotización (barrido)
            ab, aa = (px - 1.0, px - 0.5) if at_ask else (px + 0.5, px + 1.0)
        elif kind < 0.115:                                # cotización fuera de la grilla
            ab = px - 0.1
        stream = age = None
        if live:
            r = rng.random()
            if r < 0.80:
                stream = (ab, aa) if ab is not None and aa is not None else (px - 0.25, px)
            elif r < 0.88:
                stream = (px - 0.25, px + 0.25)                     # el flujo dice "adentro"
            elif r < 0.92:
                stream = (px, px + 0.25) if at_ask else (px - 0.25, px)   # el flujo dice el lado contrario
            age = rng.choice((0.01, 3.5, 250.0, 59999.0, 60000.0, 60001.0, 900000.0)) if stream else None
        pv, pp = v, px
        bad = rng.random()
        if bad < 0.002:
            pv = 0                                         # volumen inválido
        elif bad < 0.004:
            pp = px + 0.1                                  # precio fuera de la grilla
        emit(src, t, pp, pv, ab, aa, stream, age)
        i += 1
        r = rng.random()
        if r < 0.03 and v >= 5:                            # ejecuciones idénticas legítimas (misma hora, precio y volumen)
            for _ in range(rng.choice((1, 1, 2))):
                emit(src, t, pp, pv, ab, aa, stream, age)
                i += 1
        elif r < 0.05:                                     # ráfaga de chicas en el mismo instante y precio que suma más que cualquier umbral
            for _ in range(rng.choice((20, 25, 60))):
                emit(src, t, px, rng.choice((1, 1, 1, 2, 4)), px - 0.25, px)
                i += 1
        elif r < 0.0515:                                   # tramo con la firma de sustitución en todos los eventos, con alguno grande
            for j in range(rng.choice((480, 520, 700))):
                t += rng.choice((0, 10000, 50000))
                emit(src, t, px, 25 if j % 97 == 96 else 1, px, px + 0.25, (px, px + 0.25) if live else None, 1.0 if live else None)
                i += 1
    return rows


def generate(out, n=24000):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "SYNTHETIC_big_trades.csv")
    rows = synth_rows(n=n)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(TRADE_HEADER + "\n" + "\n".join(rows) + "\n")
    res = analyze(path, out, quiet=True)
    kinds = collections.Counter()
    for t in THRESHOLDS:
        for r in load_marks(os.path.join(out, f"SYNTHETIC_big_marcas_py_u{t}.csv")):
            kinds[r["nota"]] += 1
    print(f"bigtrades.py: captura SINTÉTICA de {res['filas']:,} filas ({res['eventos_invalidos']} inválidas) | marcas esperadas "
          + ", ".join(f">={t}: {res['marcas'][str(t)]}" for t in THRESHOLDS) + " | notas " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items()))
          + f" | vivo: {res['vivo_iguales']}/{res['vivo_cotejados']} iguales al flujo, {res['vivo_lado_por_flujo']} por flujo")
    return 0


def compare_synth(out):
    code = 0
    for t in THRESHOLDS:
        got = os.path.join(out, f"obtenido_u{t}.csv")
        if not os.path.exists(got):
            print(f"falta {got}")
            return 1
        r = contrast_quiet(got, os.path.join(out, f"SYNTHETIC_big_marcas_py_u{t}.csv"))
        print(f"   umbral {t}: C# {r['a']} marcas, Python {r['b']} | coinciden {r['pairs']} | solo C# {r['only_a']} | solo Python {r['only_b']} | campos distintos {r['diffs']}")
        if not r["ok"]:
            code = 1
    print("Resultado: " + ("COINCIDEN (todas las marcas y todos los campos, en los 4 umbrales)" if code == 0 else "DIFERENCIAS"))
    return code


def contrast_quiet(a_path, b_path):
    """Comparación estricta fila por fila (mismo orden, todos los campos del registro)."""
    a, b = load_marks(a_path), load_marks(b_path)
    key = lambda r: (r["utc"], r["precio"], r["volumen"], r["ocurrencia"])
    mb = {key(r): r for r in b}
    pairs = [(r, mb[key(r)]) for r in a if key(r) in mb]
    ka = {key(r) for r in a}
    only_a = sum(1 for r in a if key(r) not in mb)
    only_b = sum(1 for r in b if key(r) not in ka)
    diffs = sum(1 for x, y in pairs for c in COLS if x[c] != y[c])
    order = [key(r) for r in a] == [key(r) for r in b]
    return dict(a=len(a), b=len(b), pairs=len(pairs), only_a=only_a, only_b=only_b, diffs=diffs,
                ok=only_a == 0 and only_b == 0 and diffs == 0 and order and len(a) == len(b) and len(a) > 0)


# ---------------------------------------------------------------- buscar el evento de una burbuja en las capturas
def search(text, captures, price=None, volume=None):
    text = text.strip()
    found = 0
    for path in captures:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            header = fh.readline().rstrip("\r\n").split(",")
            ix = {n: i for i, n in enumerate(header)}
            if "utc" not in ix:
                continue
            day = text[:10]
            for line in fh:
                if day not in line:
                    continue
                c = line.rstrip("\r\n").split(",")
                if len(c) < len(header) or not c[ix["utc"]].startswith(text):
                    continue
                if price is not None and abs(float(c[ix["price"]]) - price) > 1e-9:
                    continue
                if volume is not None and int(c[ix["volume"]]) != volume:
                    continue
                found += 1
                if found <= 40:
                    print(f"{os.path.basename(path)}: seq {c[ix['seq']]} | {c[ix['source']]} | utc {c[ix['utc']]} | ET {c[ix['ny_time']][11:23]} | precio {c[ix['price']]} | "
                          f"volumen {c[ix['volume']]} | bid/ask asociado {c[ix['attached_bid']]}/{c[ix['attached_ask']]}")
    print(f"{found} fila(s) con hora UTC que empieza con {text!r}" + (" (se muestran 40)" if found > 40 else ""))
    return 0 if found else 1


# ---------------------------------------------------------------- estudio: primer toque del VAL de ayer
def prev_weekday(d):
    x = date.fromisoformat(d) - timedelta(days=1)
    while x.weekday() >= 5:
        x -= timedelta(days=1)
    return x.isoformat()


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return max(0.0, c - h), min(1.0, c + h)


def study_day(secs, val, vah, threshold, tick_volume=None):
    """Un día que abrió debajo del VAL. secs = {segundo desde 09:30: [o, h, l, c, volumen, operaciones]} (precios en ticks).
    Devuelve dict con el toque (primer segundo de 09:30:00 a 10:29:59 con máximo >= VAL), el grupo y el resultado."""
    order = sorted(s for s in secs if 0 <= s < 3600)
    touch = next((s for s in order if secs[s][1] >= val), None)
    if touch is None:
        return dict(toque=None)
    b = secs[touch]
    bound = b[4] - b[5] + 1                      # ningún evento de ese segundo puede tener más contratos que esto
    if tick_volume is not None:
        group, how = ("GRANDE" if tick_volume >= threshold else "CHICO"), "TICKS"
    elif bound < threshold:
        group, how = "CHICO", "COTA_DEL_SEGUNDO"
    else:
        group, how = "INDETERMINADO", "SIN_TICKS"
    end = (touch // 300 + 1) * 300               # cierre de la vela de 5 minutos en curso: el siguiente cierre posterior al toque (<= 10:30)
    last = max((s for s in secs if touch // 300 * 300 <= s < end), default=None)
    close = secs[last][3] if last is not None else None
    inside = close is not None and val <= close <= vah
    return dict(toque=touch, volumen_segundo=b[4], operaciones_segundo=b[5], cota=bound, volumen_evento=tick_volume, grupo=group, como=how,
                cierre_5m_s=end, cierre=close, adentro=inside)


def hms(s):
    s += 9 * 3600 + 30 * 60
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


MONTH_CODES = {"MAR": "03", "JUN": "06", "SEP": "09", "DEC": "12"}


def db_instrument(contract):
    """'MNQ_DEC26' -> 'MNQ 12-26': la carpeta del contrato dentro de db\\tick de NinjaTrader. None si no se reconoce."""
    root, _, code = (contract or "").partition("_")
    if not root or len(code) != 5 or code[:3] not in MONTH_CODES or not code[3:].isdigit():
        return None
    return f"{root} {MONTH_CODES[code[:3]]}-{code[3:]}"


def nt_of_ny(d, hh, mm):
    """Hora de NinjaTrader (unidades de 100 ns de .NET) de una hora de Nueva York de la fecha d."""
    u = amt_levels.utc_from_ny(datetime.combine(date.fromisoformat(d), dtime(hh, mm)))
    return ncd_ticks.from_dt(amt_levels.to_dt(u) + timedelta(hours=ncd_ticks.NT_UTC_OFFSET_H))


def hms_ms(d, s, t):
    return f"{d} {hms(s)}.{t % ncd_ticks.SEC // 10000:03d}"


def touch_from_ticks(rows, t0, val, vah, secs, threshold, d):
    """Primer Last negociado exactamente en el VAL entre 09:30:00 y 10:29:59,999 ET.
    rows = ticks de la RTH en el orden del archivo: (hora, precio, volumen, bid, ask, archivo, posición); t0 = 09:30:00 ET en la
    misma unidad; secs = barras de 1 segundo de MNQHistoria de esa fecha (control). Devuelve un dict con 'estado'."""
    SEC = ncd_ticks.SEC
    # Control: las barras de 1 segundo armadas con estos ticks tienen que ser las de MNQHistoria.
    agg = {}
    for r in rows:
        k = (r[0] - t0) // SEC
        x = agg.get(k)
        if x is None:
            agg[k] = [r[1], r[1], r[1], r[1], r[2], 1]
        else:
            if r[1] > x[1]:
                x[1] = r[1]
            if r[1] < x[2]:
                x[2] = r[1]
            x[3] = r[1]
            x[4] += r[2]
            x[5] += 1
    known = {k: v for k, v in secs.items() if 0 <= k < 23400}
    keys = set(agg) | set(known)
    bad = sorted(k for k in keys if agg.get(k) != known.get(k))
    bad_open = [k for k in bad if k < 3600]
    res = dict(segundos_rth=len(keys), segundos_distintos=len(bad), segundos_distintos_apertura=len(bad_open), ticks_rth=len(rows))
    if bad_open:
        return dict(res, estado="SIN_TICK_VERIFICABLE",
                    motivo=f"{len(bad_open)} segundos de 09:30-10:30 no coinciden con las barras de MNQHistoria (el primero, {hms(bad_open[0])})")
    first_ge = first_eq = None
    for i, r in enumerate(rows):
        if (r[0] - t0) // SEC >= 3600:
            break
        if first_ge is None and r[1] >= val:
            first_ge = i
        if r[1] == val:
            first_eq = i
            break
    if first_ge is not None:
        g = rows[first_ge]
        res.update(cruce_ny=hms_ms(d, (g[0] - t0) // SEC, g[0]), cruce_precio=g[1] * TICK, cruce_volumen=g[2])
    if first_eq is None:
        return dict(res, estado="SIN_TOQUE_EXACTO", motivo="ningún Last se negoció exactamente en el VAL entre 09:30 y 10:30 ET"
                    + (" (el precio lo saltó)" if first_ge is not None else ""))
    e = rows[first_eq]
    s_ev = (e[0] - t0) // SEC
    # Eventos con la misma hora: posición del evento entre ellos, en el orden del archivo.
    lo = first_eq
    while lo > 0 and rows[lo - 1][0] == e[0]:
        lo -= 1
    hi = first_eq
    while hi + 1 < len(rows) and rows[hi + 1][0] == e[0]:
        hi += 1
    side, note = side_of(e[1] * TICK, e[3] * TICK, e[4] * TICK)
    # Si entre las operaciones de esa misma hora negociadas en el VAL hay de los dos tamaños, el grupo depende del orden.
    at_val = [r[2] for r in rows[lo:hi + 1] if r[1] == val]
    order_free = all(v >= threshold for v in at_val) or all(v < threshold for v in at_val)
    end = (s_ev // 300 + 1) * 300
    close = None
    for r in rows[first_eq:]:
        if (r[0] - t0) // SEC >= end:
            break
        close = r[1]
    res.update(estado="VERIFICADO", evento_ny=hms_ms(d, s_ev, e[0]), evento_s=s_ev, volumen_evento=e[2], bid=e[3] * TICK, ask=e[4] * TICK, lado=side,
               archivo=e[5], posicion_en_archivo=e[6], ordinal_rth=first_eq + 1, misma_hora=hi - lo + 1, posicion_misma_hora=first_eq - lo + 1,
               salto=int(first_ge is not None and first_ge != first_eq), grupo="GRANDE" if e[2] >= threshold else "CHICO",
               en_val_misma_hora=len(at_val), max_en_val_misma_hora=max(at_val), independiente_del_orden=int(order_free),
               cierre_5m_s=end, cierre=close, adentro=close is not None and val <= close <= vah)
    return res


def touch_from_disk(db_root, contract, d, val, vah, secs, threshold):
    inst = db_instrument(contract)
    folder = os.path.join(db_root, inst) if inst else None
    if not folder or not os.path.isdir(folder):
        return dict(estado="SIN_TICK_VERIFICABLE", motivo=f"no hay carpeta de ticks para {contract or '?'} en {db_root}")
    t0, t1 = nt_of_ny(d, 9, 30), nt_of_ny(d, 16, 0)
    used = collections.Counter()
    try:
        tick, rows, missing = ncd_ticks.ticks_between(folder, t0, t1, used)
    except ncd_ticks.NcdError as e:
        return dict(estado="SIN_TICK_VERIFICABLE", motivo="archivo de ticks no interpretable: " + str(e))
    if missing:
        return dict(estado="SIN_TICK_VERIFICABLE", motivo="faltan archivos de ticks: " + ", ".join(missing))
    if not rows or abs(tick - TICK) > 1e-12:
        return dict(estado="SIN_TICK_VERIFICABLE", motivo="sin ticks en la RTH o tamaño de tick inesperado")
    res = dict(touch_from_ticks(rows, t0, val, vah, secs, threshold, d), carpeta=inst)
    soft = sorted(k for k in used if k in ncd_ticks.BY_SECONDS_ONLY)
    if soft:
        res["nota_formato"] = (f"los archivos de la RTH usan {sum(used[k] for k in soft)} vez/veces el código de volumen en centenas, confirmado con las barras "
                               "de 1 segundo y no tick por tick")
    return res


STUDY_COLS = ["umbral", "fecha", "contrato", "apertura", "val_ayer", "vah_ayer", "toque_segundo_ny", "estado", "motivo", "evento_ny", "volumen_evento", "grupo",
              "lado", "bid", "ask", "carpeta", "archivo", "posicion_en_archivo", "ordinal_rth", "misma_hora", "posicion_misma_hora", "salto", "cruce_ny",
              "cruce_precio", "cruce_volumen", "cierre_5m_ny", "cierre", "adentro_del_valor", "adentro_referencia", "ticks_rth", "segundos_rth",
              "segundos_distintos", "cota_del_segundo", "en_val_misma_hora", "max_en_val_misma_hora", "independiente_del_orden", "nota_formato"]


def study(hist_path, ev_dir, work, threshold=DEFAULT_T, db_root=None, only=None):
    rth = history_rows(hist_path)
    days = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    files = collections.defaultdict(set)
    for d in days:
        files[rth[d]["segundos"]].add(d)
    secs = {}
    for name, ds in files.items():
        p = os.path.join(ev_dir, name)
        if os.path.exists(p):
            secs.update(load_seconds(p, ds))
    lines, rows = [], []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ESTUDIO BIG TRADES / AMT ({RULE}) — primer toque del VAL de ayer   bigtrades.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local de la PC)")
    say(f"Regla fijada antes de mirar los resultados (30/11/2026): umbral {threshold} contratos, el predeterminado del indicador, el mismo en los dos grupos.")
    say("Universo: sesiones con RTH completa cuya primera operación RTH quedó debajo del VAL de la RTH hábil anterior (COMPLETA, mismo contrato).")
    say("Toque de referencia: primer segundo entre 09:30:00 y 10:29:59 ET que negocia en el VAL o arriba (barras de 1 segundo; un caso por sesión).")
    say("Evento del toque: el primer Last negociado EXACTAMENTE en el VAL congelado de la rueda anterior, entre 09:30:00 y 10:29:59,999 ET, leído de")
    say("  los ticks del disco de NinjaTrader en el orden del archivo (el orden en que NinjaTrader los recibió; con varias operaciones en la")
    say("  misma hora vale ese orden). Solo cuenta si las barras de 1 segundo armadas con esos ticks son las de MNQHistoria en toda la hora.")
    say(f"Grupo: GRANDE si ese evento tuvo >= {threshold} contratos, CHICO si tuvo menos. Sin tick verificable: aparte, en ningún grupo.")
    say("Resultado: el cierre de la vela de 5 minutos en curso en el momento del evento (el siguiente cierre de 5 minutos, siempre <= 10:30)")
    say("  quedó dentro del área de valor previa (VAL <= cierre <= VAH).")
    say()
    n_days = 0
    for d in days:
        r, pd = rth[d], prev_weekday(d)
        p = rth.get(pd)
        if p is None or p["estado"] != "COMPLETO" or (p.get("contrato") or "") != (r.get("contrato") or ""):
            continue
        sd = secs.get(d)
        if not sd:
            continue
        first = min(k for k in sd if k >= 0)
        val, vah = round(float(p["val"]) / TICK), round(float(p["vah"]) / TICK)
        open_ = sd[first][0]
        n_days += 1
        if open_ >= val:
            continue
        ref = study_day(sd, val, vah, threshold)
        row = dict(umbral=threshold, fecha=d, contrato=r.get("contrato") or "", apertura=open_ * TICK, val_ayer=val * TICK, vah_ayer=vah * TICK)
        if ref["toque"] is None:
            row.update(estado="SIN_TOQUE")
        else:
            row.update(toque_segundo_ny=f"{d} {hms(ref['toque'])}", cota_del_segundo=ref["cota"], adentro_referencia=int(ref["adentro"]), _ref=ref)
            if only and d not in only:
                row.update(estado="NO_PROCESADA")
            elif db_root:
                t = touch_from_disk(db_root, row["contrato"], d, val, vah, sd, threshold)
                row.update({k: v for k, v in t.items() if k in STUDY_COLS or k in ("evento_s", "cierre_5m_s", "adentro")})
                if t["estado"] == "VERIFICADO":
                    row.update(cierre_5m_ny=f"{d} {hms(t['cierre_5m_s'])}", cierre=t["cierre"] * TICK, adentro_del_valor=int(t["adentro"]))
            else:
                row.update(estado="SIN_TICK_VERIFICABLE", motivo="no se indicó la carpeta de ticks de NinjaTrader (--db)")
        rows.append(row)
    below = len(rows)
    touched = [r for r in rows if r["estado"] != "SIN_TOQUE"]
    done = [r for r in touched if r["estado"] != "NO_PROCESADA"]
    ok = [r for r in done if r["estado"] == "VERIFICADO"]
    say(f"Sesiones con RTH completa, segundos y referencia del día anterior: {n_days} (de {len(days)} con RTH completa y segundos)")
    say(f"Abrieron debajo del VAL de ayer: {below}")
    say(f"Tocaron el VAL entre 09:30 y 10:30 (referencia): {len(touched)} de {below}"
        + f" · el siguiente cierre de 5 minutos quedó dentro del valor en {sum(r['adentro_referencia'] for r in touched)} de {len(touched)}")
    if only:
        say(f"PILOTO: solo {', '.join(sorted(only))} ({len(done)} de {len(touched)} sesiones con toque)")
    say(f"Cobertura recuperada: {len(ok)} de {len(done)} sesiones procesadas tienen el evento del toque con tick verificable"
        + (f" (fuente: {db_root})" if db_root else ""))
    say()
    for g, title in (("GRANDE", f"Evento del toque >= {threshold} contratos"), ("CHICO", f"Evento del toque < {threshold} contratos")):
        grp = [r for r in ok if r["grupo"] == g]
        k = sum(r["adentro_del_valor"] for r in grp)
        ci = wilson(k, len(grp))
        say(f"{title}: {len(grp)} casos" + (f" · el siguiente cierre de 5 minutos quedó dentro del área de valor previa en {k} de {len(grp)}"
                                           + (f" ({k / len(grp) * 100:.0f} %, IC 95 % {ci[0] * 100:.0f}–{ci[1] * 100:.0f} %)" if ci else "") if grp else ""))
        for r in grp:
            tie = (f"{r['posicion_misma_hora']}.º de {r['misma_hora']} operaciones con esa hora" if r["misma_hora"] > 1 else "única operación con esa hora")
            say(f"      {r['fecha']} {r['contrato']} · VAL {r['val_ayer']} · {r['evento_ny'][11:]} ET · {r['volumen_evento']} contratos ({r['lado']}) · "
                f"{tie} · n.º {r['ordinal_rth']:,} de la RTH ({r['archivo']}, posición {r['posicion_en_archivo']:,})")
            extra = []
            if r.get("salto"):
                extra.append(f"el precio cruzó antes sin negociar el VAL: {r['cruce_ny'][11:]} a {r['cruce_precio']}")
            if r["evento_ny"][:19] != r["toque_segundo_ny"]:
                extra.append(f"el toque de referencia es de las {r['toque_segundo_ny'][11:]}")
            if r["adentro_del_valor"] != r["adentro_referencia"]:
                extra.append("resultado distinto del de la referencia por segundos")
            if r.get("nota_formato"):
                extra.append(r["nota_formato"])
            say(f"         cierre {r['cierre_5m_ny'][11:16]} {r['cierre']} → {'ADENTRO' if r['adentro_del_valor'] else 'afuera'}"
                + f" · control: {r['ticks_rth']:,} ticks RTH, {r['segundos_rth'] - r['segundos_distintos']:,} de {r['segundos_rth']:,} segundos iguales a MNQHistoria"
                + ("".join(" · " + x for x in extra)))
    dep = [r for r in ok if not r["independiente_del_orden"]]
    if ok:
        say(f"Orden entre operaciones con la misma hora: en {len(ok) - len(dep)} de {len(ok)} casos el grupo no cambia con ningún otro orden "
            f"(las operaciones de esa hora negociadas en el VAL son todas del mismo lado del umbral; la mayor tuvo {max(r['max_en_val_misma_hora'] for r in ok)} contratos)"
            + ("" if not dep else " · dependen del orden del archivo: " + ", ".join(r["fecha"] for r in dep)))
    apart = [r for r in done if r["estado"] != "VERIFICADO"]
    say(f"Sin tick verificable o sin toque exacto (aparte, en ningún grupo): {len(apart)} casos")
    for r in apart:
        say(f"      {r['fecha']} {r['contrato']} · VAL {r['val_ayer']} · toque de referencia {r['toque_segundo_ny'][11:]} · {r['estado']}: {r.get('motivo', '')}"
            + (f" · primer cruce {r['cruce_ny'][11:]} a {r['cruce_precio']}" if r.get("cruce_ny") else "")
            + f" · referencia: {'ADENTRO' if r['adentro_referencia'] else 'afuera'}")
    say()
    big = [r for r in ok if r["grupo"] == "GRANDE"]
    small = [r for r in ok if r["grupo"] == "CHICO"]
    kb, ks = sum(r["adentro_del_valor"] for r in big), sum(r["adentro_del_valor"] for r in small)
    say(f"Resumen: >= {threshold}: {kb} de {len(big)} · < {threshold}: {ks} de {len(small)} · aparte: {len(apart)} · "
        f"referencia general: {sum(r['adentro_referencia'] for r in touched)} de {len(touched)}")
    if not big or not small:
        say(f"Comparación entre grupos: NO ES POSIBLE, uno de los dos grupos está vacío (>= {threshold}: {len(big)} casos; < {threshold}: {len(small)} casos).")
    else:
        say("Comparación descriptiva. Con menos de 30 casos por grupo no valida nada.")
    if not only:
        with open(os.path.join(ev_dir, "bigtrades_estudio_val.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=STUDY_COLS, lineterminator="\n", extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in STUDY_COLS})
        with open(os.path.join(ev_dir, "bigtrades_estudio_val.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails = []
    done = [0]

    def check(cond, name):
        done[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    def run(events, threshold=20):
        """events = [(nt_time, precio, volumen, bid, ask, fuente, flujo)] -> marcas del umbral."""
        mk = Marker(min(threshold, 5))
        for i, e in enumerate(events):
            src = e[5] if len(e) > 5 else "HIST_TICKREPLAY"
            st = e[6] if len(e) > 6 else None
            utc = (datetime.strptime(e[0][:19], "%Y-%m-%dT%H:%M:%S") + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S") + e[0][19:] + "Z"
            mk.add(i, i + 1, src, e[0], utc, e[1], e[2], e[3], e[4], st)
        return numerate(mk.base, threshold), mk

    T0 = "2026-11-24T11:31:07.1230000"     # hora de NinjaTrader (Argentina) = 09:31:07.123 ET
    m, _ = run([(T0, 26000.25, 20, 26000.0, 26000.25)])
    check(len(m) == 1 and m[0]["volumen"] == 20 and m[0]["lado"] == "ASK" and m[0]["tramo"] == "APERTURA" and m[0]["ny_time"] == "2026-11-24T09:31:07.1230000",
          "umbral exacto: 20 con umbral 20 produce una marca")
    m, _ = run([(T0, 26000.25, 19, 26000.0, 26000.25)])
    check(len(m) == 0, "apenas por debajo: 19 no produce marca")
    m, mk = run([(T0, 26000.25, 1, 26000.0, 26000.25)] * 20 + [(T0, 26000.25, v, 26000.0, 26000.25) for v in (10, 10, 19, 5, 15)])
    check(len(m) == 0 and mk.events == 25, "varias ejecuciones chicas en el mismo instante y precio: ninguna marca")
    m, _ = run([(T0, 26000.25, 35, None, None), (T0, 26000.25, 35, 26000.0, None)])
    check(len(m) == 2 and all(r["lado"] == "INDETERMINADO" and r["nota"] == "SIN_BIDASK" for r in m) and m[0]["cotizacion"] == "NINGUNA" and m[0]["bid"] == "",
          "bid/ask ausente: marca conservada, lado indeterminado")
    m, _ = run([(T0, 26000.25, 20, 26000.0, 26000.25)] * 2)
    check(len(m) == 2 and [r["ocurrencia"] for r in m] == [1, 2] and [r["n_dia"] for r in m] == [1, 2] and m[0]["utc"] == m[1]["utc"],
          "dos ejecuciones idénticas legítimas: dos marcas (ocurrencia 1 y 2)")
    check(side_of(100.75, 100.0, 100.25) == ("ASK", "OK") and side_of(99.5, 100.0, 100.25) == ("BID", "OK")
          and side_of(100.25, 100.0, 100.5) == ("INDETERMINADO", "DENTRO_DEL_SPREAD") and side_of(100.25, 100.25, 100.25) == ("INDETERMINADO", "BIDASK_CRUZADO")
          and side_of(100.25, 100.1, 100.25) == ("INDETERMINADO", "BIDASK_INVALIDO") and side_of(100.25, 0, 100.25) == ("INDETERMINADO", "SIN_BIDASK"),
          "lado: en el ask o arriba, en el bid o abajo, adentro, cruzada, fuera de grilla, ausente")
    m, _ = run([(T0, 26000.0, 1, 26000.0, 26000.25)] * 500 + [(T0, 26000.0, 30, 26000.0, 26000.25)] + [(T0, 26000.25, 1, 26000.0, 26000.25)] * 20
               + [(T0, 26000.0, 30, 26000.0, 26000.25)])
    check(len(m) == 2 and m[0]["nota"] == "BIDASK_SINTETICO" and m[0]["lado"] == "INDETERMINADO" and m[1]["lado"] == "BID" and m[1]["nota"] == "OK",
          "bid/ask sintético: marca neutra; con datos normales vuelve a clasificar")
    m, mk = run([(T0, 26000.25, 25, 26000.0, 26000.25, "RT_LIVE", (26000.0, 26000.25)), (T0, 26000.25, 25, 26000.0, 26000.25, "RT_LIVE", (26000.0, 26000.5)),
                 (T0, 26000.25, 25, None, None, "RT_LIVE", (26000.25, 26000.5)), (T0, 26000.25, 25, None, None, "HIST_TICKREPLAY", None)])
    check([r["lado"] for r in m] == ["ASK", "INDETERMINADO", "BID", "INDETERMINADO"] and m[1]["nota"] == "DISCREPA_CON_FLUJO" and m[2]["cotizacion"] == "FLUJO_L1"
          and mk.rt_checked == 2 and mk.rt_agree == 1 and mk.rt_fallback == 1, "vivo: control con el flujo de nivel 1")
    # numeración por umbral desde las mismas filas
    evs = [(T0, 26000.25, v, 26000.0, 26000.25) for v in (5, 20, 10, 50, 20, 7)]
    m5, m20 = run(evs, 5)[0], run(evs, 20)[0]
    check(len(m5) == 6 and len(m20) == 3 and [r["n_dia"] for r in m20] == [1, 2, 3] and [r["ocurrencia"] for r in m20] == [1, 1, 2], "numeración propia de cada umbral")
    # estudio: cota del segundo, grupo y cierre de 5 minutos
    val, vah = 1000, 1100
    secs = {0: [990, 995, 985, 992, 30, 28], 100: [995, 1000, 994, 999, 14, 12], 299: [999, 1003, 998, 1001, 9, 9], 300: [1001, 1002, 990, 990, 5, 5]}
    r = study_day(secs, val, vah, 20)
    check(r["toque"] == 100 and r["cota"] == 3 and r["grupo"] == "CHICO" and r["como"] == "COTA_DEL_SEGUNDO" and r["cierre_5m_s"] == 300 and r["cierre"] == 1001 and r["adentro"],
          "estudio: toque, cota V - N + 1, grupo CHICO y cierre de la vela de 5 minutos en curso")
    secs[100] = [995, 1000, 994, 999, 60, 12]
    r = study_day(secs, val, vah, 20)
    check(r["cota"] == 49 and r["grupo"] == "INDETERMINADO", "estudio: cota >= umbral sin ticks -> indeterminado")
    r = study_day(secs, val, vah, 20, tick_volume=25)
    check(r["grupo"] == "GRANDE" and r["como"] == "TICKS", "estudio: con ticks decide el evento real")
    secs2 = {0: [990, 995, 985, 992, 30, 28], 3599: [995, 1000, 994, 996, 3, 3], 3600: [996, 1010, 996, 1005, 2, 2]}
    r = study_day(secs2, val, vah, 20)
    check(r["toque"] == 3599 and r["cierre_5m_s"] == 3600 and r["cierre"] == 996 and not r["adentro"], "estudio: toque a las 10:29:59 -> cierre de las 10:30, afuera")
    check(study_day({0: [990, 995, 985, 992, 30, 28], 3600: [996, 1010, 996, 1005, 2, 2]}, val, vah, 20)["toque"] is None, "estudio: toque a las 10:30:00 o después no cuenta")
    # evento exacto desde ticks: orden del archivo, misma hora, salto del VAL y control contra los segundos
    S = ncd_ticks.SEC
    t0 = nt_of_ny("2026-11-24", 9, 30)
    check(ncd_ticks.iso(t0) == "2026-11-24T11:30:00.0000000" and ncd_ticks.iso(nt_of_ny("2026-07-02", 9, 30)) == "2026-07-02T10:30:00.0000000",
          "09:30 ET en hora de NinjaTrader: 11:30 en invierno, 10:30 en verano")
    check(db_instrument("MNQ_DEC26") == "MNQ 12-26" and db_instrument("MNQ_SEP26") == "MNQ 09-26" and db_instrument("MNQ") is None, "carpeta del contrato en el disco")
    tk = [(t0 + 5 * S, 995, 2, 994, 995, "f", 1), (t0 + 100 * S + 500, 999, 1, 998, 999, "f", 2), (t0 + 100 * S + 500, 1000, 3, 999, 1000, "f", 3),
          (t0 + 100 * S + 500, 1000, 25, 999, 1000, "f", 4), (t0 + 100 * S + 500, 1001, 1, 1000, 1001, "f", 5), (t0 + 299 * S, 1003, 4, 1002, 1003, "f", 6),
          (t0 + 300 * S, 990, 1, 989, 990, "f", 7)]
    sec_ok = {5: [995, 995, 995, 995, 2, 1], 100: [999, 1001, 999, 1001, 30, 4], 299: [1003, 1003, 1003, 1003, 4, 1], 300: [990, 990, 990, 990, 1, 1]}
    r = touch_from_ticks(tk, t0, 1000, 1100, sec_ok, 20, "2026-11-24")
    check(r["estado"] == "VERIFICADO" and r["volumen_evento"] == 3 and r["grupo"] == "CHICO" and r["misma_hora"] == 4 and r["posicion_misma_hora"] == 2
          and r["ordinal_rth"] == 3 and r["posicion_en_archivo"] == 3 and r["evento_ny"] == "2026-11-24 09:31:40.000" and r["salto"] == 0
          and r["cierre_5m_s"] == 300 and r["cierre"] == 1003 and r["adentro"] and r["lado"] == "ASK",
          "evento exacto: el primero en el VAL en el orden del archivo (2.º de 4 con la misma hora), no el de 25 que viene después")
    check(r["independiente_del_orden"] == 0 and r["max_en_val_misma_hora"] == 25 and r["en_val_misma_hora"] == 2,
          "en esa misma hora hay un Last de 3 y otro de 25 en el VAL: el grupo depende del orden y queda avisado")
    tk2 = [tk[0], tk[1], tk[3], tk[2]] + tk[4:]
    r = touch_from_ticks(tk2, t0, 1000, 1100, sec_ok, 20, "2026-11-24")
    check(r["volumen_evento"] == 25 and r["grupo"] == "GRANDE" and r["posicion_misma_hora"] == 2, "con el otro orden en el archivo, el evento del toque es el de 25: decide el orden")
    r = touch_from_ticks(tk, t0, 1000, 1100, {**sec_ok, 100: [999, 1001, 999, 1001, 31, 4]}, 20, "2026-11-24")
    check(r["estado"] == "SIN_TICK_VERIFICABLE" and "09:31:40" in r["motivo"], "si los segundos armados con los ticks no son los de MNQHistoria: sin tick verificable")
    jump = [tk[0], (t0 + 50 * S, 1002, 30, 1001, 1002, "f", 2), (t0 + 60 * S, 1003, 1, 1002, 1003, "f", 3)]
    sj = {5: [995, 995, 995, 995, 2, 1], 50: [1002, 1002, 1002, 1002, 30, 1], 60: [1003, 1003, 1003, 1003, 1, 1]}
    r = touch_from_ticks(jump, t0, 1000, 1100, sj, 20, "2026-11-24")
    check(r["estado"] == "SIN_TOQUE_EXACTO" and r["cruce_precio"] == 1002 * TICK and r["cruce_volumen"] == 30, "el precio salta el VAL sin negociarlo: sin toque exacto (aparte)")
    back = jump + [(t0 + 400 * S, 1000, 21, 1000, 1001, "f", 4), (t0 + 599 * S, 1050, 1, 1049, 1050, "f", 5)]
    r = touch_from_ticks(back, t0, 1000, 1100, {**sj, 400: [1000, 1000, 1000, 1000, 21, 1], 599: [1050, 1050, 1050, 1050, 1, 1]}, 20, "2026-11-24")
    check(r["estado"] == "VERIFICADO" and r["salto"] == 1 and r["volumen_evento"] == 21 and r["lado"] == "BID" and r["cierre_5m_s"] == 600 and r["cierre"] == 1050,
          "salto y vuelta: el evento es el primer Last exactamente en el VAL, con su propia vela de 5 minutos")
    late = [tk[0], (t0 + 3600 * S, 1000, 50, 999, 1000, "f", 2)]
    r = touch_from_ticks(late, t0, 1000, 1100, {5: [995, 995, 995, 995, 2, 1], 3600: [1000, 1000, 1000, 1000, 50, 1]}, 20, "2026-11-24")
    check(r["estado"] == "SIN_TOQUE_EXACTO", "un Last en el VAL a las 10:30:00 o después no cuenta")
    w = wilson(3, 10)
    check(abs(w[0] - 0.1078) < 1e-3 and abs(w[1] - 0.6032) < 1e-3 and wilson(0, 0) is None, "intervalo de Wilson")
    check(prev_weekday("2026-11-23") == "2026-11-20" and prev_weekday("2026-11-24") == "2026-11-23", "día hábil anterior")
    # captura sintética: determinista y con todos los casos
    rows = synth_rows(n=6000)
    check(rows == synth_rows(n=6000) and len(rows) >= 6000, "captura sintética determinista")
    print(f"bigtrades.py autoprueba: {done[0] - len(fails)} ok, {len(fails)} fallas")
    return 1 if fails else 0


# ---------------------------------------------------------------- entrada
def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--analizar" in argv:
        ths = tuple(int(x) for x in arg(argv, "--umbrales", ",".join(map(str, THRESHOLDS))).split(","))
        res = analyze(arg(argv, "--analizar"), arg(argv, "--trabajo"), ths)
        if res is None:
            print("captura sin las columnas necesarias (versión vieja de la sonda): se omite")
        return 0
    if "--informe" in argv:
        return report(arg(argv, "--trabajo"), arg(argv, "--dir"), arg(argv, "--historia"))
    if "--contrastar" in argv:
        tol = arg(argv, "--tolerancia-ms")
        return contrast(arg(argv, "--marcas"), arg(argv, "--referencia"), "--estricto" in argv, arg(argv, "--estado"), arg(argv, "--fecha"),
                        int(tol) if tol else None, arg(argv, "--report"), arg(argv, "--detalle"),
                        arg(argv, "--nombre-marcas", "marcas"), arg(argv, "--nombre-referencia", "referencia"), arg(argv, "--resumen"), "--solo-rth" in argv)
    if "--segundos" in argv:
        return seconds_check(arg(argv, "--marcas"), arg(argv, "--historia"), arg(argv, "--dir"), arg(argv, "--report"))
    if "--generar" in argv:
        return generate(arg(argv, "--generar"))
    if "--comparar" in argv:
        return compare_synth(arg(argv, "--comparar"))
    if "--buscar" in argv:
        caps = argv[argv.index("--capturas") + 1:]
        caps = caps[:next((i for i, x in enumerate(caps) if x.startswith("--")), len(caps))]
        p, v = arg(argv, "--precio"), arg(argv, "--volumen")
        return search(arg(argv, "--buscar"), caps, float(p) if p else None, int(v) if v else None)
    if "--estudio" in argv:
        only = arg(argv, "--fechas")
        return study(arg(argv, "--historia"), arg(argv, "--dir"), arg(argv, "--trabajo"), int(arg(argv, "--umbral", str(DEFAULT_T))), arg(argv, "--db"),
                     set(only.split(",")) if only else None)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
