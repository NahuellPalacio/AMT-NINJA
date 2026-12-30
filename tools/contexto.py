"""CONTEXTO AMT (CTX-v1) — ¿qué historia trae el precio a las 09:30 ET? Medición descriptiva, separada de E1. NO envía órdenes.

Lectura de cada fecha operativa D, solo con información disponible a las 09:30 ET (mismo texto que MNQMapa, src/MapaCore.cs
AmtContext; "mnq.ps1 probar" compara los dos):
- Ayer (P = día hábil anterior) y anteayer (P2 = día hábil anterior a P): POC, VAH, VAL, máximo y mínimo RTH de sesiones
  COMPLETAS del mismo contrato que D (columnas de la historia: el mismo perfil de 1 tick, 09:30-16:00 ET y área de valor del
  70 % que dibuja NinjaTrader).
  * Desplazamiento del POC = POC(P) - POC(P2), en ticks.
  * Solapamiento de las áreas de valor = ticks de precio comunes a [VAL, VAH] de P y de P2 (bordes incluidos), en % del ancho
    del área de valor de P (VAH - VAL + 1 ticks), redondeado al entero. Relación: igual, más arriba / más abajo sin
    superposición, adentro del de anteayer, envuelve al de anteayer, superpuesto y más arriba / más abajo (por el VAH).
- Noche (18:00 ET del día anterior a 09:30 ET, barras de 1 minuto del segmento ETH de D): visita al POC, VAH y VAL de ayer =
  el rango acumulado desde el inicio de la noche contiene el nivel; primera visita = ese minuto; lado = de qué lado del nivel
  fue la primera operación de la noche. Noche completa = primera operación en el minuto 18:05 o antes y última en 09:25 o
  después. Si no está completa, un nivel sin visita dice "sin datos" (no "sin visitar").
- Apertura = primera operación RTH. Ubicación respecto del rango y del valor de ayer, y distancias en ticks a POC, VAH y VAL.
Primer estudio después de abrir (aperturas DEBAJO del VAL de ayer): primer cierre de 5 minutos (barras alineadas a 09:30 que
terminan hasta las 10:25) dentro del área de valor de ayer [VAL, VAH]. Desde ese cierre hasta las 10:30:00, con barras de 1
segundo: POC_PRIMERO si se negocia en el POC de ayer o arriba antes que debajo del VAL (VAL - 1 tick); VAL_PRIMERO al revés;
NINGUNO si a las 10:30 no pasó; AMBIGUO si un segundo contiene los dos y no hay operaciones tick por tick para ordenarlo (el
mismo criterio de E1). Aparte: aperturas que nunca confirmaron el reingreso y reingresos que ya cerraron en el POC o arriba.

Uso:
  python -I -X utf8 tools/contexto.py --historia evidencia/historia_niveles.csv --dir evidencia [--salida evidencia]
  python -I -X utf8 tools/contexto.py --exportar-cruce <carpeta> --historia ... --dir ...   (casos reales para ContextCheck)
  python -I -X utf8 tools/contexto.py --generar-cruce <carpeta> [--casos 400]               (casos sintéticos para ContextCheck)
  python -I -X utf8 tools/contexto.py --comparar-cruce <carpeta>
  python -I -X utf8 tools/contexto.py --sesion 2026-11-24 --historia ... --dir ...                 (una sesión reconstruida paso a paso)
  python -I -X utf8 tools/contexto.py --autoprueba
"""
import csv
import os
import random
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import amt_levels  # noqa: E402
import e1  # noqa: E402
import fase_b  # noqa: E402
import segundos  # noqa: E402
import setups  # noqa: E402

VERSION = "CTX-v1"
CONFIRM_LAST_END = 55            # minutos desde las 09:30: la barra de confirmación termina hasta las 10:25
RACE_END_S = 3600                # 10:30:00
CATS = ("POC_PRIMERO", "VAL_PRIMERO", "NINGUNO", "AMBIGUO")


# ---------------------------------------------------------------- lectura (espejo de AmtContext en src/MapaCore.cs)
class Lv:
    __slots__ = ("ok", "date", "poc", "vah", "val", "high", "low")

    def __init__(self, ok=False, date_=None, poc=0, vah=0, val=0, high=0, low=0):
        self.ok, self.date, self.poc, self.vah, self.val, self.high, self.low = ok, date_, poc, vah, val, high, low


class Visit:
    __slots__ = ("name", "level", "visited", "first", "side")

    def __init__(self, name, level):
        self.name, self.level, self.visited, self.first, self.side = name, level, False, None, 0


class Visits:
    """Espejo de OvernightVisits: add(ny 'YYYY-MM-DD HH:MM', apertura, máximo, mínimo) en orden."""

    def __init__(self, poc, vah, val):
        self.poc, self.vah, self.val = Visit("POC", poc), Visit("VAH", vah), Visit("VAL", val)
        self.has, self.first_px, self.low, self.high, self.first_ny, self.last_ny = False, 0, 0, 0, None, None

    def add(self, ny, o, h, l):
        m = ny[:16]
        if not self.has:
            self.has, self.first_px, self.low, self.high, self.first_ny = True, o, l, h, m
        else:
            self.low, self.high = min(self.low, l), max(self.high, h)
        if self.last_ny is None or m > self.last_ny:
            self.last_ny = m
        for v in (self.poc, self.vah, self.val):
            if not v.visited and self.low <= v.level <= self.high:
                v.visited, v.first = True, m
                v.side = 1 if self.first_px > v.level else (-1 if self.first_px < v.level else 0)


def night_complete(n, d):
    if n is None or not n.has:
        return False
    prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    return n.first_ny <= f"{prev} 18:05" and n.last_ny >= f"{d} 09:25"


def overlap_ticks(a, b):
    return max(0, min(a.vah, b.vah) - max(a.val, b.val) + 1)


def overlap_pct(p, p2):
    w = p.vah - p.val + 1
    return 0 if w <= 0 else (200 * overlap_ticks(p, p2) + w) // (2 * w)


def relation(p, p2):
    if p.val == p2.val and p.vah == p2.vah:
        return "igual al de anteayer"
    if p.val > p2.vah:
        return "más arriba, sin superposición"
    if p.vah < p2.val:
        return "más abajo, sin superposición"
    if p.val >= p2.val and p.vah <= p2.vah:
        return "adentro del de anteayer"
    if p.val <= p2.val and p.vah >= p2.vah:
        return "envuelve al de anteayer"
    return "superpuesto y más arriba" if p.vah > p2.vah else "superpuesto y más abajo"


def signed(d):
    return "0" if d == 0 else f"{d:+d}"


def location(open_, p):
    if open_ > p.high:
        return "ARRIBA_DEL_RANGO"
    if open_ < p.low:
        return "DEBAJO_DEL_RANGO"
    if open_ > p.vah:
        return "ARRIBA_DEL_VAH"
    if open_ < p.val:
        return "DEBAJO_DEL_VAL"
    return "DENTRO_DEL_VALOR"


LOC_TEXT = {"ARRIBA_DEL_RANGO": "Abrió arriba del rango de ayer", "DEBAJO_DEL_RANGO": "Abrió debajo del rango de ayer",
            "ARRIBA_DEL_VAH": "Abrió arriba del VAH de ayer, dentro de su rango", "DEBAJO_DEL_VAL": "Abrió debajo del VAL de ayer, dentro de su rango",
            "DENTRO_DEL_VALOR": "Abrió dentro del valor de ayer"}


def open_text(open_, p):
    return (LOC_TEXT[location(open_, p)] + f" (POC {signed(open_ - p.poc)}, VAH {signed(open_ - p.vah)}, VAL {signed(open_ - p.val)} ticks).")


