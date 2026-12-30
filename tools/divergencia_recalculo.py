"""RECÁLCULO INDEPENDIENTE de DIV-v1 (control de tools/divergencia.py). NO importa divergencia.py ni ningún módulo del proyecto:
lee historia_niveles.csv, los _minutos.csv, los _segundos.csv y los ticks del disco de NinjaTrader con código propio (decodificador
propio del formato .ncd, regla propia de horario de verano de EE. UU., CVD, barras, pivotes, clases y carrera propios) y rehace
cada fila de los días elegidos con semilla fija. SOLO LECTURA.

Elige con la semilla 8 eventos principales por contrato (pivotes de 5 minutos, DIVERGENCIA o CONFIRMACION) y 4 eventos de las
variantes de 1 y 15 minutos; rehace ENTEROS los días de esos eventos (todas las filas de las tres variantes) y los compara campo por
campo con evidencia/divergencia_eventos.csv. También rehace la lista de días de la muestra desde historia_niveles.csv.
Control negativo: la misma cuenta con el CVD tomado al cierre de la barra (en vez de en el segundo del extremo) tiene que cambiar la
clase de algún evento (y, de paso, tiene que dar la columna clase_cvd_cierre del estudio).

Uso: python -I -X utf8 tools/divergencia_recalculo.py --historia evidencia/historia_niveles.csv --eventos evidencia/divergencia_eventos.csv
         [--dir evidencia] [--db <db\\tick>] [--n 8] [--semilla 20261206] [--salida evidencia/divergencia_recalculo.txt] [--todos]
     Con --todos rehace todos los días del estudio en vez de los días de la muestra con semilla (tarda: lee todos los ticks de la RTH).
"""
import bisect
import csv
import os
import random
import struct
import sys
from datetime import date, datetime, timedelta

TICKSZ = 0.25
NET = 10_000_000                       # unidades de 100 ns por segundo (.NET)
RTH0 = 9 * 3600 + 30 * 60
RTH_LEN = 23400                        # 09:30 a 16:00 ET
PIV_END = 6 * 3600                     # 15:30 ET
RACE_END = 6 * 3600 + 25 * 60          # 15:55 ET
EARLY = 2 * 3600                       # 11:30 ET
LAST = "2026-12-04"
CONTRACTS = ("MNQ_MAR26", "MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26")
MONTHS = {"MAR": "03", "JUN": "06", "SEP": "09", "DEC": "12"}
VARS = (("P5", 300, 2), ("P1", 60, 3), ("P15", 900, 2))
FIELDS = ["version", "variante", "fecha", "contrato", "lado", "numero", "u_ticks",
          "h1_barra_ny", "h1_extremo_ny", "h1_precio", "h1_cvd", "h1_cvd_cierre", "h1_delta_5",
          "h2_barra_ny", "h2_extremo_ny", "h2_precio", "h2_cvd", "h2_cvd_cierre", "h2_delta_5",
          "dif_ticks", "dif_u", "clase", "clase_cvd_cierre", "clase_delta_5", "dif_1u", "tramo",
          "t0_ny", "p0", "revierte_en", "continua_en", "desenlace", "fin_ny", "segundos_hasta_desenlace"]


def lower_priority():
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00004000)
    except Exception:
        pass


def q(x):
    return int(round(float(x) / TICKSZ))


def clock(s):
    s += RTH0
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def price(t):
    return f"{t * TICKSZ:.2f}"


# ---------------------------------------------------------------- hora
def dst_on(d):
    m = date(d.year, 3, 1)
    start = m + timedelta(days=(6 - m.weekday()) % 7 + 7)          # segundo domingo de marzo
    n = date(d.year, 11, 1)
    stop = n + timedelta(days=(6 - n.weekday()) % 7)                 # primer domingo de noviembre
    return start <= d < stop


def nt_open(d):
    """09:30 ET de la fecha d en hora de NinjaTrader (Argentina, UTC-3 fija), en unidades de 100 ns desde 0001-01-01."""
    utc = datetime(d.year, d.month, d.day, 9, 30) + timedelta(hours=4 if dst_on(d) else 5)
    art = utc - timedelta(hours=3)
    x = art - datetime(1, 1, 1)
    return (x.days * 86400 + x.seconds) * NET


