"""Reimplementación INDEPENDIENTE (Python, solo biblioteca estándar) de los niveles AMT de la Fase A,
para contrastar la salida del núcleo C# MnqAmt.Core (MnqOffline.exe o el propio indicador).

No usa la base de zonas horarias de .NET ni de Python: implementa la regla de horario de verano de EE. UU.
(desde 2007: 2.º domingo de marzo 02:00 → 1.er domingo de noviembre 02:00) para convertir a hora de Nueva York.

Uso:
  desde operaciones:      python -I -X utf8 tools/amt_levels.py <captura_trades.csv> --compare <niveles.csv> [--max-rows N] [--report salida.txt]
  desde barras de minuto: python -I -X utf8 tools/amt_levels.py --minutos <captura_minutos.csv> --compare <niveles_nt.csv>
                            [--contrato-desde AAAA-MM-DD] [--cerrada] [--report salida.txt]
Con --minutos y sin --cerrada (captura todavía abierta) solo se comparan las sesiones ya cerradas en ambos archivos.
Código de salida 0 si ambas implementaciones coinciden.
"""
import calendar
import csv
import os
import sys
from datetime import date, datetime, time, timedelta

TICK = 0.25
VA_PERCENT = 70
TOL = 5 * 60 * 10_000_000            # 5 minutos en unidades de 100 ns
EARLIEST_SPECIAL_CLOSE = time(13, 0)  # cierre anticipado más temprano posible en índices CME (hora NY); igual que C#
UNIT = 10_000_000                    # unidades de 100 ns por segundo
RT_SOURCES = {"RT_LIVE", "RT_PLAYBACK", "TRANSITION"}


# ---------- tiempo ----------
def parse_utc(s):
    """'2026-11-26T23:35:44.1650000Z' o '2026-11-26T23:35:00Z' -> entero en unidades de 100 ns desde epoch (exacto)."""
    s = s.rstrip("Z")
    base, _, frac = s.partition(".")
    dt = datetime.strptime(base, "%Y-%m-%dT%H:%M:%S")
    return calendar.timegm(dt.timetuple()) * UNIT + int((frac or "0").ljust(7, "0")[:7])


def to_dt(t):
    return datetime(1970, 1, 1) + timedelta(microseconds=t // 10)


def from_dt(dt):
    return calendar.timegm(dt.timetuple()) * UNIT + dt.microsecond * 10


def nth_sunday(year, month, n):
    d = date(year, month, 1)
    return d + timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))


def ny_offset_hours(utc_dt):
    y = utc_dt.year
    start = datetime.combine(nth_sunday(y, 3, 2), time(7, 0))    # 02:00 EST = 07:00 UTC
    end = datetime.combine(nth_sunday(y, 11, 1), time(6, 0))     # 02:00 EDT = 06:00 UTC
    return -4 if start <= utc_dt < end else -5


def ny_from_utc(t):
    dt = to_dt(t)
    return dt + timedelta(hours=ny_offset_hours(dt))


def utc_from_ny(ny_dt):
    for off in (-4, -5):
        u = ny_dt - timedelta(hours=off)
        if ny_offset_hours(u) == off:
            return from_dt(u)
    raise ValueError(ny_dt)


def describe(t):
    ny = ny_from_utc(t)
    tod = ny.time()
    trade_date = ny.date() + timedelta(days=1) if tod >= time(18, 0) else ny.date()
    wd = ny.weekday()  # lunes=0 ... domingo=6
    closed = wd == 5 or (wd == 6 and tod < time(18, 0)) or (wd == 4 and tod >= time(17, 0)) or (time(17, 0) <= tod < time(18, 0))
    if closed:
        seg = "CLOSED"
    elif time(9, 30) <= tod < time(16, 0):
        seg = "RTH"
    else:
        seg = "ETH"
    ib = seg == "RTH" and tod < time(10, 30)
    return trade_date, seg, ib, closed


def session_bounds(td, kind):
    if kind == "SESION":
        return utc_from_ny(datetime.combine(td - timedelta(days=1), time(18, 0))), utc_from_ny(datetime.combine(td, time(17, 0)))
    return utc_from_ny(datetime.combine(td, time(9, 30))), utc_from_ny(datetime.combine(td, time(16, 0)))


