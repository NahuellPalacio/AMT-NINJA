"""E2S-ROLL-v1 — E2S-v1 el primer día de cada contrato, con la referencia del día anterior del MISMO contrato nuevo.
Ficha fijada antes: evidencia/e2s_rollover_ficha.md. DESCRIPTIVO. NO envía órdenes, NO toca el bot.

Mismo código que E2S-M-v1 (e2s_minutos.day_trades): señal, plantillas, simuladores CAMINO y PESIMISTA, comisión 1,00.

Uso (python -I -X utf8):
  e2s_rollover.py [--db <db>] [--salida <dir>]   -> e2s_rollover_resultados.txt y e2s_rollover_operaciones.csv
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import e2s_minutos as em  # noqa: E402
import fase_b  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "E2S-ROLL-v1"
SIMS = ("CAMINO", "PESIMISTA")
ALARM_TOTAL = -500.0      # 50K CAMINO
ALARM_LOSS_SHARE = 0.75   # con 4 operaciones o más
ALARM_MIN_TRADES = 4


def rollover_days(contracts, dailies, front):
    """[(td, contrato nuevo, contrato viejo, sesión td nueva o None, sesión anterior nueva o None, motivo)]."""
    out = []
    for td in sorted(front):
        p = fase_b.prev_weekday(td)
        if p not in front or front[p] == front[td]:
            continue
        new, old = front[td], front[p]
        s = contracts[new][td]
        st = nm.day_status(s, dailies[new])
        if st != "OK":
            out.append((td, new, old, None, None, "día: " + st))
            continue
        sp = contracts[new].get(p)
        if sp is None:
            out.append((td, new, old, None, None, "día anterior sin minutos en el contrato nuevo"))
            continue
        stp = nm.day_status(sp, dailies[new])
        if stp != "OK":
            out.append((td, new, old, None, None, "día anterior en el contrato nuevo: " + stp))
            continue
        out.append((td, new, old, s, sp, "evaluable"))
    return out


def level_gap(contracts, old, sp):
    """(ticks máx, ticks mín): nivel del contrato nuevo − (nivel del viejo + spread al último minuto RTH del día anterior)."""
    so = contracts[old].get(sp.td)
    if so is None or not so.rth or not sp.rth:
        return None
    spread = sp.rth[-1].c - so.rth[-1].c
    hi_new, lo_new = max(b.h for b in sp.rth), min(b.l for b in sp.rth)
    hi_old, lo_old = max(b.h for b in so.rth), min(b.l for b in so.rth)
    return hi_new - (hi_old + spread), lo_new - (lo_old + spread), spread


def main(argv):
    db = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "db")
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidencia")
    if "--db" in argv:
        db = argv[argv.index("--db") + 1]
    if "--salida" in argv:
        out_dir = argv[argv.index("--salida") + 1]
    contracts, dailies, errors, front = nm.load_all(db, strict=False)
    days = rollover_days(contracts, dailies, front)
    lines, rows = [], []
    say = lambda t="": (print(t), lines.append(t))  # noqa: E731
    say(f"{VERSION} — E2S el primer día de cada contrato, referencia = día anterior del contrato nuevo (DESCRIPTIVO)")
    say(f"base: {db} | archivos de minutos ilegibles: {len(errors)}")
    say()
    tot = {(a["name"], sim): [] for a in (em.ACCT50, em.ACCT25) for sim in SIMS}
    n_eval = 0
    for td, new, old, s, sp, why in days:
        head = f"{td} {td.strftime('%a')} {old} -> {new}"
        if s is None:
            say(f"{head}: no cuenta ({why})")
            continue
        n_eval += 1
        gap = level_gap(contracts, old, sp)
        gtxt = f" | nivel nuevo vs viejo+spread: máx {gap[0]:+d} t, mín {gap[1]:+d} t (spread {gap[2] * 0.25:+.2f} pts)" if gap else ""
        hi, lo = max(b.h for b in sp.rth), min(b.l for b in sp.rth)
        sig, why2, trades = em.day_trades(s, sp)
        ref = f"ref {sp.td} máx {hi * 0.25:.2f} mín {lo * 0.25:.2f} U {fase_b.unit_ticks(sp.rth)} t"
        if sig is None:
            say(f"{head}: sin señal ({why2}) | {ref}{gtxt}")
            continue
        parts = []
        for a in (em.ACCT50, em.ACCT25):
            for sim in SIMS:
                t = trades.get((a["name"], sim))
                if t is None:
                    parts.append(f"{a['name']} {sim}: sin plantilla")
                    continue
                tot[(a["name"], sim)].append(t["net"])
                r = t["r"]
                parts.append(f"{a['name']} {sim} {t['tpl'].name} {r['reason']} {t['net']:+.2f}")
                rows.append([VERSION, a["name"], sim, td.isoformat(), new, sig["side"], sig["entry_ny"], f"{sig['entry'] * 0.25:.2f}", sig["risk"],
                             t["tpl"].name, t["tpl"].qty, r["ny"], f"{r['exit'] * 0.25:.2f}", r["reason"], int(bool(r["ambiguous"])), r["ticks"],
                             f"{t['net']:.2f}", f"{t['worst']:.2f}", f"{t['mnet']:.2f}"])
        say(f"{head}: {sig['side']} {sig['entry_ny']} a {sig['entry'] * 0.25:.2f} | {ref}{gtxt}")
        say("     " + " · ".join(parts))
    say()
    say(f"días del rollover: {len(days)} | evaluables: {n_eval}")
    for (name, sim), nets in tot.items():
        n = len(nets)
        lost = sum(1 for x in nets if x < 0)
        say(f"{name:4} {sim:10} operaciones {n:2} | ganan {n - lost:2} pierden {lost:2} | total {sum(nets):+9.2f} USD")
    c50 = tot[(em.ACCT50["name"], "CAMINO")]
    lost = sum(1 for x in c50 if x < 0)
    alarm = sum(c50) < ALARM_TOTAL or (len(c50) >= ALARM_MIN_TRADES and lost / len(c50) >= ALARM_LOSS_SHARE)
    say()
    say(f"LECTURA (ficha): {'ALARMA' if alarm else 'SIN ALARMA'} [50K CAMINO total {sum(c50):+.2f} (alarma < {ALARM_TOTAL:.0f}); "
        f"pierden {lost} de {len(c50)} (alarma >= 75 % con {ALARM_MIN_TRADES}+)]")
    with open(os.path.join(out_dir, "e2s_rollover_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "e2s_rollover_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "cuenta", "simulador", "fecha", "contrato", "lado", "entrada_ny", "entrada", "riesgo_ticks", "plantilla", "cantidad",
                    "salida_ny", "salida", "motivo", "orden_desconocido", "ticks_por_contrato", "usd_neto", "peor_usd", "usd_espejo"])
        w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
