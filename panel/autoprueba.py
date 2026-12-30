# -*- coding: utf-8 -*-
"""Autoprueba del panel con datos SINTÉTICOS (python panel\\autoprueba.py; la corre mnq.ps1 probar [3ae]).

Prueba el cálculo (reglas de límite y consistencia, saldo estimado, qué cuenta y qué no), la validación de lo que se carga y la
seguridad de la API local. Los números esperados están hechos a mano, no salen del código que se prueba.
No lee evidencia real ni la carpeta de NinjaTrader: todo vive en una carpeta temporal.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nucleo as n  # noqa: E402

FALLAS = []
TOTAL = 0


def check(nombre: str, cond: bool, detalle: str = "") -> None:
    global TOTAL
    TOTAL += 1
    if not cond:
        FALLAS.append(nombre)
        print(f"  FALLA: {nombre} {detalle}")


def casi(a, b, tol=1e-6) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def lanza(f, *a, **k):
    try:
        f(*a, **k)
    except n.ErrorPanel as e:
        return str(e)
    return None


ENCABEZADO = ("version,bot,cuenta,modo,plan,fecha,lado,aceptacion_ny,limite,estructura_ticks,plantilla,cantidad,stop_inicial,objetivo,orden_ny,"
              "ejecucion_ny,entrada,cantidad_ejecutada,movimientos_stop,ultimo_stop,salida_ny,salida,orden_salida,motivo,ticks_por_contrato,usd_bruto,"
              "comision,usd_neto,nota,setup")


def fila(cuenta, modo, fecha, motivo, neto=None, setup="E2S-v1", plan="250/350", ejec=None, sal=None, lado="COMPRA", acept=None, nota="", bot="0.6.0"):
    ejec = ejec if ejec is not None else (f"{fecha} 09:30:01" if neto is not None else "")
    sal = sal if sal is not None else (f"{fecha} 10:00:00" if neto is not None else "")
    acept = acept or f"{fecha} 09:30"
    bruto = "" if neto is None else f"{neto + 2:.2f}"
    com = "" if neto is None else "2.00"
    nt = "" if neto is None else f"{neto:.2f}"
    tk = "" if neto is None else "-100"
    return ",".join(["H2-v1", bot, cuenta, modo, plan, fecha, lado, acept, "27000.5", "100", "Only50K x2", "2", "26900", "27100", "", ejec,
                     "27000.25" if ejec else "", "2" if ejec else "0", "0", "", sal, "26950" if sal else "", "Stop loss" if sal else "", motivo, tk, bruto,
                     com, nt, nota, setup])


def escribir(p: Path, lineas, mtime=None, encoding="utf-8"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(("\n".join(lineas) + "\n").encode(encoding))
    if mtime:
        os.utime(p, (mtime, mtime))


def armar(base: Path):
    evid, datos, nt = base / "evidencia", base / "datos", base / "nt"
    t0 = time.time() - 3600
    escribir(evid / "bot_h2_operaciones_T50A_MNQ_DEC26.csv", [
        ENCABEZADO,
        fila("T50A", "TIEMPO_REAL", "2026-12-07", "STOP", -253.0),
        fila("T50A", "TIEMPO_REAL", "2026-12-08", "OBJETIVO", 347.0, lado="VENTA"),
        fila("T50A", "HISTORICO", "2026-12-01", "STOP", -253.0),                       # historia del gráfico: no es de la cuenta
        fila("OBSERVAR", "HISTORICO", "2026-12-02", "CANCELADA_1530", setup="H2-v1"),
        fila("T50A", "TIEMPO_REAL", "2026-12-09", "BLOQUEADA", nota="no abre: margen al límite insuficiente: quedan 200 y hacen falta 300"),
        fila("T50A", "TIEMPO_REAL", "2026-12-10", "EN_POSICION", ejec="2026-12-10 09:31:00", sal=""),
    ], t0)
    # el mismo H2 simulado aparece en el archivo de otra cuenta: tiene que contar una sola vez
    escribir(evid / "bot_h2_operaciones_T25B_MNQ_DEC26.csv", [
        ENCABEZADO,
        fila("OBSERVAR", "HISTORICO", "2026-12-02", "CANCELADA_1530", setup="H2-v1"),
        fila("T25B", "TIEMPO_REAL", "2026-12-08", "STOP", -126.5, plan="125/175"),
    ], t0 + 60)
    # una cuenta de ensayo y un archivo con acentos en latin-1 (el lector tiene que tolerarlo)
    escribir(evid / "bot_h2_operaciones_Sim101_MNQ_DEC26.csv", [
        ENCABEZADO,
        fila("Sim101", "TIEMPO_REAL", "2026-12-08", "STOP_MOVIDO", 120.0),
    ], t0)
    escribir(evid / "bot_h2_operaciones_LATIN_MNQ_DEC26.csv", [
        ENCABEZADO,
        fila("LATIN", "TIEMPO_REAL", "2026-12-09", "BLOQUEADA", nota="el límite de pérdida no es de esta cuenta"),
    ], t0, encoding="cp1252")
    escribir(evid / "bot_h2_operaciones_RARO_SIN_CONTRATO.csv", [ENCABEZADO, fila("RARO", "TIEMPO_REAL", "2026-12-09", "STOP", -1.0)], t0)  # nombre que no es de operaciones
    escribir(evid / "bot_h2_senales_MNQ_DEC26.csv", [
        "version,indicador,fecha,referencia,nota,vah,val,u_ticks,salida_ticks,entrada_off_ticks,stop_off_ticks,resultado,lado,aceptacion_ny,entrada_ny,entrada,stop,objetivo,riesgo_ticks,recompensa_ticks,plantilla_50k,plantilla_25k,dia_completo",
        "H2-v1,bot-0.6.0,2026-12-07,2026-12-04,U 20 pts,27100,26900,80,80,20,40,sin_aceptacion,,,,,,,,,,,1",
        "H2-v1,bot-0.6.0,2026-12-08,2026-12-07,U 21 pts,27200,27000,84,84,21,42,en_curso,,,,,,,,,,,",
    ], t0)
    escribir(nt / "lucid_cierres_aaaaaaaa.csv", ["dia_operativo,saldo_cierre", "2026-12-04,49900.00", "2026-12-07,50100.00"], t0)
    return n.Rutas(evid=evid, datos=datos, nt=nt)


def probar_lectura(r: n.Rutas):
    print("[1] Lectura de archivos")
    check("fnum vacío", n.fnum("") is None and n.fnum(None) is None)
    check("fnum válido", n.fnum(" 1.5 ") == 1.5 and n.fnum("-253.00") == -253.0)
    check("fnum rechaza texto, nan e inf", n.fnum("abc") is None and n.fnum("nan") is None and n.fnum("inf") is None)
    check("origen sombra", n.origen_de("OBSERVAR", "TIEMPO_REAL") == "sombra" and n.origen_de("observar", "HISTORICO") == "sombra")
    check("origen historia", n.origen_de("T50A", "HISTORICO") == "historia")
    check("origen ensayo", n.origen_de("Sim101", "TIEMPO_REAL") == "ensayo" and n.origen_de("playback101", "TIEMPO_REAL") == "ensayo")
    check("origen real", n.origen_de("T50A", "TIEMPO_REAL") == "real")
    check("estado bloqueada", n.estado_de("BLOQUEADA", "", "", None) == "bloqueada")
    check("estado cancelada", n.estado_de("CANCELADA_1530", "", "", None) == "cancelada")
    check("estado cerrada", n.estado_de("STOP", "2026-12-07 09:30:01", "2026-12-07 10:00:00", -253.0) == "cerrada")
    check("estado abierta", n.estado_de("EN_POSICION", "2026-12-07 09:30:01", "", None) == "abierta")
    check("estado pendiente", n.estado_de("ORDEN_ACTIVA", "", "", None) == "pendiente")
    ops = n.cargar_operaciones(r)
    por = {}
    for f in ops:
        por.setdefault(f["cuenta"], []).append(f)
    check("sin duplicados: OBSERVAR una sola vez", len(por.get("OBSERVAR", [])) == 1, str(len(por.get("OBSERVAR", []))))
    check("archivo con nombre ajeno ignorado", "RARO" not in por)
    check("total de filas", len(ops) == 6 + 1 + 1 + 1 + 1 - 1 + 0, str(len(ops)))  # T50A 6 + OBSERVAR 1 + T25B 1 + Sim101 1 + LATIN 1
    t = [f for f in por["T50A"] if f["fecha"] == "2026-12-07"][0]
    check("fila cerrada: neto y estado", t["usd_neto"] == -253.0 and t["estado"] == "cerrada" and t["resultado"] == "pierde" and t["origen"] == "real")
    check("fila abierta sin neto", [f for f in por["T50A"] if f["fecha"] == "2026-12-10"][0]["estado"] == "abierta")
    check("latin-1 conserva los acentos", "límite" in por["LATIN"][0]["nota"], por["LATIN"][0]["nota"])
    check("setup por defecto H2", n.fila_operacion({"cuenta": "X", "modo": "TIEMPO_REAL", "fecha": "2026-12-01", "motivo": "STOP"}, "a", "MNQ_DEC26", 1)["setup"] == "H2-v1")
    # Bot 0.7.0: cerrada a mano (con entrada y sin salida del bot) no queda «abierta» para siempre; stop a mano con salida = cerrada.
    man = n.fila_operacion({"cuenta": "X", "modo": "TIEMPO_REAL", "fecha": "2026-12-08", "motivo": "CERRADA_MANUAL", "ejecucion_ny": "2026-12-08 09:36:38",
                            "entrada": "26680.50", "cantidad_ejecutada": "1"}, "a", "MNQ_DEC26", 1)
    check("cerrada a mano: no queda abierta ni suma resultado", man["estado"] == "otro" and man["usd_neto"] is None, man["estado"])
    smn = n.fila_operacion({"cuenta": "X", "modo": "TIEMPO_REAL", "fecha": "2026-12-08", "motivo": "STOP_MANUAL", "ejecucion_ny": "2026-12-08 09:36:38",
                            "salida_ny": "2026-12-08 09:47:51", "usd_neto": "-3.5"}, "a", "MNQ_DEC26", 1)
    check("stop a mano ejecutado: cerrada con su resultado", smn["estado"] == "cerrada" and smn["usd_neto"] == -3.5 and smn["resultado"] == "pierde")
    sen = n.cargar_senales(r)
    check("señales leídas y ordenadas", [s["fecha"] for s in sen] == ["2026-12-07", "2026-12-08"] and sen[-1]["texto"] == "En curso")
    libros = n.cargar_libros_guardia(r)
    check("libro de la guardia", list(libros) == ["aaaaaaaa"] and libros["aaaaaaaa"]["cierres"]["2026-12-07"] == 50100.0)
    # el caché se invalida cuando el bot reescribe el archivo
    p = r.evid / "bot_h2_operaciones_CACHE_MNQ_DEC26.csv"
    escribir(p, [ENCABEZADO, fila("CACHE", "TIEMPO_REAL", "2026-12-07", "STOP", -1.0)])
    a = len(n.cargar_operaciones(r))
    escribir(p, [ENCABEZADO, fila("CACHE", "TIEMPO_REAL", "2026-12-07", "STOP", -1.0), fila("CACHE", "TIEMPO_REAL", "2026-12-08", "STOP", -2.0)])
    b = len(n.cargar_operaciones(r))
    check("el caché se renueva al reescribir el archivo", b == a + 1, f"{a} -> {b}")
    p.unlink()
    d = [f for f in ops if f["cuenta"] == "T50A" and f["fecha"] == "2026-12-07"][0]
    if n.TZ_NY is not None:
        check("hora Nueva York -> Buenos Aires en invierno (+2 h)", n.iso(n.ny_a_art(n.parse_ny("2026-12-01 09:30:00"))) == "2026-12-01T11:30:00")
        check("hora Nueva York -> Buenos Aires en verano (+1 h)", n.iso(n.ny_a_art(n.parse_ny("2026-07-01 09:30:00"))) == "2026-07-01T10:30:00")
        check("la fila trae la hora de Buenos Aires", d["ts_ny"] == "2026-12-07T10:00:00" and d["ts_art"] == "2026-12-07T12:00:00", d["ts_art"])
    return ops


def probar_estadisticas():
    print("[2] Estadísticas")

    def mk(vals):
        return [{"estado": "cerrada", "usd_neto": v, "ts_ny": f"2026-12-07T10:{i:02d}:00", "fecha": "2026-12-07", "comision": 2.0} for i, v in enumerate(vals)]

    e = n.estadisticas(mk([-100, 300, -50, -50, 200]))
    check("n y ganadoras", e["n"] == 5 and e["ganadoras"] == 2 and e["perdedoras"] == 3)
    check("neto y acierto", e["neto"] == 300 and casi(e["acierto"], 0.4))
    check("factor de ganancia 500/200", casi(e["factor_ganancia"], 2.5))
    check("caída máxima 100", e["caida_max"] == 100, str(e["caida_max"]))
    check("racha +1", e["racha"] == 1)
    check("racha -2", n.estadisticas(mk([1, -1, -1]))["racha"] == -2)
    check("comisiones", e["comisiones"] == 10.0)
    check("mejor y peor", e["mejor"] == 300 and e["peor"] == -100)
    v = n.estadisticas([])
    check("vacío sin divisiones por cero", v["n"] == 0 and v["acierto"] is None and v["neto"] == 0 and v["racha"] == 0 and v["factor_ganancia"] is None)
    check("solo ganadoras: factor de ganancia indefinido", n.estadisticas(mk([5, 6]))["factor_ganancia"] is None)
    abiertas = [{"estado": "abierta", "usd_neto": None, "ts_ny": "2026-12-07T10:00:00", "fecha": "2026-12-07", "comision": None}]
    check("las abiertas no cuentan", n.estadisticas(abiertas)["n"] == 0)


def probar_limite():
    print("[3] Reglas del límite (MLL), ganancias por día y calendario")
    c50 = {"tamano": "50K", "mll_monto": 2000.0, "mll_nivel": None, "mll_nivel_dia": None}
    c25 = {"tamano": "25K", "mll_monto": 1000.0, "mll_nivel": None, "mll_nivel_dia": None}
    lv = lambda c, cierres: n.mll_efectivo(c, cierres)
    check("50K sin cierres: 48.000", lv(c50, {})[0] == 48000 and lv(c50, {})[2] == "inicial" and not lv(c50, {})[3])
    check("50K con máximo 50.500: 48.500", lv(c50, {"2026-12-07": 50500.0})[0] == 48500)
    check("50K usa el MAYOR cierre, no el último", lv(c50, {"2026-12-07": 51500.0, "2026-12-08": 50000.0})[0] == 49500)
    check("50K con 52.100: bloqueado en 50.100", lv(c50, {"2026-12-07": 52100.0})[0] == 50100 and lv(c50, {"2026-12-07": 52100.0})[3])
    check("50K con 60.000: sigue en 50.100", lv(c50, {"2026-12-07": 60000.0})[0] == 50100)
    check("50K con 52.099: todavía no bloqueado", lv(c50, {"2026-12-07": 52099.0})[0] == 50099 and not lv(c50, {"2026-12-07": 52099.0})[3])
    check("25K con 25.400: 24.400", lv(c25, {"2026-12-07": 25400.0})[0] == 24400)
    check("25K con 26.100: bloqueado en 25.100", lv(c25, {"2026-12-07": 26100.0})[0] == 25100 and lv(c25, {"2026-12-07": 26100.0})[3])
    ov = dict(c50, mll_nivel=48997.0, mll_nivel_dia="2026-12-03")
    nivel, serie, origen, bloq = n.mll_efectivo(ov, {"2026-12-02": 51500.0, "2026-12-04": 50500.0})
    check("nivel cargado vale: los cierres anteriores a su fecha no lo cambian", nivel == 48997 and origen.startswith("cargado a mano"), f"{nivel} {origen}")
    check("nivel cargado: la serie lo conserva", [x[1] for x in serie] == [48997, 48997], str(serie))
    nivel, serie, _, _ = n.mll_efectivo(ov, {"2026-12-04": 50500.0, "2026-12-07": 51500.0})
    check("nivel cargado: un cierre posterior mayor lo sube (51.500 -> 49.500)", nivel == 49500 and serie[-1][1] == 49500, str(serie))
    check("nivel cargado igual al bloqueo: bloqueado", n.mll_efectivo(dict(c50, mll_nivel=50100.0, mll_nivel_dia="2026-12-03"), {})[3])
    # ganancias por día: lunes y martes consecutivos; el viernes sin el jueves no cuenta; lunes contra el viernes anterior sí
    g = n.ganancias_por_dia({"2026-12-07": 50100.0, "2026-12-08": 50400.0, "2026-12-11": 50300.0, "2026-12-14": 50500.0}, 50000.0)
    check("ganancias por día", g == [("2026-12-07", 100.0), ("2026-12-08", 300.0), ("2026-12-14", 200.0)], str(g))
    from datetime import datetime as D
    check("último día cerrado: sábado -> viernes", n.ultimo_dia_cerrado(D(2026, 12, 12, 12, 0)) == "2026-12-11")
    check("último día cerrado: lunes 10:00 -> viernes", n.ultimo_dia_cerrado(D(2026, 12, 14, 10, 0)) == "2026-12-11")
    check("último día cerrado: lunes 17:00 -> lunes", n.ultimo_dia_cerrado(D(2026, 12, 14, 17, 0)) == "2026-12-14")
    check("último día cerrado: viernes 16:59 -> jueves", n.ultimo_dia_cerrado(D(2026, 12, 11, 16, 59)) == "2026-12-10")


def cfg(rutas, alias="T50A", **k):
    base = {"tamano": "50K", "bot_desde": "2026-12-07"}
    base.update(k)
    return n.normalizar_cuenta(base, None, alias, "2026-12-07")


def probar_cuenta(ops):
    print("[4] Estado de una cuenta")
    hoy = datetime(2026, 12, 8, 12, 0)
    c = cfg(None)
    v = n.vista_cuenta("T50A", c, {}, ops, hoy)
    check("sin cierres: saldo = inicial + bot de la cuenta (-253 + 347)", v["saldo"] == 50094.0 and v["bot_ops_suman"] == 2, str(v["saldo"]))
    check("la historia, la sombra y lo bloqueado NO suman", v["bot"]["n"] == 2, str(v["bot"]["n"]))
    check("ganancia y progreso", v["ganancia"] == 94.0 and casi(v["progreso"], 94 / 3000))
    check("margen al límite 2.094 y estado en orden", v["margen"] == 2094.0 and v["estado"] == "ok")
    check("el bot puede abrir (margen >= 300)", v["bot_puede_abrir"] and v["margen_minimo_bot"] == 300.0)
    v = n.vista_cuenta("T50A", c, {"2026-12-07": {"saldo": 49800.0, "fuente": "manual"}}, ops, hoy)
    check("con cierre del 07: lo del 07 ya está adentro, solo suma el 08", v["saldo"] == 49800 + 347 and v["bot_ops_suman"] == 1 and v["saldo_ultimo_cierre"] == 49800)
    v = n.vista_cuenta("T50A", cfg(None, bot_desde="2026-12-08"), {}, ops, hoy)
    check("bot_desde: lo anterior no suma (control negativo)", v["saldo"] == 50347.0 and v["bot_ops_suman"] == 1, str(v["saldo"]))
    v = n.vista_cuenta("T50A", cfg(None, usar_bot=False), {}, ops, hoy)
    check("usar_bot=falso: saldo = inicial", v["saldo"] == 50000.0 and v["bot_ops_suman"] == 0)
    v = n.vista_cuenta("Sim101", cfg(None, "Sim101", tamano="50K", saldo_inicial=100000, bot_desde="2026-12-01"), {}, ops, hoy)
    check("una cuenta de ensayo (Sim101) suma sus operaciones", v["saldo"] == 100120.0, str(v["saldo"]))
    v = n.vista_cuenta("NOEXISTE", cfg(None, "NOEXISTE"), {}, ops, hoy)
    check("cuenta sin operaciones: saldo inicial", v["saldo"] == 50000.0 and v["bot"]["n"] == 0 and v["bot"]["acierto"] is None)

    def cierre(**d):
        return {k: {"saldo": s, "fuente": "manual"} for k, s in d.items()}

    cs = lambda saldo: {"2026-12-07": {"saldo": saldo, "fuente": "manual"}}
    check("estado quemada (saldo = límite)", n.vista_cuenta("A", cfg(None, "A"), cs(48000.0), [], hoy)["estado"] == "quemada")
    check("estado crítico (margen 400 = 20 %)", n.vista_cuenta("A", cfg(None, "A"), cs(48400.0), [], hoy)["estado"] == "critico")
    check("estado atención (margen 900 = 45 %)", n.vista_cuenta("A", cfg(None, "A"), cs(48900.0), [], hoy)["estado"] == "atencion")
    check("estado en orden (margen 1.000 = 50 %)", n.vista_cuenta("A", cfg(None, "A"), cs(49000.0), [], hoy)["estado"] == "ok")
    v = n.vista_cuenta("A", cfg(None, "A"), cs(48999.0), [], hoy)
    check("margen 999 < 1.000: atención", v["estado"] == "atencion" and v["margen"] == 999)
    # cuenta cerca del límite como la del usuario: saldo 49.971 y límite 48.997 cargado a mano -> margen 974
    cc = cfg(None, "NEAR", mll_nivel=48997.0, mll_nivel_dia="2026-12-03")
    v = n.vista_cuenta("NEAR", cc, cs(49971.0), [], hoy)
    check("límite cargado a mano: margen 974 (48,7 %) = atención", v["margen"] == 974 and v["estado"] == "atencion" and v["mll_origen"].startswith("cargado"), f"{v['margen']} {v['estado']}")
    check("margen 974 > 300: el bot podría abrir", v["bot_puede_abrir"])
    check("margen 250 < 300: el bot no abre", not n.vista_cuenta("A", cfg(None, "A"), cs(48250.0), [], hoy)["bot_puede_abrir"])
    # objetivo y consistencia
    ok = {"2026-12-07": {"saldo": 51000.0, "fuente": "manual"}, "2026-12-08": {"saldo": 52000.0, "fuente": "manual"}, "2026-12-09": {"saldo": 53100.0, "fuente": "manual"}}
    v = n.vista_cuenta("A", cfg(None, "A", consistencia=50), ok, [], datetime(2026, 12, 10, 12, 0))
    check("objetivo cumplido con consistencia dentro del tope: pasada", v["estado"] == "pasada" and v["ganancia"] == 3100 and v["falta"] == 0, f"{v['estado']} {v['falta']}")
    check("consistencia 1.100 / 3.100", casi(v["consistencia"], 1100 / 3100) and v["consistencia_ok"] and v["mejor_dia"] == 1100)
    v = n.vista_cuenta("A", cfg(None, "A", consistencia=30), ok, [], datetime(2026, 12, 10, 12, 0))
    check("tope 30 %: llegó al objetivo pero NO pasa por consistencia", v["estado"] == "atencion" and v["consistencia_ok"] is False and v["estado_texto"] == "Falta consistencia")
    check("falta = 1.100/0,30 - 3.100 = 566,67", casi(v["falta"], 1100 / 0.30 - 3100, 0.01), str(v["falta"]))
    v = n.vista_cuenta("A", cfg(None, "A", fase="fondeada"), ok, [], datetime(2026, 12, 10, 12, 0))
    check("fondeada: sin objetivo ni progreso", v["objetivo"] is None and v["progreso"] is None and v["falta"] is None and v["estado"] != "pasada")
    v = n.vista_cuenta("A", cfg(None, "A", tamano="25K"), {}, [], hoy)
    check("25K: inicial 25.000, objetivo 1.250, límite 24.000", v["saldo"] == 25000 and v["objetivo"] == 1250 and v["mll_nivel"] == 24000 and v["margen_minimo_bot"] == 150)
    # DLL con la pérdida de hoy (solo bot)
    hoy7 = datetime(2026, 12, 7, 12, 0)
    v = n.vista_cuenta("T50A", cfg(None, dll=1200), {}, ops, hoy7)
    check("DLL: pérdida de hoy -253 -> margen 947", v["pnl_hoy_bot"] == -253 and v["dll_margen"] == 947, str((v["pnl_hoy_bot"], v["dll_margen"])))
    check("DLL sin configurar: sin dato", n.vista_cuenta("T50A", cfg(None), {}, ops, hoy7)["dll_margen"] is None)
    # falta el cierre del día
    v = n.vista_cuenta("A", cfg(None, "A"), cs(50100.0), [], datetime(2026, 12, 8, 18, 0))
    check("falta cargar el cierre del 08 (martes 18:00)", v["falta_cierre"] == "2026-12-08")
    v = n.vista_cuenta("A", cfg(None, "A"), cs(50100.0), [], datetime(2026, 12, 8, 10, 0))
    check("no falta nada (martes 10:00, cierre del lunes cargado)", v["falta_cierre"] is None)
    check("cuenta simulada no pide cierre", n.vista_cuenta("A", cfg(None, "A", tipo="simulada"), {}, [], datetime(2026, 12, 8, 18, 0))["falta_cierre"] is None)
    # curva
    v = n.vista_cuenta("T50A", cfg(None), cs(49800.0), ops, hoy, True)
    tipos = [p["tipo"] for p in v["curva"]]
    check("curva: inicio, cierre y operación del bot", tipos == ["inicio", "cierre", "bot"] and v["curva"][-1]["saldo"] == 50147, str(v["curva"]))
    check("detalle trae cierres con su fuente", v["cierres"] == [{"dia": "2026-12-07", "saldo": 49800.0, "fuente": "manual"}])
    # alertas
    bot = n.vista_bot(ops, n.cargar_senales(n.Rutas(evid=Path("."), datos=Path("."), nt=Path("."))), n.utcnow())
    al = n.alertas([n.vista_cuenta("A", cfg(None, "A"), cs(48400.0), [], hoy)], bot, {"descubiertos": []})
    check("alerta crítica por margen bajo", al and al[0]["nivel"] == "critico" and "400" in al[0]["texto"], str(al))
    # la misma señal simulada con dos planes: dos series, no una suma (duplicaría el resultado)
    dup = [n.fila_operacion({"cuenta": "OBSERVAR", "modo": "HISTORICO", "plan": plan, "fecha": "2026-12-07", "motivo": "STOP", "usd_neto": neto,
                             "ejecucion_ny": "2026-12-07 09:30:01", "salida_ny": "2026-12-07 10:00:00", "setup": "H2-v1"}, "x.csv", "MNQ_DEC26", i)
           for i, (plan, neto) in enumerate([("250/350", "-253.00"), ("125/175", "-126.50")])]
    for f in dup:
        f["_mtime"] = 0.0
    pd = n.vista_bot(dup, [], n.utcnow())["por_dia"]["sombra"]
    check("por día: un plan no se suma con el otro", set(pd) == {"250/350", "125/175"} and pd["250/350"][0]["neto"] == -253 and pd["125/175"][0]["neto"] == -126.5, str(pd))
    check("por día: origen sin filas queda vacío", n.vista_bot(dup, [], n.utcnow())["por_dia"]["real"] == {})
    desc = n.alias_descubiertos(ops)
    check("descubiertos: sin OBSERVAR ni Sim101", [d["alias"] for d in desc] == ["LATIN", "T25B", "T50A"], str([d["alias"] for d in desc]))
    check("tamaño inferido por plan", {d["alias"]: d["tamano"] for d in desc}["T25B"] == "25K")
    check("tamaño inferido por plan 125/1000 (LucidPro 25K, bot 0.10.0)", n.tamano_por_defecto("PRO-A", "125/1000") == "25K"
          and n.tamano_por_defecto("X", "250/350") == "50K")
    check("tamaño inferido por plan 200/450 (50K, bot 0.11.0)", n.tamano_por_defecto("X", "200/450") == "50K"
          and n.tamano_por_defecto("CTA25K", "200/450") == "25K")


def probar_config(r: n.Rutas):
    print("[5] Configuración y validación")
    hoy = "2026-12-07"
    check("alias inválido", lanza(n.validar_alias, "mi cuenta!") is not None)
    check("alias vacío", lanza(n.validar_alias, "") is not None)
    check("alias reservado", "reservada" in (lanza(n.validar_alias, "observar") or ""))
    check("alias válido", n.validar_alias(" 50K-A ") == "50K-A")
    check("tamaño inválido", lanza(n.normalizar_cuenta, {"tamano": "100K"}, None, "X", hoy) is not None)
    check("saldo inicial negativo", lanza(n.normalizar_cuenta, {"saldo_inicial": -5}, None, "X", hoy) is not None)
    check("número con texto", lanza(n.normalizar_cuenta, {"dll": "mucho"}, None, "X", hoy) is not None)
    check("nan rechazado", lanza(n.normalizar_cuenta, {"dll": float("nan")}, None, "X", hoy) is not None)
    check("fecha mal escrita", lanza(n.normalizar_cuenta, {"bot_desde": "7/12/2026"}, None, "X", hoy) is not None)
    check("fecha imposible", lanza(n.normalizar_cuenta, {"bot_desde": "2026-02-30"}, None, "X", hoy) is not None)
    check("consistencia fuera de rango", lanza(n.normalizar_cuenta, {"consistencia": 120}, None, "X", hoy) is not None)
    check("guardia mal formada", lanza(n.normalizar_cuenta, {"guardia": "xyz"}, None, "X", hoy) is not None)
    check("coma decimal aceptada", n.normalizar_cuenta({"dll": "1200,5"}, None, "X", hoy)["dll"] == 1200.5)
    c = n.normalizar_cuenta({}, None, "mi-25K", hoy)
    check("defaults por tamaño inferido del alias", c["tamano"] == "25K" and c["saldo_inicial"] == 25000 and c["objetivo"] == 1250 and c["mll_monto"] == 1000 and c["consistencia"] == 50)
    check("fondeada borra el objetivo", n.normalizar_cuenta({"fase": "fondeada"}, None, "X", hoy)["objetivo"] is None)
    check("nivel del límite toma la fecha de hoy", n.normalizar_cuenta({"mll_nivel": 48997}, None, "X", hoy)["mll_nivel_dia"] == hoy)

    check("archivo ausente = configuración vacía", n.cargar_cfg(r)["cuentas"] == {})
    g = n.guardar_cuenta(r, "T50A", {"tamano": "50K", "dll": 1200}, hoy)
    check("guardar y releer", n.cargar_cfg(r)["cuentas"]["T50A"]["dll"] == 1200 and g["bot_desde"] == hoy)
    n.poner_cierre(r, "T50A", "2026-12-07", 50100.5)
    n.poner_cierre(r, "T50A", "2026-12-08", 50200)
    check("cierres manuales guardados", n.cargar_cfg(r)["cuentas"]["T50A"]["cierres_manuales"] == {"2026-12-07": 50100.5, "2026-12-08": 50200.0})
    g = n.guardar_cuenta(r, "T50A", {"dll": None}, hoy)
    check("editar la cuenta no pierde los cierres y null borra el DLL", len(g["cierres_manuales"]) == 2 and g["dll"] is None)
    check("cierre en cuenta inexistente", lanza(n.poner_cierre, r, "NADA", "2026-12-07", 1) is not None)
    check("cierre con fecha inválida", lanza(n.poner_cierre, r, "T50A", "ayer", 1) is not None)
    check("quitar cierre", n.quitar_cierre(r, "T50A", "2026-12-08") and "2026-12-08" not in n.cargar_cfg(r)["cuentas"]["T50A"]["cierres_manuales"])
    check("quitar un cierre que no existe", not n.quitar_cierre(r, "T50A", "2026-01-01"))
    n.ignorar_alias(r, "RUIDO", True)
    check("ignorar un alias", n.cargar_cfg(r)["ignorados"] == ["RUIDO"])
    n.guardar_cuenta(r, "RUIDO", {}, hoy)
    check("cargar una cuenta la saca de ignorados", n.cargar_cfg(r)["ignorados"] == [])
    check("borrar cuenta", n.borrar_cuenta(r, "RUIDO") and not n.borrar_cuenta(r, "RUIDO"))
    # cierres: lo manual pisa lo de la guardia del mismo día
    libros = n.cargar_libros_guardia(r)
    cc = {"guardia": "aaaaaaaa", "cierres_manuales": {"2026-12-07": 50111.0}}
    m = n.cierres_de_cuenta(cc, libros)
    check("guardia + manual: el manual pisa el del mismo día", m["2026-12-07"] == {"saldo": 50111.0, "fuente": "manual"} and m["2026-12-04"] == {"saldo": 49900.0, "fuente": "guardia"}, str(m))
    check("sin guardia asignada: solo lo manual", n.cierres_de_cuenta({"cierres_manuales": {"2026-12-07": 1.0}}, libros) == {"2026-12-07": {"saldo": 1.0, "fuente": "manual"}})
    # archivo de configuración dañado: error claro, no se pisa
    r.config.write_text("{no es json", encoding="utf-8")
    check("configuración dañada: mensaje claro", "No se pudo leer" in (lanza(n.cargar_cfg, r) or ""))
    check("configuración dañada: no se pisa en silencio", r.config.read_text(encoding="utf-8") == "{no es json" and lanza(n.guardar_cuenta, r, "X", {}, hoy) is not None)
    r.config.unlink()


def probar_api(base: Path):
    print("[6] API local")
    try:
        from fastapi.testclient import TestClient
    except Exception as e:  # httpx es parte de las dependencias de las pruebas
        print(f"  (se omite: {e})")
        return
    import servidor
    rutas = armar(base / "api")
    panel = n.Panel(rutas, reloj=lambda: datetime(2026, 12, 8, 17, 0))
    web = base / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    servidor.WEB = web
    app = servidor.crear_app(panel)
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    H = {"X-Panel": "1"}
    check("salud", c.get("/api/salud").json()["ok"] is True)
    r0 = c.get("/api/resumen")
    check("resumen sin cuentas cargadas", r0.status_code == 200 and r0.json()["cuentas"] == [] and len(r0.json()["fuentes"]["descubiertos"]) == 3, r0.text[:200])
    check("host ajeno rechazado (DNS rebinding)", c.get("/api/salud", headers={"Host": "evil.example"}).status_code == 403)
    check("host localhost aceptado", c.get("/api/salud", headers={"Host": "localhost:8765"}).status_code == 200)
    check("host parecido pero ajeno rechazado", c.get("/api/salud", headers={"Host": "127.0.0.1.evil.example"}).status_code == 403)
    check("escritura sin encabezado X-Panel rechazada", c.put("/api/cuentas/T50A", json={"tamano": "50K"}).status_code == 403)
    check("borrado sin encabezado X-Panel rechazado", c.delete("/api/cuentas/T50A").status_code == 403)
    p = c.put("/api/cuentas/T50A", json={"tamano": "50K", "bot_desde": "2026-12-07", "dll": 1200}, headers=H)
    check("crear cuenta", p.status_code == 200 and p.json()["alias"] == "T50A" and p.json()["saldo"] == 50094.0, p.text[:300])
    bad = c.put("/api/cuentas/mala%20cuenta", json={}, headers=H)
    check("alias inválido -> 400 con mensaje", bad.status_code == 400 and "alias" in bad.json()["error"].lower(), bad.text)
    check("campo desconocido -> 422", c.put("/api/cuentas/T50A", json={"password": "x"}, headers=H).status_code == 422)
    check("cuenta inexistente -> 404", c.get("/api/cuentas/NADA").status_code == 404)
    k = c.put("/api/cuentas/T50A/cierres/2026-12-08", json={"saldo": 50300}, headers=H)
    check("cargar un cierre", k.status_code == 200 and k.json()["saldo_ultimo_cierre"] == 50300 and k.json()["cierres"][-1]["fuente"] == "manual", k.text[:300])
    check("cierre con fecha inválida -> 400", c.put("/api/cuentas/T50A/cierres/ayer", json={"saldo": 1}, headers=H).status_code == 400)
    d = c.delete("/api/cuentas/T50A/cierres/2026-12-08", headers=H)
    check("quitar un cierre", d.status_code == 200 and d.json()["cierres"] == [])
    check("quitar un cierre ajeno -> 404", c.delete("/api/cuentas/T50A/cierres/2026-12-08", headers=H).status_code == 404)
    res = c.get("/api/resumen").json()
    check("resumen con la cuenta", [x["alias"] for x in res["cuentas"]] == ["T50A"] and len(res["fuentes"]["descubiertos"]) == 2)
    check("resumen: el bot real cuenta solo lo real (2 cerradas de T50A + 1 de T25B)", res["bot_real"]["n"] == 3, str(res["bot_real"]["n"]))
    o = c.get("/api/operaciones", params={"origen": "real"}).json()
    check("operaciones filtradas por origen", all(f["origen"] == "real" for f in o["filas"]) and o["total"] == len(o["filas"]))
    o = c.get("/api/operaciones", params={"cuenta": "T50A", "estado": "cerrada"}).json()
    check("operaciones por cuenta y estado", o["total"] == 3 and o["estadisticas"]["n"] == 3, str(o["total"]))  # 2 reales + 1 de historia
    check("filtro de fecha inválido -> 422", c.get("/api/operaciones", params={"desde": "ayer"}).status_code == 422)
    csvr = c.get("/api/operaciones.csv", params={"cuenta": "T50A", "origen": "real"})
    lineas = csvr.text.strip().split("\n")
    check("CSV de operaciones", csvr.status_code == 200 and lineas[0].startswith("fecha,ts_ny") and len(lineas) == 1 + 4, str(len(lineas)))
    b = c.get("/api/bot").json()
    check("bot: señales, bloqueos y por día", len(b["senales"]) == 2 and len(b["bloqueos"]) == 2 and "real" in b["por_dia"], str([len(b["senales"]), len(b["bloqueos"])]))
    check("bot: la fila abierta figura en curso", any(f["estado"] == "abierta" for f in b["en_curso"]))
    f = c.get("/api/fuentes").json()
    check("fuentes: libro de la guardia sin asignar", f["libros_guardia"][0]["codigo"] == "aaaaaaaa" and not f["libros_guardia"][0]["asignado"])
    check("la API no manda cache", c.get("/api/resumen").headers.get("cache-control") == "no-store")
    check("la página principal se sirve", "<title>x</title>" in c.get("/").text)
    csp = c.get("/").headers.get("content-security-policy", "")
    check("política de contenido: sin recursos externos", "default-src 'self'" in csp and "frame-ancestors 'none'" in csp)
    check("el panel no manda cuentas completas ni claves en el resumen", "password" not in c.get("/api/resumen").text.lower())
    ig = c.post("/api/ignorados/LATIN", headers=H)
    check("ignorar un alias descubierto", ig.status_code == 200 and all(d["alias"] != "LATIN" for d in c.get("/api/fuentes").json()["descubiertos"]))
    check("dejar de ignorar", c.delete("/api/ignorados/LATIN", headers=H).status_code == 200)
    check("borrar la cuenta", c.delete("/api/cuentas/T50A", headers=H).status_code == 200 and c.get("/api/cuentas/T50A").status_code == 404)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    base = Path(tempfile.mkdtemp(prefix="panel_autoprueba_"))
    try:
        print("Autoprueba del panel (datos sintéticos)")
        r = armar(base / "datos_unitarios")
        ops = probar_lectura(r)
        probar_estadisticas()
        probar_limite()
        probar_cuenta(ops)
        probar_config(r)
        probar_api(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if FALLAS:
        print(f"RESULTADO: FALLA ({len(FALLAS)} de {TOTAL}): " + "; ".join(FALLAS))
        return 1
    print(f"RESULTADO: OK ({TOTAL} verificaciones)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
