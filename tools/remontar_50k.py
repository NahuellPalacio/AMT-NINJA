"""REMONTAR-v0 (descriptivo, 08/12/2026): una 50K a 350 USD de su límite de pérdida (MLL) quiere llegar a 50.900.
Con E2S-v1 (el setup que opera el bot) sobre los días del estudio de minutos E2S-M-v1 (12 contratos, 2023-2025), mismas reglas y
simuladores (CAMINO y PESIMISTA). Para cada plan de montos y empezando en cada día: LLEGA a la meta, queda FRENADA (la protección
del bot no deja abrir: margen < riesgo x 1,2) o se QUEMA (el peor momento de la operación toca el MLL).
Supuestos: el MLL NO sube mientras el saldo esté por debajo del máximo anterior (50.997 si el MLL es 48.997), así que hasta 50.900
queda fijo; una operación por día como mucho (E2S); la DLL no se toca con una sola operación de estos montos.
No envía órdenes, no toca el bot; lee las barras de minuto de NinjaTrader (solo lectura) igual que e2s_minutos.py.
"""
import collections
import os
import sys

TOOLS = sys.argv[1]
sys.path.insert(0, TOOLS)
import backtest_lucid as bt  # noqa: E402
import e2s_minutos as em  # noqa: E402
import mecha_minutos as mm  # noqa: E402
import ncd_minutos as nm  # noqa: E402

MLL = float(sys.argv[2]) if len(sys.argv) > 2 else 48997.0
ROOM = float(sys.argv[3]) if len(sys.argv) > 3 else 350.0
GOAL = float(sys.argv[4]) if len(sys.argv) > 4 else 50900.0
PROTECT = 1.2

base = dict(bt.ACCOUNTS[0])
PLANS = [("250/350", 250, 350, (2, 5, 10)), ("150/250", 150, 250, (1, 2, 3, 6)), ("125/175", 125, 175, (1, 2, 5)),
         ("100/140", 100, 140, (1, 2, 4)), ("75/105", 75, 105, (1, 2, 3))]
accts = []
for name, r, w, q in PLANS:
    a = dict(base)
    a.update(name=name, risk=float(r), reward=float(w), qtys=q, prefix="P" + name.split("/")[0])
    accts.append(a)


def climb(seq, risk):
    """seq: días (None o (neto, peor)) desde el día de inicio. Devuelve (resultado, días hábiles, operaciones, saldo)."""
    bal = MLL + ROOM
    trades = 0
    for i, d in enumerate(seq):
        if d is None:
            continue
        if bal - MLL < risk * PROTECT:
            return "FRENADA", i + 1, trades, bal
        net, worst = d
        trades += 1
        if bal + worst <= MLL:
            return "QUEMADA", i + 1, trades, bal + worst
        bal += net
        if bal >= GOAL - 1e-9:
            return "LLEGA", i + 1, trades, bal
    return "SIN_TERMINAR", len(seq), trades, bal


def climb_mixed(seq_small, seq_big, risk_small, risk_big, switch_room):
    """Plan chico mientras el margen sea < switch_room; con margen >= switch_room, el grande. Mismas reglas que climb."""
    bal = MLL + ROOM
    trades = 0
    for i, (ds, db) in enumerate(zip(seq_small, seq_big)):
        room = bal - MLL
        big = room >= switch_room
        d, risk = (db, risk_big) if big else (ds, risk_small)
        if d is None:
            continue
        if room < risk * PROTECT:
            return "FRENADA", i + 1, trades, bal
        net, worst = d
        trades += 1
        if bal + worst <= MLL:
            return "QUEMADA", i + 1, trades, bal + worst
        bal += net
        if bal >= GOAL - 1e-9:
            return "LLEGA", i + 1, trades, bal
    return "SIN_TERMINAR", len(seq_small), trades, bal


def main():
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
    print(f"REMONTAR-v0 · MLL {MLL:,.0f} · margen inicial {ROOM:,.0f} (saldo {MLL + ROOM:,.0f}) · meta {GOAL:,.0f} (+{GOAL - MLL - ROOM:,.0f})")
    print(f"Días evaluables {len(days)} ({days[0]} a {days[-1]}), días con señal E2S {len(sigs)}")
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else "-"
    for sim in ("CAMINO", "PESIMISTA"):
        print(f"\n--- simulador {sim} (empezando en cada uno de los {len(days)} días)")
        print(f"{'plan':8} {'oper.':>5} {'gana%':>6} {'neto/op':>8} {'sin operar':>10} | {'LLEGA':>6} {'FRENADA':>8} {'QUEMADA':>8} {'SIN_TERM':>8} | "
              f"{'días hasta llegar (mediana / p75)':>34} {'oper. hasta llegar':>18}")
        for a in accts:
            key = (a["name"], sim)
            seq = [None if td not in sigs or sigs[td].get(key) is None else (sigs[td][key]["net"], sigs[td][key]["worst"]) for td in days]
            tr = [x for x in seq if x is not None]
            skipped = sum(1 for td in days if td in sigs and sigs[td].get(key) is None)
            wins = sum(1 for x in tr if x[0] > 0)
            c = collections.Counter()
            dl, ol = [], []
            for i in range(len(seq)):
                r, d, n, b = climb(seq[i:], a["risk"])
                c[r] += 1
                if r == "LLEGA":
                    dl.append(d)
                    ol.append(n)
            p75 = sorted(dl)[int(len(dl) * 0.75)] if dl else "-"
            tot = len(seq)
            print(f"{a['name']:8} {len(tr):5d} {wins / len(tr):6.0%} {sum(x[0] for x in tr) / len(tr):+8.2f} {skipped:10d} | "
                  f"{c['LLEGA'] / tot:6.0%} {c['FRENADA'] / tot:8.0%} {c['QUEMADA'] / tot:8.0%} {c['SIN_TERMINAR'] / tot:8.0%} | "
                  f"{str(med(dl)) + ' / ' + str(p75):>34} {str(med(ol)):>18}")
        # Mixto (pregunta del usuario del 08/12: «si vamos con 250 a 350 la remontamos más fácil?»): 125/175 hasta tener margen, después 250/350.
        seqs = {}
        for a in accts:
            key = (a["name"], sim)
            seqs[a["name"]] = [None if td not in sigs or sigs[td].get(key) is None else (sigs[td][key]["net"], sigs[td][key]["worst"]) for td in days]
        for sw in (600, 750, 900, 1100):
            c = collections.Counter()
            dl = []
            for i in range(len(days)):
                r, d, n, b = climb_mixed(seqs["125/175"][i:], seqs["250/350"][i:], 125.0, 250.0, sw)
                c[r] += 1
                if r == "LLEGA":
                    dl.append(d)
            tot = len(days)
            p75 = sorted(dl)[int(len(dl) * 0.75)] if dl else "-"
            label = f"125>250@{sw}"
            print(f"{label:14} {'':>31} | {c['LLEGA'] / tot:6.0%} {c['FRENADA'] / tot:8.0%} {c['QUEMADA'] / tot:8.0%} {c['SIN_TERMINAR'] / tot:8.0%} | "
                  f"{str(med(dl)) + ' / ' + str(p75):>34}")


main()