# ---------- perfil ----------
class Profile:
    def __init__(self):
        self.vol = {}
        self.trades = self.total = self.sum_pv = 0
        self.high = None
        self.low = None
        self.first = self.last = None
        self.first_s = self.last_s = ""

    def add(self, tk, v, t, ts):
        self.add_bulk(((tk, v),), 1, t, ts, t, ts)

    def add_bulk(self, pairs, trades, first, first_s, last, last_s):
        """Varias operaciones juntas (una barra de 1 minuto): pares (tick, volumen) y cantidad de operaciones."""
        self.trades += trades
        for tk, v in pairs:
            self.total += v
            self.sum_pv += tk * v
            self.vol[tk] = self.vol.get(tk, 0) + v
            self.high = tk if self.high is None else max(self.high, tk)
            self.low = tk if self.low is None else min(self.low, tk)
        if self.first is None or first < self.first:
            self.first, self.first_s = first, first_s
        if self.last is None or last > self.last:
            self.last, self.last_s = last, last_s

    def poc(self):
        c2 = self.high + self.low
        return min(self.vol.items(), key=lambda kv: (-kv[1], abs(2 * kv[0] - c2), kv[0]))[0]

    def value_area(self):
        p = self.poc()
        lo = hi = p
        va = self.vol[p]
        while va * 100 < VA_PERCENT * self.total:
            can_up, can_dn = hi < self.high, lo > self.low
            if not can_up and not can_dn:
                break
            up = self.vol.get(hi + 1, 0) if can_up else -1
            dn = self.vol.get(lo - 1, 0) if can_dn else -1
            if up > dn:
                hi += 1; va += up
            elif dn > up:
                lo -= 1; va += dn
            else:
                hi += 1; lo -= 1; va += up + dn
        return lo, hi, va


class Entry:
    def __init__(self, td, kind):
        self.td, self.kind = td, kind
        self.p, self.ib = Profile(), Profile()
        self.sources = set()
        self.day = "DESCONOCIDO"
        self.gaps = self.overlaps = 0


def px(tk):
    s = f"{tk * TICK:.2f}".rstrip("0").rstrip(".")
    return s


def to_tick(price_s):
    q = float(price_s) / TICK
    return int(round(q)) if abs(q - round(q)) < 1e-6 else None


def build(path, max_rows=None):
    """Desde una captura de operaciones (_trades.csv)."""
    entries = {}
    last_input = None
    prev_rt_seq = None
    max_hist = None
    pend_gap = pend_ov = False
    invalid = 0
    col_mismatch = 0
    rows = 0
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        header = next(r)
        ix = {h: i for i, h in enumerate(header)}
        for row in r:
            if len(row) != len(header):
                continue
            if max_rows is not None and rows >= max_rows:
                break   # captura en escritura: se leen exactamente las mismas filas que leyó C#
            rows += 1
            seq, src, ts = int(row[ix["seq"]]), row[ix["source"]], row[ix["utc"]]
            t = parse_utc(ts)
            last_input = t if last_input is None or t > last_input else last_input
            gap = ov = False
            if src in RT_SOURCES:
                if prev_rt_seq is not None and seq != prev_rt_seq + 1:
                    gap = True
                prev_rt_seq = seq
                if src != "TRANSITION" and max_hist is not None and t < max_hist:
                    ov = True
            elif max_hist is None or t > max_hist:
                max_hist = t
            pend_gap |= gap
            pend_ov |= ov
            price, vol = float(row[ix["price"]]), int(row[ix["volume"]])
            q = price / TICK
            if vol <= 0 or price <= 0 or abs(q - round(q)) >= 1e-6:
                invalid += 1
                continue
            tk = int(round(q))
            td, seg, ib, closed = describe(t)
            # control cruzado: columnas escritas por el indicador (.NET TimeZoneInfo) vs regla propia
            if row[ix["trade_date"]] != td.isoformat() or row[ix["segment"]] != seg or row[ix["ib"]] != ("1" if ib else "0"):
                col_mismatch += 1
            if closed:
                invalid += 1
                continue
            gap, ov, pend_gap, pend_ov = pend_gap, pend_ov, False, False
            day = row[ix["day_type"]]
            kinds = ["SESION"] + (["RTH"] if seg == "RTH" else [])
            for k in kinds:
                e = entries.setdefault((td, k), Entry(td, k))
                e.p.add(tk, vol, t, ts)
                e.sources.add(src)
                if day != "DESCONOCIDO":
                    e.day = day
                e.gaps += gap
                e.overlaps += ov
                if k == "RTH" and ib:
                    e.ib.add(tk, vol, t, ts)
    return {"entries": entries, "last_input": last_input, "invalid": invalid, "col_mismatch": col_mismatch,
            "rows": rows, "bad_rows": 0, "last_minute": None}


