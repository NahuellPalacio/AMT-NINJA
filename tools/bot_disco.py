"""BOT / DISCO — E2S del bot (registro de MNQBotH2 en modo Observar) contra tools/candidatos.py con los ticks del disco de NinjaTrader.
Sirve para cualquier contrato que el bot haya recorrido en una gráfica, aunque no esté en la historia del backtest (03/12/2026: así
se comprobó el E2S del bot con datos reales en MNQ 06-26, 12 de 12 días iguales). SOLO LECTURA: no le pide nada a NinjaTrader.
Uso: python -I -X utf8 tools/bot_disco.py <repo> <carpeta db\\tick\\INSTRUMENTO> <bot_h2_operaciones_OBSERVAR_*.csv> <bot_h2_senales_*.csv>
Lee los ticks con tools/ncd_ticks.py, arma las barras de 1 segundo de la RTH y aplica e2s_signal + plantilla (las reglas de CAND-v1).
Código de salida: 0 = todos los días iguales; 1 = hay diferencias."""
import csv
import os
import sys
from datetime import date, datetime, timedelta

repo, db, ops_path, sen_path = sys.argv[1:5]
sys.path.insert(0, os.path.join(repo, "tools"))
import backtest_lucid as bt  # noqa: E402
import candidatos as cd  # noqa: E402
import fase_b  # noqa: E402
import ncd_ticks as ncd  # noqa: E402
import segundos  # noqa: E402

rows = list(csv.DictReader(open(ops_path, encoding="utf-8")))
sen = list(csv.DictReader(open(sen_path, encoding="utf-8")))
plan = rows[0]["plan"] if rows else "250/350"
acct = bt.ACCOUNTS[0] if plan == "250/350" else bt.ANALYSIS_ACCOUNTS[0]
days_ref = [s["fecha"] for s in sen if s["resultado"] not in ("sin_referencia", "en_curso")]      # días que el bot evaluó
need = sorted(set(days_ref) | {fase_b.prev_weekday(date.fromisoformat(d)).isoformat() for d in days_ref})


def rth_seconds(d):
    """Barras de 1 segundo de la RTH (09:30-16:00 ET) de la fecha d desde el disco, y los archivos que faltan."""
    y, m, dd = map(int, d.split("-"))
    start = ncd.from_dt(datetime(y, m, dd, 8, 0))          # hora de NinjaTrader (UTC-3): cubre de sobra 09:30-16:00 ET todo el año
    end = ncd.from_dt(datetime(y, m, dd, 20, 0))
    tick, ticks, missing = ncd.ticks_between(db, start, end)
    out = []
    for t, px, vol, bid, ask, _, _ in ticks:
        ny, _ = ncd.ny_of(t)
        nyd = ny if isinstance(ny, datetime) else None
        if nyd is None:
            raise SystemExit("ny_of no devolvió un datetime: revisar ncd_ticks.ny_of")
        if nyd.date().isoformat() != d or vol <= 0:
            continue
        s = nyd.hour * 3600 + nyd.minute * 60 + nyd.second - segundos.RTH0
        if s < 0 or s >= 23400:
            continue
        if out and out[-1].s == s:
            b = out[-1]
            b.h, b.l, b.c = max(b.h, px), min(b.l, px), px
        else:
            b = segundos.SBar()
            b.s, b.m, b.end_s, b.ny = s, s // 60, s + 1, nyd.strftime("%Y-%m-%d %H:%M:%S")
            b.o = b.h = b.l = b.c = px
            out.append(b)
    return out, missing


secs, miss = {}, {}
for d in need:
    secs[d], miss[d] = rth_seconds(d)


class MB:
    pass


def minute_bars(ss):
    agg = {}
    for b in ss:
        a = agg.get(b.m)
        if a is None:
            a = MB()
            a.h, a.l = b.h, b.l
            agg[b.m] = a
        else:
            a.h, a.l = max(a.h, b.h), min(a.l, b.l)
    return [agg[m] for m in sorted(agg)]


bot = {r["fecha"]: r for r in rows if r.get("setup") == "E2S-v1"}
same = diff = 0
print(f"E2S del bot ({os.path.basename(ops_path)}) vs candidatos.py con los ticks del disco ({os.path.basename(db)}), plan {plan}")
for d in days_ref:
    p = fase_b.prev_weekday(date.fromisoformat(d)).isoformat()
    if not secs.get(d) or not secs.get(p):
        print(f"  {d}: sin ticks en el disco para ese día o el anterior (faltan {len(miss.get(d, []))} archivos): no se compara")
        continue
    prev = secs[p]
    u = fase_b.unit_ticks(minute_bars(prev))
    sig, why = cd.e2s_signal(secs[d], max(b.h for b in prev), min(b.l for b in prev), u)
    b = bot.get(d)
    if sig is None:
        exp = None
    else:
        tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
        if tpl is None:
            exp = dict(lado=sig["side"], plantilla="-", motivo="NO_OPERA_ESTRUCTURA", entrada="", salida="", usd_neto="", ejecucion_ny="")
        else:
            r, _, net, worst, _, _, _ = cd.template_result(sig, tpl, 1.0)
            exp = dict(lado=sig["side"], plantilla=tpl.name, motivo=r["reason"], entrada=f"{sig['entry'] * 0.25:.2f}", salida=f"{r['exit'] * 0.25:.2f}",
                       usd_neto=f"{net:.2f}", ejecucion_ny=sig["entry_ny"])
    if exp is None and b is None:
        same += 1
        print(f"  {d}: igual — sin evento ({why})")
    elif exp is None or b is None:
        diff += 1
        print(f"  {d}: DIFIERE — bot {'sin fila' if b is None else b['lado'] + ' ' + b['motivo']} | Python {'sin evento (' + why + ')' if exp is None else exp}")
    else:
        bad = [k for k in exp if exp[k] != b[k]]
        if bad:
            diff += 1
            print(f"  {d}: DIFIERE — " + "; ".join(f"{k}: bot {b[k]} vs Python {exp[k]}" for k in bad))
        else:
            same += 1
            print(f"  {d}: igual — {exp['lado']} {exp['plantilla']} {exp['motivo']} entrada {exp['entrada']} {exp['ejecucion_ny'][11:]} salida {exp['salida']} USD {exp['usd_neto']}")
print(f"Resultado: {same} días iguales, {diff} con diferencias" + ("" if diff else " -> COINCIDE"))
sys.exit(1 if diff else 0)
