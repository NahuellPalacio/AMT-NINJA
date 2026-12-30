"""E2S DE NOCHE CON SEGUNDOS (E2S-ASIA-SEG-v1) — ¿cuál de los dos simuladores de minutos acierta de noche?
Ficha: evidencia/e2s_asia_segundos_ficha.md, congelada el 2026-12-11 19:40:39 -0300 antes de escribir este código
(sha256 aaf8f211b186d5922e1fd49430a4a80d5129ce38f2a0044b7f0c1cd5ee740c19). NO envía órdenes, NO toca el bot ni NinjaTrader.

En las noches de E2S-ASIA-v1 que tienen ticks en el disco (db\\tick\\MNQ MM-AA, seis archivos por noche) arma barras de 1 segundo de la
franja 21:00-03:00 hora argentina y rehace las mismas operaciones con el estándar de segundos del proyecto
(candidatos.template_result, BT-v1). Los niveles, la U y el contrato son los de los minutos, igual que en E2S-ASIA-v1: lo único que
cambia es con qué se simula la franja. Compara contra CAMINO y PESIMISTA y mide el sesgo de cada uno.

Uso (python -I -X utf8):
  e2s_asia_segundos.py --autoprueba                 escenarios SINTÉTICOS (antes de correr)
  e2s_asia_segundos.py [--db <db>] [--salida <dir>] -> e2s_asia_segundos_resultados.txt y e2s_asia_segundos_operaciones.csv
"""
import collections
import csv
import os
import struct
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import candidatos as cand  # noqa: E402
import e2s_asia as ea  # noqa: E402
import fase_b  # noqa: E402
import ncd_minutos as nm  # noqa: E402
import ncd_ticks as nt  # noqa: E402
import segundos  # noqa: E402

VERSION = "E2S-ASIA-SEG-v1"
FICHA_SHA256 = "aaf8f211b186d5922e1fd49430a4a80d5129ce38f2a0044b7f0c1cd5ee740c19"
MIN_COMPARED = 30
PUBLISHED = {("PRINCIPAL", "25K"): (233, 2131.00), ("PRINCIPAL", "50K"): (233, 4098.00),      # E2S-ASIA-v1, CAMINO, toda la historia
             ("N", "25K"): (237, 5767.00), ("N", "50K"): (237, 11180.00)}
MONTH_OF = {v: k for k, v in nm.MONTHS.items()}
RULES = ("PRINCIPAL", "N")
SIMS = ("CAMINO", "PESIMISTA")


def tick_folder(db_root, contract):
    """'MNQ_DEC26' -> <db>\\tick\\MNQ 12-26."""
    root, code = contract.split("_")
    return os.path.join(db_root, "tick", f"{root} {MONTH_OF[code[:3]]}-{code[3:]}")


def seconds_from_ticks(ticks, start_t, start_dt):
    """Barras de 1 segundo (segundo 0 = inicio de la franja) con los ticks en su orden. Un tick con volumen 0 no cuenta; un tick con
    hora anterior a la de la barra en curso se suma a esa barra (el orden del archivo manda)."""
    out = []
    for row in ticks:
        t, px, vol = row[0], row[1], row[2]
        if vol <= 0:
            continue
        s = (t - start_t) // nt.SEC
        if out and s <= out[-1].s:
            b = out[-1]
            b.h, b.l, b.c = max(b.h, px), min(b.l, px), px
        else:
            b = segundos.SBar()
            b.s, b.m, b.end_s = s, s // 60, s + 1
            b.ny = (start_dt + timedelta(seconds=s)).strftime("%Y-%m-%d %H:%M:%S")      # hora ARGENTINA, como la franja de minutos
            b.o = b.h = b.l = b.c = px
            out.append(b)
    return out


def minute_hl(secs):
    agg = {}
    for b in secs:
        a = agg.get(b.m)
        agg[b.m] = (b.h, b.l) if a is None else (max(a[0], b.h), min(a[1], b.l))
    return agg


