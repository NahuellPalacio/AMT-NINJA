"""Verificador independiente de capturas de MNQDataProbe (solo biblioteca estándar).

Relee *_trades.csv, reimplementa la regla de clasificación por Bid/Ask de forma independiente
del código C#, y comprueba: encabezado, secuencia (huecos = registros perdidos en tiempo real),
conservación de volumen, coherencia lado/motivo/posición y latencia recv_utc - utc.
Agrega un diagnóstico DESCRIPTIVO (no reclasifica): barridos fuera de cotización, spread,
antigüedad de la cotización y relación con el Bid/Ask que adjunta NinjaTrader.

Uso:
  python -I -X utf8 tools/verify_capture.py <trades.csv> [--max-age 60] [--classify-playback 1]
                                            [--expected archivo] [--report salida.txt]
Código de salida 0 si no hay inconsistencias. Funciona sobre archivos que NinjaTrader aún está escribiendo
(verifica lo escrito hasta ese momento; una última línea incompleta se ignora y se informa).
"""
import calendar
import csv
import math
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

TICK = 0.25
HEADER = ("seq,source,nt_time,utc,ny_time,tz_flags,recv_utc,price,volume,quote_origin,bid,ask,bid_size,ask_size,quote_age_ms,"
          "attached_bid,attached_ask,quote_position,side,reason,sweep,trade_date,segment,ib,day_type,missing").split(",")
HEADER_V1 = [h for h in HEADER if h != "sweep"]   # capturas v0.1 / v0.2 (sin columna sweep)
RT = {"RT_LIVE", "RT_PLAYBACK", "TRANSITION"}


class SweepRule:
    """Reimplementación independiente de SweepTracker (C#). Ver docstring en MnqAmtCore.cs."""

    def __init__(self):
        self.prev = None  # (nt_time, price_ticks, bid_ticks, ask_ticks, chain)

    def reset(self):
        self.prev = None

    def evaluate(self, d, price):
        bid, ask = fnum(d["bid"]), fnum(d["ask"])
        if not on_grid(bid) or not on_grid(ask) or not on_grid(price):
            self.prev = None
            return "NONE"
        p, b, a = ticks(price), ticks(bid), ticks(ask)
        sweep = "NONE"
        if self.prev is not None and d["reason"] == "OUTSIDE_QUOTE":
            t0, p0, b0, a0, chain = self.prev
            if d["nt_time"] == t0 and b == b0 and a == a0:
                if d["quote_position"] == "ABOVE_ASK" and chain == "BUY" and p >= p0:
                    sweep = "BUY_SWEEP"
                elif d["quote_position"] == "BELOW_BID" and chain == "SELL" and p <= p0:
                    sweep = "SELL_SWEEP"
        self.prev = (d["nt_time"], p, b, a, self._chain(d, sweep))
        return sweep

    @staticmethod
    def _chain(d, sweep):
        return ("BUY" if d["side"] == "BUY_AT_ASK" else "SELL" if d["side"] == "SELL_AT_BID"
                else "BUY" if sweep == "BUY_SWEEP" else "SELL" if sweep == "SELL_SWEEP" else "NONE")

    def override_chain(self, d, sweep):
        if self.prev is not None:
            self.prev = self.prev[:4] + (self._chain(d, sweep),)


def on_grid(x):
    if x is None or math.isnan(x) or x <= 0:
        return False
    q = x / TICK
    return abs(q - round(q)) < 1e-6


def ticks(x):
    return int(round(x / TICK))


def fnum(s):
    return float(s) if s != "" else None


def classify(price, volume, bid, ask, verified, age_s, max_age):
    """Reimplementación independiente de BidAskClassifier.Classify. Devuelve (side, reason)."""
    if volume <= 0:
        return "UNCLASSIFIED", "INVALID_VOLUME"
    if not on_grid(price):
        return "UNCLASSIFIED", "INVALID_PRICE"
    if bid is None or ask is None:
        return "UNCLASSIFIED", "NO_QUOTE"
    if not verified:
        return "UNCLASSIFIED", "PROVENANCE_UNVERIFIED"
    if not on_grid(bid) or not on_grid(ask):
        return "UNCLASSIFIED", "INVALID_QUOTE"
    b, a, p = ticks(bid), ticks(ask), ticks(price)
    if b >= a:
        return "UNCLASSIFIED", "CROSSED_OR_LOCKED"
    if max_age > 0:
        if age_s is None or age_s < 0:
            return "UNCLASSIFIED", "QUOTE_AGE_UNKNOWN"
        if age_s > max_age:
            return "UNCLASSIFIED", "STALE_QUOTE"
    if p == a:
        return "BUY_AT_ASK", "OK"
    if p == b:
        return "SELL_AT_BID", "OK"
    return "UNCLASSIFIED", ("INSIDE_SPREAD" if b < p < a else "OUTSIDE_QUOTE")


