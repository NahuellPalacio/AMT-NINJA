"""E1-v2 — ¿QUÉ NIVEL SE TOCA PRIMERO DESPUÉS DE LA RUPTURA DEL IB? Ficha congelada el 29/11/2026 (ver README, "E1-v2").

Es un estudio de NIVELES TOCADOS, no una simulación de la ATM: no hay órdenes, ejecuciones, deslizamiento, cantidades,
comisiones ni stop móvil. "Tocar" un nivel = una operación a ese precio o más allá. Solo registra qué nivel aparece primero.

FICHA (todo en hora de Nueva York, precios en ticks de 0,25):
- IB = máximo (IBH) y mínimo (IBL) RTH de las operaciones entre 09:30:00 y 10:29:59 (columnas ibh/ibl de la historia, mismo
  cálculo que los niveles de NinjaTrader). R = IBH - IBL.
- Ruptura válida: el PRIMER segundo desde las 10:30:00 y antes de las 15:55:00 con máximo >= IBH + 1 tick (arriba) o
  mínimo <= IBL - 1 tick (abajo). Una por día: rupturas posteriores (del mismo lado tras volver adentro, o del otro lado) no
  son eventos nuevos; se anota "rompe_otro_lado". Si ese segundo rompe los dos lados: con operaciones tick por tick se toma el
  lado que rompió primero; sin ellas el día queda fuera como "ruptura_ambigua".
- Se mide desde el segundo de la ruptura (incluido) hasta las 15:55:00 (corte; el último segundo es 15:54:59).
- Objetivo "1,5 x IB" (borde roto + medio IB, igual que E1-v1): arriba T = IBH + techo(0,5 R); abajo T = IBL - techo(0,5 R).
- Stop (precio de referencia: el borde ROTO, hacia adentro del IB), según la opción elegida:
    A  60 % del IB desde el borde roto:            arriba S = IBH - techo(0,6 R); abajo S = IBL + techo(0,6 R)
    B  60 % del IB desde el borde opuesto (= 40 % desde el roto): arriba S = IBH - techo(0,4 R); abajo S = IBL + techo(0,4 R)
    C  mitad del IB (E1-v1):                       arriba S = IBH - techo(0,5 R); abajo S = IBL + techo(0,5 R)
  techo() redondea hacia arriba al tick entero (aritmética entera, sin decimales).
- Categoría (exactamente una por ruptura): OBJETIVO_PRIMERO, STOP_PRIMERO, NINGUNO (ninguno de los dos antes del corte) o
  AMBIGUO. En el segundo de la ruptura el objetivo cuenta (está más allá del borde: vino después de romper); el stop no se
  puede ordenar contra la ruptura con la barra de 1 segundo. Si un segundo contiene objetivo y stop, o el de la ruptura toca
  el stop: se usan las operaciones tick por tick ordenadas cuando existen en la carpeta evidencia (Tick Replay o vivo); si no, AMBIGUO.
- Períodos: "DEC" = sesiones RTH COMPLETAS del contrato MNQ 12-26; "SEP" = las de MNQ 09-26. Se comprueba que no compartan
  sesiones. Las sesiones con datos incompletos se listan aparte y no entran.

Uso:
  python -I -X utf8 tools/e1.py --historia evidencia/historia_niveles.csv --dir evidencia --periodo DEC [--stops A,B,C]
  python -I -X utf8 tools/e1.py --historia evidencia/historia_niveles.csv --dir evidencia --periodo SEP   (solo con la decisión registrada)
  python -I -X utf8 tools/e1.py --autoprueba
"""
import csv
import glob
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import fase_b  # noqa: E402
import segundos  # noqa: E402
import volumen_amt  # noqa: E402

VERSION = "E1-v2"
FROZEN_ON = "2026-11-29"
# Opción de stop para septiembre: None hasta que el usuario decida (ver README). Con None, --periodo SEP se niega a correr.
# Decisión del usuario, 29/11/2026 ~20:35 ART, después de ver diciembre y ANTES de correr E1-v2 en septiembre: A (60 % desde el borde roto).
SEP_STOP = "A"
STOPS = {"A": (6, 10, "60 % del IB desde el borde roto"),
         "B": (4, 10, "60 % del IB desde el borde opuesto (40 % desde el roto)"),
         "C": (5, 10, "mitad del IB (como E1-v1)")}
PERIODS = {"DEC": "MNQ_DEC26", "SEP": "MNQ_SEP26"}
IB_END_S = 3600                   # 10:30:00
CUT_S = fase_b.EXIT_END * 60      # 15:55:00
MIN_N = fase_b.MIN_N
CATS = ("OBJETIVO_PRIMERO", "STOP_PRIMERO", "NINGUNO", "AMBIGUO")