def join_names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " y " + names[-1]


def night_text(n, d, in_progress=False):
    if n is None or not n.has:
        return "Noche: sin datos."
    complete = night_complete(n, d)
    prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    live = not complete and in_progress and n.first_ny <= f"{prev} 18:05"
    items, rest = [], []
    for v in (n.poc, n.vah, n.val):
        if not v.visited:
            rest.append(v.name)
            continue
        side = "desde arriba" if v.side > 0 else ("desde abajo" if v.side < 0 else "(la noche abrió en el nivel)")
        items.append(f"{v.name} visitado {v.first[11:16]} ET {side}")
    if rest:
        items.append(join_names(rest) + (" sin visitar" if complete else (" todavía sin visitar" if live else " sin datos")))
    return "Noche: " + "; ".join(items) + ("" if complete else (" (noche en curso)" if live else " (datos nocturnos incompletos)")) + "."


def ddmm(iso):
    return iso[8:10] + "/" + iso[5:7]


def prior_text(p, p2):
    if not p2.ok:
        return f"Anteayer ({ddmm(p2.date)}) no disponible."
    shift = p.poc - p2.poc
    poc = "POC de ayer igual al de anteayer" if shift == 0 else f"POC de ayer {abs(shift)} ticks {'arriba' if shift > 0 else 'abajo'} del de anteayer"
    return f"Ayer {ddmm(p.date)} vs anteayer {ddmm(p2.date)}: {poc}; valor {relation(p, p2)}, {overlap_pct(p, p2)} % superpuesto."


def reading(d, p, p2, n, has_open, open_):
    head = ddmm(d) + ": "
    if not p.ok:
        return head + f"sin lectura de contexto: ayer ({ddmm(p.date)}) no es una sesión RTH completa del mismo contrato."
    return head + (open_text(open_, p) if has_open else "Apertura pendiente (09:30 ET).") + " " + night_text(n, d, not has_open) + " " + prior_text(p, p2)


# Lectura breve (panel Compacto de MNQMapa): los mismos datos que reading(), en 3 renglones cortos.
LOC_BRIEF = {"ARRIBA_DEL_RANGO": "arriba del rango de ayer", "DEBAJO_DEL_RANGO": "debajo del rango de ayer",
             "ARRIBA_DEL_VAH": "arriba del VAH, en el rango", "DEBAJO_DEL_VAL": "debajo del VAL, en el rango",
             "DENTRO_DEL_VALOR": "dentro del valor de ayer"}
REL_BRIEF = {"igual al de anteayer": "igual", "más arriba, sin superposición": "más arriba", "más abajo, sin superposición": "más abajo",
             "adentro del de anteayer": "adentro", "envuelve al de anteayer": "envuelve", "superpuesto y más arriba": "superpuesto y más arriba",
             "superpuesto y más abajo": "superpuesto y más abajo"}


def night_brief(n, d, in_progress=False):
    if n is None or not n.has:
        return "Noche: sin datos"
    complete = night_complete(n, d)
    prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    live = not complete and in_progress and n.first_ny <= f"{prev} 18:05"
    items, rest = [], []
    for v in (n.poc, n.vah, n.val):
        if not v.visited:
            rest.append(v.name)
            continue
        side = "desde arriba" if v.side > 0 else ("desde abajo" if v.side < 0 else "abrió en el nivel")
        items.append(f"{v.name} visitado {v.first[11:16]} {side}")
    if rest:
        items.append(join_names(rest) + (" sin visitar" if complete else (" todavía sin visitar" if live else " sin datos")))
    return "Noche: " + " · ".join(items) + ("" if complete else (" (en curso)" if live else " (incompleta)"))


def prior_brief(p, p2):
    if not p2.ok:
        return f"Anteayer ({ddmm(p2.date)}) no disponible"
    return f"Ayer vs anteayer: valor {REL_BRIEF[relation(p, p2)]} ({overlap_pct(p, p2)} % en común) · POC {signed(p.poc - p2.poc)} ticks"


def brief(d, p, p2, n, has_open, open_):
    if not p.ok:
        return f"{ddmm(d)} · sin lectura de contexto: ayer ({ddmm(p.date)}) no es RTH completa del mismo contrato"
    l1 = ddmm(d) + " · " + (f"abrió {LOC_BRIEF[location(open_, p)]} · POC {signed(open_ - p.poc)} · VAH {signed(open_ - p.vah)} · VAL {signed(open_ - p.val)} ticks"
                            if has_open else "apertura pendiente (09:30 ET)")
    return "\n".join([l1, night_brief(n, d, not has_open), prior_brief(p, p2)])


# ---------------------------------------------------------------- datos
def prev_weekday(d):
    return fase_b.prev_weekday(date.fromisoformat(d)).isoformat()


def levels_of(rth, d, contract):
    r = rth.get(d)
    if r is None:
        return Lv(False, d)
    ok = r["estado"] == "COMPLETO" and (r.get("contrato") or "") == contract
    return Lv(ok, d, fase_b.tk(r["poc"]), fase_b.tk(r["vah"]), fase_b.tk(r["val"]), fase_b.tk(r["maximo"]), fase_b.tk(r["minimo"]))


def load_night_and_open(path, dates):
    """{fecha: ([(ny, o, h, l) por minuto de la noche, en orden], apertura RTH o None)} desde un _minutos.csv."""
    night = {d: {} for d in dates}
    opens = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = row["trade_date"]
            if d not in night:
                continue
            ny = row["ny"]
            o, h, l = fase_b.tk(row["apertura"]), fase_b.tk(row["maximo"]), fase_b.tk(row["minimo"])
            if row["segmento"] == "RTH":
                if d not in opens or ny < opens[d][0]:
                    opens[d] = (ny, o)
                continue
            if ny >= f"{d} 09:30":
                continue                    # 16:00-17:00 de la misma fecha operativa: no es la noche previa
            k = ny[:16]
            b = night[d].get(k)
            if b is None:
                night[d][k] = [k, o, h, l]
            else:
                b[2], b[3] = max(b[2], h), min(b[3], l)
    return {d: ([tuple(night[d][k]) for k in sorted(night[d])], opens[d][1] if d in opens else None) for d in dates}


def rth_profiles(path, dates):
    """Perfiles RTH de esas fechas desde el volumen por precio de cada minuto (columna 'perfil'), leyendo el archivo una vez."""
    out = {d: amt_levels.Profile() for d in dates}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            p = out.get(row["trade_date"])
            if p is None or row["segmento"] != "RTH" or not row["perfil"]:
                continue
            pairs = [(fase_b.tk(a), int(b)) for a, b in (x.split(":") for x in row["perfil"].split())]
            p.add_bulk(pairs, 0, 0, "", 0, "")
    return out


def reentry(day_bars, secs, p, ticks, d):
    """Estudio de reingreso desde abajo. (resultado, fila dict)."""
    conf = None
    for bi, mins in setups.five_minute(day_bars):
        end = (bi + 1) * 5
        if end > CONFIRM_LAST_END:
            break
        c = mins[-1].c
        if p.val <= c <= p.vah:
            conf = (end, c)
            break
    if conf is None:
        return "SIN_REINGRESO", dict(confirmacion_ny="", cierre="")
    end, c = conf
    hh, mm = divmod(9 * 60 + 30 + end, 60)
    row = dict(confirmacion_ny=f"{d} {hh:02d}:{mm:02d}", cierre=segundos.px(c))
    if c >= p.poc:
        return "REINGRESO_EN_POC_O_ARRIBA", row
    fail = p.val - 1
    for x in secs:
        if x.s < end * 60:
            continue
        if x.s >= RACE_END_S:
            break
        hit, bad = x.h >= p.poc, x.l <= fail
        if hit and not bad:
            return "POC_PRIMERO", dict(row, fin_ny=x.ny, resuelto_con="SEGUNDOS")
        if bad and not hit:
            return "VAL_PRIMERO", dict(row, fin_ny=x.ny, resuelto_con="SEGUNDOS")
        if hit and bad:
            pr = ticks.prices(d, x.ny) if ticks else None
            for t in pr or []:
                if t >= p.poc:
                    return "POC_PRIMERO", dict(row, fin_ny=x.ny, resuelto_con="TICKS")
                if t <= fail:
                    return "VAL_PRIMERO", dict(row, fin_ny=x.ny, resuelto_con="TICKS")
            return "AMBIGUO", dict(row, fin_ny=x.ny, resuelto_con="")
    return "NINGUNO", row


