# -*- coding: utf-8 -*-
"""MNQ AMT / Panel de seguimiento - servidor local.

    python panel\\servidor.py [--puerto 8765] [--abrir]        (o: mnq.ps1 panel)

Backend FastAPI + frontend estático (panel\\web). Escucha SOLO en 127.0.0.1: los datos de las cuentas no salen de esta PC.
Es de solo lectura sobre evidencia\\ y sobre los cierres de la guardia; escribe únicamente panel\\datos\\cuentas.json.
No envía ni cambia órdenes, no habla con NinjaTrader y no lee archivos de conexión.
La documentación automática de la API está en /api/docs.
"""
from __future__ import annotations

import argparse
import mimetypes
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

import nucleo

WEB = Path(__file__).resolve().parent / "web"
# En Windows el registro a veces tiene .js como text/plain y el navegador rechaza los módulos: se fuerza el tipo correcto
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
HOSTS_OK = {"127.0.0.1", "localhost", "[::1]"}


class CuentaIn(BaseModel):
    """Campos de una cuenta. Todos opcionales: solo se cambian los que llegan (null borra el valor, cuando se puede)."""
    model_config = ConfigDict(extra="forbid")
    nombre: str | None = None
    tamano: str | None = None
    fase: str | None = None
    tipo: str | None = None
    saldo_inicial: float | None = None
    objetivo: float | None = None
    mll_monto: float | None = None
    mll_nivel: float | None = None
    mll_nivel_dia: str | None = None
    dll: float | None = None
    consistencia: float | None = None
    usar_bot: bool | None = None
    bot_desde: str | None = None
    guardia: str | None = None
    activa: bool | None = None
    notas: str | None = None


class CierreIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saldo: float


def crear_app(panel: nucleo.Panel) -> FastAPI:
    app = FastAPI(title="MNQ · Seguimiento", version=nucleo.VERSION_PANEL, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    app.state.rutas = panel.rutas

    @app.middleware("http")
    async def proteger(request: Request, call_next):
        # Contra páginas ajenas que le hablen a localhost: Host conocido (anti DNS-rebinding) y un encabezado propio en toda escritura
        # (un navegador no lo puede mandar a otro origen sin un permiso previo que este servidor no da).
        host = (request.headers.get("host") or "").rsplit(":", 1)[0] if not (request.headers.get("host") or "").startswith("[") else "[::1]"
        if host.lower() not in HOSTS_OK:
            return JSONResponse({"error": "Host no permitido"}, status_code=403)
        if request.method not in ("GET", "HEAD") and request.headers.get("x-panel") != "1":
            return JSONResponse({"error": "Falta el encabezado X-Panel"}, status_code=403)
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
        if request.url.path.startswith("/api") and not request.url.path.startswith("/api/docs") and not request.url.path.startswith("/api/openapi"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.exception_handler(nucleo.ErrorPanel)
    async def error_panel(_: Request, exc: nucleo.ErrorPanel):
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.get("/api/salud")
    def salud():
        return {"ok": True, "version": nucleo.VERSION_PANEL}

    @app.get("/api/resumen")
    def resumen():
        return panel.resumen()

    @app.get("/api/bot")
    def bot():
        return panel.bot()

    @app.get("/api/fuentes")
    def fuentes():
        return panel.fuentes()

    @app.get("/api/cuentas/{alias}")
    def cuenta(alias: str):
        v = panel.cuenta(alias)
        if v is None:
            return JSONResponse({"error": "Esa cuenta no está cargada en el panel."}, status_code=404)
        return v

    @app.put("/api/cuentas/{alias}")
    def guardar_cuenta(alias: str, cuerpo: CuentaIn):
        campos = cuerpo.model_dump(exclude_unset=True)
        nucleo.guardar_cuenta(panel.rutas, alias, campos, panel.hoy_ny().date().isoformat())
        return panel.cuenta(alias.strip())

    @app.delete("/api/cuentas/{alias}")
    def borrar_cuenta(alias: str):
        if not nucleo.borrar_cuenta(panel.rutas, alias):
            return JSONResponse({"error": "Esa cuenta no está cargada en el panel."}, status_code=404)
        return {"ok": True}

    @app.put("/api/cuentas/{alias}/cierres/{dia}")
    def poner_cierre(alias: str, dia: str, cuerpo: CierreIn):
        nucleo.poner_cierre(panel.rutas, alias, dia, cuerpo.saldo)
        return panel.cuenta(alias)

    @app.delete("/api/cuentas/{alias}/cierres/{dia}")
    def quitar_cierre(alias: str, dia: str):
        if not nucleo.quitar_cierre(panel.rutas, alias, dia):
            return JSONResponse({"error": "Ese cierre no está cargado a mano (los de la guardia no se borran desde acá)."}, status_code=404)
        return panel.cuenta(alias)

    @app.post("/api/ignorados/{alias}")
    def ignorar(alias: str):
        nucleo.ignorar_alias(panel.rutas, alias, True)
        return {"ok": True}

    @app.delete("/api/ignorados/{alias}")
    def dejar_de_ignorar(alias: str):
        nucleo.ignorar_alias(panel.rutas, alias, False)
        return {"ok": True}

    @app.get("/api/operaciones")
    def operaciones(cuenta: str | None = None, setup: str | None = None, origen: str | None = None, estado: str | None = None,
                    desde: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), hasta: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
                    limite: int = Query(2000, ge=1, le=20000)):
        return panel.operaciones(cuenta, setup, origen, desde, hasta, estado, limite)

    @app.get("/api/operaciones.csv")
    def operaciones_csv(cuenta: str | None = None, setup: str | None = None, origen: str | None = None, estado: str | None = None,
                        desde: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), hasta: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")):
        d = panel.operaciones(cuenta, setup, origen, desde, hasta, estado, 20000)
        return PlainTextResponse(nucleo.csv_operaciones(d["filas"]), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": 'attachment; filename="operaciones_bot.csv"'})

    if WEB.is_dir():
        app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")
    return app


app = crear_app(nucleo.Panel())


def puerto_libre(puerto: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if hasattr(socket, "SO_EXCLUSIVEADDRUSE") else socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", puerto))
            return True
        except OSError:
            return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Panel de seguimiento MNQ (solo local, solo lectura sobre evidencia)")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--abrir", action="store_true", help="abrir el navegador al arrancar")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    r = app.state.rutas
    if not puerto_libre(a.puerto):
        print(f"El puerto {a.puerto} ya está en uso (¿el panel ya está abierto?). Probá: mnq.ps1 panel -Puerto {a.puerto + 1}")
        return 2
    url = f"http://127.0.0.1:{a.puerto}/"
    print(f"Panel MNQ {nucleo.VERSION_PANEL}  ->  {url}   (Ctrl+C para cerrar)")
    print(f"  evidencia: {r.evid}  ({'ok' if r.evid.is_dir() else 'NO existe'})")
    print(f"  guardia  : {r.nt}  ({'ok' if r.nt.is_dir() else 'NO existe'})")
    print(f"  cuentas  : {r.config}")
    print("  solo escucha en esta PC (127.0.0.1); no envía ni cambia órdenes")
    if a.abrir:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host="127.0.0.1", port=a.puerto, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
