"""Ticks individuales desde el disco de NinjaTrader 8: db\\tick\\<instrumento>\\AAAAMMDDHH00.Last.ncd (un archivo por hora).

SOLO LECTURA. No usa NinjaTrader ni le pide nada a la plataforma: lee los mismos archivos de los que NinjaTrader arma la serie
de 1 tick de una gráfica. Sirve para recuperar el evento exacto (hora, precio, contratos, bid/ask y posición en la secuencia)
de fechas que no están en ninguna captura tick por tick.

Formato de los archivos de 1 tick (versión 1), deducido el 30/11/2026 y aceptado solo porque reproduce tick por tick la
captura con Tick Replay (ver --validar):
  cabecera (28 bytes): int32 versión · double tamaño del tick · double primer precio · int64 primera hora
      (la hora es DateTime.Ticks de .NET, en la zona horaria configurada en NinjaTrader)
  un registro por tick, en el orden en que NinjaTrader los recibió:  m1, m2, [hora], [precio], [cotización], volumen
      m1 bits 0-2  hora = anterior + delta: 0 sin cambio · 2 → 2 bytes · 3 → 4 bytes (unidades de 100 ns) · 5 → 1 byte ·
                   6 → 2 bytes (segundos). Enteros con el byte más significativo primero.
      m1 bits 6-7  precio = anterior + delta, en ticks: 0 sin cambio · 1 → (m2 & 31) - 16 · 2 → 1 byte - 128 ·
                   3 → 4 bytes - 2.147.483.648
      m1 bits 3-5  cotización asociada: 0..5 → el precio está en el bid (par) o en el ask (impar) y el otro lado a 1, 2 o 3
                   ticks · 6 → 1 byte: medio byte alto = precio - bid, bajo = ask - precio · 7 → 2 bytes: precio - bid, ask - precio
      m2 bits 5-7  volumen: 1 → 1 byte · 5 → 2 bytes · 2 → 1 byte × 100 (los demás códigos no aparecieron: no se interpretan)
  Respaldo de cada código: todos menos el "× 100" aparecen en la captura con Tick Replay (12,7 M de ticks idénticos). El "× 100"
  no aparece ahí: se confirmó el 30/11/2026 con las barras de 1 segundo de MNQHistoria en los dos archivos donde se usa
  (MNQ 09-26 09/09 09:49:02 ET, 400 contratos; MNQ 12-26 08/10 12:17:16 ET, 1.400 contratos): de 7 lecturas posibles es la
  única que da el volumen conocido de ese segundo y deja iguales todos los segundos siguientes.
  El nombre del archivo es la hora FINAL del tramo, en la hora local de NinjaTrader: 202611240500 = 04:00:00 a 04:59:59.

Los códigos que no aparecieron en la validación no se interpretan: el archivo se rechaza (NcdError) y quien llama lo trata
como "sin tick verificable".

Uso (python -I -X utf8):
  ncd_ticks.py --autoprueba
  ncd_ticks.py --validar <captura _trades.csv> --db <carpeta db\\tick\\MNQ 12-26> [--report <txt>]
      Cada tick histórico de la captura contra el tick de la misma posición en los archivos del disco.
  ncd_ticks.py --exportar --db <carpeta del instrumento> --desde "2026-11-23 20:00" --hasta "2026-11-24 19:00" --salida <_trades.csv>
  ncd_ticks.py --exportar --db <carpeta del instrumento> --fecha 2026-11-24 --salida <_trades.csv>
      Escribe los ticks del disco con el formato de las capturas (fuente HIST_TICKBAR), para pasarlos por BigTradesCheck y
      bigtrades.py. Las horas de --desde/--hasta son las de NinjaTrader (Argentina, UTC-3). --fecha = una fecha operativa
      completa (18:00 ET del día anterior a 17:00 ET).
"""
import collections
import os
import struct
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402

