"""BOT H2 — contrastes del bot MNQBotH2 (estrategia de NinjaTrader: de fábrica OBSERVA sin órdenes; con órdenes, solo Sim101 /
Playback101) con el backtest BT-v1.

1) Seguimiento del stop (lo usa 'mnq.ps1 probar', caminos de precio SINTÉTICOS):
     --generar-trail <carpeta> [--caminos 1500] [--semilla 4242]
         escribe caminos.csv (lo lee tools/BotCheck.cs) y esperado.csv con backtest_lucid.simulate_atm (barras de un precio)
     --comparar-trail <carpeta>     compara esperado.csv con obtenido.csv (lo escribe BotCheck.exe trail)
1b) 50K simulada del modo Observar (lo usa 'mnq.ps1 probar', secuencias de días SINTÉTICAS):
     --generar-cuenta <carpeta> [--caminos 2000] [--semilla 777]
         escribe cuenta.csv (lo lee BotCheck.exe cuenta) y esperado_cuenta.csv con backtest_lucid.run_account
     --comparar-cuenta <carpeta>    compara esperado_cuenta.csv con obtenido_cuenta.csv
1c) E2S del bot (lo usa 'mnq.ps1 probar', días SINTÉTICOS precio a precio):
     --generar-e2 <carpeta> [--caminos 400] [--semilla 2026] [--noche]
         escribe e2_casos.csv (lo lee BotCheck.exe e2) y e2_esperado.csv con tools/candidatos.py (e2s_signal + plantilla)
     --comparar-e2 <carpeta>        compara e2_esperado.csv con e2_obtenido.csv
2) Registro del bot contra el backtest (en modo Observar las operaciones son simuladas: bot_h2_operaciones_OBSERVAR_*.csv).
   Cada setup del registro (columna setup) se compara con lo suyo: H2-v1 con backtest_operaciones.csv y E2S-v1 con
   candidatos_operaciones.csv (--candidatos):
     --bot evidencia/bot_h2_operaciones_<cuenta>_<instrumento>.csv [--operaciones evidencia/backtest_operaciones.csv]
           [--senales evidencia/bot_h2_senales_<instrumento>.csv] [--salida evidencia/bot_contraste.txt]
   Por fecha: lado, límite, plantilla, motivo, salida y USD neto. Diferencias esperadas y explicadas en el informe:
   - Sim101 / Playback ejecutan un límite con solo TOCARLO; el backtest exige atravesarlo por 1 tick;
   - salida por tiempo: el backtest sale al cierre del minuto 15:54 con 1 tick de deslizamiento; el bot, a mercado a las 15:55;
   - el simulador ejecuta los stops sin el tick de deslizamiento del backtest (en tiempo real).
3) --autoprueba: clasificación del contraste con archivos SINTÉTICOS.
"""
import csv
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I no agrega la carpeta del script
import backtest_lucid as bt  # noqa: E402
import fase_b  # noqa: E402
import segundos  # noqa: E402

# Bot 0.10.0: la LucidPro 25K con el plan 125/1000 (los mismos números que tools/pro25k.py y BotLucidSim.EvalPro25K): la 25K sin
# DLL y sin consistencia, objetivo por operación 1.000, plantillas "Pro25K xN".
PRO25 = dict(bt.ACCOUNTS[1], name="PRO-125/1000", dll=0.0, consistency=float("inf"), reward=1000.0, prefix="Pro25K")
# Bot 0.11.0: la 50K con el plan 200/450 (los mismos números que tools/p200.py y BotPlans.P200_450): plantillas "P200 x1/x2/x4/x8";
# la cuenta es la 50K de siempre (el contraste de la cuenta ya la cubre).
P200 = dict(bt.ACCOUNTS[0], name="50K-200/450", risk=200.0, reward=450.0, qtys=(1, 2, 4, 8), prefix="P200")
PLANS = {"P250_350": bt.ACCOUNTS[0], "P150_250": bt.ANALYSIS_ACCOUNTS[0], "P125_175": bt.ACCOUNTS[1], "P125_1000": PRO25, "P200_450": P200}
PLAN_BY_LABEL = {"250/350": "50K", "150/250": "50K-150", "125/175": "25K", "125/1000": "PRO-125/1000", "200/450": "50K-200/450"}
EXECUTED = ("STOP", "STOP_MOVIDO", "STOP_MANUAL", "OBJETIVO", "OBJETIVO_MANUAL", "TIEMPO", "FLAT_1640", "CIERRE_SESION", "OTRA")   # _MANUAL: bot 0.7.0
OPS_COLS = ["version", "bot", "cuenta", "modo", "plan", "fecha", "lado", "aceptacion_ny", "limite", "estructura_ticks", "plantilla",
            "cantidad", "stop_inicial", "objetivo", "orden_ny", "ejecucion_ny", "entrada", "cantidad_ejecutada", "movimientos_stop",
            "ultimo_stop", "salida_ny", "salida", "orden_salida", "motivo", "ticks_por_contrato", "usd_bruto", "comision", "usd_neto", "nota"]


