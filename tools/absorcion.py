"""Absorción en un nivel (regla ABS-v1 = señal «A en un nivel» de la ficha FLUJO-v1). Contraparte independiente, en Python, de
src/AbsorcionCore.cs, que es lo que marca el indicador MNQAbsorcion.

NO ES UNA VENTAJA: en la muestra que la eligió dio +0,195 R y en 108 sesiones nuevas -0,099 R (FLUJO-v1, 22/12/2026: NO SE
CONFIRMA). Este programa solo comprueba que el indicador marca lo que dice la ficha.

Regla (compradora; la vendedora es el espejo): velas de 1 minuto de reloj desde las 09:30 de Nueva York con los ticks de la sesión
regular; la vela cierra entre las 09:51 y las 15:30 y tiene 20 velas con datos antes; mínimo por debajo del de las 10 velas
anteriores; rango >= 12 ticks; cierre en la mitad de arriba; venta neta agresiva en el tercio de abajo >= max(2 x mediana de
|delta| de las 20 velas anteriores, 30). «En un nivel» = el mínimo a 0,5 U o menos de máximo / mínimo / VAH / VAL / POC de la
sesión regular del día hábil anterior, máximo / mínimo de la noche, máximo / mínimo del día antes de la vela o VWAP de la sesión
regular antes de la vela. U = mediana del rango de 1 minuto de la sesión regular anterior. Lado por cotización (inferido).

Uso (todo con python -I -X utf8):
  absorcion.py --autoprueba
  absorcion.py --generar <dir>
      Archivo SINTÉTICO de ticks (verano e invierno de Nueva York, fin de semana, feriado, media sesión, primer día cortado,
      horas que retroceden, ticks sin cotización) para cruzarlo con AbsorcionCheck.
  absorcion.py --ticks <ticks.csv> --salida <senales.csv> --dias <dias.csv> [--negativo]
      Las señales y una fila por fecha operativa, con el mismo formato que AbsorcionCheck. --negativo usa una tolerancia de 1 U
      (control: tiene que dar diferencias).
  absorcion.py --cruzar <a.csv> <b.csv> [--report <txt>]
      Comparación estricta, fila por fila y campo por campo (sirve para las señales y para los días).
  absorcion.py --exportar --db <carpeta de ticks del contrato> --desde AAAA-MM-DD --hasta AAAA-MM-DD --salida <ticks.csv>
      Ticks del disco de NinjaTrader desde la noche anterior al día hábil previo a 'desde' hasta las 17:00 ET de 'hasta'.
  absorcion.py --estudio <entradas del estudio .csv> --senales <senales.csv> [--report <txt>]
      Las señales de este programa contra las del estudio FLUJO-v1 (misma fecha, lado, minuto, referencia y marca de nivel).
  absorcion.py --grafica <registro del indicador .csv> --estado <_estado.txt> --db <Documents\\NinjaTrader 8\\db\\tick>
               [--report <txt>]
      Lo que marcó la gráfica contra lo que sale de los ticks del disco en el mismo tramo.
"""
import csv
import os
import random
import statistics
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import ncd_ticks  # noqa: E402

RULE = "ABS-v1"
SEC = ncd_ticks.SEC
MIN = 60 * SEC
N_NUEVO, N_DELTA, RANGO_MIN, PISO = 10, 20, 12, 30
PRIMER_MIN, ULTIMO_CIERRE = 20, 360
APERTURA, CIERRE, PAUSA, NOCHE = 570, 960, 1020, 1080
COLS = "fecha,lado,minuto,cierre_nt,ref_ticks,neto,umbral,maximo_ticks,minimo_ticks,ultimo_ticks,evaluable,en_nivel,nivel,u_x2,fuente".split(",")
DAY_COLS = "fecha,noche,noche_max,noche_min,rth,velas,primer_minuto,ultimo_minuto,terminada,completa,maximo,minimo,vah,val,poc,u_x2,ayer,absorciones,en_nivel".split(",")
TICK_HEADER = "t_nt,precio_ticks,volumen,bid_ticks,ask_ticks"
NIVELES = ("MAX_AYER", "MIN_AYER", "VAH", "VAL", "POC", "MAX_NOCHE", "MIN_NOCHE", "MAX_DIA", "MIN_DIA", "VWAP")


# ---------------------------------------------------------------- tiempo (propio, sin pasar por el C#)
def ny_de_nt(t):
    """Hora de NinjaTrader en unidades de 100 ns (las de ncd_ticks) -> datetime de Nueva York."""
    utc = ncd_ticks.to_dt(t) - timedelta(hours=ncd_ticks.NT_UTC_OFFSET_H)
    return utc + timedelta(hours=amt_levels.ny_offset_hours(utc))


def nt_de_ny(ny):
    """datetime de Nueva York -> hora de NinjaTrader en unidades de 100 ns."""
    return ncd_ticks.from_dt(amt_levels.to_dt(amt_levels.utc_from_ny(ny)) + timedelta(hours=ncd_ticks.NT_UTC_OFFSET_H))