def ceil_frac(r, num, den):
    return (r * num + den - 1) // den


def levels(ibh, ibl, d, stop_key):
    """(objetivo, stop) en ticks para una ruptura en dirección d (+1 arriba, -1 abajo)."""
    r = ibh - ibl
    t = ceil_frac(r, 1, 2)
    num, den, _ = STOPS[stop_key]
    s = ceil_frac(r, num, den)
    return (ibh + t, ibh - s) if d > 0 else (ibl - t, ibl + s)


# ---------------------------------------------------------------- operaciones tick por tick (solo para ordenar un segundo)
class TickSource:
    """Precios en orden de llegada de un segundo RTH, desde los _trades.csv de la carpeta evidencia que cubren esa fecha (capturas en
    vivo o con Tick Replay). Las cargas de MNQHistoria no guardan operaciones: para esas fechas devuelve None."""

    def __init__(self, ev_dir):
        self.ev_dir, self.index, self.cache = ev_dir, None, {}

    def _build_index(self):
        self.index = []
        for path in sorted(glob.glob(os.path.join(self.ev_dir, "*_trades.csv"))):
            if os.path.getsize(path) < 2000 or os.path.basename(path).startswith("SYNTHETIC"):
                continue
            try:
                with open(path, newline="", encoding="utf-8-sig") as f:
                    h = next(csv.reader(f))
                    first = next(csv.reader(f))
                ix = h.index("trade_date")
                with open(path, "rb") as f:
                    f.seek(max(0, os.path.getsize(path) - 4096))
                    tail = f.read().decode("utf-8", "replace").splitlines()
                last = next(csv.reader([tail[-1]])) if tail else first
                self.index.append((first[ix], last[ix] if len(last) == len(h) else "9999-12-31", path))
            except (StopIteration, ValueError, OSError):
                continue

    def prices(self, trade_date, ny_second):
        """Lista de precios (ticks) de las operaciones válidas de ese segundo, en orden; None si ninguna captura lo cubre."""
        key = (trade_date, ny_second)
        if key in self.cache:
            return self.cache[key]
        if self.index is None:
            self._build_index()
        out = None
        nyc = segundos._NyCache()
        for d0, d1, path in self.index:
            if not (d0 <= trade_date <= d1):
                continue
            got, seen = [], False
            with open(path, newline="", encoding="utf-8-sig") as f:
                r = csv.reader(f)
                h = next(r)
                ix = {k: i for i, k in enumerate(h)}
                for row in r:
                    if len(row) != len(h) or row[ix["trade_date"]] != trade_date:
                        continue
                    ny, _, seg = nyc.get(row[ix["utc"]])
                    s = ny.strftime("%Y-%m-%d %H:%M:%S")
                    if s < ny_second:
                        continue
                    if s > ny_second:
                        if seen:
                            break
                        continue
                    t = segundos.tick(row[ix["price"]])
                    if seg == "RTH" and int(row[ix["volume"]]) > 0 and t is not None and t > 0:
                        got.append(t)
                        seen = True
            if got:
                out = got
                break
        self.cache[key] = out
        return out


def order_in_ticks(prices, d, target, stop, after_break=None):
    """Primer nivel tocado dentro del segundo según las operaciones ordenadas. after_break = nivel de ruptura (el segundo de
    la ruptura: solo cuenta lo que pasa después de la primera operación más allá del borde). Devuelve 'OBJETIVO', 'STOP' o None."""
    started = after_break is None
    for p in prices:
        if not started:
            if (p >= after_break) if d > 0 else (p <= after_break):
                started = True
            else:
                continue
        if (p >= target) if d > 0 else (p <= target):
            return "OBJETIVO"
        if (p <= stop) if d > 0 else (p >= stop):
            return "STOP"
    return None


def first_side_in_ticks(prices, ibh, ibl):
    for p in prices:
        if p >= ibh + 1:
            return +1
        if p <= ibl - 1:
            return -1
    return None