def build_minutes(path):
    """Desde barras de 1 minuto (_minutos.csv): exacto para perfil/VWAP/POC/VA/IB porque las fronteras son minutos exactos.
    No hay secuencia: no detecta registros perdidos (en el indicador no pueden ocurrir: se calcula en el mismo proceso)."""
    entries = {}
    last_input = None
    last_minute = None
    max_hist = None
    invalid = col_mismatch = rows = bad_rows = 0
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        header = next(r)
        ix = {h: i for i, h in enumerate(header)}
        for row in r:
            if len(row) != len(header):
                continue
            rows += 1
            src = row[ix["fuente"]]
            m = parse_utc(row[ix["minuto_utc"]])
            first_s, last_s = row[ix["primera_utc"]], row[ix["ultima_utc"]]
            first, last = parse_utc(first_s), parse_utc(last_s)
            trades = int(row[ix["operaciones"]])
            pairs = []
            for item in row[ix["perfil"]].split(" "):
                p_s, _, v_s = item.partition(":")
                pairs.append((to_tick(p_s), int(v_s)))
            # coherencia interna de la fila
            ticks = [tk for tk, _ in pairs]
            if (None in ticks or sum(v for _, v in pairs) != int(row[ix["volumen"]]) or max(ticks) != to_tick(row[ix["maximo"]])
                    or min(ticks) != to_tick(row[ix["minimo"]]) or not (m <= first <= last < m + 60 * UNIT) or trades <= 0
                    or any(v <= 0 for _, v in pairs) or ticks != sorted(set(ticks))):
                bad_rows += 1
            last_input = last if last_input is None or last > last_input else last_input
            last_minute = m if last_minute is None or m > last_minute else last_minute
            ov = False
            if src in RT_SOURCES:
                if src != "TRANSITION" and max_hist is not None and first < max_hist:
                    ov = True
            elif max_hist is None or last > max_hist:
                max_hist = last
            td, seg, ib, closed = describe(m)
            if row[ix["trade_date"]] != td.isoformat() or row[ix["segmento"]] != seg or row[ix["ib"]] != ("1" if ib else "0"):
                col_mismatch += 1
            if closed:
                invalid += trades
                continue
            day = row[ix["dia"]]
            for k in ["SESION"] + (["RTH"] if seg == "RTH" else []):
                e = entries.setdefault((td, k), Entry(td, k))
                e.p.add_bulk(pairs, trades, first, first_s, last, last_s)
                e.sources.add(src)
                if day != "DESCONOCIDO":
                    e.day = day
                e.overlaps += ov
                if k == "RTH" and ib:
                    e.ib.add_bulk(pairs, trades, first, first_s, last, last_s)
    return {"entries": entries, "last_input": last_input, "invalid": invalid, "col_mismatch": col_mismatch,
            "rows": rows, "bad_rows": bad_rows, "last_minute": last_minute}


def status(e, last_input, contract_from=None):
    start, end = session_bounds(e.td, e.kind)
    special = e.day in ("FERIADO", "CIERRE_ESPECIAL")
    if special:
        # la hora real de un cierre especial no se conoce: se exige llegar al cierre anticipado más temprano posible
        end = utc_from_ny(datetime.combine(e.td, EARLIEST_SPECIAL_CLOSE))
    reasons = []
    if e.day == "DESCONOCIDO":
        reasons.append("tipo_de_dia_desconocido")
    if e.p.first > start + TOL:
        reasons.append("inicio_tardio")
    if last_input < end:
        reasons.append("captura_termina_antes_del_cierre")
    elif e.p.last < end - TOL:
        reasons.append("fin_temprano")
    if e.gaps:
        reasons.append("registros_perdidos")
    if e.overlaps:
        reasons.append("solapamiento_hist_vivo")
    if contract_from is not None and e.td < contract_from:
        reasons.append("antes_del_rollover")
    if reasons:
        return "INCOMPLETO", reasons
    if special:
        return "ESPECIAL", ["cierre_especial_o_feriado"]
    return "COMPLETO", []


def rows_for(entries, last_input, contract_from=None):
    out = []
    for (td, kind) in sorted(entries, key=lambda k: (k[0], 0 if k[1] == "SESION" else 1)):
        e = entries[(td, kind)]
        st, reasons = status(e, last_input, contract_from)
        lo, hi, va = e.p.value_area()
        ib = kind == "RTH" and e.ib.trades > 0
        out.append({
            "trade_date": td.isoformat(), "perfil": kind, "estado": st, "motivos": "|".join(reasons),
            "fuentes": "+".join(sorted(e.sources)), "dia": e.day, "operaciones": str(e.p.trades), "volumen": str(e.p.total),
            "primera_utc": e.p.first_s, "ultima_utc": e.p.last_s, "maximo": px(e.p.high), "minimo": px(e.p.low),
            "vwap": e.p.sum_pv / e.p.total * TICK, "poc": px(e.p.poc()), "vah": px(hi), "val": px(lo),
            "va_volumen": str(va), "va_pct": va * 100.0 / e.p.total,
            "ibh": px(e.ib.high) if ib else "", "ibl": px(e.ib.low) if ib else "",
        })
    return out