def reentry_text(res, conf_ny, end_ny, val_ny):
    """Renglón 'RTH' de MNQMapa con el resultado final (espejo de ReentryTracker.Text en src/MapaCore.cs)."""
    head = "RTH: " + (f"VAL tocado {val_ny[11:19]}" if val_ny else "VAL sin tocar")
    conf = f" · reingreso confirmado {conf_ny[11:16]}" if conf_ny else ""
    end = end_ny[11:19] if end_ny else ""
    if res == "SIN_REINGRESO":
        return head + " · sin reingreso confirmado hasta 10:25"
    if res == "REINGRESO_EN_POC_O_ARRIBA":
        return head + conf + " con cierre en el POC o arriba"
    if res == "POC_PRIMERO":
        return head + conf + f" · POC {end} antes de volver debajo del VAL"
    if res == "VAL_PRIMERO":
        return head + conf + f" · debajo del VAL {end} antes del POC"
    if res == "NINGUNO":
        return head + conf + " · ni POC ni debajo del VAL hasta 10:30"
    return head + conf + f" · POC y debajo del VAL en el mismo segundo {end} (ambiguo)"


def first_touches(secs, p):
    """Desde las 09:30:00 hasta las 10:29:59: primer segundo que negocia en el VAL de ayer o arriba, y primer segundo en el POC o
    arriba (aperturas debajo del VAL). Descriptivo, para leer el embudo del reingreso."""
    val_ny = poc_ny = ""
    for x in secs:
        if x.s >= RACE_END_S:
            break
        if not val_ny and x.h >= p.val:
            val_ny = x.ny
        if not poc_ny and x.h >= p.poc:
            poc_ny = x.ny
            break
    return val_ny, poc_ny


def evaluate(hist_path, ev_dir):
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    days = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    files = {}
    for d in days:
        files.setdefault(rth[d]["minutos"], set()).add(d)
    night, bars = {}, {}
    for fname, ds in files.items():
        path = os.path.join(ev_dir, fname)
        night.update(load_night_and_open(path, ds))
        bars.update(fase_b.load_minutes(path, ds))
    secs = segundos.load_for(hist_path, ev_dir, set(days))
    ticks = e1.TickSource(ev_dir)
    out = []
    for d in days:
        contract = rth[d].get("contrato") or ""
        pd = prev_weekday(d)
        p = levels_of(rth, pd, contract)
        p2 = levels_of(rth, prev_weekday(pd), contract)
        mins, open_ = night.get(d, ([], None))
        n = Visits(p.poc, p.vah, p.val) if p.ok else None
        for b in mins if n else []:
            n.add(*b)
        row = dict(fecha=d, contrato=contract, ayer=pd, ayer_ok=int(p.ok), anteayer=p2.date, anteayer_ok=int(p2.ok), apertura=open_)
        row["lectura"] = reading(d, p, p2, n, open_ is not None, open_ or 0)
        if p.ok:
            row.update(poc_ayer=p.poc, vah_ayer=p.vah, val_ayer=p.val, max_ayer=p.high, min_ayer=p.low, noche_completa=int(night_complete(n, d)),
                       noche_desde=n.first_ny if n.has else "", noche_hasta=n.last_ny if n.has else "")
            for v in (n.poc, n.vah, n.val):
                k = v.name.lower()
                row[f"visita_{k}"] = v.first[11:16] if v.visited else ("" if night_complete(n, d) else "sin_datos")
                row[f"lado_{k}"] = ("arriba" if v.side > 0 else "abajo" if v.side < 0 else "en_el_nivel") if v.visited else ""
            if open_ is not None:
                row.update(ubicacion=location(open_, p), d_poc=open_ - p.poc, d_vah=open_ - p.vah, d_val=open_ - p.val)
            if p2.ok:
                row.update(poc_desplazamiento=p.poc - p2.poc, solapamiento_ticks=overlap_ticks(p, p2), solapamiento_pct=overlap_pct(p, p2),
                           relacion=relation(p, p2))
            if open_ is not None and open_ < p.val:
                res, extra = reentry(bars.get(d, []), secs.get(d, []), p, ticks, d)
                row["reingreso"] = res
                row.update({"reingreso_" + k: v for k, v in extra.items()})
                row["toque_val_ny"], row["toque_poc_ny"] = first_touches(secs.get(d, []), p)
        out.append(row)
    return out, rth