# ---------------------------------------------------------------- un día
def e1_day(secs, ibh, ibl, stop_key, ticks=None, trade_date=""):
    """(evento dict | None, motivo). ticks: TickSource o None."""
    first = None
    for i, b in enumerate(secs):
        if b.s < IB_END_S:
            continue
        if b.s >= CUT_S:
            break
        up, dn = b.h >= ibh + 1, b.l <= ibl - 1
        if up and dn:
            pr = ticks.prices(trade_date, b.ny) if ticks else None
            side = first_side_in_ticks(pr, ibh, ibl) if pr else None
            if side is None:
                return None, "ruptura_ambigua"
            first = (i, side, "TICKS")
            break
        if up or dn:
            first = (i, +1 if up else -1, "SEGUNDOS")
            break
    if first is None:
        return None, "sin_ruptura"
    i, d, how = first
    target, stop = levels(ibh, ibl, d, stop_key)
    brk = ibh + 1 if d > 0 else ibl - 1
    res, at = "NINGUNO", None
    for j in range(i, len(secs)):
        x = secs[j]
        if x.s >= CUT_S:
            break
        tg = x.h >= target if d > 0 else x.l <= target
        st = x.l <= stop if d > 0 else x.h >= stop
        if j == i:
            if not st:
                if tg:
                    res, at = "OBJETIVO_PRIMERO", x
                    break
                continue
        elif tg and not st:
            res, at = "OBJETIVO_PRIMERO", x
            break
        elif st and not tg:
            res, at = "STOP_PRIMERO", x
            break
        elif not tg and not st:
            continue
        # el orden dentro del segundo hace falta: segundo de la ruptura con el stop tocado, o segundo con los dos niveles
        pr = ticks.prices(trade_date, x.ny) if ticks else None
        o = order_in_ticks(pr, d, target, stop, brk if j == i else None) if pr else None
        if o == "OBJETIVO":
            res, at, how = "OBJETIVO_PRIMERO", x, "TICKS"
            break
        if o == "STOP":
            res, at, how = "STOP_PRIMERO", x, "TICKS"
            break
        if pr and j == i and o is None:
            continue          # con ticks: después de la ruptura no tocó ninguno en ese segundo
        res, at = "AMBIGUO", x
        break
    other = any((x.l <= ibl - 1 if d > 0 else x.h >= ibh + 1) for x in secs[i + 1:] if x.s < CUT_S)
    return dict(lado="ARRIBA" if d > 0 else "ABAJO", direction=d, ibh=ibh, ibl=ibl, rango_ib=ibh - ibl, ruptura_ny=secs[i].ny,
                objetivo=target, stop=stop, resultado=res, fin_ny=at.ny if at else "", resuelto_con=how,
                rompe_otro_lado=int(other)), "evento"


# ---------------------------------------------------------------- períodos
def load_rth(hist_path):
    with open(hist_path, newline="", encoding="utf-8") as f:
        return {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}


def period_sets(rth):
    """{periodo: [fechas COMPLETAS con segundos]} y {periodo: [(fecha, motivo)]} para los días hábiles sin sesión válida."""
    sets, incomplete = {}, {}
    for p, c in PERIODS.items():
        dates = sorted(d for d, r in rth.items() if r.get("contrato") == c)
        ok = [d for d in dates if rth[d]["estado"] == "COMPLETO" and rth[d].get("segundos") and rth[d]["ibh"] and rth[d]["ibl"]]
        sets[p] = ok
        bad = []
        if dates:
            d0, d1 = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
            x = d0
            while x <= d1:
                k = x.isoformat()
                if x.weekday() < 5 and k not in ok:
                    r = rth.get(k)
                    bad.append((k, (r["estado"] + (" " + r["motivo"] if r.get("motivo") else "")) if r else "sin sesión RTH en la historia"))
                x += timedelta(days=1)
        incomplete[p] = bad
    return sets, incomplete


def check_disjoint(sets):
    a, b = set(sets["DEC"]), set(sets["SEP"])
    shared = sorted(a & b)
    ranges_ok = not a or not b or max(b) < min(a) or max(a) < min(b)
    return shared, ranges_ok


def reference(stop_key):
    """Probabilidad de tocar primero el objetivo si el precio se mueve al azar: distancia al stop / (objetivo + stop)."""
    num, den, _ = STOPS[stop_key]
    return (num / den) / (0.5 + num / den)


