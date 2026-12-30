"""Compara operaciones de una captura de PRUEBA contra una captura de REFERENCIA en tiempo real, en la misma ventana.

Combinaciones previstas (mnq.ps1 comparar):
  histórico (Tick Replay) vs vivo       ¿el histórico reproduce lo que se vio en vivo?
  Market Replay vs vivo                 ¿el Replay de NinjaTrader reproduce el vivo? (requisito para usarlo como referencia)
  histórico vs Market Replay            mide el histórico en sesiones normales completas (solo si el Replay ya fue validado)
Nada de esto valida rentabilidad.

Uso:
  python -I -X utf8 tools/compare_hist_live.py --ref <captura RT> [--ref ...] --test <captura> [--report salida.txt]
  (alias anteriores: --live = --ref, --hist = --test)

Método:
- Referencia: filas RT_LIVE o RT_PLAYBACK. Clasificación ESTRICTA tal como la escribió el indicador; barridos RECALCULADOS con
  la regla anclada (mismo instante del proveedor, misma cotización, ancla en Bid/Ask, precio sin retroceso).
- Prueba: solo se leen los minutos que existen en la referencia (los archivos pesan GB).
  * Si tiene operaciones HISTÓRICAS en esos minutos: dos lecturas del Bid/Ask asociado:
      a) INGENUA: tal cual.
      b) RECONSTRUIDA: dentro de un mismo instante, si la operación quedó fuera de la cotización previa y NinjaTrader solo movió
         el lado tocado hasta el precio, se conserva la cotización previa (eso hace NT en vivo con los barridos).
  * Si no, se usan sus filas en tiempo real (Replay o vivo) con su propio flujo Bid/Ask y su clasificación estricta.
- Alineación: por segundo UTC, en orden, secuencias (precio, volumen) con difflib (sin heurística 'junk').
"""
import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher

TICK = 0.25
HIST = {"HIST_TICKREPLAY", "HIST_TICKBAR"}
RT = {"RT_LIVE", "RT_PLAYBACK"}


class Row:
    __slots__ = ("utc", "nt", "src", "p", "v", "bid", "ask", "abid", "aask", "side", "reason", "pos", "qb", "qa", "naive", "ext")

    @property
    def sec(self):
        return self.utc[:19]


def tk(s):
    return None if s == "" else int(round(float(s) / TICK))


def load(path, sources, minutes=None):
    """minutes: conjunto de 'AAAA-MM-DDTHH:MM' a conservar (None = todo)."""
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        h = next(r)
        ix = {k: i for i, k in enumerate(h)}
        iu, isrc = ix["utc"], ix["source"]
        for row in r:
            if len(row) != len(h) or row[isrc] not in sources:
                continue
            if minutes is not None and row[iu][:16] not in minutes:
                continue
            d = Row()
            d.utc, d.nt, d.src = row[iu], row[ix["nt_time"]], row[isrc]
            d.p, d.v = tk(row[ix["price"]]), int(row[ix["volume"]])
            d.bid, d.ask = tk(row[ix["bid"]]), tk(row[ix["ask"]])
            d.abid, d.aask = tk(row[ix["attached_bid"]]), tk(row[ix["attached_ask"]])
            d.side, d.reason, d.pos = row[ix["side"]], row[ix["reason"]], row[ix["quote_position"]]
            d.qb, d.qa, d.naive, d.ext = d.bid, d.ask, None, None
            out.append(d)
    return out


def strict(p, b, a):
    """Regla estricta sin controles de procedencia/antigüedad: (lado, motivo, posición)."""
    if b is None or a is None:
        return "UNCLASSIFIED", "NO_QUOTE", "NA"
    if b >= a:
        return "UNCLASSIFIED", "CROSSED_OR_LOCKED", "INVALID_QUOTE"
    if p == a:
        return "BUY_AT_ASK", "OK", "AT_ASK"
    if p == b:
        return "SELL_AT_BID", "OK", "AT_BID"
    if b < p < a:
        return "UNCLASSIFIED", "INSIDE_SPREAD", "INSIDE"
    return "UNCLASSIFIED", "OUTSIDE_QUOTE", ("ABOVE_ASK" if p > a else "BELOW_BID")


def extended(rows, key):
    """Agrega .ext (estricto + barridos anclados) usando la cotización d.qb/d.qa. rows en orden de llegada; key = 'nt' o 'utc'."""
    prev = None
    for d in rows:
        b, a, p, t = d.qb, d.qa, d.p, getattr(d, key)
        sweep = None
        if b is None or a is None:
            prev = None
        else:
            if prev and d.reason == "OUTSIDE_QUOTE" and t == prev[0] and b == prev[2] and a == prev[3]:
                if d.pos == "ABOVE_ASK" and prev[4] == "BUY" and p >= prev[1]:
                    sweep = "BUY"
                elif d.pos == "BELOW_BID" and prev[4] == "SELL" and p <= prev[1]:
                    sweep = "SELL"
            chain = "BUY" if d.side == "BUY_AT_ASK" else "SELL" if d.side == "SELL_AT_BID" else sweep
            prev = (t, p, b, a, chain)
        d.ext = ("BUY_AT_ASK" if d.side == "BUY_AT_ASK" or sweep == "BUY"
                 else "SELL_AT_BID" if d.side == "SELL_AT_BID" or sweep == "SELL" else "UNCLASSIFIED")