# ---------------------------------------------------------------- 1) seguimiento del stop
def _bars(prices):
    out = []
    for i, p in enumerate(prices):
        b = fase_b.Bar()
        b.m, b.ny = i, f"2026-11-24 {9 + (30 + i) // 60:02d}:{(30 + i) % 60:02d}"
        b.o = b.h = b.l = b.c = p
        b.vol, b.buy, b.sell, b.bs, b.ss, b.src = 1, 0, 0, 0, 0, {"SINTETICO"}
        out.append(b)
    return out


def generate_trail(out_dir, n=1500, seed=4242, length=300):
    rng = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "caminos.csv"), "w", newline="", encoding="utf-8") as fc, \
            open(os.path.join(out_dir, "esperado.csv"), "w", newline="", encoding="utf-8") as fe:
        wc, we = csv.writer(fc), csv.writer(fe)
        wc.writerow(["id", "plan", "cantidad", "direccion", "entrada", "precios"])
        we.writerow(["id", "salida", "motivo", "ticks", "movido"])
        for i in range(n):
            plan = rng.choice(sorted(PLANS))
            acct = PLANS[plan]
            q = rng.choice(acct["qtys"])
            tpl = bt.Template(acct["prefix"], acct["risk"], acct["reward"], q)
            d = rng.choice((1, -1))
            entry = 100000 + rng.randint(-500, 500)
            k = max(2, tpl.target // 5)     # pasos grandes: que la mayoría de los caminos salga por stop, stop movido u objetivo
            px, prices = entry, []
            for _ in range(rng.randint(5, length)):
                px += rng.randint(-k, k)
                prices.append(px)
            r = bt.simulate_atm(_bars(prices), d, None, tpl, entry_tk=entry, fill_bar=None)
            wc.writerow([i, plan, q, d, entry, ";".join(str(p) for p in prices)])
            we.writerow([i, r["exit"], r["reason"], r["ticks"], int(r["trailed"])])
    print(f"bot_contraste: {n} caminos SINTÉTICOS (semilla {seed}) -> {out_dir}")
    return 0


def compare_trail(out_dir):
    def load(name):
        with open(os.path.join(out_dir, name), newline="", encoding="utf-8") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("esperado.csv"), load("obtenido.csv")
    diffs = [i for i in exp if i not in got or any(exp[i][k] != got[i][k] for k in ("salida", "motivo", "ticks", "movido"))]
    diffs += [i for i in got if i not in exp]
    reasons = {}
    for r in exp.values():
        reasons[r["motivo"]] = reasons.get(r["motivo"], 0) + 1
    moved = sum(1 for r in exp.values() if r["movido"] == "1")
    print(f"Seguimiento del stop: C# (BotCore) vs Python (simulate_atm): {len(exp)} caminos | "
          + " · ".join(f"{k} {v}" for k, v in sorted(reasons.items())) + f" | con stop movido {moved}")
    if diffs:
        print(f"Resultado: {len(diffs)} caminos con DIFERENCIAS (primeros: {', '.join(diffs[:10])})")
        for i in diffs[:5]:
            print(f"  {i}: esperado {exp.get(i)} | obtenido {got.get(i)}")
        return 1
    print("Resultado: COINCIDE (salida, motivo, ticks y stop movido en todos los caminos)")
    return 0


# ---------------------------------------------------------------- 1b) cuenta 50K simulada (modo Observar) contra run_account
def generate_account(out_dir, n=2000, seed=777):
    """Secuencias de días SINTÉTICAS: sin operación, operaciones chicas, medianas y días con lo peor grande (DLL y MLL)."""
    rng = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "cuenta.csv"), "w", newline="", encoding="utf-8") as fc, \
            open(os.path.join(out_dir, "esperado_cuenta.csv"), "w", newline="", encoding="utf-8") as fe:
        wc, we = csv.writer(fc), csv.writer(fe)
        wc.writerow(["id", "dias", "cuenta"])
        we.writerow(["id", "resultado", "dia", "operaciones", "saldo", "dll"])
        for i in range(n):
            # de a tres: la 50K; la 25K (bot 0.6.0, plan 125/175) y la LucidPro 25K (bot 0.10.0, sin DLL ni consistencia), las dos
            # 25K con días a la mitad de los montos
            acct = (bt.ACCOUNTS[0], bt.ACCOUNTS[1], PRO25)[i % 3]
            scale = 1.0 if i % 3 == 0 else 0.5
            days, toks = [], []
            for _ in range(rng.randint(5, 300)):
                u = rng.random()
                if u < 0.6:
                    days.append(None)
                    toks.append("-")
                    continue
                if u < 0.9:
                    net = rng.randint(-600, 800) / 2.0
                elif u < 0.97:
                    net = rng.randint(-1600, 2400) / 2.0
                else:
                    net = rng.randint(-400, 400) / 2.0
                worst = min(net, -rng.randint(0, 600) / 2.0 if u < 0.97 else -rng.randint(1000, 4400) / 2.0)
                net, worst = net * scale, worst * scale
                days.append((net, worst))
                toks.append(f"{net!r}:{worst!r}")
            r = bt.run_account(acct, days)
            wc.writerow([i, ";".join(toks), acct["name"]])
            we.writerow([i, r["result"], r["day"], r["trades"], repr(r["balance"]), r["dll_hits"]])
    print(f"bot_contraste: {n} cuentas SINTÉTICAS (semilla {seed}) -> {out_dir}")
    return 0


