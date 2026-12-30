"""Barras de 1 minuto y diarias desde el disco de NinjaTrader 8 (db\\minute y db\\day). SOLO LECTURA.

Sirve para estudiar años en los que no hay ticks: el servidor guarda ticks de alrededor de un año, pero minutos de varios años.
Formato deducido el 06/12/2026 y aceptado solo porque reproduce, contrato por contrato, los minutos de las capturas (--validar).

Minutos: db\\minute\\<instrumento>\\AAAAMMDD.Last.ncd, un archivo por fecha LOCAL de NinjaTrader (Argentina, UTC-3).
  cabecera (28 bytes): int32 versión (1) · double tamaño del tick · double precio de apertura de la primera barra ·
      int64 hora de CIERRE de la primera barra (DateTime.Ticks de .NET, hora local de NinjaTrader)
  un registro por barra: m1, m2 y después los campos, enteros con el byte más significativo primero:
      m1 bits 0-1  hora del cierre: 0 = la anterior + 1 minuto · 1 → 1 byte · 2 → 2 bytes de minutos a sumar (en el primer
                   registro se suman a la hora de la cabecera)
      m1 bits 2-4  apertura, contra la APERTURA de la barra anterior (la primera, contra la cabecera): 0 = igual ·
                   1 → 1 byte - 128 · 2 → 2 bytes - 32.768 (en ticks)
      m2           tres códigos de 2 bits: bits 4-5 = máximo - apertura · bits 6-7 = apertura - mínimo · bits 0-1 = cierre - mínimo;
                   0 = el campo vale 0 y no se escribe · 1 → 1 byte · 2 → 2 bytes. Los bytes van en ese orden: máximo - apertura,
                   apertura - mínimo, cierre - mínimo. Bits 2-3 de m2: siempre 0.
      m1 bits 5-7  volumen: 1 → 1 byte · 5 → 2 bytes · 2 → 1 byte × 100
  Códigos vistos y NO aceptados: volumen 6 (4 bytes) y 7, solo en un archivo con datos de otro precio (MNQ 03-26 del 20/01/2026:
  los ticks del disco confirman la captura). Un archivo con un código no aceptado no se usa (NcdError).
Diarias: db\\day\\<instrumento>\\AAAA.Last.ncd. La misma cabecera y registros fijos de 48 bytes:
  int64 fecha operativa (00:00) · double apertura · double máximo · double mínimo · double cierre · int64 volumen.

Fecha operativa de una barra de minutos: la de su INICIO en Nueva York; si empieza a las 18:00 ET o después, el día siguiente.

Uso (python -I -X utf8):
  ncd_minutos.py --autoprueba
  ncd_minutos.py --inventario [--db <db de NinjaTrader>]
  ncd_minutos.py --validar --historia evidencia/historia_niveles.csv [--dir evidencia] [--db <db>] [--salida <txt>]
      Cada barra de minutos contra los minutos de las capturas del mismo contrato, y cada sesión armada con minutos contra su
      barra diaria.
"""
import collections
import csv
import glob
import os
import struct
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402

EPOCH = datetime(1, 1, 1)
UNIT_MIN = 600_000_000                 # 1 minuto en unidades de 100 ns
NT_UTC_OFFSET_H = -3                   # NinjaTrader en "Argentina Standard Time": UTC = hora local + 3 h
DEFAULT_DB = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db")
MONTHS = {"03": "MAR", "06": "JUN", "09": "SEP", "12": "DEC"}
RTH_MIN_BARS = 385                     # una sesión regular completa tiene 390 minutos
RTH0 = 9 * 3600 + 30 * 60


class NcdError(Exception):
    pass