# ---------------------------------------------------------------- ticks (decodificador propio)
def decode(path):
    with open(path, "rb") as f:
        raw = f.read()
    ver, = struct.unpack("<i", raw[:4])
    tsz, p0 = struct.unpack("<dd", raw[4:20])
    t, = struct.unpack("<q", raw[20:28])
    if ver != 1 or abs(tsz - TICKSZ) > 1e-12:
        raise ValueError(f"{path}: cabecera inesperada")
    p = int(round(p0 / tsz))
    out, i, n = [], 28, len(raw)
    while i < n:
        a, b = raw[i], raw[i + 1]
        i += 2
        tc = a & 7
        if tc == 2:
            t += int.from_bytes(raw[i:i + 2], "big"); i += 2
        elif tc == 3:
            t += int.from_bytes(raw[i:i + 4], "big"); i += 4
        elif tc == 5:
            t += raw[i] * NET; i += 1
        elif tc != 0:
            raise ValueError(f"{path}: código de hora {tc}")
        pc = a >> 6
        if pc == 1:
            p += (b & 31) - 16
        elif pc == 2:
            p += raw[i] - 128; i += 1
        elif pc == 3:
            p += int.from_bytes(raw[i:i + 4], "big") - 2 ** 31; i += 4
        qc = (a >> 3) & 7
        if qc <= 5:
            w = qc // 2 + 1
            bid, ask = (p - w, p) if qc % 2 else (p, p + w)
        elif qc == 6:
            bid, ask = p - (raw[i] >> 4), p + (raw[i] & 15); i += 1
        else:
            bid, ask = p - raw[i], p + raw[i + 1]; i += 2
        vc = b >> 5
        if vc == 1:
            v = raw[i]; i += 1
        elif vc == 5:
            v = int.from_bytes(raw[i:i + 2], "big"); i += 2
        elif vc == 2:
            v = raw[i] * 100; i += 1
        else:
            raise ValueError(f"{path}: código de volumen {vc}")
        out.append((t, p, v, bid, ask))
    return out