EPOCH = datetime(1, 1, 1)
SEC = 10_000_000
NT_UTC_OFFSET_H = -3            # NinjaTrader en "Argentina Standard Time" (sin horario de verano): UTC = hora de NT + 3 h
# Códigos confirmados contra la captura (se completa con el resultado de --validar; ver README, sección Big Trades).
VALIDATED = {"T0", "T2", "T3", "T5", "P0", "P1", "P2", "P3", "Q0", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "V1", "V5", "V2"}
BY_SECONDS_ONLY = {"V2"}        # confirmado con las barras de 1 segundo, no tick por tick


class NcdError(Exception):
    pass


def to_dt(t):
    return EPOCH + timedelta(microseconds=t // 10)


def iso(t):
    """Texto de la hora con 7 decimales, como en las capturas."""
    return to_dt(t).strftime("%Y-%m-%dT%H:%M:%S") + "." + f"{t % SEC:07d}"


def from_dt(dt):
    d = dt - EPOCH
    return (d.days * 86400 + d.seconds) * SEC + d.microseconds * 10


def file_name(t):
    """Archivo que contiene un tick con hora t (hora local de NinjaTrader): el de la hora siguiente en punto."""
    dt = to_dt(t).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return dt.strftime("%Y%m%d%H00") + ".Last.ncd"


def read_file(path, stats=None, strict=True):
    """Ticks de un archivo, en su orden: lista de (hora, precio, volumen, bid, ask). Hora en unidades de 100 ns; precios en
    múltiplos enteros del tick. Devuelve (tamaño del tick, lista)."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 28:
        raise NcdError(f"{os.path.basename(path)}: archivo de {len(data)} bytes, sin cabecera")
    ver, = struct.unpack_from("<i", data, 0)
    tick, price0 = struct.unpack_from("<dd", data, 4)
    t, = struct.unpack_from("<q", data, 20)
    if ver != 1 or not (0 < tick < 1000):
        raise NcdError(f"{os.path.basename(path)}: cabecera desconocida (versión {ver}, tick {tick})")
    q0 = price0 / tick
    p = round(q0)
    if abs(q0 - p) > 1e-6:
        raise NcdError(f"{os.path.basename(path)}: primer precio fuera de la grilla ({price0})")
    out = []
    pos, n = 28, len(data)
    seen = collections.Counter()
    ib = int.from_bytes
    try:
        while pos < n:
            m1, m2 = data[pos], data[pos + 1]
            pos += 2
            tc, qc, pc, vc = m1 & 7, (m1 >> 3) & 7, m1 >> 6, m2 >> 5
            if tc == 0:
                pass
            elif tc == 2:
                t += ib(data[pos:pos + 2], "big")
                pos += 2
            elif tc == 3:
                t += ib(data[pos:pos + 4], "big")
                pos += 4
            elif tc == 5:
                t += data[pos] * SEC
                pos += 1
            elif tc == 6:
                t += ib(data[pos:pos + 2], "big") * SEC
                pos += 2
            elif tc == 1:
                t += data[pos]
                pos += 1
            elif tc == 4:
                t += ib(data[pos:pos + 8], "big")
                pos += 8
            else:
                t += ib(data[pos:pos + 4], "big") * SEC
                pos += 4
            if pc == 1:
                p += (m2 & 31) - 16
            elif pc == 2:
                p += data[pos] - 0x80
                pos += 1
            elif pc == 3:
                p += ib(data[pos:pos + 4], "big") - 0x80000000
                pos += 4
            if qc < 6:
                s = (qc >> 1) + 1
                bid, ask = (p - s, p) if qc & 1 else (p, p + s)
            elif qc == 6:
                b = data[pos]
                pos += 1
                bid, ask = p - (b >> 4), p + (b & 15)
            else:
                bid, ask = p - data[pos], p + data[pos + 1]
                pos += 2
            if vc == 1:
                v = data[pos]
                pos += 1
            elif vc == 5:
                v = ib(data[pos:pos + 2], "big")
                pos += 2
            elif vc == 2:
                v = data[pos] * 100
                pos += 1
            else:
                raise NcdError(f"código de volumen {vc} desconocido")
            seen[tc] += 1
            seen[8 + pc] += 1
            seen[12 + qc] += 1
            seen[20 + vc] += 1
            out.append((t, p, v, bid, ask))
    except IndexError:
        raise NcdError(f"{os.path.basename(path)}: registro cortado en el byte {pos} de {n}")
    except NcdError as e:
        raise NcdError(f"{os.path.basename(path)}: {e} (byte {pos} de {n})")
    paths = collections.Counter()
    for k, c in seen.items():
        name = f"T{k}" if k < 8 else f"P{k - 8}" if k < 12 else f"Q{k - 12}" if k < 20 else f"V{k - 20}"
        paths[name] = c
    if stats is not None:
        stats.update(paths)
    if strict:
        bad = sorted(k for k in paths if k not in VALIDATED)
        if bad:
            raise NcdError(f"{os.path.basename(path)}: usa códigos del formato que no están validados contra una captura: {', '.join(bad)}")
    return tick, out


def hour_files(db_dir, start, end):
    """Archivos (ruta, existe) que cubren [start, end) en hora de NinjaTrader (unidades de 100 ns)."""
    out = []
    dt = to_dt(start).replace(minute=0, second=0, microsecond=0)
    stop = to_dt(end)
    while dt < stop:
        name = (dt + timedelta(hours=1)).strftime("%Y%m%d%H00") + ".Last.ncd"
        path = os.path.join(db_dir, name)
        out.append((path, os.path.exists(path)))
        dt += timedelta(hours=1)
    return out


def ticks_between(db_dir, start, end, stats=None, strict=True):
    """Ticks con hora en [start, end), en orden: (hora, precio, volumen, bid, ask, archivo, posición en el archivo desde 1).
    Devuelve (tamaño del tick, lista, archivos que faltan)."""
    out, missing, tick = [], [], None
    for path, exists in hour_files(db_dir, start, end):
        if not exists:
            missing.append(os.path.basename(path))
            continue
        tick, rows = read_file(path, stats, strict)
        name = os.path.basename(path)
        for i, r in enumerate(rows, 1):
            if start <= r[0] < end:
                out.append(r + (name, i))
    return tick, out, missing


def utc_of(t):
    return t - NT_UTC_OFFSET_H * 3600 * SEC


def ny_of(t):
    """Hora de Nueva York (datetime, con la regla de horario de verano propia de amt_levels) de una hora de NinjaTrader."""
    u = utc_of(t)
    return amt_levels.ny_from_utc(amt_levels.from_dt(to_dt(u)) + u % 10), u


# ---------------------------------------------------------------- validación contra una captura
def capture_hours(path):
    """Genera (nombre de archivo, [(hora, precio, volumen, bid, ask)]) con los ticks HISTÓRICOS de la captura, hora por hora."""
    cur, rows = None, []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        header = f.readline().rstrip("\r\n").split(",")
        ix = {n: i for i, n in enumerate(header)}
        i_src, i_nt, i_px, i_vol, i_b, i_a = (ix[n] for n in ("source", "nt_time", "price", "volume", "attached_bid", "attached_ask"))
        for line in f:
            c = line.split(",", i_a + 2)
            if not c[i_src].startswith("HIST"):
                continue
            nt = c[i_nt]
            hk = nt[:13]
            if hk != cur:
                if rows:
                    yield name, rows
                cur, rows = hk, []
                name = (datetime.strptime(hk, "%Y-%m-%dT%H") + timedelta(hours=1)).strftime("%Y%m%d%H00") + ".Last.ncd"
            rows.append((nt, c[i_px], c[i_vol], c[i_b], c[i_a]))
    if rows:
        yield name, rows


def validate(hours, db_dir, report_path=None):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"VALIDACIÓN DEL LECTOR DE TICKS DEL DISCO DE NINJATRADER   ncd_ticks.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local de la PC)")
    say(f"   disco: {db_dir}")
    stats = collections.Counter()
    n_files = n_ok_files = n_gt = n_same = 0
    diff_files, missing, errors = [], [], []
    first, last = None, None
    for name, gt in hours:
        n_files += 1
        n_gt += len(gt)
        first = first or gt[0][0]
        last = gt[-1][0]
        path = os.path.join(db_dir, name)
        if not os.path.exists(path):
            missing.append((name, len(gt)))
            continue
        try:
            tick, rows = read_file(path, stats, strict=False)
        except NcdError as e:
            errors.append(str(e))
            continue
        mine = [(iso(t), amt_levels_px(p * tick), str(v), amt_levels_px(b * tick), amt_levels_px(a * tick)) for t, p, v, b, a in rows]
        if mine == gt:
            n_ok_files += 1
            n_same += len(gt)
            continue
        # Mismo tramo con diferencias: cuántos ticks coinciden en la misma posición y cuáles sobran o faltan (como conjunto).
        same = sum(1 for x, y in zip(mine, gt) if x == y)
        ca, cb = collections.Counter(mine), collections.Counter(gt)
        only_disk, only_cap = sum((ca - cb).values()), sum((cb - ca).values())
        n_same += len(gt) - only_cap
        last_gt = gt[-1][0]
        after = sum(1 for x in mine if x[0] > last_gt)          # el disco sigue después del último tick de la captura
        ex_d = [x for x in (ca - cb).elements() if x[0] <= last_gt][:3]
        ex_c = list((cb - ca).elements())[:3]
        diff_files.append((name, len(mine), len(gt), same, only_disk - after, only_cap, ex_d, ex_c, after))
    say(f"   captura: {n_gt:,} ticks históricos en {n_files} archivos por hora ({first} → {last}, hora de NinjaTrader)")
    say(f"   archivos idénticos tick por tick (hora, precio, volumen, bid, ask y orden): {n_ok_files} de {n_files}")
    say(f"   ticks de la captura presentes en el disco: {n_same:,} de {n_gt:,}")
    for name, a, b, same, od, oc, ex_d, ex_c, after in diff_files:
        say(f"      {name}: disco {a:,} ticks, captura {b:,} | misma posición {same:,} | solo en el disco {od} | solo en la captura {oc}"
            + (f" | el disco tiene {after:,} ticks posteriores al final de la captura" if after else ""))
        for x in ex_d:
            say(f"         solo en el disco: {x}")
        for x in ex_c:
            say(f"         solo en la captura: {x}")
    for name, n in missing:
        say(f"      falta en el disco: {name} ({n:,} ticks en la captura)")
    for e in errors:
        say(f"      no se pudo leer: {e}")
    say("   códigos del formato usados (cantidad de ticks): " + ", ".join(f"{k} {stats[k]:,}" for k in sorted(stats)))
    unval = sorted(k for k in stats if k not in VALIDATED)
    if unval:
        say("   códigos usados que el lector estricto todavía no acepta: " + ", ".join(unval))
    ok = not diff_files and not missing and not errors and n_files > 0
    n_diff = sum(d[4] + d[5] for d in diff_files)
    say("Resultado: " + ("COINCIDEN" if ok else f"DIFERENCIAS en {len(diff_files)} de {n_files} archivos ({n_diff} ticks de un lado o del otro), {len(missing)} archivos ausentes, "
                                                f"{len(errors)} ilegibles"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def amt_levels_px(x):
    """Mismo texto de precio que las capturas (0.########)."""
    s = f"{x:.8f}".rstrip("0").rstrip(".")
    return s if s else "0"


# ---------------------------------------------------------------- exportar con el formato de las capturas
TRADE_HEADER = ("seq,source,nt_time,utc,ny_time,tz_flags,recv_utc,price,volume,quote_origin,bid,ask,bid_size,ask_size,quote_age_ms,"
                "attached_bid,attached_ask,quote_position,side,reason,sweep,trade_date,segment,ib,day_type,missing")


def export(db_dir, start, end, out_path):
    tick, rows, missing = ticks_between(db_dir, start, end)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        f.write(TRADE_HEADER + "\n")
        for seq, (t, p, v, b, a, name, pos) in enumerate(rows, 1):
            u = utc_of(t)
            units = amt_levels.from_dt(to_dt(u)) + u % 10
            ny = amt_levels.ny_from_utc(units)
            td, seg, ib_, _ = amt_levels.describe(units)
            frac = f"{t % SEC:07d}"
            c = [""] * 26
            c[0], c[1], c[2] = str(seq), "HIST_TICKBAR", iso(t)
            c[3] = to_dt(u).strftime("%Y-%m-%dT%H:%M:%S") + "." + frac + "Z"
            c[4] = ny.strftime("%Y-%m-%dT%H:%M:%S") + "." + frac
            c[7], c[8], c[9] = amt_levels_px(p * tick), str(v), "ATTACHED"
            c[15], c[16] = amt_levels_px(b * tick), amt_levels_px(a * tick)
            c[17], c[18], c[19], c[20] = "NA", "UNCLASSIFIED", "DISCO_NT", "NONE"
            c[21], c[22], c[23], c[24] = td.isoformat(), seg, "1" if ib_ else "0", "REGULAR"
            c[25] = f"archivo:{name}|posicion:{pos}"
            f.write(",".join(c) + "\n")
    print(f"ncd_ticks.py: {len(rows):,} ticks del disco ({iso(start)} → {iso(end)}, hora de NinjaTrader) → {out_path}"
          + (f" | FALTAN archivos: {', '.join(missing)}" if missing else ""))
    return 1 if missing else 0


# ---------------------------------------------------------------- autoprueba
def build_file(path, tick, ticks):
    """Escribe un archivo con el formato descrito (solo los códigos validados), para la autoprueba."""
    t0, p0 = ticks[0][0], ticks[0][1]
    out = bytearray(struct.pack("<i", 1) + struct.pack("<dd", tick, p0 * tick) + struct.pack("<q", t0))
    t, p = t0, p0
    for (nt, np_, v, bid, ask) in ticks:
        dt, dp = nt - t, np_ - p
        t, p = nt, np_
        body = bytearray()
        if dt == 0:
            tc = 0
        elif dt % SEC == 0 and dt // SEC < 256:
            tc = 5
            body += bytes([dt // SEC])
        elif dt < 65536:
            tc = 2
            body += dt.to_bytes(2, "big")
        else:
            tc = 3
            body += dt.to_bytes(4, "big")
        m2 = 0x20
        if dp == 0:
            pc = 0
        elif -16 <= dp <= 15:
            pc = 1
            m2 |= dp + 16
        elif -128 <= dp <= 127:
            pc = 2
            body += bytes([dp + 0x80])
        else:
            pc = 3
            body += (dp + 0x80000000).to_bytes(4, "big")
        bo, ao = p - bid, ask - p
        if bo == 0 and 1 <= ao <= 3:
            qc = (ao - 1) << 1
        elif ao == 0 and 1 <= bo <= 3:
            qc = ((bo - 1) << 1) | 1
        elif bo < 16 and ao < 16:
            qc = 6
            body += bytes([(bo << 4) | ao])
        else:
            qc = 7
            body += bytes([bo, ao])
        if v < 256:
            body += bytes([v])
        elif v % 100 == 0 and v // 100 < 256:
            m2 = (m2 & 0x1F) | 0x40
            body += bytes([v // 100])
        else:
            m2 = (m2 & 0x1F) | 0xA0
            body += v.to_bytes(2, "big")
        out += bytes([tc | (qc << 3) | (pc << 6), m2]) + body
    with open(path, "wb") as f:
        f.write(out)


def self_test():
    import tempfile
    fails = []
    done = [0]

    def check(cond, name):
        done[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    t0 = from_dt(datetime(2026, 11, 24, 4, 0, 0, 16000))
    ticks = [(t0, 107742, 1, 107742, 107744), (t0 + 520000, 107742, 1, 107742, 107745), (t0 + 520000, 107742, 1, 107742, 107745),
             (t0 + 560000, 107742, 1, 107739, 107742), (t0 + 680000, 107739, 1, 107739, 107743), (t0 + 680000, 107738, 20, 107738, 107743),
             (t0 + 680000 + SEC, 107700, 255, 107700, 107700), (t0 + 680000 + SEC, 107760, 3, 107744, 107760), (t0 + 3 * SEC, 107760, 2, 107760, 107761),
             (t0 + 8 * SEC, 108146, 529, 108146, 108146), (t0 + 8 * SEC, 108147, 1, 108146, 108147), (t0 + 9 * SEC, 108147, 1400, 108146, 108147),
             (t0 + 9 * SEC, 108146, 100, 108146, 108147)]
    d = tempfile.mkdtemp(prefix="ncd_")
    path = os.path.join(d, file_name(t0))
    build_file(path, 0.25, ticks)
    st = collections.Counter()
    tick, rows = read_file(path, st)
    check(os.path.basename(path) == "202611240500.Last.ncd", "nombre del archivo: hora final del tramo")
    check(tick == 0.25 and rows == ticks, "ida y vuelta: los mismos ticks, en el mismo orden")
    check(iso(rows[0][0]) == "2026-11-24T04:00:00.0160000" and iso(rows[1][0]) == "2026-11-24T04:00:00.0680000", "hora con 7 decimales, como en las capturas")
    check(all(k in VALIDATED for k in st), "la autoprueba solo usa códigos validados")
    ny, u = ny_of(t0)
    check(ny == datetime(2026, 11, 24, 2, 0, 0, 16000) and iso(u) == "2026-11-24T07:00:00.0160000", "hora de NinjaTrader (Argentina) → UTC → Nueva York (invierno)")
    ny, _ = ny_of(from_dt(datetime(2026, 7, 2, 10, 30, 0)))
    check(ny == datetime(2026, 7, 2, 9, 30, 0), "hora de NinjaTrader → Nueva York (verano)")
    tk, got, missing = ticks_between(d, t0 + 520000, t0 + 2 * SEC)
    check([r[:5] for r in got] == ticks[1:8] and got[0][5] == "202611240500.Last.ncd" and got[0][6] == 2 and not missing, "tramo [desde, hasta) con archivo y posición")
    _, _, missing = ticks_between(d, t0, from_dt(datetime(2026, 11, 24, 7, 0, 0)))
    check(missing == ["202611240600.Last.ncd", "202611240700.Last.ncd"], "archivos que faltan: informados")
    raw = bytearray(open(path, "rb").read())
    bad = os.path.join(d, "202611240600.Last.ncd")
    raw[29] = 0xE0                                        # código de volumen 7 en el primer registro: desconocido
    open(bad, "wb").write(raw)
    try:
        read_file(bad)
        check(False, "código desconocido: rechazado")
    except NcdError:
        check(True, "código desconocido: rechazado")
    raw = bytearray(open(path, "rb").read())
    raw[28] = (raw[28] & 0xF8) | 4                        # código de hora 4 (8 bytes): no validado
    open(bad, "wb").write(raw + bytes(16))
    try:
        read_file(bad)
        check(False, "código no validado: rechazado en modo estricto")
    except NcdError:
        check(True, "código no validado: rechazado en modo estricto")
    open(bad, "wb").write(open(path, "rb").read()[:-1])
    try:
        read_file(bad)
        check(False, "archivo cortado: rechazado")
    except NcdError:
        check(True, "archivo cortado: rechazado")
    print(f"ncd_ticks.py autoprueba: {done[0] - len(fails)} ok, {len(fails)} fallas")
    return 1 if fails else 0


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    if "--validar" in argv:
        return validate(capture_hours(arg(argv, "--validar")), arg(argv, "--db"), arg(argv, "--report"))
    if "--exportar" in argv:
        f = lambda s: from_dt(datetime.strptime(s, "%Y-%m-%d %H:%M"))
        if "--fecha" in argv:
            d = datetime.strptime(arg(argv, "--fecha"), "%Y-%m-%d")
            g = lambda ny: from_dt(amt_levels.to_dt(amt_levels.utc_from_ny(ny)) + timedelta(hours=NT_UTC_OFFSET_H))
            return export(arg(argv, "--db"), g(d - timedelta(hours=6)), g(d + timedelta(hours=17)), arg(argv, "--salida"))
        return export(arg(argv, "--db"), f(arg(argv, "--desde")), f(arg(argv, "--hasta")), arg(argv, "--salida"))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
