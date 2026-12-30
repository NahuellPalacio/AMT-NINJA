"""PASE-MIXTO-v0 (descriptivo, 08/12/2026). Pregunta del usuario: «si aplicamos esta misma lógica [125/175 hasta tener margen, después
250/350] al resto de cuentas, ¿pasamos las evaluaciones en un corto plazo?».
Evaluación completa con las reglas de backtest_lucid (MLL por cierre que sube hasta el bloqueo, DLL, objetivo, consistencia) y la
protección del bot (no abre si margen < riesgo del plan x 1,2 -> FRENADA), empezando en cada día de los 695 del estudio en minutos
(E2S-M-v1), con E2S-v1 y los simuladores CAMINO y PESIMISTA. Cuenta nueva (saldo inicial). No envía órdenes, no toca el bot.
Uso: python -I -X utf8 tools/pase_mixto.py <carpeta tools>
"""
import collections
import sys

sys.path.insert(0, sys.argv[1])
import backtest_lucid as bt  # noqa: E402
import e2s_minutos as em  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

PROTECT = 1.2
A50, A25 = bt.ACCOUNTS
PLANS = [("250/350", 250, 350, (2, 5, 10)), ("125/175", 125, 175, (1, 2, 5)), ("75/105", 75, 105, (1, 2, 3))]


def acct_for(name, r, w, q):
    a = dict(A50)
    a.update(name=name, risk=float(r), reward=float(w), qtys=q, prefix="P" + name.split("/")[0])
    return a


def evaluate(acct, seq_small, seq_big, risk_small, risk_big, switch_room, consistency):
    """Plan chico si el margen < switch_room (None = siempre el grande); reglas de run_account + protección del bot."""
    start = acct["start"]
    bal, max_close, best_day = start, start, 0.0
    trades = 0
    for i, (ds, db) in enumerate(zip(seq_small, seq_big)):
        hi = min(max(max_close, start), acct["trail_lock"])
        mll = hi - acct["mll"]
        room = bal - mll
        big = switch_room is None or room >= switch_room
        d, risk = (db, risk_big) if big else (ds, risk_small)
        pnl = 0.0
        if d is not None:
            if room < risk * PROTECT:
                return "FRENADA", i + 1
            trades += 1
            net, worst = d
            dll_level = bal - acct["dll"]
            if bal + worst <= max(mll, dll_level):
                if mll >= dll_level:
                    return "QUEMADA", i + 1
                net = -acct["dll"]
            pnl = net
            bal += pnl
        max_close = max(max_close, bal)
        best_day = max(best_day, pnl)
        profit = bal - start
        if profit >= acct["target"] and best_day <= consistency * profit + 1e-9:
            return "PASA", i + 1
    return "SIN_TERMINAR", len(seq_small)


def main():
    accts = [acct_for(*p) for p in PLANS]
    contracts, dailies, errors, front = nm.load_all(nm.DEFAULT_DB)
    days, sigs = [], {}
    for td in mm.all_days(contracts, front, last=em.TEST_LAST):
        got, why = mm.evaluable(contracts, dailies, front, td)
        if got is None:
            continue
        c, s, sp = got
        sig, w, tr = em.day_trades(s, sp, accts=accts)
        days.append(td)
        if sig is not None:
            sigs[td] = tr
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else "-"
    print(f"PASE-MIXTO-v0 · E2S en {len(days)} días ({days[0]} a {days[-1]}) · cuenta nueva · empezando en cada día")
    cases = [
        ("50K 250/350 fijo", A50, "250/350", "250/350", 250, 250, None),
        ("50K 125/175 -> 250/350 con margen 600", A50, "125/175", "250/350", 125, 250, 600),
        ("50K 125/175 fijo", A50, "125/175", "125/175", 125, 125, None),
        ("25K 125/175 fijo", A25, "125/175", "125/175", 125, 125, None),
        ("25K 75/105 -> 125/175 con margen 300", A25, "75/105", "125/175", 75, 125, 300),
    ]
    for sim in ("CAMINO", "PESIMISTA"):
        seqs = {}
        for a in accts:
            key = (a["name"], sim)
            seqs[a["name"]] = [None if td not in sigs or sigs[td].get(key) is None else (sigs[td][key]["net"], sigs[td][key]["worst"]) for td in days]
        for cons in (0.40, 0.50):
            print(f"\n--- simulador {sim} · consistencia {cons:.0%}")
            print(f"{'caso':40} {'PASA':>6} {'FRENADA':>8} {'QUEMADA':>8} {'SIN_TERM':>9} | días hábiles hasta pasar: mediana / p25 / p75")
            for label, acct, small, big, rs, rb, sw in cases:
                c = collections.Counter()
                dp = []
                for i in range(len(days)):
                    r, d = evaluate(acct, seqs[small][i:], seqs[big][i:], rs, rb, sw, cons)
                    c[r] += 1
                    if r == "PASA":
                        dp.append(d)
                n = len(days)
                q = sorted(dp)
                p25 = q[len(q) // 4] if q else "-"
                p75 = q[int(len(q) * 0.75)] if q else "-"
                print(f"{label:40} {c['PASA'] / n:6.0%} {c['FRENADA'] / n:8.0%} {c['QUEMADA'] / n:8.0%} {c['SIN_TERMINAR'] / n:9.0%} | "
                      f"{med(dp)} / {p25} / {p75}")


main()
