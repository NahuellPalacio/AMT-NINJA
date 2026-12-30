"""RECÁLCULO INDEPENDIENTE de CONF-v1 (control de tools/confirmacion.py). NO importa confirmacion.py ni ningún módulo del proyecto:
lee historia_niveles.csv, los _minutos.csv, los _segundos.csv y los ticks del disco de NinjaTrader con código propio (decodificador
propio del formato .ncd según la descripción de ncd_ticks.py, regla propia de horario de verano de EE. UU., agrupación propia de
órdenes BIG-v0.2) y rehace cada clasificación de los eventos elegidos con semilla fija. SOLO LECTURA.

Compara campo por campo con evidencia/confirmacion_eventos.csv. Control negativo: la misma cuenta con una regla alterada a
propósito (ventana que también incluye el segundo t1) tiene que dar diferencias.

Uso: python -I -X utf8 tools/confirmacion_recalculo.py --historia evidencia/historia_niveles.csv --eventos evidencia/confirmacion_eventos.csv
         [--dir evidencia] [--db <db\\tick>] [--n 8] [--semilla 20261203] [--salida evidencia/confirmacion_recalculo.txt]
     Con --todos recalcula los 202 eventos principales enteros en vez de la muestra con semilla.
"""
import csv
import os
import random
import struct
import sys
from datetime import date, datetime, timedelta

TICKSZ = 0.25
NET = 10_000_000                       # unidades de 100 ns por segundo (.NET)
PAUSE = 50 * 10_000                    # 50 ms
RTH0 = 9 * 3600 + 30 * 60
TOUCH_END, RACE_END = 6 * 3600, 6 * 3600 + 25 * 60          # 15:30 y 15:55 ET, en segundos desde las 09:30
MONTHS = {"MAR": "03", "JUN": "06", "SEP": "09", "DEC": "12"}


def q(x):
    return int(round(float(x) / TICKSZ))


# ---------------------------------------------------------------- hora
def second_sunday_march(y):
    d = date(y, 3, 1)
    return d + timedelta(days=(6 - d.weekday()) % 7 + 7)


def first_sunday_november(y):
    d = date(y, 11, 1)
    return d + timedelta(days=(6 - d.weekday()) % 7)


def ny_utc_offset(d):
    """Desfase de Nueva York a las 09:30 de la fecha d (el cambio de hora es a las 02:00, nunca en la sesión regular)."""
    return -4 if second_sunday_march(d.year) <= d < first_sunday_november(d.year) else -5


def nt_units(dt_art):
    """Hora de NinjaTrader (Argentina, UTC-3 fija) -> unidades de 100 ns desde 0001-01-01."""
    delta = dt_art - datetime(1, 1, 1)
    return (delta.days * 86400 + delta.seconds) * NET + delta.microseconds * 10


def base_0930(d):
    """09:30 ET de la fecha d en hora de NinjaTrader (unidades de 100 ns)."""
    utc = datetime(d.year, d.month, d.day, 9, 30) - timedelta(hours=ny_utc_offset(d))
    return nt_units(utc - timedelta(hours=3))


