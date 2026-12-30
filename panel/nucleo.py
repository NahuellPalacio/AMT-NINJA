# -*- coding: utf-8 -*-
"""MNQ AMT / Panel de seguimiento - núcleo de lectura y cálculo (solo biblioteca estándar).

Qué hace: lee lo que el bot y la guardia ya escriben (evidencia\\bot_h2_*.csv y los cierres de la guardia) y calcula el estado de cada
cuenta con las reglas Lucid Flex de src\\LucidCore.cs.
Qué NO hace: no habla con NinjaTrader, no lee archivos de conexión ni identificadores de cuenta (solo alias), no envía ni cambia órdenes.
Lo único que escribe es panel\\datos\\cuentas.json (cuentas, cierres cargados a mano).

Lo prueba panel\\autoprueba.py con datos SINTÉTICOS (python panel\\autoprueba.py).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VERSION_PANEL = "0.1.0"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_de(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)

try:  # zoneinfo necesita datos de zona horaria: si faltan, el panel muestra solo hora de Nueva York
    from zoneinfo import ZoneInfo
    TZ_NY = ZoneInfo("America/New_York")
    TZ_ART = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:  # pragma: no cover - depende de la máquina
    TZ_NY = TZ_ART = None

# --------------------------------------------------------------------------------------------------------------------
# Reglas Lucid Flex (espejo de LucidRules.Flex en src\LucidCore.cs)
# --------------------------------------------------------------------------------------------------------------------
REGLAS = {
    "25K": dict(inicio=25000.0, mll=1000.0, trail_inicial=26100.0, bloqueado=25100.0, objetivo=1250.0, micros=20, riesgo_plan=125.0),
    "50K": dict(inicio=50000.0, mll=2000.0, trail_inicial=52100.0, bloqueado=50100.0, objetivo=3000.0, micros=40, riesgo_plan=250.0),
}
FACTOR_MARGEN_BOT = 1.2  # el bot solo abre si el margen al límite >= riesgo del plan x 1,2 (BotAccounts.EntryLock)

CUENTAS_SIMULADAS = {"sim101", "playback101"}
ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
HASH_RE = re.compile(r"^[0-9a-f]{8}$")
DIA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ORIGENES = ("real", "ensayo", "sombra", "historia")
ORIGEN_TEXTO = {
    "real": "Tiempo real",
    "ensayo": "Ensayo (Sim101 / Playback)",
    "sombra": "Sombra (el bot solo mira)",
    "historia": "Historia del gráfico",
}

SENAL_TEXTO = {
    "en_curso": "En curso",
    "sin_referencia": "Sin día de referencia",
    "sin_aceptacion": "No hubo aceptación fuera del valor",
    "sin_retroceso_al_borde": "Aceptó pero no volvió al borde",
    "sin_operacion": "Sin operación",
    "operada": "Operada",
    "cancelada": "Orden cancelada",
}


class ErrorPanel(ValueError):
    """Error de validación con un mensaje que se le muestra al usuario tal cual."""


# --------------------------------------------------------------------------------------------------------------------
# Rutas
# --------------------------------------------------------------------------------------------------------------------
def carpeta_documentos() -> Path:
    """Carpeta Documentos del usuario (la que usa NinjaTrader), también si está redirigida."""
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


class Rutas:
    def __init__(self, evid=None, datos=None, nt=None):
        base = Path(__file__).resolve().parent
        self.evid = Path(evid or os.environ.get("MNQ_PANEL_EVID") or base.parent / "evidencia")
        self.datos = Path(datos or os.environ.get("MNQ_PANEL_DATOS") or base / "datos")
        self.nt = Path(nt or os.environ.get("MNQ_NT_DIR") or carpeta_documentos() / "NinjaTrader 8" / "MNQAMT")

    @property
    def config(self) -> Path:
        return self.datos / "cuentas.json"


# --------------------------------------------------------------------------------------------------------------------
# Lectura de CSV con caché por fecha de modificación
# --------------------------------------------------------------------------------------------------------------------
_cache_csv: dict = {}
_cache_lock = threading.Lock()


def leer_csv(path) -> list:
    p = Path(path)
    for intento in range(3):
        try:
            st = p.stat()
            clave = (st.st_mtime_ns, st.st_size)
            with _cache_lock:
                hit = _cache_csv.get(str(p))
            if hit and hit[0] == clave:
                return hit[1]
            raw = p.read_bytes()
            break
        except FileNotFoundError:
            return []
        except OSError:  # el bot lo está reemplazando en este instante
            time.sleep(0.05)
    else:
        with _cache_lock:
            hit = _cache_csv.get(str(p))
        return hit[1] if hit else []
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("cp1252", errors="replace")
    filas = list(csv.DictReader(io.StringIO(txt, newline="")))
    with _cache_lock:
        _cache_csv[str(p)] = (clave, filas)
    return filas


def fnum(s):
    """Número con punto decimal; vacío o inválido -> None."""
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v == v and abs(v) != float("inf") else None


def inum(s):
    v = fnum(s)
    return None if v is None else int(round(v))


# --------------------------------------------------------------------------------------------------------------------
# Hora: el bot escribe hora de Nueva York; el usuario mira la hora de su PC (Buenos Aires)
# --------------------------------------------------------------------------------------------------------------------
def parse_ny(texto):
    """'2026-12-01 09:30:01' o '2026-12-01 09:30' -> datetime ingenuo (hora de Nueva York) o None."""
    if not texto:
        return None
    t = texto.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None


def ny_a_art(dt):
    """Hora ingenua de Nueva York -> hora ingenua de Buenos Aires (None si no hay datos de zona horaria)."""
    if dt is None or TZ_NY is None or TZ_ART is None:
        return None
    return dt.replace(tzinfo=TZ_NY).astimezone(TZ_ART).replace(tzinfo=None)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S") if dt else None


def ahora_ny(ahora_utc=None) -> datetime:
    u = ahora_utc or utcnow()
    if TZ_NY is None:
        return u - timedelta(hours=5)
    return u.replace(tzinfo=timezone.utc).astimezone(TZ_NY).replace(tzinfo=None)


# --------------------------------------------------------------------------------------------------------------------
# Operaciones del bot (evidencia\bot_h2_operaciones_<cuenta>_<contrato>.csv; el bot reescribe el archivo entero en cada cambio)
# --------------------------------------------------------------------------------------------------------------------
_ARCH_OPS = re.compile(r"^bot_h2_operaciones_(.+)_(MNQ_[A-Z]{3}\d{2})\.csv$", re.I)


def origen_de(cuenta: str, modo: str) -> str:
    if (cuenta or "").strip().upper() == "OBSERVAR":
        return "sombra"
    if (modo or "").strip().upper() == "HISTORICO":
        return "historia"
    if (cuenta or "").strip().lower() in CUENTAS_SIMULADAS:
        return "ensayo"
    return "real"


def estado_de(motivo: str, ejecucion: str, salida: str, neto) -> str:
    m = (motivo or "").strip().upper()
    if m == "BLOQUEADA":
        return "bloqueada"
    if m.startswith("CANCELADA"):
        return "cancelada"
    if m == "NO_OPERA_ESTRUCTURA":
        return "sin_operar"
    if m == "CERRADA_MANUAL" and neto is None:
        return "otro"        # bot 0.7.0: el usuario cerró a mano; el bot no ve esa salida (el resultado lo da el saldo de cierre)
    if salida and neto is not None:
        return "cerrada"
    if ejecucion:
        return "abierta"
    if m == "ORDEN_ACTIVA":
        return "pendiente"
    return "otro"


def fila_operacion(r: dict, archivo: str, instrumento: str, n: int):
    cuenta = (r.get("cuenta") or "").strip()
    modo = (r.get("modo") or "").strip()
    neto = fnum(r.get("usd_neto"))
    ejec = (r.get("ejecucion_ny") or "").strip()
    sal = (r.get("salida_ny") or "").strip()
    est = estado_de(r.get("motivo"), ejec, sal, neto)
    dt_ref = parse_ny(sal) if est == "cerrada" else (parse_ny(ejec) or parse_ny(r.get("orden_ny")) or parse_ny(r.get("aceptacion_ny")))
    fecha = (r.get("fecha") or "").strip()
    if dt_ref is None:
        dt_ref = parse_ny(fecha)
    qty = inum(r.get("cantidad_ejecutada")) or inum(r.get("cantidad"))
    res = None
    if est == "cerrada":
        res = "gana" if neto > 0 else ("pierde" if neto < 0 else "plano")
    return {
        "id": f"{archivo}#{n}",
        "archivo": archivo,
        "instrumento": instrumento,
        "cuenta": cuenta,
        "modo": modo,
        "origen": origen_de(cuenta, modo),
        "plan": (r.get("plan") or "").strip(),
        "fecha": fecha,
        "lado": (r.get("lado") or "").strip(),
        "setup": (r.get("setup") or "").strip() or "H2-v1",  # el campo no existía antes del bot 0.3.0: todo era H2
        "plantilla": (r.get("plantilla") or "").strip(),
        "cantidad": qty,
        "aceptacion_ny": (r.get("aceptacion_ny") or "").strip(),
        "ejecucion_ny": ejec,
        "salida_ny": sal,
        "entrada": fnum(r.get("entrada")),
        "stop_inicial": fnum(r.get("stop_inicial")),
        "objetivo": fnum(r.get("objetivo")),
        "ultimo_stop": fnum(r.get("ultimo_stop")),
        "movimientos_stop": inum(r.get("movimientos_stop")),
        "salida": fnum(r.get("salida")),
        "motivo": (r.get("motivo") or "").strip(),
        "ticks": inum(r.get("ticks_por_contrato")),
        "usd_bruto": fnum(r.get("usd_bruto")),
        "comision": fnum(r.get("comision")),
        "usd_neto": neto,
        "estado": est,
        "resultado": res,
        "nota": (r.get("nota") or "").strip(),
        "bot": (r.get("bot") or "").strip(),
        "ts_ny": iso(dt_ref),
        "ts_art": iso(ny_a_art(dt_ref)),
        "_mtime": 0.0,
    }


def cargar_operaciones(rutas: Rutas) -> list:
    """Todas las filas de los bot_h2_operaciones_*.csv, sin duplicados.

    Cada instancia del bot simula también el H2 «solo observa» dentro de su archivo: la misma fila (cuenta OBSERVAR, mismo plan)
    puede estar en varios archivos. Se conserva la del archivo más reciente."""
    por_clave: dict = {}
    if not rutas.evid.is_dir():
        return []
    archivos = []
    for p in rutas.evid.glob("bot_h2_operaciones_*.csv"):
        m = _ARCH_OPS.match(p.name)
        if not m:
            continue
        try:
            archivos.append((p.stat().st_mtime, p, m.group(2)))
        except OSError:
            continue
    for mt, p, inst in sorted(archivos, key=lambda x: x[0]):
        for i, r in enumerate(leer_csv(p), 1):
            f = fila_operacion(r, p.name, inst, i)
            f["_mtime"] = mt
            clave = (f["cuenta"], f["modo"], f["plan"], f["setup"], f["fecha"], f["lado"], f["aceptacion_ny"], f["instrumento"])
            por_clave[clave] = f  # el más reciente pisa al anterior
    filas = list(por_clave.values())
    filas.sort(key=lambda f: (f["ts_ny"] or f["fecha"] or "", f["cuenta"], f["setup"]))
    return filas


def publica(f: dict) -> dict:
    """Fila lista para la API (sin campos internos)."""
    return {k: v for k, v in f.items() if not k.startswith("_")}


# --------------------------------------------------------------------------------------------------------------------
# Estadísticas de una lista de operaciones cerradas
# --------------------------------------------------------------------------------------------------------------------
def estadisticas(filas: list) -> dict:
    cer = sorted((f for f in filas if f["estado"] == "cerrada" and f["usd_neto"] is not None), key=lambda f: f["ts_ny"] or "")
    pnl = [f["usd_neto"] for f in cer]
    gan = [p for p in pnl if p > 0]
    per = [p for p in pnl if p < 0]
    acum = pico = 0.0
    dd = 0.0
    for p in pnl:
        acum += p
        pico = max(pico, acum)
        dd = max(dd, pico - acum)
    racha = 0
    signo = 0
    for p in reversed(pnl):
        s = 1 if p > 0 else (-1 if p < 0 else 0)
        if racha == 0:
            signo = s
            racha = 1
        elif s == signo:
            racha += 1
        else:
            break
    dias = {}
    for f in cer:
        dias[f["fecha"]] = dias.get(f["fecha"], 0.0) + f["usd_neto"]
    n = len(pnl)
    return {
        "n": n,
        "ganadoras": len(gan),
        "perdedoras": len(per),
        "planas": n - len(gan) - len(per),
        "acierto": (len(gan) / n) if n else None,
        "neto": round(sum(pnl), 2),
        "comisiones": round(sum((f["comision"] or 0.0) for f in cer), 2),
        "prom_ganada": (sum(gan) / len(gan)) if gan else None,
        "prom_perdida": (sum(per) / len(per)) if per else None,
        "factor_ganancia": (sum(gan) / -sum(per)) if per else None,
        "esperanza": (sum(pnl) / n) if n else None,
        "mejor": max(pnl) if pnl else None,
        "peor": min(pnl) if pnl else None,
        "caida_max": round(dd, 2),
        "racha": (signo * racha) if n else 0,
        "dias_operados": len(dias),
    }


def por_dia(filas: list) -> list:
    dias: dict = {}
    for f in filas:
        if f["estado"] == "cerrada" and f["usd_neto"] is not None:
            d = dias.setdefault(f["fecha"], {"dia": f["fecha"], "neto": 0.0, "n": 0})
            d["neto"] += f["usd_neto"]
            d["n"] += 1
    return [dict(d, neto=round(d["neto"], 2)) for _, d in sorted(dias.items())]


# --------------------------------------------------------------------------------------------------------------------
# Señales H2 del día (evidencia\bot_h2_senales_<contrato>.csv)
# --------------------------------------------------------------------------------------------------------------------
_ARCH_SEN = re.compile(r"^bot_h2_senales_(MNQ_[A-Z]{3}\d{2})\.csv$", re.I)


def cargar_senales(rutas: Rutas) -> list:
    out = []
    if not rutas.evid.is_dir():
        return out
    for p in rutas.evid.glob("bot_h2_senales_*.csv"):
        m = _ARCH_SEN.match(p.name)
        if not m:
            continue
        try:
            mt = p.stat().st_mtime
        except OSError:
            continue
        for r in leer_csv(p):
            res = (r.get("resultado") or "").strip()
            out.append({
                "fecha": (r.get("fecha") or "").strip(),
                "instrumento": m.group(1),
                "referencia": (r.get("referencia") or "").strip(),
                "resultado": res,
                "texto": SENAL_TEXTO.get(res, res.replace("_", " ") or "-"),
                "lado": (r.get("lado") or "").strip(),
                "u_ticks": fnum(r.get("u_ticks")),
                "vah": fnum(r.get("vah")),
                "val": fnum(r.get("val")),
                "aceptacion_ny": (r.get("aceptacion_ny") or "").strip(),
                "nota": (r.get("nota") or "").strip(),
                "bot": (r.get("indicador") or "").strip(),
                "_mtime": mt,
            })
    out.sort(key=lambda s: (s["fecha"], s["instrumento"]))
    return out


# --------------------------------------------------------------------------------------------------------------------
# Cierres de la guardia (Documents\NinjaTrader 8\MNQAMT\lucid_cierres_<hash>.csv: día operativo, saldo de cierre)
# --------------------------------------------------------------------------------------------------------------------
_ARCH_GUARDIA = re.compile(r"^lucid_cierres_([0-9a-f]{8})\.csv$", re.I)


def cargar_libros_guardia(rutas: Rutas) -> dict:
    """{hash: {dia: saldo}}. El hash identifica la cuenta dentro de NinjaTrader pero NO es su identificador: el panel nunca lo muestra
    como cuenta, solo lo deja asignar a un alias que el usuario elige."""
    libros = {}
    if not rutas.nt.is_dir():
        return libros
    for p in rutas.nt.glob("lucid_cierres_*.csv"):
        m = _ARCH_GUARDIA.match(p.name)
        if not m:
            continue
        cierres = {}
        for r in leer_csv(p):
            d = (r.get("dia_operativo") or "").strip()
            v = fnum(r.get("saldo_cierre"))
            if DIA_RE.match(d) and v is not None:
                cierres[d] = v
        try:
            mt = p.stat().st_mtime
        except OSError:
            mt = 0.0
        libros[m.group(1).lower()] = {"cierres": cierres, "mtime": mt, "archivo": p.name}
    return libros


# --------------------------------------------------------------------------------------------------------------------
# Configuración de cuentas (panel\datos\cuentas.json)
# --------------------------------------------------------------------------------------------------------------------
_lock_cfg = threading.Lock()


def cfg_vacia() -> dict:
    return {"version": 1, "cuentas": {}, "ignorados": []}


def cargar_cfg(rutas: Rutas) -> dict:
    try:
        d = json.loads(rutas.config.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return cfg_vacia()
    except (OSError, ValueError) as e:
        raise ErrorPanel(f"No se pudo leer {rutas.config.name}: {e}. Revisalo o borralo (se vuelve a crear vacío).")
    if not isinstance(d, dict):
        raise ErrorPanel(f"{rutas.config.name} no tiene el formato esperado.")
    d.setdefault("version", 1)
    d.setdefault("cuentas", {})
    d.setdefault("ignorados", [])
    return d


def guardar_cfg(rutas: Rutas, cfg: dict) -> None:
    rutas.datos.mkdir(parents=True, exist_ok=True)
    tmp = rutas.config.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, rutas.config)


def _num(valor, nombre, minimo=None, maximo=None, permitir_nulo=True):
    if valor is None or valor == "":
        if permitir_nulo:
            return None
        raise ErrorPanel(f"Falta {nombre}.")
    if isinstance(valor, bool):
        raise ErrorPanel(f"{nombre} tiene que ser un número.")
    try:
        v = float(str(valor).replace(",", ".")) if isinstance(valor, str) else float(valor)
    except (TypeError, ValueError):
        raise ErrorPanel(f"{nombre} tiene que ser un número.")
    if v != v or abs(v) == float("inf"):
        raise ErrorPanel(f"{nombre} tiene que ser un número.")
    if minimo is not None and v < minimo:
        raise ErrorPanel(f"{nombre} no puede ser menor que {minimo:g}.")
    if maximo is not None and v > maximo:
        raise ErrorPanel(f"{nombre} no puede ser mayor que {maximo:g}.")
    return v


def _dia(valor, nombre, permitir_nulo=True):
    if valor in (None, ""):
        if permitir_nulo:
            return None
        raise ErrorPanel(f"Falta {nombre}.")
    s = str(valor).strip()
    if not DIA_RE.match(s):
        raise ErrorPanel(f"{nombre} tiene que ser una fecha AAAA-MM-DD.")
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise ErrorPanel(f"{nombre} no es una fecha válida.")
    return s


def validar_alias(alias: str) -> str:
    a = (alias or "").strip()
    if not ALIAS_RE.match(a):
        raise ErrorPanel("El alias admite letras, números, guion y guion bajo (hasta 32, empieza con letra o número).")
    if a.upper() == "OBSERVAR":
        raise ErrorPanel("«OBSERVAR» es una palabra reservada del bot.")
    return a


def tamano_por_defecto(alias: str, plan: str = "") -> str:
    a = (alias or "").upper()
    if "25K" in a:
        return "25K"
    if "50K" in a:
        return "50K"
    return "25K" if plan.strip() in ("125/175", "125/1000") else "50K"   # 125/1000: la LucidPro 25K (bot 0.10.0)


def normalizar_cuenta(campos: dict, previo: dict | None, alias: str, hoy: str) -> dict:
    """Valida y completa una cuenta. `campos` pisa a `previo`; lo que falta toma el valor por defecto del tamaño."""
    c = dict(previo or {})
    c.update({k: v for k, v in (campos or {}).items() if k != "cierres_manuales"})
    tam = str(c.get("tamano") or tamano_por_defecto(alias)).upper()
    if tam not in REGLAS:
        raise ErrorPanel("El tamaño de la cuenta tiene que ser 25K o 50K.")
    fase = c.get("fase") or "evaluacion"
    if fase not in ("evaluacion", "fondeada"):
        raise ErrorPanel("La fase tiene que ser evaluación o fondeada.")
    tipo = c.get("tipo") or "real"
    if tipo not in ("real", "simulada"):
        raise ErrorPanel("El tipo tiene que ser real o simulada.")
    r = REGLAS[tam]
    objetivo = _num(c.get("objetivo"), "El objetivo", 0, 1e6)
    if fase == "fondeada":
        objetivo = None
    elif objetivo is None:
        objetivo = r["objetivo"]
    guardia = c.get("guardia")
    if guardia in (None, ""):
        guardia = None
    else:
        guardia = str(guardia).strip().lower()
        if not HASH_RE.match(guardia):
            raise ErrorPanel("El código de la guardia son 8 caracteres hexadecimales.")
    nivel = _num(c.get("mll_nivel"), "El nivel del límite (MLL)", 0, 1e6)
    out = {
        "nombre": str(c.get("nombre") or "").strip()[:40],
        "tamano": tam,
        "fase": fase,
        "tipo": tipo,
        "saldo_inicial": _num(c.get("saldo_inicial") if c.get("saldo_inicial") not in (None, "") else r["inicio"], "El saldo inicial", 1000, 1e6, False),
        "objetivo": objetivo,
        "mll_monto": _num(c.get("mll_monto") if c.get("mll_monto") not in (None, "") else r["mll"], "El monto del límite (MLL)", 1, 1e6, False),
        "mll_nivel": nivel,
        "mll_nivel_dia": _dia(c.get("mll_nivel_dia"), "El día del nivel del límite") or (hoy if nivel is not None else None),
        "dll": _num(c.get("dll"), "El límite diario (DLL)", 0, 1e6),
        "consistencia": _num(c.get("consistencia") if c.get("consistencia") not in (None, "") else 50, "La consistencia", 0, 100, False),
        "usar_bot": bool(c.get("usar_bot", True)),
        "bot_desde": _dia(c.get("bot_desde"), "La fecha desde la que cuenta el bot") or hoy,
        "guardia": guardia,
        "activa": bool(c.get("activa", True)),
        "notas": str(c.get("notas") or "").strip()[:200],
        "alta": c.get("alta") or hoy,
        "cierres_manuales": dict((previo or {}).get("cierres_manuales") or {}),
    }
    if "cierres_manuales" in (campos or {}):
        out["cierres_manuales"] = validar_cierres(campos["cierres_manuales"])
    return out


def validar_cierres(d) -> dict:
    if not isinstance(d, dict):
        raise ErrorPanel("Los cierres tienen que ser un diccionario fecha -> saldo.")
    out = {}
    for k, v in d.items():
        out[_dia(k, "La fecha del cierre", False)] = _num(v, "El saldo de cierre", 0, 1e7, False)
    return out


def guardar_cuenta(rutas: Rutas, alias: str, campos: dict, hoy: str) -> dict:
    alias = validar_alias(alias)
    with _lock_cfg:
        cfg = cargar_cfg(rutas)
        previo = cfg["cuentas"].get(alias)
        cfg["cuentas"][alias] = normalizar_cuenta(campos, previo, alias, hoy)
        if alias in cfg["ignorados"]:
            cfg["ignorados"].remove(alias)
        guardar_cfg(rutas, cfg)
        return cfg["cuentas"][alias]


def borrar_cuenta(rutas: Rutas, alias: str) -> bool:
    with _lock_cfg:
        cfg = cargar_cfg(rutas)
        if alias not in cfg["cuentas"]:
            return False
        del cfg["cuentas"][alias]
        guardar_cfg(rutas, cfg)
        return True


def ignorar_alias(rutas: Rutas, alias: str, ignorar: bool) -> None:
    alias = validar_alias(alias)
    with _lock_cfg:
        cfg = cargar_cfg(rutas)
        if ignorar and alias not in cfg["ignorados"]:
            cfg["ignorados"].append(alias)
        if not ignorar and alias in cfg["ignorados"]:
            cfg["ignorados"].remove(alias)
        guardar_cfg(rutas, cfg)


def poner_cierre(rutas: Rutas, alias: str, dia: str, saldo) -> None:
    dia = _dia(dia, "La fecha del cierre", False)
    saldo = _num(saldo, "El saldo de cierre", 0, 1e7, False)
    with _lock_cfg:
        cfg = cargar_cfg(rutas)
        if alias not in cfg["cuentas"]:
            raise ErrorPanel("Esa cuenta no está cargada en el panel.")
        cfg["cuentas"][alias].setdefault("cierres_manuales", {})[dia] = saldo
        guardar_cfg(rutas, cfg)


def quitar_cierre(rutas: Rutas, alias: str, dia: str) -> bool:
    dia = _dia(dia, "La fecha del cierre", False)
    with _lock_cfg:
        cfg = cargar_cfg(rutas)
        c = cfg["cuentas"].get(alias)
        if not c or dia not in (c.get("cierres_manuales") or {}):
            return False
        del c["cierres_manuales"][dia]
        guardar_cfg(rutas, cfg)
        return True


# --------------------------------------------------------------------------------------------------------------------
# Reglas de cuenta
# --------------------------------------------------------------------------------------------------------------------
def nivel_mll_por_cierre(r: dict, maximo_cierre: float, mll_monto: float) -> float:
    """Espejo de LucidRules.MllFor: el límite sube con el mayor cierre hasta el techo del arrastre, y ahí queda bloqueado."""
    hi = min(max(maximo_cierre, r["inicio"]), r["trail_inicial"])
    return hi - mll_monto


def mll_efectivo(cfg: dict, cierres: dict):
    """(nivel actual, serie [(día, nivel)], origen, bloqueado). El límite nunca baja: un nivel leído a mano vale hasta que los cierres
    posteriores a esa fecha lo superen."""
    r = REGLAS[cfg["tamano"]]
    monto = cfg["mll_monto"]
    dias = sorted(cierres)
    base = cfg.get("mll_nivel")
    base_dia = cfg.get("mll_nivel_dia")
    serie = []
    if base is None:
        hi = r["inicio"]
        for d in dias:
            hi = max(hi, cierres[d])
            serie.append((d, nivel_mll_por_cierre(r, hi, monto)))
        nivel = nivel_mll_por_cierre(r, hi, monto)
        origen = "calculado con los cierres" if dias else "inicial"
        bloqueado = hi >= r["trail_inicial"]
    else:
        hi_post = None
        nivel = base
        for d in dias:
            if base_dia is None or d > base_dia:
                hi_post = cierres[d] if hi_post is None else max(hi_post, cierres[d])
                nivel = max(base, nivel_mll_por_cierre(r, hi_post, monto))
            serie.append((d, nivel))
        origen = "cargado a mano" + (f" (leído el {dd_mm(base_dia)})" if base_dia else "")
        bloqueado = nivel >= r["bloqueado"] - 1e-9
    return nivel, serie, origen, bloqueado


def ganancias_por_dia(cierres: dict, inicio: float) -> list:
    """[(día, ganancia)]: cada cierre contra el del día hábil anterior; el primero contra el saldo inicial.
    Si falta el cierre de un día hábil intermedio, esa diferencia no se cuenta (igual que ClosingBook.BestDayProfit)."""
    out = []
    prev_dia = None
    prev = None
    for d in sorted(cierres):
        if prev is None:
            out.append((d, cierres[d] - inicio))
        else:
            dd = datetime.strptime(d, "%Y-%m-%d").date()
            p = dd - timedelta(days=1)
            while p.weekday() >= 5:
                p -= timedelta(days=1)
            if prev_dia == p.isoformat():
                out.append((d, cierres[d] - prev))
        prev_dia, prev = d, cierres[d]
    return out


def ultimo_dia_cerrado(ahora_ny_dt: datetime) -> str:
    """Último día hábil cuyo cierre ya debería existir (el día operativo cierra a las 17:00 de Nueva York)."""
    d = ahora_ny_dt.date()
    if d.weekday() >= 5 or ahora_ny_dt.hour < 17:
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def vista_cuenta(alias: str, cfg: dict, cierres: dict, ops: list, hoy_ny: datetime, detalle: bool = False) -> dict:
    """Estado de una cuenta. `cierres` = {día: {"saldo":, "fuente":}}; `ops` = todas las operaciones del bot (se filtran acá)."""
    r = REGLAS[cfg["tamano"]]
    inicio = cfg["saldo_inicial"]
    saldos = {d: v["saldo"] for d, v in cierres.items()}
    dias = sorted(saldos)
    ult_dia = dias[-1] if dias else None
    ult_saldo = saldos[ult_dia] if ult_dia else inicio

    # operaciones del bot que cuentan: tiempo real o ensayo con orden ejecutada y cerrada, de esta cuenta, desde la fecha elegida,
    # y posteriores al último cierre cargado (el cierre ya las incluye)
    propias = [f for f in ops if f["cuenta"].lower() == alias.lower() and f["origen"] in ("real", "ensayo")]
    suman = []
    if cfg.get("usar_bot", True):
        for f in propias:
            if f["estado"] != "cerrada":
                continue
            if cfg.get("bot_desde") and f["fecha"] < cfg["bot_desde"]:
                continue
            if ult_dia and f["fecha"] <= ult_dia:
                continue
            suman.append(f)
    suman.sort(key=lambda f: f["ts_ny"] or "")
    extra = sum(f["usd_neto"] for f in suman)
    saldo = ult_saldo + extra

    nivel, serie_mll, origen_mll, bloqueado = mll_efectivo(cfg, saldos)
    margen = saldo - nivel
    margen_pct = margen / cfg["mll_monto"] if cfg["mll_monto"] else None
    margen_bot = r["riesgo_plan"] * FACTOR_MARGEN_BOT

    gan_dia = ganancias_por_dia(saldos, inicio)
    mejor = max((g for _, g in gan_dia), default=None)
    ganancia = saldo - inicio
    objetivo = cfg.get("objetivo")
    cons_max = (cfg["consistencia"] / 100.0) if cfg.get("consistencia") is not None else None
    cons = None
    cons_ok = None
    if mejor is not None and mejor > 0 and ganancia > 0:
        cons = mejor / ganancia
        cons_ok = (cons <= cons_max + 1e-12) if cons_max else True
    # lo que falta: el objetivo, o la ganancia que hace falta para que el mejor día quede dentro del tope de consistencia
    necesaria = None
    if objetivo is not None:
        necesaria = objetivo
        if mejor is not None and mejor > 0 and cons_max:
            necesaria = max(objetivo, mejor / cons_max)
    falta = None if necesaria is None else max(0.0, necesaria - ganancia)

    # pérdida del día (solo operaciones del bot de hoy: lo manual no se ve acá)
    hoy_s = hoy_ny.date().isoformat()
    pnl_hoy = sum(f["usd_neto"] for f in suman if f["fecha"] == hoy_s)
    dll_margen = None
    if cfg.get("dll"):
        dll_margen = cfg["dll"] - max(0.0, -pnl_hoy)

    llego_al_objetivo = objetivo is not None and ganancia >= objetivo and cfg["fase"] == "evaluacion"
    if saldo <= nivel + 1e-9:
        estado, texto = "quemada", "Por debajo del límite"
    elif llego_al_objetivo and cons_ok is False:
        estado, texto = "atencion", "Falta consistencia"
    elif llego_al_objetivo:
        estado, texto = "pasada", "Objetivo cumplido"
    elif margen_pct is not None and margen_pct < 0.25:
        estado, texto = "critico", "Margen muy bajo"
    elif margen_pct is not None and margen_pct < 0.5:
        estado, texto = "atencion", "Margen a cuidar"
    else:
        estado, texto = "ok", "En orden"

    falta_cierre = None
    if cfg.get("activa", True) and cfg.get("tipo") == "real":
        esperado = ultimo_dia_cerrado(hoy_ny)
        if ult_dia is None or ult_dia < esperado:
            falta_cierre = esperado

    v = {
        "alias": alias,
        "nombre": cfg.get("nombre", ""),
        "tamano": cfg["tamano"],
        "fase": cfg["fase"],
        "tipo": cfg["tipo"],
        "activa": cfg.get("activa", True),
        "saldo_inicial": inicio,
        "saldo": round(saldo, 2),
        "saldo_ultimo_cierre": round(ult_saldo, 2),
        "ultimo_cierre_dia": ult_dia,
        "bot_desde_cierre": round(extra, 2),
        "bot_ops_suman": len(suman),
        "ganancia": round(ganancia, 2),
        "objetivo": objetivo,
        "progreso": (ganancia / objetivo) if objetivo else None,
        "falta": None if falta is None else round(falta, 2),
        "mll_nivel": round(nivel, 2),
        "mll_origen": origen_mll,
        "mll_bloqueado": bloqueado,
        "mll_monto": cfg["mll_monto"],
        "margen": round(margen, 2),
        "margen_pct": margen_pct,
        "margen_minimo_bot": margen_bot,
        "bot_puede_abrir": margen >= margen_bot,
        "dll": cfg.get("dll"),
        "dll_margen": None if dll_margen is None else round(dll_margen, 2),
        "pnl_hoy_bot": round(pnl_hoy, 2),
        "mejor_dia": None if mejor is None else round(mejor, 2),
        "consistencia": cons,
        "consistencia_max": cons_max,
        "consistencia_ok": cons_ok,
        "dias_con_cierre": len(dias),
        "estado": estado,
        "estado_texto": texto,
        "falta_cierre": falta_cierre,
        "guardia": cfg.get("guardia"),
        "usar_bot": cfg.get("usar_bot", True),
        "bot_desde": cfg.get("bot_desde"),
        "alta": cfg.get("alta"),
        "notas": cfg.get("notas", ""),
        "bot": estadisticas(propias),
    }

    # curva de saldo (para el gráfico): inicio, cada cierre y después cada operación del bot
    curva = []
    if dias:
        d0 = (datetime.strptime(dias[0], "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%dT17:00:00")
    else:
        d0 = (cfg.get("bot_desde") or hoy_ny.date().isoformat()) + "T00:00:00"
    curva.append({"t": d0, "saldo": inicio, "tipo": "inicio"})
    for d in dias:
        curva.append({"t": d + "T17:00:00", "saldo": saldos[d], "tipo": "cierre", "fuente": cierres[d]["fuente"]})
    corr = ult_saldo
    for f in suman:
        corr += f["usd_neto"]
        curva.append({"t": f["ts_ny"], "saldo": round(corr, 2), "tipo": "bot", "id": f["id"]})
    v["curva"] = curva
    v["mll_serie"] = [{"t": d + "T17:00:00", "nivel": round(n, 2)} for d, n in serie_mll]
    if detalle:
        v["cierres"] = [{"dia": d, "saldo": saldos[d], "fuente": cierres[d]["fuente"]} for d in dias]
        v["ganancias_dia"] = [{"dia": d, "ganancia": round(g, 2)} for d, g in gan_dia]
        v["operaciones"] = [publica(f) for f in reversed(propias)]
        v["config"] = {k: cfg.get(k) for k in ("nombre", "tamano", "fase", "tipo", "saldo_inicial", "objetivo", "mll_monto", "mll_nivel",
                                              "mll_nivel_dia", "dll", "consistencia", "usar_bot", "bot_desde", "guardia", "activa", "notas")}
    return v


# --------------------------------------------------------------------------------------------------------------------
# Armado de los datos que muestra el panel
# --------------------------------------------------------------------------------------------------------------------
def cierres_de_cuenta(cfg_c: dict, libros: dict) -> dict:
    """{día: {"saldo", "fuente"}}: lo de la guardia y lo cargado a mano (lo manual pisa al automático del mismo día)."""
    out = {}
    g = libros.get(cfg_c.get("guardia") or "")
    if g:
        for d, s in g["cierres"].items():
            out[d] = {"saldo": s, "fuente": "guardia"}
    for d, s in (cfg_c.get("cierres_manuales") or {}).items():
        out[d] = {"saldo": s, "fuente": "manual"}
    return out


def alias_descubiertos(ops: list) -> list:
    """Cuentas que aparecen en los registros del bot y no son OBSERVAR ni Sim101/Playback101."""
    vistos: dict = {}
    for f in ops:
        c = f["cuenta"]
        if not c or c.upper() == "OBSERVAR" or c.lower() in CUENTAS_SIMULADAS:
            continue
        d = vistos.setdefault(c, {"alias": c, "filas": 0, "ultima_fecha": "", "plan": f["plan"], "tamano": tamano_por_defecto(c, f["plan"])})
        d["filas"] += 1
        if f["fecha"] >= d["ultima_fecha"]:
            d["ultima_fecha"] = f["fecha"]
            d["plan"] = f["plan"]
            d["tamano"] = tamano_por_defecto(c, f["plan"])
    return sorted(vistos.values(), key=lambda d: d["alias"])


def vista_bot(ops: list, senales: list, ahora_utc: datetime) -> dict:
    inst: dict = {}
    for f in ops:
        clave = f["cuenta"] if f["cuenta"].upper() != "OBSERVAR" else "OBSERVAR · " + (f["plan"] or "?")
        d = inst.setdefault(clave, {"nombre": clave, "origen": f["origen"], "filas": 0, "cerradas": 0, "neto": 0.0, "ultima_fecha": "",
                                    "bot": "", "modo": "", "plan": "", "ultimo_estado": "", "ultima_nota": "", "_mt": 0.0, "_ts": ""})
        d["filas"] += 1
        if f["estado"] == "cerrada":
            d["cerradas"] += 1
            d["neto"] += f["usd_neto"]
        if (f["fecha"], f["ts_ny"] or "") >= (d["ultima_fecha"], d["_ts"]):
            d.update(ultima_fecha=f["fecha"], _ts=f["ts_ny"] or "", bot=f["bot"], modo=f["modo"], plan=f["plan"], ultimo_estado=f["estado"],
                     ultimo_motivo=f["motivo"], ultima_nota=f["nota"], origen=f["origen"])
        d["_mt"] = max(d["_mt"], f["_mtime"])
    instancias = []
    for d in inst.values():
        d["neto"] = round(d["neto"], 2)
        mt = d.pop("_mt")
        d["ultima_modificacion"] = (utc_de(mt).isoformat() + "Z") if mt else None
        d.pop("_ts", None)
        instancias.append(d)
    instancias.sort(key=lambda d: (d["origen"] == "sombra", d["nombre"]))

    resumen = []
    claves = sorted({(f["origen"], f["plan"], f["setup"]) for f in ops})
    for o, plan, setup in claves:
        sub = [f for f in ops if f["origen"] == o and f["plan"] == plan and f["setup"] == setup]
        e = estadisticas(sub)
        resumen.append({"origen": o, "plan": plan, "setup": setup, "filas": len(sub), **e})

    sin_cierre = [publica(f) for f in ops if f["estado"] in ("abierta", "pendiente")]
    bloqueos = [publica(f) for f in reversed(ops) if f["estado"] == "bloqueada"][:12]
    ult_sen = senales[-12:][::-1]
    mt_ops = max((f["_mtime"] for f in ops), default=0.0)
    mt_sen = max((s["_mtime"] for s in senales), default=0.0)
    ult = max(mt_ops, mt_sen)
    return {
        "instancias": instancias,
        "resumen": resumen,
        "en_curso": sin_cierre[-12:][::-1],
        "bloqueos": bloqueos,
        "senales": [{k: v for k, v in s.items() if not k.startswith("_")} for s in ult_sen],
        "hoy": ({k: v for k, v in senales[-1].items() if not k.startswith("_")} if senales else None),
        "ultimo_registro": (utc_de(ult).isoformat() + "Z") if ult else None,
        "antiguedad_s": (ahora_utc - utc_de(ult)).total_seconds() if ult else None,
        # por origen Y por plan: la misma señal simulada existe con cada plan (125/175 y 250/350) y sumarlas duplicaría el resultado
        "por_dia": {o: {plan: por_dia([f for f in ops if f["origen"] == o and f["plan"] == plan])
                        for plan in sorted({f["plan"] for f in ops if f["origen"] == o})} for o in ORIGENES},
    }


def nt_abierto() -> bool | None:
    """¿Está corriendo NinjaTrader? Solo mira si existe el proceso (no toca nada de él)."""
    if os.name != "nt":
        return None
    try:
        # tasklist habla en la página de códigos de la consola (en Windows en español no es UTF-8): se lee en bytes
        # y se decodifica tolerando lo que no entienda; solo importa que aparezca el nombre del proceso (ASCII)
        salida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq NinjaTrader.exe", "/NH"], capture_output=True, timeout=5,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return "ninjatrader.exe" in salida.decode("utf-8", errors="replace").lower()
    except Exception:
        return None


_nt_cache = {"t": 0.0, "v": None}


def nt_abierto_cache() -> bool | None:
    if time.time() - _nt_cache["t"] > 15:
        _nt_cache["v"] = nt_abierto()
        _nt_cache["t"] = time.time()
    return _nt_cache["v"]


def fuentes(rutas: Rutas, ops: list, senales: list, libros: dict, cfg: dict, ahora_utc: datetime) -> dict:
    def info(p: Path, filas=None):
        try:
            st = p.stat()
            return {"archivo": p.name, "mtime": utc_de(st.st_mtime).isoformat() + "Z",
                    "antiguedad_s": (ahora_utc - utc_de(st.st_mtime)).total_seconds(), "filas": filas}
        except OSError:
            return {"archivo": p.name, "mtime": None, "antiguedad_s": None, "filas": filas}

    arch_ops = sorted(rutas.evid.glob("bot_h2_operaciones_*.csv")) if rutas.evid.is_dir() else []
    arch_sen = sorted(rutas.evid.glob("bot_h2_senales_*.csv")) if rutas.evid.is_dir() else []
    asignados = {c.get("guardia") for c in cfg["cuentas"].values() if c.get("guardia")}
    return {
        "carpeta_evidencia": str(rutas.evid),
        "carpeta_evidencia_ok": rutas.evid.is_dir(),
        "carpeta_guardia_ok": rutas.nt.is_dir(),
        "operaciones": [info(p, len(leer_csv(p))) for p in arch_ops],
        "senales": [info(p, len(leer_csv(p))) for p in arch_sen],
        "libros_guardia": [{"codigo": h, "dias": len(v["cierres"]), "ultimo_dia": max(v["cierres"]) if v["cierres"] else None,
                            "ultimo_saldo": v["cierres"][max(v["cierres"])] if v["cierres"] else None,
                            "asignado": h in asignados,
                            "alias": next((a for a, c in cfg["cuentas"].items() if c.get("guardia") == h), None),
                            "mtime": utc_de(v["mtime"]).isoformat() + "Z" if v["mtime"] else None} for h, v in sorted(libros.items())],
        "descubiertos": [d for d in alias_descubiertos(ops) if d["alias"] not in cfg["cuentas"] and d["alias"] not in cfg["ignorados"]],
        "ignorados": list(cfg["ignorados"]),
    }


def dd_mm(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}" if d and len(d) >= 10 else (d or "")


def alertas(cuentas: list, bot: dict, fte: dict) -> list:
    out = []
    for c in cuentas:
        if not c["activa"]:
            continue
        if c["estado"] == "quemada":
            out.append({"nivel": "critico", "cuenta": c["alias"], "texto": f"{c['alias']}: el saldo está por debajo del límite (MLL)."})
        elif c["estado"] == "critico":
            out.append({"nivel": "critico", "cuenta": c["alias"], "texto": f"{c['alias']}: el margen al límite es de {c['margen']:.0f} USD."})
        elif c["estado"] == "atencion" and c.get("consistencia_ok") is False:
            out.append({"nivel": "atencion", "cuenta": c["alias"], "texto": f"{c['alias']}: llegó al objetivo pero el mejor día pasa el tope de consistencia."})
        elif c["estado"] == "atencion":
            out.append({"nivel": "atencion", "cuenta": c["alias"], "texto": f"{c['alias']}: margen al límite de {c['margen']:.0f} USD."})
        elif c["estado"] == "pasada":
            out.append({"nivel": "info", "cuenta": c["alias"], "texto": f"{c['alias']}: objetivo cumplido."})
        if c["falta_cierre"]:
            out.append({"nivel": "info", "cuenta": c["alias"], "texto": f"{c['alias']}: falta cargar el cierre del {dd_mm(c['falta_cierre'])}."})
        if c["estado"] in ("ok", "atencion") and not c["bot_puede_abrir"]:
            out.append({"nivel": "atencion", "cuenta": c["alias"],
                        "texto": f"{c['alias']}: el bot no abriría (margen {c['margen']:.0f} < {c['margen_minimo_bot']:.0f} USD)."})
    for b in bot.get("bloqueos", [])[:3]:
        out.append({"nivel": "info", "cuenta": b["cuenta"], "texto": f"Bot bloqueado en {b['cuenta']} ({dd_mm(b['fecha'])}): {b['nota'] or 'sin detalle'}"})
    if fte["descubiertos"]:
        out.append({"nivel": "info", "cuenta": None, "texto": f"El bot escribió datos de {len(fte['descubiertos'])} cuenta(s) que todavía no cargaste en el panel."})
    orden = {"critico": 0, "atencion": 1, "info": 2}
    out.sort(key=lambda a: orden[a["nivel"]])
    return out


class Panel:
    """Une rutas, configuración y cálculos. Una instancia por servidor."""

    def __init__(self, rutas: Rutas | None = None, reloj=None):
        self.rutas = rutas or Rutas()
        self._reloj = reloj or utcnow

    def ahora_utc(self) -> datetime:
        return self._reloj()

    def hoy_ny(self) -> datetime:
        return ahora_ny(self.ahora_utc())

    def _base(self):
        cfg = cargar_cfg(self.rutas)
        ops = cargar_operaciones(self.rutas)
        sen = cargar_senales(self.rutas)
        libros = cargar_libros_guardia(self.rutas)
        return cfg, ops, sen, libros

    def cuentas(self, cfg=None, ops=None, libros=None, detalle=False) -> list:
        if cfg is None:
            cfg, ops, _, libros = self._base()
        hoy = self.hoy_ny()
        out = []
        for alias, c in sorted(cfg["cuentas"].items()):
            out.append(vista_cuenta(alias, c, cierres_de_cuenta(c, libros), ops, hoy, detalle))
        return out

    def cuenta(self, alias: str) -> dict | None:
        cfg, ops, _, libros = self._base()
        c = cfg["cuentas"].get(alias)
        if c is None:
            return None
        v = vista_cuenta(alias, c, cierres_de_cuenta(c, libros), ops, self.hoy_ny(), True)
        v["guardia_disponible"] = bool(libros.get(c.get("guardia") or ""))
        return v

    def resumen(self) -> dict:
        cfg, ops, sen, libros = self._base()
        ahora = self.ahora_utc()
        cuentas = self.cuentas(cfg, ops, libros)
        bot = vista_bot(ops, sen, ahora)
        fte = fuentes(self.rutas, ops, sen, libros, cfg, ahora)
        reales = [f for f in ops if f["origen"] == "real"]
        return {
            "estado": {
                "ahora": ahora.isoformat() + "Z",
                "ahora_ny": iso(self.hoy_ny()),
                "nt_abierto": nt_abierto_cache(),
                "version": VERSION_PANEL,
                "sintetico": os.environ.get("MNQ_PANEL_SINTETICO") == "1",
                "zona_horaria_ok": TZ_NY is not None,
            },
            "cuentas": cuentas,
            "bot": {k: bot[k] for k in ("instancias", "hoy", "ultimo_registro", "antiguedad_s", "bloqueos")},
            "bot_real": estadisticas(reales),
            "alertas": alertas(cuentas, bot, fte),
            "fuentes": {"descubiertos": fte["descubiertos"], "libros_guardia": fte["libros_guardia"]},
        }

    def bot(self) -> dict:
        _, ops, sen, _ = self._base()
        return vista_bot(ops, sen, self.ahora_utc())

    def fuentes(self) -> dict:
        cfg, ops, sen, libros = self._base()
        return fuentes(self.rutas, ops, sen, libros, cfg, self.ahora_utc())

    def operaciones(self, cuenta=None, setup=None, origen=None, desde=None, hasta=None, estado=None, limite=2000) -> dict:
        _, ops, _, _ = self._base()
        sel = []
        for f in ops:
            if cuenta and f["cuenta"] != cuenta:
                continue
            if setup and f["setup"] != setup:
                continue
            if origen and f["origen"] != origen:
                continue
            if estado and f["estado"] != estado:
                continue
            if desde and f["fecha"] < desde:
                continue
            if hasta and f["fecha"] > hasta:
                continue
            sel.append(f)
        return {
            "total": len(sel),
            "filas": [publica(f) for f in reversed(sel)][:limite],
            "estadisticas": estadisticas(sel),
            "por_dia": por_dia(sel),
            "cuentas": sorted({f["cuenta"] for f in ops}),
            "setups": sorted({f["setup"] for f in ops}),
        }


def csv_operaciones(filas: list) -> str:
    cols = ["fecha", "ts_ny", "ts_art", "cuenta", "origen", "setup", "plan", "plantilla", "cantidad", "lado", "entrada", "salida", "motivo",
            "ticks", "usd_bruto", "comision", "usd_neto", "estado", "instrumento", "nota"]
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for f in filas:
        w.writerow([("" if f.get(c) is None else f.get(c)) for c in cols])
    return buf.getvalue()


if __name__ == "__main__":  # pragma: no cover
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(Panel().resumen(), ensure_ascii=False, indent=2)[:4000])