def reading(n_cmp, sec_total, cam_total_cmp, hist_n, hist_total, keep="SE MANTIENE"):
    """(lectura, detalle) de la ficha: (1) total con segundos > 0 y (2) total de CAMINO en toda la historia menos el sesgo medido > 0."""
    if n_cmp < MIN_COMPARED:
        return "MUESTRA INSUFICIENTE", dict(n=n_cmp)
    bias = (cam_total_cmp - sec_total) / n_cmp
    adj = hist_total - bias * hist_n
    ok1, ok2 = sec_total > 0, adj > 0
    return (keep if ok1 and ok2 else "SE DESCARTA"), dict(n=n_cmp, bias=bias, adj=adj, ok1=ok1, ok2=ok2)


def run(argv, say, out_dir):
    db = argv[argv.index("--db") + 1] if "--db" in argv else nm.DEFAULT_DB
    ea.use_asia_constants()
    a50, a25 = ea.accounts()
    accts = (a25, a50)
    data, errors = ea.load_mnq(db)
    nights, _ = ea.evaluable_nights(data)
    say(f"{VERSION} · ficha sha256 {FICHA_SHA256[:16]}… · noches evaluables de E2S-ASIA-v1: {len(nights)}")
    hist = {k: [0, 0.0] for k in PUBLISHED}
    why_t = collections.Counter()
    tick_errors = []
    min_total = min_same = min_missing = 0
    st = {(r, a["name"]): collections.Counter() for r in RULES for a in accts}
    sg = {r: collections.Counter() for r in RULES}
    notes = {r: [] for r in RULES}
    per_q = {(r, a["name"]): collections.defaultdict(lambda: [0, 0.0]) for r in RULES for a in accts}
    rows_csv = []
    first_night = last_night = None
    for d, c, win, ref, un in nights:
        u = fase_b.unit_ticks(ref)
        hi, lo = max(b.h for b in ref), min(b.l for b in ref)
        mins = {}
        for rule, uu in (("PRINCIPAL", u), ("N", un)):
            if uu is None:
                continue
            sig_m, _, tr_m = ea.night_trades(win, hi, lo, uu, accts)
            mins[rule] = (sig_m, tr_m, uu)
            for acct in accts:
                t = tr_m.get((acct["name"], "CAMINO")) if sig_m is not None else None
                if t is not None:
                    hist[(rule, acct["name"])][0] += 1
                    hist[(rule, acct["name"])][1] += t["net"]
        folder = tick_folder(db, c)
        start_dt = datetime(d.year, d.month, d.day, 21, 0)
        start_t, end_t = nt.from_dt(start_dt), nt.from_dt(start_dt + timedelta(hours=6))
        files = nt.hour_files(folder, start_t, end_t)
        if not all(ok for _, ok in files):
            why_t["faltan_archivos_de_ticks" if any(ok for _, ok in files) else "sin_ticks_en_el_disco"] += 1
            continue
        try:
            _, ticks, _ = nt.ticks_between(folder, start_t, end_t)
        except nt.NcdError as e:
            why_t["ticks_ilegibles"] += 1
            tick_errors.append(f"{d} {c}: {e}")
            continue
        secs = seconds_from_ticks(ticks, start_t, start_dt)
        if not secs:
            why_t["sin_ticks_en_la_franja"] += 1
            continue
        why_t["con_ticks"] += 1
        first_night = d if first_night is None else first_night
        last_night = d
        agg = minute_hl(secs)
        for b in win:
            min_total += 1
            min_same += agg.get(b.m) == (b.h, b.l)
        min_missing += len(set(agg) - {b.m for b in win})
        for rule in RULES:
            if rule not in mins:
                continue
            sig_m, tr_m, uu = mins[rule]
            sig_s, why_s = ea.asia_signal(secs, hi, lo, uu)
            g = sg[rule]
            g["noches"] += 1
            if sig_m is None and sig_s is None:
                g["ninguna_señal_en_los_dos"] += 1
                continue
            if sig_m is not None and sig_s is not None:
                same = sig_s["side"] == sig_m["side"] and sig_s["entry_ny"][:16] == sig_m["entry_ny"][:16]
                g["señal_en_los_dos"] += 1
                g["mismo_lado_y_minuto"] += same
                if not same:
                    notes[rule].append(f"{d}: segundos {sig_s['side']} {sig_s['entry_ny'][11:19]} | minutos {sig_m['side']} {sig_m['entry_ny'][11:16]}")
            elif sig_s is not None:
                g["señal_solo_con_segundos"] += 1
                notes[rule].append(f"{d}: señal solo con segundos ({sig_s['side']} {sig_s['entry_ny'][11:19]})")
            else:
                g["señal_solo_con_minutos"] += 1
                notes[rule].append(f"{d}: señal solo con minutos ({sig_m['side']} {sig_m['entry_ny'][11:16]}); con segundos: {why_s}")
            for acct in accts:
                name = acct["name"]
                x = st[(rule, name)]
                ts = None
                if sig_s is not None:
                    tpl = bt.choose_template(bt.templates_for(acct), sig_s["risk"])
                    if tpl is not None:
                        r, _, net, worst, _, _, _ = cand.template_result(sig_s, tpl, ea.COMMISSION)
                        ts = dict(tpl=tpl, r=r, net=net)
                tm = {sim: (tr_m.get((name, sim)) if sig_m is not None else None) for sim in SIMS}
                if ts is not None and tm["CAMINO"] is None:
                    x["operada_solo_con_segundos"] += 1
                    x["usd_solo_segundos"] += ts["net"]
                if ts is None and tm["CAMINO"] is not None:
                    x["operada_solo_con_minutos"] += 1
                if ts is None or tm["CAMINO"] is None:
                    continue
                x["n"] += 1
                x["usd_seg"] += ts["net"]
                x["ganan_seg"] += ts["net"] > 0
                x["seg " + ts["r"]["reason"]] += 1
                q = per_q[(rule, name)][ea.quarter_of(d)]
                q[0] += 1
                q[1] += ts["net"]
                for sim in SIMS:
                    t = tm[sim]
                    x[sim + "|usd"] += t["net"]
                    x[sim + "|ganan"] += t["net"] > 0
                    x[sim + "|misma_plantilla"] += t["tpl"].name == ts["tpl"].name
                    x[sim + "|mismo_motivo"] += t["r"]["reason"] == ts["r"]["reason"]
                    x[sim + "|mismo_usd"] += abs(t["net"] - ts["net"]) < 0.005
                    x[sim + "|abs_dif"] += abs(t["net"] - ts["net"])
                    if t["r"]["reason"] != ts["r"]["reason"]:
                        x[f"{sim}|motivo {ts['r']['reason']} -> {t['r']['reason']}"] += 1
                rows_csv.append([VERSION, rule, name, d.isoformat(), c, sig_s["side"], sig_s["entry_ny"], f"{sig_s['entry'] * 0.25:.2f}", f"{uu:g}",
                                 ts["tpl"].name, ts["r"]["ny"], ts["r"]["reason"], f"{ts['net']:.2f}", tm["CAMINO"]["r"]["reason"],
                                 f"{tm['CAMINO']['net']:.2f}", tm["PESIMISTA"]["r"]["reason"], f"{tm['PESIMISTA']['net']:.2f}"])

    control = all(hist[k][0] == PUBLISHED[k][0] and abs(hist[k][1] - PUBLISHED[k][1]) < 0.005 for k in PUBLISHED)
    say("Control: los totales de CAMINO en toda la historia son los publicados en E2S-ASIA-v1 "
        + ", ".join(f"{k[0]} {k[1]} {hist[k][0]} oper. {hist[k][1]:+.2f}" for k in PUBLISHED) + " -> " + ("SÍ" if control else "NO: REVISAR"))
    say("Noches y ticks: " + ", ".join(f"{a} {b}" for a, b in sorted(why_t.items()))
        + (f" | noches con ticks: {first_night} a {last_night}" if first_night else ""))
    for e in tick_errors[:10]:
        say("   " + e)
    if min_total:
        say(f"Control de los archivos: minutos de la franja con el mismo máximo y mínimo en los ticks y en las barras de minuto: {min_same:,} de {min_total:,} "
            f"({100 * min_same / min_total:.2f} %) | minutos con ticks que no están en las barras de minuto: {min_missing}")
    verdicts = {}
    for rule in RULES:
        g = sg[rule]
        say("")
        say(f"{'REGLA PRINCIPAL' if rule == 'PRINCIPAL' else 'VARIANTE E2S-ASIA-N (no decide)'} — {g['noches']} noches con ticks | señales: en los dos {g['señal_en_los_dos']} "
            f"(mismo lado y minuto {g['mismo_lado_y_minuto']}) | solo con segundos {g['señal_solo_con_segundos']} | solo con minutos {g['señal_solo_con_minutos']} | "
            f"ninguna en los dos {g['ninguna_señal_en_los_dos']}")
        for x in notes[rule][:12]:
            say("      " + x)
        for acct in accts:
            name = acct["name"]
            x = st[(rule, name)]
            n = x["n"]
            say(f"   Plan {name} {acct['risk']:.0f}/{acct['reward']:.0f}: operadas en los dos {n} | solo con segundos {x['operada_solo_con_segundos']} "
                f"({x['usd_solo_segundos']:+.2f}) | solo con minutos {x['operada_solo_con_minutos']}")
            if not n:
                continue
            say(f"      SEGUNDOS (la referencia): total {x['usd_seg']:+.2f} USD, ganan {x['ganan_seg']} ({x['ganan_seg'] / n:.0%}), {x['usd_seg'] / n:+.2f} por operación | "
                + " · ".join(f"{k[4:]} {v}" for k, v in sorted(x.items()) if k.startswith("seg ")))
            for sim in SIMS:
                uu = x[sim + "|usd"]
                say(f"      {sim:9}: total {uu:+.2f} | misma plantilla {x[sim + '|misma_plantilla']} | mismo motivo de salida {x[sim + '|mismo_motivo']} | mismo USD "
                    f"{x[sim + '|mismo_usd']} | sesgo {uu - x['usd_seg']:+.2f} ({(uu - x['usd_seg']) / n:+.2f} por operación) | error medio por operación "
                    f"{x[sim + '|abs_dif'] / n:.2f}")
                for k in sorted(k for k in x if k.startswith(sim + "|motivo ")):
                    say(f"         {k.split('|')[1]}: {x[k]}")
            say("      Con segundos por trimestre: " + " | ".join(f"{q}: {v[0]} oper. {v[1]:+.2f}" for q, v in sorted(per_q[(rule, name)].items())))
            hn, ht = hist[(rule, name)]
            v, ok = reading(n, x["usd_seg"], x["CAMINO|usd"], hn, ht, "SE MANTIENE" if rule == "PRINCIPAL" else "VALE UNA FICHA NUEVA")
            verdicts[(rule, name)] = v
            if v == "MUESTRA INSUFICIENTE":
                say(f"      LECTURA (ficha): MUESTRA INSUFICIENTE ({n} operaciones comparadas, mínimo {MIN_COMPARED})")
            else:
                say(f"      LECTURA (ficha{'' if name == '25K' else '; este plan solo se informa'}): {v}   [(1) total con segundos {x['usd_seg']:+.2f} > 0: {'sí' if ok['ok1'] else 'no'} | "
                    f"(2) toda la historia con CAMINO {ht:+.2f} − sesgo medido {ok['bias']:+.2f} × {hn} = {ok['adj']:+.2f} > 0: {'sí' if ok['ok2'] else 'no'}]")
    with open(os.path.join(out_dir, "e2s_asia_segundos_operaciones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["version", "regla", "cuenta", "noche", "contrato", "lado", "entrada_hora_ar", "entrada", "u_ticks", "plantilla", "salida_hora_ar_segundos",
                    "motivo_segundos", "usd_segundos", "motivo_camino", "usd_camino", "motivo_pesimista", "usd_pesimista"])
        w.writerows(rows_csv)
    say("")
    say(f"LECTURA DE LA FICHA (decide el plan 25K) — regla principal: {verdicts.get(('PRINCIPAL', '25K'), 'SIN DATOS')} | variante E2S-ASIA-N: "
        f"{verdicts.get(('N', '25K'), 'SIN DATOS')}")
    return dict(control=control, why=why_t, min_total=min_total, min_same=min_same, sg=sg, st=st, verdicts=verdicts)


