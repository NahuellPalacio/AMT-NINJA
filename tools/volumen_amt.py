"""VOLUMEN AMT (VOL-v1) — dos estudios de volumen con reglas fijadas ANTES de cargar la historia.

No necesita licencias: usa el volumen por precio que MNQDataProbe guarda en cada minuto (columna "perfil" de *_minutos.csv).
Es una medición descriptiva sobre datos pasados, no una estrategia validada. No envía órdenes.
Cambiar estos parámetros después de ver resultados es sobreajuste.

1) VOLUMEN EN LA SONDA (V1). AMT: salir del área de valor previa con poca participación tiende a terminar en rechazo;
   con mucha, en aceptación.
   - Referencia: perfil RTH del día hábil anterior, ambos días COMPLETO (como H1).
   - Sonda (igual que H1-v2): la PRIMERA barra de 5 min del día (alineada a 09:30 ET, terminando <= 15:30) con
     máximo >= VAH + 1,0 x U (arriba) o mínimo <= VAL - 1,0 x U (abajo); U = rango mediano de 1 min del día anterior.
     Una por lado y por día.
   - Volumen relativo (RVOL) = volumen de esa barra / mediana del volumen del mismo tramo de 5 min en las 10 sesiones RTH
     COMPLETAS anteriores (mínimo 5 con ese tramo; si no, NO_EVALUABLE). POCO: RVOL < 1. MUCHO: RVOL >= 1.
   - Desenlace (igual que H1): RECHAZO si esa barra o una de las 6 siguientes cierra dentro del VA; ACEPTACION si 7 barras
     seguidas cierran fuera; SIN_RESOLVER si se llega a 15:30.
   - Se informa la tasa de rechazo con POCO y con MUCHO (IC 95 % de Wilson) y las operaciones H1 separadas por la clase
     de SU sonda. La variante H1-V (operar solo sondas con POCO volumen) se simula en tools/backtest_lucid.py.
2) NODOS DE VOLUMEN DEL PERFIL PREVIO (N1). AMT: el precio se frena en zonas de mucho volumen (HVN) y atraviesa las de poco (LVN).
   Escala RELATIVA (MNQ en nov. 2026: rango mediano de 1 minuto 31-42 puntos, rango RTH 500-1.100 puntos; medidas fijas en
   puntos quedan chicas). Fijado el 27/11 midiendo solo la escala de 23-25/11, antes de tener la historia.
   - Perfil RTH del día hábil anterior P (COMPLETO) en 100 tramos (ancho = rango del perfil / 100, mínimo 1 punto),
     suavizado con media móvil centrada de 5 tramos.
   - HVN: máximo del perfil suavizado dentro de +/- 10 tramos y >= 1,25 x la mediana del perfil.
     LVN (zona fina): mínimo del perfil suavizado dentro de +/- 10 tramos y <= 0,5 x la mediana del perfil.
     Se excluyen los 10 tramos de cada punta del perfil. Nivel = centro del tramo.
   - Control NEUTRO: uno de cada 5 tramos, a >= 5 tramos de cualquier nodo, fuera de las puntas.
   - U = rango mediano de 1 minuto de la RTH de P (se conoce antes de que empiece el día). Carrera de R = 2 x U.
   - En la RTH del día siguiente, primer toque de cada nivel. Lado de llegada: cierre del minuto anterior (o apertura).
     Carrera en los 30 minutos siguientes: FRENA si vuelve R hacia donde vino antes de avanzar R a través; ATRAVIESA al revés.
     Ambas en el mismo minuto: AMBIGUO (se excluye). Si el minuto del toque ya avanzó R a través: ATRAVIESA; si ya estaba
     R hacia atrás: AMBIGUO. Sin resolver en 30 minutos: SIN_RESOLVER.
   - La hipótesis dice: tasa de FRENA en HVN > NEUTRO > LVN. Se informa con IC 95 % de Wilson.
Con menos de 30 casos por grupo es solo descriptivo.

Uso:
  python -I -X utf8 tools/volumen_amt.py --historia evidencia/historia_niveles.csv --dir evidencia [--salida evidencia]
  python -I -X utf8 tools/volumen_amt.py --autoprueba
"""
import csv
import math
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402