def day_ticks(db, folder, d):
    """CVD por segundo (compras - ventas; lado por la cotización asociada) y barras de 1 segundo desde los ticks de la RTH."""
    base = nt_open(d)
    end = base + RTH_LEN * NET
    net = [0] * RTH_LEN
    sec = {}
    h = datetime(1, 1, 1) + timedelta(microseconds=base // 10)
    h = h.replace(minute=0, second=0, microsecond=0)
    stop = datetime(1, 1, 1) + timedelta(microseconds=end // 10)
    while h < stop:
        path = os.path.join(db, folder, (h + timedelta(hours=1)).strftime("%Y%m%d%H00") + ".Last.ncd")
        for t, p, v, bid, ask in decode(path):
            if t < base or t >= end:
                continue
            s = (t - base) // NET
            if bid < ask:
                if p >= ask:
                    net[s] += v
                elif p <= bid:
                    net[s] -= v
            x = sec.get(s)
            if x is None:
                sec[s] = [p, p, p, p, v, 1]
            else:
                x[1], x[2], x[3], x[4], x[5] = max(x[1], p), min(x[2], p), p, x[4] + v, x[5] + 1
        h += timedelta(hours=1)
    return net, sec


# ---------------------------------------------------------------- archivos de la historia
def stream_days(path, wanted):
    """(fecha, {segundo: [o, h, l, c, volumen, operaciones]}) de cada fecha pedida, en orden de archivo."""
    cur_d, cur = None, None
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        head = next(r)
        ix = {k: i for i, k in enumerate(head)}
        for row in r:
            d = row[ix["trade_date"]]
            if d != cur_d:
                if cur_d in wanted:
                    yield cur_d, cur
                cur_d, cur = d, {}
            if d not in wanted:
                continue
            ny = row[ix["ny"]]
            s = int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - RTH0
            o, hh, ll, c = (q(row[ix[k]]) for k in ("apertura", "maximo", "minimo", "cierre"))
            v, n = int(row[ix["volumen"]]), int(row[ix["operaciones"]])
            x = cur.get(s)
            if x is None:
                cur[s] = [o, hh, ll, c, v, n]
            else:
                x[1], x[2], x[3], x[4], x[5] = max(x[1], hh), min(x[2], ll), c, x[4] + v, x[5] + n
    if cur_d in wanted:
        yield cur_d, cur


def rth_units(path, dates):
    """{fecha: U} = mediana de (máximo - mínimo) de las barras de 1 minuto RTH de cada fecha (filas del mismo minuto fusionadas)."""
    m = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            x = m.get(row["trade_date"])
            if x is None or row["segmento"] != "RTH":
                continue
            k = row["ny"][:16]
            hh, ll = q(row["maximo"]), q(row["minimo"])
            x[k] = (max(x[k][0], hh), min(x[k][1], ll)) if k in x else (hh, ll)
    out = {}
    for d, x in m.items():
        r = sorted(a - b for a, b in x.values())
        n = len(r)
        out[d] = (r[n // 2] if n % 2 else (r[n // 2 - 1] + r[n // 2]) / 2) if n else None
    return out


def prev_business_day(d):
    d -= timedelta(days=1)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return d


# ---------------------------------------------------------------- recálculo de un día
def day_rows(d, contract, S, net, u, cvd_at_close=False):
    """Filas del día (las tres variantes) con el formato de divergencia_eventos.csv."""
    order = sorted(S)
    cum, x = [], 0
    for v in net:
        x += v
        cum.append(x)
    out = []
    for name, bs, k in VARS:
        nb = PIV_END // bs
        bars = [None] * nb
        for s in order:
            if s >= PIV_END:
                break
            i = s // bs
            o, hh, ll, c = S[s][:4]
            if bars[i] is None:
                bars[i] = [hh, s, ll, s]
            else:
                if hh > bars[i][0]:
                    bars[i][0], bars[i][1] = hh, s
                if ll < bars[i][2]:
                    bars[i][2], bars[i][3] = ll, s
        piv = {1: [], -1: []}
        for i in range(k, nb - k):
            around = [bars[j] for j in range(i - k, i + k + 1) if j != i]
            if bars[i] is None or None in around:
                continue
            if all(bars[i][0] > a[0] for a in around):
                piv[1].append(i)
            if all(bars[i][2] < a[2] for a in around):
                piv[-1].append(i)
        for side in (1, -1):
            prev = None
            for num, i in enumerate(piv[side], 1):
                ext_s = bars[i][1] if side > 0 else bars[i][3]
                close_s = (i + 1) * bs - 1
                lo5 = max(0, (i - 4) * bs)
                me = dict(i=i, px=bars[i][0] if side > 0 else bars[i][2], ext=ext_s,
                          cvd=cum[close_s] if cvd_at_close else cum[ext_s], close=cum[close_s],
                          d5=cum[close_s] - (cum[lo5 - 1] if lo5 > 0 else 0))
                t0 = (i + k + 1) * bs

                def kind(a, b):
                    if side * (me["px"] - prev["px"]) <= 0:
                        return "NO_NUEVO"
                    return "DIVERGENCIA" if side * (b - a) < 0 else "CONFIRMACION"

                if prev is None:
                    cl = clc = cl5 = "SIN_H1"
                    dif = ""
                else:
                    cl, clc, cl5 = kind(prev["cvd"], me["cvd"]), kind(prev["close"], me["close"]), kind(prev["d5"], me["d5"])
                    dif = side * (me["px"] - prev["px"])
                j0 = bisect.bisect_left(order, t0)          # primer segundo >= t0
                p0 = S[order[j0 - 1]][3]
                rev, cont = p0 - side * 2.0 * u, p0 + side * 2.0 * u
                res, at = "SIN_RESOLVER", None
                for s in order[j0:]:
                    if s >= min(t0 + 3600, RACE_END):
                        break
                    hh, ll = S[s][1], S[s][2]
                    r_ = (ll <= rev) if side > 0 else (hh >= rev)
                    c_ = (hh >= cont) if side > 0 else (ll <= cont)
                    if r_ or c_:
                        res, at = ("AMBIGUO" if r_ and c_ else ("REVIERTE" if r_ else "CONTINUA")), s
                        break
                h1 = [clock(prev["i"] * bs), clock(prev["ext"]), price(prev["px"]), str(prev["cvd"]), str(prev["close"]), str(prev["d5"])] if prev else [""] * 6
                row = (["DIV-v1", name, d, contract, "MAXIMO" if side > 0 else "MINIMO", str(num), f"{u:g}"] + h1
                       + [clock(i * bs), clock(ext_s), price(me["px"]), str(me["cvd"]), str(me["close"]), str(me["d5"]),
                          str(dif), f"{dif / u:.3f}" if dif != "" else "", cl, clc, cl5,
                          ("SI" if dif >= u else "NO") if dif != "" else "", "PRIMERAS_2H" if t0 < EARLY else "RESTO",
                          f"{d} {clock(t0)}", price(p0), f"{rev * TICKSZ:.2f}", f"{cont * TICKSZ:.2f}", res,
                          f"{d} {clock(at)}" if at is not None else "", str(at - t0) if at is not None else ""])
                out.append(dict(zip(FIELDS, row)))
                prev = me
    return out


def main(argv):
    lower_priority()
    arg = lambda k, dflt=None: argv[argv.index(k) + 1] if k in argv else dflt
    hist_path, ev_path = arg("--historia"), arg("--eventos")
    ev_dir = arg("--dir", os.path.dirname(hist_path))
    db = arg("--db", os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db", "tick"))
    n_per, seed = int(arg("--n", "8")), int(arg("--semilla", "20261206"))
    out_path = arg("--salida")
    every = "--todos" in argv
    with open(hist_path, newline="", encoding="utf-8") as f:
        hist = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    with open(ev_path, newline="", encoding="utf-8") as f:
        evs = list(csv.DictReader(f))
    lines = []
    say = lambda s="": (print(s, flush=True), lines.append(s))
    say(f"RECÁLCULO INDEPENDIENTE DE DIV-v1   divergencia_recalculo.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Sin importar divergencia.py ni módulos del proyecto: decodificador de ticks, horario de verano, CVD, barras, pivotes, clases y carrera propios.")
    # 1) días de la muestra, rehechos desde historia_niveles.csv
    expected = []
    for d, r in sorted(hist.items()):
        if r["estado"] != "COMPLETO" or not r.get("segundos") or r.get("contrato") not in CONTRACTS or d > LAST:
            continue
        p = hist.get(prev_business_day(date.fromisoformat(d)).isoformat())
        if p is not None and p["estado"] == "COMPLETO" and p.get("contrato") == r["contrato"]:
            expected.append(d)
    in_csv = sorted({e["fecha"] for e in evs})
    say(f"1) Días evaluables rehechos desde la historia: {len(expected)} | días con filas en divergencia_eventos.csv: {len(in_csv)} | "
        f"solo en la historia: {sorted(set(expected) - set(in_csv)) or 'ninguno'} | solo en el CSV: {sorted(set(in_csv) - set(expected)) or 'ninguno'}")
    # 2) muestra con semilla
    rng = random.Random(seed)
    pick = []
    for c in CONTRACTS:
        pool = sorted((e for e in evs if e["contrato"] == c and e["variante"] == "P5" and e["clase"] in ("DIVERGENCIA", "CONFIRMACION")),
                      key=lambda e: (e["fecha"], e["lado"], int(e["numero"])))
        pick += rng.sample(pool, min(n_per, len(pool)))
    sec_pool = sorted((e for e in evs if e["variante"] in ("P1", "P15") and e["clase"] in ("DIVERGENCIA", "CONFIRMACION")),
                      key=lambda e: (e["variante"], e["fecha"], e["lado"], int(e["numero"])))
    pick += rng.sample(sec_pool, min(4, len(sec_pool)))
    days = sorted(set(in_csv) if every else {e["fecha"] for e in pick})
    say(("TODOS los días del estudio. " if every else "") + f"Semilla {seed}: {len(pick)} eventos elegidos ({n_per} principales por contrato y 4 de las variantes "
        f"de 1 y 15 minutos) en {len({e['fecha'] for e in pick})} días; se rehacen enteros {len(days)} días.")
    key = lambda e: (e["variante"], e["fecha"], e["lado"], e["numero"])
    csv_rows = {key(e): e for e in evs if e["fecha"] in set(days)}
    mine, neg = {}, {}
    sec_same = sec_tot = day_ok = 0
    by_file, by_min = {}, {}
    for d in days:
        by_file.setdefault(hist[d]["segundos"], set()).add(d)
        p = prev_business_day(date.fromisoformat(d)).isoformat()
        by_min.setdefault(hist[p]["minutos"], set()).add(p)
    units = {}
    for name in sorted(by_min):
        units.update(rth_units(os.path.join(ev_dir, name), by_min[name]))
    for name in sorted(by_file):
        for d, S in stream_days(os.path.join(ev_dir, name), by_file[name]):
            r = hist[d]
            u = units[prev_business_day(date.fromisoformat(d)).isoformat()]
            folder = f"MNQ {MONTHS[r['contrato'][4:7]]}-{r['contrato'][7:]}"
            net, tsec = day_ticks(db, folder, date.fromisoformat(d))
            S = {s: v for s, v in S.items() if 0 <= s < RTH_LEN}
            keys = set(S) | set(tsec)
            same = sum(1 for s in keys if S.get(s) == tsec.get(s))
            sec_tot += len(keys)
            sec_same += same
            day_ok += same == len(keys)
            for x in day_rows(d, r["contrato"], S, net, u):
                mine[key(x)] = x
            for x in day_rows(d, r["contrato"], S, net, u, cvd_at_close=True):
                neg[key(x)] = x
            print(f"   {d} listo", flush=True)
    # 3) comparación
    only_csv = sorted(set(csv_rows) - set(mine))
    only_mine = sorted(set(mine) - set(csv_rows))
    both = sorted(set(csv_rows) & set(mine))
    same_rows = sum(1 for k in both if all(csv_rows[k][f] == mine[k][f] for f in FIELDS))
    same_f = sum(sum(1 for f in FIELDS if csv_rows[k][f] == mine[k][f]) for k in both)
    say(f"2) Segundos de la RTH armados con los ticks (decodificador propio) iguales al _segundos.csv: {sec_same:,} de {sec_tot:,} "
        f"({day_ok} de {len(days)} días completos iguales)")
    say(f"3) Filas de esos días (tres variantes): CSV {len(csv_rows)} | recálculo {len(mine)} | solo en el CSV {len(only_csv)} | solo en el recálculo "
        f"{len(only_mine)} | iguales en los {len(FIELDS)} campos: {same_rows} de {len(both)} (campos iguales {same_f:,} de {len(both) * len(FIELDS):,})")
    bad = [k for k in both if any(csv_rows[k][f] != mine[k][f] for f in FIELDS)]
    for k in bad[:20]:
        say(f"      DISTINTA {k}: " + ", ".join(f"{f} {csv_rows[k][f]!r} vs {mine[k][f]!r}" for f in FIELDS if csv_rows[k][f] != mine[k][f]))
    pk = [key(e) for e in pick]
    p_same = sum(1 for k in pk if k in mine and all(csv_rows[k][f] == mine[k][f] for f in FIELDS))
    say(f"4) Eventos elegidos con la semilla: {p_same} de {len(pk)} iguales en los {len(FIELDS)} campos")
    for e in sorted(pick, key=key):
        k = key(e)
        m = mine.get(k, {})
        say(f"   {e['variante']:3} {e['fecha']} {e['contrato'][4:]} {e['lado']:6} n{e['numero']:>2}  H1 {e['h1_extremo_ny']} {e['h1_precio']} CVD {e['h1_cvd']:>6} | "
            f"H2 {e['h2_extremo_ny']} {e['h2_precio']} CVD {e['h2_cvd']:>6} | {e['clase']:12} t0 {e['t0_ny'][11:]} p0 {e['p0']} {e['desenlace']:12} "
            f"| {'IGUAL' if m and all(e[f] == m[f] for f in FIELDS) else 'DISTINTO'}")
    # 5) control negativo
    ev_keys = [k for k in both if csv_rows[k]["clase"] in ("DIVERGENCIA", "CONFIRMACION")]
    changed = sum(1 for k in ev_keys if neg[k]["clase"] != csv_rows[k]["clase"])
    as_close = sum(1 for k in ev_keys if neg[k]["clase"] == csv_rows[k]["clase_cvd_cierre"])
    say(f"5) Control negativo (CVD al cierre de la barra en vez del segundo del extremo): cambia la clase en {changed} de {len(ev_keys)} eventos "
        f"(tiene que ser > 0) | y da la columna clase_cvd_cierre del estudio en {as_close} de {len(ev_keys)}")
    ok = (not only_csv and not only_mine and same_rows == len(both) and p_same == len(pk) and sec_same == sec_tot and changed > 0
          and as_close == len(ev_keys) and set(expected) >= set(in_csv))
    say("Resultado: " + ("COINCIDEN" if ok else "DIFERENCIAS"))
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