# ---------------------------------------------------------------- autoprueba (escenarios SINTÉTICOS)
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)
            print("FALLA: " + name)

    check(tick_folder("X", "MNQ_DEC26").endswith(os.path.join("tick", "MNQ 12-26")) and tick_folder("X", "MNQ_MAR26").endswith("MNQ 03-26"),
          "carpeta de ticks desde el nombre del contrato")
    # segundos desde ticks
    t0_dt = datetime(2026, 3, 2, 21, 0)
    t0 = nt.from_dt(t0_dt)
    S = nt.SEC
    ticks = [(t0, 100, 1, 99, 100), (t0 + 5, 103, 2, 102, 103), (t0 + S - 1, 98, 1, 97, 98), (t0 + S, 99, 1, 98, 99), (t0 + S + 1, 0, 0, 0, 0),
             (t0 + 3 * S, 105, 1, 104, 105), (t0 + 2 * S, 90, 1, 89, 90), (t0 + 21599 * S, 91, 1, 90, 91)]
    secs = seconds_from_ticks(ticks, t0, t0_dt)
    check([(b.s, b.o, b.h, b.l, b.c) for b in secs] == [(0, 100, 103, 98, 98), (1, 99, 99, 99, 99), (3, 105, 105, 90, 90), (21599, 91, 91, 91, 91)],
          "segundos: mismo segundo se junta, volumen 0 no cuenta, una hora que retrocede se suma a la barra en curso")
    check(secs[0].ny == "2026-03-02 21:00:00" and secs[-1].ny == "2026-03-03 02:59:59" and secs[-1].m == 359 and secs[-1].end_s == 21600,
          "segundos: hora argentina de cada barra, minuto y fin de barra")
    check(minute_hl(secs) == {0: (105, 90), 359: (91, 91)}, "máximo y mínimo por minuto desde los segundos")
    # lectura
    check(reading(29, 100.0, 100.0, 233, 2131.0)[0] == "MUESTRA INSUFICIENTE", "29 operaciones comparadas: MUESTRA INSUFICIENTE")
    v, ok = reading(60, 500.0, 620.0, 233, 2131.0)
    check(v == "SE MANTIENE" and abs(ok["bias"] - 2.0) < 1e-9 and abs(ok["adj"] - 1665.0) < 1e-9, "segundos +500, CAMINO +620 en 60: sesgo 2 -> 2.131 - 466 = 1.665 > 0 -> SE MANTIENE")
    v, ok = reading(60, 500.0, 1100.0, 233, 2131.0)
    check(v == "SE DESCARTA" and ok["ok1"] and not ok["ok2"], "sesgo 10 por operación: 2.131 - 2.330 < 0 -> SE DESCARTA")
    v, ok = reading(60, -1.0, 30.0, 233, 2131.0)
    check(v == "SE DESCARTA" and not ok["ok1"] and ok["ok2"], "total con segundos negativo -> SE DESCARTA")
    check(reading(60, 500.0, 620.0, 237, 5767.0, "VALE UNA FICHA NUEVA")[0] == "VALE UNA FICHA NUEVA", "variante: VALE UNA FICHA NUEVA")
    check(reading(60, 500.0, 380.0, 233, 2131.0)[1]["adj"] > 2131.0, "CONTROL: si CAMINO se queda corto (sesgo negativo), el ajuste suma")

    # corrida entera sobre una noche SINTÉTICA: los ticks y los minutos cuentan la misma historia (un tick por segundo)
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "db")
        fmin, fday, ftick = os.path.join(db, "minute", "MNQ 03-26"), os.path.join(db, "day", "MNQ 03-26"), os.path.join(db, "tick", "MNQ 03-26")
        for p in (fmin, fday, ftick):
            os.makedirs(p)
        night = date(2026, 3, 2)                                  # lunes; invierno de NY: la RTH es de 11:30 a 17:59 hora argentina
        rth = []
        for i in range(390):
            h, l = (80100, 79998) if i == 0 else ((80002, 79900) if i == 1 else (80002, 79998))
            rth.append((datetime(2026, 3, 2, 11, 30) + timedelta(minutes=i + 1), 80000, h, l, 80000, 10))
        path = []                                                  # precio de cada segundo de la franja
        for s in range(21600):
            path.append(80090 if s < 600 else min(80300, 80090 + (s - 599)))
        mbars = []
        for m in range(360):
            seg = path[m * 60:(m + 1) * 60]
            mbars.append((t0_dt + timedelta(minutes=m + 1), seg[0], max(seg), min(seg), seg[-1], 60))
        with open(os.path.join(fmin, "20260302.Last.ncd"), "wb") as f:
            f.write(ea.enc_minutes(0.25, rth + mbars[:180]))
        with open(os.path.join(fmin, "20260303.Last.ncd"), "wb") as f:
            f.write(ea.enc_minutes(0.25, mbars[180:]))
        t_day = int((datetime(2026, 3, 2) - nm.EPOCH).total_seconds()) * 10_000_000
        with open(os.path.join(fday, "2026.Last.ncd"), "wb") as f:
            f.write(struct.pack("<iddq", 1, 0.25, 20000.0, t_day) + struct.pack("<qddddq", t_day, 20000.0, 80100 * 0.25, 79900 * 0.25, 20000.0, 3900))
        for hname, k in (("202603022200", 0), ("202603022300", 1), ("202603030000", 2), ("202603030100", 3), ("202603030200", 4), ("202603030300", 5)):
            rows = [(t0 + s * S, path[s], 1, path[s] - 1, path[s]) for s in range(k * 3600, (k + 1) * 3600)]
            nt.build_file(os.path.join(ftick, hname + ".Last.ncd"), 0.25, rows)
        saved = dict(PUBLISHED)
        PUBLISHED.clear()
        PUBLISHED.update({("PRINCIPAL", "25K"): (1, 170.0), ("PRINCIPAL", "50K"): (1, 340.0), ("N", "25K"): (0, 0.0), ("N", "50K"): (0, 0.0)})
        lines = []
        try:
            res = run(["--db", db], lines.append, tmp)
        finally:
            PUBLISHED.clear()
            PUBLISHED.update(saved)
            ea.use_ny_constants()
        x = res["st"][("PRINCIPAL", "25K")]
        g = res["sg"]["PRINCIPAL"]
        check(res["why"]["con_ticks"] == 1 and res["min_total"] == 360 and res["min_same"] == 360,
              f"noche SINTÉTICA: los seis archivos de ticks se leen y los 360 minutos tienen el mismo máximo y mínimo que las barras de minuto [{dict(res['why'])} {res['min_same']}/{res['min_total']}]")
        check(g["señal_en_los_dos"] == 1 and g["mismo_lado_y_minuto"] == 1, "noche SINTÉTICA: la misma señal (lado y minuto) con segundos y con minutos")
        check(x["n"] == 1 and abs(x["usd_seg"] - 170.0) < 1e-9 and x["seg OBJETIVO"] == 1 and x["CAMINO|mismo_usd"] == 1 and x["PESIMISTA|mismo_usd"] == 1,
              f"noche SINTÉTICA: con segundos sale en el objetivo (70 ticks x 5 x 0,50 - 5 = 170), igual que CAMINO y PESIMISTA [{dict(x)}]")
        check(res["control"] and res["verdicts"].get(("PRINCIPAL", "25K")) == "MUESTRA INSUFICIENTE", "noche SINTÉTICA: control de totales y lectura con una sola operación")
        with open(os.path.join(tmp, "e2s_asia_segundos_operaciones.csv"), newline="", encoding="utf-8") as f:
            rr = list(csv.DictReader(f))
        check(len(rr) == 2 and rr[0]["entrada_hora_ar"] == "2026-03-02 21:10:10" and rr[0]["entrada"] == "20025.50" and rr[0]["salida_hora_ar_segundos"] == "2026-03-02 21:11:22",
              f"noche SINTÉTICA: entrada en el segundo 21:10:10 a 20.025,50 y objetivo a las 21:11:22 [{rr[0] if rr else None}]")

    print(f"Autoprueba {VERSION} (escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas" + (": " + " | ".join(fails) if fails else ""))
    return 0 if not fails else 1


def main(argv):
    if "--autoprueba" in argv:
        return self_test()
    out_dir = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidencia")
    lines = []

    def say(x):
        print(x, flush=True)
        lines.append(x)
    say(f"{VERSION} — corrida {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (hora local)")
    res = run(argv, say, out_dir)
    with open(os.path.join(out_dir, "e2s_asia_segundos_resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if res["control"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