VERSION = "VOL-v1"
H1_VERSION = "H1-v2"
TICK = fase_b.TICK
ACCEPT_BARS = fase_b.ACCEPT_BARS
LAST_END = fase_b.ENTRY_LAST_END      # 15:30 ET
BASE_DAYS, BASE_MIN = 10, 5
RVOL_SPLIT = 1.0
NBINS = 100                           # tramos del perfil (ancho = rango / 100, mínimo 4 ticks)
SMOOTH = 2                            # +/- 2 tramos
WINDOW = 10                           # +/- 10 tramos
EDGE = 10                             # tramos excluidos en cada punta
HVN_MULT, LVN_MULT = 1.25, 0.5
NEUTRAL_STEP, NEUTRAL_GAP = 5, 5      # en tramos
RACE_MULT = 2.0                       # R = 2 x rango mediano de 1 minuto del día de referencia
RACE_MIN = 30
MIN_N = fase_b.MIN_N


def median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def slot_of_ny(ny):
    return (int(ny[11:13]) * 60 + int(ny[14:16]) - (9 * 60 + 30)) // 5


def slot_volume(bars):
    sv = {}
    for b in bars:
        sv[b.m // 5] = sv.get(b.m // 5, 0) + b.vol
    return sv


def rvol(day, slot, vol, completos, slotvol):
    """Volumen relativo del tramo 'slot' del día 'day' contra la mediana de las 10 sesiones COMPLETAS anteriores."""
    prev = [d for d in completos if d < day][-BASE_DAYS:]
    vals = [slotvol[d][slot] for d in prev if slot in slotvol.get(d, {})]
    if len(vals) < BASE_MIN:
        return None, None
    med = median(vals)
    return (vol / med if med > 0 else None), med


def vclass(r):
    return "NO_EVALUABLE" if r is None else ("POCO" if r < RVOL_SPLIT else "MUCHO")


def five_minute(bars):
    buckets = {}
    for b in bars:
        buckets.setdefault(b.m // 5, []).append(b)
    out = []
    for bi in sorted(buckets):
        if (bi + 1) * 5 > LAST_END:
            break
        mins = buckets[bi]
        out.append(dict(slot=bi, ny=mins[0].ny, h=max(x.h for x in mins), l=min(x.l for x in mins), c=mins[-1].c,
                        vol=sum(x.vol for x in mins)))
    return out


def first_probes(bars, vah, val, probe_ticks):
    """Primera sonda de cada lado (d = -1 arriba/VENTA, +1 abajo/COMPRA) y su desenlace con las reglas de H1."""
    five = five_minute(bars)
    out = []
    for d in (-1, +1):
        for i, f in enumerate(five):
            if (d < 0 and f["h"] >= vah + probe_ticks) or (d > 0 and f["l"] <= val - probe_ticks):
                outcome, count = "SIN_RESOLVER", 0
                for g in five[i:]:
                    if (d < 0 and g["c"] < vah) or (d > 0 and g["c"] > val):
                        outcome = "RECHAZO"; break
                    count += 1
                    if count > ACCEPT_BARS:
                        outcome = "ACEPTACION"; break
                out.append(dict(side=d, slot=f["slot"], ny=f["ny"], vol=f["vol"], outcome=outcome))
                break
    return out


def bin_width(profile):
    """Ancho del tramo en ticks: rango del perfil / NBINS, mínimo 4 ticks (1 punto)."""
    if not profile:
        return 4
    return max(4, int(round((max(profile) - min(profile) + 1) / NBINS)))


def unit_ticks(bars):
    """U: rango mediano de 1 minuto (en ticks) de una sesión (la misma definición que H1-v2)."""
    return fase_b.unit_ticks(bars)


def find_nodes(profile):
    """profile: {precio en ticks: volumen} del perfil RTH previo. Devuelve niveles (en ticks) HVN, LVN y NEUTRO y el ancho."""
    if not profile:
        return dict(HVN=[], LVN=[], NEUTRO=[], width=4)
    w = bin_width(profile)
    pmin = min(profile)
    bins = {}
    for p, v in profile.items():
        bins[(p - pmin) // w] = bins.get((p - pmin) // w, 0) + v
    raw = [bins.get(k, 0) for k in range(0, max(bins) + 1)]
    n = len(raw)
    sm = []
    for i in range(n):
        lo, hi = max(0, i - SMOOTH), min(n - 1, i + SMOOTH)
        sm.append(sum(raw[lo:hi + 1]) / (hi - lo + 1))
    med = median(sm)

    def inner(i):
        return EDGE <= i <= n - 1 - EDGE

    def window(i):
        return range(max(0, i - WINDOW), min(n - 1, i + WINDOW) + 1)

    hvn = [i for i in range(n) if inner(i) and sm[i] >= HVN_MULT * med
           and all(sm[i] >= sm[j] for j in window(i)) and all(sm[i] > sm[j] for j in window(i) if j < i)]
    lvn = [i for i in range(n) if inner(i) and sm[i] <= LVN_MULT * med
           and all(sm[i] <= sm[j] for j in window(i)) and all(sm[i] < sm[j] for j in window(i) if j < i)]
    nodes = hvn + lvn
    neutral = [i for i in range(n) if inner(i) and i % NEUTRAL_STEP == 0 and all(abs(i - j) >= NEUTRAL_GAP for j in nodes)]
    lev = lambda i: pmin + i * w + w // 2                  # centro del tramo (en ticks)
    return dict(HVN=[lev(i) for i in hvn], LVN=[lev(i) for i in lvn], NEUTRO=[lev(i) for i in neutral], width=w)


def race(bars, level, race_ticks):
    """Primer toque del nivel y carrera de race_ticks hacia cada lado. Devuelve None si no se tocó."""
    RACE_TICKS = race_ticks
    idx = next((i for i, b in enumerate(bars) if b.l <= level <= b.h), None)
    if idx is None:
        return None
    t = bars[idx]
    ref = bars[idx - 1].c if idx > 0 else t.o
    if ref == level:
        return dict(result="SIN_LADO", ny=t.ny, side="", minutes="")
    a = 1 if ref > level else -1                           # +1: llega desde arriba (bajando)

    def through(x):
        return x.l <= level - RACE_TICKS if a > 0 else x.h >= level + RACE_TICKS

    def back(x):
        return x.h >= level + RACE_TICKS if a > 0 else x.l <= level - RACE_TICKS

    side = "desde_arriba" if a > 0 else "desde_abajo"
    if through(t):
        return dict(result="ATRAVIESA", ny=t.ny, side=side, minutes=0)
    if back(t):
        return dict(result="AMBIGUO", ny=t.ny, side=side, minutes=0)
    for j in range(idx + 1, min(len(bars), idx + 1 + RACE_MIN)):
        x = bars[j]
        th, bk = through(x), back(x)
        if th and bk:
            return dict(result="AMBIGUO", ny=t.ny, side=side, minutes=x.m - t.m)
        if bk:
            return dict(result="FRENA", ny=t.ny, side=side, minutes=x.m - t.m)
        if th:
            return dict(result="ATRAVIESA", ny=t.ny, side=side, minutes=x.m - t.m)
    return dict(result="SIN_RESOLVER", ny=t.ny, side=side, minutes="")


def load_profiles(path, dates):
    """Perfil RTH por fecha {precio en ticks: volumen}, sumando todas las filas de cada minuto."""
    out = {d: {} for d in dates}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["segmento"] != "RTH" or row["trade_date"] not in out:
                continue
            prof = out[row["trade_date"]]
            for item in (row.get("perfil") or "").split():
                p, v = item.split(":")
                k = fase_b.tk(p)
                prof[k] = prof.get(k, 0) + int(v)
    return out


def load_context(hist_path, ev_dir):
    """Historia RTH, fechas COMPLETAS, barras RTH y volumen por tramo de 5 min de cada fecha COMPLETA."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    completos = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO")
    files = {}
    for d in completos:
        files.setdefault(rth[d]["minutos"], set()).add(d)
    bars = {}
    for fname, ds in files.items():
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    slotvol = {d: slot_volume(b) for d, b in bars.items()}
    return rth, completos, bars, slotvol, files


def evaluable_days(rth):
    """(D, P) con ambos RTH COMPLETO, P = día hábil anterior y del mismo contrato (mismo criterio que H1)."""
    out = []
    for d in sorted(rth):
        p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
        if rth[d]["estado"] == "COMPLETO" and p in rth and rth[p]["estado"] == "COMPLETO" and not fase_b.other_contract(rth[d], rth[p]):
            out.append((d, p))
    return out


def signal_classes(hist_path, ev_dir, signals, ctx=None):
    """Clase de volumen de la sonda de cada operación H1: {fecha: (rvol, clase)}. La usa backtest_lucid.py."""
    rth, completos, bars, slotvol, _ = ctx or load_context(hist_path, ev_dir)
    out = {}
    for s in signals:
        slot = slot_of_ny(s["probe_ny"])
        vol = slotvol.get(s["fecha"], {}).get(slot)
        r = None if vol is None else rvol(s["fecha"], slot, vol, completos, slotvol)[0]
        out[s["fecha"]] = (r, vclass(r))
    return out


def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def bar(m, o, h, l, c, vol=100):
        b = fase_b.Bar()
        b.m, b.ny = m, f"2026-11-24 {9 + (30 + m) // 60:02d}:{(30 + m) % 60:02d}"
        b.o, b.h, b.l, b.c, b.vol = fase_b.tk(o), fase_b.tk(h), fase_b.tk(l), fase_b.tk(c), vol
        b.buy = b.sell = b.bs = b.ss = 0
        b.src = {"HIST_TICKREPLAY"}
        return b

    # Nodos: base 100 en 1000..1060; pico 1018-1022 = 1000; valle 1028-1032 = 10; pico 1038-1042 = 800
    prof = {}
    for pt in range(1000, 1061):
        v = 100
        if 1018 <= pt <= 1022: v = 1000
        if 1028 <= pt <= 1032: v = 10
        if 1038 <= pt <= 1042: v = 800
        prof[pt * 4] = v
    nd = find_nodes(prof)
    lv = lambda pt: pt * 4 + 2
    check(nd["HVN"] == [lv(1020), lv(1040)], "HVN en 1020,5 y 1040,5")
    check(nd["LVN"] == [lv(1030)], "LVN en 1030,5")
    check(nd["NEUTRO"] == [lv(x) for x in (1010, 1015, 1025, 1035, 1045, 1050)], "neutros cada 5 puntos lejos de nodos")
    flat = {pt * 4: 100 for pt in range(1000, 1061)}
    check(find_nodes(flat)["HVN"] == [] and find_nodes(flat)["LVN"] == [], "perfil plano: sin nodos")
    check(nd["width"] == 4 and bin_width({0: 1, 4000: 1}) == 40, "ancho del tramo: 1 punto en 60 puntos, 10 puntos en 1.000")
    wide = {pt * 4: v for pt, v in ((p, 100 + (900 if 200 <= p <= 240 else 0)) for p in range(0, 1001))}
    nw = find_nodes(wide)
    check(nw["HVN"] == [22 * 40 + 20], "perfil de 1.000 puntos: HVN en el tramo 22 (220-230 pts), centro 225")
    check(unit_ticks([bar(0, 100, 110, 100, 105), bar(1, 105, 107, 101, 106), bar(2, 106, 130, 106, 120)]) == 40, "U = rango mediano de 1 minuto")

    L = fase_b.tk(1020.5)
    # llega desde arriba, toca y vuelve 10 puntos arriba en el minuto 3 -> FRENA
    R = 40                                                  # carrera de 10 puntos en estas pruebas
    r = race([bar(0, 1025, 1026, 1022, 1023), bar(1, 1023, 1023, 1020, 1021), bar(2, 1021, 1025, 1019, 1024),
              bar(3, 1024, 1030.5, 1023, 1030)], L, R)
    check(r["result"] == "FRENA" and r["side"] == "desde_arriba" and r["minutes"] == 2, "llega desde arriba y vuelve: FRENA")
    r = race([bar(0, 1025, 1026, 1022, 1023), bar(1, 1023, 1023, 1010.5, 1012)], L, R)
    check(r["result"] == "ATRAVIESA" and r["minutes"] == 0, "el minuto del toque ya cruza 10 puntos: ATRAVIESA")
    r = race([bar(0, 1016, 1018, 1015, 1017), bar(1, 1017, 1021, 1016, 1019), bar(2, 1019, 1030.5, 1010.5, 1020)], L, R)
    check(r["result"] == "AMBIGUO" and r["side"] == "desde_abajo", "ambas en el mismo minuto: AMBIGUO")
    r = race([bar(0, 1025, 1026, 1022, 1023), bar(1, 1023, 1023, 1020, 1021)] + [bar(m, 1021, 1023, 1019, 1021) for m in range(2, 40)], L, R)
    check(r["result"] == "SIN_RESOLVER", "30 minutos sin recorrer 10 puntos: SIN_RESOLVER")
    check(race([bar(0, 1030, 1031, 1029, 1030)], L, R) is None, "nivel no tocado: None")
    r = race([bar(0, 1025, 1026, 1022, 1023), bar(1, 1023, 1023, 1020, 1021), bar(2, 1021, 1025, 1019, 1024),
              bar(3, 1024, 1030.5, 1023, 1030)], L, 80)
    check(r["result"] == "SIN_RESOLVER", "con carrera de 20 puntos, volver 10 no alcanza")

    # Sondas: VAH 100, VAL 95. Arriba: barra 0-4 llega a 101 y la barra 5-9 cierra 99,75 -> RECHAZO
    vah, val = fase_b.tk(100.0), fase_b.tk(95.0)
    up = [bar(m, 100.5, 101.0 if m == 1 else 100.75, 100.25, 100.5, vol=50) for m in range(5)] + [bar(m, 100, 100.25, 99.5, 99.75) for m in range(5, 10)]
    p = first_probes(up, vah, val, 4)
    check(len(p) == 1 and p[0]["side"] == -1 and p[0]["slot"] == 0 and p[0]["vol"] == 250 and p[0]["outcome"] == "RECHAZO", "sonda arriba con rechazo")
    check(first_probes(up, vah, val, 5) == [], "sonda de 5 ticks: 101,0 no alcanza")
    down = [bar(m, 94.5, 94.75, 93.5, 94.0) for m in range(40)]
    p = first_probes(down, vah, val, 4)
    check(len(p) == 1 and p[0]["side"] == 1 and p[0]["outcome"] == "ACEPTACION", "sonda abajo con 7 barras afuera: ACEPTACION")
    # RVOL: mediana de 6 días anteriores (100..600) = 350
    sv = {f"2026-11-{d:02d}": {0: v} for d, v in zip((10, 11, 12, 13, 16, 17), (100, 200, 300, 400, 500, 600))}
    comp = sorted(sv)
    r, med = rvol("2026-11-18", 0, 175, comp, sv)
    check(abs(med - 350) < 1e-9 and abs(r - 0.5) < 1e-9 and vclass(r) == "POCO", "RVOL 175/350 = 0,5: POCO")
    check(vclass(rvol("2026-11-18", 0, 350, comp, sv)[0]) == "MUCHO", "RVOL 1,0: MUCHO")
    check(rvol("2026-11-13", 0, 175, comp, sv)[0] is None, "menos de 5 días previos: NO_EVALUABLE")
    w = wilson(5, 10)
    check(abs(w[0] - 0.2366) < 1e-3 and abs(w[1] - 0.7634) < 1e-3 and wilson(0, 0) is None, "IC de Wilson 5/10")
    check(slot_of_ny("2026-11-24 09:35") == 1 and slot_of_ny("2026-11-24 15:25") == 71, "tramos de 5 minutos")
    print(f"AUTOPRUEBA volumen_amt ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas"
          + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    hist_path, ev_dir, out_dir = None, None, None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--historia":
            hist_path = argv[i + 1]; i += 2
        elif a == "--dir":
            ev_dir = argv[i + 1]; i += 2
        elif a == "--salida":
            out_dir = argv[i + 1]; i += 2
        else:
            print(__doc__); return 2
    if not hist_path:
        print(__doc__); return 2
    ev_dir = ev_dir or os.path.dirname(hist_path)
    out_dir = out_dir or ev_dir
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    ctx = load_context(hist_path, ev_dir)
    rth, completos, bars, slotvol, files = ctx
    days = evaluable_days(rth)
    profiles = {}
    pfiles = {}
    for d, p in days:
        pfiles.setdefault(rth[p]["minutos"], set()).add(p)
    for fname, ds in pfiles.items():
        profiles.update(load_profiles(os.path.join(ev_dir, fname), ds))

    say(f"VOLUMEN AMT {VERSION} — medición descriptiva (NO valida una ventaja)")
    say(f"Historia: sesiones RTH COMPLETAS {len(completos)} | días evaluables (con el día hábil anterior COMPLETO): {len(days)}")

    # 1) Volumen en la sonda
    probe_rows = []
    for d, p in days:
        ref = rth[p]
        prm = fase_b.params_for(H1_VERSION, bars.get(p, []))
        if prm is None:
            continue
        for pr in first_probes(bars.get(d, []), fase_b.tk(ref["vah"]), fase_b.tk(ref["val"]), prm[0]):
            r, med = rvol(d, pr["slot"], pr["vol"], completos, slotvol)
            probe_rows.append(dict(fecha=d, lado="ARRIBA" if pr["side"] < 0 else "ABAJO", ny=pr["ny"], vol=pr["vol"], med=med, rvol=r,
                                   clase=vclass(r), desenlace=pr["outcome"]))
    say("")
    say("1) VOLUMEN EN LA SONDA (primera salida del VA previo por lado y día; RVOL contra la mediana de 10 sesiones)")
    say(f"   Sondas: {len(probe_rows)} | NO_EVALUABLE (menos de {BASE_MIN} sesiones previas): {sum(1 for r in probe_rows if r['clase'] == 'NO_EVALUABLE')}")
    for c in ("POCO", "MUCHO"):
        g = [r for r in probe_rows if r["clase"] == c and r["desenlace"] != "SIN_RESOLVER"]
        k = sum(1 for r in g if r["desenlace"] == "RECHAZO")
        ci = wilson(k, len(g))
        say(f"   {c:5}: {len(g)} resueltas | rechazo {k} ({k / len(g):.0%}, IC 95 % {ci[0]:.0%}-{ci[1]:.0%})" if g else f"   {c:5}: 0 resueltas")
    say("   AMT espera más rechazo con POCO que con MUCHO.")

    _, _, signals, _ = fase_b.evaluate(hist_path, ev_dir, version=H1_VERSION)
    cls = signal_classes(hist_path, ev_dir, signals, ctx)
    say(f"   Operaciones {H1_VERSION} por clase de su sonda: " + (", ".join(
        f"{c} {sum(1 for s in signals if cls[s['fecha']][1] == c)} (media "
        + (f"{sum(s['R'] for s in signals if cls[s['fecha']][1] == c) / max(1, sum(1 for s in signals if cls[s['fecha']][1] == c)):+.2f} R)")
        for c in ("POCO", "MUCHO", "NO_EVALUABLE")) if signals else "sin operaciones H1"))

    # 2) Nodos
    node_rows, scales = [], []
    for d, p in days:
        nd = find_nodes(profiles.get(p, {}))
        u = unit_ticks(bars.get(p, []))
        if not u:
            continue
        rt = max(4, int(round(RACE_MULT * u)))
        scales.append((nd["width"], rt, len(nd["HVN"]), len(nd["LVN"])))
        for kind in ("HVN", "LVN", "NEUTRO"):
            for lvl in nd[kind]:
                r = race(bars.get(d, []), lvl, rt)
                if r is not None:
                    node_rows.append(dict(fecha=d, referencia=p, tipo=kind, nivel=lvl, carrera=rt, **r))
    say("")
    say(f"2) NODOS DE VOLUMEN DEL PERFIL PREVIO (primer toque en la RTH siguiente; carrera de {RACE_MULT:g} x rango mediano de 1 min, 30 minutos)")
    if scales:
        say(f"   Escala: tramo mediano {median([s[0] for s in scales]) * TICK:.2f} pts | carrera mediana {median([s[1] for s in scales]) * TICK:.2f} pts | "
            f"nodos por perfil: HVN {median([s[2] for s in scales]):g}, LVN {median([s[3] for s in scales]):g} (medianas)")
    for kind in ("HVN", "NEUTRO", "LVN"):
        g = [r for r in node_rows if r["tipo"] == kind]
        res = [r for r in g if r["result"] in ("FRENA", "ATRAVIESA")]
        k = sum(1 for r in res if r["result"] == "FRENA")
        ci = wilson(k, len(res))
        amb = sum(1 for r in g if r["result"] == "AMBIGUO")
        unr = sum(1 for r in g if r["result"] in ("SIN_RESOLVER", "SIN_LADO"))
        say(f"   {kind:6}: toques {len(g)} | resueltos {len(res)}" + (f" | frena {k} ({k / len(res):.0%}, IC 95 % {ci[0]:.0%}-{ci[1]:.0%})" if res else "")
            + f" | ambiguos {amb} | sin resolver {unr}")
    say("   AMT espera: frena más en HVN que en NEUTRO, y menos en LVN.")
    small = [k for k in ("POCO", "MUCHO") if sum(1 for r in probe_rows if r["clase"] == k and r["desenlace"] != "SIN_RESOLVER") < MIN_N]
    small += [k for k in ("HVN", "NEUTRO", "LVN") if sum(1 for r in node_rows if r["tipo"] == k and r["result"] in ("FRENA", "ATRAVIESA")) < MIN_N]
    if small:
        say(f"MUESTRA INSUFICIENTE en {', '.join(small)} (< {MIN_N} casos): es descriptivo y no permite conclusiones.")

    os.makedirs(out_dir, exist_ok=True)
    px = lambda t: f"{t * TICK:.2f}"
    with open(os.path.join(out_dir, "volumen_sondas.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "fecha", "lado", "sonda_ny", "volumen_5min", "mediana_normal", "rvol", "clase", "desenlace"])
        for r in probe_rows:
            w.writerow([VERSION, r["fecha"], r["lado"], r["ny"], r["vol"], "" if r["med"] is None else f"{r['med']:.1f}",
                        "" if r["rvol"] is None else f"{r['rvol']:.3f}", r["clase"], r["desenlace"]])
    with open(os.path.join(out_dir, "volumen_nodos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "fecha", "referencia", "tipo", "nivel", "carrera_pts", "toque_ny", "llegada", "resultado", "minutos"])
        for r in node_rows:
            w.writerow([VERSION, r["fecha"], r["referencia"], r["tipo"], px(r["nivel"]), px(r["carrera"]), r["ny"], r["side"], r["result"], r["minutes"]])
    with open(os.path.join(out_dir, "volumen_resultados.txt"), "w", encoding="utf-8") as f:
        f.write(f"volumen_amt.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