def ubicar(t):
    """(fecha operativa, minuto del día de Nueva York, mercado cerrado) del minuto que contiene a t."""
    ny = ny_de_nt((t // MIN) * MIN)
    mod = ny.hour * 60 + ny.minute
    td = ny.date() + timedelta(days=1) if mod >= NOCHE else ny.date()
    wd = ny.weekday()
    cerrado = wd == 5 or (wd == 6 and mod < NOCHE) or (wd == 4 and mod >= PAUSA) or (PAUSA <= mod < NOCHE)
    return td, mod, cerrado


def habil_anterior(d):
    x = d - timedelta(days=1)
    while x.weekday() > 4:
        x -= timedelta(days=1)
    return x


def iso_nt(t):
    return ncd_ticks.to_dt(t).strftime("%Y-%m-%dT%H:%M:%S") + ".%07d" % (t % SEC)


def lado(p, b, a):
    if b >= a:
        return 0
    return 1 if p >= a else (-1 if p <= b else 0)


def doble_mediana(xs):
    return int(round(2 * statistics.median(xs))) if xs else 0


# ---------------------------------------------------------------- una pasada
class Dia:
    def __init__(self, fecha):
        self.fecha = fecha
        self.noche = []
        self.rth = []                 # (t, precio, volumen, lado, minuto desde las 09:30)
        self.terminada = False


class Referencia:
    """Recibe los ticks en orden y, al terminar cada fecha operativa, arma sus velas, sus niveles y sus señales."""

    def __init__(self, negativo=False):
        self.tol_u = 1.0 if negativo else 0.5
        self.dia = None
        self.resumenes = {}
        self.senales = []
        self.dias = []
        self.filas = self.ignoradas = 0
        self._min = None
        self._ubi = None

    def agregar(self, t, p, v, b, a):
        self.filas += 1
        if v <= 0:
            self.ignoradas += 1
            return
        m = t // MIN
        if m != self._min:
            self._min, self._ubi = m, ubicar(t)
        td, mod, cerrado = self._ubi
        if cerrado:
            self.ignoradas += 1
            return
        d = self.dia
        if d is None or td > d.fecha:
            if d is not None:
                if d.rth:
                    d.terminada = True
                self._procesar(d)
            d = self.dia = Dia(td)
        elif td < d.fecha:
            self.ignoradas += 1
            return
        if APERTURA <= mod < CIERRE:
            if d.terminada:
                self.ignoradas += 1
                return
            d.rth.append((t, p, v, lado(p, b, a), mod - APERTURA))
        elif mod < APERTURA or mod >= NOCHE:
            d.noche.append(p)
        elif d.rth:
            d.terminada = True

    def cerrar(self):
        if self.dia is not None:
            self._procesar(self.dia)
            self.dia = None

    def _procesar(self, d):
        rth = d.rth
        # velas de 1 minuto: si la hora retrocede, el tick se suma en la vela en curso
        bars, cur = [], -1
        for k, (t, p, v, s, m) in enumerate(rth):
            i = max(cur, m)
            if i != cur:
                bars.append(dict(i=i, ini=(t // MIN) * MIN, h=p, l=p, c=p, delta=0, celdas={}, s=k))
                cur = i
            b = bars[-1]
            if p > b["h"]:
                b["h"] = p
            if p < b["l"]:
                b["l"] = p
            b["c"] = p
            b["delta"] += v * s
            if s:
                c = b["celdas"].setdefault(p, [0, 0])
                c[0 if s < 0 else 1] += v
        # lo que se sabía del día antes de cada tick
        cmax, cmin, cpv, cv = [], [], [], []
        hi = lo = None
        pv = vol = 0
        for t, p, v, s, m in rth:
            hi = p if hi is None else max(hi, p)
            lo = p if lo is None else min(lo, p)
            pv += p * v
            vol += v
            cmax.append(hi)
            cmin.append(lo)
            cpv.append(pv)
            cv.append(vol)
        ayer = None
        if rth:
            r = self.resumenes.get(habil_anterior(d.fecha))
            if r is not None and r["completa"] and r["u_x2"] > 0:
                ayer = r
        n_hi = max(d.noche) if d.noche else None
        n_lo = min(d.noche) if d.noche else None
        absorciones = en_nivel = 0
        hasta = len(bars) if d.terminada else len(bars) - 1          # la vela en curso todavía no cerró
        for j in range(N_DELTA, hasta):
            b = bars[j]
            if b["i"] < PRIMER_MIN or b["i"] + 1 > ULTIMO_CIERRE:
                continue
            rango = b["h"] - b["l"]
            if rango < RANGO_MIN:
                continue
            prev = bars[j - N_NUEVO:j]
            umbral = max(2 * statistics.median(abs(x["delta"]) for x in bars[j - N_DELTA:j]), PISO)
            tercio = rango // 3
            hallados = []
            if b["l"] < min(x["l"] for x in prev) and 2 * (b["c"] - b["l"]) >= rango:
                neto = sum(c[0] - c[1] for px, c in b["celdas"].items() if px <= b["l"] + tercio)
                if neto >= umbral:
                    hallados.append((1, b["l"], neto))
            if b["h"] > max(x["h"] for x in prev) and 2 * (b["h"] - b["c"]) >= rango:
                neto = sum(c[1] - c[0] for px, c in b["celdas"].items() if px >= b["h"] - tercio)
                if neto >= umbral:
                    hallados.append((-1, b["h"], neto))
            for sd, ref, neto in hallados:
                nivel = ""
                if ayer is not None:
                    valores = [ayer["maximo"], ayer["minimo"], ayer["vah"], ayer["val"], ayer["poc"], n_hi, n_lo]
                    k = b["s"]
                    valores += [cmax[k - 1], cmin[k - 1], cpv[k - 1] / cv[k - 1]] if k > 0 else [None, None, None]
                    tol = self.tol_u * (ayer["u_x2"] / 2.0)
                    mejor = None
                    for nombre, x in zip(NIVELES, valores):
                        if x is None:
                            continue
                        dist = abs(ref - x)
                        if dist <= tol and (mejor is None or dist < mejor):
                            mejor, nivel = dist, nombre
                absorciones += 1
                en_nivel += 1 if nivel else 0
                self.senales.append(dict(
                    fecha=d.fecha.isoformat(), lado=sd, minuto=b["i"] + 1, cierre_nt=iso_nt(b["ini"] + MIN), ref_ticks=ref, neto=neto, umbral=int(umbral),
                    maximo_ticks=b["h"], minimo_ticks=b["l"], ultimo_ticks=b["c"], evaluable=1 if ayer is not None else 0, en_nivel=1 if nivel else 0, nivel=nivel,
                    u_x2=ayer["u_x2"] if ayer is not None else "", fuente="HIST"))
        res = None
        if d.terminada and bars:
            prof = amt_levels.Profile()
            for t, p, v, s, m in rth:
                prof.add(p, v, t, "")
            val, vah, _va = prof.value_area()
            mins = [x[4] for x in rth]
            res = dict(maximo=prof.high, minimo=prof.low, vah=vah, val=val, poc=prof.poc(), u_x2=doble_mediana([x["h"] - x["l"] for x in bars]),
                       completa=rth[0][4] <= 4 and max(mins) >= 385)
            self.resumenes[d.fecha] = res
        self.dias.append(dict(
            fecha=d.fecha.isoformat(), noche=1 if d.noche else 0, noche_max="" if n_hi is None else n_hi, noche_min="" if n_lo is None else n_lo, rth=1 if rth else 0,
            velas=len(bars), primer_minuto=rth[0][4] if rth else -1, ultimo_minuto=max(x[4] for x in rth) if rth else -1, terminada=1 if d.terminada else 0,
            completa=1 if res and res["completa"] else 0, maximo=res["maximo"] if res else "", minimo=res["minimo"] if res else "", vah=res["vah"] if res else "",
            val=res["val"] if res else "", poc=res["poc"] if res else "", u_x2=res["u_x2"] if res else "",
            ayer=habil_anterior(d.fecha).isoformat() if ayer is not None else "", absorciones=absorciones, en_nivel=en_nivel))
        d.rth = d.noche = None


def leer_ticks(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        if f.readline().strip() != TICK_HEADER:
            raise ValueError("encabezado inesperado en " + path)
        for line in f:
            c = line.split(",")
            if len(c) == 5:
                yield int(c[0]), int(c[1]), int(c[2]), int(c[3]), int(c[4])


def correr(rows, negativo=False):
    r = Referencia(negativo)
    for t, p, v, b, a in rows:
        r.agregar(t, p, v, b, a)
    r.cerrar()
    return r


def escribir(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])


def cargar(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- cruce
def cruzar(a_path, b_path, report_path=None, label_a="C#", label_b="Python"):
    a, b = cargar(a_path), cargar(b_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    cols = list(a[0].keys()) if a else (list(b[0].keys()) if b else [])
    que = "señales" if "lado" in cols else "días"
    say(f"CRUCE DE ABSORCIÓN ({RULE}, {que})   absorcion.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   {label_a}: {a_path} ({len(a):,} filas)")
    say(f"   {label_b}: {b_path} ({len(b):,} filas)")
    diffs, ejemplos = {}, []
    for i, (x, y) in enumerate(zip(a, b)):
        for c in cols:
            if str(x.get(c, "")) != str(y.get(c, "")):
                diffs[c] = diffs.get(c, 0) + 1
                if len(ejemplos) < 8:
                    ejemplos.append(f"      fila {i + 1} ({x.get('fecha', '')} {x.get('minuto', '')}), {c}: {x.get(c, '')!r} vs {y.get(c, '')!r}")
    if que == "señales" and a:
        say(f"   en {label_a}: evaluables {sum(1 for r in a if r['evaluable'] == '1'):,} · en un nivel {sum(1 for r in a if r['en_nivel'] == '1'):,} · "
            f"compradoras {sum(1 for r in a if r['lado'] == '1'):,} · vendedoras {sum(1 for r in a if r['lado'] == '-1'):,} · "
            f"niveles: {', '.join(sorted({r['nivel'] for r in a if r['nivel']}))}")
    if diffs:
        say("   Campos distintos: " + ", ".join(f"{c} {n:,}" for c, n in sorted(diffs.items())))
        for e in ejemplos:
            say(e)
    ok = len(a) == len(b) and len(a) > 0 and not diffs
    say(f"   Campos comparados por fila: {len(cols)}.")
    say("Resultado: " + ("COINCIDEN (mismas filas y todos los campos)" if ok else "SIN FILAS QUE COMPARAR" if not a and not b else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- archivo sintético
def _tick(out, ny, p, v, modo):
    """modo: 1 compra al ask, -1 venta al bid, 0 adentro del spread, 2 cotización bloqueada, 3 sin cotización."""
    if modo == 1:
        b, a = p - 1, p
    elif modo == -1:
        b, a = p, p + 1
    elif modo == 0:
        b, a = p - 1, p + 1
    elif modo == 2:
        b, a = p, p
    else:
        b, a = 0, 0
    out.append((nt_de_ny(ny), p, v, b, a))


def sintetico(seed=20261222):
    """Ticks SINTÉTICOS en orden: julio (verano de Nueva York) y noviembre (invierno), con absorciones plantadas."""
    rng = random.Random(seed)
    out = []
    plan = [                                    # (día, primer minuto, último minuto de la sesión regular) ; None = sin sesión regular
        (date(2026, 7, 13), 45, 389),           # primer día cargado: empieza 10:15 -> incompleto
        (date(2026, 7, 14), 0, 389),            # no evaluable (ayer incompleto)
        (date(2026, 7, 15), 0, 389),
        (date(2026, 7, 16), 0, 389),
        (date(2026, 11, 20), 0, 389),           # viernes
        (date(2026, 11, 23), 0, 389),           # lunes: ayer = viernes
        (date(2026, 11, 24), 0, 389),
        (date(2026, 11, 25), 0, 209),           # media sesión: cierra 13:00
        (date(2026, 11, 26), None, None),       # feriado: solo noche
        (date(2026, 11, 27), 0, 389),           # no evaluable (sin sesión ayer)
        (date(2026, 11, 30), 0, 389),           # lunes: ayer = viernes 27 completo
    ]
    price = 104000
    for n, (d, first, last) in enumerate(plan):
        midnight = datetime(d.year, d.month, d.day)
        # noche: desde las 18:00 del día calendario anterior (el primer día cargado no tiene noche)
        if n > 0:
            for k in range(0, 15 * 60 + 30, 7):
                price += rng.randint(-6, 6)
                _tick(out, midnight - timedelta(hours=6) + timedelta(minutes=k, seconds=rng.randint(0, 50)), price, rng.randint(1, 4), rng.choice((1, -1, 0)))
        if first is None:
            continue
        planted = set(rng.sample(range(22, min(last, 358)), 26 if last > 300 else 12))
        late = set(rng.sample(range(30, min(last, 380)), 4))
        for m in range(first, last + 1):
            start = midnight + timedelta(minutes=APERTURA + m)
            offs = sorted(rng.randint(0, 59999) for _ in range(rng.randint(18, 36)))
            if m % 37 == 0:
                offs[0] = 0                                   # un tick justo en el límite: es de esta vela, no de la anterior
            if m in planted:
                side = rng.choice((1, -1))                    # 1 = absorción compradora (baja y vuelve), -1 = vendedora
                depth = rng.randint(10, 30)
                heavy = rng.randint(8, 60)
                back = rng.randint(depth // 3, depth)
                ext = price - side * depth
                third = len(offs) // 3
                for q, off in enumerate(offs):
                    t = start + timedelta(milliseconds=off)
                    if q < third:                             # ida
                        p = price - side * (depth * (q + 1) // third)
                        _tick(out, t, p, rng.randint(1, 3), rng.choice((1, -1, 0)))
                    elif q < third + 4:                       # en el extremo: el otro lado pega fuerte
                        _tick(out, t, ext + side * rng.randint(0, 3), heavy, -side if rng.random() < 0.85 else side)
                    else:                                     # vuelta
                        p = ext + side * (back * (q - third - 3) // max(1, len(offs) - third - 4))
                        _tick(out, t, p, rng.randint(1, 3), rng.choice((1, -1, 0)))
                price = ext + side * back
            else:
                for q, off in enumerate(offs):
                    price += rng.choice((-1, -1, 0, 0, 1, 1)) + (rng.choice((-5, 5)) if rng.random() < 0.02 else 0)
                    r = rng.random()
                    modo = 3 if r < 0.01 else 2 if r < 0.03 else 0 if r < 0.13 else rng.choice((1, -1))
                    vol = rng.randint(10, 45) if rng.random() < 0.04 else rng.randint(1, 5)
                    _tick(out, start + timedelta(milliseconds=off), price, 0 if rng.random() < 0.002 else vol, modo)
                    if m in late and q == 3:                  # llega tarde, con hora del minuto anterior: se suma en esta vela
                        _tick(out, start - timedelta(seconds=2), price - 2, 3, -1)
        # después del cierre: 16:00 a 17:00 (si la sesión fue completa), un tick de la sesión que llega tarde y la pausa
        close = midnight + timedelta(minutes=APERTURA + last + 1)
        for k in range(3):
            price += rng.randint(-2, 2)
            _tick(out, close + timedelta(minutes=5 + 11 * k), price, 2, 0)
        _tick(out, close - timedelta(minutes=3), price - 40, 5, -1)       # hora de la sesión regular, después de cerrada: no entra
        _tick(out, midnight + timedelta(hours=17, minutes=20), price + 300, 9, 1)        # pausa diaria: no entra
        if d.weekday() == 4:
            _tick(out, midnight + timedelta(days=1, hours=12), price - 300, 9, -1)       # sábado: no entra
    return out


def generar(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rows = sintetico()
    path = os.path.join(out_dir, "SYNTHETIC_absorcion_ticks.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(TICK_HEADER + "\n")
        for r in rows:
            f.write("%d,%d,%d,%d,%d\n" % r)
    # El mismo archivo cortado en plena sesión del último día (12:00:30 ET): la sesión no terminó y la última vela está en curso.
    corte = nt_de_ny(datetime(2026, 11, 30, 12, 0, 30))
    cortado = os.path.join(out_dir, "SYNTHETIC_absorcion_ticks_cortado.csv")
    n_cortado = 0
    with open(cortado, "w", newline="", encoding="utf-8") as f:
        f.write(TICK_HEADER + "\n")
        for r in rows:
            if r[0] >= corte:
                break
            f.write("%d,%d,%d,%d,%d\n" % r)
            n_cortado += 1
    print(f"Archivo sintético cortado: {cortado} ({n_cortado:,} ticks, hasta las 12:00:30 ET del 30/11)")
    r = correr(rows)
    ev = [s for s in r.senales if s["evaluable"]]
    niv = sorted({s["nivel"] for s in r.senales if s["nivel"]})
    print(f"Archivo sintético: {path} ({len(rows):,} ticks, {len(r.dias)} fechas operativas) · absorciones {len(r.senales)} · evaluables {len(ev)} · "
          f"en un nivel {sum(1 for s in ev if s['en_nivel'])} · compradoras {sum(1 for s in r.senales if s['lado'] == 1)} · vendedoras {sum(1 for s in r.senales if s['lado'] == -1)} · "
          f"niveles: {', '.join(niv)}")
    ok = (len(ev) >= 40 and sum(1 for s in ev if s["en_nivel"]) >= 10 and sum(1 for s in ev if not s["en_nivel"]) >= 10 and len(niv) >= 6
          and any(s["lado"] == 1 for s in ev) and any(s["lado"] == -1 for s in ev) and any(not s["evaluable"] for s in r.senales))
    if not ok:
        print("El archivo sintético no cubre lo necesario (señales evaluables, en nivel y fuera, los dos lados, días no evaluables).")
    return 0 if ok else 1


# ---------------------------------------------------------------- ticks del disco
def leer_disco(db_dir, a, b):
    """Ticks del disco en [a, b), de a una hora: genera (filas, archivos que faltan, archivos que no se pudieron leer).
    NinjaTrader guarda algunas horas con códigos que ncd_ticks no tiene validados: esas horas se saltean y se informan."""
    HORA = 3600 * SEC
    t = a
    while t < b:
        fin = min((t // HORA + 1) * HORA, b)
        try:
            _tick_size, rows, missing = ncd_ticks.ticks_between(db_dir, t, fin)
            yield rows, missing, []
        except ncd_ticks.NcdError as e:
            yield [], [], [str(e).split(":")[0]]
        t = fin


def exportar(db_dir, desde, hasta, out_path):
    d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)
    ini = habil_anterior(d0) - timedelta(days=1)
    a = nt_de_ny(datetime(ini.year, ini.month, ini.day, 18, 0))
    b = nt_de_ny(datetime(d1.year, d1.month, d1.day, 17, 0))
    n = faltan = 0
    ilegibles = []
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        f.write(TICK_HEADER + "\n")
        for rows, missing, malos in leer_disco(db_dir, a, b):
            faltan += len(missing)
            ilegibles += malos
            for r in rows:
                f.write("%d,%d,%d,%d,%d\n" % (r[0], r[1], r[2], r[3], r[4]))
            n += len(rows)
    print(f"Exportados {n:,} ticks de {db_dir} ({ini.isoformat()} 18:00 ET a {hasta} 17:00 ET; {faltan} horas sin archivo"
          + (f"; {len(ilegibles)} horas que no se pudieron leer: {', '.join(ilegibles)}" if ilegibles else "") + f") -> {out_path}")
    return 0 if n else 1


def contra_estudio(estudio_path, senales_path, report_path=None):
    """Las señales de este programa contra las del estudio FLUJO-v1, en las fechas que están en los dos."""
    est = [r for r in cargar(estudio_path) if r.get("lectura") in ("A", "A_nivel")]
    completas = any(r["lectura"] == "A" for r in est)
    est = [r for r in est if r["lectura"] == ("A" if completas else "A_nivel")]
    mias = cargar(senales_path)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ABSORCIÓN ({RULE}) CONTRA EL ESTUDIO FLUJO-v1   absorcion.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    say(f"   estudio: {estudio_path} ({'todas las absorciones' if completas else 'solo las absorciones en un nivel'})")
    say(f"   este programa: {senales_path}")
    evaluables = {r["fecha"] for r in mias if r["evaluable"] == "1"}
    fechas = sorted({r["fecha"] for r in est} & evaluables)
    if not fechas:
        say("   Ninguna fecha en común con día evaluable.")
        say("Resultado: SIN DATOS")
        return 1
    clave = lambda r, niv: (r["fecha"], int(r["lado"]), int(r["minuto"]), int(r["ref_ticks"]), int(niv))
    a = {clave(r, r["en_nivel"]) for r in est if r["fecha"] in fechas}
    b = {clave(r, r["en_nivel"]) for r in mias if r["fecha"] in fechas and (completas or r["en_nivel"] == "1")}
    say(f"   fechas comparadas: {len(fechas)} ({fechas[0]} a {fechas[-1]}) · señales del estudio {len(a)} · de este programa {len(b)} · iguales {len(a & b)}")
    for nombre, solo in (("solo en el estudio", sorted(a - b)), ("solo en este programa", sorted(b - a))):
        if solo:
            say(f"   {nombre}: {len(solo)}")
            for x in solo[:8]:
                say(f"      {x}")
    ok = a == b and len(a) > 0
    say("Resultado: " + ("COINCIDEN (fecha, lado, minuto, referencia y marca de nivel)" if ok else "DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- registro de la gráfica contra los ticks del disco
def contra_grafica(csv_path, status_path, db_root, report_path=None):
    import bigtrades as bt
    import rafagas
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"ABSORCIÓN DE LA GRÁFICA CONTRA LOS TICKS DEL DISCO ({RULE})   absorcion.py {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    st = bt.read_status(status_path)
    a = cargar(csv_path)
    say(f"   gráfica: {csv_path} ({len(a):,} absorciones) · versión {st.get('version', '?')} · regla {st.get('regla', '?')} · velas de {st.get('serie_principal', '?')}")
    if st.get("error"):
        say(f"   El indicador informó un error: {st['error']}")
    if st.get("regla") != RULE or not st.get("primer_tick_utc"):
        say("   El registro no es de MNQAbsorcion o le falta el estado.")
        say("Resultado: SIN DATOS")
        return 1
    inst = bt.db_instrument(st.get("instrumento", "").replace(" ", "_"))
    folder = os.path.join(db_root, inst) if inst else None
    if not folder or not os.path.isdir(folder):
        say(f"   No hay carpeta de ticks para {st.get('instrumento', '?')} en {db_root}")
        say("Resultado: SIN DATOS")
        return 1
    first = rafagas.nt_of_utc_text(st["primer_tick_utc"])
    last_hist = rafagas.nt_of_utc_text(st["ultimo_historico_utc"]) if st.get("ultimo_historico_utc") else rafagas.nt_of_utc_text(st["ultimo_tick_utc"])
    say(f"   ticks históricos que miró el indicador: {st['primer_tick_utc']} → {st.get('ultimo_historico_utc') or st['ultimo_tick_utc']}")
    ref = Referencia()
    n = 0
    disk_end = first
    ilegibles = []
    for rows, _missing, malos in leer_disco(folder, first, last_hist + 1):      # de a una hora, para no tener todos los ticks en memoria
        ilegibles += malos
        for r in rows:
            ref.agregar(r[0], r[1], r[2], r[3], r[4])
        if rows:
            disk_end = rows[-1][0]
        n += len(rows)
    ref.cerrar()
    say(f"   disco: {n:,} ticks en ese tramo → {len(ref.senales)} absorciones en {len(ref.dias)} fechas operativas")
    if ilegibles:
        say(f"   {len(ilegibles)} horas del disco no se pudieron leer ({', '.join(ilegibles[:6])}): en esas fechas puede haber diferencias que no son del indicador")
    # Se comparan las señales cuya vela cerró con ticks históricos que también están en el disco, al menos un minuto antes del final.
    lim = iso_nt(min(last_hist, disk_end) - MIN)
    ah = [r for r in a if r["fuente"] == "HIST" and r["cierre_nt"] <= lim]
    bh = [r for r in ref.senales if r["cierre_nt"] <= lim]
    campos = [c for c in COLS if c != "fuente"]
    ka = {(r["cierre_nt"], r["lado"]): r for r in ah}
    kb = {(r["cierre_nt"], str(r["lado"])): r for r in bh}
    iguales, distintas = 0, []
    for k, r in ka.items():
        y = kb.get(k)
        if y is None:
            continue
        dif = [c for c in campos if str(r[c]) != str(y[c])]
        if dif:
            distintas.append(f"      {k[0]} lado {k[1]}: " + ", ".join(f"{c} {r[c]} vs {y[c]}" for c in dif[:5]))
        else:
            iguales += 1
    solo_g = sorted(set(ka) - set(kb))
    solo_d = sorted(set(kb) - set(ka))
    say(f"   HISTÓRICO: gráfica {len(ah)} absorciones ({sum(1 for r in ah if r['en_nivel'] == '1')} en un nivel) · iguales al disco en todos los campos: {iguales} · "
        f"distintas: {len(distintas)} · solo en la gráfica: {len(solo_g)} · solo en el disco: {len(solo_d)}")
    for e in distintas[:8]:
        say(e)
    for nombre, solo in (("solo en la gráfica", solo_g), ("solo en el disco", solo_d)):
        for k in solo[:5]:
            say(f"      {nombre}: {k[0]} lado {k[1]}")
    por_dia = {}
    for d in ref.dias:
        por_dia[d["fecha"]] = "evaluable" if d["ayer"] else ("sin sesión regular" if not d["rth"] else "no evaluable")
    say("   Fechas operativas: " + " · ".join(f"{k[5:]} {v}" for k, v in sorted(por_dia.items())))
    vivas = [r for r in a if r["fuente"] != "HIST"]
    if vivas:
        say(f"   Absorciones con ticks en vivo: {len(vivas)} (no se comparan: en vivo el sello de hora es otro)")
    ok = iguales == len(ah) and not solo_d and not distintas and len(ah) == len(bh)
    say("Resultado: " + ("HISTÓRICO COINCIDE" + ("" if ah else " (sin absorciones en el tramo)") if ok else "HISTÓRICO CON DIFERENCIAS"))
    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------- autoprueba
def _dia_parejo(out, d, precio, desde=0, hasta=389):
    for m in range(desde, hasta + 1):
        ny = datetime(d.year, d.month, d.day) + timedelta(minutes=APERTURA + m)
        _tick(out, ny + timedelta(seconds=5), precio, 3, -1)
        _tick(out, ny + timedelta(seconds=30), precio + 8, 3, 1)


def _tranquilas(out, d, desde, hasta, precio, delta):
    for m in range(desde, hasta + 1):
        ny = datetime(d.year, d.month, d.day) + timedelta(minutes=APERTURA + m)
        _tick(out, ny + timedelta(seconds=5), precio, delta, 1)
        _tick(out, ny + timedelta(seconds=30), precio + 8, 1, 0)


def _absorbe(out, d, minuto, techo, fondo, cada, sube):
    ny = datetime(d.year, d.month, d.day) + timedelta(minutes=APERTURA + minuto)
    lo = techo - fondo
    _tick(out, ny + timedelta(seconds=1), techo, 1, 0)
    _tick(out, ny + timedelta(seconds=10), lo + 2, cada, -1)
    _tick(out, ny + timedelta(seconds=11), lo + 1, cada, -1)
    _tick(out, ny + timedelta(seconds=12), lo, cada, -1)
    _tick(out, ny + timedelta(seconds=40), lo + sube, 1, 0)


def _base(p, hasta, delta=4, noche=104060, cada=20, sube=12, fondo=16, minuto=25, con_ayer=True):
    B = 104000
    lun, mar = date(2026, 11, 23), date(2026, 11, 24)
    out = []
    if con_ayer:
        _dia_parejo(out, lun, B)
        _tick(out, datetime(2026, 11, 23, 16, 30), B + 4, 1, 0)
        _tick(out, datetime(2026, 11, 23, 20, 0), noche, 2, 0)
        _tick(out, datetime(2026, 11, 24, 8, 0), noche, 2, 0)
    _tranquilas(out, mar, 0, hasta, p, delta)
    _absorbe(out, mar, minuto, p, fondo, cada, sube)
    _tranquilas(out, mar, minuto + 1, minuto + 1, p, delta)
    return correr(out)


def autoprueba():
    fails = []
    n = [0]

    def check(cond, name):
        n[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    B = 104000
    check(lado(100, 99, 100) == 1 and lado(99, 99, 100) == -1 and lado(100, 99, 101) == 0 and lado(100, 100, 100) == 0 and lado(100, 0, 0) == 0, "lado por cotización")
    check(doble_mediana([5, 1, 9]) == 10 and doble_mediana([4, 1, 9, 6]) == 10 and doble_mediana([]) == 0, "dos veces la mediana")
    check(habil_anterior(date(2026, 11, 23)) == date(2026, 11, 20) and habil_anterior(date(2026, 11, 24)) == date(2026, 11, 23), "día hábil anterior")
    check(ubicar(nt_de_ny(datetime(2026, 11, 24, 9, 30))) == (date(2026, 11, 24), 570, False) and ubicar(nt_de_ny(datetime(2026, 11, 23, 18, 0))) == (date(2026, 11, 24), 1080, False)
          and ubicar(nt_de_ny(datetime(2026, 11, 23, 17, 30)))[2] and ubicar(nt_de_ny(datetime(2026, 11, 21, 12, 0)))[2] and ubicar(nt_de_ny(datetime(2026, 7, 14, 9, 30)))[1] == 570,
          "fecha operativa, minuto de Nueva York y mercado cerrado, en invierno y en verano")
    check(iso_nt(nt_de_ny(datetime(2026, 11, 24, 9, 56))) == "2026-11-24T11:56:00.0000000" and iso_nt(nt_de_ny(datetime(2026, 7, 14, 9, 56))) == "2026-07-14T10:56:00.0000000",
          "09:56 de Nueva York = 11:56 de la gráfica en invierno y 10:56 en verano")
    # El mismo caso base que AbsorcionCheck, con la misma fila esperada (hecha a mano).
    r = _base(B + 14, 24)
    fila = ",".join(str(r.senales[0][c]) for c in COLS) if len(r.senales) == 1 else ""
    check(fila == "2026-11-24,1,26,2026-11-24T11:56:00.0000000,103998,60,30,104014,103998,104010,1,1,MIN_AYER,16,HIST", "caso base: " + fila)
    dia = ",".join(str(r.dias[0][c]) for c in DAY_COLS)
    check(dia == "2026-11-23,0,,,1,390,0,389,1,1,104008,104000,104008,104000,104000,16,,0,0", "fila del día de ayer: " + dia)
    check(len(_base(B + 14, 24, sube=7).senales) == 0 and len(_base(B + 14, 24, sube=8).senales) == 1, "cierre en la mitad de arriba: 7 de 16 no, 8 de 16 sí")
    check(len(_base(B + 14, 24, fondo=11, sube=9).senales) == 0 and len(_base(B + 14, 24, fondo=12, sube=9).senales) == 1, "rango: 11 ticks no, 12 sí")
    check(len(_base(B + 14, 24, cada=9).senales) == 0 and len(_base(B + 14, 24, cada=10).senales) == 1, "piso de 30 contratos: 27 no, 30 sí")
    check(len(_base(B + 14, 24, delta=45, cada=29).senales) == 0 and _base(B + 14, 24, delta=45, cada=30).senales[0]["umbral"] == 90, "umbral de 2 x mediana: 87 no, 90 sí")
    check(len(_base(B + 14, 18, minuto=19).senales) == 0 and _base(B + 14, 19, minuto=20).senales[0]["minuto"] == 21, "primera vela posible: 09:50-09:51")
    check(_base(B + 14, 358, minuto=359).senales[0]["minuto"] == 360 and len(_base(B + 14, 359, minuto=360).senales) == 0, "última vela posible: la que cierra 15:30")
    r = _base(B + 200, 24)
    check(len(r.senales) == 1 and r.senales[0]["evaluable"] == 1 and r.senales[0]["en_nivel"] == 0 and r.senales[0]["nivel"] == "", "lejos de todo: fuera de nivel")
    check(_base(B + 200, 24, noche=B + 189).senales[0]["en_nivel"] == 0 and _base(B + 200, 24, noche=B + 188).senales[0]["nivel"] == "MAX_NOCHE", "noche a 5 ticks no, a 4 sí")
    r = _base(B + 14, 24, con_ayer=False)
    check(len(r.senales) == 1 and r.senales[0]["evaluable"] == 0 and r.senales[0]["en_nivel"] == 0 and r.senales[0]["u_x2"] == "", "sin la sesión de ayer: no evaluable")
    # Control: la tolerancia de 1 U (modo --negativo) cambia la marca de nivel del caso con la noche a 5 ticks.
    out = []
    _dia_parejo(out, date(2026, 11, 23), B)
    _tick(out, datetime(2026, 11, 23, 16, 30), B + 4, 1, 0)
    _tick(out, datetime(2026, 11, 23, 20, 0), B + 189, 2, 0)
    _tranquilas(out, date(2026, 11, 24), 0, 24, B + 200, 4)
    _absorbe(out, date(2026, 11, 24), 25, B + 200, 16, 20, 12)
    _tranquilas(out, date(2026, 11, 24), 26, 26, B + 200, 4)
    check(correr(out).senales[0]["en_nivel"] == 0 and correr(out, negativo=True).senales[0]["en_nivel"] == 1, "control negativo: con tolerancia de 1 U la misma señal queda en nivel")
    print(f"absorcion.py: autoprueba {n[0] - len(fails)} ok, {len(fails)} fallas ({RULE}, Python)")
    return 0 if not fails else 1


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def main(argv):
    if "--autoprueba" in argv:
        return autoprueba()
    if "--generar" in argv:
        return generar(arg(argv, "--generar"))
    if "--ticks" in argv:
        r = correr(leer_ticks(arg(argv, "--ticks")), negativo="--negativo" in argv)
        escribir(arg(argv, "--salida"), COLS, r.senales)
        if "--dias" in argv:
            escribir(arg(argv, "--dias"), DAY_COLS, r.dias)
        print(f"absorcion.py ticks: regla={RULE} filas={r.filas} ignoradas={r.ignoradas} dias={len(r.dias)} absorciones={len(r.senales)} "
              f"evaluables={sum(1 for s in r.senales if s['evaluable'])} en_nivel={sum(1 for s in r.senales if s['en_nivel'])}" + (" (NEGATIVO: tolerancia de 1 U)" if "--negativo" in argv else ""))
        return 0
    if "--cruzar" in argv:
        i = argv.index("--cruzar")
        return cruzar(argv[i + 1], argv[i + 2], arg(argv, "--report"))
    if "--exportar" in argv:
        return exportar(arg(argv, "--db"), arg(argv, "--desde"), arg(argv, "--hasta"), arg(argv, "--salida"))
    if "--estudio" in argv:
        return contra_estudio(arg(argv, "--estudio"), arg(argv, "--senales"), arg(argv, "--report"))
    if "--grafica" in argv:
        return contra_grafica(arg(argv, "--grafica"), arg(argv, "--estado"), arg(argv, "--db"), arg(argv, "--report"))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