def compare_account(out_dir):
    def load(name):
        with open(os.path.join(out_dir, name), newline="", encoding="utf-8") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("esperado_cuenta.csv"), load("obtenido_cuenta.csv")

    def same(a, b):
        return (a["resultado"] == b["resultado"] and a["dia"] == b["dia"] and a["operaciones"] == b["operaciones"]
                and a["dll"] == b["dll"] and abs(float(a["saldo"]) - float(b["saldo"])) < 1e-6)
    diffs = [i for i in exp if i not in got or not same(exp[i], got[i])] + [i for i in got if i not in exp]
    res = {}
    for r in exp.values():
        res[r["resultado"]] = res.get(r["resultado"], 0) + 1
    dll = sum(1 for r in exp.values() if r["dll"] != "0")
    print(f"Cuenta simulada (50K, 25K y PRO 25K): C# (BotLucidSim) vs Python (run_account): {len(exp)} cuentas | "
          + " · ".join(f"{k} {v}" for k, v in sorted(res.items())) + f" | con DLL tocada {dll}")
    if diffs:
        print(f"Resultado: {len(diffs)} cuentas con DIFERENCIAS (primeras: {', '.join(diffs[:10])})")
        for i in diffs[:5]:
            print(f"  {i}: esperado {exp.get(i)} | obtenido {got.get(i)}")
        return 1
    print("Resultado: COINCIDE (resultado, día, operaciones, saldo y DLL en todas las cuentas)")
    return 0


# ---------------------------------------------------------------- 1c) E2S en el bot (BotE2Day + posición a mercado) contra candidatos.py
E2_COLS = ["id", "motivo", "direccion", "segundo", "entrada", "riesgo", "plantilla", "motivo_salida", "salida", "ticks", "neto", "peor"]


def _secs_from_ticks(ticks):
    """Barras de 1 segundo (segundos.SBar) desde [(segundo desde las 09:30, precio en ticks)] en orden."""
    out = []
    for s, px in ticks:
        if out and out[-1].s == s:
            b = out[-1]
            b.h, b.l, b.c = max(b.h, px), min(b.l, px), px
        else:
            b = segundos.SBar()
            hh, rem = divmod(segundos.RTH0 + s, 3600)
            b.s, b.m, b.end_s, b.ny = s, s // 60, s + 1, f"2026-11-24 {hh:02d}:{rem // 60:02d}:{rem % 60:02d}"
            b.o = b.h = b.l = b.c = px
            out.append(b)
    return out


def generate_e2(out_dir, n=400, seed=2026, night=False):
    """Días SINTÉTICOS precio a precio para E2S. Hasta el segundo del evento puede haber varios precios por segundo (lo que mira el
    detector); después, uno por segundo: así la barra de 1 segundo del backtest y el precio del bot son lo mismo y la cadena
    completa (evento, plantilla, salida, USD y lo peor) tiene que coincidir. Saltos de hasta 20 ticks entre segundos.
    night (bot 0.9.0): noches SINTÉTICAS con los horarios de E2S-ASIA-v1 (e2s_asia.use_asia_constants: el segundo se cuenta desde
    las 21:00, entradas hasta las 02:30, salida 02:55, la franja dura 21.600 segundos); lo esperado es el mismo código de E2S."""
    import candidatos
    session_end, last_s, exit_s = (21600, 19800, 21299) if night else (23400, 21600, 23099)
    if night:
        import e2s_asia
        e2s_asia.use_asia_constants()
    try:
        return _generate_e2(out_dir, n, seed, candidatos, session_end, last_s, exit_s, "noches SINTÉTICAS de E2S de noche" if night else "días SINTÉTICOS de E2S")
    finally:
        if night:
            e2s_asia.use_ny_constants()


