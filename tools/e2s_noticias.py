"""E2S SIN DÍAS DE NOTICIAS (NOT-v1) — ¿le conviene al bot no operar E2S los días de CPI y de decisión de la Fed?

Ficha fijada antes de mirar ningún resultado de esos días (README, «E2S sin días de noticias — NOT-v1»). No toca el bot.
  Mutación: E2S no opera en todo el día si hay publicación del CPI (08:30 ET) o decisión de una reunión programada de la Fed.
  Fase A (elegir): días de prueba con minutos de E2S-M-v1 hasta el 31/12/2024 (simulador CAMINO, 50K 250/350).
  Fase B (confirmar): minutos del 01/01/2025 al 08/12/2025 (CAMINO) y los 217 días con segundos de CAND-v1.
  S = suma del neto de las operaciones de E2S en días de noticias. SE ADOPTA si S < 0 en A y en B, con >= 10 operaciones en cada
  fase (si no, MUESTRA INSUFICIENTE); si no, NO SE ADOPTA.

Uso (python -I -X utf8):
  e2s_noticias.py --autoprueba
  e2s_noticias.py --dir evidencia [--db <db>] [--salida evidencia]     -> e2s_noticias_resultados.txt
"""
import collections
import csv
import os
import random
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import confirmacion as conf  # noqa: E402
import e2s_minutos as em  # noqa: E402
import e2s_riesgo as er  # noqa: E402
import ncd_minutos as nm  # noqa: E402

VERSION = "NOT-v1"
# Publicaciones del CPI (BLS, archivo de publicaciones; verificado el 06/12/2026). Octubre 2025 no se publicó (cierre del gobierno).
CPI = ["2022-12-13",
       "2023-01-12", "2023-02-14", "2023-03-14", "2023-04-12", "2023-05-10", "2023-06-13", "2023-07-12", "2023-08-10", "2023-09-13",
       "2023-10-12", "2023-11-14", "2023-12-12",
       "2024-01-11", "2024-02-13", "2024-03-12", "2024-04-10", "2024-05-15", "2024-06-12", "2024-07-11", "2024-08-14", "2024-09-11",
       "2024-10-10", "2024-11-13", "2024-12-11",
       "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11", "2025-07-15", "2025-08-12", "2025-09-11",
       "2025-10-24", "2025-12-18",
       "2026-01-13", "2026-02-13", "2026-03-11", "2026-04-10", "2026-05-12", "2026-06-10", "2026-07-14", "2026-08-12", "2026-09-11",
       "2026-10-14", "2026-11-10"]
# Último día de cada reunión programada de la Fed (federalreserve.gov, calendario; verificado el 06/12/2026).
FOMC = ["2022-12-14",
        "2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26", "2023-09-20", "2023-11-01", "2023-12-13",
        "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18", "2024-11-07", "2024-12-18",
        "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17", "2025-10-29", "2025-12-10",
        "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09"]
A_LAST = "2024-12-31"
MIN_TRADES = 10
PERM = 10000
SEED = 20261206


def news_kind(d):
    """'CPI', 'FED', 'CPI+FED' o None para una fecha 'AAAA-MM-DD'."""
    c, f = d in CPI_SET, d in FOMC_SET
    return "CPI+FED" if c and f else ("CPI" if c else ("FED" if f else None))


CPI_SET, FOMC_SET = set(CPI), set(FOMC)


def decide(sa, na, sb, nb, min_n=MIN_TRADES):
    if na < min_n or nb < min_n:
        return "MUESTRA INSUFICIENTE"
    return "SE ADOPTA" if sa < 0 and sb < 0 else "NO SE ADOPTA"


def permutation(days, k, observed, reps=PERM, seed=SEED):
    """Fracción de selecciones al azar de k días (de la lista de días con su neto o 0) cuya suma es <= observed."""
    rng = random.Random(f"{VERSION}|{seed}|{k}|{len(days)}")
    vals = [x for x in days]
    hits = 0
    for _ in range(reps):
        hits += sum(rng.sample(vals, k)) <= observed + 1e-9
    return hits / reps