# ---------------------------------------------------------------- decodificación
def decode_minutes(data, strict=True, name="?"):
    """(tamaño del tick, [(cierre en hora local .NET, apertura, máximo, mínimo, cierre, volumen)]) con precios en ticks."""
    if len(data) < 28:
        raise NcdError(f"{name}: {len(data)} bytes, sin cabecera")
    ver, = struct.unpack_from("<i", data, 0)
    tick, p0 = struct.unpack_from("<dd", data, 4)
    t, = struct.unpack_from("<q", data, 20)
    if ver != 1 or not (0 < tick < 1000):
        raise NcdError(f"{name}: cabecera desconocida (versión {ver}, tick {tick})")
    o = round(p0 / tick)
    if abs(p0 / tick - o) > 1e-6:
        raise NcdError(f"{name}: primer precio fuera de la grilla ({p0})")
    big = lambda a, k: int.from_bytes(data[a:a + k], "big")
    pos, n, out, first = 28, len(data), [], True
    try:
        while pos < n:
            m1, m2 = data[pos], data[pos + 1]
            pos += 2
            tc, oc, vc = m1 & 3, (m1 >> 2) & 7, m1 >> 5
            if tc == 0:
                dt = 1
            elif tc == 1:
                dt = data[pos]; pos += 1
            elif tc == 2:
                dt = big(pos, 2); pos += 2
            else:
                raise NcdError(f"{name}: código de hora {tc} en la posición {pos}")
            if first and tc == 0:
                dt = 0
            t += dt * UNIT_MIN
            first = False
            if oc == 1:
                o += data[pos] - 128; pos += 1
            elif oc == 2:
                o += big(pos, 2) - 32768; pos += 2
            elif oc != 0:
                raise NcdError(f"{name}: código de apertura {oc} en la posición {pos}")
            if m2 & 0x0C:
                raise NcdError(f"{name}: bits 2-3 de m2 distintos de 0 en la posición {pos}")
            vals = []
            for code in ((m2 >> 4) & 3, (m2 >> 6) & 3, m2 & 3):          # máximo - apertura, apertura - mínimo, cierre - mínimo
                if code == 0:
                    vals.append(0)
                elif code == 1:
                    vals.append(data[pos]); pos += 1
                elif code == 2:
                    vals.append(big(pos, 2)); pos += 2
                else:
                    raise NcdError(f"{name}: código de precio 3 en la posición {pos}")
            if vc == 1:
                v = data[pos]; pos += 1
            elif vc == 5:
                v = big(pos, 2); pos += 2
            elif vc == 2:
                v = data[pos] * 100; pos += 1
            elif vc == 6 and not strict:
                v = big(pos, 4); pos += 4
            else:
                raise NcdError(f"{name}: código de volumen {vc} no aceptado en la posición {pos}")
            if pos > n:
                raise NcdError(f"{name}: registro cortado al final")
            hi, lo = o + vals[0], o - vals[1]
            out.append((t, o, hi, lo, lo + vals[2], v))
    except IndexError:
        raise NcdError(f"{name}: registro cortado al final")
    return tick, out


def read_minutes(path, strict=True):
    with open(path, "rb") as f:
        return decode_minutes(f.read(), strict, os.path.basename(path))