def excursions(secs, ev):
    """Para una ruptura: minutos hasta las 15:55 y excursiones desde el borde roto hasta el corte, en unidades de IB.
    a_favor = cuánto se alejó del IB a favor de la ruptura; en_contra = cuánto volvió hacia adentro del IB (negativo si nunca
    volvió al borde). Se mide desde el segundo de la ruptura (incluido) hasta las 15:54:59."""
    d, r = ev["direction"], ev["rango_ib"]
    edge = ev["ibh"] if d > 0 else ev["ibl"]
    i0 = next(i for i, x in enumerate(secs) if x.ny == ev["ruptura_ny"])
    hi, lo, hi_ny, lo_ny, last = None, None, "", "", None
    for x in secs[i0:]:
        if x.s >= CUT_S:
            break
        if hi is None or x.h > hi:
            hi, hi_ny = x.h, x.ny
        if lo is None or x.l < lo:
            lo, lo_ny = x.l, x.ny
        last = x.c
    fav, fav_ny, adv = ((hi - edge, hi_ny, edge - lo) if d > 0 else (edge - lo, lo_ny, hi - edge))
    left = CUT_S - secs[i0].s                      # segundos exactos desde el segundo de la ruptura hasta las 15:55:00
    return dict(segundos_hasta_corte=left, tiempo_hasta_corte=hms(left), minutos_hasta_corte=round(left / 60, 1),
                a_favor_ticks=fav, en_contra_ticks=adv, a_favor_ib=fav / r, hora_max_a_favor=fav_ny, en_contra_ib=adv / r,
                cierre_1554_ib=(last - edge) * d / r, objetivo_ib=ceil_frac(r, 1, 2) / r, stop_ib=ceil_frac(r, 6, 10) / r)


def hms(s):
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def joint_count(group, fav_max=(30, 100), adv_min=(47, 100)):
    """Cuántas rupturas cumplen A LA VEZ a favor <= 0,30 IB y en contra >= 0,47 IB, con aritmética entera sobre los ticks (sin redondeo):
    a_favor / R <= 30/100  <=>  100 * a_favor <= 30 * R."""
    return [e for e in group if fav_max[1] * e["a_favor_ticks"] <= fav_max[0] * e["rango_ib"] and adv_min[1] * e["en_contra_ticks"] >= adv_min[0] * e["rango_ib"]]