def _generate_e2(out_dir, n, seed, candidatos, session_end, last_s, exit_s, what):
    rng = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "e2_casos.csv"), "w", newline="", encoding="utf-8") as fc, \
            open(os.path.join(out_dir, "e2_esperado.csv"), "w", newline="", encoding="utf-8") as fe:
        wc, we = csv.writer(fc), csv.writer(fe)
        wc.writerow(["id", "plan", "max_ayer", "min_ayer", "dos_u", "precios"])
        we.writerow(E2_COLS)
        for i in range(n):
            plan = rng.choice(sorted(PLANS))
            acct = PLANS[plan]
            lo = 100000 + rng.randint(-400, 400)
            hi = lo + (rng.randint(1, 6) if rng.random() < 0.08 else rng.randint(40, 400))
            r = rng.random()
            dos_u = rng.randint(8, 60) if r < 0.6 else (rng.randint(61, 240) if r < 0.9 else rng.randint(241, 320))
            r = rng.random()
            px = rng.randint(lo, hi) if r < 0.8 else (hi + rng.randint(1, 30) if r < 0.9 else lo - rng.randint(1, 30))
            up_out, dn_out = px >= hi + 1, px <= lo - 1
            drift = rng.choice((-1, 0, 0, 1))
            end = rng.choice((session_end, session_end, session_end, rng.randint(3000, session_end - 1400)))
            ticks, s, event_s = [(0, px)], 0, None
            first = True
            while s < end:
                k = 1 if (event_s is not None and s > event_s) else rng.choice((1, 1, 2, 3))
                for j in range(k):
                    if first:
                        first = False
                        continue                    # el primer precio del día ya está puesto
                    if j == 0 and rng.random() < 0.03:
                        px += rng.choice((-1, 1)) * rng.randint(10, 20)
                    else:
                        px += rng.randint(-3, 3) + (drift if rng.random() < 0.3 else 0)
                    ticks.append((s, px))
                    if event_s is None and s < last_s and ((not up_out and px >= hi + 1) or (not dn_out and px <= lo - 1)):
                        event_s = s
                nxt = s + rng.randint(1, 40)
                s = exit_s if s < exit_s < nxt else nxt
            sig, why = candidatos.e2s_signal(_secs_from_ticks(ticks), hi, lo, dos_u / 2.0)
            if sig is None:
                row = [i, why] + [""] * 10
            else:
                base = [i, "evento", sig["direction"], sig["entry_s"], sig["entry"], sig["risk"]]
                tpl = bt.choose_template(bt.templates_for(acct), sig["risk"])
                if tpl is None:
                    row = base + ["-", "NO_OPERA_ESTRUCTURA", "", "", "", ""]
                else:
                    res, _, net, worst, _, _, _ = candidatos.template_result(sig, tpl, 1.0)
                    row = base + [tpl.name, "TIEMPO" if res["reason"] == "FIN_DATOS" else res["reason"], res["exit"], res["ticks"],
                                  f"{net:.2f}", f"{worst:.2f}"]
            wc.writerow([i, plan, hi, lo, dos_u, ";".join(f"{a}:{b}" for a, b in ticks)])
            we.writerow(row)
    print(f"bot_contraste: {n} {what} (semilla {seed}) -> {out_dir}")
    return 0