def decode_days(data, name="?"):
    """[(fecha operativa, apertura, máximo, mínimo, cierre, volumen)] con precios en ticks."""
    if len(data) < 28 or (len(data) - 28) % 48:
        raise NcdError(f"{name}: largo {len(data)} no es cabecera + registros de 48 bytes")
    tick, = struct.unpack_from("<d", data, 4)
    out = []
    for pos in range(28, len(data), 48):
        t, o, h, l, c, v = struct.unpack_from("<qddddq", data, pos)
        px = [round(x / tick) for x in (o, h, l, c)]
        if any(abs(x / tick - q) > 1e-6 for x, q in zip((o, h, l, c), px)):
            raise NcdError(f"{name}: precio fuera de la grilla en la posición {pos}")
        out.append(((EPOCH + timedelta(microseconds=t // 10)).date(), *px, v))
    return out


# ---------------------------------------------------------------- horas y sesiones
def ny_of_local(t_local):
    """Hora de Nueva York (datetime) de una hora local de NinjaTrader en unidades de 100 ns desde 0001-01-01."""
    utc = EPOCH + timedelta(microseconds=t_local // 10) - timedelta(hours=NT_UTC_OFFSET_H)
    return amt_levels.ny_from_utc(amt_levels.from_dt(utc))


def trade_date_of(start_ny):
    return (start_ny + timedelta(days=1)).date() if start_ny.hour >= 18 else start_ny.date()


class MBar:
    """Barra de 1 minuto con los nombres de segundos.SBar (s = inicio en segundos desde las 09:30 de su fecha operativa)."""
    __slots__ = ("s", "m", "end_s", "ny", "o", "h", "l", "c", "v")


class Session:
    __slots__ = ("contract", "td", "rth", "night", "high", "low", "volume", "bars", "rth_volume", "files_bad")

    def __init__(self, contract, td):
        self.contract, self.td = contract, td
        self.rth, self.night = [], []
        self.high = self.low = None
        self.volume = self.bars = self.rth_volume = 0
        self.files_bad = False


def contract_of_folder(name):
    """'MNQ 12-24' -> 'MNQ_DEC24' (el nombre de contrato de historia_niveles.csv)."""
    root, _, code = name.partition(" ")
    mm, _, yy = code.partition("-")
    return f"{root}_{MONTHS[mm]}{yy}" if mm in MONTHS and len(yy) == 2 else None


def load_contract(folder, strict=True):
    """{fecha operativa: Session} de una carpeta db\\minute\\<instrumento>, con los días tocados por un archivo ilegible marcados."""
    contract = contract_of_folder(os.path.basename(folder))
    sessions, bad_tds, errors = {}, set(), []
    for path in sorted(glob.glob(os.path.join(folder, "*.Last.ncd"))):
        try:
            _, bars = read_minutes(path, strict)
        except NcdError as e:
            errors.append(str(e))
            loc = datetime.strptime(os.path.basename(path)[:8], "%Y%m%d").date()
            bad_tds.update({loc, loc + timedelta(days=1)})       # un día local toca dos fechas operativas
            continue
        for t, o, h, l, c, v in bars:
            start = ny_of_local(t - UNIT_MIN)
            td = trade_date_of(start)
            s = sessions.get(td)
            if s is None:
                s = sessions[td] = Session(contract, td)
            s.high = h if s.high is None else max(s.high, h)
            s.low = l if s.low is None else min(s.low, l)
            s.volume += v
            s.bars += 1
            b = MBar()
            b.o, b.h, b.l, b.c, b.v = o, h, l, c, v
            b.ny = start.strftime("%Y-%m-%d %H:%M:%S")
            sec = (start - datetime.combine(td, datetime.min.time())).total_seconds() - RTH0
            b.s = int(sec)
            b.m, b.end_s = b.s // 60, b.s + 60
            if 0 <= b.s < 6 * 3600 + 30 * 60:
                s.rth.append(b)
                s.rth_volume += v
            elif b.s < 0:
                s.night.append((b.ny[:16], o, h, l))
    for td in bad_tds:
        if td in sessions:
            sessions[td].files_bad = True
    for s in sessions.values():
        s.rth.sort(key=lambda b: b.s)
        s.night.sort()
    return contract, sessions, errors


def load_days(day_folder):
    out = {}
    for path in sorted(glob.glob(os.path.join(day_folder, "*.Last.ncd"))):
        with open(path, "rb") as f:
            for row in decode_days(f.read(), os.path.basename(path)):
                out[row[0]] = row[1:]
    return out


def day_status(s, daily):
    """Motivo por el que una sesión de minutos NO sirve, o 'OK'."""
    if s.files_bad:
        return "archivo_de_minutos_ilegible"
    if len(s.rth) < RTH_MIN_BARS:
        return "sesion_regular_incompleta"
    d = daily.get(s.td)
    if d is None:
        return "sin_barra_diaria"
    if (d[1], d[2]) != (s.high, s.low):
        return "maximo_o_minimo_distinto_de_la_barra_diaria"
    return "OK"


def load_all(db_root, prefix="MNQ ", strict=True):
    """{contrato: {fecha: Session}}, {contrato: {fecha: barra diaria}}, errores, y el contrato principal de cada fecha (el de mayor
    volumen en la sesión regular entre los que tienen esa fecha)."""
    contracts, dailies, errors = {}, {}, []
    for folder in sorted(glob.glob(os.path.join(db_root, "minute", prefix + "*"))):
        c, sessions, errs = load_contract(folder, strict)
        if c is None:
            continue
        contracts[c] = sessions
        dailies[c] = load_days(os.path.join(db_root, "day", os.path.basename(folder)))
        errors += errs
    front = {}
    for c, sessions in contracts.items():
        for td, s in sessions.items():
            cur = front.get(td)
            if cur is None or s.rth_volume > contracts[cur][td].rth_volume:
                front[td] = c
    return contracts, dailies, errors, front


# ---------------------------------------------------------------- validación contra las capturas
def validate(hist_path, ev_dir, db_root, say=print):
    hist = {}
    with open(hist_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["perfil"] == "SESION" and r["minutos"]:
                hist[r["trade_date"]] = r
    truth = {}
    files = collections.defaultdict(set)
    for d, r in hist.items():
        files[r["minutos"]].add(d)
    for name, ds in sorted(files.items()):
        with open(os.path.join(ev_dir, name), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["trade_date"] not in ds:
                    continue
                k = (hist[r["trade_date"]]["contrato"], r["minuto_utc"])
                o, h, l, c = (round(float(r[x]) * 4) for x in ("apertura", "maximo", "minimo", "cierre"))
                v = int(r["volumen"])
                x = truth.get(k)
                if x is None:
                    truth[k] = [o, h, l, c, v]
                else:
                    x[1], x[2], x[3], x[4] = max(x[1], h), min(x[2], l), c, x[4] + v
    say(f"Minutos de las capturas (verdad): {len(truth):,} | contratos: {', '.join(sorted({k[0] for k in truth}))}")
    tot, per_file, ok = collections.Counter(), collections.Counter(), True
    for folder in sorted(glob.glob(os.path.join(db_root, "minute", "MNQ *"))):
        c = contract_of_folder(os.path.basename(folder))
        for path in sorted(glob.glob(os.path.join(folder, "*.Last.ncd"))):
            try:
                _, bars = read_minutes(path)
            except NcdError as e:
                tot["archivos_ilegibles"] += 1
                say(f"   ilegible (no se usa): {os.path.basename(folder)}\\{os.path.basename(path)}: {e}")
                continue
            tot["archivos"] += 1
            for t, o, h, l, cl, v in bars:
                start_utc = EPOCH + timedelta(microseconds=(t - UNIT_MIN) // 10) - timedelta(hours=NT_UTC_OFFSET_H)
                g = truth.get((c, start_utc.strftime("%Y-%m-%dT%H:%M:00Z")))
                tot["barras"] += 1
                if g is None:
                    continue
                tot["comparadas"] += 1
                if [o, h, l, cl, v] == g:
                    tot["iguales"] += 1
                else:
                    tot["distintas"] += 1
                    per_file[f"{os.path.basename(folder)}\\{os.path.basename(path)}"] += 1
                    for nm, a, b in zip("OHLCV", (o, h, l, cl, v), g):
                        if a != b:
                            tot["distinto_" + nm] += 1
    say(f"Archivos de minutos leídos: {tot['archivos']} | ilegibles: {tot['archivos_ilegibles']} | barras {tot['barras']:,} | con captura del mismo "
        f"contrato {tot['comparadas']:,}: iguales en apertura, máximo, mínimo, cierre y volumen {tot['iguales']:,} "
        f"({100 * tot['iguales'] / max(1, tot['comparadas']):.3f} %), distintas {tot['distintas']:,} "
        f"(apertura {tot['distinto_O']}, máximo {tot['distinto_H']}, mínimo {tot['distinto_L']}, cierre {tot['distinto_C']}, volumen {tot['distinto_V']})")
    for k, v in per_file.most_common(12):
        say(f"   {k}: {v} barras distintas")
    ok = ok and tot["comparadas"] > 0 and tot["iguales"] / tot["comparadas"] >= 0.999
    contracts, dailies, errors, front = load_all(db_root)
    st = collections.Counter()
    bad = []
    for c, sessions in contracts.items():
        for td, s in sessions.items():
            if s.bars < 1300 or s.files_bad:
                continue
            d = dailies[c].get(td)
            if d is None:
                st["sin_barra_diaria"] += 1
            elif (d[1], d[2]) == (s.high, s.low):
                st["iguales"] += 1
            else:
                st["distintas"] += 1
                bad.append(f"{c} {td}: diaria {d[1] / 4:g}-{d[2] / 4:g} (vol {d[4]:,}) | minutos {s.high / 4:g}-{s.low / 4:g} (vol {s.volume:,})")
    say(f"Sesiones con casi todos sus minutos (>= 1.300) contra su barra diaria: máximo y mínimo iguales {st['iguales']:,} | distintos {st['distintas']} | "
        f"sin barra diaria {st['sin_barra_diaria']}")
    for x in bad[:10]:
        say("   distinta: " + x)
    say("Resultado: " + ("OK" if ok else "REVISAR"))
    return ok


def inventory(db_root, say=print):
    contracts, dailies, errors, front = load_all(db_root)
    for c in sorted(contracts, key=lambda c: min(contracts[c]) if contracts[c] else date.max):
        ss = contracts[c]
        fr = sorted(td for td, x in front.items() if x == c)
        okd = [td for td in fr if day_status(ss[td], dailies[c]) == "OK"]
        say(f"{c}: fechas {len(ss)} ({min(ss)} a {max(ss)}) | principal en {len(fr)}"
            + (f" ({fr[0]} a {fr[-1]})" if fr else "") + f" | de esas, utilizables {len(okd)}")
    for e in errors:
        say("   ilegible: " + e)


# ---------------------------------------------------------------- autoprueba (bytes SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    t0 = 638_000_000_000_000_000 // UNIT_MIN * UNIT_MIN
    head = lambda price, t=t0: struct.pack("<iddq", 1, 0.25, price, t)
    # registro 1: hora 1 byte (0), apertura igual, H-O 1 byte (10), O-L 1 byte (4), C-L 1 byte (7), volumen 2 bytes (300)
    r1 = bytes([0b101_000_01, 0b01_01_00_01, 0, 10, 4, 7]) + (300).to_bytes(2, "big")
    # registro 2: +1 minuto, apertura 1 byte (+3 = 131), sin H-O, O-L 2 bytes (300), C-L 1 byte (5), volumen 1 byte (9)
    r2 = bytes([0b001_001_00, 0b10_00_00_01, 131, 0x01, 0x2C, 5, 9])
    # registro 3: hora 2 bytes (+90 minutos), apertura 2 bytes (-200), H-O 1 byte (2), sin O-L, sin C-L, volumen ×100 (4 -> 400)
    r3 = bytes([0b010_010_10, 0b00_01_00_00]) + (90).to_bytes(2, "big") + (32768 - 200).to_bytes(2, "big") + bytes([2, 4])
    tick, bars = decode_minutes(head(1000.0) + r1 + r2 + r3)
    check(tick == 0.25 and len(bars) == 3, "tres registros sintéticos")
    check(bars[0] == (t0, 4000, 4010, 3996, 4003, 300), "registro 1: hora de la cabecera, apertura de la cabecera, H-O 10, O-L 4, C-L 7, volumen 300")
    check(bars[1] == (t0 + UNIT_MIN, 4003, 4003, 3703, 3708, 9), "registro 2: +1 minuto, apertura +3 contra la APERTURA anterior, sin H-O = 0, O-L de 2 bytes")
    check(bars[2] == (t0 + 91 * UNIT_MIN, 3803, 3805, 3803, 3803, 400), "registro 3: +90 minutos, apertura -200 (2 bytes), mínimo = apertura, cierre = mínimo, volumen 4 x 100")
    r1b = bytes([0b101_000_00, 0b01_01_00_01, 10, 4, 7]) + (300).to_bytes(2, "big")
    check(decode_minutes(head(1000.0) + r1b)[1][0][0] == t0, "el primer registro con hora +1 minuto implícita queda en la hora de la cabecera")
    # controles negativos
    swapped = bytes([0b101_000_01, 0b01_00_01_01, 0, 10, 4, 7]) + (300).to_bytes(2, "big")    # el código de O-L en bits 2-3
    try:
        decode_minutes(head(1000.0) + swapped)
        check(False, "CONTROL NEGATIVO: bits 2-3 de m2 tienen que rechazarse")
    except NcdError:
        check(True, "")
    alt = bytes([0b101_000_01, 0b00_01_01_01, 0, 10, 4, 7]) + (300).to_bytes(2, "big")   # H-O ausente y C-L en bits 4-5: otro orden
    try:
        b2 = decode_minutes(head(1000.0) + alt)[1]
        check(b2[0] != bars[0], "CONTROL NEGATIVO: con los códigos en otro orden la barra cambia")
    except NcdError:
        check(True, "")
    v6 = bytes([0b110_000_01, 0b01_01_00_01, 0, 10, 4, 7]) + (300).to_bytes(4, "big")
    try:
        decode_minutes(head(1000.0) + v6)
        check(False, "el volumen de 4 bytes (código 6) no está aceptado en modo estricto")
    except NcdError:
        check(True, "")
    check(decode_minutes(head(1000.0) + v6, strict=False)[1][0][5] == 300, "en modo no estricto el código 6 se lee como 4 bytes")
    try:
        decode_minutes(head(1000.0) + r1[:-1])
        check(False, "registro cortado: tiene que fallar")
    except NcdError:
        check(True, "")
    try:
        decode_minutes(head(1000.1) + r1)
        check(False, "primer precio fuera de la grilla: tiene que fallar")
    except NcdError:
        check(True, "")
    # diarias
    td = datetime(2024, 3, 7)
    t_day = int((td - EPOCH).total_seconds()) * 10_000_000
    day = head(1000.0, t_day) + struct.pack("<qddddq", t_day, 1000.0, 1010.25, 990.5, 1005.75, 123456)
    rows = decode_days(day)
    check(rows == [(date(2024, 3, 7), 4000, 4041, 3962, 4023, 123456)], "barra diaria: fecha, precios en ticks y volumen")
    try:
        decode_days(day[:-1])
        check(False, "diaria cortada: tiene que fallar")
    except NcdError:
        check(True, "")
    # horas: cierre 09:31 ET del 07/03/2024 (EST) = 11:31 ART; inicio 09:30 -> fecha operativa 07/03; 18:00 ET -> día siguiente
    t_loc = int((datetime(2024, 3, 7, 11, 31) - EPOCH).total_seconds()) * 10_000_000
    st = ny_of_local(t_loc - UNIT_MIN)
    check(st == datetime(2024, 3, 7, 9, 30) and trade_date_of(st) == date(2024, 3, 7), "hora local de NinjaTrader -> Nueva York en invierno (UTC-5)")
    t_loc = int((datetime(2024, 3, 11, 10, 31) - EPOCH).total_seconds()) * 10_000_000
    check(ny_of_local(t_loc - UNIT_MIN) == datetime(2024, 3, 11, 9, 30), "con horario de verano de EE. UU. (UTC-4): 10:30 ART = 09:30 ET")
    check(trade_date_of(datetime(2024, 3, 7, 18, 0)) == date(2024, 3, 8) and trade_date_of(datetime(2024, 3, 7, 17, 59)) == date(2024, 3, 7),
          "fecha operativa: desde las 18:00 ET es el día siguiente")
    check(contract_of_folder("MNQ 12-24") == "MNQ_DEC24" and contract_of_folder("MNQ 03-26") == "MNQ_MAR26" and contract_of_folder("MNQ ##-##") is None,
          "nombre de contrato desde la carpeta")
    s = Session("MNQ_DEC24", date(2024, 3, 7))
    s.high, s.low, s.rth = 4041, 3962, [None] * 390
    check(day_status(s, {date(2024, 3, 7): (4000, 4041, 3962, 4023, 1)}) == "OK", "sesión con su barra diaria igual: OK")
    check(day_status(s, {date(2024, 3, 7): (4000, 4042, 3962, 4023, 1)}) == "maximo_o_minimo_distinto_de_la_barra_diaria", "un tick de diferencia con la diaria: se descarta")
    check(day_status(s, {}) == "sin_barra_diaria", "sin barra diaria: se descarta")
    s.rth = [None] * 384
    check(day_status(s, {date(2024, 3, 7): (4000, 4041, 3962, 4023, 1)}) == "sesion_regular_incompleta", "384 minutos regulares: incompleta")
    print(f"AUTOPRUEBA ncd_minutos (bytes SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    if "--autoprueba" in argv or "--self-test" in argv:
        return 1 if self_test() else 0
    db_root = arg("--db", DEFAULT_DB)
    if "--inventario" in argv:
        inventory(db_root)
        return 0
    if "--validar" in argv:
        lines = []

        def say(s=""):
            lines.append(s)
            print(s, flush=True)

        hist = arg("--historia")
        say(f"MINUTOS DE NINJATRADER contra las capturas   ncd_minutos.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
        ok = validate(hist, arg("--dir", os.path.dirname(hist)), db_root, say)
        if arg("--salida"):
            with open(arg("--salida"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