def write_summary(ev_dir, out_dir):
    """e1v2_resumen.csv (lo lee MNQMapa): con el stop decidido, objetivo primero / resueltas por contrato y en total, y el estado de
    validación (2 contratos, 30+ resueltas en cada uno e IC 95 % del mismo lado de la referencia sin ventaja)."""
    if SEP_STOP is None:
        return None
    ref = reference(SEP_STOP)
    per = {}
    counts = {}
    for p in PERIODS:
        path = os.path.join(ev_dir, f"e1v2_{p}_eventos.csv")
        if not os.path.exists(path):
            continue
        with open(path, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["stop"] == SEP_STOP]
        k = sum(1 for r in rows if r["resultado"] == "OBJETIVO_PRIMERO")
        n = k + sum(1 for r in rows if r["resultado"] == "STOP_PRIMERO")
        per[PERIODS[p]] = (k, n)
        for r in rows:
            counts[r["resultado"]] = counts.get(r["resultado"], 0) + 1
    if not per:
        return None
    out = [["version", "estudio", "division", "valor", "sigue", "resueltos", "ic_bajo", "ic_alto"]]

    def row(div, val, k, n):
        lo, hi = volumen_amt.wilson(k, n) if n else (None, None)
        out.append([VERSION, "E1-v2", div, val, k, n, f"{lo:.3f}" if n else "", f"{hi:.3f}" if n else ""])
        return lo, hi
    tk = sum(v[0] for v in per.values())
    tn = sum(v[1] for v in per.values())
    row("TODOS", "TODOS", tk, tn)
    sides = []
    for c, (k, n) in sorted(per.items()):
        lo, hi = row("contrato", c, k, n)
        sides.append(None if n < MIN_N else (1 if lo > ref else (-1 if hi < ref else 0)))
    state = "NO_VALIDADO"
    if len(sides) >= 2 and all(s == 1 for s in sides):
        state = "VALIDADO_OBJETIVO"
    elif len(sides) >= 2 and all(s == -1 for s in sides):
        state = "VALIDADO_STOP"
    row("estado", state, tk, tn)
    out.append([VERSION, "E1-v2", "referencia_sin_ventaja", f"{ref:.3f}", 0, 0, "", ""])
    # Conteos de todas las rupturas (lectura principal del panel de MNQMapa): sigue = casos de esa categoría, resueltos = rupturas.
    total = sum(counts.values())
    for cat in ["RUPTURAS"] + list(CATS):
        out.append([VERSION, "E1-v2", "conteo", cat, total if cat == "RUPTURAS" else counts.get(cat, 0), total, "", ""])
    with open(os.path.join(out_dir, "e1v2_resumen.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(out)
    return state, tk, tn, ref, per


def run(hist_path, ev_dir, period, stop_keys, out_dir):
    rth = load_rth(hist_path)
    sets, incomplete = period_sets(rth)
    shared, ranges_ok = check_disjoint(sets)
    dates = sets[period]
    secs = segundos.load_for(hist_path, ev_dir, set(dates))
    ticks = TickSource(ev_dir)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"{VERSION} (ficha congelada {FROZEN_ON}) — niveles tocados después de la ruptura del IB. NO simula la ATM.")
    say(f"Período {period} = contrato {PERIODS[period]}: {len(dates)} sesiones RTH COMPLETAS con segundos"
        + (f" ({dates[0]} a {dates[-1]})" if dates else ""))
    say(f"Conjuntos DEC ({len(sets['DEC'])}) y SEP ({len(sets['SEP'])}): sesiones compartidas {len(shared)}"
        + ("" if not shared else " " + ", ".join(shared)) + f" | rangos de fechas separados: {'sí' if ranges_ok else 'NO'}")
    say(f"Días hábiles del período sin sesión válida (no entran): {len(incomplete[period])}"
        + ("" if not incomplete[period] else " — " + "; ".join(f"{d} {m}" for d, m in incomplete[period])))
    rows, day_rows, open_rows = [], [], []
    for key in stop_keys:
        evs, why = [], {}
        for d in dates:
            r = rth[d]
            ev, reason = e1_day(secs.get(d, []), fase_b.tk(r["ibh"]), fase_b.tk(r["ibl"]), key, ticks, d)
            if ev is None:
                why[reason] = why.get(reason, 0) + 1
                day_rows.append([VERSION, key, period, r.get("contrato", ""), d, reason])
                continue
            ev.update(fecha=d, contrato=r.get("contrato", ""))
            evs.append(ev)
            rows.append([VERSION, key, period, ev["contrato"], d, ev["lado"], segundos.px(ev["ibh"]), segundos.px(ev["ibl"]), ev["rango_ib"],
                         ev["ruptura_ny"], segundos.px(ev["objetivo"]), segundos.px(ev["stop"]), ev["resultado"], ev["fin_ny"],
                         ev["resuelto_con"], ev["rompe_otro_lado"]])
        n = {c: sum(1 for e in evs if e["resultado"] == c) for c in CATS}
        res = n["OBJETIVO_PRIMERO"] + n["STOP_PRIMERO"]
        say("")
        say(f"Stop {key}: {STOPS[key][2]}")
        say(f"   Rupturas válidas: {len(evs)} de {len(dates)} sesiones | sin evento: "
            + (", ".join(f"{k}={v}" for k, v in sorted(why.items())) or "ninguno"))
        for c in CATS:
            say(f"   {c:17} {n[c]:3d} ({n[c] / len(evs):4.0%} de las rupturas)" if evs else f"   {c:17} 0")
        if res:
            lo, hi = volumen_amt.wilson(n["OBJETIVO_PRIMERO"], res)
            say(f"   Objetivo primero entre las resueltas: {n['OBJETIVO_PRIMERO']}/{res} = {n['OBJETIVO_PRIMERO'] / res:.1%} "
                f"(IC 95 % {lo:.0%}-{hi:.0%})" + (" | MUESTRA CHICA" if res < MIN_N else ""))
        by_tick = sum(1 for e in evs if e["resuelto_con"] == "TICKS")
        say(f"   Resueltas con operaciones tick por tick: {by_tick} | lados: arriba {sum(1 for e in evs if e['direction'] > 0)}, "
            f"abajo {sum(1 for e in evs if e['direction'] < 0)} | referencia sin ventaja {reference(key):.0%}")
        # Rupturas sin resolver: cuánto tiempo tuvieron y cuánto se movieron (descriptivo; no cambia la ficha)
        none = [e for e in evs if e["resultado"] == "NINGUNO"]
        if none:
            for e in none:
                x = excursions(secs[e["fecha"]], e)
                e.update(x)
                open_rows.append([VERSION, key, period, e["contrato"], e["fecha"], e["lado"], e["ruptura_ny"][11:], x["minutos_hasta_corte"],
                                  x["segundos_hasta_corte"], x["tiempo_hasta_corte"],
                                  f"{x['a_favor_ib']:.3f}", x["hora_max_a_favor"][11:], f"{x['en_contra_ib']:.3f}", f"{x['cierre_1554_ib']:.3f}",
                                  f"{x['objetivo_ib']:.3f}", f"{x['stop_ib']:.3f}", e["rango_ib"], x["a_favor_ticks"], x["en_contra_ticks"]])
            secs_left = sorted(e["segundos_hasta_corte"] for e in none)
            # Tiempo disponible al segundo (de la ruptura a las 15:55:00); los cortes se comparan en segundos, sin redondear minutos.
            buckets = [("menos de 1 h", lambda s: s < 3600), ("1 a 3 h", lambda s: 3600 <= s < 3 * 3600), ("3 h o más", lambda s: s >= 3 * 3600)]
            say(f"   Sin resolver ({len(none)}): tiempo hasta las 15:55 mediana {hms(secs_left[len(secs_left) // 2])} (de {hms(secs_left[0])} a {hms(secs_left[-1])}) | "
                + " | ".join(f"{name}: {sum(1 for s in secs_left if f(s))}" for name, f in buckets)
                + f" | de ellas, 3 h 30 min o más: {sum(1 for s in secs_left if s >= 3 * 3600 + 1800)}")
            long_ = [e for e in none if e["segundos_hasta_corte"] >= 3 * 3600]
            both = joint_count(long_)
            say(f"   Con 3 h o más: a favor <= 0,30 IB y en contra >= 0,47 IB A LA VEZ: {len(both)} de {len(long_)} (con ticks, sin redondeo)"
                + (" — " + ", ".join(e["fecha"] for e in both) if both else ""))
            for name, f in buckets:
                grp = [e for e in none if f(e["segundos_hasta_corte"])]
                if grp:
                    fav = sorted(e["a_favor_ib"] for e in grp)
                    adv = sorted(e["en_contra_ib"] for e in grp)
                    if len(grp) <= 3:     # con pocos casos se listan los valores (una "mediana" de 2 confunde)
                        say(f"      {name:12} {len(grp):2d} rupturas | a favor (IB) {', '.join(f'{v:.2f}' for v in fav)} | "
                            f"en contra (IB) {', '.join(f'{v:.2f}' for v in adv)}")
                    else:                 # mediana superior: el valor del medio (o el de arriba de los dos centrales)
                        say(f"      {name:12} {len(grp):2d} rupturas | a favor (IB) mediana {fav[len(fav) // 2]:.2f}, máx {fav[-1]:.2f} | "
                            f"en contra (IB) mediana {adv[len(adv) // 2]:.2f}, máx {adv[-1]:.2f}")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"e1v2_{period}")
    with open(base + "_eventos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "stop", "periodo", "contrato", "fecha", "lado", "ibh", "ibl", "rango_ib_ticks", "ruptura_ny", "objetivo", "stop_precio",
                    "resultado", "fin_ny", "resuelto_con", "rompe_otro_lado"])
        w.writerows(rows)
    with open(base + "_dias_sin_evento.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "stop", "periodo", "contrato", "fecha", "motivo"])
        w.writerows(day_rows)
    with open(base + "_sin_resolver.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "stop", "periodo", "contrato", "fecha", "lado", "ruptura_ny", "minutos_hasta_1555", "segundos_hasta_1555", "tiempo_hasta_1555",
                    "a_favor_ib", "hora_max_a_favor", "en_contra_ib", "cierre_1554_ib", "objetivo_ib", "stop_ib", "rango_ib_ticks", "a_favor_ticks", "en_contra_ticks"])
        w.writerows(open_rows)
    summ = write_summary(out_dir, out_dir)
    if summ:
        state, tk, tn, ref, per = summ
        say("")
        say(f"Resumen E1-v2 con el stop decidido ({SEP_STOP}) para MNQMapa: {tk}/{tn} objetivo primero entre resueltas"
            + (f" = {tk / tn:.0%}" if tn else "") + f" | por contrato: " + ", ".join(f"{c} {k}/{n}" for c, (k, n) in sorted(per.items()))
            + f" | referencia {ref:.1%} | {state}")
    with open(base + "_resultados.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Archivos: {base}_resultados.txt, {base}_eventos.csv, {base}_dias_sin_evento.csv, {base}_sin_resolver.csv, e1v2_resumen.csv")
    return 0 if not shared and ranges_ok else 1


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def sb(s, h, l):
        b = segundos.SBar()
        hh, rem = divmod(segundos.RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", l, h, l, h
        return b

    class FakeTicks:
        def __init__(self, m): self.m = m
        def prices(self, d, ny): return self.m.get(ny)

    # IB 1000-1100 (R = 100): objetivo arriba 1150, abajo 950; stops A 1040/1060, B 1060/1040, C 1050/1050
    check(levels(1100, 1000, +1, "A") == (1150, 1040) and levels(1100, 1000, -1, "A") == (950, 1060), "niveles A")
    check(levels(1100, 1000, +1, "B") == (1150, 1060) and levels(1100, 1000, -1, "B") == (950, 1040), "niveles B")
    check(levels(1100, 1000, +1, "C") == (1150, 1050) and levels(1100, 1000, -1, "C") == (950, 1050), "niveles C")
    # R impar (101): techo(50,5) = 51, techo(60,6) = 61, techo(40,4) = 41
    check(levels(1101, 1000, +1, "A") == (1152, 1040) and levels(1101, 1000, -1, "B") == (949, 1041), "redondeo hacia arriba con R impar")
    # C = E1-v1: v1 compara contra la mitad exacta (1050,5 con R = 101): l <= 1050,5 equivale a l <= 1050 = IBH - techo(R/2)
    check(levels(1101, 1000, +1, "C")[1] == 1050 and levels(1101, 1000, -1, "C")[1] == 1051, "C reproduce la mitad de E1-v1")

    ib = [sb(0, 1060, 1040), sb(600, 1100, 1050), sb(1200, 1090, 1000), sb(3599, 1050, 1010)]
    win = ib + [sb(3700, 1099, 1050), sb(3800, 1101, 1095), sb(4000, 1150, 1100)]
    ev, _ = e1_day(win, 1100, 1000, "A")
    check(ev and ev["resultado"] == "OBJETIVO_PRIMERO" and ev["ruptura_ny"].endswith("10:33:20") and ev["fin_ny"].endswith("10:36:40"), "arriba: objetivo primero")
    lose = ib + [sb(3800, 1101, 1095), sb(4000, 1149, 1041), sb(4100, 1060, 1040), sb(4200, 1160, 1100)]
    check(e1_day(lose, 1100, 1000, "A")[0]["resultado"] == "STOP_PRIMERO", "arriba: 1149 no llega; 1040 toca el stop A")
    check(e1_day(lose, 1100, 1000, "C")[0]["resultado"] == "STOP_PRIMERO" and e1_day(lose, 1100, 1000, "C")[0]["fin_ny"].endswith("10:36:40"),
          "con C el stop (1050) se toca antes, a las 10:36:40")
    check(e1_day(lose[:7], 1100, 1000, "A")[0]["resultado"] == "STOP_PRIMERO" and e1_day(lose[:6], 1100, 1000, "A")[0]["resultado"] == "NINGUNO",
          "sin tocar ninguno hasta el final: NINGUNO")
    down = ib + [sb(3650, 1030, 999), sb(3700, 1000, 950)]
    ev, _ = e1_day(down, 1100, 1000, "B")
    check(ev["lado"] == "ABAJO" and ev["resultado"] == "OBJETIVO_PRIMERO" and ev["objetivo"] == 950 and ev["stop"] == 1040, "abajo: objetivo 950 primero (stop B 1040)")
    both = ib + [sb(3800, 1101, 1095), sb(3900, 1150, 1040)]
    check(e1_day(both, 1100, 1000, "A")[0]["resultado"] == "AMBIGUO", "un segundo con objetivo y stop, sin ticks: AMBIGUO")
    t = FakeTicks({both[-1].ny: [1100, 1045, 1040, 1150]})
    check(e1_day(both, 1100, 1000, "A", t, "x")[0]["resultado"] == "STOP_PRIMERO" and e1_day(both, 1100, 1000, "A", t, "x")[0]["resuelto_con"] == "TICKS",
          "con ticks ordenados: el stop llegó primero")
    brk_stop = ib + [sb(3800, 1101, 1040)]
    check(e1_day(brk_stop, 1100, 1000, "A")[0]["resultado"] == "AMBIGUO", "el segundo de la ruptura toca el stop: AMBIGUO sin ticks")
    t2 = FakeTicks({brk_stop[-1].ny: [1040, 1060, 1101, 1099]})
    ev, _ = e1_day(brk_stop + [sb(3900, 1150, 1100)], 1100, 1000, "A", t2, "x")
    check(ev["resultado"] == "OBJETIVO_PRIMERO", "con ticks: el stop fue ANTES de la ruptura; sigue la carrera y llega al objetivo")
    t3 = FakeTicks({brk_stop[-1].ny: [1060, 1101, 1040]})
    check(e1_day(brk_stop, 1100, 1000, "A", t3, "x")[0]["resultado"] == "STOP_PRIMERO", "con ticks: el stop fue DESPUÉS de la ruptura")
    two = ib + [sb(3800, 1101, 999)]
    check(e1_day(two, 1100, 1000, "A") == (None, "ruptura_ambigua"), "rompe los dos lados en el mismo segundo sin ticks: fuera")
    t4 = FakeTicks({two[-1].ny: [1050, 999, 1101]})
    check(e1_day(two, 1100, 1000, "A", t4, "x")[0]["lado"] == "ABAJO", "con ticks: rompió primero abajo")
    late = ib + [sb(23100, 1200, 1100)]
    check(e1_day(late, 1100, 1000, "A") == (None, "sin_ruptura"), "una ruptura a las 15:55 ya no cuenta")
    early = [sb(0, 1060, 1040), sb(1800, 1101, 999), sb(3599, 1100, 1000), sb(3600, 1100, 1000)]
    check(e1_day(early, 1100, 1000, "A") == (None, "sin_ruptura"), "romper antes de las 10:30 no es ruptura del IB")
    rep = ib + [sb(3800, 1101, 1095), sb(3900, 1099, 1060), sb(4000, 1101, 1090), sb(4100, 1060, 999), sb(4200, 1150, 1100)]
    ev, _ = e1_day(rep, 1100, 1000, "A")
    check(ev["ruptura_ny"].endswith("10:33:20") and ev["rompe_otro_lado"] == 1 and ev["resultado"] == "STOP_PRIMERO",
          "rupturas repetidas: cuenta la primera; el otro lado queda anotado")
    check(abs(reference("A") - 6 / 11) < 1e-12 and abs(reference("B") - 4 / 9) < 1e-12 and reference("C") == 0.5, "referencias sin ventaja 55 / 44 / 50 %")
    open_day = ib + [sb(3800, 1101, 1095), sb(5000, 1140, 1100), sb(9000, 1110, 1070)]
    open_day[-1].c = 1120
    ev, _ = e1_day(open_day, 1100, 1000, "A")
    x = excursions(open_day, dict(ev, rango_ib=100))
    check(ev["resultado"] == "NINGUNO" and x["minutos_hasta_corte"] == 321.7 and abs(x["a_favor_ib"] - 0.40) < 1e-9 and abs(x["en_contra_ib"] - 0.30) < 1e-9
          and abs(x["cierre_1554_ib"] - 0.20) < 1e-9 and x["hora_max_a_favor"].endswith("10:53:20") and x["objetivo_ib"] == 0.5 and x["stop_ib"] == 0.6,
          "sin resolver: 321,7 min hasta el corte, 0,40 IB a favor (10:53:20), 0,30 en contra, cierre +0,20")
    check(x["segundos_hasta_corte"] == 19300 and x["tiempo_hasta_corte"] == "5:21:40" and x["a_favor_ticks"] == 40 and x["en_contra_ticks"] == 30,
          "tiempo al segundo (10:33:20 -> 15:55:00 = 5:21:40) y excursiones en ticks")
    left_1108 = CUT_S - ((12 * 60 + 25 - (9 * 60 + 30)) * 60 + 25)
    check(hms(left_1108) == "3:29:35" and left_1108 >= 3 * 3600 and left_1108 < 3 * 3600 + 1800, "11/08: 12:25:25 -> 15:55:00 = 3:29:35 (3 h sí, 3 h 30 min no)")
    jc = [dict(rango_ib=100, a_favor_ticks=30, en_contra_ticks=47), dict(rango_ib=100, a_favor_ticks=31, en_contra_ticks=60),
          dict(rango_ib=782, a_favor_ticks=233, en_contra_ticks=367), dict(rango_ib=782, a_favor_ticks=233, en_contra_ticks=368)]
    check([jc.index(e) for e in joint_count(jc)] == [0, 3], "a la vez <= 0,30 y >= 0,47 con ticks: 30/100 y 47/100 entran; 367/782 = 0,4693 no; 368/782 sí")
    check(check_disjoint({"DEC": ["2026-09-14", "2026-09-15"], "SEP": ["2026-09-11"]}) == ([], True)
          and check_disjoint({"DEC": ["2026-09-11"], "SEP": ["2026-09-11"]})[0] == ["2026-09-11"], "control de sesiones compartidas")
    print(f"AUTOPRUEBA e1 ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv:
        return 1 if self_test() else 0
    if "--historia" not in argv or "--periodo" not in argv:
        print(__doc__)
        return 2
    hist = argv[argv.index("--historia") + 1]
    ev = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist)
    out = argv[argv.index("--salida") + 1] if "--salida" in argv else ev
    period = argv[argv.index("--periodo") + 1].upper()
    if period not in PERIODS:
        print("período desconocido: " + period)
        return 2
    if period == "SEP":
        if SEP_STOP is None:
            print("SEPTIEMBRE BLOQUEADO: falta registrar la decisión del stop (A, B o C) en tools/e1.py (SEP_STOP) y en el README.")
            return 3
        keys = [SEP_STOP]
    else:
        keys = argv[argv.index("--stops") + 1].upper().split(",") if "--stops" in argv else list(STOPS)
    if any(k not in STOPS for k in keys):
        print("stop desconocido")
        return 2
    return run(hist, ev, period, keys, out)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