def reconstruct(hist):
    """Lectura RECONSTRUIDA del histórico: cotización previa conservada dentro del mismo instante (ver docstring)."""
    q = None
    prev_ts = None
    for d in hist:
        ab, aa, p = d.abid, d.aask, d.p
        if ab is None or aa is None:
            q = None
        elif (q is not None and d.utc == prev_ts
              and ((p > q[1] and aa == p and ab == q[0]) or (p < q[0] and ab == p and aa == q[1]))):
            pass  # continuación de barrido: NT movió el lado tocado al precio; se conserva la cotización previa
        else:
            q = (ab, aa)
        prev_ts = d.utc
        d.qb, d.qa = (q if q else (None, None))
        d.side, d.reason, d.pos = strict(p, d.qb, d.qa)
        d.naive = strict(p, ab, aa)[0]
    extended(hist, "utc")


def delta(rows, field):
    return (sum(d.v for d in rows if getattr(d, field) == "BUY_AT_ASK")
            - sum(d.v for d in rows if getattr(d, field) == "SELL_AT_BID"))


def main(argv):
    test_path, ref_paths, report = None, [], None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("--test", "--hist"):
            test_path = argv[i + 1]; i += 2
        elif a in ("--ref", "--live"):
            ref_paths.append(argv[i + 1]); i += 2
        elif a == "--report":
            report = argv[i + 1]; i += 2
        else:
            print(__doc__); return 2
    if not test_path or not ref_paths:
        print(__doc__); return 2
    if test_path in ref_paths:
        print("La prueba no puede ser también referencia."); return 2
    lines = []

    def say(s=""):
        lines.append(s); print(s)

    # Cada minuto se toma de UNA sola captura de referencia, la que más operaciones tiene en ese minuto
    # (dos gráficos simultáneos duplicarían operaciones; una captura que empieza a mitad de minuto lo tiene incompleto).
    loaded, best = [], {}
    for k, p in enumerate(ref_paths):
        rows = load(p, RT)
        extended(rows, "nt")   # barridos recalculados por captura, en su orden de llegada
        loaded.append(rows)
        cnt = Counter(d.utc[:16] for d in rows)
        for m, c in cnt.items():
            if m not in best or c > best[m][0]:
                best[m] = (c, k)
    ref = [d for k, rows in enumerate(loaded) for d in rows if best[d.utc[:16]][1] == k]
    del loaded
    ref.sort(key=lambda d: d.utc)
    if not ref:
        say("La referencia no tiene operaciones en tiempo real."); return 1
    ref_kind = "+".join(sorted({d.src for d in ref}))
    minutes = {d.utc[:16] for d in ref}

    test = load(test_path, HIST, minutes)
    mode = "HISTORICO"
    if test:
        reconstruct(test)
    else:
        test = load(test_path, RT, minutes)
        mode = "TIEMPO_REAL"
        extended(test, "nt")
    test.sort(key=lambda d: d.utc)
    say(f"Referencia ({ref_kind}): " + " | ".join(ref_paths))
    say(f"Prueba ({mode}{'' if mode == 'HISTORICO' else ': ' + '+'.join(sorted({d.src for d in test}))}): {test_path} "
        f"({len(test)} operaciones en los minutos de la referencia)")
    if not test:
        say("La prueba no tiene operaciones en los minutos de la referencia."); return 1

    lo_s = max(test[0].sec, ref[0].sec)
    hi_s = min(test[-1].sec, ref[-1].sec)
    if lo_s >= hi_s:
        say("No hay ventana común."); return 1
    T = [d for d in test if lo_s < d.sec < hi_s]   # se excluyen el primer y último segundo (pueden estar cortados)
    R = [d for d in ref if lo_s < d.sec < hi_s]
    say(f"Ventana común (segundos completos): {lo_s} → {hi_s} UTC | prueba {len(T)} ops / {sum(d.v for d in T)} contratos | "
        f"referencia {len(R)} ops / {sum(d.v for d in R)} contratos")

    ts, rs = defaultdict(list), defaultdict(list)
    for d in T:
        ts[d.sec].append(d)
    for d in R:
        rs[d.sec].append(d)
    pairs = []
    only_t = only_r = 0
    for sec in sorted(set(ts) | set(rs)):
        a, b = ts.get(sec, []), rs.get(sec, [])
        sm = SequenceMatcher(None, [(x.p, x.v) for x in a], [(x.p, x.v) for x in b], autojunk=False)
        m = 0
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                pairs.append((a[blk.a + k], b[blk.b + k]))
            m += blk.size
        only_t += len(a) - m
        only_r += len(b) - m
    n = len(pairs)
    say(f"Alineadas: {n} | solo prueba: {only_t} | solo referencia: {only_r} | cobertura de la referencia: {100.0 * n / max(1, len(R)):.2f}%")
    if n == 0:
        say("Sin pares alineados."); return 1

    def ms(s):
        return int(s[11:13]) * 3600000 + int(s[14:16]) * 60000 + int(s[17:19]) * 1000 + int(s[20:23])
    dts = Counter(ms(t.utc) - ms(r.utc) for t, r in pairs)
    within = lambda k: sum(c for d, c in dts.items() if abs(d) <= k)
    say(f"Timestamp prueba − referencia (ms): idéntico {100.0 * dts[0] / n:.1f}% | |Δ|≤1 {100.0 * within(1) / n:.1f}% | "
        f"|Δ|≤3 {100.0 * within(3) / n:.1f}% | |Δ|≤20 {100.0 * within(20) / n:.1f}% | más comunes {dts.most_common(5)}")

    def show(title, ft, fr, q):
        m = Counter((getattr(t, ft), getattr(r, fr)) for t, r in q)
        ok = sum(c for (x, y), c in m.items() if x == y)
        say(f"  {title}: acuerdo {ok} de {len(q)} ({100.0 * ok / len(q):.2f}%)")
        for (x, y), c in sorted(m.items(), key=lambda kv: -kv[1])[:8]:
            if x != y:
                say(f"     desacuerdo prueba={x:<13} referencia={y:<13} {c}")

    if mode == "HISTORICO":
        q = [(t, r) for t, r in pairs if t.abid is not None and t.aask is not None]
        say(f"Histórico con Bid/Ask asociado: {len(q)} de {n}")
        if q:
            k = len(q)
            subst = sum(1 for t, _ in q if t.abid == t.p and t.aask == t.abid + 1)
            say(f"  firma de sustitución (Bid = Last, Ask = Bid + 1 tick): {subst} ({100.0 * subst / k:.2f}%)")
            say(f"  Bid/Ask asociado histórico == adjunto por NT en la referencia: {100.0 * sum(1 for t, r in q if (t.abid, t.aask) == (r.abid, r.aask)) / k:.2f}%")
            say(f"  Bid/Ask asociado histórico == cotización real del flujo de la referencia: {100.0 * sum(1 for t, r in q if (t.abid, t.aask) == (r.bid, r.ask)) / k:.2f}%")
            say(f"  Cotización RECONSTRUIDA histórica == flujo de la referencia: {100.0 * sum(1 for t, r in q if (t.qb, t.qa) == (r.bid, r.ask)) / k:.2f}%")
            show("Histórico INGENUO      vs referencia ESTRICTA    ", "naive", "side", q)
            show("Histórico INGENUO      vs referencia CON BARRIDOS", "naive", "ext", q)
            show("Histórico RECONSTRUIDO vs referencia ESTRICTA    ", "side", "side", q)
            show("Histórico RECONSTRUIDO vs referencia CON BARRIDOS", "ext", "ext", q)
            tq, rq = [t for t, _ in q], [r for _, r in q]
            say(f"  Delta (pares alineados): referencia estricto {delta(rq, 'side'):+d} | referencia con barridos {delta(rq, 'ext'):+d} | "
                f"hist ingenuo {delta(tq, 'naive'):+d} | hist reconstruido estricto {delta(tq, 'side'):+d} | hist reconstruido con barridos {delta(tq, 'ext'):+d}")
    else:
        q = [(t, r) for t, r in pairs if t.bid is not None and t.ask is not None and r.bid is not None and r.ask is not None]
        say(f"Pares con cotización en ambos lados: {len(q)} de {n}")
        if q:
            k = len(q)
            say(f"  Cotización del flujo prueba == referencia: {100.0 * sum(1 for t, r in q if (t.bid, t.ask) == (r.bid, r.ask)) / k:.2f}%")
            show("Prueba ESTRICTA     vs referencia ESTRICTA    ", "side", "side", q)
            show("Prueba CON BARRIDOS vs referencia CON BARRIDOS", "ext", "ext", q)
            tq, rq = [t for t, _ in q], [r for _, r in q]
            say(f"  Delta (pares alineados): referencia estricto {delta(rq, 'side'):+d} / con barridos {delta(rq, 'ext'):+d} | "
                f"prueba estricto {delta(tq, 'side'):+d} / con barridos {delta(tq, 'ext'):+d}")
    say("Criterio: una fuente solo sirve para delta si su acuerdo con la referencia es ~100% en esta ventana y en otras.")
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"compare_hist_live.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)\n" + "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
