# Panel de seguimiento — cuentas y bot

Una página local para ver cómo van tus cuentas y el bot. Solo lee lo que el bot y la guardia ya escriben; **no envía ni cambia órdenes, no habla con NinjaTrader y no lee archivos de conexión.**

## Levantarlo

```
powershell -ExecutionPolicy Bypass -File mnq.ps1 panel
```

Abre `http://127.0.0.1:8765/` en el navegador. Para cerrarlo: `Ctrl+C` en esa ventana. Otro puerto: `mnq.ps1 panel -Puerto 8800`.
Solo escucha en tu PC (`127.0.0.1`): nada sale a la red.

## Primer uso

1. Entrá a **Resumen**. Si el bot ya escribió datos de alguna cuenta, aparecen sus nombres con un botón **Agregar**; si no, **Agregar cuenta**.
2. En el formulario elegí tamaño (25K / 50K), fase y tipo. Lo que dejes vacío toma el valor de la regla Lucid de ese tamaño. Si ya tenés el límite de pérdida actual (por ejemplo 48.997), cargalo en «Nivel actual del límite»: es un **saldo**, no una distancia.
3. «Contar al bot desde»: el bot solo suma al saldo desde esa fecha (por defecto, hoy). Así los ensayos viejos no se mezclan con la cuenta.
4. Cada día cargá el **saldo de cierre** en la cuenta (10 segundos). Si la guardia está en un gráfico de esa cuenta, sus cierres se pueden asignar en **Datos** y se cargan solos.

## Qué muestra

| Pestaña | Para qué |
|---|---|
| Resumen | Alertas, margen más bajo al límite, una tarjeta por cuenta (saldo, objetivo, margen) y las últimas operaciones |
| Cuentas | Una cuenta: saldo, objetivo, límite (MLL), consistencia, DLL, gráfico, cierres y operaciones del bot |
| Bot | Estado, resultado por día, resultados por origen, instancias, señales H2 y por qué no abrió |
| Operaciones | Todas las filas del bot con filtros y descarga a CSV |
| Datos | Qué archivos lee, cierres de la guardia y qué ve y qué no ve el panel |

**Origen de cada operación:** *Real* (orden en una cuenta), *Ensayo* (Sim101 / Playback), *Sombra* (el bot solo mira) e *Historia* (días que el gráfico reprocesó al cargar). Solo las de origen *Real* o *Ensayo*, cerradas y de la cuenta, suman al saldo estimado.

## Qué NO ve

- Lo que operás a mano (Chart Trader) no llega solo: se refleja cuando cargás el saldo de cierre.
- El límite del día (DLL) solo cuenta lo que hizo el bot.
- Las horas se muestran en Buenos Aires; el bot trabaja en hora de Nueva York (pasá el mouse sobre una fila para verla).

## Archivos

- `servidor.py`: backend (FastAPI). La documentación de la API está en `http://127.0.0.1:8765/api/docs`.
- `nucleo.py`: lectura de los CSV y cálculo de las cuentas (reglas de `src\LucidCore.cs`).
- `web\`: la página (HTML, CSS y JavaScript propios, sin librerías externas ni internet).
- `datos\cuentas.json`: tus cuentas y cierres cargados (se crea al guardar la primera). Es privado: no se comparte.
- `autoprueba.py`: pruebas con datos sintéticos (`python panel\autoprueba.py`; también las corre `mnq.ps1 probar`).

Dependencias (gratuitas, ya instaladas): `pip install -r panel\requirements.txt`.