def parse_iso(s):
    if not s:
        return None
    s = s.rstrip("Z")
    base, _, frac = s.partition(".")
    dt = datetime.strptime(base, "%Y-%m-%dT%H:%M:%S")
    return calendar.timegm(dt.timetuple()) + (float("0." + frac) if frac else 0.0)


def pct(sorted_vals, q):
    return sorted_vals[int(q * (len(sorted_vals) - 1))]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = argv[1]
    max_age, classify_playback, expected, report = 60.0, True, None, None
    i = 2
    while i < len(argv):
        if argv[i] == "--max-age":
            max_age = float(argv[i + 1]); i += 2
        elif argv[i] == "--classify-playback":
            classify_playback = argv[i + 1] == "1"; i += 2
        elif argv[i] == "--expected":
            expected = argv[i + 1]; i += 2
        elif argv[i] == "--report":
            report = argv[i + 1]; i += 2
        else:
            print("argumento desconocido:", argv[i]); return 2

    out = []

    def say(line=""):
        out.append(line)
        print(line)

    problems = []
    stats = defaultdict(lambda: defaultdict(int))
    lat = []
    prev_rt_seq = None
    rt_gaps = rt_missing = 0
    prev_utc = {}
    backward = defaultdict(int)
    rows = 0
    truncated = 0
    # diagnóstico
    prev = None
    outside = outside_burst = outside_attached_eq = 0
    outside_ticks = Counter()
    spreads = Counter()
    ages = []
    per_ts = Counter()
    first_utc = last_utc = None

    sweep_rule = SweepRule()
    has_sweep_col = True
    sweep_gap_rows = 0
    unverifiable_ts = None
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        header = next(r)
        if header == HEADER_V1:
            has_sweep_col = False
        elif header != HEADER:
            problems.append("encabezado distinto del esperado")
        cols = HEADER if has_sweep_col else HEADER_V1
        for row in r:
            if len(row) != len(cols):
                truncated += 1
                continue
            rows += 1
            d = dict(zip(cols, row))
            src = d["source"]
            seq = int(d["seq"])
            vol = int(d["volume"])
            price = fnum(d["price"])
            st = stats[src]
            st["events"] += 1

            gap_before = False
            if src in RT:
                if prev_rt_seq is not None and seq != prev_rt_seq + 1:
                    rt_gaps += 1
                    rt_missing += seq - prev_rt_seq - 1
                    gap_before = True
                prev_rt_seq = seq

            u = parse_iso(d["utc"])
            first_utc = u if first_utc is None else first_utc
            last_utc = u
            if src in prev_utc and u < prev_utc[src]:
                backward[src] += 1
            prev_utc[src] = u
            if d["recv_utc"]:
                lat.append((parse_iso(d["recv_utc"]) - u) * 1000.0)

            if vol <= 0:
                st["invalid_volume_events"] += 1
            else:
                st["processed"] += vol
                if d["side"] == "BUY_AT_ASK":
                    st["buy"] += vol
                elif d["side"] == "SELL_AT_BID":
                    st["sell"] += vol
                else:
                    st["unclassified"] += vol
                st["reason:" + d["reason"]] += vol

            if d["side"] == "BUY_AT_ASK" and (d["reason"] != "OK" or d["quote_position"] != "AT_ASK"):
                problems.append(f"seq {seq}: BUY sin OK/AT_ASK")
            if d["side"] == "SELL_AT_BID" and (d["reason"] != "OK" or d["quote_position"] != "AT_BID"):
                problems.append(f"seq {seq}: SELL sin OK/AT_BID")
            if src.startswith("HIST") and d["side"] != "UNCLASSIFIED":
                problems.append(f"seq {seq}: histórico clasificado (no permitido)")

            if src in ("RT_LIVE", "RT_PLAYBACK"):
                verified = src == "RT_LIVE" or classify_playback
                age = fnum(d["quote_age_ms"])
                side, reason = classify(price, vol, fnum(d["bid"]), fnum(d["ask"]), verified,
                                        None if age is None else age / 1000.0, max_age)
                if (side, reason) != (d["side"], d["reason"]):
                    st["reclass_mismatch"] += 1
                    if st["reclass_mismatch"] <= 5:
                        problems.append(f"seq {seq}: reclasificación {side}/{reason} != archivo {d['side']}/{d['reason']}")

                # --- métrica secundaria: barridos (reimplementación independiente) ---
                # Tras un hueco de secuencia la cadena pudo empezar en filas no escritas: las filas de ese mismo
                # instante no se pueden verificar; se adopta el valor del archivo y se cuentan aparte.
                if gap_before:
                    sweep_rule.reset()
                    unverifiable_ts = d["nt_time"]
                elif d["nt_time"] != unverifiable_ts:
                    unverifiable_ts = None
                sweep = sweep_rule.evaluate(d, price)
                if has_sweep_col and d["sweep"] != sweep:
                    if unverifiable_ts is not None:
                        sweep_gap_rows += 1
                        sweep = d["sweep"]
                        sweep_rule.override_chain(d, sweep)
                    else:
                        st["sweep_mismatch"] += 1
                        if st["sweep_mismatch"] <= 5:
                            problems.append(f"seq {seq}: barrido recalculado {sweep} != archivo {d['sweep']}")
                if vol > 0:
                    if sweep == "BUY_SWEEP":
                        st["sweep_buy"] += vol
                    elif sweep == "SELL_SWEEP":
                        st["sweep_sell"] += vol

                # --- diagnóstico descriptivo ---
                per_ts[d["nt_time"]] += 1
                if age is not None:
                    ages.append(age)
                if d["bid"] and d["ask"]:
                    spreads[ticks(float(d["ask"])) - ticks(float(d["bid"]))] += 1
                if d["reason"] == "OUTSIDE_QUOTE":
                    outside += 1
                    up = d["quote_position"] == "ABOVE_ASK"
                    ref = float(d["ask"]) if up else float(d["bid"])
                    outside_ticks[abs(ticks(price) - ticks(ref))] += 1
                    att = d["attached_ask"] if up else d["attached_bid"]
                    if att and float(att) == price:
                        outside_attached_eq += 1
                    if (prev is not None and prev["nt_time"] == d["nt_time"] and prev["bid"] == d["bid"] and prev["ask"] == d["ask"]
                            and prev["quote_position"] in (("AT_ASK", "ABOVE_ASK") if up else ("AT_BID", "BELOW_BID"))):
                        outside_burst += 1
                prev = d
            else:
                sweep_rule.reset()   # igual que el C#: histórico y transición rompen la cadena
            if has_sweep_col and src not in ("RT_LIVE", "RT_PLAYBACK") and d["sweep"] != "NONE":
                problems.append(f"seq {seq}: barrido fuera del flujo en tiempo real")

    say(f"Archivo: {path}")
    utc = timezone.utc
    span = "" if first_utc is None else (f" | cubre {datetime.fromtimestamp(first_utc, utc):%Y-%m-%d %H:%M:%S} → "
                                         f"{datetime.fromtimestamp(last_utc, utc):%H:%M:%S} UTC")
    say(f"Filas: {rows}{span}")
    if truncated:
        say(f"Líneas incompletas ignoradas: {truncated} (normal si NinjaTrader está escribiendo el archivo)")
    for src, st in sorted(stats.items()):
        conserved = st["buy"] + st["sell"] + st["unclassified"] == st["processed"]
        say(f"[{src}] eventos={st['events']} vol_procesado={st['processed']} compra={st['buy']} venta={st['sell']} "
            f"no_clasif={st['unclassified']} delta={st['buy'] - st['sell']} vol_invalido_ev={st['invalid_volume_events']} "
            f"conservación={'OK' if conserved else 'FALLA'} reclasif_distinta={st['reclass_mismatch']} retrocesos_utc={backward[src]}")
        reasons = {k[7:]: v for k, v in st.items() if k.startswith("reason:") and k != "reason:OK"}
        if reasons:
            say("   no clasificado por motivo: " + ", ".join(f"{k}={v}" for k, v in sorted(reasons.items())))
        if not conserved:
            problems.append(f"{src}: conservación de volumen falla")
        if src in ("RT_LIVE", "RT_PLAYBACK"):
            sb, ss = st["sweep_buy"], st["sweep_sell"]
            unc_ext = st["unclassified"] - sb - ss
            ext_ok = (st["buy"] + sb) + (st["sell"] + ss) + unc_ext == st["processed"] and sb + ss <= st["reason:OUTSIDE_QUOTE"] and unc_ext >= 0
            origin = ("columna sweep del archivo, recalculada: diferencias=" + str(st["sweep_mismatch"])
                      + (f", no verificables tras hueco={sweep_gap_rows}" if sweep_gap_rows else "")) if has_sweep_col \
                else "CALCULADO por el verificador (captura sin columna sweep)"
            say(f"   delta con barridos (secundario)={st['buy'] + sb - st['sell'] - ss} | barrido compra={sb} venta={ss} | "
                f"no_clasif={unc_ext} | conservación={'OK' if ext_ok else 'FALLA'} | origen: {origin}")
            if not ext_ok:
                problems.append(f"{src}: conservación de la métrica con barridos falla")
    say(f"Secuencia tiempo real: huecos={rt_gaps} registros_faltantes={rt_missing}")
    if rt_gaps:
        problems.append(f"{rt_missing} registros de tiempo real faltan (descartes o pérdida)")
    if lat:
        ls = sorted(lat)
        say(f"Latencia recv_utc - utc (ms): n={len(ls)} min={ls[0]:.1f} mediana={statistics.median(ls):.1f} p95={pct(ls, .95):.1f} max={ls[-1]:.1f}")
        say("   (incluye el desfase del reloj de la PC; ~0 constante sugeriría timestamp local)")

    if per_ts:
        say("--- Diagnóstico descriptivo (no reclasifica) ---")
        multi = sum(1 for v in per_ts.values() if v > 1)
        say(f"Timestamps con >1 operación: {multi} de {len(per_ts)} (máx {max(per_ts.values())} en el mismo instante)")
        if spreads:
            say("Spread de la cotización usada (ticks): " + ", ".join(f"{k}:{v}" for k, v in sorted(spreads.items())))
        if ages:
            a = sorted(ages)
            say(f"Antigüedad de la cotización (ms): mediana={statistics.median(a):.3f} p95={pct(a, .95):.1f} max={a[-1]:.1f}")
        if outside:
            say(f"Fuera de cotización: {outside} eventos | continúan un barrido (mismo instante, mismo lado, cotización sin cambios): "
                f"{outside_burst} ({100.0 * outside_burst / outside:.1f}%)")
            say(f"   distancia en ticks: " + ", ".join(f"{k}:{v}" for k, v in sorted(outside_ticks.items())))
            say(f"   NinjaTrader adjunta Bid/Ask = precio de la operación en {outside_attached_eq} de {outside} (el adjunto no es evidencia independiente)")

    if expected:
        exp = {}
        with open(expected, encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    exp[k] = int(v)
        agg = defaultdict(int)
        for st in stats.values():
            for k in ("processed", "buy", "sell", "unclassified", "invalid_volume_events", "events", "sweep_buy", "sweep_sell"):
                agg[k] += st[k]
        agg["delta"] = agg["buy"] - agg["sell"]
        agg["delta_ext"] = agg["delta"] + agg["sweep_buy"] - agg["sweep_sell"]
        for k, v in exp.items():
            if agg[k] != v:
                problems.append(f"esperado {k}={v}, archivo {agg[k]}")
        say("Comparación con valores esperados: " + ("OK" if not any(p.startswith("esperado") for p in problems) else "FALLA"))

    if problems:
        say("INCONSISTENCIAS:")
        for p in problems[:50]:
            say("  - " + p)
    else:
        say("SIN INCONSISTENCIAS")

    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"verify_capture.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n")
            f.write("\n".join(out) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