def report(rows, rth, ev_dir, out_dir):
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"CONTEXTO AMT {VERSION} — qué trae el precio a las 09:30 ET (descriptivo; separado de E1; no valida ninguna ventaja)")
    contracts = sorted({r["contrato"] for r in rows})
    say(f"Fechas con sesión RTH COMPLETA y segundos: {len(rows)} | contratos: {', '.join(contracts)}")
    for c in contracts + ["TODOS"]:
        rs = [r for r in rows if c == "TODOS" or r["contrato"] == c]
        ok = [r for r in rs if r["ayer_ok"]]
        say("")
        say(f"=== {c}: {len(rs)} fechas | con ayer completo del mismo contrato: {len(ok)} | con anteayer también: {sum(1 for r in ok if r['anteayer_ok'])}")
        loc = {}
        for r in ok:
            if r.get("ubicacion"):
                loc[r["ubicacion"]] = loc.get(r["ubicacion"], 0) + 1
        say("   Apertura respecto de ayer: " + ", ".join(f"{k} {v}" for k, v in sorted(loc.items(), key=lambda kv: -kv[1])))
        comp = [r for r in ok if r.get("noche_completa")]
        say(f"   Noche completa: {len(comp)} de {len(ok)}" + (f" | visitados en la noche: POC {sum(1 for r in comp if r['visita_poc'])}, "
                                                           f"VAH {sum(1 for r in comp if r['visita_vah'])}, VAL {sum(1 for r in comp if r['visita_val'])}" if comp else ""))
        rel = {}
        for r in ok:
            if r.get("relacion"):
                rel[r["relacion"]] = rel.get(r["relacion"], 0) + 1
        say("   Valor de ayer respecto de anteayer: " + ", ".join(f"{k} {v}" for k, v in sorted(rel.items(), key=lambda kv: -kv[1])))
        below = [r for r in ok if r.get("reingreso")]
        cnt = {}
        for r in below:
            cnt[r["reingreso"]] = cnt.get(r["reingreso"], 0) + 1
        raced = sum(cnt.get(k, 0) for k in CATS)
        say(f"   Aperturas debajo del VAL de ayer: {len(below)} | nunca confirmaron reingreso hasta las 10:25: {cnt.get('SIN_REINGRESO', 0)} | "
            f"reingreso que ya cerró en el POC o arriba: {cnt.get('REINGRESO_EN_POC_O_ARRIBA', 0)} | carreras medidas: {raced}")
        if raced:
            res = cnt.get("POC_PRIMERO", 0) + cnt.get("VAL_PRIMERO", 0)
            say("   " + " | ".join(f"{k} {cnt.get(k, 0)}" for k in CATS)
                + (f" | POC primero entre las resueltas: {cnt.get('POC_PRIMERO', 0)}/{res} = {cnt.get('POC_PRIMERO', 0) / res:.0%}" if res else "")
                + (" | MUESTRA CHICA" if res < fase_b.MIN_N else ""))
        if below:
            tv = sum(1 for r in below if r.get("toque_val_ny"))
            tp = sum(1 for r in below if r.get("toque_poc_ny"))
            say(f"   Embudo hasta las 10:30 (descriptivo): abrieron debajo del VAL {len(below)} -> negociaron en el VAL {tv} -> confirmaron con un cierre "
                f"de 5 min adentro {len(below) - cnt.get('SIN_REINGRESO', 0)} -> tocaron el POC de ayer {tp}")
    # volumen por precio de los perfiles usados como "ayer": cantidad de precios con volumen y huecos dentro del rango
    used = sorted({r["ayer"] for r in rows if r["ayer_ok"]})
    stats, mism, profs = [], [], {}
    by_file = {}
    for d in used:
        by_file.setdefault(rth[d]["minutos"], set()).add(d)
    for fname, ds in by_file.items():
        profs.update(rth_profiles(os.path.join(ev_dir, fname), ds))
    for d in used:
        r = rth[d]
        p = profs[d]
        if not p.vol:
            continue
        rng = p.high - p.low + 1
        lo, hi, _ = p.value_area()
        if (p.poc(), lo, hi) != (fase_b.tk(r["poc"]), fase_b.tk(r["val"]), fase_b.tk(r["vah"])):
            mism.append(d)
        stats.append((p.total, len(p.vol), rng - len(p.vol), hi - lo + 1))
    say("")
    if stats:
        vols = sorted(s[0] for s in stats)
        prices = sorted(s[1] for s in stats)
        holes = sorted(s[2] for s in stats)
        vaw = sorted(s[3] for s in stats)
        say(f"Perfiles usados como 'ayer': {len(stats)} | volumen RTH mín {vols[0]:,} / mediana {vols[len(vols) // 2]:,} contratos | "
            f"precios con volumen mín {prices[0]} / mediana {prices[len(prices) // 2]} | ticks sin volumen dentro del rango: máx {holes[-1]} | "
            f"ancho del valor mín {vaw[0]} / mediana {vaw[len(vaw) // 2]} ticks")
        say("POC/VAH/VAL recalculados desde el volumen por precio de los minutos (Python, 70 %, 1 tick, 09:30-16:00) "
            + ("= historia (C# de NinjaTrader) en todos" if not mism else f"DIFIEREN en {len(mism)}: {', '.join(mism)}"))
    ex = [r for r in rows if r["ayer_ok"] and r["anteayer_ok"] and r.get("apertura") is not None]
    if ex:
        say("")
        say(f"Ejemplo (última fecha): {ex[-1]['fecha']} {ex[-1]['contrato']} 09:30 ET -> {ex[-1]['lectura']}")
    os.makedirs(out_dir, exist_ok=True)
    cols = ["fecha", "contrato", "ayer", "ayer_ok", "anteayer", "anteayer_ok", "poc_ayer", "vah_ayer", "val_ayer", "max_ayer", "min_ayer",
            "poc_desplazamiento", "solapamiento_ticks", "solapamiento_pct", "relacion", "noche_completa", "noche_desde", "noche_hasta",
            "visita_poc", "lado_poc", "visita_vah", "lado_vah", "visita_val", "lado_val", "apertura", "ubicacion", "d_poc", "d_vah", "d_val",
            "reingreso", "reingreso_confirmacion_ny", "reingreso_cierre", "reingreso_fin_ny", "reingreso_resuelto_con", "lectura"]
    px_cols = {"poc_ayer", "vah_ayer", "val_ayer", "max_ayer", "min_ayer", "apertura"}
    with open(os.path.join(out_dir, "contexto_dias.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([segundos.px(r[c]) if c in px_cols and r.get(c) not in (None, "") else r.get(c, "") for c in cols])
    rcols = ["fecha", "contrato", "apertura", "val_ayer", "poc_ayer", "d_val", "d_poc", "toque_val_ny", "reingreso_confirmacion_ny", "reingreso_cierre",
             "reingreso", "reingreso_fin_ny", "reingreso_resuelto_con", "toque_poc_ny"]
    below_all = [r for r in rows if r.get("reingreso")]
    with open(os.path.join(out_dir, "contexto_reingreso.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(rcols)
        for r in below_all:
            w.writerow([segundos.px(r[c]) if c in ("apertura", "val_ayer", "poc_ayer") else r.get(c, "") for c in rcols])
    say("")
    say("Registro del reingreso (aperturas debajo del VAL de ayer; horas ET):")
    say("   fecha       contrato   apertura   d_VAL  toca VAL  confirma  resultado                  fin       toca POC")
    for r in below_all:
        say(f"   {r['fecha']} {r['contrato']:10} {segundos.px(r['apertura']):>9} {r['d_val']:6d}  {(r.get('toque_val_ny') or '-')[11:19] or '-':8}  "
            f"{(r.get('reingreso_confirmacion_ny') or '-')[11:16] or '-':8}  {r['reingreso']:25}  {(r.get('reingreso_fin_ny') or '-')[11:19] or '-':8}  "
            f"{(r.get('toque_poc_ny') or '-')[11:19] or '-'}")
    with open(os.path.join(out_dir, "contexto_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Archivos: evidencia\\contexto_resultados.txt, contexto_dias.csv, contexto_reingreso.csv")


# ---------------------------------------------------------------- una sesión reconstruida paso a paso
def reconstruct(hist_path, ev_dir, d):
    """Todo lo que se sabía a las 09:30 de la fecha d, con los números de cada paso, y después (aparte) lo que pasó."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    if d not in rth:
        print(f"{d}: no hay sesión RTH en la historia")
        return 1
    contract = rth[d].get("contrato") or ""
    pd = prev_weekday(d)
    p, p2 = levels_of(rth, pd, contract), levels_of(rth, prev_weekday(pd), contract)
    path = os.path.join(ev_dir, rth[d]["minutos"])
    mins, open_ = load_night_and_open(path, {d})[d]
    P = segundos.px
    pts = lambda t: f"{t * fase_b.TICK:+.2f} pts"
    out = []
    say = lambda s="": (print(s), out.append(s))
    say(f"SESIÓN RECONSTRUIDA {d} — contrato {contract} — qué se sabía exactamente a las 09:30 ET ({VERSION})")
    if not p.ok:
        say(f"Ayer ({pd}) no es una sesión RTH completa del mismo contrato: no hay lectura.")
        return 0
    say("")
    say("1) Anteayer y ayer (sesiones RTH completas, 09:30-16:00 ET; área de valor 70 %, 1 tick):")
    for name, x in (("anteayer", p2), ("ayer", p)):
        if x.ok:
            say(f"   {name:8} {x.date}: POC {P(x.poc)} · VAH {P(x.vah)} · VAL {P(x.val)} · máx {P(x.high)} · mín {P(x.low)} "
                f"(valor {x.vah - x.val + 1} ticks, rango {x.high - x.low + 1} ticks)")
        else:
            say(f"   {name:8} {x.date}: no disponible (sesión incompleta, especial o de otro contrato)")
    if p2.ok:
        lo_c, hi_c = max(p.val, p2.val), min(p.vah, p2.vah)
        say(f"   Qué cambió: el POC pasó de {P(p2.poc)} a {P(p.poc)} = {p.poc - p2.poc:+d} ticks ({pts(p.poc - p2.poc)}).")
        common = (f"[{P(lo_c)} ; {P(hi_c)}] = {overlap_ticks(p, p2)} ticks" if lo_c <= hi_c else
                  f"ninguno (hay {lo_c - hi_c - 1} ticks libres entre [{P(min(p.vah, p2.vah))}] y [{P(max(p.val, p2.val))}])")
        say(f"   Solapamiento: precios comunes a los dos valores = {common} de los {p.vah - p.val + 1} del valor de ayer = {overlap_pct(p, p2)} %. "
            f"Relación: valor de ayer {relation(p, p2)}.")
        say(f"   Rango: el máximo pasó de {P(p2.high)} a {P(p.high)} ({p.high - p2.high:+d} ticks) y el mínimo de {P(p2.low)} a {P(p.low)} ({p.low - p2.low:+d}).")
    say("")
    prev_cal = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    say(f"2) Noche ({prev_cal} 18:00 ET -> {d} 09:30 ET), barras de 1 minuto del segmento ETH:")
    n = Visits(p.poc, p.vah, p.val)
    seen = {}
    for b in mins:
        before = {v.name: v.visited for v in (n.poc, n.vah, n.val)}
        n.add(*b)
        for v in (n.poc, n.vah, n.val):
            if v.visited and not before[v.name]:
                seen[v.name] = (b, n.low, n.high)
    # extremos de la noche con su minuto: para decir a cuánto quedó cada nivel que NO se visitó
    hi_b = lo_b = None
    for b in mins:                       # primer minuto que alcanzó el máximo / el mínimo de la noche
        if hi_b is None or b[2] > hi_b[2]:
            hi_b = b
        if lo_b is None or b[3] < lo_b[3]:
            lo_b = b
    if not n.has:
        say("   sin datos de la noche")
    else:
        say(f"   Primera operación {n.first_ny[11:]} a {P(n.first_px)}; último minuto {n.last_ny[11:]}; rango de la noche [{P(n.low)} ; {P(n.high)}]; "
            f"noche completa: {'sí' if night_complete(n, d) else 'NO'} (hace falta empezar a las 18:05 o antes y llegar a las 09:25)")
        for v in (n.poc, n.vah, n.val):
            if v.visited:
                b, lo, hi = seen[v.name]
                side = "desde arriba" if v.side > 0 else ("desde abajo" if v.side < 0 else "la noche abrió en el nivel")
                say(f"   {v.name} de ayer {P(v.level)}: VISITADO a las {v.first[11:]} ET, {side} (la primera operación de la noche, {P(n.first_px)}, estaba "
                    f"{'arriba' if n.first_px > v.level else 'abajo' if n.first_px < v.level else 'en el nivel'}). En ese minuto: apertura {P(b[1])}, máx {P(b[2])}, "
                    f"mín {P(b[3])}; rango acumulado [{P(lo)} ; {P(hi)}] ya contiene el nivel.")
            else:
                if v.level > n.high:
                    gap, near = v.level - n.high, f"el máximo nocturno {P(n.high)} ({hi_b[0][11:]} ET)"
                else:
                    gap, near = n.low - v.level, f"el mínimo nocturno {P(n.low)} ({lo_b[0][11:]} ET)"
                say(f"   {v.name} de ayer {P(v.level)}: " + (f"sin visitar en toda la noche; lo más cerca fue {near}, a {gap} ticks ({abs(gap) * fase_b.TICK:.2f} pts)."
                                                         if night_complete(n, d) else "sin datos (noche incompleta)."))
    say("")
    say("3) Apertura (primera operación RTH, 09:30 ET):")
    if open_ is None:
        say("   sin apertura registrada")
    else:
        say(f"   {P(open_)} -> {LOC_TEXT[location(open_, p)]}. Distancias: POC {open_ - p.poc:+d} ticks ({pts(open_ - p.poc)}), "
            f"VAH {open_ - p.vah:+d} ({pts(open_ - p.vah)}), VAL {open_ - p.val:+d} ({pts(open_ - p.val)}).")
        say(f"   Rango de ayer [{P(p.low)} ; {P(p.high)}]: la apertura queda a {open_ - p.low:+d} ticks del mínimo y {open_ - p.high:+d} del máximo.")
    say("")
    say("   Lectura de las 09:30 (el mismo texto que muestra MNQMapa):")
    say("   " + reading(d, p, p2, n, open_ is not None, open_ or 0))
    say("   A las 09:30 NO se sabía: el rango inicial (IB, hasta las 10:30), el máximo ni el mínimo del día, ni si el precio iba a volver al valor.")
    say("")
    say("4) Después de la apertura (esto ya NO se sabía a las 09:30):")
    secs = segundos.load_for(hist_path, ev_dir, {d}).get(d, [])
    if open_ is not None and open_ < p.val:
        res, extra = reentry(fase_b.load_minutes(path, {d})[d], secs, p, e1.TickSource(ev_dir), d)
        tv, tp = first_touches(secs, p)
        say(f"   Reingreso desde abajo: toca el VAL {tv[11:] or 'no (hasta 10:30)'}; confirmación (cierre de 5 min adentro) "
            f"{extra.get('confirmacion_ny', '')[11:] or 'no (hasta 10:25)'}{' a ' + extra['cierre'] if extra.get('cierre') else ''}; "
            f"resultado {res}{' a las ' + extra['fin_ny'][11:] if extra.get('fin_ny') else ''}; toca el POC {tp[11:] or 'no (hasta 10:30)'}.")
        say("   Renglón 'RTH' del panel de MNQMapa al terminar (el toque del VAL en la RTH, distinto de la visita nocturna):")
        say("   " + reentry_text(res, extra.get("confirmacion_ny", ""), extra.get("fin_ny", ""), tv))
    else:
        say("   No abrió debajo del VAL de ayer: no entra en el estudio de reingreso.")
    e1p = os.path.join(ev_dir, f"e1v2_{'DEC' if contract == 'MNQ_DEC26' else 'SEP'}_eventos.csv")
    if os.path.exists(e1p):
        with open(e1p, newline="", encoding="utf-8") as f:
            ev = next((r for r in csv.DictReader(f) if r["fecha"] == d and r["stop"] == "A"), None)
        if ev:
            say(f"   E1-v2 (stop A): IB {ev['ibl']}-{ev['ibh']}; rompió {ev['lado']} a las {ev['ruptura_ny'][11:]}; objetivo {ev['objetivo']}, stop A {ev['stop_precio']}; "
                f"{ev['resultado']}{' a las ' + ev['fin_ny'][11:] if ev['fin_ny'] else ''}.")
    with open(os.path.join(ev_dir, f"contexto_sesion_{d}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"Archivo: evidencia\\contexto_sesion_{d}.txt")
    return 0


# ---------------------------------------------------------------- cruce con C# (ContextCheck)
CASE_COLS = ["id", "fecha", "p_ok", "p_fecha", "p_poc", "p_vah", "p_val", "p_max", "p_min", "p2_ok", "p2_fecha", "p2_poc", "p2_vah", "p2_val",
             "p2_max", "p2_min", "con_noche", "apertura"]


def write_cases(out, cases):
    """cases: [(fecha, Lv p, Lv p2, [(ny, o, h, l)] o None, apertura o None)] -> casos.csv, noche.csv, esperado.csv."""
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "casos.csv"), "w", newline="", encoding="utf-8") as fc, \
         open(os.path.join(out, "noche.csv"), "w", newline="", encoding="utf-8") as fn, \
         open(os.path.join(out, "esperado.csv"), "w", newline="", encoding="utf-8") as fe:
        wc, wn, we = csv.writer(fc, lineterminator="\n"), csv.writer(fn, lineterminator="\n"), csv.writer(fe, lineterminator="\n")
        wc.writerow(CASE_COLS)
        wn.writerow(["id", "ny", "o", "h", "l"])
        we.writerow(["id", "lectura", "breve"])
        for i, (d, p, p2, mins, op) in enumerate(cases):
            wc.writerow([i, d, int(p.ok), p.date, p.poc, p.vah, p.val, p.high, p.low, int(p2.ok), p2.date, p2.poc, p2.vah, p2.val, p2.high, p2.low,
                         int(mins is not None), "" if op is None else op])
            n = None
            if mins is not None and p.ok:
                n = Visits(p.poc, p.vah, p.val)
                for b in mins:
                    wn.writerow([i] + list(b))
                    n.add(*b)
            we.writerow([i, reading(d, p, p2, n, op is not None, op or 0), brief(d, p, p2, n, op is not None, op or 0)])


def generate_cases(out, n_cases, seed):
    rng = random.Random(seed)
    cases = []
    for i in range(n_cases):
        d = date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
        while d.weekday() >= 5:
            d += timedelta(days=1)
        pd = fase_b.prev_weekday(d)
        p2d = fase_b.prev_weekday(pd)
        base = 100000

        def mk(ok, dd):
            low = base + rng.randint(-400, 0)
            high = low + rng.randint(40, 800)
            val = rng.randint(low, high)
            vah = rng.randint(val, high)
            return Lv(ok, dd.isoformat(), rng.randint(val, vah), vah, val, high, low)
        p = mk(rng.random() > 0.05, pd)
        p2 = mk(rng.random() > 0.1, p2d)
        if rng.random() < 0.05:
            p2.val, p2.vah = p.val, p.vah
        mins = None
        if rng.random() > 0.05:
            start = datetime.combine(d - timedelta(days=1), datetime.min.time()) + timedelta(hours=18, minutes=rng.choice((0, 0, 0, 3, 9, 200)))
            end = datetime.combine(d, datetime.min.time()) + timedelta(hours=9, minutes=rng.choice((29, 29, 29, 20, 0)))
            mins, t, c = [], start, rng.choice((p.poc, p.vah, p.val, base + rng.randint(-600, 600)))
            sigma = rng.choice((2, 6, 15))
            while t <= end:
                if rng.random() > 0.1:
                    o = c
                    c = o + int(round(rng.gauss(0, sigma)))
                    mins.append((t.strftime("%Y-%m-%d %H:%M"), o, max(o, c) + rng.randint(0, sigma), min(o, c) - rng.randint(0, sigma)))
                t += timedelta(minutes=rng.choice((1, 1, 1, 7)))
        op = None if rng.random() < 0.05 else (mins[-1][1] if mins else base) + rng.randint(-300, 300)
        cases.append((d.isoformat(), p, p2, mins, op))
    write_cases(out, cases)
    print(f"contexto: {n_cases} casos SINTÉTICOS (semilla {seed}) -> {out}")
    return 0


def export_cases(out, hist_path, ev_dir):
    rows, rth = evaluate(hist_path, ev_dir)
    cases = []
    files = {}
    for r in rows:
        files.setdefault(rth[r["fecha"]]["minutos"], set()).add(r["fecha"])
    night = {}
    for fname, ds in files.items():
        night.update(load_night_and_open(os.path.join(ev_dir, fname), ds))
    for r in rows:
        d, c = r["fecha"], r["contrato"]
        p = levels_of(rth, r["ayer"], c)
        p2 = levels_of(rth, r["anteayer"], c)
        mins, op = night[d]
        cases.append((d, p, p2, mins if p.ok else None, op))
    write_cases(out, cases)
    print(f"contexto: {len(cases)} fechas REALES exportadas para el cruce -> {out}")
    return 0


def compare_cases(out):
    def load(name, col):
        with open(os.path.join(out, name), newline="", encoding="utf-8-sig") as f:
            return {r["id"]: r.get(col) for r in csv.DictReader(f)}
    exp, got = load("esperado.csv", "lectura"), load("obtenido.csv", "lectura")
    exp_b, got_b = load("esperado.csv", "breve"), load("obtenido.csv", "breve")
    diffs = [k for k in sorted(set(exp) | set(got), key=int) if exp.get(k) != got.get(k)]
    diffs_b = [k for k in sorted(set(exp_b) | set(got_b), key=int) if exp_b.get(k) != got_b.get(k)]
    kinds = {"visitado": sum(1 for v in exp.values() if "visitado" in v), "sin visitar": sum(1 for v in exp.values() if "sin visitar" in v),
             "sin datos": sum(1 for v in exp.values() if "sin datos" in v), "pendiente": sum(1 for v in exp.values() if "pendiente" in v),
             "sin lectura": sum(1 for v in exp.values() if "sin lectura" in v)}
    print(f"Contraste contexto C# (MapaCore.AmtContext) vs Python (contexto.py): {len(exp)} casos | {kinds}")
    if diffs or diffs_b:
        print(f"Resultado: {len(diffs)} DIFERENCIAS en la lectura completa, {len(diffs_b)} en la breve")
        for k in diffs[:8]:
            print(f"  caso {k} (completa):\n    Python: {exp.get(k)}\n    C#:     {got.get(k)}")
        for k in diffs_b[:8]:
            print(f"  caso {k} (breve):\n    Python: {exp_b.get(k)!r}\n    C#:     {got_b.get(k)!r}")
        return 1
    print("Resultado: COINCIDE (texto idéntico en todos los casos, lectura completa y breve)")
    return 0


# ---------------------------------------------------------------- cruce del reingreso con C# (ReentryCheck: lo que muestra MNQMapa)
REENTRY_COLS = ["id", "fecha", "resultado", "toque_val_ny", "toque_poc_ny", "confirmacion_ny", "cierre_ticks", "fin_ny", "texto"]


def write_reentry(out, cases):
    """cases: [(fecha, Lv p, Lv p2, noche [(ny, o, h, l)] o None, apertura, segundos RTH, minutos RTH, ticks o None)]
    -> reing_casos.csv (mismas columnas que casos.csv), reing_noche.csv, reing_segundos.csv (09:30:00-10:30:59) y reing_esperado.csv."""
    os.makedirs(out, exist_ok=True)
    names = ("reing_casos.csv", "reing_noche.csv", "reing_segundos.csv", "reing_esperado.csv")
    fs = [open(os.path.join(out, nm), "w", newline="", encoding="utf-8") for nm in names]
    try:
        wc, wn, ws, we = (csv.writer(f, lineterminator="\n") for f in fs)
        wc.writerow(CASE_COLS)
        wn.writerow(["id", "ny", "o", "h", "l"])
        ws.writerow(["id", "s", "ny", "h", "l", "c"])
        we.writerow(REENTRY_COLS)
        for i, (d, p, p2, mins, op, secs, bars, ticks) in enumerate(cases):
            wc.writerow([i, d, int(p.ok), p.date, p.poc, p.vah, p.val, p.high, p.low, int(p2.ok), p2.date, p2.poc, p2.vah, p2.val, p2.high, p2.low,
                         int(mins is not None), op])
            for b in mins or []:
                wn.writerow([i] + list(b))
            for x in secs:
                if x.s >= RACE_END_S + 60:
                    break
                ws.writerow([i, x.s, x.ny, x.h, x.l, x.c])
            res, row = reentry(bars, secs, p, ticks, d)
            tv, tp = first_touches(secs, p)
            conf, end = row.get("confirmacion_ny", ""), row.get("fin_ny", "")
            we.writerow([i, d, res, tv, tp, conf, fase_b.tk(row["cierre"]) if row.get("cierre") else "", end, reentry_text(res, conf, end, tv)])
    finally:
        for f in fs:
            f.close()


def export_reentry(out, hist_path, ev_dir):
    """Las fechas reales que abrieron debajo del VAL de ayer (las del estudio de reingreso), con la noche y los segundos."""
    with open(hist_path, newline="", encoding="utf-8") as f:
        rth = {r["trade_date"]: r for r in csv.DictReader(f) if r["perfil"] == "RTH"}
    days = sorted(d for d, r in rth.items() if r["estado"] == "COMPLETO" and r.get("segundos"))
    files = {}
    for d in days:
        files.setdefault(rth[d]["minutos"], set()).add(d)
    night, bars = {}, {}
    for fname, ds in files.items():
        night.update(load_night_and_open(os.path.join(ev_dir, fname), ds))
        bars.update(fase_b.load_minutes(os.path.join(ev_dir, fname), ds))
    secs = segundos.load_for(hist_path, ev_dir, set(days))
    ticks = e1.TickSource(ev_dir)
    cases = []
    for d in days:
        contract = rth[d].get("contrato") or ""
        pd = prev_weekday(d)
        p, p2 = levels_of(rth, pd, contract), levels_of(rth, prev_weekday(pd), contract)
        mins, op = night.get(d, ([], None))
        if p.ok and op is not None and op < p.val:
            cases.append((d, p, p2, mins, op, secs.get(d, []), bars.get(d, []), ticks))
    write_reentry(out, cases)
    print(f"reingreso: {len(cases)} fechas REALES con apertura debajo del VAL de ayer -> {out}")
    return 0


def generate_reentry(out, n_cases, seed):
    """Casos al azar: apertura debajo del VAL, segundos con huecos y rangos de distinto tamaño (incluye segundos que tocan el POC y
    debajo del VAL a la vez, para el caso AMBIGUO). Los minutos salen de los mismos segundos (cierre = último segundo del minuto)."""
    rng = random.Random(seed)
    cases = []
    for _ in range(n_cases):
        d = date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
        while d.weekday() >= 5:
            d += timedelta(days=1)
        ds = d.isoformat()
        val = 100000 + rng.randint(-50, 50)
        vah = val + rng.randint(4, 400)
        poc = rng.randint(val, vah)
        op = val - rng.randint(1, 300)
        p = Lv(True, prev_weekday(ds), poc, vah, val, vah + rng.randint(0, 200), min(op, val) - rng.randint(0, 300))
        p2 = Lv(False, prev_weekday(prev_weekday(ds)))
        sigma, drift = rng.choice((1, 3, 8, 20)), rng.choice((0.0, 0.3, 0.6, -0.3))
        secs, c, s = [], op, 0
        while s < RACE_END_S + 60:
            if s == 0 or rng.random() > 0.15:
                o = op if s == 0 else c
                c = o + int(round(rng.gauss(drift, sigma)))
                x = segundos.SBar()
                hh, rem = divmod(segundos.RTH0 + s, 3600)
                x.s, x.m, x.end_s, x.ny = s, s // 60, s + 1, f"{ds} {hh:02d}:{rem // 60:02d}:{rem % 60:02d}"
                x.o, x.c = o, c
                x.h, x.l = max(o, c) + rng.randint(0, sigma), min(o, c) - rng.randint(0, sigma)
                secs.append(x)
            s += rng.choice((1, 1, 1, 1, 2, 5, 30))
        bars, by_m = [], {}
        for x in secs:
            by_m.setdefault(x.m, []).append(x)
        for m in sorted(by_m):
            g = by_m[m]
            b = fase_b.Bar()
            b.m, b.ny, b.o, b.h, b.l, b.c = m, g[0].ny[:16], g[0].o, max(y.h for y in g), min(y.l for y in g), g[-1].c
            bars.append(b)
        cases.append((ds, p, p2, None, op, secs, bars, None))
    write_reentry(out, cases)
    print(f"reingreso: {n_cases} casos SINTÉTICOS (semilla {seed}) -> {out}")
    return 0


def compare_reentry(out):
    def load(name):
        with open(os.path.join(out, name), newline="", encoding="utf-8-sig") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("reing_esperado.csv"), load("reing_obtenido.csv")
    fields = REENTRY_COLS[2:]
    diffs = [k for k in sorted(set(exp) | set(got), key=int) if any((exp.get(k) or {}).get(c) != (got.get(k) or {}).get(c) for c in fields)]
    kinds = {}
    for r in exp.values():
        kinds[r["resultado"]] = kinds.get(r["resultado"], 0) + 1
    print(f"Contraste reingreso C# (MapaCore.ReentryTracker) vs Python (contexto.py): {len(exp)} casos | {dict(sorted(kinds.items()))}")
    if diffs:
        print(f"Resultado: {len(diffs)} DIFERENCIAS")
        for k in diffs[:6]:
            e, g = exp.get(k) or {}, got.get(k) or {}
            bad = [c for c in fields if e.get(c) != g.get(c)]
            print(f"  caso {k} ({e.get('fecha')}): " + "; ".join(f"{c}: Python {e.get(c)!r} / C# {g.get(c)!r}" for c in bad))
        return 1
    print("Resultado: COINCIDE (resultado, toques del VAL y del POC, confirmación, cierre, fin y texto del panel)")
    return 0


# ---------------------------------------------------------------- autoprueba
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    p = Lv(True, "2026-11-24", poc=1000, vah=1040, val=960, high=1100, low=900)
    p2 = Lv(True, "2026-11-23", poc=980, vah=1010, val=940, high=1050, low=900)
    check(overlap_ticks(p, p2) == 51 and overlap_pct(p, p2) == 63, "solapamiento: 960..1010 = 51 ticks de 81 = 63 %")
    check(relation(p, p2) == "superpuesto y más arriba", "relación: superpuesto y más arriba")
    check(relation(Lv(True, "", 0, 1100, 1050), p2) == "más arriba, sin superposición" and relation(Lv(True, "", 0, 930, 900), p2) == "más abajo, sin superposición"
          and relation(Lv(True, "", 0, 1000, 950), p2) == "adentro del de anteayer" and relation(Lv(True, "", 0, 1020, 930), p2) == "envuelve al de anteayer"
          and relation(Lv(True, "", 0, 1000, 930), p2) == "superpuesto y más abajo" and relation(Lv(True, "", 0, 1010, 940), p2) == "igual al de anteayer",
          "las siete relaciones")
    check(location(1101, p) == "ARRIBA_DEL_RANGO" and location(1041, p) == "ARRIBA_DEL_VAH" and location(1040, p) == "DENTRO_DEL_VALOR"
          and location(959, p) == "DEBAJO_DEL_VAL" and location(899, p) == "DEBAJO_DEL_RANGO", "ubicación de la apertura (bordes adentro)")
    check(open_text(950, p) == "Abrió debajo del VAL de ayer, dentro de su rango (POC -50, VAH -90, VAL -10 ticks).", "texto de apertura")
    d = "2026-11-25"
    n = Visits(1000, 1040, 960)
    for b in [("2026-11-24 18:00", 900, 905, 899), ("2026-11-24 18:01", 905, 961, 904), ("2026-11-25 03:15", 950, 1001, 949), ("2026-11-25 09:29", 990, 995, 985)]:
        n.add(*b)
    check(n.val.visited and n.val.first == "2026-11-24 18:01" and n.val.side == -1 and n.poc.first == "2026-11-25 03:15" and not n.vah.visited,
          "visitas: VAL 18:01 y POC 03:15 desde abajo, VAH no")
    check(night_text(n, d) == "Noche: POC visitado 03:15 ET desde abajo; VAL visitado 18:01 ET desde abajo; VAH sin visitar.", "texto de la noche completa")
    n2 = Visits(1000, 1040, 960)
    n2.add("2026-11-25 02:00", 1050, 1060, 1045)
    check(not night_complete(n2, d) and night_text(n2, d) == "Noche: POC, VAH y VAL sin datos (datos nocturnos incompletos).",
          "noche incompleta: 'sin datos', no 'sin visitar'")
    check(night_text(None, d) == "Noche: sin datos.", "sin noche")
    n5 = Visits(1000, 1040, 960)
    n5.add("2026-11-24 18:00", 950, 961, 949)
    n5.add("2026-11-25 03:00", 955, 958, 952)
    check(night_text(n5, d, True) == "Noche: VAL visitado 18:00 ET desde abajo; POC y VAH todavía sin visitar (noche en curso)."
          and night_text(n5, d, False).endswith("POC y VAH sin datos (datos nocturnos incompletos)."), "antes de las 09:30: noche en curso, no 'sin datos'")
    n3 = Visits(1000, 1040, 960)
    n3.add("2026-11-24 18:00", 1040, 1041, 1039)
    n3.add("2026-11-25 09:25", 1041, 1042, 1040)
    check(n3.vah.side == 0 and "VAH visitado 18:00 ET (la noche abrió en el nivel)" in night_text(n3, d), "la noche abrió en el nivel")
    # un salto por encima del nivel (sin operación exacta) también es visita: rango acumulado
    n4 = Visits(1000, 1040, 960)
    n4.add("2026-11-24 18:00", 990, 995, 990)
    n4.add("2026-11-24 18:01", 1006, 1010, 1006)
    check(n4.poc.visited and n4.poc.first == "2026-11-24 18:01" and n4.poc.side == -1, "un salto de 995 a 1006 cruza el POC: visita")
    tick_by_tick = Visits(1000, 1040, 960)
    for px in (990, 995, 990, 1006, 1010):
        tick_by_tick.add("2026-11-24 18:00" if px < 1000 else "2026-11-24 18:01", px, px, px)
    check(tick_by_tick.poc.first == n4.poc.first and tick_by_tick.poc.side == n4.poc.side, "operación por operación da el mismo minuto y lado que la barra")
    check(prior_text(p, p2) == "Ayer 24/11 vs anteayer 23/11: POC de ayer 20 ticks arriba del de anteayer; valor superpuesto y más arriba, 63 % superpuesto.",
          "texto de ayer y anteayer")
    check(reading(d, Lv(False, "2026-11-24"), p2, None, True, 0).endswith("ayer (24/11) no es una sesión RTH completa del mismo contrato."), "sin ayer: sin lectura")
    check(brief(d, p, p2, n, True, 950) == "25/11 · abrió debajo del VAL, en el rango · POC -50 · VAH -90 · VAL -10 ticks\n"
          "Noche: POC visitado 03:15 desde abajo · VAL visitado 18:01 desde abajo · VAH sin visitar\n"
          "Ayer vs anteayer: valor superpuesto y más arriba (63 % en común) · POC +20 ticks", "lectura breve: los mismos datos en 3 renglones")
    check(brief(d, p, p2, n5, False, 0).split("\n")[:2] == ["25/11 · apertura pendiente (09:30 ET)", "Noche: VAL visitado 18:00 desde abajo · POC y VAH todavía sin visitar (en curso)"]
          and brief(d, p, Lv(False, "2026-11-23"), n2, True, 1040).endswith("Noche: POC, VAH y VAL sin datos (incompleta)\nAnteayer (23/11) no disponible")
          and brief(d, Lv(False, "2026-11-24"), p2, None, True, 0) == "25/11 · sin lectura de contexto: ayer (24/11) no es RTH completa del mismo contrato",
          "lectura breve: apertura pendiente, noche incompleta, sin anteayer, sin ayer")

    def sb(s, h, l):
        b = segundos.SBar()
        hh, rem = divmod(segundos.RTH0 + s, 3600)
        b.s, b.m, b.end_s, b.ny, b.o, b.h, b.l, b.c = s, s // 60, s + 1, f"{d} {hh:02d}:{rem // 60:02d}:{rem % 60:02d}", l, h, l, h

        return b

    def mb(m, c):
        b = fase_b.Bar()
        b.m, b.ny, b.o, b.h, b.l, b.c = m, "", c, c, c, c
        return b
    bars = [mb(m, 950) for m in range(10)] + [mb(m, 965) for m in range(10, 20)]
    res, row = reentry(bars, [sb(1200, 970, 962), sb(1500, 1000, 980)], p, None, d)
    check(res == "POC_PRIMERO" and row["confirmacion_ny"] == f"{d} 09:45", "reingreso a las 09:45; el POC llega antes que VAL - 1")
    res, _ = reentry(bars, [sb(1300, 970, 959), sb(1500, 1000, 980)], p, None, d)
    check(res == "VAL_PRIMERO", "vuelve a negociar debajo del VAL primero")
    res, _ = reentry(bars, [sb(1300, 1000, 959)], p, None, d)
    check(res == "AMBIGUO", "un segundo con POC y debajo del VAL, sin ticks: AMBIGUO")
    res, _ = reentry(bars, [sb(1300, 990, 965), sb(3600, 1000, 980)], p, None, d)
    check(res == "NINGUNO", "a las 10:30 no tocó ninguno")
    check(reentry([mb(m, 950) for m in range(60)], [], p, None, d)[0] == "SIN_REINGRESO", "nunca cierra adentro hasta las 10:25")
    check(reentry([mb(m, 950) for m in range(55)] + [mb(m, 970) for m in range(55, 60)], [], p, None, d)[0] == "SIN_REINGRESO",
          "un cierre adentro recién a las 10:30 no cuenta")
    check(reentry([mb(m, 950) for m in range(5)] + [mb(m, 1001) for m in range(5, 10)], [], p, None, d)[0] == "REINGRESO_EN_POC_O_ARRIBA",
          "el cierre de confirmación ya está en el POC o arriba")
    check(reentry_text("VAL_PRIMERO", "2026-07-22 09:45", "2026-07-22 09:48:40", "2026-07-22 09:37:41")
          == "RTH: VAL tocado 09:37:41 · reingreso confirmado 09:45 · debajo del VAL 09:48:40 antes del POC"
          and reentry_text("SIN_REINGRESO", "", "", "") == "RTH: VAL sin tocar · sin reingreso confirmado hasta 10:25",
          "renglón RTH del panel (22/07 y sin reingreso)")
    print(f"AUTOPRUEBA contexto ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv:
        return 1 if self_test() else 0
    if "--generar-cruce" in argv:
        n = int(argv[argv.index("--casos") + 1]) if "--casos" in argv else 400
        return generate_cases(argv[argv.index("--generar-cruce") + 1], n, 20261129)
    if "--comparar-cruce" in argv:
        return compare_cases(argv[argv.index("--comparar-cruce") + 1])
    if "--generar-reingreso" in argv:
        n = int(argv[argv.index("--casos") + 1]) if "--casos" in argv else 400
        return generate_reentry(argv[argv.index("--generar-reingreso") + 1], n, 20261130)
    if "--comparar-reingreso" in argv:
        return compare_reentry(argv[argv.index("--comparar-reingreso") + 1])
    if "--historia" not in argv:
        print(__doc__)
        return 2
    hist = argv[argv.index("--historia") + 1]
    ev = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.dirname(hist)
    if "--exportar-cruce" in argv:
        return export_cases(argv[argv.index("--exportar-cruce") + 1], hist, ev)
    if "--exportar-reingreso" in argv:
        return export_reentry(argv[argv.index("--exportar-reingreso") + 1], hist, ev)
    if "--sesion" in argv:
        return reconstruct(hist, ev, argv[argv.index("--sesion") + 1])
    out = argv[argv.index("--salida") + 1] if "--salida" in argv else ev
    rows, rth = evaluate(hist, ev)
    report(rows, rth, ev, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