# ---------------------------------------------------------------- datos
def minute_days(db):
    contracts, dailies, errors, front = nm.load_all(db)
    out = []
    for td, c, sig, tr in er.compute(contracts, dailies, front):
        t = tr.get(("50K", "CAMINO"))
        out.append(dict(fecha=td.isoformat(), fuente="minutos", net=None if t is None else t["net"], worst=None if t is None else t["worst"],
                        entrada=sig["entry_ny"][11:16] if (sig is not None and t is not None) else ""))
    return out


def second_days(ev_dir):
    ent = {}
    with open(os.path.join(ev_dir, "candidatos_operaciones.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] == "E2S-v1" and r["cuenta"] == "50K" and r["plantilla"] not in ("", "-"):
                ent[r["fecha"]] = r["entrada_ny"][11:16]
    out = []
    with open(os.path.join(ev_dir, "candidatos_dias.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["setup"] == "E2S-v1" and r["cuenta"] == "50K" and r["variante"] == "T50":
                op = r["estado"] == "OPERA"
                out.append(dict(fecha=r["fecha"], fuente="segundos", net=float(r["neto"]) if op else None, worst=float(r["peor"]) if op else None,
                                entrada=ent.get(r["fecha"], "") if op else ""))
    return out


# ---------------------------------------------------------------- informe
def phase_report(say, name, days):
    trades = [d for d in days if d["net"] is not None]
    news = [d for d in days if news_kind(d["fecha"])]
    removed = [d for d in trades if news_kind(d["fecha"])]
    s = sum(d["net"] for d in removed)
    tot = sum(d["net"] for d in trades)
    say(f"{name}: {len(days)} días ({days[0]['fecha']} a {days[-1]['fecha']}) | operaciones {len(trades)}, total {tot:+.2f} | días de noticias "
        f"{len(news)} (con operación {len(removed)})")
    wins = sum(1 for d in removed if d["net"] > 0)
    say(f"   Operaciones que la mutación saca: {len(removed)} | ganan {wins} | S = {s:+.2f}" + (f" ({s / len(removed):+.2f} por operación)" if removed else "")
        + f" | el resto: {len(trades) - len(removed)} operaciones, {tot - s:+.2f}" + (f" ({(tot - s) / (len(trades) - len(removed)):+.2f} por operación)" if len(trades) > len(removed) else ""))
    for kind in ("CPI", "FED", "CPI+FED"):
        sub = [d for d in removed if news_kind(d["fecha"]) == kind]
        if sub:
            say(f"      {kind:8}: {len(sub)} operaciones, {sum(d['net'] for d in sub):+.2f}, ganan {sum(1 for d in sub if d['net'] > 0)}")
    fed = [d for d in removed if "FED" in news_kind(d["fecha"])]
    if fed:
        pre = [d for d in fed if d["entrada"] and d["entrada"] < "14:00"]
        post = [d for d in fed if d["entrada"] and d["entrada"] >= "14:00"]
        say(f"      días de Fed: entrada antes de las 14:00 ET {len(pre)} ({sum(d['net'] for d in pre):+.2f}) | desde las 14:00 {len(post)} ({sum(d['net'] for d in post):+.2f})")
    vals = [d["net"] if d["net"] is not None else 0.0 for d in days]
    if news:
        frac = permutation(vals, len(news), s)
        say(f"   Al azar: de {PERM:,} selecciones de {len(news)} días de esta fase, {frac:.1%} suman {s:+.2f} o menos")
    for label, seq in (("sin la mutación", [None if d["net"] is None else (d["net"], d["worst"]) for d in days]),
                       ("con la mutación", [None if d["net"] is None or news_kind(d["fecha"]) else (d["net"], d["worst"]) for d in days])):
        c = collections.Counter(em.run_protected(em.ACCT50, seq[i:])["result"] for i in range(len(seq)))
        say(f"   50K con la protección del bot, empezando en cada uno de los {len(seq)} días, {label}: pasa {c['PASA']} | frenada {c['FRENADA']} | "
            f"sin terminar {c['SIN_TERMINAR']} | se quema {c['QUEMADA']}")
    return s, len(removed)


def run(argv, say):
    ev_dir = argv[argv.index("--dir") + 1] if "--dir" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    mins = minute_days(db)
    secs = second_days(ev_dir)
    a = [d for d in mins if d["fecha"] <= A_LAST]
    b_min = [d for d in mins if d["fecha"] > A_LAST]
    b = b_min + secs
    say(f"Fechas: {len(CPI)} publicaciones del CPI y {len(FOMC)} decisiones de la Fed (dic 2022 a dic 2026). Plan 250/350 en la 50K.")
    say("")
    sa, na = phase_report(say, "FASE A (elegir, minutos)", a)
    say("")
    sb, nb = phase_report(say, "FASE B (confirmar, minutos 2025 + segundos 2026)", b)
    say("   Por partes:")
    for name, part in (("minutos 2025", b_min), ("segundos 2026", secs)):
        rem = [d for d in part if d["net"] is not None and news_kind(d["fecha"])]
        say(f"      {name}: {len(rem)} operaciones en días de noticias, S = {sum(d['net'] for d in rem):+.2f}")
    verdict = decide(sa, na, sb, nb)
    say("")
    say(f"DECISIÓN (ficha): {verdict}   [S fase A {sa:+.2f} con {na} operaciones | S fase B {sb:+.2f} con {nb} operaciones | hace falta S < 0 en las dos y >= {MIN_TRADES} en cada una]")
    return verdict


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    check(news_kind("2024-06-12") == "CPI+FED" and news_kind("2024-06-11") is None and news_kind("2025-10-24") == "CPI" and news_kind("2024-11-07") == "FED",
          "clasificación: 12/06/2024 CPI y Fed el mismo día; 24/10/2025 CPI demorado; 07/11/2024 Fed en jueves")
    check(news_kind("2025-08-22") is None and news_kind("2025-11-13") is None, "la votación por notación del 22/08/2025 no cuenta; octubre 2025 no tuvo CPI")
    check(len(CPI) == len(set(CPI)) and len(FOMC) == len(set(FOMC)) and CPI == sorted(CPI) and FOMC == sorted(FOMC), "fechas sin repetidos y en orden")
    check(all(date.fromisoformat(d).weekday() < 5 for d in CPI + FOMC), "todas las fechas son días hábiles")
    check(decide(-10, 12, -5, 15) == "SE ADOPTA" and decide(-10, 12, 5, 15) == "NO SE ADOPTA" and decide(10, 12, -5, 15) == "NO SE ADOPTA",
          "se adopta solo si S < 0 en las dos fases")
    check(decide(-10, 9, -5, 15) == "MUESTRA INSUFICIENTE" and decide(-10, 12, -5, 9) == "MUESTRA INSUFICIENTE", "menos de 10 en una fase: insuficiente")
    check(decide(0.0, 12, -5, 15) == "NO SE ADOPTA", "S = 0 no alcanza")
    check(permutation([1.0] * 10, 3, 3.0, reps=100) == 1.0 and permutation([1.0] * 10, 3, 2.0, reps=100) == 0.0, "permutación: suma de 3 unos = 3")
    days = [dict(fecha="2024-06-12", net=-100.0, worst=-100.0, entrada="10:00"), dict(fecha="2024-06-13", net=50.0, worst=-5.0, entrada="09:31")]
    lines = []
    s, n = phase_report(lines.append, "T", days)
    check(s == -100.0 and n == 1, "fase sintética: la operación del 12/06/2024 sale; S = -100")
    check(any("antes de las 14:00 ET 1" in x for x in lines), "días de Fed: entrada 10:00 = antes de las 14:00")
    print(f"AUTOPRUEBA e2s_noticias ({VERSION}, escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if "--autoprueba" in argv or "--self-test" in argv:
        return 1 if self_test() else 0
    conf._low_priority()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidencia")
    lines = []

    def say(s=""):
        lines.append(s)
        print(s, flush=True)

    say(f"E2S SIN DÍAS DE NOTICIAS {VERSION} — CPI y Fed   e2s_noticias.py {datetime.now():%Y-%m-%d %H:%M:%S} (hora local de la PC)")
    say("Ficha fijada antes de mirar resultados de esos días: README, «E2S sin días de noticias — NOT-v1». No toca el bot.")
    verdict = run(argv, say)
    say("")
    say(f"VEREDICTO (ficha): {verdict}")
    with open(os.path.join(out_dir, "e2s_noticias_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