def compare_e2(out_dir):
    def load(name):
        with open(os.path.join(out_dir, name), newline="", encoding="utf-8") as f:
            return {r["id"]: r for r in csv.DictReader(f)}
    exp, got = load("e2_esperado.csv"), load("e2_obtenido.csv")

    def same(a, b):
        for k in E2_COLS[1:]:
            if k in ("neto", "peor") and a[k] != "" and b[k] != "":
                if abs(float(a[k]) - float(b[k])) > 0.005:
                    return False
            elif a[k] != b[k]:
                return False
        return True
    diffs = [i for i in exp if i not in got or not same(exp[i], got[i])] + [i for i in got if i not in exp]
    cnt = {}
    for r in exp.values():
        k = r["motivo"] if r["motivo"] != "evento" else r["motivo_salida"]
        cnt[k] = cnt.get(k, 0) + 1
    print(f"E2S en el bot: C# (BotE2Day + posición a mercado) vs Python (candidatos.py): {len(exp)} días | "
          + " · ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
    if diffs:
        print(f"Resultado: {len(diffs)} días con DIFERENCIAS (primeros: {', '.join(diffs[:10])})")
        for i in diffs[:5]:
            print(f"  {i}: esperado {exp.get(i)} | obtenido {got.get(i)}")
        return 1
    print("Resultado: COINCIDE (evento, lado, segundo, entrada, estructura, plantilla, salida, ticks, USD y lo peor en todos los días)")
    return 0


# ---------------------------------------------------------------- 2) registro del bot contra el backtest
def _f(x):
    return None if x in (None, "") else float(x)


CAND_VERSION = "CAND-v1"
SETUP_SOURCES = {"H2-v1": "backtest", "E2S-v1": "candidatos"}       # contra qué archivo se compara cada setup del registro


def load_backtest(path, account, setup="H2-v1", version=None):
    """Operaciones de un setup y una cuenta: backtest_operaciones.csv (BT-v1) o candidatos_operaciones.csv (CAND-v1). Las dos tienen
    las columnas que usa contrast(): fecha, lado, entrada, plantilla, motivo, salida y usd_neto."""
    version = version or bt.VERSION
    with open(path, newline="", encoding="utf-8") as f:
        return {r["fecha"]: r for r in csv.DictReader(f)
                if r["version"] == version and r["setup"] == setup and r["cuenta"] == account}


def contrast(bot_rows, bt_rows, processed_dates=None, observe=False, known_dates=None):
    """Devuelve (líneas del informe, conteos). bot_rows: filas del registro del bot (una por día con orden o motivo).
    observe: registro del modo Observar (mismas reglas de ejecución que el backtest, sin órdenes).
    known_dates: días evaluables de la historia del backtest; una fecha del bot que no está ahí (otro contrato, días nuevos) no
    se compara: no es una diferencia."""
    lines, counts = [], {"iguales": 0, "difieren": 0, "solo_bot": 0, "solo_backtest": 0, "sin_ejecucion_bot": 0, "no_opera_ambos": 0,
                         "fuera_de_historia": 0}
    by_date = {}
    for r in bot_rows:
        by_date.setdefault(r["fecha"], []).append(r)
    dates = sorted(by_date)
    if processed_dates is None:
        processed_dates = set(dates)
    lo, hi = (min(processed_dates), max(processed_dates)) if processed_dates else (None, None)
    for fd in dates:
        rows = by_date[fd]
        ex = [r for r in rows if r["motivo"] in EXECUTED or r["motivo"].startswith("OTRA")]
        if known_dates is not None and fd not in known_dates:
            counts["fuera_de_historia"] += 1
            what = f"{ex[0]['lado']} {ex[0]['plantilla']} {ex[0]['motivo']} USD {ex[0]['usd_neto']}" if ex else ", ".join(sorted({r["motivo"] for r in rows}))
            lines.append(f"{fd}: fuera de la historia del backtest (no se compara) — bot: {what}")
            continue
        b = bt_rows.get(fd)
        b_traded = b is not None and b["usd_neto"] != ""
        if not ex:
            motivos = ", ".join(sorted({r["motivo"] for r in rows}))
            if b_traded:
                counts["solo_backtest"] += 1
                lines.append(f"{fd}: SOLO BACKTEST — el bot no operó ({motivos}); backtest {b['lado']} {b['motivo']} USD {b['usd_neto']}")
            elif b is not None and b["motivo"] == "NO_OPERA_ESTRUCTURA" and "NO_OPERA_ESTRUCTURA" in motivos:
                counts["no_opera_ambos"] += 1
                lines.append(f"{fd}: igual — ninguno opera (la estructura supera el stop más amplio)")
            else:
                counts["sin_ejecucion_bot"] += 1
                lines.append(f"{fd}: sin ejecución en el bot ({motivos}); el backtest tampoco operó")
            continue
        r = ex[0]
        if not b_traded:
            counts["solo_bot"] += 1
            why = ("(mismas reglas: revisar los datos de ese día, la serie de la gráfica contra la historia)" if observe else
                   "(probable ejecución por toque del límite: la regla exige atravesarlo por 1 tick)")
            lines.append(f"{fd}: SOLO BOT — {r['lado']} {r['motivo']} USD {r['usd_neto']}: el backtest no cuenta la entrada {why}")
            continue
        diffs = []
        if r["lado"] != b["lado"]:
            diffs.append(f"lado {r['lado']} vs {b['lado']}")
        if abs(_f(r["limite"]) - _f(b["entrada"])) > 1e-9:
            diffs.append(f"límite {r['limite']} vs entrada {b['entrada']}")
        if r["plantilla"] != b["plantilla"]:
            diffs.append(f"plantilla {r['plantilla']} vs {b['plantilla']}")
        if r["motivo"] != b["motivo"]:
            diffs.append(f"motivo {r['motivo']} vs {b['motivo']}")
        if abs(_f(r["salida"]) - _f(b["salida"])) > 1e-9:
            diffs.append(f"salida {r['salida']} vs {b['salida']}")
        du = _f(r["usd_neto"]) - _f(b["usd_neto"])
        if abs(du) > 0.005:
            diffs.append(f"USD {r['usd_neto']} vs {b['usd_neto']} ({du:+.2f})")
        if diffs:
            counts["difieren"] += 1
            lines.append(f"{fd}: DIFIERE — " + "; ".join(diffs))
        else:
            counts["iguales"] += 1
            lines.append(f"{fd}: igual — {r['lado']} {r['plantilla']} {r['motivo']} salida {r['salida']} USD {r['usd_neto']}")
    for fd, b in sorted(bt_rows.items()):
        if fd in by_date or b["usd_neto"] == "" or lo is None or not (lo <= fd <= hi) or fd not in processed_dates:
            continue
        counts["solo_backtest"] += 1
        lines.append(f"{fd}: SOLO BACKTEST — el bot no tiene registro ese día; backtest {b['lado']} {b['motivo']} USD {b['usd_neto']}")
    lines.sort()
    return lines, counts


def run_bot(argv):
    bot_path = argv[argv.index("--bot") + 1]
    ev = os.path.dirname(os.path.abspath(bot_path))
    ops = argv[argv.index("--operaciones") + 1] if "--operaciones" in argv else os.path.join(ev, "backtest_operaciones.csv")
    out = argv[argv.index("--salida") + 1] if "--salida" in argv else os.path.join(ev, "bot_contraste.txt")
    sen = argv[argv.index("--senales") + 1] if "--senales" in argv else None
    cand = argv[argv.index("--candidatos") + 1] if "--candidatos" in argv else os.path.join(ev, "candidatos_operaciones.csv")
    with open(bot_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("El registro del bot no tiene filas todavía.")
        return 0
    processed = None
    if sen and os.path.exists(sen):
        with open(sen, newline="", encoding="utf-8-sig") as f:
            processed = {r["fecha"] for r in csv.DictReader(f) if r["resultado"] not in ("sin_referencia", "en_curso")}
    report = []
    rc = 0
    totals = {}
    # Días evaluables de la historia del backtest (backtest_dias.csv, junto a las operaciones): lo que el bot recorra fuera de
    # esos días (otro contrato, fechas nuevas) no se compara.
    known = None
    dias = os.path.join(os.path.dirname(os.path.abspath(ops)), "backtest_dias.csv")
    if os.path.exists(dias):
        with open(dias, newline="", encoding="utf-8") as f:
            known = {r["fecha"] for r in csv.DictReader(f)}
    for (modo, plan, setup), grp in sorted(_group(rows).items()):
        account = PLAN_BY_LABEL.get(plan)
        if account is None:
            report.append(f"Plan desconocido en el registro: {plan}")
            rc = 1
            continue
        src = SETUP_SOURCES.get(setup)
        if src is None:
            report.append(f"Setup desconocido en el registro: {setup}")
            rc = 1
            continue
        path = ops if src == "backtest" else cand
        if not os.path.exists(path):
            report.append(f"=== {setup}: falta {os.path.basename(path)} (ejecutar mnq.ps1 {'pase' if src == 'backtest' else 'candidatos'}); no se compara")
            continue
        bt_rows = load_backtest(path, account, setup, bt.VERSION if src == "backtest" else CAND_VERSION)
        if not bt_rows:
            # Bot 0.6.0: una 25K (plan 125/175) opera E2S, y candidatos.py solo publica E2S para la 50K (lectura CUENTAS-v1 en el README).
            report.append(f"=== {setup} · plan {plan}: {os.path.basename(path)} no tiene operaciones de {setup} para la cuenta {account}; no se compara")
            continue
        who = grp[0].get("cuenta", "")
        lines, c = contrast(grp, bt_rows, processed, observe=(who == "OBSERVAR"), known_dates=known)
        label = "OBSERVAR (simulado, sin órdenes)" if who == "OBSERVAR" else who
        report.append(f"=== Bot {label} · {modo} · {setup} · plan {plan} (contra {os.path.basename(path)}, cuenta {account}) · "
                      f"{len({r['fecha'] for r in grp})} días con registro")
        report.append(f"iguales {c['iguales']} · difieren {c['difieren']} · solo bot {c['solo_bot']} · solo backtest {c['solo_backtest']} · "
                      f"sin ejecución en ninguno {c['sin_ejecucion_bot'] + c['no_opera_ambos']}"
                      + (f" · fuera de la historia del backtest {c['fuera_de_historia']} (no se comparan)" if c["fuera_de_historia"] else ""))
        report.append(result_line(grp, bt_rows, processed))
        report += ["  " + x for x in lines]
        ex =[r for r in grp if (r["motivo"] in EXECUTED or r["motivo"].startswith("OTRA")) and r["usd_neto"] != ""]
        # El total suma solo operaciones de la misma clase: las simuladas (OBSERVAR) no se mezclan con las de una cuenta
        # (desde el bot 0.5.0 un registro de cuenta puede traer filas de H2 solo observado).
        t = totals.setdefault((modo, plan, who == "OBSERVAR"), [0, 0.0, 0])
        t[0] += len(ex)
        t[1] += sum(float(r["usd_neto"]) for r in ex)
        t[2] += 1
    for (modo, plan, sim), (k, net, n_setups) in sorted(totals.items()):
        if n_setups > 1:
            report.append(f"=== TOTAL del bot{' (simulado)' if sim else ''} · {modo} · plan {plan}: {k} operaciones entre los {n_setups} setups, neto {net:+.2f} USD"
                          + (f" en {len(processed)} días evaluables" if processed else ""))
    report.append("Diferencias esperadas. Modo Observar: las reglas son las del backtest (límite atravesado por 1 tick, 1 tick de "
                  "deslizamiento, salida 15:55 en el último precio anterior); solo cambia que el bot ve el orden de cada tick, y el "
                  "backtest, en el minuto (H2) o en el segundo (E2S) de la entrada, solo mira el stop. Con órdenes en Sim101 / Playback: ejecución por toque del "
                  "límite, salida por tiempo a mercado a las 15:55 y stops sin el tick de deslizamiento en tiempo real. "
                  "Las demás se miran una por una.")
    text = "\n".join(report)
    print(text)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"Informe: {out}")
    return rc


def result_line(grp, bt_rows, processed):
    """Cuánto ganó el bot (o habría ganado, en modo Observar) y en cuántos días, junto al backtest en esos mismos días."""
    ex = [r for r in grp if (r["motivo"] in EXECUTED or r["motivo"].startswith("OTRA")) and r["usd_neto"] != ""]
    net = sum(float(r["usd_neto"]) for r in ex)
    wins = sum(1 for r in ex if float(r["usd_neto"]) > 0)
    days = set(processed) if processed else {r["fecha"] for r in grp}
    span = f" ({min(days)} a {max(days)})" if days else ""
    bt_ex = [b for fd, b in bt_rows.items() if fd in days and b["usd_neto"] != ""]
    bt_net = sum(float(b["usd_neto"]) for b in bt_ex)
    kind = "días evaluables" if processed else "días con registro"
    return (f"Resultado del bot: {len(ex)} operaciones ({wins} ganadoras), neto {net:+.2f} USD en {len(days)} {kind}{span} | "
            f"backtest en esos días: {len(bt_ex)} operaciones, neto {bt_net:+.2f} USD")


def _group(rows):
    """Por modo, plan y setup (los registros anteriores a la 0.3.0 no tienen la columna setup: son de H2)."""
    g = {}
    for r in rows:
        g.setdefault((r["modo"], r["plan"], r.get("setup") or "H2-v1"), []).append(r)
    return g


# ---------------------------------------------------------------- 3) autoprueba
def self_test():
    fails, checks = [], [0]

    def check(cond, name):
        checks[0] += 1
        if not cond:
            fails.append(name)

    def bot(fd, lado, limite, plantilla, motivo, salida, usd):
        r = {k: "" for k in OPS_COLS}
        r.update(fecha=fd, lado=lado, limite=limite, plantilla=plantilla, motivo=motivo, salida=salida, usd_neto=usd, modo="HISTORICO", plan="250/350")
        return r

    def btr(fd, lado, entrada, plantilla, motivo, salida, usd):
        return dict(version=bt.VERSION, setup="H2-v1", cuenta="50K", fecha=fd, lado=lado, entrada=entrada, plantilla=plantilla, motivo=motivo,
                    salida=salida, usd_neto=usd)

    bot_rows = [bot("2026-11-03", "VENTA", "25100.25", "Only50K x5", "OBJETIVO", "25065.25", "345.00"),
                bot("2026-11-10", "VENTA", "25000", "Only50K x10", "STOP", "25012.75", "-265.00"),
                bot("2026-11-12", "COMPRA", "25500", "Only50K x5", "STOP", "25474.75", "-257.50"),
                bot("2026-11-13", "COMPRA", "", "-", "NO_OPERA_ESTRUCTURA", "", ""),
                bot("2026-11-17", "COMPRA", "25600", "Only50K x5", "CANCELADA_1530", "", "")]
    bt_rows = {"2026-11-03": btr("2026-11-03", "VENTA", "25100.25", "Only50K x5", "OBJETIVO", "25065.25", "345.00"),
               "2026-11-10": btr("2026-11-10", "VENTA", "25000", "Only50K x10", "OBJETIVO", "24982.50", "340.00"),
               "2026-11-13": dict(btr("2026-11-13", "COMPRA", "", "-", "NO_OPERA_ESTRUCTURA", "", ""), usd_neto=""),
               "2026-11-18": btr("2026-11-18", "COMPRA", "25700", "Only50K x5", "STOP_MOVIDO", "25705", "15.00")}
    lines, c = contrast(bot_rows, bt_rows, {"2026-11-03", "2026-11-10", "2026-11-12", "2026-11-13", "2026-11-17", "2026-11-18"})
    check(c == {"iguales": 1, "difieren": 1, "solo_bot": 1, "solo_backtest": 1, "sin_ejecucion_bot": 1, "no_opera_ambos": 1, "fuera_de_historia": 0},
          f"conteos del contraste {c}")
    lines3, c3 = contrast(bot_rows, bt_rows, None, known_dates={"2026-11-03", "2026-11-10", "2026-11-13", "2026-11-17"})
    check(c3["fuera_de_historia"] == 1 and c3["solo_bot"] == 0 and any(x.startswith("2026-11-12: fuera de la historia") for x in lines3),
          "un día del bot que no está en la historia del backtest no es 'solo bot': no se compara")
    check(any(x.startswith("2026-11-10: DIFIERE") and "motivo STOP vs OBJETIVO" in x and "(-605.00)" in x for x in lines),
          "diferencia de motivo y USD")
    check(any(x.startswith("2026-11-12: SOLO BOT") and "toque" in x for x in lines), "solo bot = probable ejecución por toque")
    check(any(x.startswith("2026-11-18: SOLO BACKTEST") for x in lines), "solo backtest dentro de los días procesados")
    _, c2 = contrast(bot_rows, bt_rows, {"2026-11-03", "2026-11-10", "2026-11-12", "2026-11-13", "2026-11-17"})
    check(c2["solo_backtest"] == 0, "un día que el bot no procesó no cuenta como solo backtest")
    rl = result_line(bot_rows, bt_rows, {"2026-11-03", "2026-11-10", "2026-11-12", "2026-11-13", "2026-11-17", "2026-11-18"})
    check("3 operaciones (1 ganadoras), neto -177.50 USD en 6 días evaluables" in rl and "backtest en esos días: 3 operaciones, neto +700.00 USD" in rl,
          f"resultado del bot y del backtest en los mismos días: {rl}")
    # Seguimiento del stop: Python contra sí mismo con un camino conocido (compra x5 desde 1000: +70, +79, +100, vuelve a 1029)
    acct = PLANS["P250_350"]
    tpl = bt.Template(acct["prefix"], acct["risk"], acct["reward"], 5)
    r = bt.simulate_atm(_bars([1070, 1079, 1100, 1029]), 1, None, tpl, entry_tk=1000)
    check(r["reason"] == "STOP_MOVIDO" and r["exit"] == 1028 and r["ticks"] == 28 and r["trailed"], "barras de un precio: stop movido 1029 -> 1028")
    with tempfile.TemporaryDirectory() as tmp:
        generate_trail(tmp, n=50, seed=1)
        with open(os.path.join(tmp, "esperado.csv"), newline="", encoding="utf-8") as f:
            exp = list(csv.DictReader(f))
        with open(os.path.join(tmp, "obtenido.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id", "salida", "motivo", "ticks", "movido"])
            w.writeheader()
            for row in exp:
                w.writerow(row)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            same = compare_trail(tmp)
            exp[3]["salida"] = str(int(exp[3]["salida"]) + 1)
            with open(os.path.join(tmp, "obtenido.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=["id", "salida", "motivo", "ticks", "movido"])
                w.writeheader()
                for row in exp:
                    w.writerow(row)
            diff = compare_trail(tmp)
        check(same == 0 and diff == 1, "comparación del seguimiento: igual = 0 y 1 tick de diferencia = 1")
        # 50K simulada: la comparación da igual consigo misma y detecta 0,5 USD de diferencia en un saldo
        with contextlib.redirect_stdout(io.StringIO()):
            generate_account(tmp, n=30, seed=1)
            with open(os.path.join(tmp, "esperado_cuenta.csv"), newline="", encoding="utf-8") as f:
                expc = list(csv.DictReader(f))
            cols = ["id", "resultado", "dia", "operaciones", "saldo", "dll"]

            def write_got(rows):
                with open(os.path.join(tmp, "obtenido_cuenta.csv"), "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=cols)
                    w.writeheader()
                    for row in rows:
                        w.writerow(row)
            write_got(expc)
            same_c = compare_account(tmp)
            expc[5]["saldo"] = repr(float(expc[5]["saldo"]) + 0.5)
            write_got(expc)
            diff_c = compare_account(tmp)
        check(same_c == 0 and diff_c == 1, "comparación de la 50K simulada: igual = 0 y 0,50 USD de diferencia = 1")
        # E2S: la comparación da igual consigo misma y detecta una entrada corrida 1 tick
        with contextlib.redirect_stdout(io.StringIO()):
            generate_e2(tmp, n=25, seed=3)
            with open(os.path.join(tmp, "e2_esperado.csv"), newline="", encoding="utf-8") as f:
                expe = list(csv.DictReader(f))

            def write_e2(rows):
                with open(os.path.join(tmp, "e2_obtenido.csv"), "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=E2_COLS)
                    w.writeheader()
                    for row in rows:
                        w.writerow(row)
            write_e2(expe)
            same_e = compare_e2(tmp)
            hit = next(r for r in expe if r["motivo"] == "evento")
            hit["entrada"] = str(int(hit["entrada"]) + 1)
            write_e2(expe)
            diff_e = compare_e2(tmp)
        check(same_e == 0 and diff_e == 1 and any(r["motivo"] == "sin_evento" for r in expe), "comparación de E2S: igual = 0 y 1 tick de diferencia = 1")
    g = _group([dict(modo="HISTORICO", plan="250/350"), dict(modo="HISTORICO", plan="250/350", setup="E2S-v1"), dict(modo="HISTORICO", plan="250/350", setup="")])
    check(sorted(g) == [("HISTORICO", "250/350", "E2S-v1"), ("HISTORICO", "250/350", "H2-v1")] and len(g[("HISTORICO", "250/350", "H2-v1")]) == 2,
          "registro por setup: sin la columna setup (registros viejos) es H2")
    ops_rows = [dict(version=CAND_VERSION, setup="E2S-v1", cuenta="50K", fecha="2026-11-04", usd_neto="348.00"),
                dict(version=bt.VERSION, setup="H2-v1", cuenta="50K", fecha="2026-11-10", usd_neto="340.00")]
    with tempfile.TemporaryDirectory() as tmp2:
        pth = os.path.join(tmp2, "ops.csv")
        with open(pth, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["version", "setup", "cuenta", "fecha", "usd_neto"])
            w.writeheader()
            w.writerows(ops_rows)
        check(list(load_backtest(pth, "50K")) == ["2026-11-10"] and list(load_backtest(pth, "50K", "E2S-v1", CAND_VERSION)) == ["2026-11-04"],
              "cada setup se compara con sus operaciones (H2: BT-v1; E2S: CAND-v1)")
    print(f"AUTOPRUEBA bot_contraste (escenarios SINTÉTICOS): {checks[0] - len(fails)} ok, {len(fails)} fallas"
          + (": " + ", ".join(fails) if fails else ""))
    return len(fails)


def main(argv):
    if len(argv) > 1 and argv[1] == "--autoprueba":
        return 1 if self_test() else 0
    if len(argv) >= 3 and argv[1] == "--generar-trail":
        n = int(argv[argv.index("--caminos") + 1]) if "--caminos" in argv else 1500
        seed = int(argv[argv.index("--semilla") + 1]) if "--semilla" in argv else 4242
        return generate_trail(argv[2], n, seed)
    if len(argv) == 3 and argv[1] == "--comparar-trail":
        return compare_trail(argv[2])
    if len(argv) >= 3 and argv[1] == "--generar-cuenta":
        n = int(argv[argv.index("--caminos") + 1]) if "--caminos" in argv else 2000
        seed = int(argv[argv.index("--semilla") + 1]) if "--semilla" in argv else 777
        return generate_account(argv[2], n, seed)
    if len(argv) == 3 and argv[1] == "--comparar-cuenta":
        return compare_account(argv[2])
    if len(argv) >= 3 and argv[1] == "--generar-e2":
        n = int(argv[argv.index("--caminos") + 1]) if "--caminos" in argv else 400
        seed = int(argv[argv.index("--semilla") + 1]) if "--semilla" in argv else 2026
        return generate_e2(argv[2], n, seed, "--noche" in argv)
    if len(argv) == 3 and argv[1] == "--comparar-e2":
        return compare_e2(argv[2])
    if "--bot" in argv:
        return run_bot(argv)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