def compare_rows(mine, theirs, keep=None):
    """Compara por (fecha, perfil). keep(clave) decide qué perfiles entran (None = todos). Devuelve (problemas, comparados, omitidos)."""
    problems = []
    tk = {(b["trade_date"], b["perfil"]): b for b in theirs}
    mk = {(a["trade_date"], a["perfil"]): a for a in mine}
    compared = skipped = 0
    for key in sorted(set(tk) | set(mk)):
        a, b = mk.get(key), tk.get(key)
        if keep is not None and not keep(key):
            skipped += 1
            continue
        if a is None or b is None:
            problems.append(f"{key[0]} {key[1]}: perfil solo en {'C#' if a is None else 'Python'}")
            continue
        compared += 1
        name = f"{key[0]} {key[1]}"
        for k, v in a.items():
            if k == "vwap":
                if abs(v - float(b[k])) > 1e-5:
                    problems.append(f"{name}: vwap {v:.6f} != {b[k]}")
            elif k == "va_pct":
                if abs(v - float(b[k])) > 0.006:
                    problems.append(f"{name}: va_pct {v:.2f} != {b[k]}")
            elif v != b[k]:
                problems.append(f"{name}: {k} Python={v} C#={b[k]}")
    return problems, compared, skipped


def main(argv):
    path = compare = report = max_rows = contract_from = None
    minutes = closed_capture = False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--compare":
            compare = argv[i + 1]; i += 2
        elif a == "--max-rows":
            max_rows = int(argv[i + 1]); i += 2
        elif a == "--report":
            report = argv[i + 1]; i += 2
        elif a == "--minutos":
            minutes = True; path = argv[i + 1]; i += 2
        elif a == "--contrato-desde":
            contract_from = date.fromisoformat(argv[i + 1]); i += 2
        elif a == "--cerrada":
            closed_capture = True; i += 1
        elif not a.startswith("--") and path is None:
            path = a; i += 1
        else:
            print("argumento desconocido:", a); return 2
    if path is None:
        print(__doc__); return 2
    lines = []

    def say(s=""):
        lines.append(s)
        print(s)

    res = build_minutes(path) if minutes else build(path, max_rows)
    mine = rows_for(res["entries"], res["last_input"], contract_from)
    say(f"{'Barras de 1 minuto' if minutes else 'Captura'}: {path}")
    say(f"Filas leídas: {res['rows']} | operaciones inválidas/fuera de horario: {res['invalid']} | "
        f"columnas trade_date/segmento/ib distintas de la regla DST propia: {res['col_mismatch']}"
        + (f" | filas internamente incoherentes: {res['bad_rows']}" if minutes else "")
        + (f" | contrato desde {contract_from}" if contract_from else ""))
    for m in mine:
        say(f"{m['trade_date']} {m['perfil']:6} {m['estado']:10} vol={m['volumen']:>8} POC={m['poc']} VAH={m['vah']} VAL={m['val']} "
            f"VWAP={m['vwap']:.2f} rango={m['minimo']}-{m['maximo']} IB={m['ibl']}-{m['ibh']} {m['motivos']}")
    problems = []
    if res["col_mismatch"]:
        problems.append(f"{res['col_mismatch']} filas con trade_date/segmento/ib distintos entre .NET y la regla propia")
    if res["bad_rows"]:
        problems.append(f"{res['bad_rows']} barras de minuto internamente incoherentes")
    if compare:
        with open(compare, newline="", encoding="utf-8") as f:
            theirs = list(csv.DictReader(f))
        keep = None
        if minutes and not closed_capture:
            # Captura abierta: solo sesiones cerradas en ambos archivos (hay una barra posterior y el archivo de niveles es posterior al cierre).
            mtime = from_dt(datetime(1970, 1, 1) + timedelta(seconds=os.path.getmtime(compare)))
            cutoff = min(res["last_minute"] or 0, mtime - 120 * UNIT)
            keep = lambda key: session_bounds(date.fromisoformat(key[0]), key[1])[1] <= cutoff
        p2, compared, skipped = compare_rows(mine, theirs, keep)
        problems += p2
        say(f"Comparación con C# ({compare}): {compared} perfiles comparados"
            + (f", {skipped} omitidos por estar abiertos" if skipped else "") + " -> "
            + ("COINCIDE en todos los campos" if not problems else "DIFERENCIAS"))
    for p in problems[:40]:
        say("  - " + p)
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"amt_levels.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