def art_of(units):
    return datetime(1, 1, 1) + timedelta(microseconds=units // 10)


# ---------------------------------------------------------------- ticks del disco (decodificador propio)
def decode(path):
    with open(path, "rb") as f:
        raw = f.read()
    version, = struct.unpack("<i", raw[0:4])
    tick, first_px = struct.unpack("<dd", raw[4:20])
    t, = struct.unpack("<q", raw[20:28])
    if version != 1 or abs(tick - TICKSZ) > 1e-12:
        raise ValueError(f"{path}: cabecera inesperada")
    p = int(round(first_px / tick))
    out, i, n = [], 28, len(raw)
    big = lambda a, b: int.from_bytes(raw[a:b], "big")
    while i < n:
        m1, m2 = raw[i], raw[i + 1]
        i += 2
        tc = m1 & 7
        if tc == 2:
            t += big(i, i + 2); i += 2
        elif tc == 3:
            t += big(i, i + 4); i += 4
        elif tc == 5:
            t += raw[i] * NET; i += 1
        elif tc != 0:
            raise ValueError(f"{path}: código de hora {tc} no aceptado")
        pc = m1 >> 6
        if pc == 1:
            p += (m2 & 31) - 16
        elif pc == 2:
            p += raw[i] - 128; i += 1
        elif pc == 3:
            p += big(i, i + 4) - 2 ** 31; i += 4
        qc = (m1 >> 3) & 7
        if qc <= 5:
            w = qc // 2 + 1
            bid, ask = (p - w, p) if qc % 2 else (p, p + w)
        elif qc == 6:
            bid, ask = p - (raw[i] >> 4), p + (raw[i] & 15); i += 1
        else:
            bid, ask = p - raw[i], p + raw[i + 1]; i += 2
        vc = m2 >> 5
        if vc == 1:
            v = raw[i]; i += 1
        elif vc == 5:
            v = big(i, i + 2); i += 2
        elif vc == 2:
            v = raw[i] * 100; i += 1
        else:
            raise ValueError(f"{path}: código de volumen {vc} no aceptado")
        out.append((t, p, v, bid, ask))
    return out


class Disk:
    def __init__(self, root):
        self.root, self.cache = root, {}

    def ticks(self, folder, start, end):
        out = []
        h = art_of(start).replace(minute=0, second=0, microsecond=0)
        while h < art_of(end):
            name = (h + timedelta(hours=1)).strftime("%Y%m%d%H00") + ".Last.ncd"
            path = os.path.join(self.root, folder, name)
            if path not in self.cache:
                if len(self.cache) > 6:
                    self.cache.clear()
                self.cache[path] = decode(path)
            out += [r for r in self.cache[path] if start <= r[0] < end]
            h += timedelta(hours=1)
        return out


def side(p, b, a):
    if b >= a:
        return 0
    return 1 if p >= a else (-1 if p <= b else 0)


def groups_of(ticks):
    """[(inicio, lado, contratos)]: eventos seguidos del mismo lado, cada uno a <= 50 ms del anterior."""
    out, cur, last_t, last_s = [], None, None, None
    for t, p, v, b, a in ticks:
        s = side(p, b, a)
        if cur is None or s != last_s or abs(t - last_t) > PAUSE:
            cur = [t, s, 0]
            out.append(cur)
        cur[2] += v
        last_t, last_s = t, s
    return out


# ---------------------------------------------------------------- archivos de la historia
def read_rows(path, keep):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        head = next(r)
        ix = {k: i for i, k in enumerate(head)}
        for row in r:
            if len(row) == len(head) and keep(row, ix):
                yield row, ix


def seconds_of_days(path, days):
    out = {d: {} for d in days}
    for row, ix in read_rows(path, lambda row, ix: row[ix["trade_date"]] in days):
        ny = row[ix["ny"]]
        s = int(ny[11:13]) * 3600 + int(ny[14:16]) * 60 + int(ny[17:19]) - RTH0
        o, h, l, c = (q(row[ix[k]]) for k in ("apertura", "maximo", "minimo", "cierre"))
        v, n = int(row[ix["volumen"]]), int(row[ix["operaciones"]])
        x = out[row[ix["trade_date"]]].get(s)
        if x is None:
            out[row[ix["trade_date"]]][s] = [o, h, l, c, v, n]
        else:
            x[1], x[2], x[3], x[4], x[5] = max(x[1], h), min(x[2], l), c, x[4] + v, x[5] + n
    return out


def minutes_of_days(path, days):
    """{fecha: {'HH:MM' ny: [segmento, o, h, l, c]}} (filas del mismo minuto fusionadas en orden de archivo)."""
    out = {d: {} for d in days}
    for row, ix in read_rows(path, lambda row, ix: row[ix["trade_date"]] in days):
        k = row[ix["ny"]][:16]
        o, h, l, c = (q(row[ix[x]]) for x in ("apertura", "maximo", "minimo", "cierre"))
        m = out[row[ix["trade_date"]]].get(k)
        if m is None:
            out[row[ix["trade_date"]]][k] = [row[ix["segmento"]], o, h, l, c]
        else:
            m[2], m[3], m[4] = max(m[2], h), min(m[3], l), c
    return out


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def prev_business_day(d):
    d -= timedelta(days=1)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return d


# ---------------------------------------------------------------- recálculo de un evento
def recompute(ev, hist, secs, mins, disk, db_rel, inclusive=False):
    d = date.fromisoformat(ev["fecha"])
    p = prev_business_day(d).isoformat()
    row, prow = hist[ev["fecha"]], hist[p]
    assert prow["estado"] == "COMPLETO" and prow["contrato"] == row["contrato"]
    name = ev["nivel"]
    day_m = mins[ev["fecha"]]
    if name in ("MAX_NOCHE", "MIN_NOCHE"):
        night = [(k, m) for k, m in day_m.items() if m[0] != "RTH" and k < f"{ev['fecha']} 09:30"]
        level = max(m[2] for _, m in night) if name == "MAX_NOCHE" else min(m[3] for _, m in night)
    else:
        level = q(prow[{"VAH": "vah", "VAL": "val", "POC": "poc", "MAX_AYER": "maximo", "MIN_AYER": "minimo"}[name]])
    u = median([m[2] - m[3] for m in mins[p].values() if m[0] == "RTH"])
    S = secs[ev["fecha"]]
    order = sorted(S)
    first = S[order[0]]
    if first[0] != level:
        d_dir = 1 if first[0] > level else -1
    else:
        pre = max((k for k, m in day_m.items() if m[0] != "RTH" and k < f"{ev['fecha']} 09:30"))
        d_dir = 1 if day_m[pre][4] > level else -1
    t0 = next(s for s in order if s < TOUCH_END and ((S[s][2] <= level) if d_dir > 0 else (S[s][1] >= level)))
    w = int(ev["ventana_s"])
    t1 = t0 + w
    p1 = S[max(s for s in order if t0 <= s < t1)][3]
    up, dn = p1 + d_dir * 2 * u, p1 - d_dir * 2 * u
    res, at = "SIN_RESOLVER", None
    for s in order:
        if s < t1:
            continue
        if s >= min(t1 + 3600, RACE_END):
            break
        hi, lo = S[s][1], S[s][2]
        rej = hi >= up if d_dir > 0 else lo <= up
        thr = lo <= dn if d_dir > 0 else hi >= dn
        if rej or thr:
            res, at = ("AMBIGUO" if rej and thr else ("RECHAZA" if rej else "ATRAVIESA")), s
            break
    base = base_0930(d)
    T0, T1 = base + t0 * NET, base + (t1 + (1 if inclusive else 0)) * NET
    after = 600
    while True:
        tk = disk.ticks(db_rel, T0 - 60 * NET, T1 + after * NET)
        gs = groups_of(tk)
        if gs and T0 <= gs[-1][0] < T1 and after < 20000:
            after *= 4
            continue
        break
    win = [r for r in tk if T0 <= r[0] < T1]
    buys = sum(r[2] for r in win if side(r[1], r[3], r[4]) == 1)
    sells = sum(r[2] for r in win if side(r[1], r[3], r[4]) == -1)
    none = sum(r[2] for r in win if side(r[1], r[3], r[4]) == 0)
    # control: segundos armados con los ticks de la ventana contra el _segundos.csv
    mine = {}
    for t, px, v, b, a in win:
        s = (t - base) // NET
        x = mine.get(s)
        if x is None:
            mine[s] = [px, px, px, px, v, 1]
        else:
            x[1], x[2], x[3], x[4], x[5] = max(x[1], px), min(x[2], px), px, x[4] + v, x[5] + 1
    known = {s: S[s] for s in order if t0 <= s < t1 + (1 if inclusive else 0)}
    out = dict(precio_nivel=f"{level * TICKSZ:.2f}", llegada="DESDE_ARRIBA" if d_dir > 0 else "DESDE_ABAJO",
               t0_ny=f"{ev['fecha']} {(RTH0 + t0) // 3600:02d}:{(RTH0 + t0) % 3600 // 60:02d}:{(RTH0 + t0) % 60:02d}",
               p1=f"{p1 * TICKSZ:.2f}", u_ticks=f"{u:g}", compras=str(buys), ventas=str(sells), sin_lado=str(none))

    def cls(thr_):
        sel = [g for g in gs if T0 <= g[0] < T1 and g[2] >= thr_]
        a_, b_ = sum(g[2] for g in sel if g[1] == 1), sum(g[2] for g in sel if g[1] == -1)
        x = d_dir * (a_ - b_)
        f1 = "SIN_ORDEN" if not sel else ("A_FAVOR" if x > 0 else ("EN_CONTRA" if x < 0 else "MIXTA"))
        return str(len(sel)), str(a_), str(b_), f1

    out["ordenes_200"], out["ask_200"], out["bid_200"], out["f1"] = cls(200)
    out["ordenes_100"], out["ask_100"], out["bid_100"], out["f1_100"] = cls(100)
    net, tot = d_dir * (buys - sells), buys + sells
    out["f2"] = "PAREJO" if tot == 0 else ("A_FAVOR" if 10 * net >= tot else ("EN_CONTRA" if 10 * net <= -tot else "PAREJO"))
    out["p"] = "ORIGEN" if d_dir * (p1 - level) >= 0 else "OTRO_LADO"
    out["f3"] = "ABSORCION" if out["f2"] == "EN_CONTRA" and out["p"] == "ORIGEN" else "NO"
    out["desenlace"] = res
    out["segundos_hasta_desenlace"] = str(at - t1) if at is not None else ""
    return out, mine == known, len(known)


def main(argv):
    arg = lambda k, dflt=None: argv[argv.index(k) + 1] if k in argv else dflt
    hist_path, ev_path = arg("--historia"), arg("--eventos")
    ev_dir = arg("--dir", os.path.dirname(hist_path))
    db = arg("--db", os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db", "tick"))
    n_per, seed = int(arg("--n", "8")), int(arg("--semilla", "20261203"))
    out_path = arg("--salida")
    with open(hist_path, newline="", encoding="utf-8") as f:
        hist = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    with open(ev_path, newline="", encoding="utf-8") as f:
        evs = list(csv.DictReader(f))
    rng = random.Random(seed)
    pick = []
    every = "--todos" in argv          # todos los eventos principales (VAH/VAL/POC, 60 s), sin sorteo
    for c in ("MNQ_JUN26", "MNQ_SEP26", "MNQ_DEC26"):
        pool = sorted((e for e in evs if e["contrato"] == c and e["conjunto"] == "PERFIL" and e["ventana_s"] == "60" and e["estado_ticks"] == "VERIFICADO"),
                      key=lambda e: (e["fecha"], e["nivel"]))
        pick += pool if every else rng.sample(pool, n_per)
    if not every:
        sec_pool = sorted((e for e in evs if e["estado_ticks"] == "VERIFICADO" and (e["conjunto"] == "NO_PERFIL" or e["ventana_s"] != "60")),
                          key=lambda e: (e["fecha"], e["nivel"], int(e["ventana_s"])))
        pick += rng.sample(sec_pool, 8)
    days = {e["fecha"] for e in pick}
    prevs = {prev_business_day(date.fromisoformat(d)).isoformat() for d in days}
    secs, mins = {}, {}
    for name in sorted({hist[d]["segundos"] for d in days}):
        secs.update(seconds_of_days(os.path.join(ev_dir, name), {d for d in days if hist[d]["segundos"] == name}))
    for name in sorted({hist[d]["minutos"] for d in days | prevs}):
        mins.update(minutes_of_days(os.path.join(ev_dir, name), {d for d in days | prevs if hist[d]["minutos"] == name}))
    disk = Disk(db)
    fields = ["precio_nivel", "llegada", "t0_ny", "p1", "u_ticks", "compras", "ventas", "sin_lado", "ordenes_200", "ask_200", "bid_200", "f1",
              "ordenes_100", "ask_100", "bid_100", "f1_100", "f2", "p", "f3", "desenlace", "segundos_hasta_desenlace"]
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"RECÁLCULO INDEPENDIENTE DE CONF-v1   confirmacion_recalculo.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Sin importar confirmacion.py ni módulos del proyecto. " + ("TODOS los eventos principales (VAH/VAL/POC, 60 s), sin sorteo." if every else
        f"Semilla {seed}: {n_per} eventos principales por contrato (VAH/VAL/POC, 60 s) y 8 secundarios."))
    same_ev = same_f = tot_f = sec_ok = 0
    neg_diff = 0
    for e in sorted(pick, key=lambda e: (e["fecha"], e["nivel"], int(e["ventana_s"]))):
        folder = f"MNQ {MONTHS[hist[e['fecha']]['contrato'][4:7]]}-{hist[e['fecha']]['contrato'][7:]}"
        got, sok, nsec = recompute(e, hist, secs, mins, disk, folder)
        diff = [k for k in fields if got[k] != e[k]]
        tot_f += len(fields)
        same_f += len(fields) - len(diff)
        same_ev += not diff
        sec_ok += sok
        alt, _, _ = recompute(e, hist, secs, mins, disk, folder, inclusive=True)
        nd = [k for k in ("compras", "ventas", "sin_lado", "ordenes_200", "f1", "f2", "f3") if alt[k] != e[k]]
        neg_diff += bool(nd)
        say(f"   {e['fecha']} {e['contrato'][4:]} {e['nivel']:9} {e['ventana_s']:>3} s  t0 {got['t0_ny'][11:]}  p1 {got['p1']}  compras {got['compras']:>6} ventas {got['ventas']:>6}  "
            f"F1 {got['f1']:9} F2 {got['f2']:9} P {got['p']:9} F3 {got['f3']:9} {got['desenlace']:12}"
            f" | {'IGUAL' if not diff else 'DISTINTO: ' + ', '.join(f'{k} {e[k]!r} vs {got[k]!r}' for k in diff)}"
            f" | segundos de la ventana = _segundos.csv: {'sí' if sok else 'NO'} ({nsec})"
            f" | control negativo: {'cambia ' + ','.join(nd) if nd else 'no cambia'}")
    say(f"Eventos recalculados: {len(pick)} | iguales en los {len(fields)} campos: {same_ev} | campos iguales {same_f} de {tot_f} | "
        f"segundos de la ventana iguales al _segundos.csv: {sec_ok} de {len(pick)}")
    say(f"Control negativo (la ventana también toma el segundo t1): {neg_diff} de {len(pick)} eventos cambian algún campo del flujo (tiene que ser > 0)")
    ok = same_ev == len(pick) and sec_ok == len(pick) and neg_diff > 0
    say("Resultado: " + ("COINCIDEN" if ok else "DIFERENCIAS"))
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
