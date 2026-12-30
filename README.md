# MNQ AMT / Order Flow — NinjaTrader 8 · observador + Fase A (niveles) + Fase B (hipótesis medida) + Lucid (ATM y guardián)

**`MNQAbsorcion` 0.1.1 y `MNQImbalance` 0.2.2-exp.4 (23/12/2026, ~10:40 ART): construidos, `probar` TODO OK a las 10:34 (precompilación 330 archivos, 0 errores); INSTALADOS a las 10:39:48 con el OK del usuario («dale instalá que le meto el f5»), con NinjaTrader CERRADO: falta compilar con F5 en NinjaScript Editor al abrirlo (la DLL sigue siendo la del 22/12 22:32:01) y antes de encender los bots. Solo se copiaron `MNQAbsorcion.cs` y `MNQImbalance.cs` (respaldo en `backups\20261223_103948-instalar`). Solo dibujo y tamaño de vela; ninguna regla medida cambia y nada de esto es una ventaja.** Pedidos del usuario: «bueno pero dejemos bien marcadas el punto de absorsion!», «lo que si me gustaria ver es el tema de imbalance» y «pasa que el imbalance lo tenemos en 30seg y nosotros operamos en 1min siempre». **Absorción 0.1.1** (`src\MNQAbsorcion.cs`, el núcleo no cambia): triángulo grande (propiedad nueva «Tamaño del triángulo», de fábrica Large) y una línea horizontal en el precio exacto de la absorción (el extremo de la vela), desde esa vela y 15 minutos hacia la derecha (propiedad nueva «Línea en el precio de la absorción (minutos)», 0 = sin línea); con la opción de ver las de fuera de nivel, esas van en gris y con línea fina. **Imbalance 0.2.2-exp.4** (`src\MNQImbalance.cs`; `src\ImbalanceCore.cs` no cambia): el indicador admite velas de 60 s además de 15 y 30, y de fábrica pasa a 60 s con razón 3 (antes 30 s y razón 5). El título del panel dice el tamaño de vela («Imbalance 1 min»). Cada configuración tiene su propia huella y sus propios archivos de registro. Contraste en `..\investigacion\imbalance-1min\` (arnés de `orderflow\fase2\nt` importado sin modificarlo; `ImbalanceCheck60.cs` = el mismo `ImbalanceCheck.cs` con tres configuraciones más): C# = Python (`imb_nucleo.py`) en 115 sesiones de desarrollo × 4 configuraciones (460 de 460), 60 sesiones sintéticas (240 de 240) y 5 flujos continuos de dos días con el conductor de sesiones y el calendario del indicador (120 de 120) (`resultados\imb_contraste_60.txt`, sha256 `3fdfee57130372e90bc00750823179d657abd9ea3de5de4d36190c4a71f78096`). Cantidad de zonas en esas 115 sesiones (solo cuenta, sin mirar qué pasa después): 30 s y razón 5 (la de la investigación) 812, mediana 6 por sesión; 30 s y razón 3, 3.594, mediana 30; 60 s y razón 5, 127, mediana 1 y 41 sesiones sin ninguna; 60 s y razón 3, 904, mediana 8, ninguna sesión sin zonas. La razón 3 de fábrica se eligió solo por esa cantidad y porque es la razón que ya marca la huella (`MNQFootprint`). **No medido:** si las zonas de 60 s anticipan algo (`FLUJO-v1` midió las de 30 s y razón 5: nacer la zona +0,006 R en 559, primer toque −0,131 R en 62; sin ventaja). **No verificado:** nada de esto dentro de NinjaTrader (el dibujo de la línea y del triángulo grande, el indicador de imbalance con 60 s en vivo). MNQImbalance no está en ninguna gráfica desde el 17/12 (último `_estado.txt`). **Dentro de NinjaTrader (23/12 10:48):** el usuario compiló (DLL 10:44) y agregó MNQImbalance; estados sin error: absorción 0.1.1 y imbalance 0.2.2-exp.4 con `P60|r3` (huella `650579e2b65139d1`); zonas de 60 s el 22/12: 6 (3 compradoras y 3 vendedoras); el 18/12 2 y el 21/12 5. El usuario: «las franjas de imbalance casi no se ven, hacelas más visibles» → **`MNQImbalance` 0.2.3-exp.5 (solo dibujo), `probar` TODO OK a las 10:57, INSTALADO a las 11:01:29 con el OK del usuario y COMPILADO por NinjaTrader solo a las 11:01:40 (la DLL contiene `0.2.3-exp.5` y `MinZonePixels`); el dibujo todavía no lo confirmó nadie:** alto mínimo de la franja en pantalla (propiedad nueva «Alto mínimo de la franja (píxeles)», 10 de fábrica; antes 2), verde más claro y contorno de 1,5 px. El alto dibujado no es la franja de precios (3 precios, medio punto). Antes: el usuario abre NinjaTrader, compila con F5 en NinjaScript Editor, enciende los bots y agrega MNQImbalance a la gráfica de 1 minuto; después leer `absorcion_grafica_*_estado.txt` (versión 0.1.1, `error=`) e `imbalance_MNQ_MAR27_<huella>_estado.txt` (versión 0.2.2-exp.4, configuración P60 y r3, `error=`).

**Indicador `MNQAbsorcion` 0.1.0 (22/12/2026): construido y probado fuera de NinjaTrader (`probar` TODO OK, 21:43 ART); INSTALADO a las 22:30:24 con el OK del usuario («dale instalá que le meto el f5») y COMPILADO por NinjaTrader solo a las 22:30:41 (el editor estaba abierto; la DLL contiene `MNQAbsorcion`, `ABS-v1` y `absorcion_grafica_`). Solo se copiaron los dos archivos nuevos; el resto ya era igual. El usuario lo agregó a la gráfica de 1 minuto de MNQ MAR27 a las 22:33. **Dentro de NinjaTrader (22:36):** `mnq.ps1 absorcion` → el registro de la gráfica contra los ticks del disco, 10,17 M de ticks del 16/12 al 22/12: 32 absorciones = 32, todos los campos iguales, 0 diferencias (`evidencia\absorcion_contraste_grafica_MNQ_MAR27.txt`); estado sin error; 17/12 no evaluable (primer día cargado), 18, 21 y 22/12 evaluables; 3 en un nivel y 3 marcas dibujadas (18/12 13:36 y 16:59 vendedoras en el máximo del día, 21/12 17:02 compradora en el VWAP, hora de la gráfica); el 22/12 hubo 9 absorciones y ninguna en un nivel. El dibujo en sí (que el triángulo se vea en la vela correcta) todavía no lo confirmó nadie. Solo visual: marca con un triángulo la vela de 1 minuto con absorción en un nivel. NO es una ventaja: es la señal de `FLUJO-v1`, que no se confirmó (−0,099 R en 108 sesiones nuevas). Sin órdenes, sin cuentas, sin alertas y sin parámetros de la regla.** Pedido del usuario: «okey bien y esto lo podemos implementar?»; le recomendé no operarla ni ponerla en el bot y ofrecí solo el indicador visual; respondió «dale, armá el indicador solo visual». Regla `ABS-v1` = la señal «A en un nivel» de la ficha congelada `..\investigacion\flujo-manual\01-ficha-FLUJO-v1.md`, sin cambios: velas de 1 minuto de reloj desde las 09:30 ET armadas con los ticks de la sesión regular (no dependen de las velas de la gráfica); la vela cierra entre 09:51 y 15:30 con 20 velas con datos antes; mínimo por debajo del de las 10 velas anteriores; rango de 12 ticks o más; cierre en la mitad de arriba; venta neta agresiva en el tercio de abajo ≥ max(2 × mediana de |delta| de las 20 velas anteriores, 30 contratos); espejo para la vendedora; lado inferido por la cotización. «En un nivel»: el extremo a 0,5 U o menos del máximo, mínimo, VAH, VAL o POC de la sesión regular del día hábil anterior, del máximo o mínimo de la noche, del máximo o mínimo del día antes de la vela o del VWAP de la sesión regular antes de la vela (U = mediana del rango de 1 minuto de la sesión regular anterior). Archivos: `src\AbsorcionCore.cs` (núcleo puro), `src\MNQAbsorcion.cs` (serie secundaria de 1 tick; triángulo amarillo hacia arriba debajo del mínimo en la compradora y hacia abajo encima del máximo en la vendedora; sin texto en Compacto salvo el aviso de que faltan los niveles de ayer; opción para ver en gris las que no están en un nivel, apagada de fábrica; registro `evidencia\absorcion_grafica_<instrumento>.csv` y `_estado.txt`), `tools\AbsorcionCheck.cs` (54 pruebas internas y modo `ticks`), `tools\absorcion.py` (referencia independiente en Python: autoprueba 17, generador sintético, cruce, exportador de ticks del disco, contraste con el estudio y con el registro de la gráfica), `mnq.ps1` (los dos archivos en la lista de instalación, comando `absorcion` y paso `[3ag]` de `probar`). **Verificado:** `probar` TODO OK a las 21:43 (precompilación externa 330 archivos, 0 errores; control estático de órdenes y cuentas OK). C# = Python en un archivo sintético de 100.499 ticks (verano e invierno de Nueva York, fin de semana, feriado, media sesión, primer día cortado, horas que retroceden): 88 señales × 15 campos y 11 días × 19 campos iguales, también con el archivo cortado en plena sesión; control negativo detectado. Con ticks reales del disco de NinjaTrader (solo lectura), tres semanas: MNQ 03-26 12–16/01/2026 (9,05 M de ticks), MNQ 06-26 13–17/04/2026 (8,67 M) y MNQ 12-26 19–23/10/2026 (15,79 M): C# = Python en todas las señales y en los niveles de cada día, y contra las señales del estudio `FLUJO-v1` 39 de 39, 19 de 19 (todas las absorciones, con su marca de nivel) y 10 de 10 (las que están en un nivel): `evidencia\absorcion_nucleo_*.txt` y `absorcion_estudio_*.txt`. **No verificado:** todo lo que pasa dentro de NinjaTrader: que compile con F5 (la precompilación externa no es lo mismo), que el triángulo caiga en la vela correcta, el costo de otra serie de ticks en la gráfica y el comportamiento en vivo; el lado agresor real (es inferido); qué carga NinjaTrader antes de un rollover con la política de unión de contratos. Diferencias con el estudio: (a) el estudio tomó los niveles de ayer de `historia_niveles.csv` y el indicador los calcula con los ticks cargados (iguales en las 15 sesiones contrastadas); (b) si la sesión regular del día hábil anterior no está cargada o está incompleta (empieza después de las 09:35 o termina antes de las 15:55), ese día no marca nada y lo avisa: hacen falta al menos 2 días en la gráfica; (c) en el estudio, si una hora de la noche no se podía leer del disco se perdía toda la noche hasta las 08:30 (pasa el 12/01/2026, sin cambiar ninguna marca); el indicador usa lo que NinjaTrader cargue. **Lo que sigue:** el usuario agrega MNQAbsorcion a la gráfica de 1 minuto con 5 días cargados y vuelve a encender las estrategias que la compilación haya apagado; después leer `evidencia\absorcion_grafica_*_estado.txt` (primero `error=`) y correr `mnq.ps1 absorcion`.

**Absorción e imbalance apilado `FLUJO-v1` (22/12/2026): NO SE CONFIRMA. El descubrimiento de las 10:42 ART dio CANDIDATA «absorción en un nivel» (+0,195 R en 211 entradas); la confirmación de las 15:37, única corrida sobre MNQ 09-26 y 12-26, dio −0,099 R en 174 entradas (objetivo 40 %, sin ventaja 42 %; remuestreo 0,870). Ninguna de las cinco lecturas es una ventaja; la reserva queda gastada; el bot no cambia. ZIP `C:\Users\Asus\Desktop\MNQ-FLUJO-v1-evidencia-2026-12-22.zip` (24 archivos, sha256 `5c71d8928cb94ae7649d93acd5ba6143f22f40192c97e3a066197e31d89baef9`).** Pedido del usuario: «okey entonces no tenemos ventaja operativa con delta y con order flow», «dale, armá la ficha de imbalance apilado y absorción», «dale congelala así y corre el descubrimiento» y, para la reserva, «dame corre la confirmación». Es para operar a mano. En `..\investigacion\flujo-manual\`: `00-reglas-para-contar.md` (firmadas antes de contar), `flujo_frecuencias.py` (solo cuenta señales), ficha congelada 10:36:32 antes del código de resultados (`01-ficha-FLUJO-v1.md`, sha256 `895b154e…45a5`), `flujo.py` (autoprueba 52 ok; sha256 `7341731f…43cc` registrado antes de correr), `flujo_comprobacion.py`, `flujo_truncado.py`, `02-resultados-FLUJO-v1.md` (descubrimiento), `flujo_comprobacion_reserva.py`, `flujo_comprobacion_reserva_total.py`, `03-confirmacion-FLUJO-v1.md` (confirmación y cierre), `pagina\index.html` (copia de la página del plan), `registro_huellas.txt`. Datos: ticks del disco de NinjaTrader con lado agresor inferido por cotización; 115 sesiones de desarrollo (10/12/2025 a 11/06/2026; MNQ 12-25, 03-26 y 06-26). Señales: A = absorción en la vela de 1 minuto (mínimo nuevo de 10 velas, venta neta en el tercio de abajo de 2 veces el delta típico o más, cierre en la mitad de arriba); I1 = nace una zona de MNQImbalance (IMB-v0.2.1); I2 = primer toque de una zona activa a los 60 s o más. Cada una en cualquier lado y «en un nivel» (a 0,5 U de máximo, mínimo, VAH, VAL o POC de ayer, máximo o mínimo de la noche o del día, o VWAP). Operación: entrada 2 s después de la señal con 1 tick en contra; stop detrás de la estructura con piso de 12,5 puntos; objetivo 1,4 veces el stop, contado solo si se pasa por 1 tick; salida 15:55; una posición a la vez; tick por tick; 3 ticks de costo. Candidata = 100 entradas o más, media > 0 y remuestreo por días ≤ 5 %. **Descubrimiento:** A en un nivel 211 entradas, objetivo 52 % (sin ventaja 42 %), **+0,195 R**, remuestreo 0,006 → cumple. A en cualquier lado 554, +0,005 R. I1 en un nivel 212, +0,039 R (remuestreo 0,349). I1 en cualquier lado 559, +0,006 R. I2 62 entradas, −0,131 R (en 124 de 194 señales el precio ya había pasado la zona en los 2 s). Reparos: se midieron cinco lecturas; febrero de 2026 aporta 18,2 de los 41,1 R (sin febrero, +0,124 R en 185); es la muestra que eligió la regla. Controles: señales idénticas al conteo previo (1.595); tres días enteros rehechos con otro programa, 72 filas iguales; prueba de truncado, 30 cortes idénticos y fuga plantada detectada; revisión del código por un agente aparte antes de tocar la reserva: no encontró nada que pueda inflar el resultado. **Confirmación (15:37:12 a 15:47:06, con el inicio anotado en el registro antes de lanzarla y `flujo.py` sin cambios):** 108 sesiones (15/06/2026 a 04/12/2026), ninguna afuera; 181 señales, 174 entradas; objetivo 40 %, stop 60 %; **−0,099 R** (sin costo −0,049 R), total −17,3 R; remuestreo 0,870 (tope 0,05) → no cumple. Compras 81 entradas −0,160 R, ventas 93 −0,047 R; MNQ 09-26 101 −0,102 R, MNQ 12-26 73 −0,096 R; de agosto a noviembre todos los meses negativos. Comprobación independiente: tres días fijados de antemano, 4 filas iguales; después las 108 sesiones enteras con otro programa (escrito tras ver el resultado), 181 filas iguales, 0 diferencias, las mismas 174 entradas y −0,099 R. **No verificado:** el lado agresor real (es inferido) y la ejecución a mano a los 2 segundos. No se prueban variantes sobre estas 223 sesiones; una idea nueva de flujo necesita ticks nuevos y su ficha congelada antes. Páginas actualizadas: «Check de operativa manual» (aviso y filas Absorción e Imbalance apilado; fuente en `..\investigacion\check-manual\pagina\index.html`) y «Plan de ejecución E2S» (fila «No se confirma» y pie).

**Check de operativa manual, borrador v0 (22/12/2026, ~01:00 ART): página con el check previo a cada entrada a mano y el registro de cada operación. No es una ventaja medida; no toca el bot ni NinjaTrader.** Pedido del usuario después de CRT-v1: «nosotros tomamos operativas en 1 min, tal vez absorción, order flow, imbalances, ahí estaría genial armar una check para operativas manuales». Fuente en `..\investigacion\check-manual\pagina\` (`index.html`, `logica.js`, `app.js`); página privada del usuario en claude.ai. Bloques: contexto del día (se anota, no decide), la operación (apodo de la cuenta, plantilla Only, lado, ruptura o rechazo), permiso (horario 09:30–15:30 de Nueva York y menos de 2 operaciones por día y por cuenta, que marca la página sola; margen mayor que 1,2 veces el stop y plantilla fija, que marca el usuario), lugar, order flow (absorción, imbalance apilado, delta a favor: al menos una), vela de entrada y riesgo. «Entré» anota la operación con las casillas tal como estaban antes del desenlace; si se entra sin cumplir queda «fuera del check». Al cerrar: objetivo +1,4 R, stop −1 R, cierre a mano según los USD, y si se movió el stop. El detalle por casilla se abre recién con 30 operaciones cerradas. Las definiciones de absorción, imbalance, delta y vela, el tope de 2 por día y «al menos una lectura» son propuestas mías a confirmar por el usuario. Probado: `prueba_logica.js` 43 ok; `prueba_pagina.js` (Chrome sin ventana, reloj fijo, datos sintéticos) 26 ok sin base y 27 ok con una base simulada. **No verificado:** el guardado en la base real desde el navegador del usuario; nadie la usó todavía. Absorción e imbalance siguen sin ninguna medición de resultados.

**Candle Range Theory `CRT-v1` (22/12/2026, corrida de las 00:17 ART): SIN CANDIDATA. Solo el descubrimiento (mayo de 2019 a diciembre de 2024); 2025–2026 no se miró. El bot no cambia.** Pedido del usuario después de E2S-PERSISTE-v1: «entonces no tenemos ventaja estadística, ¿y con CRT?», «dale, armá la ficha de CRT con los valores más comunes» y «dale, congelala así y corré el descubrimiento». Es para operar a mano. En `..\investigacion\crt\`: ficha congelada 00:13:52 antes del código (`01-ficha-CRT-v1.md`, sha256 `a11fd823…5df3`), `crt.py` (autoprueba 49 ok; sha256 `a2d68ef3…b302` registrado antes de correr), `02-resultados-CRT-v1.md`, `registro_huellas.txt`. Regla, con los valores que más se enseñan: velas de 4 horas que abren a la 1, las 5 y las 9 de Nueva York; la vela 2 barre un extremo de la vela 1 y vuelve adentro; entrada B = primera vela de 5 minutos que cierra de vuelta adentro (montajes M2 y M3), entrada A = cierre de la vela de 4 horas que barrió un solo extremo y cerró adentro (M1 a las 09:00, M2 a las 13:00); stop 1 tick más allá del barrido, objetivo el extremo opuesto de la vela 1 (solo si queda al menos tan lejos como el stop), salida al cierre de la vela 3 o 15:55; resultado en R con el camino de CAMINO y 3 ticks de costo; candidata = la primera de (B, A) con 100 entradas o más, media > 0 y remuestreo por días ≤ 5 %. Datos: 1.405 días (889 con minutos de Databento hasta el 28/11/2022, 516 con minutos de NinjaTrader). **El patrón es lo normal:** la vela 2 barre algún extremo en el 86 % de las velas miradas (2,6 por día). **Entrada B:** 1.782 entradas, llega al objetivo 13 % (sin ventaja 17 %), **−0,256 R**; negativa en los dos montajes, los dos lados y los seis años; con el objetivo en la mitad del rango, −0,202 R. **Entrada A:** 353 entradas, 30 % (34 %), **+0,062 R**, remuestreo 0,278 (pedía ≤ 0,05); una sola operación (venta del 05/02/2020, +22,9 R) supera el total (+22,0 R); cuatro de seis años negativos. Controles: una sola corrida; tres entradas rehechas a mano desde los minutos crudos con un script aparte coinciden; las precisiones que la ficha no detallaba están en el encabezado de `crt.py`, escritas antes de leer datos. No mide el criterio del usuario ni otros marcos de tiempo. Evidencia: `C:\Users\Asus\Desktop\MNQ-CRT-v1-evidencia-2026-12-22.zip` (sha256 `361d5344…0af4`). Página del plan actualizada con la fila de CRT.

**¿CUÁL DE LOS DOS PERÍODOS ES EL NORMAL? `E2S-PERSISTE-v1` (21/12/2026, corrida de las 21:51 ART): NO PERSISTE. La excepción fue el período bueno de MNQ. El bot no se toca por esta ficha; la recomendación al usuario es bajar la exposición o pausarlo, y la decisión es suya.** El usuario pidió «la ficha de la volatilidad media». Antes de escribirla se exploró, solo con las 904 operaciones E2S ya vistas (`..\investigacion\e2s-volatilidad\00-exploracion-datos-vistos.md`): medida en proporción al precio la volatilidad no ordena nada (2022–2026 gana en los cinco quintos; 2019–2022 en uno); lo que se repite es un rango absoluto (estructura de 51 a 100 ticks) que no se puede probar con los datos comprados y que el bot hoy no opera (stop mediano de 131 ticks en 2026); y poner el stop igual a la estructura no arregla 2019–2022 (+0,041 R bruto contra +0,144 R). Fue la tercera mirada posterior al resultado, y está dicho. Con eso se propuso otra ficha, que el usuario aprobó («dale, congelala así y corré la prueba en NQ»): `01-ficha-E2S-PERSISTE-v1.md`, congelada 21:50:41 antes del código; `e2s_persiste.py` (autoprueba 9 ok). Regla «a escala»: señal y entrada de E2S-v1, stop = estructura (2U + 2 ticks), objetivo 1,4 veces, stop móvil de BT-v1, salida 15:55, CAMINO, resultado bruto en R. **NQ 2010–2019 (decide; 2.099 días, nunca vistos): 1.133 operaciones, ganan 41 %, −0,071 R por operación (suma −80,8 R), 99,3 % de los remuestreos da cero o menos; positivo en 4 de 10 años (hacían falta 7); la operación rinde 0,025 R menos que su espejo.** Informativos, mismas fechas que MNQ: MES −0,083 R en 935 (1 año positivo de 8), MYM +0,016 R en 957, M2K +0,009 R en 973; ninguno cumple. La carrera sin plantillas da 60, 58, 56 y 58 % de «sigue» sobre resueltas, igual que en MNQ, también donde la operación pierde: no mide una ventaja. Límite anotado antes de correr: en esos datos el stop mide 14 a 30 ticks y entrar 2 ticks más allá del nivel pesa mucho; hoy en MNQ mide 130. De seis conjuntos de datos, E2S gana en uno: MNQ de fines de 2022 a 2026, el que sirvió para encontrarla. La página del plan quedó «en revisión».

**PRUEBA CIEGA DE E2S EN 2019–2022 `E2S-DB-v1` (21/12/2026, corrida de las 21:02 ART): NO SE CONFIRMA. El bot no se toca por esta ficha; qué hacer con las cuentas lo decide el usuario.** Datos nuevos: el usuario aprobó comprar con su crédito de Databento («dale vamos con eso!», USD 117,54 cotizados) minutos de MNQ 2019–2022, NQ 2010–2019, MES, MYM y M2K, y segundos de MNQ de 2022; quedaron en `..\investigacion\datos-externos\` (no van a los ZIP: licencia). Validación antes de usarlos, sin resultados nuevos: en enero–marzo de 2024 los minutos de Databento dan el mismo contrato principal en 57 de 57 días y las mismas 23 operaciones E2S que los de NinjaTrader; máximo y mínimo iguales en 99,7 % de las barras; apertura y cierre difieren en 7 % porque cada fuente sella las operaciones con su reloj (el criterio de validación se revisó dos veces después de ver las corridas; está anotado). Prueba en `..\investigacion\e2s-2019-2022\`: ficha `01-ficha-E2S-DB-v1.md`, `e2s_db.py` (el mismo `e2s_minutos.run_study` de E2S-M-v1 leyendo de Databento), `02-resultados-E2S-DB-v1.md`. **838 días de prueba (07/05/2019 a 23/11/2022), 437 operaciones, ganan 56 %, −1.482 USD en la 50K con CAMINO (−4.322,50 con el sesgo); gana en 6 de 14 contratos completos (hacían falta 10); control de dirección al azar 20,6 %; por año −40, −592, −1.090 y +240.** La 50K empezando en cada día pasa 13 y se quema 734; con la protección, 752 frenadas. PESIMISTA −26.515,50; 25K −1.028. **Segunda parte, simulador contra segundos de 2022:** 122 operaciones; segundos +405,50; CAMINO +745,50, mismo motivo de salida en 121 de 122 y sesgo +2,79 por operación → CAMINO SE SOSTIENE: el resultado no es un defecto de la simulación. **Descriptivo posterior al resultado:** con la plantilla x5 (volatilidad media) E2S rindió +22,1 por operación en 2019–2022 (189 operaciones) y +22,3 en 2022–2025 (272); con x10 (volatilidad baja) −13,7 en 161 y con x2 (alta) −39,7 en 87; ventas +3.858, compras −5.340. Los siete años y medio juntos: 904 operaciones, +10.336, todo en la segunda mitad. La página del plan lleva un aviso y una decisión nueva para el usuario.

**Entrar en el giro `GIRO-v1` (21/12/2026, corrida de las 20:15 ART): SIN CANDIDATA; el giro llega al objetivo las veces que llegaría por azar. Solo fase A; la fase B no se tocó. El bot no cambia.** Pedido del usuario después de CTX-BRK-v1: «dale, armá la ficha de entrar antes»; aprobó el borrador con «dale, congelala así y corré la fase A». En `..\investigacion\entrada-temprana\`: ficha congelada 20:12:21 antes del código (`01-ficha-GIRO-v1.md`), `giro.py` (autoprueba 31 ok), `02-resultados-GIRO-v1.md`. Regla: zigzag de 2 U en tiempo real; extremo vigente = el mínimo (o máximo) del tramo que viene de moverse 2 U o más; vela de giro = la primera vela a favor que cierra a 1 U (temprana) o 2 U (confirmada) del extremo; entrada al cierre, stop 1 tick más allá del extremo, objetivo extremo + 5 U; se descarta si el objetivo queda más cerca que el stop; menos 3 ticks de costo. **Lo que faltaba contar:** 30.304 giros de 2 U en 485 días (62 por día), de los que 23 % llega a movimiento grande; al azar sería 22 %. **Confirmada:** 11.773 entradas (8.713 descartadas por tardías), llega al objetivo 44 % contra 45 % sin ventaja, −0,055 R. **Temprana:** 30.502 entradas, 29 % contra 30 %, −0,103 R. Seis condiciones fijadas antes (vela de 60 minutos a favor, recupera el VWAP, extremo en un nivel de ayer, en un nivel de hoy, volumen en el giro, mecha de rechazo): ninguna lleva el resultado a positivo y más confluencia da peor (5 de 6: −0,16 y −0,29 R). Ningún puntaje de 0 a 6 tiene resultado medio mayor que cero. Antes de correr, la autoprueba detectó que el código contaba como extremo el origen del primer tramo del día; corregido y anotado en el registro. Lectura conjunta con BRK1M-MNQ-v1 y CTX-BRK-v1: en la escala de 1 a 5 U el precio de 1 minuto se comporta como una moneda, y VWAP, valor, niveles y volumen usados como regla mecánica no la mueven.

**Contexto de las rupturas de 1 minuto `CTX-BRK-v1` (21/12/2026, corrida de las 19:51 ART): los movimientos grandes sobran, la ruptura llega tarde; SIN CANDIDATA. Solo fase A; la fase B no se tocó. El bot no cambia.** Pedido del usuario: «¿dónde están esos movimientos de casi 100 puntos? … capaz que no estamos entendiendo el contexto en general del mercado». Estudio de descubrimiento, al revés de los anteriores (parte del movimiento y mira el contexto). En `..\investigacion\contexto-rupturas\`: ficha congelada 19:50:52 antes del código (`01-ficha-CTX-BRK-v1.md`, sha256 `77849b50…cb1a`), `ctx_brk.py` (autoprueba 26 ok), `02-resultados-CTX-BRK-v1.md`. Escala: movimiento grande = 5 U sin retroceder 2 U (39–45 puntos en 2023–2024; 85–95 con la volatilidad de diciembre de 2026). **Parte 1 (mapa):** 6.953 tramos grandes en 485 días, 14 por día, mitad para cada lado, ningún día con menos de 4; 80 % empieza desde adentro del rango del día y 66 % del lado contrario del VWAP; solo 52 % tiene una ruptura de pivote de 1 minuto a favor, que aparece a 4,0 U del inicio (el tramo mide 6,4 U) y deja 2,7 U. **Parte 2 (hacia adelante):** 9.276 rupturas, llega a +5 U antes que a −2 U el 26 % (sin ventaja: 28,6 %), −0,07 R; mínimos 25 %, máximos 27 %. Siete condiciones de contexto fijadas antes (VWAP, valor de ayer, rango de ayer, rango de la noche, extremo del día, 5/15/30/60 minutos a favor, volumen): ninguna sola mueve el porcentaje más de 4 puntos; las que más pesan son «nuevo extremo del día» y «más allá del máximo o mínimo de ayer», el contexto de E2S. Puntaje de confluencia: 0 a 4 negativo, 5 en cero, 6 o más +0,11 R en 726 rupturas, pero el remuestreo por días da 7,4 % (la ficha pedía 5 %). Límites: descriptivo, mira hacia atrás en la parte 1, el flujo entra solo como volumen de la barra, sin recálculo independiente. También quedó listo `..\investigacion\datos-externos\databento_costo.py` (entorno aislado `.venv`, cliente `databento`): solo consulta el costo de bajar minutos y segundos de MNQ 2019–2025, NQ anterior y operaciones con lado agresor; no descarga ni gasta, y lee la clave de un archivo del usuario sin imprimirla.

**Rupturas para operar a mano `ORB15-v1` y `BRK1M-MNQ-v1` (21/12/2026, corridas de las 18:03 y 19:05 ART): ninguna tiene ventaja en la fase A; 2025–2026 no se miró. El bot no cambia.** Pedido del usuario: ORB de 15 minutos y su ruptura manual de 1 minuto («rupturas de mechas, de zonas de mínimos y máximos … entender el contexto en gráficos grandes … no es para el bot, sino de forma manual»). Todo en `..\investigacion\ruptura-manual\` (fuera del repo): fichas congeladas antes del código (`01-ficha-ORB15-v1.md`, 18:02:30, sha256 `34410de0…cb76`; `02-ficha-BRK1M-MNQ-v1.md`, 19:02:55, con las cuatro respuestas del usuario), `orb15.py` (autoprueba 17 ok) y `brk1m.py` (40 ok), que reusan `amt_lab.py`; resultados en `03-resultados-ruptura-manual.md`. Las dos deciden con las plantillas manuales fijas `Only50K` 250/350 sin stop móvil, simulador CAMINO, regla de cuatro condiciones de AMT-LAB-v1, 485 días hasta el 31/12/2024. **ORB15** (rango 09:30–09:44, entrada a favor desde las 09:45, una por día): 485 operaciones, ganan 42 %, −817 (en contra −5.224; con el stop móvil del bot −3.779), gana en 3 de 8 contratos, control al azar 34 %; el rango se rompe todos los días y en 53 % se rompen los dos lados; el ORB clásico sin plantillas rinde +0,05 R; solo, quema la 50K en 338 de 485 arranques. **BRK1M-MNQ** (último pivote de 1 minuto de k velas; la vela abre adentro, cierra afuera con cuerpo ≥ 50 %; entrada al cierre; una posición a la vez, máximo 2 por día; contexto = últimas velas cerradas de 15 y 60, o de 5, 15, 30 y 60 minutos a favor): las nueve versiones (k 2, 3, 5 × tres contextos) dan total negativo; la elegida (k = 3, cuatro temporalidades) −1.811 en 801, gana en 4 de 8, control 16 %; sin filtro de contexto pierde de 12 a 19 USD por operación y con filtro de 2 a 13; ventas y compras llegan al objetivo el 41 % (hace falta cerca de 43 % para empatar). Límites: traducción mecánica de una operativa manual, pivotes solo de la RTH, 25 comparaciones ya sobre los mismos 485 días, sin recálculo independiente.

**Laboratorio de entradas AMT `AMT-LAB-v1` (21/12/2026, corrida de las 17:35 ART): ninguna entrada AMT nueva pasa la fase A y ningún filtro de contexto mejora E2S. El bot no cambia.** Pedido del usuario: «un laboratorio e investigación de los conceptos AMT y cómo suele dar las entradas para realizar una actualización de nuestra estrategia, para poder armar un plan de ejecución». Todo está en `..\investigacion\amt-lab\` (fuera del repo, no entra en `mnq.ps1` ni en `probar`): ficha congelada a las 17:28:27 ART antes del código (`01-ficha-AMT-LAB-v1.md`, sha256 `c82a37fb…8b00`), código `amt_lab.py` (autoprueba 44 ok), registro de horas y huellas `registro_huellas.txt`, salidas en `resultados\`. Barras de 1 minuto, mismo código de E2S-M-v1 (simulador CAMINO, plantillas 250/350 en la 50K). Controles: el valor armado con minutos queda a 0,08 U de mediana del VAH exacto y 0,11 U del VAL en 202 días (sirve); el laboratorio reproduce E2S-M-v1 en 362 de 362 operaciones. **Fase A (485 días hasta el 31/12/2024), regla de cuatro condiciones:** ruptura de los extremos de la noche a favor +6.170 en 468 (gana en 5 de 8 contratos, control al azar 5,2 %: no pasa; sola, quema la 50K en 306 de 485 arranques) y en contra −9.313; ruptura del IB a favor −1.172 y en contra −7.834 (465); salida del valor de ayer desde adentro a favor −280 y en contra +658 (171; negativo con el sesgo); regla del 80 %: llega al borde lejano el 40 % de las veces sin mirar stop, +0,04 R con su gestión clásica y −755 con plantillas (77). **Contexto para E2S:** los ocho grupos (hora de la entrada, apertura contra el valor, apertura contra el cierre de ayer) suman positivo: ninguno conviene sacarlo. Por la ficha, la fase B no se miró para ninguna hipótesis; el control E2S en 2025–2026 da 203 operaciones, +4.676. Salen de ahí `00-investigacion-conceptos-amt.md` (conceptos, las 14 familias de entrada medidas y la tabla de contexto de 896 días) y `03-plan-de-ejecucion.md` (plan de ejecución versión 1, borrador que el usuario tiene que firmar, con tres decisiones suyas pendientes: operaciones manuales en evaluación, cuenta fondeada y sesión de noche). **Límites:** todo con nuestra gestión; simulador con minutos; 15 comparaciones; sin recálculo independiente.

**MNQMapa 0.4.1 (21/12/2026, a la tarde) — el perfil de la gráfica de 1 minuto, más chico. INSTALADO el 21/12 a las 17:14:03 ART («instala dale!»), con NinjaTrader cerrado, junto con el copiador 0.1.1 (respaldo en `backups\20261221_171403-instalar\`). Falta compilar (F5).** Pedido del usuario: «el perfil de volumen de 1 min está muy grande». Medido en su gráfica (archivo de estado de la 0.4.0, 16:42 ART): con su zoom, una fila de 20 ticks medía **50 px** de alto y la fila más larga **415 px** (28 % de 1.481). Qué cambia:
- **Alto de fila adaptable al zoom:** con el zoom cercano, las filas se dividen (20 → 10, 5, 4, 2 o 1 tick, siempre alineadas a múltiplos absolutos) hasta medir 12 px o menos. En su gráfica de 1 minuto quedan filas de 4 ticks, de 10 px. Con el zoom lejano se agrupan como antes (menos de 4 px → de a 2, 4, 10…). Función pura `RowStep.Shown` en `src\MapaCore.cs`, con 9 pruebas en `MapaCheck`, una de ellas en todo el rango de zoom.
- **Perfiles en los bordes:** tienen su propio ancho, «Ancho en los bordes», 16 % de fábrica. Es una propiedad nueva, así que la gráfica guardada toma ese valor al recargar. «Ancho máximo» (28 %) queda solo para los perfiles por sesión de la gráfica de 60 minutos.
- **Sin cambios:**
  - El POC que se dibuja sigue siendo la fila de «Alto de la fila» (20 ticks) con más volumen. Con filas divididas se resalta la fila chica que contiene su centro.
  - VAH y VAL siguen siendo los de 1 tick.
  - El compuesto no se divide, porque no guarda perfil de 1 tick.
- **Archivo de estado:** agrega `fila_dibujada_ticks` y `ancho_bordes_pct`.
- **Verificado:** `probar` TODO OK (MapaCheck 344).
- **NO verificado:** el dibujo dentro de NinjaTrader.

**Perfil de volumen rediseñado: MNQMapa 0.4.0 (21/12/2026). Solo dibujo: no cambia el bot, ni las reglas congeladas, ni los niveles de 1 tick que usan los estudios. INSTALADO el 21/12 a las 11:01:44 ART, a pedido del usuario («dale instala que le meto el f5»), con NinjaTrader cerrado (respaldo en `backups\20261221_110144-instalar`). Falta compilar: al abrir NinjaTrader, NinjaScript Editor > F5, antes de activar los bots. Nadie vio todavía el dibujo dentro de NinjaTrader.** Pedido del usuario: «siento que está muy chico y no está muy claro … preciso que tenga mayor claridad para un mejor entendimiento de mercado»; eligió las recomendaciones de la maqueta (`..\investigacion\perfil-volumen\maqueta\`) «en las dos gráficas». Medido antes de tocar (scripts en `..\investigacion\perfil-volumen\`): con la 0.3.6 la barra típica medía 65 px de 210 y 3 px de alto; en la gráfica de 1 minuto entra en mediana el 38 % del rango del día; el gris «fuera del valor» daba 1,7 a 1 de contraste sobre el fondo negro; el mapa se dibujaba encima de las velas; la barra marcada como POC era la más larga en 7 de 13 días; el POC de 1 tick reúne en mediana el 0,20 % del volumen y en 11 de 66 sesiones quedó a más de 10 puntos del tramo de 5 puntos con más volumen. Qué cambia: (1) filas de precio de alto fijo (`Alto de la fila`, 20 ticks = 5 puntos; solo si una fila midiera menos de 4 px se agrupan de a 2, 4, 10…), 28 % de ancho, colores con 3 a 1 o más de contraste, y el perfil «detrás» de las velas (cada fila se pinta en los tramos libres entre las velas; líneas y etiquetas siguen adelante); (2) el POC que se dibuja es la fila con más volumen (`POC que se dibuja`; la etiqueta muestra el rango de la fila) — VAH y VAL siguen siendo los de 1 tick: la fila de 5 puntos con más volumen cae dentro del área de valor de 1 tick en 65 de 66 sesiones (`perfil_fila_va.py`), mientras que un área de valor calculada por filas se corre más de 10 puntos en 5 de 66; (3) POC, VAH y VAL de hoy mientras se forman; (4) el día anterior como contorno del mismo lado que hoy (`Día anterior como`); (5) con las aperturas de dos sesiones o más a la vista (`Ubicación de los perfiles` = Automatico), un perfil por sesión anclado a la vela de su apertura, sus niveles a lo largo de su día y punteados sobre el día siguiente, el compuesto de las sesiones a la vista en el borde izquierdo y, opcional, el perfil de cada noche; (6) apagados de fábrica: bandas de nodos HVN/LVN, líneas del IB y objetivos de E1 (siguen como interruptores). Las propiedades nuevas llevan nombre nuevo para que una gráfica guardada tome el valor de fábrica al recargar (las que ya existían conservan su valor guardado). Núcleo puro nuevo en `src\MapaCore.cs` (`ProfileRows`, `RowStep`, `RowCuts`, `BarSearch`, `SessionLayout`); `probar` [3k] contrasta las filas, el POC por fila, el área de valor por filas y el agrupado contra un cálculo propio de `tools\mapa_cruce.py` en 300 perfiles sintéticos, con control negativo. Lo que NO está probado: todo el dibujo (depende de NinjaTrader); si algo falla al dibujar, el renglón del mapa muestra «error de dibujo: …». Para comprobarlo desde afuera, el mapa escribe `evidencia\mapa_grafica_<instrumento>_<velas>_estado.txt` (propiedad `Estado en evidencia`): versión, ubicación elegida (Bordes o PorSesion), tamaños en píxeles (alto de fila, ancho máximo), POC por fila y niveles de 1 tick de hoy y de ayer, y los errores. No incluye la división compras/ventas por fila (quedó para después). Las etiquetas quedaron del lado del perfil y no contra el borde derecho como en la maqueta: ahí taparían la vela en curso.

**Dos objetivos `OBJ2-v1` (16/12/2026, corrida de las 11:13 ART): NO SE ADOPTA; el bot no cambia.** Pedido del usuario: «2 objetivos … uno que asegure el 50% y el otro esperando el 100%». Ficha congelada 11:11:50 (`evidencia/obj2_v1_ficha.md`, sha256 `0fd888d4…7988`; código `tools/obj2_v1.py` `f3229ec4…38bb8`; resultados `evidencia/obj2_v1_resultados.txt`). Regla: la mitad redondeada hacia arriba sale en una límite al 50 % del objetivo, el stop de todo pasa a entrada + 1 al tocar el 50 % y no sigue, el resto va al 100 %; con 1 contrato no se parte. 50K 250/350: fase A −309,50, fase B −1.061, segundos (217 días) −641,50: pierde en todas porque las operaciones que hoy llegan al objetivo cobran la mitad al 50 %. 25K 125/175: A +275, B −397,50, segundos +602,50. Cuentas con la protección: fase B 50K pasa 0 vs 26, 25K 37 vs 54. **En la práctica casi no aplica a las 25K de hoy:** con la volatilidad actual la 25K entra con 1 contrato (46 de 104 en 2026 y todas las reales desde el 07/12), y con 1 contrato no hay dos objetivos.

**Stop a entrada + 1 recién al 90 % `T90-v1` (16/12/2026, corrida de las 11:10 ART): NO SE ADOPTA; el bot no cambia.** Pedido del usuario: «el trailing lo quiero un poco mas lejos que vaya a BE si la operativa tiene el 90% ya asegurado». Ficha congelada 11:09:16 (`evidencia/t90_v1_ficha.md`, sha256 `b52eddbd…e366`; código `tools/t90_v1.py` `ce16dd18…06a8`; resultados `evidencia/t90_v1_resultados.txt`). Más objetivos pero muchos más stops completos (fase A 50K: 131 contra 87). 50K: A −19,50, B −763; 25K: A +365, B −1.130,50. Peor racha: 50K 7 pérdidas −1.832,50 (92 % del MLL) en A y 8 pérdidas −2.055,50 (103 %) en B; 25K 12 pérdidas −1.536 (154 %) en B. Sin la protección la 50K se quema en 115 arranques (A, hoy 0) y 151 (B, hoy 96); con la protección la fase B pasa 0 contra 26. Días reales de la 25K x1: 08/12 +174, 10/12 −126,50, 14/12 +174, 15/12 −126,50 = +95 contra +160 con la regla de hoy. Igual que T70 y T80: correr el punto de protección cambia ganancias chicas por stops enteros.

**Hallazgo del simulador (TRAIL-v1, T90-v1, OBJ2-v1):** en las 88 operaciones de 2026 con segundos y minutos, BE, T90 y OBJ2 dan con minutos exactamente lo mismo que con segundos, y la regla de HOY da +520 de más en la 50K (+393 en la 25K). El sesgo conocido de CAMINO (≈ +6 USD por operación, E2S-M-v1) está entero en las salidas del stop que sigue de cerca: dentro de un minuto no ve el retroceso que lo saca. Corregido, no cambia ningún veredicto de la 50K en la fase B.

**Stop que sigue al precio `TRAIL-v1` (16/12/2026, corrida de las 10:57 ART): NO SE ADOPTA; el bot no cambia.** Pedido del usuario: el trailing «es muy agresivo … no le damos tiempo a que el precio se desarrolle». Ficha congelada a las 10:49:05 ART antes del código (`evidencia/trail_v1_ficha.md`, sha256 `f993f53a…1ddc`; código `tools/trail_v1.py`, hashes y la corrección de la corrida 2 en `evidencia/trail_v1_ficha.sha256.txt`; resultados `evidencia/trail_v1_resultados.txt`, corrida 1 en `trail_v1_resultados_corrida1.txt`, operaciones `trail_v1_operaciones.csv`). Variantes, las dos con el 50 % → entrada + 1 de hoy: **BE** (el stop se queda en entrada + 1) y **T75** (sigue a 3/4 del objetivo en vez de 1/2). Controles OK (reproduce NOT-v1 A y B, HOY = `simulate_atm` en todas las operaciones). **Fase A** (minutos 2019–2024, 264 operaciones): 50K 250/350 BE −712 / T75 −646; 25K 125/175 BE +172 / T75 −224 → ninguna mejora en las dos cuentas: no hay candidata. **Fase B** (minutos 2025 + segundos MNQ 03-26, 134 operaciones): 50K BE −716 / T75 −1.140; 25K BE +247 / T75 +70. Cuentas con la protección: 50K pasa menos con BE (A 166 vs 191, B 7 vs 26) y queda frenada más (A 98 vs 0); 25K pasa más con BE (A 203 vs 183, B 68 vs 54). **Ojo con el simulador:** en 88 operaciones de 2026 con segundos y minutos, los minutos (CAMINO) subestiman la mejora de BE en ~6 USD por operación en la 50K (+672 con segundos vs +152 con minutos): la evidencia en contra de BE en la 50K es más débil de lo que parece; con segundos (162 días ya vistos) BE da +196 en la 50K y +445 en la 25K. **Días reales del bot** (25K 125/175 x1, recalculados con ticks): 08/12 +59 → BE +174; 10/12 +55 → BE −1; 14/12 +37 → BE +174; 15/12 +9 → BE −1. Lectura: el efecto es de pocos USD por operación en cualquier sentido; el trailing actual no es peor en la 50K y BE parece mejor solo en la 25K (eso es una idea nueva, elegida después de mirar: necesita días nuevos).

**Bot 0.11.0 (16/12/2026): plan 200/450 para la 50K. INSTALADA el 16/12 a las 10:55:21 ART, a pedido del usuario («dale si instala!»), con NinjaTrader cerrado. Falta compilar: al abrir NinjaTrader, NinjaScript Editor > F5, antes de activar las instancias.** Pedido del usuario el 16/12: «200 stop y take profit 450 … para la de 50k». Plan `P200_450` con x1/x2/x4/x8; lectura P200-v0 (`evidencia\p200_ficha.md`, descriptiva). `probar` TODO OK (`BotCheck` 173 ok; 11 mutaciones del plan nuevo detectadas). Ver *Bot `MNQBotH2`*, 0.11.0.

**Bot 0.9.0 (11/12/2026): sesión de noche. «Operar la noche (Asia)», de fábrica en NO. INSTALADO 11/12 20:13 ART a pedido del usuario («dale instalala!») y COMPILADO por el usuario con F5 (DLL 20:16:21: contiene `TradeNight`, `BotNight`, «Operar la noche (Asia)» y la versión 0.9.0; ya no figura 0.8.0). Falta volver a activar las instancias; `probar` TODO OK.** Pedido del usuario después de E2S-ASIA-v1 y E2S-ASIA-SEG-v1 (que el bot pueda operar la noche; ellos controlan). Con ese interruptor en Sí, esa instancia opera además la regla principal de E2S-ASIA-v1: de 21:00 a 03:00 hora argentina (domingo a jueves), ruptura del máximo o mínimo de la RTH que acaba de terminar, entradas hasta las 02:30, salida por tiempo 02:55, red de seguridad 03:05, una operación por noche; mismo modo, mismo plan y las mismas protecciones que de día (candado de la cuenta, cuenta sin posición, margen al límite de pérdida, stop y objetivo propios). Probado fuera de NinjaTrader (`BotCheck` 132 ok; C# = Python en 400 noches sintéticas; controles negativos detectados; precompilación 0 errores). **Nunca corrió dentro de NinjaTrader:** falta verlo de noche en Playback101 o Sim101 antes de una cuenta real. Ver *Bot `MNQBotH2`*, 0.9.0.

**E2S de noche con segundos `E2S-ASIA-SEG-v1` (11/12/2026, corrida de las 19:43 ART): SE MANTIENE; la variante con stops a la escala de la noche VALE UNA FICHA NUEVA.** Pedido del usuario después de E2S-ASIA-v1 («a ver si encontramos algo, en todo caso lo descartamos»): saber cuál de los dos simuladores de minutos acierta de noche. Ficha congelada a las 19:40:39 ART antes del código (`evidencia/e2s_asia_segundos_ficha.md`, sha256 `aaf8f211…0c19`; código `tools/e2s_asia_segundos.py` `82508c85…5fbe` registrado antes de correr; autoprueba 15 ok con una noche sintética completa; una sola corrida). Con los ticks del disco se armaron barras de 1 segundo de la franja en las 201 noches que los tienen (08/12/2025 a 09/12/2026) y se rehicieron las mismas operaciones con el estándar de segundos (BT-v1). Control de archivos: 72.359 de 72.360 minutos con el mismo máximo y mínimo en ticks y en barras de minuto. **Regla principal: 70 señales, las 70 con el mismo lado y minuto; 69 operaciones: con segundos +1.122,50 en la 25K (ganan 67 %, +16,27 por operación) y +1.631,50 en la 50K. CAMINO dio exactamente lo mismo en las 69 (sesgo 0); PESIMISTA se equivoca en 7 u 8 (−13,33 y −31,62 por operación).** Con el sesgo medido, el total de toda la historia queda en +2.131 (25K): SE MANTIENE. Variante E2S-ASIA-N: con segundos +978,50 en la 25K (70 operaciones) y +2.351,50 en la 50K; CAMINO se pasa por 3,34 y 3,16 por operación; toda la historia ajustada +4.974,74 (25K): VALE UNA FICHA NUEVA, que se juzga solo con noches nuevas desde el 13/12/2026. **Límites:** los segundos cubren solo el último año y ahí la ganancia está en el segundo semestre (25K por trimestre de 2026: −20,50, −183, +672,50, +617); 2023 y 2024 siguen en casi cero; el deslizamiento real de noche no está medido y la ventaja es chica (+9,15 por operación en la 25K, con 1,9 contratos de promedio: cada tick extra de deslizamiento cuesta alrededor de 1 USD por operación). **No habilita nada en el bot.** Ver `evidencia/e2s_asia_segundos_resultados.txt` y `e2s_asia_segundos_operaciones.csv`.

**E2S en la sesión de Asia `E2S-ASIA-v1` (11/12/2026, corrida de las 19:14 ART): CONFIRMA por la ficha, con ventaja chica; la duda del simulador se resolvió después con segundos (entrada de arriba).** Pedido del usuario: ver si E2S de noche (Asia) es tan eficiente como en NY, pensando en dejar una sola cuenta. Sus respuestas antes de la ficha: franja 21:00–03:00 hora argentina (Tokio completo), lo de las cuentas «solo análisis por ahora», decide el plan 25K 125/175. Ficha congelada a las 19:05:05 ART antes de escribir el código (`evidencia/e2s_asia_ficha.md`, sha256 `9a15e64b…5b49`; código `tools/e2s_asia.py` sha256 `600d322b…4205` registrado antes de correr; autoprueba 58 ok y un ensayo completo sobre una base sintética; una sola corrida). Es el mismo código de E2S-v1: ruptura del máximo o mínimo de la RTH que acaba de terminar, entradas hasta las 02:30, salida 02:55; minutos de MNQ de dic 2022 a dic 2026, 937 noches evaluables, 237 señales (una cada cuatro noches). **25K 125/175, simulador CAMINO: 233 operaciones, ganan 61 %, +2.131 USD (+9,15 por operación; menos el sesgo, +1.373,75); gana en 11 de 15 trimestres completos (hacían falta 10); 0 quemas desde la primera noche de cada trimestre.** Salvedades: el simulador PESIMISTA da +16 (en la 50K, −360,50) porque 19 operaciones dependen del orden dentro del minuto; 2023 y 2024 dieron casi cero (+176,50 y −20) y la ganancia viene de 2025 y 2026; la 25K empezando en cada noche pasa 574 / se quema 174 (19 %) / sin terminar 189, con mediana de 261 noches hasta pasar (con la protección del bot: 0 quemas, 174 frenadas); control de dirección al azar 2,6 % en la 25K y 12,3 % en la 50K. **Contra NY (mismo código y simulador, 891 días): NY hace 0,52 operaciones por día a +11,25 cada una (25K); Asia 0,25 por noche a +9,15: por operación rinde parecido, pero opera la mitad.** Una sola cuenta con NY + Asia (descriptivo, 891 fechas, empezando en cada una): 50K pasa 706 / quema 100, mediana 139 días (solo NY: 618 / 96, 166 días); con la protección 650 / 0 / 156 frenadas (solo NY 606 / 0 / 109). 25K: pasa 504 / quema 351 (solo NY 384 / 391). Variante descriptiva con stops a la escala de la noche (E2S-ASIA-N, no decide): CAMINO +5.767 en la 25K y PESIMISTA −1.533 (56 operaciones con orden desconocido): con minutos no se puede saber cuál vale; queda como idea para una ficha nueva, con noches nuevas o con segundos. Recálculo independiente de las señales: 233 de 233 iguales. **No toca el bot, que solo conoce el horario de NY.** Ver `evidencia/e2s_asia_resultados.txt` y `e2s_asia_operaciones.csv`.

**E2S con una reentrada `REENT-v1` (09/12/2026, corrida de las 14:55 ART): NO SE ADOPTA.** Pedido del usuario después del 09/12 (stop de E2S por 2 ticks y luego objetivo): reentrar una vez, solo después de un stop completo, si el precio vuelve a romper el mismo nivel antes de las 15:30 ET, misma plantilla. Ficha congelada a las 14:52:37 ART antes de escribir el código (`evidencia/reent_v1_ficha.md`, sha256 `aaef6b17…f26e`; código `tools/e2s_reentrada.py` sha256 `c0da0f66…5f28` registrado antes de correr; autoprueba 25 ok; una sola corrida; controles = NOT-v1 OK). **50K 250/350, fase A (minutos 2019–2024): 73 reentradas, ganan 41, R −1.483 (ajustado −1.957,50); pasa desde cada día 102 vs 191 sin reentrada, frenada 95 vs 0. Fase B (minutos 2025 + segundos 2026): 62 reentradas, R +81,50 (ajustado −146; la parte con segundos −1.433 en 27); pasa 91 vs 143, frenada 229 vs 199.** Las reentradas ganan seguido pero chico (stop movido) y pierden entero (32 + 22 días con dos stops, peor día −530); el control de dirección al azar no muestra ventaja (0,56 / 0,15). **El bot sigue con una sola entrada E2S por día.** Ver `evidencia/reent_v1_resultados.txt` y `reent_v1_operaciones.csv`.

**Ruptura en 1 minuto en el oro de noche `BRK1M-ORO-v1` (08/12/2026, corrida de las 14:55 ART): NO SE CONFIRMA en el desarrollo; 2025–2026 quedó SIN MIRAR.** Es la operativa manual del usuario pasada a regla con sus respuestas: máximo o mínimo de las últimas N velas de 1 minuto, ruptura válida si cierra afuera con cuerpo ≥ 50 % y volumen mayor que el promedio, entrada al cierre, plantilla Only25K x1 tal cual en MGC (stop 25 puntos = USD 250, objetivo 35 = USD 350), una posición a la vez, 20:30–23:00. Ficha congelada 14:53:42 (`evidencia/brk1m_oro_ficha.md`, sha256 `39d78422…881d`; código `tools/brk1m_oro.py` `7f1298ad…fc7e` antes de correr). N se elegía entre 5/10/15/20 solo con 2021–2024 (812 noches): **todos pierden** (N=5 el mejor: 814 operaciones, ganan 44 %, −4.266 USD; −9.557 con el sesgo); **809 de 814 salen por tiempo a las 22:55**: con 25 puntos de stop la regla es «entrar en la ruptura y quedarse hasta las 22:55», y eso no tiene ventaja. Por la ficha, la confirmación no se calculó. Lo que la regla no captura es cómo sale el usuario a mano. Ver `evidencia/brk1m_oro_resultados.txt`.

**E2S en el oro de noche `E2S-ORO-v1` (08/12/2026, corrida de las 14:08 ART): NO SE CONFIRMA.** Pedido del usuario: probar E2S en el micro de oro, donde opera de noche, para que el bot lo haga solo si hay ventaja. Ficha aprobada por el usuario y congelada a las 14:05:42 ART antes de escribir el código (`evidencia/e2s_oro_ficha.md`, sha256 `54f87e5e…1001`; código `tools/e2s_oro.py` sha256 `47d26d2f…60bd` registrado antes de correr; autoprueba OK; una sola corrida). Ventana 20:30–23:00 hora argentina (entradas hasta 22:30, salida 22:55), ruptura del máximo o mínimo de la sesión de día de COMEX, el mismo código de E2S-v1, GC de minutos de oct 2021 a dic 2026 (28 contratos bajados por el usuario), 1.294 noches evaluables. **Simulador CAMINO, plan 50K 250/350 con MGC: 314 operaciones, ganan 51 %, −2.698 USD (−8,59 por operación); menos el sesgo, −4.739; gana en 8 de 21 trimestres (hacían falta 14).** Simulador pesimista: −9.832. 25K 125/175: −818. 2025 y 2026 dan positivo con CAMINO (+630, +847), pero elegir años después de ver el resultado es sobreajuste. **El bot no opera oro con esta regla.** Ver `evidencia/e2s_oro_resultados.txt` y `e2s_oro_operaciones.csv`.

**Bot 0.8.1 (10/12/2026): al deshabilitarlo, cancela su orden de entrada pendiente. SIN INSTALAR; `probar` TODO OK.** El 09/12 se deshabilitó el bot de la 50K-Warning con la orden límite de H2 en el mercado; la opción de NinjaTrader «cancelar órdenes de entrada al deshabilitar» estaba apagada, la orden quedó viva y se ejecutó 25 minutos después sin stop. Ahora el bot la cancela él mismo al apagarse; el stop y el objetivo de una posición abierta no se tocan. Falta verlo funcionar en NinjaTrader (Playback101 o Sim101). Ver *Bot `MNQBotH2`*, 0.8.1.

**Bot 0.8.0 (08/12/2026): plan `P125_175_a_250_350` para remontar la 50K-Warning: 125/175 hasta que el margen llega a 600 y 250/350 desde ahí, decidido en cada señal. INSTALADO 08/12 13:12 ART.** Ver *Bot `MNQBotH2`*, 0.8.0.

**Bot 0.7.0 (08/12/2026): el stop y el objetivo se pueden mover a mano. INSTALADO 08/12 12:24 ART a pedido del usuario («instala 0.7.0»); NinjaTrader compiló solo (DLL 12:25:01). Las instancias del bot quedaron sin activar tras el reinicio de NinjaTrader de las 12:23: las activa el usuario.** El 08/12 el usuario movió el stop de una 25K dos veces; Tradovate lo aceptó y el bot lo volvió a poner (los métodos Set de NinjaTrader reafirman su precio en cada tick). Ahora son órdenes propias del bot: si las movés, el bot deja tu precio y no lo vuelve a mover; si cancelás el stop, avisa; si cerrás a mano, cancela lo suyo y se apaga. También se terminan los miles de pedidos internos de cambio. Probado fuera de NinjaTrader; falta ensayarlo en Playback101 antes de usarlo en una cuenta real. Ver *Bot `MNQBotH2`*, 0.7.0.

**Divergencia `DIV-v1` (06/12/2026, ficha fijada 20:15 ART antes de ver desenlaces): la divergencia entre el precio y el delta acumulado NO avisa la vuelta. Veredicto de la ficha: NO VALIDADO.** 221 días, cuatro contratos, 1.602 eventos: con divergencia el precio revierte el **48 %** (137 de 284) y con confirmación el **51 %** (638 de 1.254), p 0,43; revirtió más solo en 1 de 4 contratos y el conjunto va al revés. No es falta de muestra: los dos grupos pasan de 30. Ninguna de las 9 comparaciones secundarias da p < 0,05 y la más cercana (delta de 5 barras, p 0,083) va al revés de la idea. El delta acompaña al precio en el 81 % de los eventos. Hecho por un agente aparte; recuento propio del CSV de eventos: mismas cifras. **Nada para el bot.** Ver *Divergencia — DIV-v1*.

**Delta y delta acumulado en la gráfica: `MNQDelta` 0.1.0 instalado el 06/12/2026 a las 20:11 ART, compilado y agregado a la gráfica por el usuario (20:13). La 0.1.1 (línea cortada al reiniciar el acumulado) se instaló a las 20:41 y dejó el panel VACÍO por un error mío (`IsValidDataPoint` no se puede usar con el límite de historial predeterminado de NinjaTrader; el aviso de error no se mostraba); la 0.1.2 lo corrige, está probada y quedó instalada el 08/12 12:24 junto con el bot 0.7.0 (falta verla en la gráfica).** El usuario pidió «agregar el delta a la gráfica» y que se le explique cómo funciona; después de la explicación dijo «dale, instala ahora y corro el F5». Panel propio debajo del precio con el delta acumulado (línea) o el delta de cada vela (barras), que vuelve a cero a las 18:00 y a las 09:30 de Nueva York. `probar` TODO OK (paso nuevo [3ac]); el núcleo en C# y `delta.py` coinciden con cada tick real del 24/11 (3.731.347 eventos) y con una captura sintética; control negativo detectado. **Ya compilado y en la gráfica (20:13): las 5.519 velas históricas que escribió son iguales a los ticks del disco en todos los campos.** **Dibujo visto en una captura del usuario (20:25):** la línea queda alineada con las velas y los valores coinciden con los del registro (−6.870 a las 18:00 contra −6.990 del registro; −8.100 a las 19:00 contra −8.062). Defecto visual: al reiniciar el acumulado la línea une el cierre del tramo anterior con la apertura del siguiente (salto vertical de −8.100 a cero); la 0.1.1 lo corta alternando dos plots. **No verificado:** el costo de una serie de ticks más. Comando nuevo `mnq.ps1 delta`. Es un dato, no una señal, y la divergencia no sirvió como aviso (*Divergencia — DIV-v1*). Ver *Delta y delta acumulado — DELTA-v0.1*.

**E2S con minutos `E2S-M-v1` (06/12/2026, 19:43 ART): prueba ciega en 12 contratos que nadie había mirado (2023-2025, minutos bajados por el usuario): CONFIRMA.** 362 operaciones, ganan 62 %, **+9.473** con 250/350 (+7.120 descontando el sesgo del simulador), gana en 9 de 12 contratos y en los tres años. **Riesgo:** la 50K empezando en cualquier día se quema el 14 % de las veces (peor caída −2.045,50) y tarda una mediana de 160 días hábiles en pasar; la 25K se quema el 27 %. Con el simulador pesimista (stop primero dentro del minuto) da −16.915,50: el resultado depende del orden supuesto dentro de los minutos, que en los días conocidos acertó 78 de 80. **Con la protección del bot 0.6.0** (no abre si el margen al límite no alcanza): la 50K pasa en los mismos 511 inicios y **no se quema ninguno**; 109 quedan frenados. La 25K tampoco se quema, pero 212 quedan frenados. No se tocó el bot. Ver *E2S en minutos — E2S-M-v1*.

**Barrido `BARR-v1` (05/12/2026, 16:05 ART): operar en contra de la perforación del máximo o mínimo de ayer o de la noche cuando el precio vuelve es una moneda (48 %), y la orden grande no lo confirma. Veredictos de la ficha: base NO VALIDADO / NO SIGUE; orden grande empujando NO SIGUE.**
- Pregunta del usuario: "si big trader nos ayuda a tener entradas en zonas obvias del mercado". Estudio fuera de línea (Python y ticks del disco, solo lectura), ficha fijada antes de las 15:42 sin calcular nada, con una enmienda antes de las 15:47 (después de las frecuencias y antes de los desenlaces, que se calcularon por primera vez a las 15:50). **No toca el bot ni NinjaTrader.** Ver *Barrido — BARR-v1*.
- 217 días (cuatro contratos, MNQ 03-26 como ciego), 350 perforaciones, 298 barridos: ganan 144 de 297 = 48 %. Con orden ≥ 200 empujando, 50 % contra 46 % sin orden. La orden grande a favor de la vuelta casi no existe (9 casos).
- Única pista del secundario (1 de 31 comparaciones): mecha larga 58 % contra mecha corta 43 %, mismo sentido en los cuatro contratos. Sin ficha propia y días nuevos no es un resultado.
- Recálculo independiente: 553 de 553 filas iguales; `probar` TODO OK con el paso nuevo [3z]; comando nuevo `mnq.ps1 barrido`.
- **`MECHA-M-v1` (06/12/2026, 19:25 ART): la misma idea con barras de 1 minuto en 695 días de 2019-2025 que nadie había mirado (minutos bajados por el usuario de NinjaTrader): 315/589 = 53 %, p 0,099, 2024 y 2025 en 50-51 % → NO SE SOSTIENE.** La mecha larga en contra da 51 %. La regla con minutos coincide con la de segundos en el 58 % de las apuestas, así que esto no cierra MECHA-v1, pero le baja mucho la expectativa. Ver *Mecha en minutos — MECHA-M-v1*.
- **Seguimiento `MECHA-v1` (05/12/2026, 16:46 ART; aprobado por el usuario):** esa pista se mide solo con días nuevos (desde el 07/12/2026, o un contrato que nunca se cargó), con una prueba secuencial que se puede mirar siempre. **Hoy: 0 días nuevos, EN CURSO.** Rutina: `MNQHistoria` → `mnq.ps1 historia` → `mnq.ps1 mecha`. Puede tardar de 6 a 9 meses. BARR-v1 quedó congelado en sus 217 días. Ver *Mecha — MECHA-v1*.

**Bot 0.6.0 — un bot por cuenta (04/12/2026, 01:00 ART). INSTALADO 04/12 09:29 ART (a pedido del usuario; NinjaTrader compiló solo, DLL 09:29:37 con `OrdenesCuentaReal` y `P125_175`); `probar` TODO OK. Playback 01/12 con 0.6.0 (04/12 09:42 ART, modo `OrdenesSoloSim`): misma entrada que 0.5.0 (E2S COMPRA Only50K x2, orden 09:30:01, 27.231,38). **Ensayo del modo `OrdenesCuentaReal` en Playback101 (04/12, día 01/12, límite de pérdida 99.800 = 200 de margen; log de NinjaTrader y CSV del bot):** (a) 10:01 ART, plan 125/175: «órdenes habilitadas en ENSAYO Playback101», compra a mercado **1 MNQ** a 27.231,25, stop 27.168,75 (−62,5 pts = −125) y objetivo 27.318,75 (+87,5 pts = +175) → Only25K x1 correcto; con 200 de margen abre porque ese plan pide 150. El usuario reinició el Playback con la posición abierta (no se vio la salida). (b) 10:13 ART, plan 250/350: fila `BLOQUEADA`, «no abre: margen al límite de pérdida insuficiente: quedan 200 y hacen falta 300», **ninguna orden enviada**. El usuario: «probado y aprobado». Sin ver todavía: traba de alias/autorización (solo existe con una cuenta real), traba de dos bots en la misma cuenta, traba de cuenta con posición ajena, stop movido al 50 %, objetivo, salida 15:55, conexión en vivo. Ninguna cuenta real habilitada: lo hace el usuario, cuenta por cuenta, en NinjaTrader.**
- Plan `P125_175` para las 25K, modo `OrdenesCuentaReal` con autorización, alias y límite de pérdida por cuenta, y la protección «no abre una operación cuyo stop pueda llegar al límite de pérdida». Ver *Bot `MNQBotH2`*, 0.6.0.
- **Playback del 01/12 con el bot 0.5.0 (Playback101, 04/12 00:25 ART): E2S compró 2 MNQ a las 09:30:01 ET (27231,38) y salió por STOP a las 09:35:51 ET en 27168,75: −252,50** (el backtest: STOP 09:34:21, −253). H2 quedó observado aparte. Primera vez que se ve un stop ejecutado con órdenes.
- **Lectura `CUENTAS-v1`:** con las mismas operaciones de E2S, la 25K (125/175) gana +1.456,50 contra +4.732 de la 50K y **pierde en JUN (−204)**: en la 25K E2S no cumple la regla de ganar en todos los contratos. Sin quemas en ninguna de las dos (77 pasan / 0 queman empezando en cada uno de los 162 días). Ver *Bot `MNQBotH2`*.
- **Sigue sin verse con órdenes:** stop movido al 50 %, objetivo, salida 15:55, conexión en vivo y cualquier cuenta de Lucid.

**Gráfica más liviana (04/12/2026, 01:00 ART; MNQH2, MNQLucidGuard 0.3.4, MNQMapa 0.3.6, MNQBigTrades). INSTALADO 04/12 09:29 ART (DLL 09:29:37); `probar` TODO OK. Visto por el usuario en NinjaTrader el 04/12 09:43 ART: «funciona perfectamente» (no detalló los tres puntos dudosos: nombres en la ventana Indicadores, precio al pasar el mouse en el Mapa, ancho del renglón del guardián). Hecho por un agente aparte a pedido del usuario («sacar tanto texto en la pantalla y darle una performance mejor»).**
- En Compacto cada panel queda en un renglón corto o desaparece si no hay nada que mirar. No cambia ningún cálculo, señal, nivel ni CSV; todo el detalle sigue en Completo.
- **H2** (solo observado): un renglón con la orden armada y su límite, la ejecución o un episodio en curso; en la gráfica solo «H2 COMPRA» / «H2 EJECUTADA», sin precios y únicamente en el último día.
- **Guardián Lucid:** un renglón también con la cuenta desconectada y nada más que avisar (Sim101 con el Playback activo, en gris). Con posición, alerta, otro aviso o error vuelve solo a los cinco renglones, partidos para no pisar el panel del Mapa.
- **Mapa:** un renglón (dónde abrió, E1, E2). Etiquetas sin precio (aparece al acercar el puntero a la línea); las que se pisan van juntas.
- **BigTrades:** el número solo en las 5 burbujas más grandes (propiedad nueva «Números en Compacto»; el resto, al pasar el mouse).
- Con el panel en Compacto los cuatro indicadores no aparecen en el renglón de nombres de la gráfica (en Completo, sí). **Sin verificar en NinjaTrader:** que la ventana Indicadores siga mostrando sus nombres; si aparecen en blanco, poner el panel en Completo y avisar.
- **Dibujo más barato (razonado sobre el código, NO medido):** el guardián ya no redibuja toda la gráfica cada segundo; el mouse solo redibuja cerca de una burbuja o de una línea del Mapa; pinceles y textos medidos se reutilizan entre cuadros.

**Confirmación `CONF-v1` (03/12/2026, 15:17 ART): el flujo del primer minuto en el VAH, VAL o POC de ayer no dijo si el precio iba a rechazar. Veredicto de la ficha: MUESTRA INSUFICIENTE en las tres hipótesis.**
- Pregunta del usuario: "¿el perfil de volumen nos sirve para las entradas, nos da confirmación?". Estudio fuera de línea (Python y ticks del disco, solo lectura), hecho por un agente aparte, con la ficha fijada a las 15:00 antes de ver desenlaces. Ver *Confirmación — CONF-v1*.
- 162 días, 202 primeros toques. Sin mirar el flujo rechaza 52 % (106 de 202). Con orden grande a favor, 42 % (10 de 24) contra 54 % sin orden. Con delta a favor, 58 % (7 de 12) contra 67 % con delta en contra. Absorción: 3 casos. Ningún grupo "a favor" llega a 30 casos en un contrato.
- **Revisado aparte:** un recuento propio de `confirmacion_eventos.csv` da las mismas tablas; `mnq.ps1 confirmacion` (comando nuevo) rehízo los mismos archivos, idénticos byte a byte, y su recálculo independiente dio 202 de 202; `probar` da TODO OK con el paso nuevo [3x].

**Bot 0.4.0 copiado el 03/12/2026 a las 14:40 ART con NinjaTrader cerrado, pero SIN COMPILAR: NinjaTrader NO recompila al abrir (a las 19:26 `NinjaTrader.Custom.dll` seguía siendo el de las 10:55 y el registro de Playback dice bot 0.3.1). Hace falta F5 en el NinjaScript Editor. `probar` TODO OK.**
- **Primer Playback (03/12, 18:25–18:46 ART, Playback101, bot 0.3.1, día 02/12): sin órdenes, y es lo correcto.** Con los ticks del disco: el 02/12 H2 no tuvo aceptación y E2S no tuvo evento (rango 27239,75–27553,75, dentro del máximo 27613,50 y el mínimo 27140,50 del 01/12). Además el 0.3.1 no tiene órdenes de E2S.
- Qué deberían hacer en los días cercanos (ticks del disco, reglas de `candidatos.py`, plan 250/350): **01/12** E2S COMPRA 09:30:01 ET a 27238,50 `Only50K x2` → STOP 09:34:21, −253; H2 compra límite 27135,25 sin ejecutar. **03/12** E2S COMPRA 10:19:16 ET a 27554,25 `Only50K x2` → STOP 10:21:02, −253; H2 compra límite 27538,25 desde las 11:25 ET **no se ejecuta** (mínimo posterior 27542,00, a 3,75 pts; después el precio llegó a 27793,00).
- **Segundo Playback (03/12, 19:42–20:05 ART, Playback101, bot 0.3.1 todavía, día 01/12): la orden límite de H2 salió bien y no se ejecutó, como en el backtest.** Compra límite 5 MNQ a 27135,25 `H2_C_20261201`: Submitted → Accepted → Working a las 10:05 ET del replay, cancelada sin ejecución. Con los ticks del disco: entre las 10:05 y las 15:30 ET el mínimo fue 27154,25 (10:15:27 ET), a 19 pts del límite; después el precio llegó a 27592,75. En la historia (162 días) H2 tuvo aceptación 149 días y la orden se ejecutó 51 (1 de cada 3); 98 quedaron `sin_retroceso_al_borde`.
- En ese Playback hubo además 2 órdenes **rechazadas** («No hay datos de mercado disponible para controlar el procesador de simulación»): el bot se habilitó con el replay en pausa y después de la aceptación, y NinjaTrader pasó a real la orden histórica sin tener precios. No es una falla de las reglas: en Playback hay que darle play antes de habilitar (o habilitar antes de la aceptación). E2S simulado ese día (modo Observar): COMPRA 09:30:01 a 27238,50 → STOP 09:34:21, −253, igual que el cálculo con los ticks del disco.
- Horarios: todas las reglas del bot están en hora de Nueva York; la gráfica y el control de Playback muestran la hora de la PC (Buenos Aires = Nueva York + 2 h en diciembre, + 1 h con horario de verano de EE. UU.).
- El usuario decidió (03/12): primero el bot con órdenes en Sim101; las cuentas Lucid no se tocan. Sus cuatro cuentas son evaluaciones.
- E2S ahora tiene órdenes, solo en Sim101 / Playback101: entra **a mercado** en la ruptura, con la plantilla y la gestión de siempre. **Una posición a la vez** con H2. Ver *Bot `MNQBotH2`*, 0.4.0.
- **Primera orden real del simulador (03/12, bot 0.3.1, Sim101, gráfico DEC):** aceptación H2 11:24 ET → a las 11:25:00 ET compra límite 10 MNQ a 27538,25 (`H2_C_20261203`), estados Submitted → Accepted → Working, sin error. **No se ejecutó:** a las 12:30 ET (14:30 ART) se cerró NinjaTrader y la estrategia se deshabilitó; a la orden le quedaban 3 horas de validez. El log no muestra la cancelación → mirar la solapa Órdenes de Sim101 al abrir.
- **No probado todavía:** ejecución, stop y objetivo, movimiento del stop, salida 15:55, y todo E2S con órdenes. Siguiente paso pedido por el usuario: Playback (cuenta Playback101, permitida) sobre días con operación conocida y `mnq.ps1 bot`.

**Bot 0.5.0: la base es E2S; H2 queda SOLO OBSERVADO (decisión del usuario, 03/12/2026 ~20:45 ART). `probar` TODO OK (20:44). INSTALADO 03/12 23:56 ART (`mnq.ps1 instalar`, a pedido del usuario) y compilado por NinjaTrader a las 23:56:54 (el DLL ya trae «Operar H2»). Falta volver a habilitar la estrategia y completar la prueba en Playback (stop, movimiento al 50 % y salida 15:55).**
- Por qué: prioridad declarada del usuario = no quemar las cuentas. Empezando la 50K (250/350) en cada uno de los 162 días: E2S solo quema 0 y pasa 77; H2 + E2S quema 15 y pasa 75; H2 solo quema 23 y pasa 0. H2 no se confirmó en el contrato ciego (−655).
- Propiedad nueva **«Operar H2»**, de fábrica en **No**: H2 se sigue simulando y registrando aparte (filas con cuenta `OBSERVAR` y nota «H2 solo observa»), pero no envía órdenes en ningún modo, no suma en la 50K simulada y no ocupa el lugar de E2S. Con Sí vuelve a operar como antes. `bot_contraste.py` no mezcla en el TOTAL las filas simuladas con las de una cuenta.
- **Primera orden real de E2S (Playback101, bot 0.4.0 compilado por el usuario a las 20:16; día 01/12):** a las 09:30:01 ET compra a mercado 2 MNQ `E2_C_20261201`, ejecutada 09:30:02 a 27231,25 y 27231,50 (la simulación supone 27238,50: 7 pts mejor); stop y objetivo enviados (27176 / 27326) y **reubicados a la ejecución real** (27168,75 / 27318,75), dos pares por ser dos ejecuciones. Todo sin errores. **No se vio el final:** a las 09:32:05 ET el usuario cerró la posición a mano con Chart Trader (27250,88, unos +19,5 pts) y NinjaTrader deshabilitó la estrategia. Sin tocarla, el stop quedaba en 27168,75 y el mínimo del día fue 27140,50 (el backtest da STOP, −253).
- **Sigue sin probar con órdenes:** stop ejecutado, movimiento del stop al 50 %, salida 15:55. Para eso hay que dejar correr el día sin cerrar a mano.

**ACE-v1: entrar en la aceptación de H2 sin esperar la vuelta al borde (H2M-v1) NO CUMPLE (03/12/2026, 20:22 ART; ficha fijada 20:18, antes de correr).**
- La pidió el usuario al ver en Playback que la límite de H2 no se ejecuta (149 aceptaciones, 51 ejecuciones en 162 días).
- Con plantillas 250/350: 144 operaciones, **−507,50**; gana solo en DEC (+2.761,50) y pierde en JUN (−616,50) y SEP (−2.652,50). La 50K con E2S + H2M se quema el día 59; E2S solo pasa el día 91.
- En los 98 días sin ejecución el precio sí recorrió mucho a favor (mediana 171 pts hasta las 15:55), pero antes tocó −2U en el 52 % de los casos. Ver *Aceptación a mercado — ACE-v1*. La orden límite de H2 no se cambia.

**Lectura posterior, NO decide nada: cuánto cuesta mover el stop (03/12/2026, ~15:10 ART; la pidió el usuario antes de usar Playback).**
- Mismas operaciones de los 162 días (H2 51, E2S 68), plan 250/350, mismas plantillas; solo cambia cuándo se mueve el stop. Cálculo suelto con `backtest_lucid.templates_for(cuenta, move_at)` y `simulate_atm`; el control reproduce lo publicado (H2 +265, E2S +4.732). Sin ficha previa: elegir una columna con estos números sería ajustar.
- Veces que llega al objetivo completo / total USD — **H2:** 50 % actual 11 / +265 · 50 % a la entrada sin seguir 19 / +1.665 · 60 % (variante del 28/11) 16 / +1.160 · fijo 25 / +1.732. **E2S:** 22 / +4.732 · 29 / +4.928 · 26 / +4.453,50 · 39 / +6.163.
- De las que salieron por stop movido, con stop y objetivo fijos llegaban al objetivo 14 de 22 (H2) y 17 de 26 (E2S); el resto terminaba en stop entero. Pérdidas enteras: H2 18 (50 %) contra 26 (fijo); E2S 20 contra 29.
- La 50K empezando en cada uno de los 162 días (pasa / quema): **E2S solo** 50 % 77 / 0 · sin seguir 77 / 0 · 60 % 78 / 0 · fijo 66 / 15 (y desde el día 1 se quema el día 32). **H2 solo** 50 % 0 / 23; las otras tres 0 / 0. **H2 + E2S** (suma de peores) 75 / 15 · 85 / 23 · 96 / 15 · 80 / 23.
- Por contrato no hay un ganador parejo: en H2 el 50 % actual es el peor en los tres; en E2S es el mejor en JUN (+932 contra +272 / +380,50 / +260,50) y el peor en SEP. Si se quiere cambiar, se fija UNA variante antes y decide un contrato no visto (MNQ 03-26). El bot sigue con el 50 %.

**Variante `T70-v1` — mover el stop al 70 % (pedida por el usuario el 04/12/2026; ficha fijada a las 10:26 ART, ANTES de correr).**
- Pregunta del usuario: «conviene moverlo al 70 % ya que tal vez la probabilidad de cerrar en 50 % es mayor que la de 100 %».
- Qué cambia: solo el disparador. El stop pasa a entrada + 1 tick al llegar al **70 %** del objetivo (hoy 50 %) y sigue a (disparador − 1) ticks, de a 4. Mismas 68 señales `E2S-v1` de los 162 días, mismas plantillas, stop, objetivo, salida 15:55 y comisión 1,00. Es UNA variante: no se prueban 65 %, 75 % ni otras.
- Qué se informa: (a) de las operaciones que llegan al 50 % del objetivo, cuántas llegan al 70 % y al 100 % antes de volver al stop original; (b) T50 / T60 (ya publicada) / T70: motivos de salida, total y por contrato; (c) cuentas 50K y 25K empezando en cada uno de los 162 días (pasa / quema) y la cuenta cerca del límite con la protección del bot; (d) qué operaciones cambian entre T50 y T70.
- Cómo se lee (fijado antes): primero la cuenta (prioridad del usuario: no quemar). T70 queda como CANDIDATA solo si en los 162 días cumple todo: quema 0 en la 50K y en la 25K; no quema más que T50 en la cuenta cerca del límite; pasa al menos tantas veces como T50 en la 50K; y no pierde en ningún contrato en la 50K. Si falla una, se descarta y el bot sigue al 50 %.
- Aunque quede candidata NO se cambia nada: estos 162 días ya se miraron con otras cuatro gestiones (03/12), así que decide un contrato no visto (MNQ 03-26, hay que bajarlo) con la misma regla. Esta lectura no toca el bot ni las plantillas de NinjaTrader.

**RESULTADO `T70-v1` (04/12/2026, 10:40 ART): DESCARTADA por la regla fijada (pierde en JUN en la 50K). El bot sigue al 50 %.** Control: T50 reproduce lo publicado (68 op., +4.732, 77 / 0) y T60 también (+4.453,50, 78 / 0). NO VALIDADO: 68 operaciones.
- **La intuición del usuario es cierta:** de las 68 operaciones, 48 llegan al 50 % del objetivo, 43 al 70 % y 39 al 100 % si el stop no se toca. Con el stop al 50 % terminan en objetivo 22 y en stop movido 26 (más que objetivos).
- **Pero moverlo al 70 % no gana más** (plan 250/350):

| E2S, 68 op. | T50 (actual) | T60 | **T70** | Stop fijo |
|---|---|---|---|---|
| Objetivo / stop movido / stop entero | 22 / 26 / 20 | 26 / 19 / 23 | **30 / 13 / 25** | 39 / 0 / 29 |
| Total USD | +4.732 | +4.453,50 | **+4.676** | +6.163 |
| JUN / SEP / DEC | +932 / +1.225 / +2.575 | +380,50 / +1.276 / +2.797 | **−59 / +2.004 / +2.731** | +260,50 / +3.166 / +2.736,50 |
| Peor racha de pérdidas | 3 op. −768 (38 % del MLL) | 3 op. −768 | **4 op. −1.021 (51 %)** | 8 op. −2.042 (102 %) |
| 50K desde cada día: pasa / quema | 77 / 0 | 78 / 0 | **78 / 0** | 66 / 15 |
| Ídem con la protección del bot: pasa / frenada | 77 / 0 | 78 / 0 | **67 / 11** | 64 / 17 |
| Cuenta cerca del límite, sin protección: pasa / quema | 75 / 7 | 63 / 15 | **55 / 27** | 57 / 30 |
| Ídem con protección: pasa / quema / frenada | 66 / 0 / 26 | 55 / 0 / 31 | **52 / 0 / 34** | 54 / 0 / 40 |

- T50 → T70, operación por operación (50K): cambian 26. 8 stops movidos pasan a objetivo (+2.270); 5 pasan a stop entero (−1.424); 13 siguen saliendo por stop movido pero devuelven más porque el seguimiento queda más lejos (−902). Neto −56.
- **25K (125/175):** T70 +1.769 contra +1.456,50 y gana en los tres contratos (JUN +288 contra −204), pero pasa 70 / quema 0 contra 77 / 0 (con protección 57 pasa / 13 frenadas) y la peor racha es de **7 pérdidas seguidas, −896 = 90 % del MLL** (T50: 5 op., −634, 63 %). Mixto, igual que con T60.
- Contra la regla: quema 0 en 50K y 25K (cumple); cuenta cerca del límite con protección 0 = 0 (cumple, pero pasa 52 contra 66; sin protección quema 27 contra 7); pasa 78 ≥ 77 sin protección (con la protección del bot, 67 < 77); **pierde en JUN en la 50K (−59): NO cumple** → descartada. Cálculo suelto (`t70_v1.py`, fuera del repo), no entra en `mnq.ps1`.

**Salida parcial `PARCIAL-v1` — asegurar una parte con una orden límite y dejar correr el resto (pedida por el usuario el 06/12/2026; ficha fijada a las 17:46 ART, ANTES de correr).**
- Pedido del usuario: «asegurar con sell limit una parte de la ganancia y la otra que siga corriendo; por ejemplo busco una ganancia de 300 en una de 50K y ponemos ya un sell limit a los 200 dólares de ganancia y una vez que pasa eso el stop se va al breakeven». Objetivo que declara: pasar la evaluación lo antes posible. Sigue vigente su prioridad del 03/12: no quemar las cuentas.
- **Lo que ya se sabía al fijar la ficha:** estos 217 días ya se miraron con el stop al 50 % (actual), 60 %, 70 % y fijo, y 162 de ellos con «al 50 % a la entrada, sin seguir». El stop fijo es el que más suma y el que más quema; solo el 50 % no quema ninguna ventana. La salida parcial es una mezcla de cosas ya vistas: **esta lectura orienta, no decide**.
- **Reglas (una sola, con dos formas de leer «que siga corriendo»).** Mismas 104 operaciones `E2S-v1` de los 217 días (cuatro contratos, hasta el 25/11/2026), misma plantilla (stop y cantidad total), mismos costos (comisión 1,00 por MNQ, 1 tick de deslizamiento en stops y salidas por tiempo).
  - **Primer objetivo (TP1):** orden límite a **2/3 de la distancia al objetivo** de la plantilla (los «200 de 300» del usuario), en ticks hacia abajo. Cuenta solo si el precio la atraviesa por 1 tick, igual que el objetivo de hoy.
  - **Cantidad que sale en TP1:** la mitad, redondeada hacia arriba (x2 → 1, x5 → 3, x10 → 5). El resto es la parte que sigue. Con 1 contrato (`Only25K x1`) no hay parcial posible: esa operación se gestiona como hoy (stop móvil al 50 %).
  - **Al ejecutarse TP1:** el stop del resto pasa a entrada + 1 tick (el «breakeven» de la regla actual) y **no sigue al precio**.
  - **P1:** el resto sale en el objetivo completo de la plantilla. **P2:** el resto no tiene objetivo: sale por el stop en la entrada o a las 15:55 ET.
  - Antes de TP1 todo usa el stop original. Salida 15:55 ET para todo.
- **Qué se informa:** (a) cada parte por separado (la que asegura y la que sigue); (b) T50 actual contra P1 y P2: motivos, total, por contrato, peor racha; (c) cuentas 50K y 25K empezando en cada uno de los 217 días (pasa / quema / sin terminar, mediana de días) y **velocidad**: de los inicios con al menos 60 y 120 días por delante, cuántos pasan dentro de 60 y de 120 días; lo mismo con la protección del bot; la cuenta cerca del límite.
- **Cómo se lee (fijado antes).** Primero no quemar, después la velocidad. P1 o P2 queda **CANDIDATA** solo si en los 217 días cumple todo: quema 0 en la 50K (como T50); pasa al menos tantas veces como T50; pasa más inicios que T50 dentro de 60 **o** de 120 días; y no pierde en más contratos que T50 (T50 pierde solo en MAR). Si falla una, se descarta y el bot sigue como está.
- **Aunque quede candidata no se cambia nada:** decide una muestra no vista con esta misma regla. Hoy no hay contrato no visto disponible (MNQ 12-25: el servidor entregó solo 3 días), así que serían días nuevos desde el 07/12/2026. El bot actual envía una entrada con un stop y un objetivo: la salida parcial pide una versión nueva del bot (dos objetivos) y volver a ensayarla en Playback. Esta lectura no toca el bot ni las plantillas de NinjaTrader. Cálculo suelto (`parcial_v1.py`, fuera del repo).

**RESULTADO `PARCIAL-v1` (06/12/2026, 17:55 ART): P1 y P2 DESCARTADAS por la regla fijada (en la 50K queman, pasan menos veces y no pasan más rápido). El bot sigue como está.** Control: T50 reproduce lo publicado (104 op., +3.928,50, 132 / 0 / 85). NO VALIDADO: 104 operaciones, cuatro contratos ya vistos.

| E2S, 104 op., 50K 250/350 | T50 (actual) | **P1** (resto al objetivo) | **P2** (resto sin objetivo) |
|---|---|---|---|
| Total USD | +3.928,50 | **+3.635,50** | **+3.871,50** |
| Ganan / pierden (media) | 66 (+198) / 38 (−241) | 61 (+239) / 43 (−255) | 61 (+243) / 43 (−255) |
| Stops enteros | 36 | **43** | **43** |
| DEC / JUN / MAR / SEP | +2.575 / +932 / −803,50 / +1.225 | +2.145 / +574,50 / −659,50 / +1.575,50 | +2.953 / +755 / −789,50 / +953 |
| Peor racha de pérdidas | 4 op. −773 (39 % del MLL) | **5 op. −1.269,50 (63 %)** | 5 op. −1.269,50 (63 %) |
| Desde cada uno de los 217 días: pasa / quema / sin terminar | 132 / 0 / 85 | **89 / 34 / 94** | **75 / 39 / 103** |
| Ídem con la protección del bot: pasa / quema / frenada | 109 / 0 / 23 | 85 / 0 / 41 | 72 / 0 / 42 |
| Pasa dentro de 60 días (158 inicios) | 16 | 11 (y quema 14) | 8 (y quema 39) |
| Pasa dentro de 120 días (98 inicios) | 45 | 45 (y quema 34) | 36 (y quema 39) |
| Cuenta cerca del límite con protección: pasa / frenada | 69 / 78 | 59 / 78 | 53 / 95 |

- **Por qué no mejora (T50 → P1, operación por operación):** 15 operaciones que hoy salen por stop movido llegan al objetivo con la parte que sigue (+3.262,50). Se paga con: las 29 que hoy cobran el objetivo entero cobran menos porque la mitad sale a 2/3 (−1.780,50), y **7 que hoy salen casi en cero pasan a stop entero (−1.936,50)**, porque con TP1 a 2/3 el stop original queda sin mover hasta el 67 % del objetivo; hoy toda la posición queda protegida al 50 %. Neto −293. Es el mismo efecto que T60 y T70: proteger más tarde = más stops enteros = rachas más hondas.
- Cada parte por separado (P1): la que asegura +1.586 (61 TP1, 43 stops); la que sigue +2.049,50 (44 objetivos, 17 a la entrada, 43 stops).
- **25K (125/175), solo informativo:** con `Only25K x1` no hay parcial (46 de 104 operaciones). P1 +1.057,50 contra +441; pasa 91 / quema 42 contra 83 / 46; dentro de 60 días 28 contra 23. Mejora algo y sigue quemando 42 de 217 inicios sin la protección; signo contrario al de la 50K: mixto, no es base para cambiar nada.
- **Velocidad con la gestión actual (dato que responde al objetivo del usuario):** media +37,77 por operación y una operación cada dos días; pasa dentro de 60 días en 16 de 158 inicios (10 %) y dentro de 120 en 45 de 98 (46 %); mediana 110 días. Ninguna de las seis gestiones miradas (50 %, 60 %, 70 %, fijo, P1, P2) pasa más rápido sin quemar.
- Días posteriores a la muestra (01/12 al 04/12, 4 evaluables; no deciden): 2 operaciones E2S, las dos STOP, −506 en la 50K con cualquiera de las tres gestiones.
- Contra la regla: quema 0 en la 50K → **no cumple** (P1 34, P2 39); pasa al menos 132 → no cumple (89, 75); más inicios dentro de 60 o 120 días → no cumple (11 y 45 contra 16 y 45; 8 y 36); contratos perdedores → cumple (solo MAR). Descartadas.

**Lectura `VEL-30` — stop al 80 % y evaluación en 30 días (pedida por el usuario el 06/12/2026; fijada a las 17:58 ART, ANTES de correr). Orienta, no decide.**
- Pedido del usuario: «tendríamos que mover ese 50 % al 80 %» y «el período de evaluación tenemos que hacer que dure mucho menos, diría 30 días en lo posible; no sé si ajusta la ganancia que buscamos».
- **Predicción escrita antes de correr (T80):** 80 % queda entre 70 % y stop fijo, que ya se midieron en estos 217 días. Espero: más stops enteros que T70 (44) y menos que fijo (50); ventanas quemadas en la 50K entre 52 (T70) y 70 (fijo); total entre +4.237 y +6.008,50. Si sale fuera de ese rango, se revisa el cálculo antes de leerlo.
- **(1) T80:** mismas 104 operaciones `E2S-v1`, mismas plantillas; el stop pasa a entrada + 1 tick al 80 % del objetivo y sigue a (disparador − 1) ticks de a 4. Se informa al lado de T50, T70 y fijo: motivos, total, por contrato, peor racha, cuenta desde cada día y cuántos inicios pasan dentro de 30 / 60 / 120 días. Regla: la misma de T70-v1 (quema 0 en la 50K, pasa al menos como T50, no pierde en más contratos); si falla, descartada.
- **(2) ¿Qué haría falta para pasar en 30 días?** Con la gestión actual (T50) se multiplica el tamaño de cada operación por 1, 1,5, 2, 3 y 4 (neto y peor flotante por ese factor; equivale a planes 250/350, 375/525, 500/700, 750/1.050 y 1.000/1.400) y se cuenta, de los inicios con al menos 30 días por delante, cuántos pasan y cuántos se queman dentro de 30 días (y de 60). Reglas de la 50K sin cambios (MLL 2.000 con cierre, DLL 1.200, consistencia 40 %, objetivo 3.000). No es una propuesta de plan: es la cuenta de cuánto riesgo cuesta la velocidad. Regla propia del usuario que sigue vigente: nada de ajustar parámetros para llegar a un objetivo en USD.
- Cálculo suelto (`vel30_v1.py`, fuera del repo). No toca el bot ni las plantillas.

**RESULTADO `VEL-30` (06/12/2026, 18:05 ART): T80 DESCARTADA (quema 52 de 217 inicios en la 50K); con el tamaño actual la 50K no pasó en 30 días en ninguno de los 188 inicios. El bot sigue como está.** Controles: T50 (+3.928,50, 132 / 0 / 85), T70 (+4.237, 81 / 52 / 84) y fijo (+6.008,50, 66 / 70 / 81) reproducen lo publicado. NO VALIDADO.
- **Predicción contra resultado (T80):** stops enteros 46 (previsto entre 44 y 50: sí); ventanas quemadas 52 (previsto entre 52 y 70: sí, en el borde); **total +4.127, por debajo del rango previsto (+4.237 a +6.008,50) por 110**. Revisado: el mismo código reproduce exactamente T50, T70 y fijo, y los motivos suman 104 (44 objetivos + 46 stops + 14 stops movidos). El error fue de la predicción: supuse que el total crece siempre al mover el stop más tarde, y no es así (T60 +4.191,50 / T70 +4.237 / T80 +4.127); son diferencias de ruido.

| E2S, 104 op., 50K 250/350 | T50 (actual) | T70 | **T80** | Stop fijo |
|---|---|---|---|---|
| Objetivo / stop movido / stop entero | 29 / 39 / 36 | 42 / 18 / 44 | **44 / 14 / 46** | 54 / 0 / 50 |
| Total USD | +3.928,50 | +4.237 | **+4.127** | +6.008,50 |
| DEC / JUN / MAR / SEP | +2.575 / +932 / −803,50 / +1.225 | +2.731 / −59 / −439 / +2.004 | **+2.705 / −80 / −738 / +2.240** | +2.736,50 / +260,50 / −154,50 / +3.166 |
| Peor racha de pérdidas | 4 op. −773 (39 % del MLL) | 5 op. −1.269,50 (63 %) | **6 op. −1.531,50 (77 %)** | 8 op. −2.042 (102 %) |
| Desde cada día: pasa / quema / sin terminar | 132 / 0 / 85 | 81 / 52 / 84 | **82 / 52 / 83** | 66 / 70 / 81 |
| Con la protección del bot: pasa / frenada | 109 / 23 | 67 / 66 | **64 / 70** | 64 / 72 |
| Dentro de 30 días (188 inicios): pasa / quema | 0 / 0 | 0 / 0 | **0 / 0** | 20 / 13 |
| Dentro de 60 días (158 inicios): pasa / quema | 16 / 0 | 33 / 34 | **38 / 34** | 59 / 50 |
| Dentro de 120 días (98 inicios): pasa / quema | 45 / 0 | 41 / 52 | **44 / 52** | 28 / 70 |

- Contra la regla: T80 quema 52 (no cumple), pasa 82 contra 132 (no cumple) y pierde en dos contratos, JUN y MAR, contra uno (no cumple). 25K con T80: +1.362,50, pasa 92 / quema 42, peor racha 7 pérdidas = 90 % del MLL.
- **(2) Pasar en 30 días, con la gestión actual.** Base: 104 operaciones en 217 días (0,48 por día), media +37,77 por operación = +18,10 por día de mercado; a ese ritmo 3.000 son 166 días. Para 30 días harían falta unos 100 por día: 5,5 veces más.

| Tamaño (plan) | Stops seguidos que agotan el MLL | Dentro de 30 días: pasa / quema (de 188) | Dentro de 60 días: pasa / quema (de 158) | Desde cada día: pasa / quema / sin terminar |
|---|---|---|---|---|
| x1 (250/350, actual) | 7,9 | 0 / 0 | 16 / 0 | 132 / 0 / 85 |
| x1,5 (375/525) | 5,3 | 14 / 19 | 53 / 46 | 112 / 46 / 59 |
| x2 (500/700) | 4,0 | 53 / 49 | 73 / 64 | 113 / 75 / 29 |
| x3 (750/1.050) | 2,6 | 70 / 104 | 61 / 97 | 85 / 109 / 23 |
| x4 (1.000/1.400) | 2,0 | 70 / 118 | 48 / 110 | 77 / 125 / 15 |

- Con la protección del bot las quemas pasan a «frenada» (cuenta viva que ya no puede abrir con ese plan): x2 pasa 74 / frenada 118; x4 pasa 43 / frenada 165.
- **Lectura:** pasar en 30 días no sale de mover el stop ni el objetivo; sale de arriesgar más por operación, y ahí por cada cuenta que pasa en 30 días se quema otra (x2: 53 contra 49) o más (x3: 70 contra 104). El máximo que se vio es 37 % de inicios que pasan en 30 días, con 55 % o más quemados. Ventanas solapadas sobre 104 operaciones ya vistas: descriptivo.

**Historia más larga — qué hay y para qué sirve (06/12/2026, 18:40 ART). Pedido del usuario: «ahora que tenemos más días para testing… encontrar otras entradas y oportunidades», sin modificar lo que hay.**
- **Qué datos existen** (disco de NinjaTrader, solo lectura): **ticks** del 08/12/2025 al 04/12/2026 (el servidor guarda cerca de un año; por eso MNQ 12-25 vino casi vacío). **Minutos**: MNQ 12-25 completo (11/09 al 15/12/2025, 87 archivos) y un tramo de MNQ 09-25 (26/08 al 14/09/2025); los contratos más viejos habría que bajarlos. **Diario**: todos los contratos desde 2019. La muestra con ticks sigue siendo de **217 días evaluables y 104 operaciones E2S** (no 104 días).
- **Lector de minutos nuevo** (`ncd_minutos.py`, formato de `db\minute\<contrato>\AAAAMMDD.Last.ncd` deducido y validado contra las capturas de `MNQHistoria`): de 74.879 minutos RTH presentes en los dos lados, **74.858 con apertura, máximo, mínimo y cierre idénticos** (99,97 %); 0 archivos rechazados; MNQ 12-25: 1.560 de 1.560. Las 21 diferencias son casi todas el minuto 15:59 ET de un viernes: la serie de ticks trae una operación lejos del precio que la serie de minutos no trae (ej. 05/06/2026: mínimo 28.828,25 con ticks contra 29.005,50 con minutos).
- **Efecto de esa diferencia en E2S:** en 3 de 217 días la referencia «máximo / mínimo de ayer» cambia según la fuente (08/06: mínimo 28.828,25 contra 28.973,75; 21/09: máximo 29.960,25 contra 29.938; 26/10 solo U). Queda anotado; no se cambió nada.
- **Calibración antes de usar minutos para E2S (los 217 días conocidos; no se miró ningún resultado de MNQ 12-25):** las señales con minutos son **idénticas** a las de segundos (105 de 105: mismo día, lado, entrada y riesgo). **Las salidas no:** la 50K da +3.928,50 con segundos y, con minutos, **−3.697,50** (regla conservadora de BT-v1 en el minuto de la ruptura) o **+1.119** (sin mirar ese minuto); 15 a 21 operaciones de 104 cambian de motivo. Causa: el stop de E2S es 2U (dos rangos típicos de un minuto) y el stop móvil se dispara dentro de la misma vela; con una vela por minuto no se sabe qué pasó primero.
- **Conclusión: NO se corrió la prueba ciega de E2S sobre MNQ 12-25 con minutos**, porque el método da un resultado que no es el real ni en los días conocidos. Los minutos sirven para saber **cuándo y dónde** hubo señal, y para medir entradas cuyo stop y objetivo sean anchos frente a una vela de un minuto o que salgan por horario; no sirven para gestiones ajustadas como las plantillas actuales.
- Scripts y salidas en `AMT-PALACIO\investigacion\` (fuera del repo): `ncd_minutos.py`, `e2s_minutos.py`, `e2s_min_calibracion.txt`, y los de PARCIAL-v1, VEL-30, T70-v1 y CUENTAS-v1.

**Prueba ciega con MNQ 06-26: H2 no se confirma; E2S gana, pero no cumple la ficha por la letra (03/12/2026, 11:45 ART).**
- Contrato nuevo completo: 58 días evaluables (17/03 al 11/06). **H2 −655** en 18 operaciones. **E2S +932** en 25. Ver *Prueba ciega — MNQ 06-26*.
- Con los tres contratos (162 días): H2 solo +265 y quema la 50K el día 85; E2S solo +4.732 y pasa el día 91.
- La cuenta H2 + E2S se quema el día 32 por USD 8,50 con la regla conservadora de la ficha; con el orden real de las operaciones no se quema. Falta la decisión del usuario sobre E2S en el bot.
- Los números de *Pase 50K — PASE-v1* y de *Candidatos* que figuran más abajo con 104 días son los anteriores a esta carga; los vigentes están en `evidencia\pase_50k.txt` y `evidencia\candidatos_resultados.txt`.

**Bot 0.3.1 y primer vistazo a MNQ 06-26 (03/12/2026, 10:56 ART). Instalado y compilado; hay que volver a habilitar la estrategia.**
- **El usuario puso el bot en un gráfico de MNQ JUN26** (cargó del 31/05 al 18/06). Primera corrida del E2S del bot con datos reales: **coincide con `candidatos.py` en 12 de 12 días** usando los ticks del disco de NinjaTrader (`tools\bot_disco.py`, ahora dentro de `mnq.ps1 bot`).
- **Lo que dio junio (días válidos, 02/06 a 11/06: 8 días):** H2 4 operaciones −422,50; E2S 2 operaciones −238; total **−660,50**. Es el primer dato ciego y es negativo, pero son 8 días: por la ficha de la prueba ciega, con menos de 30 es **insuficiente**. Falta cargar el contrato entero con `MNQHistoria`.
- **0.3.1:** en un contrato viejo el bot contaba también los días posteriores a su reemplazo (del 12/06 en adelante sumaban otros −511). Ahora los saltea, igual que `MNQHistoria`.
- **Contraste:** `mnq.ps1 bot` ya no compara una gráfica de un contrato con la historia de otro (falsa diferencia del 15/06), y lo que el bot recorre fuera de la historia del backtest figura como "fuera de la historia", no como "solo bot".

**Bot 0.3.0: H2 + E2S en modo Observar (03/12/2026, 10:02 ART).**
- `MNQBotH2` 0.3.0 suma **E2S-v1** (ruptura del máximo o mínimo de ayer, a favor) **solo en modo Observar**: no tiene ningún camino de órdenes. Los dos setups se suman en la 50K simulada. Propiedad *Sumar E2S* (encendida de fábrica).
- `probar` da TODO OK: el detector de E2S en C# coincide con `candidatos.py` en 400 días sintéticos (evento, plantilla, salida, USD y lo peor), con control negativo; precompilación con 0 errores.
- **No probado todavía:** E2S del bot con datos reales. Después del F5: habilitar la estrategia, esperar la carga y correr `mnq.ps1 bot`, que compara H2 con `backtest_operaciones.csv` y E2S con `candidatos_operaciones.csv`.

**Más oportunidades que H2 solo (03/12/2026).**
- **El bot en modo Observar corrió en la gráfica:** 18 días evaluables (04/11 a 02/12), 4 operaciones, +465 USD, las 4 idénticas al backtest (`evidencia\bot_contraste_OBSERVAR_MNQ_DEC26.txt`).
- **Noche `ON-v1`:** el precio rechaza el máximo o el mínimo de la noche el **48 %** de las veces (51 de 106): igual que el azar en los dos contratos. Ver *Noche — ON-v1*.
- **Candidatos `CAND-v1`:** de los tres estudios pasados a operaciones, solo **`E2S-v1`** (ruptura del máximo o mínimo de ayer, a favor) cumple la regla fijada de antemano: +3.800 USD en 104 días con plantillas 250/350, gana en los dos contratos, y H2 + E2S pasa la 50K el día 65. **NO VALIDADO y no es una prueba ciega.** Operar la noche en contra pierde; E1-v2 no entra en las plantillas. Ver *Candidatos — CAND-v1*.
- **Falta:** probar E2S en un contrato que nunca se miró (MNQ 06-26). Sumarlo al bot en modo Observar ya está hecho (0.3.0).

**Pase 50K y bot H2 (03/12/2026).**
- **Análisis `PASE-v1`:** con H2 solo, en 60 días la chance de pasar es de alrededor del 1 %. En el backtest (104 días evaluables, 15/06 a 25/11), H2 dio +920 USD con 250/350 y +1.125 con 150/250, en 33 operaciones. Ver *Pase 50K — PASE-v1*.
- **`MNQBotH2` 0.2.0:** el usuario pidió que **no abra posiciones**. De fábrica está en modo **Observar**: no envía ninguna orden, simula la del plan con las reglas del backtest y muestra en la gráfica cuánto habría ganado y en cuántos días (50K simulada desde 50.000). `probar` da TODO OK y la precompilación, 0 errores. Instalado y compilado por NinjaTrader el 03/12 (08:11). Ver *Bot `MNQBotH2`*.

**Menos texto en la gráfica (01/12/2026, 19:55 ART): MNQMapa 0.3.5, MNQH2 0.1.2, MNQLucidGuard 0.3.3, MNQBigTrades 0.2.3 y MNQFootprint 0.3.1. Instalados y compilados por NinjaTrader (19:51:31); falta F5 en la gráfica.**
- **Pedido del usuario** (con una captura de la gráfica de operación): "es más texto que otra cosa"; reducirlo.
- **Lo que había:** cinco bloques de texto y una etiqueta al lado de cada burbuja. Arriba a la izquierda se dibujaban tres paneles uno encima del otro: el de `MNQFootprint` y **dos de `MNQBigTrades`**. El espacio de trabajo guardado el 30/11 tiene dos `MNQBigTrades` con los mismos parámetros: dibujan las mismas burbujas y el mismo texto encimados, y cada una lee todos los ticks. **Hay que sacar una** (lo hace el usuario: *Indicadores*).
- **Ahora, con el panel en *Compacto* (el que tiene la gráfica):**
  - `MNQBigTrades` y `MNQFootprint`: sin panel, salvo que haya un aviso. La forma de la orden (▲12, ×93, ■) ya no se escribe al lado de la burbuja: está en el recuadro que aparece al pasar el mouse.
  - `MNQLucidGuard`: un renglón mientras todo está en orden. Con una posición abierta, un aviso o un error vuelven los cinco renglones.
  - `MNQMapa`: dos renglones (dónde abrió respecto del valor de ayer, y E1/E2). La noche y anteayer pasan a *Completo*. Las etiquetas de E1 se acortan ("E1 objetivo …", "E1 stop A …").
  - `MNQH2`: "terminado sin operación" en un renglón; la aceptación en la gráfica, en un renglón (las plantillas siguen en el panel mientras la orden vive y en la alerta).
  - Todo lo que se sacó sigue en *Completo*. No cambian reglas, cálculos ni registros.
- **Verificado:** `probar` da TODO OK (precompilación de todo el código, 0 errores). El renglón único del guardián tiene 7 pruebas nuevas: sale solo cuando no hay posición, ni aviso, ni error, y si en horario no entra otra operación vuelven los cinco renglones.
- **Sin verificar:** cómo queda en la gráfica. El texto de los otros cuatro no tiene prueba automática.

**Zonas de volumen, solo las más relevantes (30/11/2026, 20:55 ART): `MNQFootprint` 0.3.0, instalada, corriendo en la gráfica y contrastada.**
- **Pedido del usuario:** las zonas marcadas eran muchas (85 en la gráfica); dejar las más relevantes.
- **Qué cambió (`ZS-v0.1`):** quedan a la vista hasta 5 zonas por sesión: las de más contratos entre las que el precio todavía no volvió a tocar. Cuando el precio vuelve a una, queda 15 minutos como contorno y después su lugar lo toma la siguiente. Las zonas no cambian (`ZV-v0.1`) y el registro las sigue guardando todas. Con *Zonas a la vista por sesión* = 0 se ve todo, como en la 0.2.0.
- **Por qué no "las más grandes" a secas:** en las 3 sesiones cargadas, de las 15 zonas más grandes (5 por sesión), 14 son de la primera hora de la sesión regular y a 14 el precio ya volvió. Quedaban contornos viejos y se perdía la del 30/11 a las 12:33 (26.909–26.912,75; 3.328 contratos), que sigue sin probar.
- **En la gráfica, a las 20:53:** 3 rectángulos en lugar de 85: 26.909–26.912,75 (30/11), 26.250–26.253,75 (27/11) y 25.320 (25/11). Entre las 18:33 y las 20:37 el precio volvió a 5 de las 9 que estaban sin probar.
- **Verificado:** `probar` da TODO OK. La selección del indicador y la hecha aparte en Python coinciden ventana por ventana en la captura sintética (4 juegos de parámetros) y con cada tick del 24/11 (1.379 minutos). Dentro de NinjaTrader: las 85 zonas siguen iguales a las del disco y las 3 que el indicador dejó a la vista son las que salen de aplicar la regla a su propio registro.
- **Medido** (`evidencia\footprint_zonas.txt`: 11 sesiones, gráfica de 5 días, mínimo 700): rectángulos a la vez, mediana 286 con todas, 14 con solo las sin probar, 10 con la regla (5 del día; el resto es de días anteriores y suele quedar lejos del precio). **Son pocas a la vez, no pocas en total:** a lo largo de un día pasan por la pantalla 30 de las 52 zonas del día.
- **Sin verificar: el dibujo.** Nadie describió todavía cómo se ven los rectángulos ni las etiquetas. Ver el paso 0.
- **Sigue valiendo:** la huella (`FP-v0.1`) está verificada dentro de NinjaTrader (5.102 velas históricas iguales a los ticks del disco en cada celda; 11.080.978 contratos). Una zona es un hecho, no una señal: **no está medido** qué hace el precio cuando vuelve, ni que las zonas más grandes o las sin probar se comporten distinto de las demás.

**Libro de órdenes (30/11/2026, 16:55 ART): hoy no llega.** El usuario mostró una imagen con una "Big Order" marcada sobre un mapa de calor: es una orden que espera en el libro, no una ejecución. Sale de otro dato, la profundidad de mercado, que solo existe en vivo.
- `MNQBigTrades` 0.2.2 pide el libro y guarda una foto por segundo (todavía no dibuja nada). Instalada y corriendo desde las 16:48.
- **Medido:** en los primeros 5 minutos en vivo llegaron 15.617 ejecuciones y **0 eventos del libro**. En las capturas viejas: la noche del 26/11 sí llegaba (5.681.605 eventos del libro en una captura con 90.721 ejecuciones); el 27/11 a la mañana, 0.
- La conexión es del mismo tipo en todas esas capturas. Qué cambió entre el 26 y el 27 no se ve desde acá. Comprobación gratuita: abrir un SuperDOM de MNQ y ver si muestra varios niveles con cantidades o solo el mejor bid y ask.
- Si algún día llega, queda registrado solo en `evidencia\bigtrades_libro_<instrumento>_<fecha>.csv` y `mnq.ps1 bigtrades` arma `bigtrades_libro.txt`. Ver *Big Trades*.

**Big Trades 0.2.1 (30/11/2026, 16:30 ART): órdenes agrupadas, instalada y corriendo.** Con la 0.1 en la gráfica se veían pocos contratos (burbujas de 20 a 50) y decían poco. La causa está medida: en MNQ el 97 % de los eventos Last es de 1 contrato y el mayor evento individual de cada sesión tuvo entre 82 y 351. Una orden agresiva grande llega partida en decenas o cientos de eventos seguidos.
- **Qué cambia:** `MNQBigTrades` 0.2.0 suma las ejecuciones seguidas del mismo lado (cada una a no más de 50 ms de la anterior) y marca la orden entera. La burbuja dice los contratos y, además, cuántas ejecuciones fueron, cuántos precios barrió y de dónde a dónde. La mayor de cada sesión sumó entre 403 y 1.362 contratos.
- **Predeterminado: umbral 200, pausa 50 ms.** Da ≈13 marcas por hora en la apertura y ≈5 en el resto de la RTH (10 sesiones, 12–25/11). La marca por ejecución individual de la 0.1 sigue disponible en *Qué marcar*.
- **Verificado fuera de NinjaTrader:** `probar` da TODO OK. El detector del indicador y la versión hecha aparte en Python dan las mismas marcas con cada tick del 24/11: 54 = 54, con los 31 campos iguales.
- **Vivo contra histórico:** los sellos de hora salen de relojes distintos, así que al recargar la gráfica algunas marcas en vivo cambian. Con 50 ms, en la única muestra en vivo que hay (nocturna), 60 de 62 marcas ≥ 50 del histórico salieron idénticas en vivo, y las 11 de ≥ 100 también.
- **Instalada y corriendo (0.2.1).** El usuario pidió instalarla al terminar su sesión. NinjaTrader la compiló a las 16:01:45 y la gráfica de MNQ 12-26 se recargó a las 16:05: 9.904.154 ticks históricos, 110 marcas, sin errores.
- **Gráfica contra disco:** las 110 marcas que escribió la gráfica son las mismas que salen de los ticks del disco (28.675 contratos, 18 campos iguales en cada una). `evidencia\bigtrades_contraste_grafica_MNQ_DEC26_g200_p50.txt`.
- **Falta verla:** el dibujo, el recuadro al señalar una burbuja y la legibilidad junto a MNQMapa.
- **Falta medir vivo contra histórico en la sesión regular.** La 0.2.1 guarda cada marca formada en vivo en `…_g200_p50_vivo.csv`, que no se reescribe al recargar. Hasta las 16:30 no se formó ninguna en vivo (51.457 eventos, tarde tranquila). Ver *Big Trades* y el paso 0.

**Big Trades (30/11/2026, 12:10 ART).** `MNQBigTrades` 0.1.0 corrió en NinjaTrader (MNQ 12-26, umbral 20) y se cerró con dos comprobaciones.
- **Gráfica contra captura:** en el tramo que la gráfica tenía cargado en común con la captura (24/11 18:00 ET → 26/11 21:00 ET), 470 = 470 marcas con la misma hora, precio y cantidad; lado: 0 diferencias. RTH del 25/11: apertura 67 = 67, resto 196 = 196.
- **Sesión del 24/11:** la gráfica no la tenía cargada (5 días). Con los ticks del disco de NinjaTrader, los mismos de los que la gráfica arma su serie: 78 = 78 en la apertura y 131 = 131 en el resto de la RTH. **Falta** cargar la gráfica con 7 días para tener ese contraste desde el CSV de la gráfica.
- **Defecto encontrado y corregido en la 0.1.1:** con el indicador en más de una gráfica a la vez, el CSV de marcas quedó con filas repetidas (una marca, tres filas). En la pantalla no se duplicó nada. La 0.1.1 deja un solo escritor por instrumento y umbral. `probar` da TODO OK; **no está instalada** (instalar hace compilar a NinjaTrader y la sesión regular estaba abierta): `mnq.ps1 instalar`.
- **Estudio del VAL:** recuperadas 13 de 13 sesiones con el tick exacto. Evento del toque ≥ 20 contratos: 0 casos. Menor a 20: 13 casos, 7 cierres dentro del valor. No hay comparación posible.
- **Falta ver:** el recuadro al señalar una burbuja y la legibilidad junto a MNQMapa. Ver *Big Trades*.

**Visual (30/11/2026, 10:15 ART).** MNQMapa 0.3.4:
- el perfil de hoy va a la izquierda, en violeta y gris, y el de ayer a la derecha;
- POC, VAH y VAL de ayer, en violeta claro, llenos y más gruesos;
- máximo y mínimo de la noche, en lila claro punteado de 2 píxeles;
- colores y grosores configurables desde las propiedades.

NinjaTrader lo compiló solo a las 10:14:36; la DLL contiene la 0.3.4 y sus propiedades. **Falta** "Recargar NinjaScript" y verlo en la gráfica.

**Estado (30/11/2026, 10:00 ART).** MNQMapa 0.3.3 y MNQLucidGuard 0.3.2.
- **Compilación:** NinjaTrader las compiló solo a las 09:53:32, con el editor abierto. La `NinjaTrader.Custom.dll` contiene los textos y tipos nuevos.
- **Falta:** "Recargar NinjaScript" en la gráfica, verlas y hacer los ensayos de Sim101.
- **Cambios:**
  - renglón Estudios con los conteos de E1-v2 (100 · 44 · 22 · 34, sin 55 %);
  - rótulo "Stop A teórico de E1-v2";
  - reingreso de la RTH con la hora de cada hecho;
  - hechos publicados al instante, no al cierre del minuto;
  - el guardián compara el riesgo con el plan elegido.
- **Correcciones del informe:**
  - 22/07: el máximo nocturno quedó a 3 ticks del POC, no a 1;
  - 11/08: tuvo 3:29:35;
  - con al menos 3 h, 20; con al menos 3 h 30 min, 19;
  - a favor ≤ 0,30 y en contra ≥ 0,47 a la vez: 7 de 20.
- Ver *E1-v2*, *Contexto AMT* y *Guardián*.

**Estado anterior (30/11/2026, 09:25 ART).**
- **Paneles cortos:** MNQMapa 0.3.2, MNQH2 0.1.1 y MNQLucidGuard 0.3.1. El usuario compiló y vio la versión anterior el 30/11: los paneles del mapa y del guardián se pisaban y tenían renglones de toda la pantalla.
- **Ahora, en *Compacto*:**
  - cada panel muestra solo lo que no está dibujado;
  - el mapa ocupa como mucho la mitad del ancho;
  - el renglón de indicadores de la gráfica muestra nombres cortos.
- **Lo largo pasa a *Completo*:** históricos de los estudios, backtest de H2 y niveles en texto.
- **Verificación:**
  - la lectura de contexto breve es idéntica en C# y en Python en 400 casos sintéticos y en las 110 fechas reales;
  - `probar` da TODO OK.
- **Pendiente:** instalados a las 09:23, **falta F5** y verlos en la gráfica. Ver *Gráfica de operación*.

**Estado anterior (29/11/2026, 20:30 ART).** Guardián 0.3.0: cobertura verificada por órdenes y panel en tres preguntas. MNQMapa 0.3.1: lectura de contexto a las 09:30 (CTX-v1) y E1-v2 en la gráfica (objetivo y stop A; sin la mitad del IB). E1-v2 congelado (stop A, elegido antes de septiembre): DEC 68 % (26/38), SEP 64 % (18/28); referencia 55 %; NO VALIDADO. Instalados a las 20:28; **falta F5** y verlos en NinjaTrader y en Sim101. Ver *Guardián 0.3.0*, *E1-v2* y *Contexto AMT*.

**Estado anterior (29/11/2026, 19:45 ART).** Septiembre (MNQ 09-26) cargado y verificado: 110 sesiones en total. Fuera de muestra, **H2 se repite** (+0,34 R; plantillas en positivo), **H3 pierde**, **E1 no se repitió** y **E2 se repite con pocos casos**. Nada está validado todavía. Ver *Prueba fuera de muestra con MNQ 09-26*. **Nuevo: indicador `MNQH2`** (H2 en vivo, sin órdenes): avisa la aceptación con la orden límite y la plantilla, y la ejecución. Instalado el 29/11; **falta F5** y verlo en la gráfica.

**Estado anterior (27/11/2026, 19:05 ART).**
- **v0.5.0:** compilada en NinjaTrader (F5 el 27/11 a las 11:22) y ya generó una captura con barras de minuto y niveles.
- **Lucid:** plantillas ATM en NinjaTrader: `Only50K xN` para las 50K y `Only25K xN` para la 25K (19:22; las de 50K se llamaban `MNQAMT Lucid xN`, quedaron en `backups\`). El guardián v0.1.0 compiló (F5 a las 18:36) y el usuario lo vio funcionar en Sim101 con el mercado cerrado. La **v0.2.0** suma la 25K, varias cuentas a la vez y el aviso de plantilla equivocada; está instalada pero **falta F5**. Ver *Lucid*.
- **Backtest:** `mnq.ps1 backtest` listo (BT-v1, con señales H1-v2). Falta la historia: ver paso 2a.
- **Gráfica:** indicador `MNQH1` (H1-v2, sin órdenes) instalado el 27/11.
- **Paneles:** los indicadores tienen la propiedad **Panel** (*Compacto* por defecto, *Completo* u *Oculto*). Versiones: MNQDataProbe 0.5.1 (la captura no cambia), MNQLucidGuard 0.2.1 y MNQH1 0.1.1.
- **Mapa AMT:** indicador `MNQMapa` (histogramas de volumen, niveles y VWAP; sin órdenes). El usuario lo vio dibujar el 27/11: los niveles del 26/11 en pantalla son los mismos que los de la captura con Tick Replay. La 0.1.1 agranda la letra. La **0.2.0** suma las líneas y el estado de los estudios E1/E2 (instalada el 28/11 a las 17:14; **falta F5** y verla dibujar).
- **Hito en curso — backtest que se entiende en la gráfica (28/11):**
  - `MNQBacktest` 0.1.0 dibuja cada operación simulada sobre las velas;
  - `MNQHistoria` carga la historia sola, día por día. La 0.1.0 corrió en NinjaTrader y completó el contrato: 53 sesiones.
  - **`MNQHistoria` 0.2.0** escribe también **barras de 1 segundo** del horario RTH. El backtest las usa para resolver los minutos ambiguos. Corrió en NinjaTrader el 28/11: 55 días, 146,5 M operaciones, 1,26 M segundos, 0 errores.
- Ningún indicador envía, cancela ni modifica órdenes. Nada de lo medido demuestra una ventaja de mercado.

## Gráfica de operación (qué dejar para que quede prolija)
MNQ 12-26, 1 minuto, *Días a cargar* = 3. Tres indicadores, más `MNQBigTrades` si se quieren ver las órdenes grandes (`MNQFootprint` también puede ir acá: las zonas de volumen se ven con las velas juntas; para leer los números de las celdas conviene una gráfica aparte, ver *Huella*); el VAH, el VAL y el POC de ayer los dibuja únicamente el mapa.

| Indicador | Ajustes | Panel *Compacto* (01/12) |
|---|---|---|
| `MNQMapa` | *Nodos de ayer (HVN / LVN)* = no | Abajo a la derecha. 2 renglones: dónde abrió respecto del valor de ayer (con distancias en ticks) y E1/E2 de hoy; uno más ("RTH:") si abrió debajo del VAL de ayer. Etiquetas cortas en las líneas de E1. |
| `MNQH2` | *Dibujar valor de ayer y umbral de salida* = no<br>*Mostrar días anteriores* = no | Arriba a la derecha. 1 renglón con el estado de cada lado, o "terminado sin operación"; 2 con orden armada o ejecución. En la gráfica, la aceptación en 1 renglón. |
| `MNQLucidGuard` | Uno solo, leyendo Sim101 | Abajo a la izquierda. 1 renglón mientras todo está en orden; 5 (cuenta y estado; márgenes y horario; las tres preguntas) con posición, aviso o error. |
| `MNQBigTrades` | **Una sola.** *Qué marcar* = Órdenes agrupadas, *Umbral* = 200, *Pausa* = 50 ms (predeterminados) | Nada, salvo un aviso (cobertura de ticks, bid/ask sintético, error, otra instancia igual). La forma de cada orden, al pasar el mouse. Ver *Big Trades*. |
| `MNQFootprint` | *Mostrar las celdas* = No (con las velas juntas no entran) | Nada, salvo un aviso. Las zonas tienen su etiqueta contra el borde derecho. |

- **Lo que se sacó del modo *Compacto* sigue en *Completo*:** resumen del día de las órdenes grandes, referencias de colores y símbolos, la noche y anteayer del mapa, las plantillas en la gráfica de H2, el detalle del guardián.
- **No se puede achicar desde acá:** el renglón de nombres de indicadores arriba a la izquierda lo dibuja NinjaTrader.

- **Fuera de esta gráfica:**
  - `MNQH1`: H1 no es operable y suma carga de ticks;
  - `MNQBacktest`: va en otra gráfica, con 60 días o más;
  - `MNQHistoria`: solo mientras carga;
  - `MNQDataProbe`: solo si se quieren juntar operaciones en vivo, con *Panel* = Oculto y sin niveles.
- **Sim101 y el MLL:** el renglón "al MLL" del guardián solo tiene sentido si el saldo de la cuenta es el de la evaluación. Con el saldo de Sim101 (unos USD 100.000) da un número sin uso. El DLL del día, la cobertura y el riesgo sí valen.

## Todo en un lugar
```
mnq-amt-nt8\
  mnq.ps1        único script (ver comandos)
  panel\         panel de seguimiento (mnq.ps1 panel): backend FastAPI + web local, cuentas y bot
  evidencia\     TODO lo que hay que revisar o enviar (NinjaTrader escribe acá directamente):
                   <captura>_trades.csv / _events.csv     operaciones en vivo (+ histórico solo si se pide) y eventos
                   <captura>_minutos.csv                  v0.5: barras de 1 min con perfil y flujo, también del histórico (~1 MB/día)
                   <captura>_niveles_nt.csv               v0.5: niveles AMT por sesión calculados dentro de NinjaTrader
                   <captura>_segundos.csv                 MNQHistoria 0.2: barras de 1 segundo del horario RTH (~2 MB/día)
                   *_verificacion.txt                     contrastes independientes de cada captura
                   historia_niveles.csv / historia.txt    niveles consolidados por fecha (la mejor captura verificada)
                   fase_b_resultados.txt / fase_b_*.csv   medición de la hipótesis H1
                   volumen_resultados.txt / volumen_*.csv       volumen AMT: volumen en la sonda y nodos HVN/LVN
                   backtest_resultados.txt / _operaciones.csv   backtest: setups + plantillas Only50K/Only25K + reglas Lucid
                   backtest_grafica.csv / backtest_resumen.csv  lo que dibuja MNQBacktest en la gráfica
                   comparacion_*.txt                      histórico / Market Replay / vivo
                   bigtrades_umbrales.txt / bigtrades_bidask.txt        Big Trades: marcas por hora con cada umbral y bid/ask asociado
                   bigtrades_contraste_*.txt/.csv · bigtrades_segundos_*.txt   marcas del detector y de la gráfica contra las capturas
                   bigtrades_grafica_<instrumento>_u<N>.csv (+ _estado.txt)    lo que marcó MNQBigTrades en la gráfica, evento por evento
                   bigtrades_estudio_val.txt/.csv         primer toque del VAL de ayer: ¿el evento fue un Big Trade?
                   bigtrades_disco_validacion.txt         lector de los ticks del disco de NinjaTrader contra la captura
                   bigtrades_contraste_disco_<sesión>_u<N>.txt/.csv   una sesión desde los ticks del disco contra la captura
                   bigtrades_rafagas.txt/.csv             órdenes agrupadas: marcas por hora con cada umbral y sensibilidad a la pausa
                   bigtrades_rafagas_nucleo_<sesión>_u<N>_p<ms>.txt   órdenes agrupadas: detector del indicador contra Python, tick por tick
                   bigtrades_rafagas_vivo_historico.txt   los mismos eventos con sello en vivo y con sello histórico: ¿mismas marcas?
                   bigtrades_grafica_<instrumento>_g<N>_p<ms>.csv (+ _estado.txt)   órdenes agrupadas que marcó MNQBigTrades en la gráfica
                   bigtrades_grafica_<instrumento>_g<N>_p<ms>_vivo.csv    las que se formaron en vivo (no se reescribe al recargar)
                   bigtrades_libro_<instrumento>_<fecha>.csv · bigtrades_libro.txt   libro de órdenes en vivo, una foto por segundo, y su informe (si la conexión lo entrega)
                   footprint_grafica_<instrumento>_<velas>.csv (+ _estado.txt)   huella de cada vela cerrada que dibujó MNQFootprint
                   footprint_nucleo_<sesión>_m<N>.txt · footprint_contraste_grafica_*.txt/.csv   huella: núcleo contra Python, y gráfica contra los ticks del disco
                   footprint_zonas_<instrumento>_m<min>_f<ticks>_u<contratos>.csv (+ _estado.txt)   zonas de volumen grande que marcó MNQFootprint, con su vida (todas; el _estado.txt anota cuáles dejó a la vista)
                   footprint_zonas.txt/.csv · footprint_nucleo_zonas_<sesión>_u<N>.txt · footprint_contraste_zonas_*.txt/.csv   zonas: frecuencias por umbral, núcleo contra Python, y gráfica contra el disco
                   atm_lucid.txt                          plantillas ATM: montos en USD y control contra las reglas de Lucid
                   check-output.txt                       última ejecución de "probar"
  src\  tests\  tools\       código · pruebas sintéticas · verificadores (Python solo con biblioteca estándar)
  build\  backups\           generados automáticamente
```
Dentro de NinjaTrader:
- código: `Documents\NinjaTrader 8\bin\Custom\Indicators\MNQAMT\`;
- plantillas ATM: `templates\AtmStrategy\Only50K x*.xml` y `Only25K x*.xml`;
- cierres diarios que registra el guardián: `MNQAMT\lucid_cierres_<hash de la cuenta>.csv`.

| Comando (`powershell -ExecutionPolicy Bypass -File mnq.ps1 …`) | Qué hace |
|---|---|
| `estado` | Qué hay instalado, si falta compilar, y las últimas capturas (versión, Tick Replay, minutos, Replay, abierta). |
| `verificar` | Verifica cada captura de operaciones: conservación, secuencia, reclasificación independiente y barridos. |
| `niveles` | Niveles AMT por sesión desde `_trades.csv` (C#) contrastados con Python. |
| `historia` | Por captura: barras de minuto, niveles y (si hay) barras de 1 segundo, cada uno verificado por separado. Después consolida en `historia_niveles.csv`. Si una fecha tiene más de una captura completa (por ejemplo Tick Replay y `MNQHistoria`), informa si dan los mismos números. Para cada fecha anota los segundos de una captura con los mismos niveles. |
| `faseb` | Mide H1-v1 y H1-v2 sobre la historia (reglas abajo). Si existe `h1_grafica_*.csv`, compara lo que dibujó MNQH1 con el backtest. |
| `volumen` | Volumen AMT (VOL-v1, reglas abajo): ¿la salida del área de valor con poco volumen termina más en rechazo? ¿El precio se frena más en los HVN del día anterior que en niveles neutros o LVN? |
| `backtest` | Simula las señales H1 operadas con las plantillas `Only50K` / `Only25K` en cuentas Lucid de evaluación: ¿pasa, se quema o no termina? Opción: `-ComisionMnq 1.0` (USD por MNQ ida y vuelta). Reglas BT-v1 abajo. |
| `estudios` | Estudios AMT EST-v1 (reglas abajo): rupturas del rango inicial y del máximo/mínimo de ayer, con barras de 1 segundo, por contrato y con estado de validación. Escribe `estudios_resumen.csv`, que lee `MNQMapa`. |
| `comparar` | Histórico vs vivo · Market Replay vs vivo · histórico vs Market Replay. |
| `bigtrades` | Big Trades (BIG-v0.1, reglas abajo): marcas por hora con umbral 5, 10, 20 y 50; bid/ask asociado contra el flujo; el detector del indicador con cada fila de la captura tick por tick contra Python; el registro de `MNQBigTrades` contra la captura; y el estudio del primer toque del VAL. También valida el lector de ticks del disco contra la captura y contrasta una sesión desde el disco. Órdenes agrupadas (BIG-v0.2, `tools\rafagas.py`): marcas por hora con umbral 50 a 300, sensibilidad a la pausa, detector contra Python tick por tick, vivo contra histórico y el registro de la gráfica contra los ticks del disco. Opciones: `-Umbral 20`; `-UmbralOrden 200 -Pausa 50`; `-Sesion 2026-11-24`; `-Buscar "2026-11-24T14:31:07.123"` muestra las filas de las capturas con esa hora UTC (el evento de una burbuja) y, con la hora UTC completa de una orden agrupada, sus eventos desde los ticks del disco. |
| `footprint` | Huella de las velas (FP-v0.1, reglas abajo): el núcleo de `MNQFootprint` contra Python con cada tick de una sesión, y el registro de la gráfica contra los ticks del disco. Opciones: `-Sesion 2026-11-24`; `-Minutos 1`; `-Buscar "2026-11-24T11:31:00"` muestra la huella de la vela que cierra a esa hora de NinjaTrader, precio por precio. Además, para las zonas de volumen grande (ZV-v0.1): núcleo contra Python (`-UmbralZona 700`), el registro `footprint_zonas_*.csv` de la gráfica contra el disco y la tabla de frecuencias por umbral (`footprint_zonas.txt`; la primera vez tarda unos minutos). Y para las zonas a la vista (ZS-v0.1): núcleo contra Python minuto a minuto, la selección de la gráfica contra su propio registro y cuántos rectángulos quedan (en la misma tabla). |
| `atm` | Escribe las plantillas `Only50K x2/x5/x10` (50K) y `Only25K x1/x2/x5` (25K) y revisa **todas** las de la carpeta en USD contra las reglas de Lucid. Si quedan con el nombre anterior `MNQAMT Lucid xN`, las pasa a `backups\`. Opciones 50K: `-Riesgo 250 -Objetivo 350 -Contratos 2,5,10 -DllUsd 1200`. Opciones 25K: `-Riesgo25 125 -Objetivo25 175 -Contratos25 1,2,5 -DllUsd25 600`. Ambas: `-Plan eval\|fondeada`. |
| `probar` | Control de que no haya órdenes (el guardián solo puede leer la cuenta), 158 + 111 pruebas sintéticas, contrastes C#/Python (también de las barras de 1 segundo, con control negativo), 12 escenarios de la Fase B, 30 del backtest, 21 de volumen, 10 de H2/H3, 9 de segundos, 14 de estudios, la H1 de la gráfica contra la del backtest en 1.000 días al azar, los nodos del mapa contra Python en 300 perfiles al azar, el lector de `MNQBacktest` sobre una muestra del backtest (17 comprobaciones), el detector de Big Trades (57 + 26 pruebas y cruce C#/Python en 4 umbrales, con control negativo), el lector de ticks del disco (11 pruebas), plantillas ATM releídas con las clases de NinjaTrader y precompilación de todo NinjaScript. |
| `instalar` / `desinstalar` | Copia o retira solo estos archivos (CRLF), vigila 10 s si NinjaTrader los toca y deja respaldo en `backups\`. `desinstalar` también retira las plantillas `Only50K` y `Only25K`. |

**Cómo se comporta NinjaTrader (observado el 26/11):**
- La recompilación después de instalar no es consistente. `mnq.ps1 estado` dice si "FALTA compilar"; en ese caso, F5 en el NinjaScript Editor.
- El indicador que está en un gráfico sigue con el código viejo hasta *clic derecho → Recargar NinjaScript*.
- Con el editor abierto y archivos LF, NinjaTrader agregó un bloque generado duplicado. Por eso se instala en CRLF.
- Una carga de Tick Replay pesada **atrasa los datos en vivo** del mismo instrumento: hubo hasta 129 s. Las cargas largas, con el mercado cerrado.

## Reglas
**Clasificación (solo en tiempo real):**
- **Delta estricto (principal):** compra si el precio es exactamente el Ask; venta si es exactamente el Bid. La cotización tiene que venir del flujo en vivo, sin desconexión y con una antigüedad de hasta 60 s.
- **Delta con barridos (secundario):** una operación fuera de la cotización suma solo si cumple todo esto:
  - mismo milisegundo y misma cotización que la operación anterior;
  - la cadena empieza exactamente en el Ask (o en el Bid);
  - el precio no retrocede.
- **El delta histórico está NO VALIDADO** (ver resultados). En las barras de minuto, el flujo del histórico queda en 0.

**Niveles AMT (Fase A):** usan solo precio y volumen negociados.
- **Perfil:** de volumen por tick, no TPO. Sesión completa 18:00–17:00 ET; RTH 09:30–16:00 ET; IB 09:30–10:30.
- **VWAP:** Σ(precio·volumen) / Σvolumen.
- **POC:** el nivel con mayor volumen. Empate: el más cercano al centro del rango; si persiste, el más bajo.
- **Área de valor del 70 %:** se expande desde el POC de a un tick, hacia el lado con más volumen; si hay empate, ambos lados; un tick sin operaciones cuenta 0.
- **Estado de cada sesión:**
  - `COMPLETO`: cobertura desde ≤ 5 min después del inicio hasta ≤ 5 min antes del cierre, sin registros perdidos ni solapamiento.
  - `ESPECIAL`: feriado o cierre especial.
  - `INCOMPLETO`: con motivo. Incluye `antes_del_rollover`: sesión anterior al rollover del contrato. NinjaTrader usa *Merge back adjusted*, así que esos precios están ajustados.
  - Solo un perfil `COMPLETO` sirve como referencia de la sesión siguiente.
- **Barras de 1 minuto (v0.5):** OHLC, volumen por precio y flujo de cada minuto y de cada fuente. Como todas las fronteras de sesión caen en minutos exactos, permiten recalcular exactamente perfil, POC, VA, VWAP e IB, con 1 MB por día en lugar de 0,9 GB.
- **Escritura:** en vivo nunca bloquea; si la cola se llena, descarta y cuenta. En histórico y Replay espera hasta 30 s.

## Fase B — hipótesis H1 «rechazo del área de valor previa» (reglas fijadas antes de mirar resultados)
Parámetros fijos `H1-v1`. Cambiarlos después de ver resultados es sobreajuste e invalida la medición.

| Paso | Regla |
|---|---|
| Referencia | Perfil RTH del día hábil anterior (lunes → viernes). Se evalúa solo si esa referencia y el día están `COMPLETO`. |
| Sonda (5 min) | VENTA: barra de 5 min con máximo ≥ VAH previo + 4 ticks. COMPRA: mínimo ≤ VAL previo − 4 ticks. Barras alineadas a 09:30 ET. |
| Rechazo / aceptación | Rechazo: una barra de 5 min cierra de nuevo dentro del VA (< VAH / > VAL). Aceptación: más de 6 barras (30 min) cerrando fuera, y el lado se descarta ese día. |
| Gatillo (1 min) | Dentro de los 15 min siguientes: primer minuto que cierra por debajo del mínimo (VENTA) o por encima del máximo (COMPRA) de la barra de rechazo. Se cancela si antes el precio supera el extremo de la sonda. |
| Entrada | Cierre del minuto gatillo ± 1 tick de deslizamiento. Solo hasta las 15:30 ET. Máximo 1 operación por día y 1 MNQ. |
| Stop / objetivo | Stop: extremo de la sonda ± 2 ticks, con 1 tick más de deslizamiento. Objetivo: POC previo, que se cuenta ejecutado solo si el precio lo atraviesa por 1 tick. Se descarta la señal si la recompensa < riesgo. Cierre por tiempo a las 15:55 ET. Si stop y objetivo caen en el mismo minuto, cuenta el stop. |
| Flujo (H1-F) | Confirma si el delta del minuto gatillo tiene el signo de la operación. **Solo con flujo validado** (vivo y, si se valida, Market Replay). En histórico: `NO_EVALUABLE`. |
| Control | Las mismas entradas y distancias con dirección al azar (2000 repeticiones). Con menos de 30 operaciones el resultado es solo descriptivo. |

La implementación es `tools\fase_b.py`, con 11 escenarios sintéticos etiquetados en `probar`.

**H1-v2 (principal desde el 27/11, fijada antes de tener operaciones; la v1 se conserva y se sigue informando).** Entre el 23 y el 25/11, MNQ se movía una mediana de 31 a 42 puntos por minuto. Con eso, una sonda de 4 ticks y un colchón de stop de 2 ticks son ruido. La v2 solo cambia esas dos medidas, en unidades de **U**: el rango mediano de 1 minuto (máximo − mínimo) de la RTH del día anterior, conocido antes de que empiece el día.
- **Sonda:** VAH + 1,0 × U (COMPRA: VAL − 1,0 × U).
- **Stop:** extremo de la sonda ± 0,25 × U.
- **Redondeo:** piso(x + 0,5), con mínimo de 1 tick.
- **El resto es igual a la v1.**
- El backtest, el estudio de volumen y el indicador de la gráfica usan la v2.

**Indicador `MNQH1` (la H1-v2 en la gráfica, sin órdenes).**
- **Qué dibuja:**
  - VAH, VAL y POC de la RTH del día anterior;
  - los umbrales de sonda, en línea punteada;
  - una flecha con entrada, stop y objetivo cuando hay señal.
- **Panel:** el estado de cada lado (esperando, sonda, rechazo con plazo del gatillo, aceptación), el volumen de la sonda y qué plantilla `Only50K` / `Only25K` cubre la estructura. Si ninguna la cubre, dice **NO OPERAR**.
- **Alerta:** con sonido cuando aparece una señal en tiempo real.
- **De dónde sale el cálculo:**
  - lee cada operación con una serie interna de 1 tick, sin Tick Replay;
  - arma el perfil con el mismo `VolumeProfile` de las capturas;
  - la lógica está en `src\H1Core.cs`.
- **Contraste con el backtest:** `probar` compara `H1Core.cs` con `fase_b.py` en 1.000 días sintéticos al azar, campo por campo.
- **Registro:** escribe `evidencia\h1_grafica_<instrumento>.csv`, y `faseb` lo compara con el backtest en los días completos en común.
- **Uso:** gráfico de 1 minuto de MNQ con *Días a cargar* ≥ 3; con 8 o más días también calcula el volumen relativo de la sonda.

**Indicador `MNQMapa` (el mapa AMT: contexto, no señales; sin órdenes ni cuentas).** Muestra el día de la última vela visible; al desplazar la gráfica hacia atrás, el mapa acompaña.

| Qué | Cómo se ve |
|---|---|
| Perfil de hoy | Histograma a la **izquierda** desde la 0.3.4 (en desarrollo si es el día en curso): área de valor en **violeta**, fuera del valor en **gris**, POC en lavanda. *Perfil de hoy a la izquierda* = no lo devuelve a la derecha |
| Perfil del día anterior | Histograma del lado contrario (a la **derecha** por defecto): área de valor en azul, POC en magenta |
| Valor de ayer | Banda violeta tenue entre VAL y VAH. **VAH y VAL en violeta claro, llenas, de 2 píxeles; POC igual, de 3 píxeles.** Se dibujan encima de los histogramas. Color y grosores en las propiedades (grupo "2. Niveles") |
| Nodos de ayer | HVN en banda naranja y LVN en banda turquesa (regla VOL-v1) |
| Sesión nocturna | Máximo y mínimo de 18:00 a 09:30 ET, en **lila claro punteado de 2 píxeles** (0.3.4; antes gris oscuro de 1 píxel) |
| Rango inicial (IB) | Máximo y mínimo de 09:30 a 10:30 ET, en verde azulado |
| VWAP de la RTH | Línea dorada (es un *plot*: se puede cambiar o apagar desde las propiedades) |
| Panel *Compacto* (0.3.5) | Primer renglón de la lectura breve de contexto (apertura respecto del valor de ayer) y E1/E2 de hoy en otro. La noche y anteayer, en *Completo*. Los niveles ya tienen su etiqueta en la línea; las de E1, cortas ("E1 objetivo …", "E1 stop A …"; en *Completo*, "Objetivo teórico de E1-v2 …"). Ocupa como mucho la mitad del ancho. |
| Panel *Completo* | Además: valor de ayer y de hoy, históricos de los estudios, VWAP, IB, nodos y volúmenes |

- **Datos:** serie interna de 1 tick, sin Tick Replay ni licencias. Usa el mismo `VolumeProfile` de las capturas; los nodos salen de `src\MapaCore.cs`.
- **Contraste:** `probar` compara los nodos de `MapaCore.cs` con `volumen_amt.py` en 300 perfiles sintéticos al azar. Una corrida aparte sumó los 3 perfiles reales (23, 24 y 25/11): coinciden.
- **Uso:** gráfico de MNQ con *Días a cargar* entre 3 y 5 (cada día son unos 3 millones de operaciones; más días tarda más en cargar). Cada elemento se apaga desde las propiedades.
- **Límite:** de un día pasado se muestra el perfil completo de ese día, no el que había en cada momento.

## Setups H2 y H3 (reglas fijadas el 27/11, antes de cargar la historia)
`tools\setups.py`. Elegidos por el usuario junto con H1. Usan la misma referencia (P y D COMPLETO) y la misma escala U que H1-v2. Condiciones comunes: 1 tick de deslizamiento, cierre 15:55 ET, máximo 1 operación por día y por setup, y si stop y objetivo caen en el mismo minuto, cuenta el stop.

**H2-v1 · Aceptación afuera** (lo opuesto de H1):
- **Episodio:** una barra de 5 min sale del VA previo por 1,0 × U.
- **Rechazo:** si vuelve a cerrar adentro antes de 7 barras, el lado espera otro episodio.
- **Aceptación:** 7 barras de 5 min seguidas cierran afuera.
- **Entrada:** orden límite en el borde del valor, que ahora hace de soporte o resistencia: COMPRA en VAH + 0,25 × U, VENTA en VAL − 0,25 × U. Vale hasta 15:30 y se ejecuta solo si el precio la atraviesa por 1 tick.
- **Stop:** 0,5 × U adentro del valor (VAH − 0,5 × U / VAL + 0,5 × U).
- **Objetivo:** 2 × el riesgo.

**H3-v1 · Rotación en el valor de hoy** (días de balance):
- **Ventana:** barras de 5 min entre las 10:30 y las 15:00 ET.
- **Valor de hoy:** área de valor y POC en desarrollo, con el mismo cálculo que los niveles.
- **Filtro de balance:** el rango del día no puede superar 2 × el rango inicial (IB, 09:30–10:30).
- **Señal de VENTA:** la barra llega a VAH de hoy + 0,5 × U y cierra debajo del VAH de hoy. COMPRA, al revés con el VAL.
- **Entrada:** al cierre de la barra.
- **Stop:** extremo de la barra ± 0,25 × U.
- **Objetivo:** POC de hoy.
- **Filtro R:R:** se descarta si la recompensa es menor que el riesgo.

`faseb` informa los dos con un control de dirección al azar, y `backtest` los opera con las plantillas en las cuentas, cada setup por separado. Con los 2 días actuales, H2 dio 1 operación (25/11) y H3 ninguna: no dice nada.

**Indicador `MNQH2` (H2-v1 en la gráfica, sin órdenes; 29/11).** Es el único setup que se repitió en el contrato no usado (ver *Prueba fuera de muestra*). Sirve para seguirlo en vivo y en Sim101 mientras se junta muestra.

| Momento | En la gráfica | Alerta (solo en tiempo real) |
|---|---|---|
| Todo el día | VAH y VAL de ayer (dorado) y el umbral que abre un episodio, VAH + 1U / VAL − 1U (azul punteado) | — |
| Episodio | Panel: "COMPRA: afuera 3/7 barras de 5 min" | — |
| **Aceptación** (7 barras de 5 min seguidas afuera) | Límite (blanco), stop (rojo) y objetivo (verde) punteados hasta las 15:30, con etiqueta y plantilla sugerida | "H2 COMPRA ACEPTADA: límite … hasta 15:30, stop, objetivo, 50K/25K" |
| **Ejecución** (el precio atraviesa el límite por 1 tick) | Flecha, entrada, stop y objetivo en línea llena hasta las 15:55 | "H2 COMPRA EJECUTADA …" |

- **Plantilla:** la misma regla del backtest, la de más contratos cuyo stop cubre la estructura (límite − stop). El riesgo se conoce en la aceptación, así que la orden se puede preparar en ese momento.
- **Diferencia con Sim101:** Sim101 puede ejecutar un límite con solo tocar el precio; la regla cuenta la entrada recién cuando lo atraviesa por 1 tick. Algún día Sim101 va a ejecutar una que el backtest no cuenta.
- **Panel *Compacto* (0.1.2):**
  - 1 renglón con el estado de cada lado, por ejemplo "H2 01/12 · COMPRA espera ≥ … · VENTA afuera 3/7 (5 min)";
  - cuando hay orden armada o ejecución, un segundo renglón con límite, stop, objetivo y plantillas;
  - con el día terminado sin operación, solo "H2 01/12 · terminado sin operación (motivo)";
  - en la gráfica, la aceptación en un renglón ("H2 COMPRA 10:05 · límite … · stop … · objetivo …"); en *Completo*, con las plantillas.
- **Panel *Completo*:** suma la regla y la medición del backtest, leída de `evidencia\backtest_resumen.csv` ("50K 21/33 ganan, USD +920 · 25K 23/33, +862 · NO VALIDADO").
- **Días anteriores:** con *Mostrar días anteriores* = sí dibuja también las aceptaciones y ejecuciones de los días cargados, que son las mismas que mide el backtest.
- **Contraste:** `probar` compara `src\H2Core.cs` con `setups.py` en 1.000 días sintéticos (416 señales, todos los campos) y tiene un control negativo (VAH + 1 tick en un día, solo en C#). El indicador escribe `evidencia\h2_grafica_<instrumento>.csv` y `faseb` lo compara con el backtest en los días completos en común.
- **Uso:** gráfico de 1 minuto de MNQ 12-26 con *Días a cargar* ≥ 3. Lee las operaciones con una serie de 1 tick, como MNQH1 y MNQMapa: cada indicador así suma carga, así que conviene quitar MNQH1 (H1 no es operable).

## Backtest automatizado — `BT-v1` (reglas fijadas antes de mirar resultados)
`tools\backtest_lucid.py`. Responde: si se hubiera operado H1 con las plantillas de cada cuenta, ¿la evaluación pasaba, se quemaba o seguía abierta? Cambiar estas reglas después de ver resultados es sobreajuste.

| Paso | Regla |
|---|---|
| Señales | H1-v2 (`fase_b.py`), H2-v1 y H3-v1 (`setups.py`), cada setup por separado. Las entradas con orden límite (H2) entran a su precio; en el minuto de ejecución solo se mira el stop. |
| Plantilla | La de **más contratos** cuyo stop queda igual o más lejos que el stop estructural de H1 (extremo de la sonda ± 2 ticks). Si ninguna alcanza (más de 62,5 pts), no se opera. 50K: `Only50K x2/x5/x10`; 25K: `Only25K x1/x2/x5`. |
| Gestión | Stop y objetivo de la plantilla. Al 50 % del objetivo, stop a entrada + 1 tick y trailing de a 4 ticks, como el AutoTrail de NinjaTrader. Objetivo solo si el precio lo atraviesa por 1 tick. Cierre 15:55 ET. |
| Costos | 1 tick de deslizamiento en la entrada y en cada stop. Comisión `-ComisionMnq` por MNQ ida y vuelta (1,00 supuesto hasta confirmarla). |
| Minutos | Orden interno desconocido → conservador: primero el stop vigente, después el objetivo, después se mueve el stop; si el mismo minuto tocó el stop nuevo, salió ahí (se marca "ambiguo"). Orden límite: si el minuto de ejecución toca el stop, salió ahí, porque para llegar al stop pasó por la entrada. Es ambiguo solo si ese minuto también tocó el objetivo (corregido el 28/11: antes se marcaba siempre; ningún resultado cambia). |
| Variante T60 (fijada el 28/11 a pedido del usuario, antes de verla) | Mismas entradas y plantillas (stop y objetivo); el stop pasa a entrada + 1 tick y empieza a seguir al llegar al **60 %** del objetivo en lugar del 50 %. Distancia de seguimiento = disparador − 1 tick y paso de 4 ticks, igual que hoy. Se informa al lado de la actual. **No se cambian las plantillas de NinjaTrader** hasta que la variante pase en un contrato que no se usó para elegirla (MNQ 09-26). |
| Contratos | Un día cuyo día anterior es de otro contrato no se evalúa (`cambio_de_contrato`): en el rollover el precio salta (09-26 → 12-26: unos 300 pts). `historia` anota el contrato de cada fecha. |
| Segundos | Si la fecha tiene barras de 1 segundo verificadas, cada operación se vuelve a simular desde la entrada con segundos y las mismas reglas. Las órdenes límite se ejecutan en el primer segundo que atraviesa el precio por 1 tick, como con minutos. Solo se usan si los segundos reproducen exactamente apertura, máximo, mínimo y cierre de cada minuto de la operación; si no, se usa el resultado con minutos. El informe muestra los dos resultados y cuáles cambiaron. |
| Cuentas | Evaluación 50K y 25K con MLL por cierre y bloqueo, DLL (corte en −DLL), objetivo y consistencia 40 %. MLL y DLL contra el peor flotante de cada minuto. Las dos 50K reciben las mismas operaciones. |
| Lectura | a) desde el primer día; b) empezando en cada día (ventanas solapadas, no independientes); c) control con dirección al azar (2000 repeticiones); d) variante **H1-V**: solo las operaciones cuya sonda tuvo POCO volumen (VOL-v1). Con menos de 30 operaciones es solo descriptivo. |

## Pase 50K — `PASE-v1`: ¿cuánto tardaría un bot en llevar la 50K de 50.000 a 53.000? (ficha fijada el 03/12/2026, antes de correrla)
`tools\pase_50k.py`, `mnq.ps1 pase`. Pedido del usuario (03/12): analizar qué tan eficiente sería un bot para pasar la evaluación 50K, que hoy está en 50.000. Es una simulación con lo ya medido; **no valida una ventaja ni cambia H2 ni las plantillas**.

| Paso | Regla |
|---|---|
| Pregunta | Si un bot opera **solo H2-v1** en la 50K de evaluación desde 50.000, ¿con qué probabilidad llega a 53.000 antes de quemar la cuenta, y en cuántos días de mercado? |
| Datos | La secuencia de los **104 días evaluables** de BT-v1 (MNQ 09-26 y 12-26), con segundos, comisión supuesta USD 1,00 por MNQ y stop móvil al 50 %. Cada día: sin operación, o la operación con su neto y su peor flotante. `backtest_lucid.py` la escribe en `evidencia\backtest_dias.csv`. |
| Plantillas | **250/350**: `Only50K x2/x5/x10`, las de NinjaTrader. **150/250** (pedida por el usuario; solo análisis, no se escribe en NinjaTrader): x1/x2/x3/x6, stops de 75 / 37,5 / 25 / 12,5 pts. Misma elección por estructura y la misma gestión que BT-v1. |
| Cuenta | Las reglas de BT-v1 (`run_account`): MLL 2.000 por cierre, que queda fijo en 50.100 al cerrar en 52.100 o más; DLL 1.200; objetivo 3.000; consistencia 40 %. |
| Simulación | 10.000 caminos, semilla 20261203, horizonte de 500 días de mercado. **A)** días sueltos sorteados con reposición. **B)** bloques de 10 días seguidos (circulares), para conservar las rachas, como los stops de fines de julio. Los mismos sorteos en todos los escenarios. |
| Escenarios | **E1** H2 tal como se midió. **E2** sin ventaja: cada operación toma su resultado o el de su espejo (la operación contraria con la misma plantilla), 50 % cada uno. **E3** ventaja a la mitad: al neto y al peor flotante de cada operación se le resta la mitad de la media medida. |
| Lectura | Probabilidad de pasar, de quemar y de seguir sin terminar a los 20, 40, 60, 120, 250 y 500 días. Días y operaciones hasta pasar (p25 / mediana / p75, solo los caminos que pasan). Peor caída del saldo de cierre desde su máximo (mediana y p90). |
| Ventaja necesaria | Con A: la media por operación más baja (grilla de USD 5, entre 0 y la ganancia de la plantilla) con la que la probabilidad de pasar en 60 y en 120 días llega al 50 % y al 70 %. Se obtiene sumando lo mismo al neto y al peor flotante de cada operación. Búsqueda por bisección: supone que la probabilidad crece con la media, y se comprueba en el borde (el punto anterior de la grilla no llega). Es una aproximación: corre todos los resultados por igual. |
| Controles | La repetición exacta desde el día 1 tiene que dar lo mismo que `backtest_resumen.csv` (50K) y la suma de netos tiene que ser igual a la de `backtest_operaciones.csv`. Como referencia, los días esperados ≈ 3.000 / USD medidos por día. Sin ventaja y con un MLL fijo, la chance de pasar sería 2.000 / 5.000 = 40 %; el MLL que sube con los cierres la baja. |
| Advertencias | Son 33 operaciones (13 + 20). El remuestreo supone que el futuro se parece a esos 104 días. La DLL y la consistencia solo cuentan si una operación las alcanza: con estas plantillas, la pérdida máxima es ~265 y la ganancia máxima ~345. |

**Resultados (03/12/2026, `evidencia\pase_50k.txt`).** Controles OK: la repetición desde el día 1 da lo mismo que el backtest (50K: SIN_TERMINAR el día 104, +920), y los bordes de la ventaja necesaria están comprobados. Los archivos que lee NinjaTrader (`backtest_grafica.csv`, `backtest_resumen.csv`) quedaron idénticos byte a byte. Valores con días sueltos (A); con bloques (B) dan prácticamente lo mismo. "Días" = días de mercado evaluables.

| | 250/350 (Only50K) | 150/250 (análisis) |
|---|---|---|
| Historia: media por operación / por día | USD +27,88 (+0,11 R) / +8,85 | USD +34,09 (+0,23 R) / +10,82 |
| Días que tardaría a esa media (3.000 / USD por día) | ≈ 339 (16 meses) | ≈ 277 (13 meses) |
| **E1 medido:** pasa en 60 / 120 / 250 / 500 días | 1 % / 11 % / 43 % / 69 % | <1 % / 6 % / 48 % / 91 % |
| E1: quema en 500 días | 27 % | 2 % |
| E1: días hasta pasar, p25 / mediana / p75 (de los que pasan) | 146 / 211 / 299 | 178 / 243 / 324 |
| **E2 sin ventaja:** pasa / quema en 500 días | 6 % / 93 % | 5 % / 75 % |
| **E3 ventaja a la mitad:** pasa / quema en 500 días | 43 % / 50 % | 53 % / 17 % |
| Ventaja necesaria para 50 % / 70 % en 60 días | USD +160 / +195 por operación (+0,64 / +0,78 R) | USD +165 / +190 (+1,10 / +1,27 R) |
| Ventaja necesaria para 50 % / 70 % en 120 días | USD +80 / +100 (+0,32 / +0,40 R) | USD +80 / +95 (+0,53 / +0,63 R) |

- **Para pasar rápido, un bot con H2 solo no sirve:** en 60 días la chance es de alrededor del 1 %.
  - El cuello de botella es la frecuencia: 0,32 operaciones por día, unas 19 en 60 días.
  - Para un 50 % en 60 días haría falta una media de unos USD 160 por operación, casi 6 veces la medida.
- **Sin ventaja, el bot quema la cuenta.** El 40 % de la ruina del jugador no aplica: comisión y deslizamiento empujan en contra, y el MLL sube con los cierres.
- **150/250 quema mucho menos y tarda más.**
  - Quema menos porque arriesga el 7,5 % del MLL en vez del 12,5 %.
  - Su media por operación más alta no es una ventaja demostrada. Los stops están a las mismas distancias (x6 ↔ x10, x3 ↔ x5). Cambian la relación ganancia/riesgo (1,67 contra 1,4) y que el stop sigue más lejos (82 ticks contra 69 en x3). La diferencia sale de 4 operaciones: el 20/07, el 24/07 y el 25/11 llegaron al objetivo; el 31/08 pasó al revés.
- **Para que el pase sea rápido** hacen falta más operaciones por día, de otros setups validados, o una ventaja varias veces mayor. Nada de esto está medido hoy.

## Bot `MNQBotH2` — E2S (base) + H2 observado; de fábrica OBSERVA sin órdenes; con órdenes en Sim101 / Playback101, o en una cuenta que el usuario autoriza a mano en esa instancia; stop y objetivo movibles a mano (0.7.0, 08/12/2026)

**0.12.0 — llave de entrada compartida con el copiador (21/12/2026, junto con `MNQCopiador` 0.1.0). INSTALADA el 21/12 a las 15:30:59 ART («dale instala que le meto el f5»), con NinjaTrader cerrado; respaldo en `backups\20261221_153059-instalar\` y CSV del bot en `evidencia\respaldo_bot_20261221_antes_0.12.0\`. Falta compilar (F5) y volver a activar las instancias del bot.** Lo único que cambia: antes de abrir, el bot pide la llave de la cuenta (`src\BotCore.cs`: `BotGate`). Si el copiador abrió en esa misma cuenta hace menos de 10 s, el bot no abre (BLOQUEADA, «otra pieza acaba de abrir una operación en esta cuenta»); pasado ese tiempo lo frena el control de «cuenta sin posición» de siempre. Sin eso, una ruptura E2S y una copia en el mismo segundo podían abrir dos operaciones en una cuenta. Señales, stop que sigue (el trailing del bot) y salidas: sin cambios. `BotCheck` 181 ok (8 nuevos de la llave); control estático [1b] con control negativo «sin la llave».

**0.11.0 — plan 200/450 para la 50K (16/12, pedido del usuario: «preciso agregar un riesgo beneficio nuevo que es de 200 stop y take profit 450 es para la de 50k»). INSTALADA el 16/12 a las 10:55:21 ART («dale si instala!»), con NinjaTrader cerrado; la versión anterior quedó en `backups\20261216_105521-instalar\` y los CSV del bot (27) en `evidencia\respaldo_bot_20261216_antes_0.11.0\`. Archivos instalados idénticos a los del proyecto. COMPILACIÓN PENDIENTE: la DLL sigue en 0.10.0 hasta que el usuario abra NinjaTrader y presione F5. `probar` TODO OK (`BotCheck` 173 ok, 17 nuevos; 11 mutaciones del plan nuevo detectadas; precompilación 0 errores).**
- **Qué agrega:** el plan `P200_450` (número 5, al final: los planes ya guardados en NinjaTrader no cambian). Pierde 200 / gana 450.
  - **Cantidades:** `P200 x1/x2/x4/x8`.
    - Stop: 400 / 200 / 100 / 50 ticks.
    - Objetivo: 900 / 450 / 225 / 112 ticks.
  - **Por qué esas cantidades:** es la regla del 150/250 de PASE-v1. x4 y x8 tienen el stop a la misma distancia que x5 y x10 del 250/350, más dos cantidades. La elegí yo; el usuario la puede cambiar.
  - **Qué señales toma:** todas las del 250/350. Con estructura de hasta 100 ticks, el stop queda a la misma distancia. Además toma las de 251 a 400 ticks, con x1.
  - **Stop móvil:** la regla de siempre. Al 50 % del objetivo pasa a entrada + 1 tick y sigue en pasos de 4.
- **Cuenta simulada (modo Observar):** la 50K de siempre (`BotLucidSim.Eval50K`): objetivo 3.000, MLL 2.000, DLL 1.200, consistencia 40 %.
- **Protecciones de entrada:** las de 50K.
  - Margen al límite ≥ 240 (200 + 20 %).
  - No abre con saldo menor a 40.000.
  - Un límite que deje más de 6.000 de margen se toma como mal cargado.
- **Contraste:** C# = Python en el seguimiento del stop y en E2S de día y de noche, con casos sintéticos del plan nuevo (`tools\bot_contraste.py`: `P200`). Hubo 270 caminos, 79 días y 87 noches con 200/450, y todos COINCIDEN. El panel toma «200/450» como 50K.
- **Lectura P200-v0.** Es DESCRIPTIVA: el plan lo eligió el usuario.
  - Ficha `evidencia\p200_ficha.md` (sha256 1eded6fd…bca2), fijada a las 10:38:55, antes del código.
  - Código `tools\p200.py` (sha256 77aee04e…88cc), una sola corrida a las 10:40:34.
  - Datos: E2S con barras de minuto, 891 días de NY y 938 noches hasta el 10/12/2026. Vara: el 250/350.
  - **NY, CAMINO:**
    - 200/450: 469 operaciones, ganan 52 %, +27,82 USD por operación, +13.050 en total. Llegan al objetivo 101.
      - Por año: 2023 +2.684, 2024 +3.743, 2025 +2.533, 2026 +3.239.
    - 250/350: 463 operaciones, ganan 62 %, +25,72 por operación, +11.909 en total.
  - **NY, PESIMISTA:** los dos pierden. El 200/450 −23,17 por operación; el 250/350 −46,37.
  - **Señales:** 463 las toman los dos; en 327 de esas el stop queda a la misma distancia. 6 las toma solo el 200/450, todas con x1: −356 en total.
  - **Noche, CAMINO:** el 200/450 +6,70 por operación (237 operaciones, +1.588), negativo de 2022 a 2024. El 250/350 +17,59 (+4.098). **Con este plan la noche suma poco y quema más.**
  - **50K nueva desde cada una de las 891 fechas (los días son días de la cuenta):**
    - **200/450, solo NY:** pasa 82,3 %, se quema 3,1 %, sin terminar 14,6 %. Mediana de **148 días** hasta pasar (p25 115, p75 202). Pasa dentro de 60 días solo el 3,0 %.
    - 200/450 con la protección: pasa 80,1 % / frenada 5,3 %.
    - 200/450, NY + noche: pasa 77,1 % / se quema 16,4 %.
    - 200/450, PESIMISTA: se quema 92,7 %.
    - Vara 250/350, solo NY: pasa 69,4 % / se quema 10,8 %, mediana 166 días. NY + noche: pasa 79,2 % / se quema 11,2 %. PESIMISTA: se quema 95,3 %.
  - **Consistencia:** en ninguna fecha, con ninguno de los dos planes, la cuenta llegó a +3.000 sin pasar por la regla del 40 %.
  - Resultados en `evidencia\p200_resultados.txt` y `evidencia\p200_operaciones.csv`.
- **Cómo leerlo:**
  - La diferencia por operación con el 250/350 (+2,10 con CAMINO) es chica y no es una ventaja demostrada.
  - El 200/450 quema menos porque arriesga el 10 % del MLL en vez del 12,5 %.
  - Con cualquiera de los dos, pasar la 50K con E2S lleva meses.
  - Con el 200/450, recomiendo «Operar la noche» = No.
- **No está probado dentro de NinjaTrader:** el plan nuevo con órdenes. Instalar solo con el OK del usuario, fuera de la sesión y sin posiciones abiertas, respaldando antes los CSV del bot.

**0.10.0 — plan 125/1000 para la LucidPro 25K (15/12, pedido del usuario: «tengo una cuenta PRO de 25K que la puedo pasar en un solo día … buscar riesgo de 125_1000 bien agresiva»). INSTALADA el 15/12 a las 10:54:46 ART, a pedido del usuario («instala ahora estamos a tiempo todavia»); la versión anterior quedó en `backups\20261215_105446-instalar\` y los CSV del bot en `evidencia\respaldo_bot_20261215_antes_0.10.0\`. COMPILADA a las 10:55:01; la DLL contiene `P125_1000` y «0.10.0». `probar` TODO OK (`BotCheck` 156 ok; 10 mutaciones del plan nuevo detectadas; precompilación 0 errores).**
- **Qué agrega:** el plan `P125_1000` (número 4, al final: los planes ya guardados en NinjaTrader no cambian). Pierde 125 / gana 1.000 con las mismas cantidades que 125/175 (`Pro25K x1/x2/x5`: stop 250/125/50 ticks, objetivo 2.000/1.000/400 ticks = 500/250/100 puntos). Como el stop es el mismo, **entra en las mismas señales que 125/175; cambia solo la salida**. El stop se mueve con la regla de siempre: al 50 % del objetivo (+500 USD) pasa a entrada + 1 tick y sigue en pasos de 4.
- **Cuenta simulada (modo Observar):** LucidPro 25K de evaluación (`BotLucidSim.EvalPro25K`): objetivo 1.250, MLL 1.000 por cierre con bloqueo en 25.100 al superar 26.100, **sin DLL y sin consistencia** (centro de ayuda de Lucid leído el 15/12/2026). Panel: «25K PRO simulada».
- **Protecciones de entrada:** las mismas que 125/175 (margen al límite ≥ 150; un límite que deje más de 3.000 de margen se toma como mal cargado). Con órdenes, el usuario crea la instancia y carga alias, autorización y MLL; nada se activa solo.
- **Contraste:** el seguimiento del stop, la cuenta simulada y E2S de día y de noche C# = Python ahora incluyen casos sintéticos del plan nuevo (`tools\bot_contraste.py`: `PRO25`). El panel de seguimiento reconoce «125/1000» como 25K (para una PRO, cargar consistencia 100 y DLL vacío).
- **Lectura PRO25-v0** (ficha `evidencia\pro25k_ficha.md`, sha256 613bd345…156e, fijada a las 10:42:06, antes del código; `tools\pro25k.py`, sha256 6dcab8ad…4bec, una sola corrida a las 10:43:49; DESCRIPTIVA, el plan lo eligió el usuario). E2S con minutos, 891 días de NY y 938 noches hasta el 10/12/2026, CAMINO:
  - NY 125/1000: 463 operaciones, ganan 25 %, +19,84 USD por operación, +9.185 en total; llegan al objetivo 24 (5 %), ganan 500 o más 44. Por año: 2023 +3.896, 2024 +411, 2025 +280, 2026 +2.981. PESIMISTA: +1.916 (+4,14 por operación). Vara 125/175: +11,25 por operación (+5.209), PESIMISTA −8.954.
  - Noche 125/1000: 233 operaciones, −713,50 (con 125/175 la noche daba +2.131): **con este plan la noche resta**.
  - PRO 25K nueva desde cada una de las 891 fechas, solo NY: **pasa 43,9 % / se quema 53,5 %**, mediana 25 días hábiles hasta pasar (p25 15, p75 41); pasa dentro de 5 días 1,3 %, de 10 días 5,7 %, de 20 días 17,1 %. Con la protección del bot: pasa 41,8 % / frenada 55,7 %. NY + noche: pasa 39,6 % / se quema 58,1 %. PESIMISTA solo NY: pasa 33,0 % / se quema 64,4 %. Vara 125/175 solo NY: pasa 43,1 % / se quema 43,9 %, mediana 83 días.
  - **Pasar en un día:** 1 de 891 fechas (noche + NY). Con E2S (una operación por sesión) y un objetivo de 1.000 < 1.250, una sola operación no alcanza.
  - Resultados en `evidencia\pro25k_resultados.txt` y `evidencia\pro25k_operaciones.csv`.
- **No está probado dentro de NinjaTrader:** un objetivo propio a 100–500 puntos de la entrada y la salida de las 15:55 con este plan. Instalar solo con el OK del usuario, fuera de la sesión y sin posiciones abiertas (respaldar antes los CSV del bot).

**0.9.1 — E2S el primer día de cada contrato (14/12, pedido del usuario: «esto tenemos que corregirlo porque ya hoy nos perdimos una operativa»). INSTALADA 14/12 13:34 ART (respaldo de la versión anterior en `backups\20261214_133440-instalar\`), COMPILADA 13:53:43. `probar` TODO OK (`BotCheck` 139 ok; 2 mutaciones de la regla nueva detectadas; precompilación 0 errores).**
- **Qué pasó el 14/12:** era el primer día del MNQ 03-27 para NinjaTrader. La referencia de E2S (la RTH del viernes 11/12) era de antes del rollover, así que el bot no armó E2S y no tomó la ruptura del máximo. Hasta la 0.9.0 el bot hacía lo mismo que los estudios: E2S-M-v1 y CAND-v1 saltean el día cuyo día anterior es de otro contrato, así que esos días nunca se midieron. En la base de minutos, el contrato principal por volumen cambia ese mismo lunes (dos veces el martes, en 2025). El viernes anterior, el contrato nuevo tiene entre el 1 % y el 39 % del volumen RTH del viejo (casi siempre menos del 20 %).
- **Qué cambia:** el primer día del contrato, y la noche anterior (domingo), E2S usa el máximo, el mínimo y la U de la RTH del día hábil anterior de ESE contrato, que la gráfica tiene cargada (`BotRollover.E2RefOk` en `src\BotCore.cs`). A esa RTH no le puede faltar nada más (inicio tardío, fin temprano, feriado, en curso). Los días anteriores al rollover siguen sin ser evaluables, y H2 no cambia.
- **E2S-ROLL-v1** (ficha `evidencia\e2s_rollover_ficha.md`, sha256 0aba83cf…1df6, fijada a las 11:46:22, antes del código; `tools\e2s_rollover.py`, sha256 d253e4a4…45af, una sola corrida a las 11:46:58). Es descriptivo, con el mismo código que E2S-M-v1. Hubo 14 días del rollover evaluables entre diciembre de 2022 y septiembre de 2026, con 7 señales:
  - 50K con CAMINO: 5 ganan y 2 pierden, +505,50 USD. Con PESIMISTA: −137.
  - 25K con CAMINO: +169. Con PESIMISTA: −44.
  - **Lectura: SIN ALARMA.** Con 7 operaciones no se puede confirmar ni rechazar una ventaja propia de ese día. El nivel del contrato nuevo queda a pocos ticks del nivel del viejo + spread; una vez a −35/−40 ticks (16/12/2024). Resultados en `evidencia\e2s_rollover_resultados.txt` y `evidencia\e2s_rollover_operaciones.csv`.
- **Impacto:** el cambio actúa un día (y una noche) por trimestre. El próximo es el rollover de marzo de 2027.
- **No está probado dentro de NinjaTrader.** Al reactivar las instancias, el pase histórico debería mostrar el 14/12 como día evaluable (fila `HISTORICO`, sin orden real).

**0.9.0 — sesión de noche: «Operar la noche (Asia)» (11/12, pedido del usuario después de E2S-ASIA-v1 y de la verificación con segundos). INSTALADO 11/12 20:13 ART con NinjaTrader cerrado (respaldo en `backups\20261211_201307-instalar`; trae también la 0.8.1); falta compilar con F5. `probar` TODO OK (`BotCheck` 132 ok; E2S de noche C# = Python en 400 noches sintéticas, con control negativo; 2 controles negativos estáticos nuevos detectados; precompilación 0 errores).**
- **Qué hace:** con el interruptor nuevo en Sí (de fábrica NO; solo lo activa el usuario en cada instancia), además de lo de día la instancia opera la regla PRINCIPAL de E2S-ASIA-v1: franja de 21:00 a 03:00 hora argentina, de domingo a jueves; niveles = máximo y mínimo de la RTH del día hábil más reciente (la que acaba de terminar; el domingo, la del viernes) y su U; ruptura por 1 tick a favor, a mercado; el lado que ya abre afuera a las 21:00 no cuenta; entradas hasta las 02:30; salida por tiempo 02:55; red de seguridad 03:05; una operación por noche. No es la variante con stops a la escala de la noche (esa pide una ficha nueva con noches nuevas).
- **Mismo camino que E2S de día:** `BotNight` (horas, puro) + el mismo `BotE2Day` con otro último segundo en `src\BotCore.cs`; en la estrategia, `NightTick` → `StartNightOrder` → `SendMarketEntry`, detrás de `CanTrade` y de `EntryBlock` (`probar` [1b] exige que TODAS las entradas a mercado pasen por `EntryBlock` y que `TradeNight = false;` sea el valor de fábrica). Stop y objetivo propios, movibles a mano; una posición a la vez con el día.
- **Registro y cuenta simulada:** la operación de noche va al mismo archivo con `setup` = `E2S-ASIA-v1` y la fecha operativa siguiente (el día de la cuenta en Lucid); en modo Observar suma en ese día de la cuenta simulada. Motivos nuevos: `CANCELADA_0255`, `FLAT_0305`.
- **Para operar SOLO de noche** en una instancia: «Sumar E2S» y «Operar H2» en No y «Operar la noche (Asia)» en Sí.
- **Requisitos:** la gráfica con horario completo (ETH; con un horario solo RTH no llegan precios de noche y el panel Completo lo dice); la PC sin suspenderse y NinjaTrader conectado toda la noche; la RTH anterior cargada y completa en la gráfica.
- **Lo que NO está probado:** nada de esto corrió dentro de NinjaTrader. Falta ver de noche: que lleguen los precios de la franja, la entrada, la salida de las 02:55 y la red de las 03:05, en Playback101 o Sim101, antes de activarlo en una cuenta real. El deslizamiento real de noche tampoco está medido. Evidencia de la regla: E2S-ASIA-v1 (+2.131 en la 25K, 233 operaciones en 937 noches, una cada cuatro) y E2S-ASIA-SEG-v1 (SE MANTIENE).

**0.8.1 — al apagarse cancela su orden de entrada pendiente (10/12, pedido del usuario: «eso sí, dale, vamos con esa pequeña mejora»). SIN INSTALAR. `probar` TODO OK (`BotCheck` 119 ok; 5 mutaciones de la regla nueva detectadas; 4 controles negativos estáticos nuevos detectados; precompilación 0 errores).**
- **Qué pasó el 09/12:** la instancia de la 50K-Warning (con «Operar H2» en Sí) se deshabilitó a las 12:13 ART con la orden límite de H2 de compra x3 en el mercado. En la configuración de NinjaTrader, *cancelar órdenes de entrada al deshabilitar* y *cancelar órdenes de salida al deshabilitar* están apagadas, y la orden de H2 es viva hasta cancelarla. Quedó en la cuenta sin el bot, se movió a mano por encima del precio, se ejecutó a las 12:37:40 sin stop y se cerró a mano a las 12:38:18.
- **Ahora:** al apagarse la estrategia (deshabilitarla, quitarla, recargar NinjaScript o cerrar NinjaTrader), si llegó a tiempo real y una orden de entrada suya sigue enviada, viva o ejecutándose en parte (`BotExits.EntryLeftAtStop`), el bot pide a la cuenta que cancele **esa** orden. Lo anota en el registro (`CANCELADA_AL_APAGAR` si no se había ejecutado nada; si se había ejecutado una parte, una nota con lo que faltaba) y lo avisa en la ventana de salida y en el registro de NinjaTrader.
- **El stop y el objetivo de una posición abierta no se tocan:** siguen protegiéndola, como hasta ahora. Por eso la opción de NinjaTrader *cancelar órdenes de SALIDA al deshabilitar* tiene que quedar **apagada**; la de *entrada* puede quedar prendida como segunda capa.
- **Única excepción a «de la cuenta solo se lee»:** `Account.Cancel` con la orden de entrada del propio bot, en una sola línea, dentro de la región ÓRDENES y detrás de `CanTrade`. Los métodos de órdenes de la estrategia ya no manejan órdenes al apagarse; la cancelación por la cuenta no depende de eso. El control [1b] de `probar` acepta solo esa línea y detecta como problema: cancelar todas las órdenes de la cuenta, cancelar por la cuenta fuera de la región, apagarse sin cancelar la entrada y cancelar sin la regla.
- **No verificado en NinjaTrader:** que la cancelación salga al deshabilitar con la conexión de Tradovate. Ensayo propuesto fuera de la rueda, en Playback101 con la repetición del 09/12 (ese día hubo orden límite de H2): modo `OrdenesSoloSim`, «Operar H2» en Sí, esperar a que aparezca la orden de H2, deshabilitar el bot y mirar la pestaña Órdenes (tiene que quedar cancelada) y la ventana de salida (el aviso del bot).

**0.8.0 — plan que cambia según el margen, para remontar la 50K-Warning (08/12, pedido del usuario: «agreguemos ese cambio automático de 125_175 a 250_350»). INSTALADO 08/12 13:12 ART. `probar` TODO OK (`BotCheck` 111 ok; 4 mutaciones de la regla nueva detectadas; precompilación 0 errores).**
- **Plan nuevo `P125_175_a_250_350`:** en cada señal mira el margen de la cuenta (saldo − límite de pérdida cargado en la instancia). Con margen menor que **«Margen para pasar a 250/350»** (opción nueva, **600** de fábrica, mínimo 300) opera **125/175**; desde ahí, **250/350**. Si una pérdida lo baja del umbral, la señal siguiente vuelve a 125/175. Las protecciones son las de siempre con los montos del momento: con 125/175 abre desde 150 de margen y con 250/350 desde 300.
- Sin margen conocido usa 125/175: en el recorrido histórico con órdenes (operaciones virtuales) y en `OrdenesSoloSim` sin límite cargado. En modo Observar usa el margen de la 50K simulada.
- Cada fila del registro lleva el plan con el que se operó (`125/175` o `250/350`); el panel de la gráfica dice, por ejemplo, `125/175 (mixto: 250/350 con margen 600)`.
- **Por qué (lectura REMONTAR-v0, `tools/remontar_50k.py`, `evidencia/remontar_50k_resultados.txt`; descriptiva):** la 50K-Warning tenía el 08/12 saldo 49.564 y límite 49.177 (margen 387; meta 50.900 = +1.336). Con E2S en los 695 días del estudio en minutos, empezando en cada día: 250/350 fijo llega en el 17 % (una sola pérdida la frena), 125/175 fijo en el 41 % (mediana 92 días hábiles), **125/175 → 250/350 con margen 600 en el 49 % (mediana 66)**; ninguno se quema con la protección. El umbral 600 se eligió entre cuatro probados (600, 750, 900, 1.100) después de ver los resultados fijos; 600 y 750 casi iguales. Con el simulador pesimista ningún camino llega.
- **Para usarlo:** una instancia nueva para la 50K-Warning (alias, autorización y límite 49177 los carga el usuario), *Plan* `P125_175_a_250_350`. Las instancias que ya existen no cambian (la opción nueva vale 600 y solo la usa el plan mixto).

**0.7.0 — el stop y el objetivo se pueden mover a mano (08/12, pedido del usuario: «que pueda tomar la operativa pero que nos deje modificar el stop, hoy no me dejó»). INSTALADO 08/12 12:24 ART («instala 0.7.0»; antes se comprobó en el registro que las cuatro cuentas estaban sin posición y sin órdenes vivas); NinjaTrader compiló solo (DLL 12:25:01). Junto con el bot entró `MNQDelta` 0.1.2 (la corrección del panel vacío, probada desde el 06/12). Respaldo de lo anterior: `backups\20261208_122446-instalar`. Los CSV del bot con las operaciones reales del 08/12 quedaron copiados en `evidencia\respaldo_bot_20261208_antes_0.7.0\`: al reactivarse, cada instancia reescribe su CSV desde lo que recorre y las de hoy pasarían a figurar como HISTORICO.**
- **Qué pasó el 08/12 (registro y trace de NinjaTrader, cuentas enmascaradas):** E2S compró a las 09:36 ET en tres cuentas (50K-A x2, 25K-B x1, 25K-ANODLL x1). A las 11:44:03 y 11:44:07 ART el usuario arrastró el stop de una 25K de 26.684,75 a 26.679 y después a 26.680,75: **Tradovate aceptó los dos cambios** («RiskPassed», «Replaced»), pero NinjaTrader siguió mostrando 26.684,75 y en el paso siguiente del stop que sigue (11:45:01) el bot lo llevó a 26.685,75. Causa: el stop y el objetivo eran los métodos Set de NinjaTrader, que vuelven a poner el precio de la estrategia en cada barra; el bot usa una serie de 1 tick, así que eso pasa en cada tick ([foro de NinjaTrader](https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1263537-sl-and-tp-reset-back-to-original-values-on-each-candle-if-i-move-them-manually), [otro hilo](https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1295848-manual-stop-loss-move-not-working-when-set-using-setstoploss)). Además hubo **~4.500 pedidos internos de cambio** en 11:36–11:46 (hasta 860 por minuto en una cuenta) que NinjaTrader encoló; al bróker llegaron ~60 (13 a 19 por minuto entre las tres cuentas).
- **Qué cambia:**
  - El stop y el objetivo son **órdenes propias del bot** (stop a mercado y límite, vivas hasta cancelarlas), colocadas con la ejecución de la entrada desde el precio real. Se llaman «Stop bot» y «Objetivo bot» en la gráfica.
  - El bot cambia una orden **solo si su precio es otro y no hay un pedido en curso** (`BotExits.NeedsSend`): se terminan los pedidos en cola.
  - **Si movés el stop o el objetivo a mano, el bot lo detecta y deja tu precio por el resto de la operación** (no lo vuelve a mover; solo ajusta la cantidad a la posición). Lo detecta aunque NinjaTrader informe el precio viejo, como el 08/12 (`BotOrderWatch`: un cambio que empieza sin un pedido del bot y pide otro precio es del usuario; uno repetido al mismo precio, no). En el panel: `stop 26.679,00 a mano`. En el registro: motivo `STOP_MANUAL` u `OBJETIVO_MANUAL` y la hora en la nota. **Las salidas de las 15:55 y 16:40 siguen.**
  - **Si cancelás el stop** y la cuenta sigue en posición, a los 2 s el bot avisa fuerte (alerta con sonido) y el panel dice `stop CANCELADO`. **No lo repone:** el bot no ve un stop que hayas puesto aparte, y si salieran los dos la cuenta quedaría al revés. El objetivo cancelado tampoco se repone.
  - **Si cerrás la posición a mano**, a los 2 s el bot cancela lo suyo, registra `CERRADA_MANUAL` (no ve el precio de esa salida: lo da el saldo de la cuenta), avisa y **se apaga**: para NinjaTrader la estrategia sigue en posición y al cierre de la sesión mandaría una salida que dejaría la cuenta al revés. Hay que volver a activarlo antes de la rueda siguiente.
  - Ni el stop, ni el objetivo, ni una salida por hora cubren más contratos de los que la cuenta tiene en la dirección del bot (`BotExits.ProtectQty` y `BotExits.SafeExitQty`): si cerrás una parte a mano, el stop baja a lo que queda.
- **Verificado:** `BotCheck` 97 ok (37 nuevas con secuencias de estados como las del 08/12: el precio viejo informado y el «Change submitted» repetido) y 11 mutaciones del núcleo detectadas; panel 153 ok (2 nuevas); `probar` (ver abajo). **No verificado:** nada de esto corrió dentro de NinjaTrader. Falta ver en Playback101 / Sim101: que la orden propia se pueda arrastrar y quede ahí, que el bot lo detecte, el aviso de stop cancelado, el cierre a mano con el bot apagándose, un objetivo y la salida de las 15:55. Con Tradovate (cuenta real) falta ver si NinjaTrader informa el precio nuevo de un cambio manual (el 08/12 no lo hizo con los métodos Set).
- **Riesgo conocido:** si arrastrás el stop del otro lado del precio, el bróker rechaza el cambio y NinjaTrader, con el manejo de errores del bot (*StopCancelClose*), cierra la posición y detiene la estrategia. Es lo mismo que pasaba antes con un rechazo.

**0.6.0 — un bot por cuenta (04/12, pedido del usuario: «quiero hacer los bots para cada cuenta para poder operarlas en todas las cuentas»). INSTALADO 04/12 09:29 ART. `probar` TODO OK (00:45 ART). Ninguna cuenta real quedó habilitada: eso lo hace solo el usuario, cuenta por cuenta, dentro de NinjaTrader.**
- **Cómo se arma:** una instancia de `MNQBotH2` por cuenta (Control Center → Estrategias → Nueva estrategia, o en un gráfico), cada una con SU cuenta, su plan y su grupo «4. Cuenta real». Todas ven la misma señal y cada una envía sus propias órdenes: van para el mismo lado en todas las cuentas (no es cobertura).
- **Plan nuevo `P125_175`** para las cuentas de 25K: plantillas `Only25K x1/x2/x5` (las mismas de NinjaTrader); la cuenta simulada del modo Observar pasa a ser la 25K (MLL 1.000, objetivo 1.250). Las de 50K siguen con `P250_350` (o `P150_250`).
- **Modo nuevo `OrdenesCuentaReal`.** Envía órdenes en la cuenta de esa instancia solo si el usuario cargó ahí mismo tres datos (de fábrica vacíos; el código no los asigna y `probar` lo controla):
  - **Autorizo esta cuenta:** los últimos 4 caracteres del nombre de ESA cuenta. Una configuración copiada a otra cuenta no sirve.
  - **Alias:** el nombre con el que la cuenta aparece en el panel, en el registro y en el archivo (`bot_h2_operaciones_<alias>_<instrumento>.csv`). El identificador de la cuenta no se muestra ni se escribe en ningún lado.
  - **Límite de pérdida de la cuenta (MLL):** el saldo en el que la cuenta se pierde. Hay que actualizarlo cuando Lucid lo sube.
- **Protecciones antes de ABRIR (nunca frenan una salida):**
  - El bot **no abre una operación cuyo stop pueda llegar al límite de pérdida**: el margen (saldo − límite) tiene que cubrir el riesgo del plan + 20 % (300 con 250/350, 180 con 150/250, 150 con 125/175). Si no alcanza, el panel dice «NO ABRE» con los números, antes de que llegue la señal.
  - No abre si no puede leer el saldo, si el plan es de 50K y el saldo es de una cuenta más chica, o si el límite cargado no parece de esa cuenta (margen mayor que 3 veces su MLL: un dígito de menos).
  - No abre si la cuenta ya tiene una posición en el instrumento (una operación manual u otra estrategia). Vale también en Sim101 / Playback101.
  - Una sola instancia con órdenes por cuenta: la segunda queda BLOQUEADA.
- **Ensayo:** en Sim101 / Playback101 el modo `OrdenesCuentaReal` funciona sin autorización y con las mismas protecciones (el panel dice ENSAYO). Sirve para probar la configuración de una cuenta antes de usarla en la real.
- `OrdenesSoloSim` no cambió: solo Sim101 / Playback101. El modo de fábrica sigue siendo Observar.
- El panel con una cuenta real dice `BOT E2S · REAL <alias> · <plan> · …`. Cada vez que una instancia pasa a enviar órdenes en una cuenta real queda una línea en el registro de NinjaTrader (con el alias).
- Varias instancias escriben el mismo archivo de señales: cada una usa su propio temporal y reintenta.
- **Lo que este cambio NO prueba.** El camino de órdenes se ejecutó tres veces, todas en Playback101 con E2S: entrada a mercado y stop ejecutado (01/12, −252,50; el backtest daba −253). **Nunca se vio con órdenes:** el movimiento del stop al 50 %, el objetivo, la salida de las 15:55, una conexión en vivo (Sim101 con datos reales), ni nada en una cuenta de Lucid (rechazos, desconexiones, deslizamiento real en la apertura). Las protecciones nuevas tienen pruebas sintéticas (`BotCheck`, 60 ok) pero no corrieron todavía dentro de NinjaTrader.
- **Orden sugerido para habilitar:** 1) instalar y ensayar la configuración de cada cuenta en Playback101 / Sim101 (modo `OrdenesCuentaReal`, «ENSAYO»); 2) dejar correr días enteros hasta ver una salida por objetivo o por stop movido y una por tiempo; 3) recién entonces una cuenta real, la que menos duela, y no la que está cerca del límite; 4) las demás después de varias operaciones iguales al registro esperado.
- Reglas de Lucid (leídas el 03/12 en su centro de ayuda): bots y copiadores permitidos en evaluación y fondeada; los errores del software corren por cuenta del trader. Conviene tener la confirmación por escrito del soporte.

Pedido del usuario (03/12): análisis y bot en Sim101. **Las cuentas Lucid siguen sin ejecución automática.** El bot sirve para medir si una ejecución automática reproduce el backtest; no cambia la conclusión de PASE-v1.

**Lectura `CUENTAS-v1` — E2S en cada tipo de cuenta del usuario (ficha fijada el 04/12/2026 00:50 ART, antes de correrla).**
- Pregunta: con las MISMAS señales de E2S-v1 y las mismas reglas de BT-v1, ¿cómo le va a una 25K con su plan 125/175 (`Only25K x1/x2/x5`; MLL 1.000, bloqueo 26.100 → 25.100, objetivo 1.250, DLL 600, consistencia 40 %) al lado de la 50K con 250/350? El usuario pidió un bot por cuenta y dos de sus cuatro cuentas son de 25K; hasta hoy E2S solo se midió en la 50K.
- No hay reglas nuevas ni variantes: mismas señales (`candidatos.py`), plantilla de más contratos cuyo stop cubre la estructura, stop a entrada + 1 tick al 50 % y de a 4 ticks, salida 15:55 ET, 1 tick de deslizamiento, comisión supuesta 1,00 por MNQ, los mismos 162 días.
- Control: la 50K tiene que reproducir lo publicado (68 operaciones, +4.732; empezando en cada uno de los 162 días: pasa 77, quema 0). Si no lo reproduce, la lectura no vale.
- Se informa, para cada cuenta: operaciones, total, total por contrato, la cuenta desde el primer día y empezando en cada uno de los 162 días (pasa / quema / sin terminar), veces que se toca la DLL y si la consistencia demora algún pase (así se sabe si vale igual para las cuentas con consistencia 50 % o sin DLL).
- Se informa además lo mismo con la protección del bot 0.6.0 (no abre si el margen al MLL es menor que el riesgo del plan + 20 %): una cuenta que así deja de operar se cuenta como FRENADA, no como pase.
- Es una lectura sobre la misma muestra de CAND-v1 (NO VALIDADO, menos de 30 operaciones por contrato): no agrega evidencia de ventaja; solo dice cómo se comportan las reglas de cada cuenta con esas mismas operaciones.

**RESULTADO `CUENTAS-v1` (04/12/2026 00:58 ART; script de trabajo, no se agregó a `mnq.ps1`).** Control cumplido: la 50K reproduce 68 operaciones, +4.732 y 77 / 0.

| | 50K · 250/350 | 25K · 125/175 |
|---|---|---|
| Operaciones (de 69 señales) | 68 | 68 |
| Total | +4.732,00 | +1.456,50 |
| Ganan / pierden (media) | 48 (+205) / 20 (−254) | 45 (+97) / 23 (−127) |
| Motivos | objetivo 22, stop 20, stop movido 26 | objetivo 19, stop 23, stop movido 26 |
| Plantillas | x2 49, x5 19 | x1 31, x2 37 |
| JUN (25 op.) / SEP (23) / DEC (20) | +932 / +1.225 / +2.575 | **−204** / +676 / +984,50 |
| Desde el primer día | PASA el día 91 | PASA el día 125 |
| Empezando en cada uno de los 162 días | pasa 77 / quema 0 / sin terminar 85 (mediana 81 días) | pasa 77 / quema 0 / sin terminar 85 (mediana 72 días) |
| Peor racha de pérdidas | 3 operaciones, −768 (38 % del MLL) | 5 operaciones, −634 (63 % del MLL) |
| DLL tocada | 0 veces | 0 veces |

- **La 25K no es «la 50K a la mitad».** Gana menos de un tercio (+1.456,50 contra +4.732) y **pierde en JUN (−204)**: con la regla que se usó para sumar un candidato (ganar en TODOS los contratos), E2S con las plantillas de 25K **no la cumple**. La causa son los escalones de contratos: con una estructura de 101 a 125 ticks la 50K usa x2 (stop de 250 ticks, mucho más lejos que la estructura) y la 25K usa x2 (stop de 125 ticks, pegado a la estructura); salen 3 stops más y 3 objetivos menos. No se probó ningún otro escalón (sería elegir después de mirar).
- En ninguna de las dos cuentas hubo quema empezando en cualquiera de los 162 días, pero en la 25K la peor racha se lleva el 63 % del MLL (38 % en la 50K): menos margen.
- La DLL no se toca nunca y la consistencia no demora ningún pase (con 40 %, 50 % o sin regla: 77 / 0 / 85; sin DLL, igual). **Vale igual para las cuatro cuentas del usuario** (con o sin DLL, consistencia 40 % o 50 %).
- Protección del bot 0.6.0 (no abre si el margen al MLL es menor que el riesgo + 20 %): en una cuenta nueva no cambia nada (0 señales sin abrir, mismos 77 / 0 / 85 en las dos).
- **Cuenta cerca del límite** (50K, saldo 49.971, MLL 48.997; dato del 03/12), plan 250/350: sin protección pasa 75 / quema 7 / sin terminar 80 (igual que lo informado el 03/12); **con protección pasa 66 / quema 0 / frenada 26 / sin terminar 70**. La protección evita las 7 quemas y a cambio frena 9 recorridos que después se recuperaban y pasaban. Frenada = la cuenta sigue viva y el bot deja de abrir: decide el usuario (plan más chico, operar a mano o esperar). Con el plan 150/250 en esa cuenta: pasa 4 / quema 0 / frenada 3 / sin terminar 155.

**0.5.0 — «Operar H2», de fábrica en No: la base es E2S y H2 solo se observa (03/12, decisión del usuario; prioridad: no quemar las cuentas).**
- Con **No**: en la aceptación, H2 arma su orden límite **simulada** (la misma `BotShadow` del modo Observar) también cuando el bot está en OrdenesSoloSim. No hay orden en NinjaTrader, no ocupa el lugar de E2S y no suma en la 50K simulada. En el registro la fila lleva cuenta `OBSERVAR` y la nota «simulada: H2 solo observa».
- Con **Sí**: H2 opera como en la 0.4.0 (orden límite real en Sim101 / Playback101; en Observar suma en la 50K simulada).
- Panel: `BOT E2S · Playback101 · 250/350 · …` (o `E2S observa (sin órdenes) · …`); en Completo, un renglón «H2 solo observado» con sus operaciones simuladas y USD.
- Las órdenes simuladas se cierran al final del día en cualquier modo (`CloseShadows`). Los candados no cambian: de fábrica Observar; órdenes solo detrás de `CanTrade`, solo Sim101 / Playback101.

**0.4.0 — E2S con órdenes, solo en Sim101 / Playback101 (03/12; el usuario pidió arrancar con el simulador para llegar a un bot automatizado).**
- **Cómo entra:** cuando el detector marca la ruptura, envía una orden **a mercado** con la cantidad de la plantilla (`SendMarketEntry`, dentro de la región ÓRDENES y detrás de `CanTrade`). Es lo mismo que supone la simulación: entrada en el momento de la ruptura, con deslizamiento. El stop y el objetivo se ponen desde la entrada teórica y, después de la ejecución, se llevan al precio real.
- **Por qué a mercado y no con dos órdenes stop esperando:** en el modo simple de NinjaTrader no pueden convivir dos entradas pendientes en sentidos contrarios.
- **Una posición a la vez.** La cuenta tiene una sola posición neta. Si H2 tiene una orden o una posición abierta cuando llega la ruptura, E2S no opera ese día; si E2S está en posición cuando H2 acepta, H2 no pone su orden. Los dos casos quedan en el registro como `OCUPADO`. El backtest cuenta las dos por separado: es una diferencia esperada (en 162 días hubo 28 con las dos operaciones).
- **Gestión:** la misma de H2 (stop al 50 %, salida 15:55 ET, red de seguridad 16:40 ET).
- **Candados sin cambios:** modo de fábrica Observar; órdenes solo con *Modo* = OrdenesSoloSim y cuenta `Sim101` o `Playback101`; `probar` [1b] con sus tres controles negativos.
- **No probado:** ninguna orden real del simulador, ni de H2 ni de E2S. Lo que se verificó es la compilación previa y el control estático.

**0.3.1 — contratos anteriores (03/12).** Un día posterior al último día del contrato como principal no es evaluable (`FindContractTo`, la misma regla de `MNQHistoria`): no arma H2 ni E2S y no suma en la 50K simulada. Motivo en el registro de señales: "el contrato ya no era el principal (después del rollover)". Para recorrer un contrato entero conviene `MNQHistoria`: el bot carga todos los ticks del gráfico en memoria.

**Control con datos reales — `tools\bot_disco.py` (03/12).** Lee los ticks del disco de NinjaTrader (`db\tick\<instrumento>`, solo lectura), arma las barras de 1 segundo y aplica `e2s_signal` y la plantilla de `candidatos.py`; compara con las filas E2S del registro del bot. Sirve para cualquier contrato que el bot haya recorrido, esté o no en la historia. `mnq.ps1 bot` lo corre solo. Primera corrida: MNQ 06-26, 12 días, 6 con evento (4 operaciones y 2 sin plantilla): **COINCIDE**.

**0.3.0 — E2S-v1 en modo Observar (03/12, aprobado por el usuario después de ver CAND-v1).**
- **Qué es:** ruptura por 1 tick del máximo o del mínimo RTH de ayer antes de las 15:30 ET, a favor. Entrada a mercado en ese precio, nivel ± 1 tick más 1 tick de deslizamiento. Plantilla por estructura (2U + 2 ticks), la misma gestión de H2 y salida 15:55 ET. Una por día: el primer lado que rompe. Si la RTH abre ya afuera de un nivel, ese lado no cuenta.
- **Solo en modo Observar.** E2S no tiene ningún camino de órdenes: con *Modo* = OrdenesSoloSim el bot opera solo H2. Propiedad *Sumar E2S (solo en modo Observar)*, encendida de fábrica.
- **Dónde está:** `BotE2Day` (detector) y `BotShadow.Market` (posición simulada que entra a mercado) en `src\BotCore.cs`. Los niveles se preparan en el primer precio de la RTH, porque muchas rupturas son en el primer minuto.
- **50K simulada:** el día es la suma de las operaciones de H2 y E2S; lo peor del día, la suma de lo peor de cada una (como CAND-v1). Pueden estar las dos abiertas a la vez; se cuentan por separado.
- **Panel:** `H2 + E2S observa (sin órdenes) · 250/350 · +X USD en N días · K op.`; *Completo* agrega cuánto aportó cada setup.
- **Registro:** el mismo archivo `bot_h2_operaciones_OBSERVAR_<instrumento>.csv`, con la columna nueva `setup` (`H2-v1` o `E2S-v1`). `mnq.ps1 bot` compara cada setup con lo suyo: H2 con `backtest_operaciones.csv` y E2S con `candidatos_operaciones.csv`, y da el total.
- **Contraste en `probar` [3v]:** `BotE2Day` + posición a mercado contra `candidatos.py` en 400 días sintéticos precio a precio: 108 objetivo, 51 stop, 47 stop movido, 99 tiempo, 15 sin plantilla, 79 sin evento y 1 con los dos lados en el mismo segundo. COINCIDE en evento, lado, segundo, entrada, estructura, plantilla, salida, ticks, USD y lo peor. Control negativo: el máximo de ayer 1 tick más alto solo en C#.
- **Diferencia esperada con el backtest:** el bot procesa cada precio después del evento; el backtest, en el segundo de la entrada, solo mira el stop. Con stops de 12 a 62 puntos no debería cambiar ningún resultado; si cambia alguno, se mira ese día.

**0.2.0 — modo Observar (03/12, pedido del usuario al instalar: "que no abra posiciones ni nada; lo que sí, cuánto beneficio tuvimos y en cuántos días").**
- *Modo* = **Observar** de fábrica: **no envía ninguna orden** (todos los métodos de ÓRDENES preguntan `CanTrade`, y `BlockReason` empieza bloqueando todo fuera de *OrdenesSoloSim*). Con órdenes solo si el usuario elige *OrdenesSoloSim*, y aun así solo en Sim101 / Playback101.
- En la aceptación simula la orden límite con las reglas del backtest (`BotShadow` en `src\BotCore.cs`): se ejecuta si el precio atraviesa el límite por 1 tick antes de las 15:30 ET; después stop con 1 tick de deslizamiento, objetivo atravesado y stop que sigue al 50 % (`BotExitSim`); a las 15:55 ET sale en el último precio anterior menos 1 tick.
- Cada día evaluable (con referencia del día anterior, como el backtest) se suma a una **50K de evaluación simulada desde 50.000** (`BotLucidSim`, las reglas de `run_account`: MLL por cierre con bloqueo en 50.100, DLL 1.200, objetivo 3.000, consistencia 40 %). Pasada o quemada, queda fija.
- Panel compacto, un renglón: `H2 observa (sin órdenes) · 250/350 · +920 USD en 104 días · 33 op.`, y `PASA el día N` o `QUEMADA el día N` si pasa. *Completo* agrega el saldo, lo que falta, el MLL, ganadoras, peor caída y fechas.
- Registro: `evidencia\bot_h2_operaciones_OBSERVAR_<instrumento>.csv` (mismas columnas; orden de salida "simulada"). `mnq.ps1 bot` lo compara con el backtest día por día y agrega cuánto ganó y en cuántos días, junto al backtest en esos mismos días.
- Los números de la gráfica cubren solo los días cargados en ese gráfico (desde el rollover del contrato). No tienen por qué dar +920: el backtest usa 104 días de dos contratos.

| | |
|---|---|
| Cuentas | Con órdenes: solo `Sim101` y `Playback101`, comparación exacta (`BotAccounts` en `src\BotCore.cs`). Con otra cuenta no envía nada y lo avisa en el panel, en la ventana de salida y con una alerta. El registro se llama `..._BLOQUEADA_...` y la cuenta aparece enmascarada. En modo Observar no envía nada con ninguna cuenta; igual se habilita en **Sim101**. |
| Señal | La misma de MNQH2 y del backtest: `H2Day` (`src\H2Core.cs`). Los días se arman igual: perfil RTH del día anterior, U y minutos desde una serie de 1 tick. |
| Orden | En la aceptación pone un límite en VAH + 0,25 U (compra) o VAL − 0,25 U (venta), que vale hasta las 15:30 ET. Lleva el stop y el objetivo de la plantilla elegida por estructura. *Plan* 250/350 = `Only50K x2/x5/x10`; 150/250 = x1/x2/x3/x6. Una orden por día: si el otro lado también se acepta, se registra y no se envía. |
| Gestión | Al 50 % del objetivo, el stop pasa a entrada + 1 tick y sigue de a 4 ticks (`BotTrail`, la misma regla que `simulate_atm`). Salida a mercado a las 15:55 ET y red de seguridad a las 16:40 ET (el flat de Lucid es a las 16:45). Si la ejecución salió a otro precio que el límite, stop y objetivo se recalculan desde la entrada real. |
| Días cargados (histórico) | NinjaTrader simula las órdenes: el límite se ejecuta solo si el precio lo atraviesa (*IsFillLimitOnTouch* = no) y stops y salidas a mercado llevan 1 tick de deslizamiento (*Slippage* = 1), como el backtest. |
| Registro | `evidencia\bot_h2_senales_<instrumento>.csv`, con las columnas de `h2_grafica`. `evidencia\bot_h2_operaciones_<cuenta>_<instrumento>.csv`, una fila por aceptación: orden, ejecución, movimientos del stop, salida, motivo y USD (comisión supuesta 1,00). |
| Contraste | `mnq.ps1 bot`: la señal contra Python (`h2_cruce.py --grafica`) y las operaciones contra `backtest_operaciones.csv` (`tools\bot_contraste.py`). Clasifica cada día: iguales, difieren, solo bot, solo backtest. |
| Controles en `probar` | **[1b]** Las órdenes solo pueden estar en la región ÓRDENES de `bot\MNQBotH2.cs`; cada método de esa región empieza con `CanTrade`; la cuenta se lee solo como `Account.Name`; la lista de cuentas es exacta. El modo de fábrica tiene que ser `RunMode = BotMode.Observar;`, el código no puede asignar *OrdenesSoloSim* y `BlockReason` tiene que empezar bloqueando todo fuera de ese modo. Tres controles negativos: una orden fuera de la región, un método sin `CanTrade` y el modo de fábrica cambiado a órdenes. El control [1] de `src\` ahora también detecta `EnterLongLimit` y parecidos (antes, `\bEnterLong\b` no los veía). **[3v]** `BotCheck`: 36 pruebas (incluye la orden simulada, la 50K simulada y el detector de E2S, casos hechos a mano). El stop que sigue en C# contra `simulate_atm` en 1.500 caminos sintéticos (338 objetivo, 401 stop movido, 585 stop) y la 50K simulada contra `run_account` en 2.000 cuentas sintéticas (551 pasan, 1.038 se queman, 411 sin terminar, 1.234 tocan la DLL): COINCIDE, cada uno con control negativo. |

**Diferencias esperadas con el backtest.**
- Modo Observar: las reglas son las del backtest. Solo cambia que el bot ve el orden de cada tick; el backtest, en el minuto de la ejecución, solo mira el stop. Si una operación da distinto, se mira ese día.
- Con órdenes, en tiempo real, Sim101 y Playback ejecutan un límite con solo tocarlo, y el backtest exige atravesarlo por 1 tick. Por eso puede haber operaciones "solo bot".
- La salida por tiempo del bot es a mercado a las 15:55. La del backtest es al cierre del minuto 15:54, con 1 tick de deslizamiento.
- En tiempo real el simulador ejecuta los stops sin ese tick.

**Probado el 03/12 (modo Observar, gráfico de MNQ 12-26 del usuario):** compiló dentro de NinjaTrader (08:11) y recorrió 18 días evaluables, del 04/11 al 02/12. La señal coincide con Python en los 16 días completos en común. Simuló 4 operaciones, **+465 USD**, y las 4 son idénticas al backtest (lado, plantilla, motivo, salida y USD); en los otros 11 días con aceptación ninguno de los dos operó.

**No probado todavía:** el modo Observar en tiempo real (una sesión en vivo). El modo con órdenes no se usa por pedido del usuario.

**Cómo probarlo (modo Observar):**
1. F5 en el NinjaScript Editor (hecho el 03/12).
2. Abrir un gráfico **aparte** de 1 minuto de MNQ 12-26, con *Días a cargar* ≥ 30. El bot suma una serie de 1 tick.
3. Estrategias → `MNQBotH2` → cuenta **Sim101**, *Modo* **Observar** (de fábrica), *Plan* 250/350 → habilitar. Recorre los días cargados y deja el resultado en el panel.
4. `mnq.ps1 bot`.

## Copiador `MNQCopiador` 0.1.0 — copia las operaciones manuales de una cuenta principal a las otras cuentas de evaluación (21/12/2026). INSTALADO el 21/12 a las 15:30:59 ART con NinjaTrader cerrado (falta F5); falta el ensayo en Sim101

**Ensayo del 21/12 (16:14–16:20 ART), principal Sim101, copia la cuenta de simulación «SimAccount1» en OrdenesCuentaReal (alias PRUEBA).** Primer intento: el copiador estaba puesto en Sim101 y se apagó al usar «Cerrar» del Chart Trader sobre Sim101, porque NinjaTrader apaga las estrategias de la cuenta que se cierra desde el Chart Trader. Regla: nunca cerrar una cuenta copia desde el Chart Trader. Segundo intento, completo:
- **Entrada:** venta x5 en la principal a 28.095,50 → copia x2 a 28.095,25, ejecutada 0,6 s después, con stop y objetivo en los mismos precios (OCO aceptado).
- **Movimientos:** tres movimientos de stop y objetivo copiados en 5 a 10 ms.
- **Salida:** los dos stops se ejecutaron en 28.111,75, el de la copia 0,09 s después, y el OCO canceló los objetivos. Principal −162,50, copia −66.
- **Defecto:** al saltar el stop, dos avisos falsos con sonido. Corregido en la **0.1.1** (INSTALADA el 21/12 a las 17:14:03 ART, falta F5): «principal sin stop», «sacó el objetivo», «cierre parcial» y «agregado» se avisan solo si duran 2 s. `CopyCheck` 81 ok, con el instante del ensayo reproducido; 6 alteraciones del núcleo detectadas.
- **Falta probar:** el cierre a mano de la principal.

**Pedido del usuario (21/12):** «tomar un trade y que este se replique en otra cuenta, respetando el riesgo-beneficio de esa cuenta» (si opera la 50K con su riesgo-beneficio, la 25K tiene que quedar ajustada al suyo), solo en las 3 cuentas de **evaluación**; la fondeada queda afuera («esa se va a operar manualmente y se cierra manualmente»). Un copiador externo sale caro: «necesitamos implementar uno nosotros». Antes de construirlo se revisó qué hay: NinjaTrader 8 de escritorio no trae copiador; el «Group Trade» de Tradovate no admite plantillas ATM ni stop/objetivo y manda la misma cantidad a todas las cuentas; Lucid permite copiadores y prohíbe operar en direcciones opuestas entre cuentas (el copiador nunca abre al revés).

**Decisiones del usuario (21/12, las cuatro recomendadas):** una principal fija; las copias siguen el cierre a mano y los movimientos del stop y del objetivo de la principal; tamaño = mismos precios de stop y objetivo que la principal con los contratos que entran en el riesgo de la cuenta copia, hacia abajo; y las plantillas Only sin trailing (ver «Lucid — plantillas ATM»).

**Cómo funciona** (`bot\MNQCopiador.cs` + núcleo `src\CopyCore.cs`):
- **Instancias:** una por cuenta COPIA, en una gráfica de MNQ. En «Cuenta principal» se elige la cuenta que se opera a mano. De la principal solo se LEE: posición, órdenes, conexión y sus eventos.
- **Cuándo copia:** cuando la principal abre desde cero (no una operación que ya estaba abierta al encenderlo), tiene stop y su posición quedó quieta 0,3 s. Una entrada de varios contratos puede ejecutarse en partes, y la ATM pone un stop por ejecución en el mismo precio: eso cuenta como un stop. Si a los 3 s no tiene stop, no copia (toda copia lleva stop).
- **Qué copia:** misma dirección, a mercado. Stop y objetivo en los MISMOS PRECIOS que la principal.
- **Tamaño:** los contratos que entran en «Riesgo por operación de esta cuenta», hacia abajo. Nunca más que la proporción con la principal (contratos de la principal × riesgo de la copia / riesgo de la principal), ni que el máximo de la cuenta (25K: 20, 50K: 40), ni que el margen al límite de pérdida / 1,2. Con las plantillas del usuario:

| Principal (50K, riesgo 250) | Copia 25K (riesgo 125) | Pierde / gana la copia |
|---|---|---|
| `Only50K x2` (stop 62,5 pts) | 1 contrato, mismos precios | 125 / 175 |
| `Only50K x5` (stop 25 pts) | 2 contratos, mismos precios | 100 / 140 (2,5 no existe: hacia abajo) |
| `Only50K x10` (stop 12,5 pts) | 5 contratos, mismos precios | 125 / 175 |

- **Mientras está abierta:** sigue los movimientos del stop y del objetivo de la principal. Si la principal queda sin stop o saca el objetivo, la copia conserva los suyos: su stop y su objetivo comparten un OCO, y cancelar solo el objetivo podría cancelar también el stop.
- **Cierre:** si la principal cierra (a mano, por su stop o por su objetivo), a los 2 s el copiador cierra lo que quede de la copia. Primero cancela su stop y su objetivo y recién después sale a mercado por lo que la cuenta tiene: nunca hay una salida a mercado con el stop vivo. Si la principal da vuelta la posición, la copia se cierra y lo nuevo no se copia.
- **Lo que NO copia:** operaciones del bot (sus órdenes «Stop bot», «Objetivo bot», `E2_`/`E2N_`/`H2_`), de otro copiador («Copia …»), cierres parciales y agregados de la principal (aviso), y nada si la cuenta copia ya tiene posición.
- **Intervención manual en la copia:** si el usuario mueve a mano el stop o el objetivo de la COPIA, quedan donde los deja y ya no siguen a la principal (`BotOrderWatch`, como el bot 0.7.0). Si cierra la copia a mano, el copiador cancela lo suyo y no la vuelve a abrir. Si cancela el stop de la copia con la posición abierta: aviso fuerte. Si NinjaTrader rechaza el stop de la copia: la cierra a mercado.
- **Modos (los del bot):** Observar (de fábrica: no envía nada, dice qué copiaría); OrdenesSoloSim (solo si la cuenta de ESA instancia es Sim101 o Playback101; la principal puede ser cualquiera porque solo se lee); OrdenesCuentaReal (solo con alias, autorización = últimos 4 caracteres de ESA cuenta y su límite de pérdida, que carga el usuario). Además, un copiador por cuenta. Antes de abrir pide la llave de la cuenta (`BotGate`): si el bot acaba de abrir ahí, no copia.
- **Órdenes no administradas:** sin salida automática al cierre de la sesión, porque el cierre lo decide la principal. Un rechazo no apaga la estrategia: lo maneja el copiador.
- **Registro:** `evidencia\copiador_<alias>_<instrumento>.csv`, una fila por aviso y por ejecución.

**Verificado (21/12):** `probar` TODO OK.
- `CopyCheck` 78 ok: tamaño, órdenes ajenas, controles de la cuenta, espera del stop y de la posición quieta, espejo, cierre espejo y sus esperas, operaciones que no se copian.
- 5 alteraciones del núcleo detectadas.
- Control estático [1d] con 11 controles negativos detectados.
- Precompilación con el Roslyn de NinjaTrader: 0 errores.

**NO verificado:** nada corrió todavía dentro de NinjaTrader. Faltan:
- Que NinjaTrader acepte el OCO y los cambios de stop y objetivo de órdenes no administradas en Tradovate.
- Que un stop agregado más tarde al mismo OCO funcione.
- La latencia real de la copia.
- Cómo llegan las ejecuciones en partes de la ATM.
- Los eventos de otra cuenta en vivo.

**Ensayo propuesto:** con NinjaTrader conectado y el mercado abierto, el copiador en modo OrdenesSoloSim con cuenta = **Sim101** y principal = la cuenta que se opera a mano. Esa cuenta solo se lee: cada operación manual real se copia en Sim101. Recién después, una cuenta de evaluación con OrdenesCuentaReal.

## Noche — `ON-v1`: ¿el precio rechaza el máximo y el mínimo de la noche? (ficha fijada el 03/12/2026 09:20 ART, antes de correrla)
Pedido del usuario (03/12): "estuve notando un montón el rechazo de los mín y máx del overnight; tendríamos que poder analizarlos a ver qué porcentaje tenemos". `tools\noche.py`, `mnq.ps1 noche`. Es un estudio de niveles como E2: no simula órdenes. Cambiar estas reglas después de ver el resultado es sobreajuste.

| Ítem | Regla |
|---|---|
| Noche | Operaciones de la fecha operativa antes de las 09:30 ET: desde las 18:00 ET del día anterior (domingo a las 18:00 para el lunes) hasta las 09:29. Mismo contrato. **Noche completa** = primera operación a las 18:05 o antes y última a las 09:25 o después (igual que CTX-v1). Sin noche completa, el día no se evalúa. |
| Niveles | Máximo y mínimo de la noche, con los minutos de la historia. |
| Evento (toque) | Por lado: el **primer** segundo RTH, antes de las 15:30 ET, que opera en el nivel o más allá (máximo del segundo ≥ máximo de la noche; mínimo ≤ mínimo de la noche). Uno por lado y por día. Si la RTH abre más allá del nivel, ese lado no cuenta. |
| Carrera | La misma de E2: desde el toque, 60 minutos (y hasta las 15:55 ET). **RECHAZA** si vuelve 2U hacia adentro antes de avanzar 2U más allá del nivel; **ROMPE** al revés; NINGUNO si no pasa ninguna. U = rango mediano de 1 minuto de la RTH de ayer (hace falta ayer COMPLETO y del mismo contrato). |
| Segundo del toque | Si en ese segundo llega a +2U, cuenta ROMPE (vino después del toque). Si toca −2U, solo o junto con +2U, es AMBIGUO. |
| Lectura | **% de rechazo = RECHAZA / (RECHAZA + ROMPE).** Las dos distancias son iguales, así que sin ventaja se espera ~50 %. |
| Validación | Como EST-v1: dos contratos, cada uno con 30 o más casos resueltos y el IC 95 % del mismo lado del 50 %. |
| Contextos (exploratorios) | Lado (máximo o mínimo); momento (durante el IB o después); apertura respecto del valor de ayer; si es el primer nivel de la noche que se toca ese día o el segundo. |

**Resultado (03/12/2026, `evidencia\noche_resultados.txt`).** 110 sesiones con segundos; 104 evaluadas (6 sin día anterior del mismo contrato); ninguna noche incompleta.
- **El nivel se toca casi todos los días:** el máximo de la noche en 47 días (45 %), el mínimo en 59 (57 %), los dos en 13 y ninguno en 11 (11 %). Son 106 toques; todos se resolvieron dentro de la hora.

| | Rechaza | Rompe | % de rechazo (IC 95 %) |
|---|---|---|---|
| Los dos contratos | 51 | 55 | **48 %** (39–58 %) |
| MNQ 12-26 | 26 | 30 | 46 % (34–59 %) |
| MNQ 09-26 | 25 | 25 | 50 % (37–63 %) |

- **Estado: NO VALIDADO, compatible con 50 %.** Con esta vara (2U para cada lado), el precio rechaza el nivel tantas veces como lo rompe. No hay ventaja para vender el máximo ni para comprar la ruptura.
- **Por contexto** (exploratorio) nada se aparta: máximo 51 %, mínimo 46 %; durante el IB 48 %, después 50 %. Lo único que apunta para un lado en los dos contratos es la apertura **dentro** del valor de ayer: rechaza solo el 36 % (10 de 28; 40 % y 31 %). Son pocos casos: es una idea para mirar, no una conclusión.
- **Descriptivo:** cuando rechaza, antes pasó del nivel una mediana de 0,79 U (máximo 1,98 U). Un rechazo "limpio" en el nivel no es lo habitual.
- **Control independiente:** el máximo y el mínimo de la noche del 24/11 y del 25/11, y el toque y la carrera del 24/11, recalculados desde los archivos crudos sin las funciones del estudio: coinciden.
- **Como operación** (vender el máximo o comprar el mínimo, `ONR-v1`): pierde. Ver *Candidatos*.

## Candidatos — `CAND-v1`: E2, E1-v2 y la noche como setups (ficha fijada el 03/12/2026 09:20 ART, antes de correrla)
Pedido del usuario (03/12): más oportunidades que H2 solo ("en 18 días hicimos solo 4 operativas"). `tools\candidatos.py`, `mnq.ps1 candidatos`. Los tres estudios de niveles se pasan a operaciones **con los niveles que ya tenían fijados, sin parámetros nuevos**, y se miden con las mismas reglas de BT-v1 y PASE-v1. La ficha se escribió antes de correr ON-v1 y antes de simular ninguna operación. Los resultados de E2 y E1-v2 como estudios ya se conocían: no es una prueba ciega.

| Setup | Evento (uno por día: el primero) | Entrada | Stop estructural | Objetivo propio | Tiempo propio |
|---|---|---|---|---|---|
| `E2S-v1` | E2 de EST-v1: ruptura por 1 tick del máximo o mínimo RTH de ayer, antes de las 15:30 | **A favor**: a mercado en el segundo de la ruptura, nivel ± 1 tick más 1 tick de deslizamiento | Nivel − 2U (hacia adentro) | Nivel + 2U | 60 minutos |
| `E1S-v1` | E1-v2: ruptura del IB por 1 tick, desde las 10:30 | **A favor**: borde roto ± 1 tick más 1 tick de deslizamiento | Stop A: borde roto − techo(0,6 × IB) | Borde roto + techo(0,5 × IB) | 15:55 ET |
| `ONR-v1` | ON-v1: toque del máximo o mínimo de la noche, antes de las 15:30 | **En contra**: a mercado en el segundo del toque, en el nivel con 1 tick de deslizamiento en contra | Nivel + 2U (más allá) | Nivel − 2U (hacia adentro) | 60 minutos |

- **2U en ticks:** piso(2U + 0,5), mínimo 1 (el redondeo de H1-v2).
- **Días:** los mismos días evaluables de BT-v1 (104), para poder sumarlos con H2 día por día. ONR además necesita la noche completa.
- **Datos:** barras de 1 segundo. En el segundo de la entrada solo se mira el stop; si ese segundo también toca el objetivo, queda ambiguo (la regla de las órdenes límite de BT-v1).
- **Costos:** 1 tick de deslizamiento en la entrada, en cada stop y en la salida por tiempo; comisión 1,00 por MNQ (supuesta).

**Tres lecturas, fijadas de antemano:**
1. **Setup, en R:** stop, objetivo y tiempo propios, sin plantilla. Media en R por contrato, con el espejo (dirección contraria, mismas distancias) como control.
2. **Plantillas:** la gestión de BT-v1 sin cambios. Plan 250/350 (`Only50K x2/x5/x10`) y 150/250 (x1/x2/x3/x6); la de más contratos cuyo stop cubre el stop estructural; stop y objetivo de la plantilla; stop móvil al 50 %; salida 15:55 ET. Cuenta 50K desde el primer día, por contrato, y control con dirección al azar.
3. **Juntos con H2:** H2 más cada candidato, y H2 más todos, en la 50K. El resultado del día es la suma; lo peor del día, la suma de lo peor de cada operación (conservador). Desde el primer día y con el Monte Carlo de PASE-v1 (misma semilla).

**Regla para sumar un candidato al bot (en modo Observar):** que con plantillas gane en **los dos contratos** y que la 50K con H2 + el candidato no se queme desde el primer día. Con menos de 30 operaciones por contrato sigue NO VALIDADO, como H2.

**Resultado (03/12/2026, `evidencia\candidatos_resultados.txt`; 104 días, 52 por contrato; comisión supuesta 1,00).**

| Setup | Señales | Setup en R (DEC / SEP) | Plantillas 250/350 (DEC / SEP) | 50K sola desde el día 1 | Regla |
|---|---|---|---|---|---|
| `E2S-v1` ruptura del máximo o mínimo de ayer, a favor | 43 | **+0,23 R**, ganan 27 (+0,08 / +0,37); espejo −0,23 R | 43 operaciones, ganan 30 (70 %), **+3.800** (+2.575 / +1.225); azar ≥ real 1 % | **PASA el día 70** | **CUMPLE** (NO VALIDADO: 20 y 23 operaciones) |
| `E1S-v1` ruptura del IB, a favor | 95 | +0,09 R (+0,14 / +0,03); espejo 0,00 R | **0 operaciones:** el stop A no entra en ninguna plantilla en las 95 | — | NO CUMPLE: no se puede operar con este riesgo |
| `ONR-v1` máximo o mínimo de la noche, en contra | 93 | −0,07 R (−0,07 / −0,06) | 88 operaciones, **−1.471** (−404 / −1.067) | **QUEMADA el día 26** | NO CUMPLE: pierde en los dos contratos |

Con el plan 150/250: E2S +2.461 (+1.393 / +1.068), sin terminar en 104 días (52.461); E1S, 2 operaciones de 95 (−140,50); ONR −2.153,50, quemada el día 32.

**Juntos con H2 en la 50K** (Monte Carlo de PASE-v1: 10.000 caminos, días sueltos, tal como se midió):

| Plan 250/350 | Operaciones | Total | Desde el día 1 | Pasa en 60 / 120 / 250 / 500 días | Quema en 500 días | Mediana hasta pasar |
|---|---|---|---|---|---|---|
| H2 solo (control: reproduce PASE-v1) | 33 | +920 | sin terminar | 1 % / 11 % / 43 % / 69 % | 27 % | 211 días |
| E2S solo | 43 | +3.800 | pasa el día 70 | 32 % / 83 % / 98 % / 98 % | 2 % | 75 días |
| **H2 + E2S** | 76 en 60 días | **+4.720** | **pasa el día 65** | **49 % / 89 % / 95 % / 95 %** | 5 % | **59 días** |
| H2 + ONR | 121 | −551 | quemada el día 15 | 8 % / 16 % / 18 % / 18 % | 82 % | — |
| H2 + los tres | 164 | +3.249 | quemada el día 35 | 39 % / 52 % / 53 % / 53 % | 47 % | — |

Plan 150/250: H2 + E2S +3.586, pasa el día 72; pasa en 60 / 120 / 250 / 500 días 24 % / 81 % / 99 % / >99 %; quema <1 %; mediana 83 días.

**Lectura.**
- **E2S es el único candidato que cumple la regla** y multiplica el resultado de H2: de 8,85 a 45 USD por día. Entra al bot en modo Observar.
- **No es una prueba ciega.** E2 se eligió como candidato porque su estudio ya daba 63 % en estos mismos 104 días; que gane acá era esperable. Las probabilidades del Monte Carlo suponen que la ventaja medida es real: con 43 operaciones no se puede afirmar. La prueba que decide es un contrato que nunca se miró (MNQ 06-26) o los días que vengan.
- **La gestión de la plantilla pesa mucho.** A nivel setup, DEC apenas gana (+0,08 R, 11 de 20) y con plantillas es el que más suma (+2.575, 11 objetivos completos). 30 de las 43 operaciones usan `Only50K x2` (stop de 62,5 puntos, objetivo de 87,5).
- **El mercado de esta historia es muy rápido.** Muchas operaciones se resuelven en segundos o pocos minutos, y 12 de las 43 entran en el primer minuto de la RTH. Esas 12 suman +503,50; las otras 31, +3.296,50: el resultado no depende de la apertura.
- **Deslizamiento** (prueba de costos, sin cambiar reglas; plan 250/350, DEC / SEP): 1 tick +3.800; 2 ticks +3.188; 4 ticks (1 punto) +3.100,50 (+2.348,50 / +752); 8 ticks (2 puntos) +2.697,50 (+2.095,50 / +602). Baja, y sigue ganando en los dos contratos.
- **Peor tramo de E2S:** caída de 958 USD entre operaciones, 3 pérdidas seguidas; agosto −237,50 (10 operaciones).
- **La noche, operada en contra, pierde** (igual que dijo el estudio: 48 % de rechazo). **E1-v2 no se puede operar** con 250 ni con 150 USD de riesgo: el IB es demasiado ancho.
- **Control independiente:** un programa aparte, que lee solo los segundos crudos y no usa ningún módulo del proyecto, recalculó E2S con plantillas 250/350: 43 de 43 operaciones iguales (lado, hora y precio de entrada, plantilla, salida, motivo y USD) y los 61 días sin señal.
- **Límite:** las posiciones simultáneas de H2 y E2S se cuentan por separado (16 días tienen las dos).

## Confirmación — `CONF-v1`: ¿el flujo del primer minuto en el VAH, VAL o POC de ayer dice si el precio va a rechazar? (ficha fijada el 03/12/2026 15:00 ART, antes de ver desenlaces)
Pregunta del usuario (03/12): "¿el perfil de volumen nos sirve para las entradas, nos da confirmación?". Lo medido hasta acá dice que el perfil sirve de mapa y no de gatillo (H1 casi sin señales, H2 no confirmada en el ciego, H3 descartada, VOL-v1 45 % contra 45 %, nodos sin alcanzar). Nunca se midió el **flujo de órdenes en el nivel**. `tools\confirmacion.py`. Es una medición de tasas: sin plantillas, dólares, cuentas ni simulación de entradas. Cambiar esta ficha después de ver desenlaces es sobreajuste; un resultado nulo es un resultado válido.

| Ítem | Regla |
|---|---|
| Días | Los evaluables de los otros estudios: RTH `COMPLETO` con segundos, día hábil anterior `COMPLETO` y del mismo contrato. MNQ 06-26, 09-26 y 12-26. |
| Niveles | VAH, VAL y POC de la RTH anterior (`historia_niveles.csv`). |
| Evento | Por nivel y día, el **primer** segundo RTH (09:30:00 a 15:29:59 ET) que opera en el nivel o más allá (convención de `noche.py`). **Lado de llegada** por el primer precio de la RTH: arriba del nivel = desde arriba (rechazo = hacia arriba); abajo = desde abajo (rechazo = hacia abajo). Si abre justo en el nivel, el toque es el primer segundo (como `noche.py`) y el lado sale del cierre del último minuto de la noche; si ese cierre también está en el nivel, el evento no se cuenta. |
| Ventana | 60 s desde el segundo del toque: [t0, t0 + 60 s). t1 = t0 + 60 s; p1 = último precio antes de t1. |
| Desenlace | **Desde t1 y desde p1**, barras de 1 segundo, 60 minutos (y hasta las 15:55 ET, como E2 y ON-v1). **RECHAZA** si primero llega a p1 + 2U en el sentido del rechazo; **ATRAVIESA** si primero llega a 2U en contra; los dos en el mismo segundo = AMBIGUO; ninguno = SIN_RESOLVER (los dos se excluyen y se cuentan). U = rango mediano de 1 minuto de la RTH anterior. |
| Flujo | Ticks del disco de NinjaTrader de la ventana, con la cotización asociada a cada uno: precio ≥ ask = compra; ≤ bid = venta; si no (dentro del spread, bid ≥ ask), sin lado. Es la regla de la huella y de Big Trades. |
| F1 orden grande | Órdenes agrupadas BIG-v0.2 (pausa 50 ms, ≥ 200 contratos) que **empiezan** en la ventana; se cuentan enteras aunque terminen después de t1. Neto = contratos al ask − al bid. **A_FAVOR** si el neto va en el sentido del rechazo, **EN_CONTRA** al revés, **SIN_ORDEN** si no hubo ninguna, **MIXTA** si hubo y el neto es 0. |
| F2 delta | r = (compras − ventas) en el sentido del rechazo / (compras + ventas), con todos los ticks de la ventana. **A_FAVOR** r ≥ +0,10; **EN_CONTRA** r ≤ −0,10; si no, **PAREJO**. |
| F3 absorción | F2 EN_CONTRA y p1 del lado de origen del nivel o en el nivel (la agresión empujó contra el nivel y el precio no lo pasó): **ABSORCIÓN** / **NO**. |
| Control P | Solo precio: **ORIGEN** = p1 del lado de origen o en el nivel; **OTRO_LADO** = p1 pasó el nivel. |
| Hipótesis (sentido fijado) | (a) con F1 A_FAVOR rechaza más que con SIN_ORDEN; (b) con F2 A_FAVOR más que con EN_CONTRA; (c) con ABSORCIÓN más que sin ella. |
| Lectura | % de rechazo = RECHAZA / (RECHAZA + ATRAVIESA), IC 95 % de Wilson, por grupo, por contrato y en conjunto. Diferencia entre los dos grupos de cada hipótesis: Fisher exacto bilateral. Además, las mismas comparaciones dentro de cada valor de P. |
| Veredicto | **CONFIRMA** solo si la diferencia va en el sentido fijado en los **tres** contratos, cada grupo tiene ≥ 30 resueltos en cada contrato y el p del conjunto (tabla sumada) es < 0,0167 (Bonferroni por tres hipótesis). Con menos de 30 en algún grupo de algún contrato: **MUESTRA INSUFICIENTE** (se informa igual, como descriptivo). En cualquier otro caso: **NO VALIDADO**. |
| Ticks | Un evento entra en las hipótesis solo si las barras de 1 segundo armadas con los ticks de su ventana son las del `_segundos.csv` (apertura, máximo, mínimo, cierre, volumen y operaciones de cada segundo). Los demás se cuentan aparte. |
| Secundario (solo descriptivo, no cambia el veredicto) | F1 con ≥ 100; ventanas de 30 y 120 s; VAH, VAL y POC por separado; la misma medición en niveles que **no** salen del perfil: máximo y mínimo de la RTH anterior y máximo y mínimo de la noche (ON-v1, noche completa). En cada hipótesis se muestran además las tasas de todas las clases (por ejemplo F1 EN_CONTRA y MIXTA, F2 PAREJO). |

**Adaptaciones del borrador** (decididas antes de ver desenlaces; ninguna mirando frecuencias):
- "Opera en el nivel" = la convención de `noche.py`: el segundo toca el nivel o lo pasa; un salto que cruza el nivel sin negociarlo también es toque.
- El borrador no definía el lado cuando la RTH abre justo en el nivel: se toma del cierre de la noche.
- La carrera también se corta a las 15:55 ET (como E2 y ON-v1).
- Lado de cada tick con su propia cotización asociada (`rafagas.tick_side`, la agrupación rápida que `rafagas.py` ya contrasta con su agrupador). No se aplica la marca de "cotización sintética" del indicador (98 % de 500 eventos seguidos con la firma de sustitución), que necesita los 500 eventos previos; en las cargas medidas nunca se activó (`marcas_bidask_sintetico=0`).
- P cuenta "en el nivel" como ORIGEN, igual que la condición de precio de F3: así F3 es exactamente "F2 EN_CONTRA dentro de P = ORIGEN".
- Una orden ≥ 200 sin lado cuenta como orden (no es SIN_ORDEN) y suma 0 al neto.
- El borde de 0,10 se compara con enteros (10 × neto ≥ total), sin redondeo.
- Se leen 60 s de ticks antes y después de la ventana para armar las órdenes; si una orden que empezó en la ventana sigue hasta el último tick leído, se lee más.
- El requisito de ticks verificados (renglón *Ticks*) no estaba en el borrador.

**Advertencias de antemano.**
- **El delta histórico figura NO VALIDADO** en *Reglas* (Tick Replay contra vivo: 98,3 % de acuerdo por operación y ~20 % de error en el total, con la clasificación del delta estricto). Acá el lado sale de la cotización asociada guardada en el disco, la de la huella y Big Trades: fue igual a la que NinjaTrader adjuntó en vivo (40.550 de 40.550) y, en vivo, dio el mismo lado que el flujo de nivel 1 (230.144 de 230.144 en la RTH). Si esa cotización tuviera un error sistemático en la RTH histórica, F2 y F3 lo heredan. Se informa; no se corrige.
- Los eventos de un mismo día no son independientes (hasta 3 por día; VAH y POC pueden tocarse casi juntos). Fisher supone independencia: el p es optimista.

**Lo que se miró antes de fijar** (solo cobertura y frecuencias, `confirmacion.py --frecuencias` → `evidencia\confirmacion_frecuencias.txt`, 14:57 ART; no se calculó ningún desenlace):
- 171 sesiones `COMPLETO` con segundos, **162 evaluables** (JUN 58, SEP 52, DEC 52); las 162 con noche completa.
- Primeros toques: VAH 73 (26 / 26 / 21), VAL 59 (21 / 20 / 18), POC 70 (27 / 23 / 20): **202 eventos principales**. Ninguno abrió justo en el nivel. No perfil: máximo de ayer 70, mínimo de ayer 52, máximo de la noche 82 (1 sin lado: abrió en el nivel y la noche cerró en el nivel), mínimo de la noche 87.
- Ticks (ventana de 60 s): 493 de 493 eventos con ticks y con los segundos iguales al `_segundos.csv`; 288 archivos por hora leídos.
- Clases en los 202 principales (JUN / SEP / DEC): F1 A_FAVOR 8 / 10 / 6, EN_CONTRA 32 / 18 / 12, SIN_ORDEN 34 / 41 / 41; F2 A_FAVOR 5 / 3 / 4, EN_CONTRA 11 / 15 / 7, PAREJO 58 / 51 / 48; ABSORCIÓN 3 / 0 / 0; P ORIGEN 40 / 31 / 26. Órdenes ≥ 200 por ventana (0 / 1 / 2 / 3+): 116 / 50 / 23 / 13.
- **Consecuencia, anotada antes de ver desenlaces:** con esos grupos ninguna hipótesis puede llegar a 30 resueltos por grupo y contrato, así que por la letra de la ficha las tres quedan **MUESTRA INSUFICIENTE**. No se cambió ningún umbral (200, 0,10, 60 s) para llegar a 30: se informan como descriptivo, con el p del conjunto y el sentido en cada contrato.

**RESULTADO (03/12/2026, corrida de las 15:00 ART; `evidencia\confirmacion_resultados.txt`, `confirmacion_eventos.csv`, `confirmacion_resumen.csv`).** 162 días; 202 eventos principales (JUN 74, SEP 69, DEC 59), los 202 con ticks verificados. **Ninguno AMBIGUO ni SIN_RESOLVER**: los 202 se resolvieron dentro de la hora.
- **Referencia:** rechaza 106 de 202 = **52 %** (46–59 %): JUN 61 %, SEP 57 %, DEC 37 %. Sin mirar el flujo, el primer toque del VAH, VAL o POC rechaza tantas veces como atraviesa.

| Hipótesis | Grupo a favor: rechaza / resueltos (JUN · SEP · DEC) | Grupo de comparación (JUN · SEP · DEC) | Fisher p (conjunto) | Sentido fijado en los 3 | Veredicto |
|---|---|---|---|---|---|
| (a) F1 A_FAVOR vs SIN_ORDEN | 10/24 = **42 %** (24–61 %) · 1/8 · 8/10 · 1/6 | 63/116 = **54 %** (45–63 %) · 23/34 · 22/41 · 18/41 | 0,27 | no (al revés en JUN y DEC) | **MUESTRA INSUFICIENTE** |
| (b) F2 A_FAVOR vs EN_CONTRA | 7/12 = **58 %** (32–81 %) · 3/5 · 2/3 · 2/4 | 22/33 = **67 %** (50–80 %) · 10/11 · 11/15 · 1/7 | 0,73 | no (al revés en JUN y SEP) | **MUESTRA INSUFICIENTE** |
| (c) ABSORCIÓN vs NO | 3/3 (los 3 de JUN) | 103/199 = **52 %** (45–59 %) | 0,25 | no (SEP y DEC sin casos) | **MUESTRA INSUFICIENTE** |

- **Lectura:** el flujo del primer minuto en el nivel **no mostró confirmación**. En el conjunto, (a) y (b) van incluso al revés de lo esperado, y nada se distingue del azar. El veredicto formal es MUESTRA INSUFICIENTE en las tres, como se sabía antes de ver desenlaces: en ningún contrato un grupo "a favor" llega a 30.
- **Las demás clases:** F1 EN_CONTRA 33/62 = 53 %; F2 PAREJO 77/157 = 49 %. El flujo de ese minuto va casi siempre con la llegada (F1 EN_CONTRA 62 contra A_FAVOR 24): lo que se ve en el nivel es sobre todo el empuje que trajo el precio, y no dice cómo sigue.
- **Control P (solo precio):** ORIGEN 50/97 = 52 % contra OTRO_LADO 56/105 = 53 % (p 0,89). Dónde quedó el precio al cabo del minuto tampoco dice nada, y dentro de cada estrato el flujo sigue sin separar (ningún p del conjunto < 0,05).
- **Secundario (solo descriptivo; 33 comparaciones del conjunto con p).** F1 ≥ 100: 52 % contra 56 %. Ventana de 30 s: (a) 50 % contra 53 %; (b) 64 % contra 53 % (mismo sentido en los 3 contratos, p 0,56; A_FAVOR 6, 3 y 5 casos); (c) 64 % contra 52 % (p 0,55). Ventana de 120 s: nada (F2 A_FAVOR 1 de 6). VAH, VAL y POC por separado: rechazan 52 %, 53 % y 53 %, y ningún p del conjunto < 0,05.
- **Niveles que no salen del perfil** (máximo y mínimo de ayer y de la noche, 291 eventos): rechazan el 47 % (137/291). La única comparación secundaria con p < 0,05 es de acá: delta A_FAVOR 9/12 = 75 % contra EN_CONTRA 28/79 = 35 % (p 0,013; mismo sentido en los 3 contratos con 8, 1 y 3 casos A_FAVOR). Es 1 de 33 comparaciones secundarias y en el perfil la misma comparación dio al revés (58 % contra 67 %): **es una idea para una ficha nueva, no un hallazgo**.
- **Respuesta a la pregunta:** con lo medido, el perfil sigue siendo mapa y no gatillo; el flujo del primer minuto en el VAH, VAL o POC de ayer **no** dijo si el precio iba a rechazar.

**Comprobaciones** (`evidencia\confirmacion_verificacion.txt`, `confirmacion_recalculo.txt`, `confirmacion_recalculo_todos.txt`).
- **Autoprueba** (`confirmacion.py --self-test`): 43 comprobaciones sintéticas (toque y lado, apertura en el nivel, 15:30, ventana [t0, t1), p1, carrera desde p1 con AMBIGUO, SIN_RESOLVER, 60 minutos y 15:55, F1/F2/F3/P, bordes de 0,10, umbral y pausa, Wilson, Fisher, veredicto) y 5 controles negativos (carrera desde el nivel, ventana cerrada en t1, > en lugar de ≥, órdenes que solo se superponen con la ventana, pausa de 51 ms): todos cambian la salida. Fisher también contra `scipy` en 3.000 tablas al azar: 0 diferencias.
- **Ticks contra segundos:** en las ventanas de 30, 60 y 120 s de los 493 eventos, los segundos armados con los ticks del disco son los del `_segundos.csv` en todos (14.764, 29.554 y 59.130 segundos; 0 distintos) y p1 desde los ticks = p1 desde los segundos en 493 de 493. **Eventos sin ticks: 0.**
- **Órdenes agrupadas:** ruta del estudio contra `rafagas.py` (agrupador de capturas) en la RTH de 4 fechas: 37 = 37 (02/12, además igual al registro de la gráfica de NinjaTrader `bigtrades_grafica_MNQ_DEC26_g200_p50.csv`, C#), 61 = 61 (30/04), 94 = 94 (04/08) y 69 = 69 (21/10), con hora, lado, contratos y ejecuciones iguales. Las órdenes de cada ventana leídas con margen = las de la RTH entera: 27 de 27 ventanas.
- **Recálculo independiente** (`tools\confirmacion_recalculo.py`: no importa `confirmacion.py` ni ningún módulo del proyecto; decodificador de ticks, horario de verano y agrupación propios): con semilla 20261203, 32 eventos (8 por contrato + 8 secundarios): 32 de 32 iguales en 21 campos. Con `--todos`, los 202 principales: **202 de 202 iguales** (4.242 campos). Control negativo (la ventana también toma el segundo t1): cambia el flujo en 202 de 202. Otro control aparte (en la carpeta temporal) rehízo el primer toque de VAH/VAL/POC en los 162 días: 202 = 202 con la misma hora, y ningún día de más ni de menos.
- **No verificado:** que la cotización asociada del histórico dé el lado correcto en la RTH de estas fechas (ver *Advertencias*); que el resultado valga fuera de estos 162 días.
- **Después de ver desenlaces no se cambió nada del estudio** (`confirmacion.py` es el mismo de la hora de la ficha). Solo se agregó `--todos` al recálculo independiente, para cubrir también los eventos ABSORCIÓN y F2 A_FAVOR que el sorteo no tocó.
- **Comando (agregado el 03/12, 15:17 ART, después del resultado):** `mnq.ps1 confirmacion` corre el estudio y el recálculo de los 202 eventos (unos 5 minutos); `probar` corre la autoprueba en el paso [3x]. La primera corrida por el comando dejó `confirmacion_eventos.csv` y `confirmacion_resumen.csv` idénticos a los de las 15:00.

## Barrido — `BARR-v1`: cuando el precio perfora un máximo o mínimo obvio y vuelve, ¿sigue volviendo? ¿Y la orden grande lo confirma? (ficha fijada el 05/12/2026 entre las 15:36 y las 15:42 ART, antes de calcular frecuencias y desenlaces)
Pedido del usuario (05/12): "si big trader nos ayuda a tener entradas en zonas obvias del mercado" y, al aprobar el estudio, "no se trata de hacer cada vez mejor trading sino de mejorar la probabilidad de win". CONF-v1 midió el **primer toque** de cada nivel; nunca se midió el **barrido** (perfora y vuelve), que es donde la teoría pone la entrada. `tools\barrido.py`. Es una medición de tasas: sin plantillas, dólares, cuentas ni simulación de entradas; **no toca el bot**. Cambiar esta ficha después de ver desenlaces es sobreajuste; un resultado nulo es un resultado válido.

| Ítem | Regla |
|---|---|
| Días | Los evaluables de los otros estudios: RTH `COMPLETO` con segundos, día hábil anterior `COMPLETO` y del mismo contrato. MNQ 03-26, 06-26, 09-26 y 12-26. **MNQ 03-26 es el contrato ciego:** CONF-v1 no lo vio y nadie miró su flujo. |
| Niveles (las zonas obvias) | Máximo y mínimo de la RTH anterior (`historia_niveles.csv`) y máximo y mínimo de la noche (regla de ON-v1, noche completa). |
| Lado | Un máximo se barre desde abajo y un mínimo desde arriba: la RTH tiene que abrir **adentro** (estrictamente abajo del máximo o arriba del mínimo). Si abre en el nivel o ya del otro lado, ese nivel no da evento ese día. |
| Perforación (t0) | El **primer** segundo RTH (09:30:00 a 15:29:59 ET) que opera al menos 1 tick más allá del nivel. Es la ruptura de E2 / E2S. Una sola por nivel y día. |
| Qué pasa después | Desde t0 y durante 300 s, [t0, t0 + 300 s), lo primero que ocurra: **VUELTA** = el precio vuelve adentro del nivel al menos R = 0,25 U (redondeo de siempre: piso(x + 0,5), mínimo 1 tick); **TOPE** = llega a 2U más allá del nivel (el objetivo de la carrera de E2). En el segundo de la perforación la vuelta se mira solo con el **cierre** de ese segundo (dentro de un segundo no se conoce el orden); en los segundos siguientes, con cualquier precio negociado. Si el segundo de la perforación llegó al tope, es TOPE (el tope está más allá del nivel: ocurrió antes del cierre). Vuelta y tope en un mismo segundo posterior = AMBIGUO (se cuenta aparte). |
| Clases de la perforación | **BARRIDO** (vuelta primero) · **RUPTURA** (tope primero) · **SIN_VUELTA** (ninguno en 300 s) · AMBIGUO. Solo BARRIDO da evento. |
| t1 y p1 | t1 = segundo de la vuelta + 1 s; p1 = cierre del segundo de la vuelta (el último precio antes de t1). |
| Desenlace | El de CONF-v1: **desde t1 y desde p1**, barras de 1 segundo, 60 minutos y hasta las 15:55 ET. **GANA** si primero llega a p1 + 2U en el sentido de la vuelta (contra la perforación); **PIERDE** si primero llega a 2U en el sentido de la perforación; los dos en el mismo segundo = AMBIGUO; ninguno = SIN_RESOLVER (los dos se excluyen y se cuentan). Las dos distancias son iguales: sin ventaja, la tasa esperada es 50 %. U = rango mediano de 1 minuto de la RTH anterior. |
| Flujo | Ticks del disco de NinjaTrader de la ventana **[t0, t1)** (de la perforación a la vuelta), con la cotización asociada a cada uno: precio ≥ ask = compra; ≤ bid = venta; si no, sin lado. Las mismas rutas y reglas de CONF-v1. |
| F1 orden grande | Órdenes agrupadas BIG-v0.2 (pausa 50 ms, ≥ 200 contratos) que **empiezan** en la ventana. Neto = contratos al ask − al bid. **A_FAVOR** si el neto va en el sentido de la vuelta (en el barrido de un máximo, venta neta), **EN_CONTRA** al revés, **SIN_ORDEN** si no hubo ninguna, **MIXTA** si hubo y el neto es 0. |
| F2 delta | r = (compras − ventas) en el sentido de la vuelta / (compras + ventas), con todos los ticks de la ventana. **A_FAVOR** r ≥ +0,10; **EN_CONTRA** r ≤ −0,10; si no, **PAREJO**. |
| Hipótesis (sentido fijado) | **(0) base:** el barrido gana más del 50 %. **(a)** con F1 A_FAVOR gana más que con SIN_ORDEN. **(b)** con F2 A_FAVOR gana más que con EN_CONTRA. El sentido de (a) y (b) sale de la pista de CONF-v1 (flujo contra la llegada → rechaza más). La lectura de libro de la absorción predice lo contrario en (b) (compra agresiva arriba del máximo que no logra seguir): se muestran todas las clases y el p es bilateral. |
| Lectura | % = GANA / (GANA + PIERDE), IC 95 % de Wilson, por contrato y en conjunto. (0): binomial exacto bilateral contra 50 %. (a) y (b): Fisher exacto bilateral. |
| Veredicto estricto | **CONFIRMA** solo si va en el sentido fijado en los **cuatro** contratos, con ≥ 30 resueltos por contrato (en (a) y (b): por grupo y contrato) y el p del conjunto < 0,0167 (Bonferroni por tres hipótesis). Con menos de 30 en algún contrato o grupo: **MUESTRA INSUFICIENTE**. En cualquier otro caso: **NO VALIDADO**. |
| Lectura ciega (la que decide si la idea sigue) | **SIGUE** si se cumplen las dos: en **MNQ 03-26 solo** va en el sentido fijado (en (0): tasa > 50 % con ≥ 30 resueltos; en (a) y (b): tasa del grupo a favor mayor, con ≥ 10 resueltos en cada grupo) **y** el conjunto de los cuatro contratos da p < 0,05 en ese mismo sentido. Si MNQ 03-26 no llega a esos mínimos: **MUESTRA INSUFICIENTE**. Si no: **NO SIGUE**. "Sigue" quiere decir que merece una ficha de setup con plantillas y observación en el bot; no es una ventaja demostrada. |
| Sin repetidos | El máximo de ayer y el de la noche pueden estar pegados y barrerse juntos. Control fijado: la base (0) también con **un barrido por día y por lado** (el de t0 más temprano; con el mismo t0, el de ayer). Si las dos lecturas no coinciden en el lado del 50 %, la base no puede dar SIGUE. |
| Ticks | Un evento entra en (a) y (b) solo si las barras de 1 segundo armadas con los ticks de su ventana son las del `_segundos.csv`. La base (0) usa solo segundos y los cuenta todos. |
| Secundario (solo descriptivo, no cambia ningún veredicto) | Plazo de la vuelta de 120 y de 600 s; cada nivel por separado; niveles de ayer contra niveles de la noche; F1 con ≥ 100; perforación en la primera hora (antes de las 10:30 ET) contra el resto; mecha corta (lo más lejos que llegó ≤ 0,5 U) contra larga. En cada hipótesis, las tasas de todas las clases. |

**Decidido antes de calcular nada** (ni frecuencias): los cuatro niveles; 1 tick para perforar; 300 s; R = 0,25 U; tope 2U; carrera ± 2U desde p1; umbrales de flujo de CONF-v1 (200, 50 ms, 0,10); los mínimos de 30 y 10.

**Advertencias de antemano.**
- MNQ 06-26, 09-26 y 12-26 **no son ciegos** para (a) y (b): CONF-v1 ya mostró cómo terminaron los primeros toques de estos mismos niveles en esos días. Por eso la lectura que decide exige MNQ 03-26.
- Hasta 4 eventos por día, y no son independientes (ver *Sin repetidos*). Fisher y el binomial suponen independencia: el p es optimista.
- El lado de cada tick sale de la cotización asociada del disco (ver la advertencia de CONF-v1 sobre el delta histórico).
- Ganar una carrera pareja de ± 2U no es ganar una operación: la plantilla, la comisión y el deslizamiento no están. Eso lo mediría una ficha de setup, si la idea sigue.

**Lo que se miró antes de ver desenlaces** (solo cobertura y frecuencias, `barrido.py --frecuencias` → `evidencia\barrido_frecuencias.txt`, 05/12 15:42 ART; no se calculó ningún desenlace):
- 231 sesiones `COMPLETO` con segundos, **217 evaluables** (MAR 55, JUN 58, SEP 52, DEC 52), las 217 con noche completa.
- **350 primeras perforaciones** (máximo de ayer 65, mínimo de ayer 50, máximo de la noche 115, mínimo de la noche 120). Ayer: 51 y 49 días abren ya del otro lado del nivel y no dan evento.
- Con el plazo de 300 s: **BARRIDO 298** (MAR 87, JUN 80, SEP 64, DEC 67), RUPTURA 46, SIN_VUELTA 5, AMBIGUO 1. Con 120 s: 289; con 600 s: 300. Un barrido por día y lado: 224.
- **La vuelta de 0,25 U llega enseguida:** de la perforación a la vuelta pasan 3 s de mediana (p25 1 s, p75 14 s, máximo 228 s) y lo más lejos que llega el precio es 0,34 U de mediana. Con esta definición el 85 % de las perforaciones es "barrido": la base (0) mide, en la práctica, "operar en contra de la primera perforación apenas retrocede un cuarto de U".
- Ticks: 300 de 300 ventanas con los segundos iguales al `_segundos.csv`.
- **Flujo de la ventana [t0, t1) en los 298:** F1 A_FAVOR **9** (MAR 4, JUN 4, SEP 1, DEC 0), EN_CONTRA 143 (40 / 46 / 29 / 28), SIN_ORDEN 146 (43 / 30 / 34 / 39). F2 A_FAVOR **2**, EN_CONTRA 225, PAREJO 71. En esos pocos segundos el flujo es casi siempre el empuje que perfora.
- **Consecuencia, anotada antes de ver desenlaces:** (a) y (b) no pueden llegar a los mínimos (ni a 30 por grupo y contrato ni a 10 en MNQ 03-26): por la letra de la ficha quedan **MUESTRA INSUFICIENTE**. No se cambió ningún umbral para llenarlas.

**Enmiendas del 05/12/2026, entre las 15:43 y las 15:47 ART** (después de la corrida de frecuencias de las 15:42 y **antes de calcular ningún desenlace**: la primera corrida con desenlaces es la de las 15:50:19; lo de arriba no se tocó). Las horas de la ficha y de la enmienda salen del orden de las corridas registradas, no de un reloj propio:
- **Hipótesis (c), agregada:** con F1 **EN_CONTRA** (hubo orden grande ≥ 200 **empujando la perforación** y el precio volvió igual) el barrido gana más que con **SIN_ORDEN**. Es la pregunta del usuario en la forma que los datos permiten medir (143 contra 146), y el sentido sale de la teoría que se le explicó ese mismo día (el empuje grande que falla queda atrapado), no de un resultado: en CONF-v1 esas dos clases rechazaban igual en el primer toque (46 % y 46 %). Mismas reglas de veredicto; como pasa a haber cuatro hipótesis, el estricto de (c) exige p < 0,0125. La lectura ciega de (c) además se mira **sin repetidos** (un barrido por día y lado): si ahí el sentido no se mantiene, no puede dar SIGUE.
- **Secundario agregado — vuelta firme:** la misma medición exigiendo que el precio vuelva **1 U** adentro del nivel (en vez de 0,25 U) dentro de los 300 s, con su propia ventana [t0, t1), su p1 y su carrera. Solo descriptivo: sirve para ver si un regreso de verdad cambia la tasa.
- Por la letra, el estricto de (c) también puede quedar en MUESTRA INSUFICIENTE: SEP tiene 29 y DEC 28 barridos EN_CONTRA, antes de descontar los que no se resuelvan.
- Frecuencias de la vuelta firme (segunda corrida de `--frecuencias`, 15:47 ART, también sin desenlaces): 203 barridos (MAR 66, JUN 45, SEP 45, DEC 47); de la perforación a la vuelta, 22 s de mediana (p25 8, p75 68).

**RESULTADO (05/12/2026, corrida de las 15:50 ART; `evidencia\barrido_resultados.txt`, `barrido_eventos.csv`, `barrido_resumen.csv`).** 217 días, 350 primeras perforaciones, **298 barridos**: 297 resueltos dentro de la hora, 1 sin resolver, ninguno ambiguo.

| Hipótesis | MAR (ciego) · JUN · SEP · DEC | Conjunto | p | Estricto | Lectura ciega |
|---|---|---|---|---|---|
| (0) el barrido gana más del 50 % | 52/86 = **60 %** · 36/80 = 45 % · 28/64 = 44 % · 28/67 = 42 % | 144/297 = **48 %** (43–54 %) | 0,64 | **NO VALIDADO** | **NO SIGUE** |
| (a) orden grande a favor de la vuelta vs sin orden | 4/4 vs 25/42 · 3/4 vs 10/30 · 0/1 vs 14/34 · sin casos vs 17/39 | 7/9 vs 66/145 = 46 % | 0,086 | MUESTRA INSUFICIENTE | MUESTRA INSUFICIENTE |
| (b) delta a favor vs en contra | 1/1 vs 40/67 · (1 caso en JUN) | 1/2 vs 110/224 = 49 % | 1,00 | MUESTRA INSUFICIENTE | MUESTRA INSUFICIENTE |
| (c) orden grande empujando vs sin orden | 23/40 = 57 % vs 25/42 = 60 % · 23/46 vs 10/30 · 14/29 vs 14/34 · 11/28 vs 17/39 | 71/143 = **50 %** vs 66/145 = **46 %** | 0,56 | MUESTRA INSUFICIENTE | **NO SIGUE** |

- **Lectura:** operar en contra de la primera perforación del máximo o mínimo de ayer o de la noche, apenas el precio vuelve un cuarto de U, **es una moneda: 48 %**. Solo MNQ 03-26 queda arriba (60 %); los otros tres, entre 42 y 45 %. Sin repetidos (224 eventos): 118/224 = 53 % (MAR 61 %, JUN 50 %, SEP 50 %, DEC 48 %).
- **La orden grande no lo confirma.** Con orden ≥ 200 empujando la perforación el barrido gana 50 %; sin ninguna, 46 % (p 0,56), y en el contrato ciego va al revés (57 % contra 60 %). La orden grande **a favor** de la vuelta casi no aparece en esos segundos (9 de 298): ganaron 7 de 9, y con 9 casos no se puede leer.
- **Secundario (solo descriptivo; 31 comparaciones del conjunto con p, se esperan 1,6 con p < 0,05 por azar).** La única con p < 0,05: **mecha larga** (el precio llegó a más de 0,5 U más allá del nivel antes de volver) 61/105 = **58 %** (49–67 %) contra **mecha corta** 83/192 = **43 %** (36–50 %), p 0,016, y va en el mismo sentido en los cuatro contratos (MAR 67 contra 57; JUN 54 contra 41; SEP 52 contra 40; DEC 57 contra 31). Leída al revés: tras una mecha corta el precio **siguió en el sentido de la perforación** 109 de 192 veces (57 %). **Es una idea para una ficha nueva, no un hallazgo.**
- **Vuelta firme (1 U):** 109/202 = 54 % (47–61 %), p 0,29; sin repetidos 95/174 = 55 %. Con orden grande empujando, 58/100 = 58 % contra 42/82 = 51 % sin orden (p 0,37). No se distingue del azar.
- **Los demás cortes:** niveles de la noche 99/195 = 51 % contra niveles de ayer 45/102 = 44 % (p 0,33); primera hora 48 % contra 49 % el resto; plazo de 120 s 49 % y de 600 s 48 %; F1 ≥ 100 a favor 8/12 contra 21/48 sin orden (p 0,20).
- **Respuesta a la pregunta:** con lo medido, ni el barrido de estas zonas ni la orden grande en el barrido mejoran la probabilidad de ganar. **No hay nada de este estudio para agregar al bot.**

**Comprobaciones** (`evidencia\barrido_verificacion.txt`, `barrido_recalculo.txt`).
- **Autoprueba** (`barrido.py --autoprueba`): 59 comprobaciones sintéticas (perforación y apertura adentro, 15:30, vuelta por cierre en el segundo de la perforación, tope, ambiguo, plazos de 120 / 300 / 600 s, espejo en mínimos, t1 y p1, carrera desde p1, flujo en el sentido de la vuelta, vuelta firme, sin repetidos, binomial, veredictos y lectura ciega) con controles negativos (3 ticks para perforar, el mínimo del segundo de la perforación, medir desde el nivel en vez de p1).
- **Ticks contra segundos:** las 503 ventanas [t0, t1) (300 de la variante principal con vuelta dentro de 600 s y 203 de vuelta firme) dan los segundos del `_segundos.csv`: 16.633 segundos, 0 distintos; p1 desde los ticks = p1 desde los segundos en 503 de 503.
- **Órdenes agrupadas:** ruta del estudio contra `rafagas.py` en la RTH de una fecha por contrato: 35 = 35 (04/02), 82 = 82 (01/05), 66 = 66 (03/08) y 86 = 86 (22/10); las órdenes de cada ventana contra las de la RTH entera: 7 de 7.
- **Recálculo independiente** (`tools\barrido_recalculo.py`: no importa `barrido.py` ni `confirmacion.py`; decodificador de ticks, horario de verano y agrupación de `confirmacion_recalculo.py`, y niveles, U, perforación, vuelta, clases, carrera y flujo rehechos desde cero en los 217 días): **553 de 553 filas iguales** (14.684 campos), las tablas de la base, de la vuelta firme y de (c) iguales a `barrido_resumen.csv`. Control negativo (mirar la vuelta con cualquier precio en el segundo de la perforación): cambia 203 casos.
- `mnq.ps1 barrido` (comando nuevo) corre el estudio y el recálculo; `probar` corre la autoprueba en el paso [3z] y da TODO OK.
- **No verificado:** que la cotización asociada del histórico dé el lado correcto en la RTH de estas fechas (advertencia de CONF-v1); que el resultado valga fuera de estos 217 días.
- **Después de ver desenlaces no se cambió nada** del estudio. Los cuatro contratos ya quedaron vistos para esta pregunta: la idea de la mecha larga solo se puede juzgar con días nuevos o con un contrato que no se haya cargado.

## Mecha — `MECHA-v1`: ¿el largo de la mecha del barrido dice para qué lado sigue el precio? Seguimiento con días nuevos (ficha fijada el 05/12/2026 16:45 ART, antes de que exista ningún día nuevo)
El usuario aprobó (05/12): fijar una ficha para la única pista de BARR-v1 y "dejar que se junte con los días que vienen, sin operar nada". En BARR-v1 fue 1 de 31 comparaciones secundarias: sola no vale nada. Los cuatro contratos ya se vieron, así que esta ficha **solo cuenta días que BARR-v1 no usó**. `tools\mecha.py`. No simula entradas con plantillas, no envía órdenes y **no toca el bot**.

| Ítem | Regla |
|---|---|
| Evento | El barrido de BARR-v1, sin cambiar nada: máximo y mínimo de la RTH anterior y de la noche; primera perforación por 1 tick antes de las 15:30 ET; vuelta de 0,25 U adentro dentro de 300 s sin haber llegado a 2U más allá; t1 y p1 como allá. Con las mismas funciones de `barrido.py`. |
| Un evento por día y lado | El de t0 más temprano; con el mismo t0, el del nivel de ayer (el control «sin repetidos» de BARR-v1). Así dos niveles pegados no cuentan dos veces. |
| Mecha | **LARGA** si lo más lejos que llegó el precio más allá del nivel, hasta la vuelta, es mayor que 0,5 U; si no, **CORTA**. Se conoce en el momento de la vuelta. |
| Apuesta | Mecha LARGA → **en contra** de la perforación. Mecha CORTA → **a favor** de la perforación. Las dos mitades salen de la misma comparación de BARR-v1 (larga 58 % en contra; corta 57 % a favor). |
| Acierto | La carrera de BARR-v1: ± 2U desde p1, a partir de t1, 60 minutos y hasta las 15:55 ET. Acierto si primero llega a 2U en el sentido de la apuesta; fallo si primero llega a 2U en contra. AMBIGUO y SIN_RESOLVER no cuentan (se informan). |
| Días que cuentan | Evaluables con la regla de siempre (RTH `COMPLETO` con segundos, día hábil anterior `COMPLETO` y del mismo contrato) **y nuevos**: fecha operativa desde el **07/12/2026**, o cualquier día de un contrato que no sea MNQ 03-26, 06-26, 09-26 ni 12-26 (por ejemplo MNQ 12-25, si se puede descargar: nunca se cargó). Los días de MNQ 12-26 del 26/11 al 04/12 **no cuentan**: no entraron en BARR-v1, pero se miraron de otra forma (órdenes grandes del 30/11 al 04/12 y dos operaciones de E2S). |
| Orden | Los eventos se ordenan por fecha y hora de la perforación (misma hora: primero el del máximo). |
| Decisión | Prueba secuencial de Wald (SPRT) entre «acierta 50 %» y «acierta 57 %» (lo que dio la muestra), con 5 % de riesgo de sostener algo que no existe y 20 % de descartar algo que sí. Cada acierto suma ln(0,57 / 0,50) = **+0,1310** puntos; cada fallo suma ln(0,43 / 0,50) = **−0,1508**. **SE SOSTIENE** la primera vez que el total llega a ln(16) = **+2,7726**; **SE DESCARTA** la primera vez que baja a ln(0,2 / 0,95) = **−1,5581**. Si con **300** eventos resueltos no cruzó ninguno de los dos: **NO CONCLUYE** y se descarta para el bot. La prueba termina en el primer cruce: lo que venga después no cuenta. |
| Mirar mientras tanto | El total de puntos se puede mirar todas las veces que se quiera: esta prueba está hecha para eso y mirar no la invalida. Hasta que termine se informa solo el total de las dos mitades juntas; el detalle por mitad (larga y corta) y por contrato se muestra al final, como descriptivo. |
| Si se sostiene | Merece una ficha de setup con plantillas, costos y cuenta (como CAND-v1) y, si esa cumple, observación en el bot. No es permiso para operar. |

**Decidido de antemano y por qué.**
- **Las dos mitades juntas.** La mecha larga sola da menos de un evento cada dos días: la prueba tardaría más de un año. Juntas son alrededor de un evento por día. El costo: si solo una mitad fuera real, la prueba puede no verla.
- **Cuánto puede tardar** (cuentas hechas antes de tener datos): si la ventaja de 57 % es real, hacen falta unos 195 eventos en promedio; si no hay nada, unos 135. A un evento por día son entre 6 y 9 meses de sesiones. Un contrato viejo que nunca se cargó acorta la espera de golpe (unos 60 días).
- **22 aciertos seguidos** desde cero sostienen; **11 fallos seguidos** descartan. Con el total quieto, la tasa que ni suma ni resta es 53,5 %.
- **Si se carga un contrato viejo**, entra en el orden por su fecha y el recorrido se recalcula entero. Una vez informado un cruce, la prueba terminó y no se agregan datos.
- **Los eventos de un mismo día no son del todo independientes** (un máximo y un mínimo barridos el mismo día cuentan los dos). La prueba supone independencia: se informa, no se corrige.
- **BARR-v1 queda congelado** en los 217 días hasta el 25/11/2026 (`barrido.py` y su recálculo dejan de tomar días posteriores o de otros contratos), para que correrlo de nuevo no muestre desenlaces de días nuevos por otra puerta.

**Cómo se junta** (nada es automático): cada tanto, con NinjaTrader abierto, poner `MNQHistoria` en la gráfica del contrato vigente y cargar («Iniciar la carga» = sí; si falta algún día, primero Herramientas → Datos históricos → Descargar); después `mnq.ps1 historia` y `mnq.ps1 mecha`. El informe queda en `evidencia\mecha_seguimiento.txt`. El contrato principal pasa a ser MNQ 03-27 a mediados de diciembre: desde ese día `MNQHistoria` va en la gráfica de MNQ 03-27 (el primer día de un contrato nuevo no tiene referencia y no cuenta).

**Estado al 05/12/2026 16:46 ART** (`evidencia\mecha_seguimiento.txt`, `mecha_eventos.csv`): **0 días nuevos, 0 eventos, 0 puntos — EN CURSO.** Faltan 2,7726 puntos para sostener y 1,5581 para descartar.
- **Referencia en la muestra ya vista** (no cuenta para la decisión; se calculó después de fijar la ficha y la ficha no se tocó): con un evento por día y lado, la regla acierta 129 de 224 = 58 % (51–64 %). Mecha larga en contra, 51/79 = 65 %; mecha corta a favor, 78/145 = 54 %. Por contrato: DEC 67 % (35/52), SEP 60 % (30/50), JUN 55 % (33/60) y **MAR 50 %** (31/62), que era el contrato ciego de BARR-v1.
- **Ensayo del recorrido con esos 224 eventos** (solo para ver cómo se comporta la prueba): termina en +2,57 puntos, sin cruzar. Aun con 58 % de aciertos hacen falta más de 224 eventos: el seguimiento va a ser largo.
- **Comprobaciones:** autoprueba de `mecha.py`, 21 (días que cuentan, apuesta, orden, un evento por día y lado, límites, tope de 300, fin en el primer cruce, filas del CSV, controles negativos). Control de la ruta del seguimiento con la muestra ya vista (`mecha.py --verificar-muestra` → `mecha_control_muestra.txt`): 224 = 224 barridos únicos, en el mismo orden y con la misma hora, mecha, desenlace y acierto que `barrido_eventos.csv`, el archivo que el recálculo independiente rehízo entero. Ensayo de plomería con 18 días ya vistos de noviembre (informe y CSV con eventos reales, sin guardar nada): sin errores.
- **BARR-v1 después de congelarlo** (`mnq.ps1 barrido`, 05/12 ~16:50 ART): `barrido_eventos.csv` y `barrido_resumen.csv` idénticos byte a byte a los de las 15:50 (mismo SHA-256), mismos veredictos, y el recálculo independiente otra vez 553 de 553. `probar`: TODO OK con el paso nuevo [3aa] (barrido 60, mecha 21).
- **Sin verificar:** el seguimiento con un día nuevo de verdad (no existe todavía); que `MNQHistoria` cargue bien MNQ 03-27 después del rollover.

**Primera carga del usuario (05/12/2026, 22:40 ART) y estado a las 22:47:** `MNQHistoria` en la gráfica de MNQ 12-26 cargó 8 días (25/11 al 04/12): 0 vacíos, 0 errores, 23.454.242 ticks. Corrió dos veces a la vez (capturas `…ecc0cd3b` y `…ac8e5dfe`) y las dos dieron los mismos minutos y segundos, byte a byte. `mnq.ps1 historia`: 247 sesiones RTH, **236 COMPLETO** (hasta el 04/12), segundos verificados 236 de 236; 30/11, 01/12, 02/12, 03/12 y 04/12 quedaron `COMPLETO`, 26/11 y 27/11 `ESPECIAL`. `mnq.ps1 mecha`: **0 días que cuenten, 0 eventos, EN CURSO** — por la ficha esos días no cuentan; el 04/12 queda como referencia del 07/12, el primer día que cuenta.
- El 25/11 (día de la muestra congelada de BARR-v1) pasó a leerse de la captura nueva: sus 23.400 filas de segundos y 1.380 de minutos son iguales, y en el mismo orden, a las de la captura del 28/11. BARR-v1 no cambia.
- `MNQHistoria` también arrancó en la gráfica de MNQ 03-26 (captura `…438206b5`, cancelada): no aporta nada; conviene sacarlo de esa gráfica.

**MNQ 12-25 (06/12/2026, 17:38 ART; primeros eventos que cuentan).** El usuario cargó `MNQHistoria` en una gráfica de MNQ 12-25 (contrato que nunca se había cargado). Del 15/09 al 08/12/2025 vinieron **61 días vacíos** (0 ticks pedidos) y la carpeta `db\tick\MNQ 12-25` quedó con los mismos 98 archivos (08/12 al 15/12/2025): la descarga no trajo nada más viejo; no se sabe si no se pidió o si el servidor ya no tiene esos ticks. Entraron **4 días** (09/12 al 12/12/2025, captura `…9ff0bbb6`; otra instancia arrancó a la vez y se canceló sola). `mnq.ps1 historia`: 240 sesiones RTH `COMPLETO`, segundos 240 de 240.
- `mnq.ps1 mecha` (17:40 ART): 4 días nuevos, **3 evaluables** (el 09/12 no tiene día anterior del mismo contrato), 4 barridos únicos, 4 resueltos. **Recorrido: 4 eventos, 1 acierto, 3 fallos, −0,3214 puntos — EN CURSO** (faltan 3,0940 para sostener y 1,2367 para descartar).
- Con MNQ 12-25 solo se corrieron `historia` y `mecha`. Para una prueba ciega de E2S y H2, 3 días no sirven (la regla pide 30).
- **Segundo intento (06/12, 17:48 ART), con la descarga de Datos históricos hecha antes:** la carpeta pasó de 98 a 120 archivos, pero lo único nuevo es el 15/12/2025 (que NinjaTrader ya cuenta como MNQ 03-26). Dos cargas más (`…422b6d55`, `…9b900ecc`), pedido 15/09–14/12/2025: otra vez 61 días vacíos. **El servidor no entrega ticks anteriores a la apertura del 09/12/2025:** de MNQ 12-25 no hay más para sacar. La nueva descarga cambió unas pocas operaciones del 11/12 y del 12/12 (`historia` marca las diferencias entre capturas: operaciones, volumen y VWAP), pero `mecha_eventos.csv` quedó idéntico al de las 17:40: los mismos 4 eventos (los 4 con mecha corta) y −0,3214 puntos.

## Mecha en minutos — `MECHA-M-v1`: la pista de BARR-v1 con barras de 1 minuto en años que ningún estudio vio (ficha fijada el 06/12/2026 ~19:30 ART, antes de calcular ningún desenlace en esos días)
Pedido del usuario (06/12): "lo que tratamos de verificar es si la mecha es una oportunidad de mercado que no tenemos estudiada en el pasado; tenemos un montón de días por estudiar y no lo estamos haciendo". Ticks viejos no hay (el servidor no da nada antes del 09/12/2025), pero **minutos sí**: el usuario bajó de NinjaTrader los minutos de MNQ 03-23 a MNQ 09-25 (más los que ya estaban). `tools\ncd_minutos.py` (lector de los archivos de minutos y diarios de NinjaTrader) y `tools\mecha_minutos.py`. No simula entradas con plantillas, no envía órdenes y **no toca el bot**.

**Lector de minutos validado** (`ncd_minutos.py --validar` → `evidencia\minutos_validacion.txt`): contra los minutos de las capturas, contrato por contrato, **272.777 de 272.871 barras iguales** en apertura, máximo, mínimo, cierre y volumen (99,966 %; las diferencias son el último minuto de los viernes y algunos contratos de volumen). Sesiones armadas con minutos contra la barra diaria de NinjaTrader: **998 de 999 con el mismo máximo y mínimo** (la distinta, 06/04/2023, es una barra diaria con 8.188 contratos). Archivos con códigos no validados, que no se usan: 4 (20/01/2024; 20/01/2026, que tiene precios de otro momento según los ticks del disco; 15/07/2025 y 19/08/2025, días de CPI, probablemente volúmenes de más de 65.535 en un minuto). Autoprueba 21.

| Ítem | Regla |
|---|---|
| Días | Contrato principal = el de **mayor volumen en la RTH** ese día (no la tabla de NinjaTrader). Evaluable si el día y su día hábil anterior son del mismo contrato y los dos tienen la RTH completa (≥ 385 minutos), todos sus archivos legibles y el máximo y el mínimo de la sesión **iguales a la barra diaria** de NinjaTrader. |
| Días de prueba | Fecha operativa **hasta el 08/12/2025**. BARR-v1 y los demás estudios con ticks empiezan el 16/12/2025; MECHA-v1 contó del 10 al 12/12/2025. Ningún estudio vio estos días. |
| Niveles y lado | Los de BARR-v1: máximo y mínimo de la RTH anterior (con minutos del mismo contrato) y de la noche (ON-v1, noche completa); la RTH tiene que abrir adentro. U = rango mediano de 1 minuto de la RTH anterior. |
| Barrido con minutos | Perforación = primera barra RTH que empieza antes de las 15:30 ET y opera 1 tick más allá (t0 = su inicio). En las barras que empiezan antes de t0 + 5 minutos, lo primero: **TOPE** si la barra llega a 2U más allá (aunque cierre adentro); **VUELTA** si **cierra** al menos 0,25 U adentro. Dentro de un minuto no se conoce el orden: por eso la vuelta se mira con el cierre. t1 = fin de esa barra; p1 = su cierre. |
| Mecha y apuesta | Mecha = lo más lejos más allá del nivel hasta la barra de la vuelta. **LARGA** (> 0,5 U) → en contra de la perforación; **CORTA** → a favor. Un evento por día y por lado (el de t0 más temprano; mismo t0: el de ayer). |
| Acierto | La carrera de BARR-v1: ± 2U desde p1, barras que empiezan desde t1, 60 minutos, hasta las 15:55 ET; las dos en la misma barra = AMBIGUO (no cuenta). |
| Decisión | **SE SOSTIENE** si en el conjunto la regla acierta **más del 50 % con p < 0,05** (binomial exacto bilateral) **y** más del 50 % en **cada año con ≥ 30 eventos resueltos** (2023, 2024 y 2025; 2019 y 2022 tienen pocos días y solo cuentan en el conjunto). Si no: **NO SE SOSTIENE**. |
| Descriptivo | Las dos mitades por separado, cada contrato, cada nivel, y el recorrido de la prueba secuencial de MECHA-v1 con estos eventos (no decide). |

**Lo que se miró antes de fijar** (`mecha_minutos.py --concordancia` → `evidencia\mecha_minutos_concordancia.txt`, 06/12 19:23; ningún desenlace calculado):
- **Concordancia con la regla de segundos, en los días de BARR-v1** (166 días evaluables con las dos): de 172 barridos únicos de segundos, la regla con minutos encuentra **131** (41 son vueltas de segundos que al cierre del minuto ya no estaban adentro) y 2 propios. De los 131: mismo nivel 93 %, perforación en el mismo minuto 95 %, **misma mecha 76 %** (30 cortas con segundos salen largas con minutos: el máximo de la barra incluye lo que pasó después de la vuelta). En total, **la regla con minutos reproduce con la misma apuesta 100 de 172 = 58 % de los barridos de segundos**.
- **Días de prueba:** 787 días hábiles con minutos, **695 evaluables** (30/12/2019 a 08/12/2025): 2022 21 días, 2023 233, 2024 229, 2025 210 (más 2 de 2019). **596 barridos únicos** (2023 209, 2024 204, 2025 169; mecha larga 294, corta 302).

**Qué significa, escrito antes de ver el resultado.**
- Esta es una prueba de **la regla con minutos**, parecida pero no igual a la de segundos (58 % de coincidencia en la apuesta). Si **se sostiene**, hay una regla con minutos que merece una ficha de setup con plantillas y costos; no es permiso para operar. Si **no se sostiene**, eso **no descarta** la regla de segundos, que sigue en MECHA-v1 con días nuevos.
- Potencia: con unos 580 resueltos el error típico de la tasa es de unos 2 puntos. Una ventaja de 7 puntos (lo que sugirió BARR-v1) se vería con claridad; si la de minutos hereda solo una parte (por ejemplo 4 puntos), puede quedar cerca del borde de p = 0,05.
- Los días del mismo año no son independientes entre sí (mercados de tendencia larga); el p lo supone.

**RESULTADO (06/12/2026, corrida de las 19:24:51 ART, tres segundos después de guardar la ficha; `evidencia\mecha_minutos_resultados.txt`, `mecha_minutos_eventos.csv`): NO SE SOSTIENE.** 695 días, 596 barridos únicos, 589 resueltos (5 ambiguos, 2 sin resolver).

| | Aciertos | p (contra 50 %) |
|---|---|---|
| **Conjunto** | **315/589 = 53 %** (49–57 %) | 0,099 |
| 2023 | 121/206 = 59 % (52–65 %) | |
| 2024 | 100/202 = **50 %** | |
| 2025 | 86/167 = 51 % | |
| (2022, 14 eventos) | 8/14 | |

- **Lectura:** con minutos, la regla acierta 53 %: no se distingue del azar y no se repite año por año. 2023 dio 59 %, pero 2024 y 2025 quedaron en 50 y 51 %.
- **La mitad que en BARR-v1 parecía la fuerte no aparece:** mecha larga en contra de la perforación 148/289 = **51 %** (p 0,72); en BARR-v1 había dado 65 % (51/79). La mecha corta a favor da 167/300 = 56 % (p 0,057). Las dos son descriptivas: no se cambia la regla mirándolas.
- Por contrato va de 41 % (MNQ 12-25) a 65 % (MNQ 09-23); por nivel, de 51 a 56 %.
- **Lección para MECHA-v1:** pasados en orden por la prueba secuencial de MECHA-v1, estos mismos eventos habrían dado **SE SOSTIENE en el evento 174**, por la racha de 2023, aunque el total es 53 %. Esa prueba distingue 50 % de 57 %; con una tasa real cerca de 53 % puede terminar para cualquiera de los dos lados. Si MECHA-v1 llega a "se sostiene", hay que leerlo junto con esto: una ventaja de 3 puntos en una carrera pareja no alcanza para pagar costos y deslizamiento.
- **Qué significa (escrito antes en esta ficha):** la regla con minutos no da ventaja en tres años que nadie miró. Eso **no descarta** la regla de segundos (coinciden en la apuesta solo el 58 % de las veces), que sigue en MECHA-v1. Nada de esto va al bot.
- **No hecho:** un recálculo independiente (otro programa) de MECHA-M-v1; el lector de minutos sí está validado contra las capturas. No se probó ninguna variante de la regla después de ver el resultado.
- `mnq.ps1 minutos` (comando nuevo) corre la validación del lector, el inventario, la concordancia y el estudio; `probar` corre las dos autopruebas en el paso [3ab].

## E2S en minutos — `E2S-M-v1`: prueba ciega de E2S-v1 en tres años que ningún estudio vio (ficha fijada el 06/12/2026 ~19:45 ART, antes de calcular ningún resultado en esos días)
Pedido del usuario (06/12): "vamos con E2S y tiramos las pruebas ahora que tenemos mucha más data". E2S-v1 es el setup que opera el bot. Hasta hoy se probó en 4 contratos (217 días, 104 operaciones, +3.928,50 con 250/350; gana en 3 de 4; MNQ 03-26 −803,50). Con los minutos bajados por el usuario hay **12 contratos más** (MNQ 03-23 a MNQ 12-25) que ningún estudio miró. `tools\e2s_minutos.py`. No envía órdenes y **no toca el bot**.

| Ítem | Regla |
|---|---|
| Regla y gestión | **El mismo código** de CAND-v1 y BT-v1 (`candidatos.e2s_signal`, `backtest_lucid.simulate_atm`, `run_account`), corrido sobre barras de 1 minuto: ruptura por 1 tick del máximo o mínimo de la RTH de ayer antes de las 15:30 ET, a favor, a mercado al nivel ± 2 ticks; plantillas BT-v1 (stop móvil al 50 %, salida 15:55), comisión USD 1,00 por MNQ, 1 tick de deslizamiento. Con minutos, si los dos lados rompen en la misma barra, ese día no hay señal. |
| Días | Los de MECHA-M-v1: contrato principal por volumen; el día y su anterior del mismo contrato, completos y con el máximo y el mínimo iguales a la barra diaria de NinjaTrader; **hasta el 08/12/2025**. |
| Simulador | Dentro de un minuto no se conoce el orden. **CAMINO** (decide): barra que cierra arriba de su apertura = apertura → mínimo → máximo → cierre; si cierra abajo, apertura → máximo → mínimo → cierre; en la barra de la entrada, desde el punto del camino que rompe el nivel. **PESIMISTA** (cota de abajo, descriptivo): la convención original de BT-v1 con minutos (en la barra de la entrada solo el stop; stop y objetivo en la misma barra = stop). |
| Decisión (50K, plantillas 250/350, CAMINO) | **CONFIRMA** si se cumplen las tres: **(a)** el total **menos el sesgo calibrado** (6,50 USD por operación) es mayor que 0; **(b)** gana (total > 0) en al menos **2/3 de los contratos completos** (≥ 40 días de prueba: hoy son 12, hacen falta 8); **(c)** la 50K empezando el primer día de cada contrato completo **se quema en a lo sumo 2** de ellos. Si no: **NO SE CONFIRMA**. |
| Qué pasa después | Como en las pruebas ciegas anteriores: **no se toca el bot**; se le informa al usuario y decide él (prioridad: no quemar). |
| Descriptivo | PESIMISTA, la 25K con 125/175, cada año, la 50K empezando en cada día, control con dirección al azar, salidas con orden desconocido. |

**Calibración, antes de fijar** (`e2s_minutos.py --calibracion` → `evidencia\e2s_minutos_calibracion.txt`, 06/12 19:40; solo días que ya se habían medido con segundos, del 16/12/2025 al 25/11/2026):
- 165 días evaluables con minutos. **Señales idénticas: 81 de 81** (mismo lado y mismo minuto de entrada); ninguna señal de más o de menos; 80 operadas, **misma plantilla en las 80**.
- **PESIMISTA:** mismo motivo de salida en 63 de 80, **−68,28 USD por operación** contra los segundos (+2.200,50 con segundos, −3.262 con minutos). Con ese sesgo un setup que gana saldría perdiendo: por eso no decide.
- **CAMINO:** mismo motivo y mismo USD en **78 de 80**; las 2 distintas son STOP_MOVIDO → OBJETIVO; **sesgo +6,50 USD por operación** (+2.720,50 contra +2.200,50). Elegido para decidir porque es el que menos se equivoca en los días conocidos, y la condición (a) le descuenta ese sesgo.

**Advertencias de antemano.** La calibración es de 80 operaciones de 2026; en años con otra volatilidad el sesgo puede ser otro. Los contratos 2023-2025 tienen precios de 11.000 a 21.000 y U más chicos: más operaciones entran en plantillas de 5 o 10 contratos (stops más cortos). Una pérdida de una plantilla x10 pesa igual en USD (250) que una de x2.

**RESULTADO (06/12/2026, corrida de las 19:43:09 ART, dos segundos después de guardar la ficha; `evidencia\e2s_minutos_resultados.txt`, `e2s_minutos_operaciones.csv`): CONFIRMA.** 695 días (30/12/2019 a 08/12/2025), 366 señales, **362 operaciones** (4 no entran en ninguna plantilla).

| Condición de la ficha | Resultado |
|---|---|
| (a) total menos el sesgo calibrado > 0 | **+9.473** − 2.353 = **+7.120** → sí |
| (b) gana en ≥ 8 de los 12 contratos completos | **9 de 12** → sí (pierden MNQ 03-24 −407,50, MNQ 06-24 −112 y MNQ 12-25 −702,50) |
| (c) la 50K desde el primer día de cada contrato se quema en ≤ 2 | **0** → sí (pero en ninguno llega a pasar: lo mejor es +2.587,50 en MNQ 09-23) |

- **50K, plantillas 250/350, simulador CAMINO:** 362 operaciones, **ganan 225 (62 %)**; OBJETIVO 90, STOP 123, STOP_MOVIDO 148, TIEMPO 1. Por año: 2023 +3.882 (129 operaciones), 2024 +2.318 (118), 2025 +2.331 (98). Control con dirección al azar: solo el 0,3 % de las repeticiones llega al total real.
- **Lo que importa para no quemar (descriptivo, agregado a la salida después del primer resultado):** la 50K empezando en cada uno de los 695 días: **pasa 511 / se quema 96 (14 %)** / sin terminar 88; mediana hasta pasar **160 días hábiles** (unos 7 meses), hasta quemar 73. **Peor caída del acumulado: −2.045,50** (más que el MLL de 2.000); peor racha: 5 pérdidas seguidas, −1.035. En los 217 días con segundos no se había visto ninguna quema: en tres años sí aparecen.
- **25K, plantillas 125/175 (descriptivo):** +5.022,50, ganan 62 %; empezando en cada día **pasa 348 / se quema 191 (27 %)** / sin terminar 156; mediana hasta pasar 86 días. Igual que CUENTAS-v1: en la 25K E2S quema mucho más.
- **Cota de abajo (simulador PESIMISTA): −16.915,50**, la 50K se quema empezando en casi cualquier día. La diferencia entre los dos simuladores está en 92 de las 362 operaciones (25 %), las que tocan stop y objetivo, o la entrada y el stop, dentro de un mismo minuto. En los días conocidos el CAMINO acertó 78 de 80 y el PESIMISTA 63 de 80: por eso decide el CAMINO, pero **el resultado depende de ese supuesto**.
- **Lectura:** en tres años que nadie había mirado, E2S gana en el total, en 9 de 12 contratos y en los tres años, con la misma regla y la misma gestión. Es la evidencia más fuerte que tiene el proyecto. **El riesgo de la cuenta es real:** una 50K que empieza en un mal momento se quema 1 de cada 7 veces, y una 25K 1 de cada 4.
- **Con la protección del bot 0.6.0** (pedido del usuario, 06/12 ~19:55, después del resultado; descriptivo, no cambia el veredicto): una operación no se abre si el margen hasta el límite de pérdida del día es menor que riesgo × 1,2 (300 en la 50K, 150 en la 25K); sin operar, el saldo y el límite no se mueven y la cuenta queda **FRENADA**. Se supone que el límite cargado en el bot es siempre el real.

| Empezando en cada uno de los 695 días | Pasa | Se quema | Frenada | Sin terminar | Mediana hasta pasar |
|---|---|---|---|---|---|
| 50K, sin protección | 511 | **96** | – | 88 | 160 días |
| **50K, con la protección** | **511** | **0** | 109 | 75 | 160 días |
| 25K, sin protección | 348 | **191** | – | 156 | 86 días |
| **25K, con la protección** | 327 | **0** | 212 | 156 | 82 días |

- En la 50K la protección **convierte las 96 quemas en cuentas frenadas sin quitar ninguna aprobación** (pasan las mismas 511); 13 caminos que terminaban sin terminar también quedan frenados. En la 25K evita las 191 quemas pero frena 21 caminos que habrían pasado. Una cuenta frenada no está perdida, pero el bot no vuelve a operarla con ese plan: queda a menos de 300 (o 150) del límite.
- Con el simulador PESIMISTA la protección también evita todas las quemas (645 → 0), pero ninguna cuenta pasa: 645 quedan frenadas.
- `run_protected` en `e2s_minutos.py`; autoprueba 28 (6 casos nuevos, con control negativo).
- **No hecho:** recálculo independiente de E2S-M-v1 (el código es el mismo de CAND-v1 y BT-v1, y la calibración de las señales dio 81 de 81); H2 con minutos. No se cambió nada de la regla ni de la gestión.
- Por la ficha **no se toca el bot**: se le informa al usuario y decide él.

## E2S sin días de noticias — `NOT-v1`: ¿le conviene al bot no operar los días de CPI y de la Fed? (ficha fijada el 06/12/2026 ~20:20 ART, antes de mirar ningún resultado de esos días)
Pedido del usuario (06/12): "probemos la mutación de no operar días de CPI y Fed". Es la primera "mutación" del bot con el método acordado: se elige con una parte de los años y se confirma con otra. `tools\e2s_noticias.py`. No toca el bot.

| Ítem | Regla |
|---|---|
| Mutación | E2S **no opera en todo el día** si ese día hay **publicación del CPI** (08:30 ET) o **decisión de una reunión programada de la Fed** (comunicado de las 14:00 ET). |
| Fechas | Verificadas el 06/12 en las fuentes oficiales: CPI en el archivo de publicaciones del BLS (bls.gov/bls/news-release/cpi.htm; incluye el CPI de septiembre 2025 publicado el 24/10/2025 por el cierre del gobierno y el de noviembre 2025 el 18/12/2025; octubre 2025 no se publicó). Fed en federalreserve.gov/monetarypolicy/fomccalendars.htm (solo reuniones programadas; la votación por notación del 22/08/2025 no cuenta). |
| Fase A (elegir) | Días de prueba con minutos de E2S-M-v1 **hasta el 31/12/2024** (simulador CAMINO, 50K con 250/350). |
| Fase B (confirmar) | Minutos **del 01/01/2025 al 08/12/2025** (CAMINO) **y** los 217 días con **segundos** de CAND-v1 (16/12/2025 a 25/11/2026, el simulador real del bot). |
| Medida | S = suma del neto USD de las operaciones de E2S en días de noticias (las que la mutación saca). |
| Decisión | **SE ADOPTA** si **S < 0 en la fase A y S < 0 en la fase B** (las operaciones que se sacan pierden plata como grupo en los dos períodos), con **al menos 10** de esas operaciones en cada fase. Con menos de 10 en una fase: **MUESTRA INSUFICIENTE**. Si no: **NO SE ADOPTA**. |
| Descriptivo | CPI y Fed por separado; en los días de Fed, operaciones antes y después de las 14:00 ET; la 50K **con la protección del bot** empezando en cada día, con y sin la mutación (pasa / frenada) en cada fase; y cuántas selecciones al azar de la misma cantidad de días dan una suma igual o menor que S. |
| Si se adopta | Se le propone al usuario; entra al bot solo si él lo decide, como propiedad nueva con su calendario cargado a mano (el bot no puede adivinar las fechas: un calendario mal cargado es un riesgo nuevo). |

**Advertencias de antemano.**
- Son pocas operaciones: unos 20 días de noticias por año y E2S opera la mitad de los días → unas 20 operaciones en la fase A y unas 20 en la B. El signo de una suma de 20 operaciones puede ser azar; por eso se pide que coincida en los dos períodos.
- Todos estos días ya se vieron hoy en conjunto (E2S-M-v1 y CAND-v1), pero **nunca se miró el subconjunto de días de noticias**. Al revisar el formato de `candidatos_dias.csv` se vio, sin buscarlo, que el 18/12/2025 (CPI) no tuvo señal.
- El simulador usa 1 tick de deslizamiento todos los días. En días de noticias el deslizamiento real suele ser mayor: si el resultado queda cerca de cero, el argumento práctico favorece no operar esos días.

**RESULTADO (06/12/2026, corrida de las 20:14 ART; `evidencia\e2s_noticias_resultados.txt`): NO SE ADOPTA.** Las fechas de las dos fuentes oficiales: 47 publicaciones del CPI y 33 decisiones de la Fed.

| | Fase A (elegir): hasta 2024, minutos | Fase B (confirmar): 2025 minutos + 2026 segundos |
|---|---|---|
| Días / operaciones de E2S | 485 / 264 (+7.142) | 427 / 202 (+6.259,50) |
| Operaciones en días de noticias (las que se sacan) | 21, ganan 15 | 13, ganan 8 |
| **S** (lo que suman) | **+1.287** (+61,29 por operación) | **−428** (−32,92 por operación) |
| CPI / Fed | +884,50 (13) / +402,50 (8) | −986 (5) / +558 (8) |
| Al azar, la misma cantidad de días suma eso o menos | 74 % | 16 % |
| 50K con la protección, empezando en cada día: pasa / frenada, **sin → con** la mutación | 191 / 0 → **161** / 0 | 143 / 199 → **230** / 108 |

- **Lectura:** en 2023-2024 los días de noticias fueron de los **mejores** para E2S (ganaron 15 de 21, +61 por operación contra +24 del resto): sacarlos costaba 1.287 USD y 30 aprobaciones. En 2025-2026 fueron malos (los CPI perdieron 4 de 5), y ahí sacarlos habría ayudado mucho a la cuenta. Las dos fases se contradicen y ninguna se distingue del azar (74 % y 16 %). **No hay evidencia de que no operar esos días mejore E2S**; el bot queda como está.
- En la fase B la diferencia en la cuenta (143 → 230 aprobaciones) viene de pocas operaciones grandes en malos momentos: justamente lo que la regla de dos fases evita tomar por una ventaja.
- **No medido:** el deslizamiento real en días de noticias (el simulador usa 1 tick siempre). Si en Sim101 se ve que en esos días la entrada a mercado desliza mucho más, la cuenta cambia y esta mutación se puede volver a plantear con ese dato.
- Un día de CPI no entró: el 15/07/2025, cuyo archivo de minutos tiene un código sin validar (volumen de 4 bytes; ver *Mecha en minutos*).
- `tools\e2s_noticias.py` (autoprueba 10, `probar` [3ab], `mnq.ps1 minutos`).

## Riesgo de E2S — `E2S-R-v1`: Monte Carlo, estrés de costos y estabilidad (06/12/2026, descriptivo)
Pedido del usuario (06/12): "dale arrancá con esos tres". Son lecturas **descriptivas** de las mismas operaciones de E2S-M-v1 (695 días, simulador CAMINO); no deciden nada y no tocan el bot. `tools\e2s_riesgo.py` (autoprueba 9; `probar` [3ab]; `mnq.ps1 minutos`) → `evidencia\e2s_riesgo_resultados.txt`.

**1) Monte Carlo** (10.000 caminos de 250 días hábiles con los 695 días reales; "bloques" = 10 días seguidos, respeta rachas y épocas; "ventaja menos sesgo" resta 6,50 USD por operación, el sesgo calibrado del simulador):

| Cuenta | Ventaja | Protección del bot | Pasa en 60 / 120 / 250 días | Se quema | Frenada | Mediana hasta pasar |
|---|---|---|---|---|---|---|
| 50K | medida | no | 4 % / 27 % / 64 % | **21 %** | – | 133 días |
| 50K | medida | **sí** | 4 % / 27 % / **61 %** | **0 %** | 29 % | 130 días |
| 50K | menos sesgo | sí | 3 % / 20 % / 49 % | 0 % | 39 % | 133 días |
| 25K | medida | no | 12 % / 41 % / 73 % | **21 %** | – | 109 días |
| 25K | medida | **sí** | 11 % / 42 % / **69 %** | **0 %** | 27 % | 105 días |
| 25K | menos sesgo | sí | 7 % / 26 % / 46 % | 0 % | 49 % | 111 días |

- Con días sueltos (sin rachas) los números son parecidos: 50K sin protección pasa 61 % y se quema 31 %; con protección pasa 56 %, frenada 38 %.
- **Lectura:** E2S solo es lento. La 50K casi nunca pasa en dos meses (4 %) y la mitad de las veces tarda más de seis. Sin la protección se quema 1 de cada 5 caminos; con la protección no se quema ninguno, pero 3 de cada 10 quedan frenados cerca del límite.

**2) Estrés de costos** (la misma regla; deslizamiento en la entrada, los stops y la salida por tiempo):

| Costo | 50K: total (por operación) | 50K empezando en cada día: pasa / se quema | 25K: total (por operación) |
|---|---|---|---|
| 1 tick (el de siempre) | +9.473 (+26,17) | 511 / 96 | +5.022,50 (+13,87) |
| 2 ticks | +7.258,50 (+20,05) | 451 / 190 | +2.977 (+8,22) |
| 4 ticks | +4.492,50 (+12,41) | 263 / 295 | +1.197 (+3,31) |
| 8 ticks | **−3.157,50 (−8,72)** | 0 / 642 | −855,50 |
| 1 tick y comisión USD 2,00 | +7.733 (+21,36) | 505 / 114 | +4.259,50 |

- **Lectura:** la ventaja aguanta hasta unos 4 ticks de deslizamiento, pero la cuenta no: con 2 ticks las quemas casi se duplican y con 4 ya hay más quemas que aprobaciones. **El deslizamiento real de las entradas a mercado de E2S es el dato que más importa medir en Sim101** (hasta ahora hay una sola: Playback del 01/12, ejecutada 7 ticks mejor que lo supuesto).

**3) Estabilidad** (50K):

| Semestre | 2022-S2 | 2023-S1 | 2023-S2 | 2024-S1 | 2024-S2 | 2025-S1 | 2025-S2 |
|---|---|---|---|---|---|---|---|
| Operaciones | 16 | 57 | 72 | 50 | 68 | 50 | 48 |
| Por operación | +37,62 | +23,03 | +35,69 | **+4,86** | +30,51 | +34,08 | +13,06 |

- Los 7 semestres ganan. De 36 ventanas de 6 meses (con ≥ 20 operaciones), **ninguna en pérdida**; las más flojas: desde septiembre 2023 a enero 2024 (+1 a +7 por operación) y desde junio y julio 2025 (+6 y +13). No se ve una caída sostenida, pero el último semestre medido es de los flojos (y MNQ 12-25 perdió).
- El primer intento de la corrida se cortó en esta sección por un detalle de formato (un semestre de 2019 con una sola operación, ganadora); las secciones 1 y 2 ya estaban y la corrida completa posterior las repite.

## Divergencia — `DIV-v1`: cuando el precio hace un máximo o mínimo nuevo de pivote y el delta acumulado no lo acompaña, ¿revierte más? (ficha fijada el 06/12/2026 20:15 ART, antes de ver desenlaces)
Pedido del usuario (06/12): poner el delta acumulado en la gráfica y entender cómo funciona. La lectura clásica es la **divergencia**: el precio hace un máximo nuevo pero el delta acumulado (compras agresivas − ventas agresivas desde la apertura) no lo acompaña, y eso avisaría que la suba se agota. Lo medido hasta acá: el flujo del primer minuto en el nivel no anticipó nada (CONF-v1), la orden grande en el barrido no confirmó (BARR-v1, 48 %) y el flujo suele ir con el precio. La divergencia nunca se midió. `tools\divergencia.py`. Es una medición de tasas: sin plantillas, dólares, cuentas ni simulación de entradas; **no toca el bot**. Cambiar esta ficha después de ver desenlaces es sobreajuste; un resultado nulo es un resultado válido.

| Ítem | Regla |
|---|---|
| Días | RTH `COMPLETO` con segundos y con ticks en el disco, día hábil anterior `COMPLETO` y del mismo contrato (como BARR-v1). MNQ 03-26, 06-26, 09-26 y 12-26, **hasta el 04/12/2026** (último día `COMPLETO` al fijar la ficha; `LAST_DAY` en el código: la muestra queda congelada). MNQ 12-25 no entra. Un día entra solo si las barras de 1 segundo armadas con **todos** los ticks de su RTH [09:30, 16:00) son las del `_segundos.csv` (apertura, máximo, mínimo, cierre, volumen y operaciones de cada segundo); si no, se excluye y se cuenta. |
| Delta acumulado (CVD) | Desde las 09:30:00 ET: suma de compras − ventas de cada tick del disco de NinjaTrader, con el lado por su cotización asociada (`rafagas.tick_side`: precio ≥ ask compra, ≤ bid venta; si no, sin lado, suma 0). Se evalúa al final de cada segundo y reinicia cada día. |
| Pivotes (principal) | Barras de 5 minutos de reloj de 09:30 a 15:30 ET (72), armadas con los segundos del `_segundos.csv`. **Pivote alto** = barra cuyo máximo es estrictamente mayor que el de las 2 barras anteriores y las 2 siguientes (todas con operaciones); **bajo**, simétrico. Queda confirmado al cierre de la segunda barra siguiente. Se numeran por día y lado. |
| H1, H2 y clase | H2 = cada pivote desde el segundo de su lado en el día; H1 = el **inmediatamente anterior** del mismo lado (sea cual sea su clase). El CVD de cada uno es el del final del **primer segundo en que su barra tocó el extremo**. Pivote alto: H2 > H1 y CVD(H2) < CVD(H1) → **DIVERGENCIA** (bajista); H2 > H1 y CVD(H2) ≥ CVD(H1) → **CONFIRMACION**; H2 ≤ H1 → no es evento. Pivote bajo, simétrico: mínimo más bajo con CVD más alto → DIVERGENCIA (alcista); con CVD igual o más bajo → CONFIRMACION. |
| Evento y desenlace | t0 = confirmación de H2; p0 = último precio antes de t0. Carrera con barras de 1 segundo desde t0, 60 minutos y hasta las 15:55 ET, ± 2U desde p0 (U = rango mediano de 1 minuto de la RTH anterior, como E2, ON-v1 y CONF-v1): **REVIERTE** si primero llega a p0 − 2U tras un pivote alto (p0 + 2U tras uno bajo); **CONTINUA** si primero llega a 2U en el otro sentido; los dos en el mismo segundo = AMBIGUO; ninguno = SIN_RESOLVER (los dos se excluyen y se cuentan). Los dos lados se juntan espejando la dirección. Es la carrera de CONF-v1 (`confirmacion.race`). |
| Hipótesis primaria (sentido fijado) | **Con DIVERGENCIA el precio revierte más que con CONFIRMACION.** Es la única primaria: no hay corrección por varias. |
| Lectura | Tasa = REVIERTE / (REVIERTE + CONTINUA), IC 95 % de Wilson, por grupo, por contrato y en conjunto; Fisher exacto bilateral para la diferencia; número de días que aportan eventos. |
| Veredicto | **CONFIRMA** solo si la diferencia va en el sentido fijado en **al menos 3 de los 4 contratos** y en el conjunto, cada grupo tiene **≥ 30 resueltos en el conjunto** y el p del conjunto es **< 0,05**. Con menos de 30 en un grupo: **MUESTRA INSUFICIENTE** (se informa igual, como descriptivo). En cualquier otro caso: **NO VALIDADO**. |
| Referencia (descriptiva) | Tasa de reversión de **todos los pivotes** de 5 minutos (también el primero de cada lado y los que no pasan a H1) y de **todos los eventos** (máximo o mínimo nuevo, sin mirar el CVD). Se calcula junto con lo demás, nunca antes. |
| Secundario (solo descriptivo, no cambia el veredicto) | Pivotes de 1 minuto (3 barras a cada lado) y de 15 minutos (2 a cada lado); CVD que reinicia a las 18:00 ET (ver abajo); CVD tomado al cierre de la barra en vez de en el segundo del extremo; solo H2 − H1 ≥ 1U; primeras dos horas contra el resto; máximos y mínimos por separado; la misma regla con el delta de las últimas 5 barras en lugar del acumulado. |

**Adaptaciones del borrador** (todas decididas antes de ver desenlaces; ninguna cambió mirando las frecuencias):
- **CVD desde las 18:00 ET: no se calcula aparte.** Difiere del de las 09:30 en una constante por día (el delta de la noche) y H1 y H2 son del mismo día: CVD(H2) − CVD(H1) y la clase son idénticas por construcción. La autoprueba lo comprueba (sumar una constante no cambia ninguna clase). Así no se leen 16 archivos de noche por día para obtener lo mismo.
- Pivotes de 15 minutos: 2 barras a cada lado (el borrador no lo decía). Con 15 minutos ningún evento puede caer antes de las 11:30 ET (el primer H2 posible se confirma a las 11:30).
- "Primeras dos horas" = t0 antes de las 11:30 ET (solo pivotes de 5 minutos).
- "CVD al cierre de la barra" = CVD al final del último segundo de la barra.
- "Delta de las últimas 5 barras" = delta de la barra del pivote y las 4 anteriores, enteras (hasta el cierre de la barra del pivote); si el pivote está en la barra 2 o 3, desde las 09:30.
- "H2 − H1 ≥ 1U": diferencia en ticks ≥ U (U puede tener medio tick).
- Veredicto: además de 3 de 4 contratos, el conjunto también tiene que ir en el sentido fijado; un contrato sin resueltos en algún grupo no cuenta como "en el sentido".
- Precios y carrera con el `_segundos.csv` (como CONF-v1 y BARR-v1); CVD con los ticks. El requisito de ticks verificados del día entero no estaba en el borrador.
- Un pivote necesita que sus vecinas tengan operaciones (una barra vacía corta los pivotes a su alrededor).
- "Máximo nuevo" = más alto que el pivote alto anterior, no necesariamente el máximo de la sesión (es lo que dice el borrador).
- `divergencia_eventos.csv` tiene una fila por pivote de las tres variantes (también SIN_H1 y NO_NUEVO), con lo necesario para rehacer cada clase y cada carrera a mano.
- Reanudable: el CVD por segundo de cada día queda en `evidencia\divergencia_cache\` (un `.json.gz` por día, con la firma de los archivos de ticks usados). Dos procesos con prioridad baja.

**Advertencias de antemano.**
- **El delta histórico figura NO VALIDADO** en *Reglas*. Acá el lado sale de la cotización asociada guardada en el disco (la de la huella, Big Trades, CONF-v1 y BARR-v1; ver la advertencia de CONF-v1). Si esa cotización tuviera un error sistemático en la RTH histórica, el CVD lo hereda.
- Los eventos de un mismo día no son independientes (casi todos los días dan 5 o más; el H2 de un par es el H1 del siguiente; las carreras se superponen). Fisher supone independencia: **el p es optimista**.
- Los cuatro contratos ya se usaron en otros estudios (no para esta pregunta): no es una prueba ciega de nada anterior.
- El CVD "en el segundo del extremo" incluye todos los ticks de ese segundo, también los posteriores al extremo.
- Revertir 2U antes de continuar 2U no es ganar una operación: no hay plantilla, comisión ni deslizamiento.

**Lo que se miró antes de fijar** (solo cobertura y frecuencias, `divergencia.py --frecuencias` → `evidencia\divergencia_frecuencias.txt`, corrida de las 20:02 a las 20:14 ART; no se calculó ningún desenlace):
- 236 sesiones `COMPLETO` con segundos en la muestra, **221 evaluables** (MAR 55, JUN 58, SEP 52, DEC 56); **los 221 con ticks y con los segundos de la RTH iguales al `_segundos.csv`** (5.159.595 segundos, 0 distintos); ningún día sin ticks. CVD del día = compras − ventas de `confirmacion.flow_of` en 221 de 221. 324 M de ticks; 14.415 contratos sin lado (0,004 %).
- **Pivotes de 5 minutos:** 3.851 (máximos 1.915, mínimos 1.936); SIN_H1 442; NO_NUEVO 1.807; **eventos 1.602: DIVERGENCIA 298, CONFIRMACION 1.304** (máximos 165 / 636, mínimos 133 / 668). Por contrato, divergencias / confirmaciones: MAR 80 / 329, JUN 68 / 362, SEP 59 / 294, DEC 91 / 319. Los 221 días aportan eventos (183 días con 6 o más). H2 − H1: mediana 1,88 U.
- Secundario: pivotes de 1 minuto 14.121 (eventos 6.580: 943 / 5.637); de 15 minutos 1.151 (eventos 294: 84 / 210). CVD al cierre 329 / 1.273; delta de 5 barras 610 / 992; ≥ 1U 101 / 999; primeras dos horas 48 / 216, resto 250 / 1.088. Barras sin operaciones: una de 1 minuto, ninguna de 5 ni de 15.
- **Consecuencia:** la divergencia es la minoría (19 % de los eventos: casi siempre el delta acompaña al precio), pero los dos grupos pasan de 30 en el conjunto, así que el veredicto se puede decidir. No se cambió nada.

**RESULTADO (06/12/2026, corrida de las 20:15:52 ART, después de guardar la ficha a las 20:15; `evidencia\divergencia_resultados.txt`, `divergencia_eventos.csv`, `divergencia_resumen.csv`): NO VALIDADO.** 221 días, 3.851 pivotes de 5 minutos, **1.602 eventos: 1.538 resueltos**, 64 SIN_RESOLVER (14 divergencias, 50 confirmaciones), ningún AMBIGUO. Los 221 días aportan eventos.

| Revierte / resueltos (IC 95 %) | DIVERGENCIA | CONFIRMACION | Diferencia | Fisher p |
|---|---|---|---|---|
| MNQ 03-26 | 39/75 = 52 % (41–63 %) | 166/308 = 54 % (48–59 %) | −1,9 pp | 0,80 |
| MNQ 06-26 | 32/66 = 48 % (37–60 %) | 181/353 = 51 % (46–56 %) | −2,8 pp | 0,69 |
| MNQ 09-26 | 31/56 = 55 % (42–68 %) | 150/279 = 54 % (48–60 %) | +1,6 pp | 0,88 |
| MNQ 12-26 | 35/87 = 40 % (31–51 %) | 141/314 = 45 % (39–50 %) | −4,7 pp | 0,47 |
| **Conjunto** | **137/284 = 48 %** (42–54 %) | **638/1.254 = 51 %** (48–54 %) | −2,6 pp | **0,43** |

- **Veredicto, por la letra de la ficha: NO VALIDADO.** La divergencia revierte más solo en 1 de los 4 contratos (MNQ 09-26; hacen falta 3), en el conjunto va al revés y p = 0,43. Los dos grupos pasan de 30 resueltos (284 y 1.254), así que no es falta de muestra.
- **Referencia (sin mirar el CVD):** todos los pivotes revierten 1.887/3.697 = **51 %** (49–53 %); todos los eventos (máximo o mínimo nuevo) 775/1.538 = **50 %** (48–53 %), de 44 % (DEC) a 54 % (MAR y SEP). La divergencia (48 %) y la confirmación (51 %) quedan las dos sobre esa moneda.
- **Secundario (solo descriptivo; 9 comparaciones del conjunto con p, ninguna < 0,05):** pivotes de 1 minuto 439/895 = 49 % contra 2.715/5.403 = 50 % (p 0,52); de 15 minutos 44/81 = 54 % contra 98/200 = 49 % (p 0,43; en el sentido en 3 de 4 contratos, con 15 a 23 divergencias resueltas por contrato); CVD al cierre de la barra 50 % contra 51 % (p 0,80); H2 − H1 ≥ 1U 48/96 = 50 % contra 51 % (p 0,91); primeras dos horas 27/47 = 57 % contra 116/215 = 54 % (p 0,75), resto 46 % contra 50 % (p 0,31); solo máximos 74/155 = 48 % contra 320/604 = 53 % (p 0,28; al revés en los 4 contratos); solo mínimos 49 % contra 49 % (p 1,00); delta de las últimas 5 barras 279/587 = 48 % contra 496/951 = 52 % (p 0,083, **al revés** del sentido fijado). El CVD desde las 18:00 ET da lo mismo que el de las 09:30 por construcción. Nada de esto es una pista: lo único que se acerca a p < 0,05 va en contra de la idea.
- **Lectura:** con estas reglas, **la divergencia entre el precio y el delta acumulado no avisa que el precio se da vuelta.** Después de un máximo o mínimo nuevo de pivote de 5 minutos, el precio recorre 2U en contra antes que 2U a favor la mitad de las veces, haya o no divergencia. Lo que sí muestran los datos es lo que ya decían CONF-v1 y BARR-v1: el delta casi siempre acompaña al precio (81 % de los eventos son confirmación). En la gráfica, el CVD sirve para ver quién empujó el tramo; su divergencia con el precio, en esta muestra, no anticipa nada. **No hay nada de este estudio para el bot.**
- Tiempo hasta el desenlace (resueltos): mediana 434 s (p25 197 s, p75 994 s).

**Comprobaciones** (`evidencia\divergencia_verificacion.txt`, `divergencia_recalculo.txt`, `divergencia_recalculo_todos.txt`).
- **Autoprueba** (`divergencia.py --self-test`): 47 comprobaciones sintéticas (CVD por segundo con ask, bid y sin lado; tramo antes de las 09:30 y después del último segundo; CVD contra `confirmacion.flow_of`; segundos de dos archivos; barras de 5 minutos y primer segundo del máximo; 72 barras hasta las 15:30; pivotes estrictos, borde del día, barra vacía, 1 minuto con 3 barras; divergencia y confirmación en los dos lados, empate, NO_NUEVO, H1 inmediatamente anterior y no el más alto; CVD desde las 18:00 = misma clase; delta de 5 barras; primeras dos horas; p0 sin el segundo t0; carrera con REVIERTE y CONTINUA en los dos lados, AMBIGUO, SIN_RESOLVER, 60 minutos, 15:55 y medio tick; Wilson; Fisher; veredicto con 4, 3 y 2 contratos, contrato sin resueltos, p = 0,05, 29 resueltos y conjunto al revés; muestra congelada; informe) con 4 controles negativos que cambian la salida: pivote con ≥, divergencia con ≤, CVD al empezar la barra y carrera desde el precio de H2.
- **Ticks contra segundos:** en los 221 días, las barras de 1 segundo de la RTH armadas con los ticks del disco son las del `_segundos.csv`: **5.159.595 segundos comparados, 0 distintos. Días sin ticks: 0.** CVD del día = compras − ventas de `confirmacion.flow_of` en 221 de 221. 324 M de ticks leídos (1.547 archivos por hora), 0 archivos con horas desordenadas.
- **Recálculo independiente** (`tools\divergencia_recalculo.py`: no importa `divergencia.py` ni ningún módulo del proyecto; decodificador de ticks, horario de verano, CVD, U, barras, pivotes, clases y carrera propios): la lista de días rehecha desde la historia es la misma (221 = 221). Con la semilla 20261206, 36 eventos (8 principales por contrato y 4 de 1 y 15 minutos) en 31 días: **36 de 36 iguales en los 33 campos**, y los 31 días enteros **2.726 de 2.726 filas iguales** (89.958 campos; las tres variantes); segundos de los ticks iguales al `_segundos.csv` 723.874 de 723.874. Control negativo (CVD al cierre de la barra en vez del segundo del extremo): cambia la clase en 132 de 1.227 eventos, y da exactamente la columna `clase_cvd_cierre` del estudio en los 1.227. **Con `--todos`** (los 221 días, `evidencia\divergencia_recalculo_todos.txt`): **19.123 de 19.123 filas iguales** (631.059 campos; cada pivote de las tres variantes, con su CVD, su clase y su carrera), segundos de los ticks iguales al `_segundos.csv` 5.159.595 de 5.159.595; el control negativo cambia la clase en 811 de 8.476 eventos.
- **Reproducible:** otra corrida desde la caché dejó `divergencia_eventos.csv` y `divergencia_resumen.csv` idénticos byte a byte y el mismo informe. Además, antes de fijar la ficha, el decodificador del recálculo dio el mismo CVD segundo a segundo que la caché el 15/01/2026.
- **No verificado:** que la cotización asociada del histórico dé el lado correcto en la RTH de estas fechas (advertencia de CONF-v1; el CVD hereda cualquier error sistemático); que el resultado valga fuera de estos 221 días; una interrupción real a mitad de la lectura (la reanudación se apoya en un archivo por día escrito de una vez; la corrida final tomó los 221 de la caché).
- **Después de ver desenlaces no se cambió nada** del estudio (`divergencia.py` es el mismo de la hora de la ficha).
- **Comando:** `python -I -X utf8 tools\divergencia.py --historia evidencia\historia_niveles.csv [--procesos 2]` (la primera vez lee los ticks, unos 12 minutos con 2 procesos; con la caché, alrededor de 1 minuto); autoprueba `python -I -X utf8 tools\divergencia.py --self-test`; recálculo `python -I -X utf8 tools\divergencia_recalculo.py --historia evidencia\historia_niveles.csv --eventos evidencia\divergencia_eventos.csv --salida evidencia\divergencia_recalculo.txt` (unos 3 minutos; con `--todos` y `--salida evidencia\divergencia_recalculo_todos.txt`, los 221 días en unos 20 minutos).

## Prueba ciega — MNQ 06-26 (ficha fijada el 03/12/2026 10:11 ART, antes de cargar el contrato)
Pedido del usuario (03/12): "¿es posible que podamos probar más meses?". MNQ 06-26 fue el contrato principal de mediados de marzo a mediados de junio de 2026. Nunca se cargó ni se miró: es la primera prueba ciega de H2 y de E2S.

- **No cambia nada:** las mismas reglas y versiones (H2-v1, E2S-v1, gestión de BT-v1, CAND-v1), los mismos costos y los mismos programas.
- **Lectura que decide:** cada setup con plantillas 250/350, **solo en MNQ 06-26**, con la 50K empezando el primer día de ese contrato (bloque *Por contrato* de `mnq.ps1 candidatos`).

| Setup | SE CONFIRMA si en MNQ 06-26… | Si no |
|---|---|---|
| `E2S-v1` | el total es mayor que 0 **y** la 50K con H2 + E2S no se quema | Deja de cumplir la regla de CAND-v1: se apaga en el bot (*Sumar E2S* = no de fábrica) hasta tener evidencia nueva |
| `H2-v1` | el total es mayor que 0 | Deja de ser "el setup que se repite": queda en dos contratos de tres |

- **Secundario** (se informa, no decide): plan 150/250, el setup en R con su espejo, la noche (ON-v1) y los demás candidatos.
- **Muestra:** unos 60 días y cerca de 25 operaciones por setup. Aunque se confirme, cada contrato sigue con menos de 30 operaciones: el estado formal sigue NO VALIDADO, con tres contratos a favor en vez de dos.
- **Datos incompletos:** si el servidor no entrega todos los días, se evalúa con las sesiones COMPLETAS. Con menos de 30 días evaluables el resultado es "insuficiente" y no confirma ni descarta.
- **Más atrás (MNQ 03-26, de mediados de diciembre de 2025 a mediados de marzo de 2026):** misma ficha y mismo criterio, si el servidor todavía tiene los ticks.

**Primer vistazo, parcial (03/12, 10:24 ART): el bot en un gráfico de MNQ JUN26.** El usuario cargó el bot (no `MNQHistoria`) en un gráfico de ese contrato, con datos del 31/05 al 18/06. Mismas reglas, sin cambios.
- Días válidos (el contrato fue el principal hasta el 11/06): 02/06 a 11/06, **8 días**. H2: +30, +70, −265 y −257,50 = **−422,50**. E2S: +15 y −253 = **−238** (el 11/06, sin plantilla). Total **−660,50** en 6 operaciones.
- **Estado: insuficiente** (menos de 30 días evaluables). No confirma ni descarta. Es un dato en contra que queda anotado.
- El E2S del bot coincide con `candidatos.py` sobre los ticks del disco en los 12 días que recorrió (6 con evento).
- La lectura que decide sigue siendo la del contrato entero con `MNQHistoria` y `mnq.ps1 candidatos`.

**Primera carga con `MNQHistoria` (03/12, 11:04 a 11:09 ART): incompleta por el hueco de NinjaTrader.** Captura `20261203T140430Z_MNQ_JUN26_a32ad401`: 64 días pedidos (16/03 al 11/06), 42 con datos, 22 vacíos, 0 errores, 64,7 M operaciones. Del 16/03 al 29/05 llegó cada semana el lunes y el martes, el miércoles cortado y el jueves y el viernes vacíos (el *Hueco de NinjaTrader* descripto en *MNQHistoria*); del 01/06 al 11/06 está completo porque esos días ya estaban en el disco. Con eso quedarían unos 17 días evaluables, casi todos martes: **no se procesó**. Falta bajar los ticks con *Datos históricos → Descargar* y repetir la carga.

**RESULTADO (03/12/2026, 11:45 ART).** Segunda carga, completa: captura `20261203T141912Z_MNQ_JUN26_bc18dad9`, 64 días, ninguno vacío, 119,9 M operaciones. Historia: 171 sesiones RTH completas (16/03 al 25/11), segundos verificados en las 171. MNQ 06-26 aporta **58 días evaluables, del 17/03 al 11/06**. `evidencia\candidatos_resultados.txt`, bloque *Por contrato*.

| Setup | MNQ 06-26 solo, plantillas 250/350 | Veredicto por la ficha |
|---|---|---|
| `H2-v1` | 18 operaciones, **−655** (con 150/250: −87) | **NO SE CONFIRMA** |
| `E2S-v1` | 25 operaciones, ganan 18 (72 %), **+932** (con 150/250: +350,50). La 50K con H2 + E2S: **quemada el día 32** con la regla de la ficha | **NO SE CONFIRMA por la letra** (falla la segunda condición), con la salvedad de abajo |

- **La salvedad de E2S.** La quema del día 32 (04/05) es por **USD 8,50** y sale de la regla conservadora de la ficha: lo peor del día = suma de lo peor de cada operación, como si hubieran estado abiertas a la vez. Ese día E2S operó de 10:39 a 10:53 (+45) y H2 de 14:03 a 14:08 (+110): separadas por más de tres horas, y las dos ganaron. Con el **orden real** de las operaciones la cuenta no se quema y termina el contrato en 50.277 (+277). En los 162 días hay 28 con las dos operaciones y solo 1 (10/08) con las dos abiertas a la vez. Esa lectura se agregó a `candidatos.py` **después** de ver el resultado y figura entre corchetes: no reemplaza a la de la ficha.
- **E2S a nivel setup no mostró ventaja en este contrato:** −0,02 R, 13 de 26 (50 %), igual que su espejo. El 63 % del estudio E2 no apareció. Lo que ganó con plantillas vino de la gestión: 13 stops movidos con ganancia chica, 5 objetivos y 7 stops.
- **Por mes en MNQ 06-26** (H2 / E2S): marzo +927,50 / +408; abril −785 / −692; mayo −375 / +1.707; junio −422,50 / −491.
- **Los tres contratos juntos (162 días, 17/03 al 25/11), plantillas 250/350:**

| | Operaciones | Total | 50K desde el primer día | Pasa en 60 / 120 / 250 / 500 días | Quema en 500 días |
|---|---|---|---|---|---|
| H2 solo | 51 | **+265** | **quemada el día 85** | <1 % / 4 % / 17 % / 30 % | 64 % |
| E2S solo | 68 | +4.732 | pasa el día 91 | 19 % / 68 % / 95 % / 96 % | 4 % |
| H2 + E2S | 119 | +4.997 | quemada el día 32 (ficha); pasa el día 117 (orden real) | 31 % / 69 % / 81 % / 82 % | 18 % |

- Con el plan 150/250: H2 +1.038, sin terminar; E2S +2.811,50, sin terminar; H2 + E2S +3.849,50, pasa el día 123 (igual con las dos lecturas).
- **Secundario:** la noche rechaza el 46 % (78 de 170; MNQ 06-26, 42 %) y operarla en contra pierde en los tres contratos (MNQ 06-26, −2.789,50). E1S sigue sin entrar en las plantillas (1 operación de 152).

**Consecuencias.**
- **H2 deja de ser "el setup que se repite":** ganó en un contrato (SEP +920), empató en otro (DEC 0) y perdió en el ciego (JUN −655). Solo, quema la 50K. Es el único setup para el que el bot tiene órdenes.
- **E2S ganó con plantillas en los tres contratos**, pero su ventaja propia no se repitió en el ciego y la condición de la cuenta combinada falla por la letra. Por la ficha corresponde apagarlo en el bot de fábrica; como la falla sale de una regla conservadora que ese día no describe lo que pasó, **la decisión queda para el usuario**. El bot no cambió.
- Todo sigue NO VALIDADO (menos de 30 operaciones por contrato).

**Cómo cargarlo** (lo hace el usuario; ver *MNQHistoria* más abajo):
1. Conectado a la conexión de siempre (no a Playback).
2. *Herramientas → Datos históricos → Descargar*: instrumento MNQ 06-26, tipo **Tick**, **Last**, del 01/03/2026 al 15/06/2026. Evita el hueco de los miércoles.
3. Gráfico nuevo de **MNQ 06-26** → indicador `MNQHistoria` → *Iniciar la carga* = sí. Con *Días hacia atrás* = 0 carga desde que el contrato pasó a ser el principal hasta su último día como principal.
4. Esperar a que el panel diga **LISTO** y quitar el indicador.
5. `mnq.ps1 historia`, `mnq.ps1 pase` y `mnq.ps1 candidatos`.

## Prueba ciega — MNQ 03-26 (ficha fijada el 04/12/2026 10:46 ART, antes de cargar el contrato en la historia)
Pedido del usuario (04/12): «ya tenemos el MNQ 03-26». Es el contrato principal de mediados de diciembre de 2025 a mediados de marzo de 2026, anterior a los tres ya vistos. Los ticks están en el disco de NinjaTrader (11/12/2025 al 20/03/2026, 1.601 archivos), pero **nunca se cargó en `historia_niveles.csv` ni se miró un solo resultado**: es la segunda prueba ciega y la primera con los dos setups, el bot y las dos plantillas de cuenta ya fijados.

- **No cambia nada:** mismas reglas y versiones (`H2-v1`, `E2S-v1`, gestión de BT-v1 con stop móvil al 50 %, CAND-v1), mismos costos (comisión supuesta USD 1,00 por MNQ) y mismos programas. **No se prueban variantes** (ni 60 %/70 %, ni otro stop, ni otra cantidad): cambiar algo después de ver el resultado es sobreajuste.
- **Lectura que decide, solo en MNQ 03-26, con el plan 250/350** (bloque *Por contrato* de `mnq.ps1 candidatos`):

| Setup | SE CONFIRMA si en MNQ 03-26… | Si no |
|---|---|---|
| `E2S-v1` (el que opera el bot de fábrica en sus cuentas) | el total es mayor que 0 **y** la 50K con solo E2S, empezando el primer día de ese contrato, no se quema | Queda ganando en 3 de 4 contratos; **no se toca el bot**, se avisa al usuario y decide él (prioridad: no quemar) |
| `H2-v1` | el total es mayor que 0 | Queda ganando en 1 de 4 contratos (SEP +920; DEC 0; JUN −655): se confirma que no es un setup para operar |

- **Segunda lectura para E2S con el plan de las 25K (125/175)**, mismo criterio (total mayor que 0 y no quemar). Informa; no cambia el bot.
- **Cuenta:** en ambos planes se informa la 50K y la 25K empezando en cada día del contrato (pasa / quema / sin terminar) y la peor racha de pérdidas seguidas como porcentaje del MLL. Referencia de los 162 días ya vistos: 50K peor racha −768 (38 % del MLL); 25K −634 (63 %).
- **Secundario (se informa, no decide):** plan 150/250; stop móvil 60 % y 70 % de las mismas operaciones (ya descartado el 70 %: solo se mira si el sentido se repite, sin cambiar nada); el setup en R con su espejo; la noche (ON-v1); E1S y los demás candidatos.
- **Qué NO se decide con este contrato:** el bot, las plantillas de NinjaTrader y los candados de cuenta no cambian cualquiera sea el resultado. Habilitar una cuenta real sigue siendo decisión del usuario.
- **Muestra:** unos 60 días y 20 a 30 operaciones por setup. Aunque se confirme, el estado formal sigue NO VALIDADO (menos de 30 operaciones por contrato).
- **Datos incompletos:** si faltan días, se evalúa con las sesiones COMPLETAS. Con menos de 30 días evaluables el resultado es «insuficiente» y no confirma ni descarta. El contrato como principal termina antes del rollover: los días posteriores no son evaluables.
- **Cómo se carga** (lo hace el usuario; ver *MNQHistoria*): conectado a la conexión de siempre (no a Playback), gráfico nuevo de **MNQ 03-26** → indicador `MNQHistoria` → *Iniciar la carga* = sí, *Días hacia atrás* = 0; esperar **LISTO**, quitarlo, y correr `mnq.ps1 historia`, `mnq.ps1 pase` y `mnq.ps1 candidatos`.

**RESULTADO de la prueba ciega MNQ 03-26 (04/12/2026, 12:50 ART).** Capturas `20261204T135510Z_MNQ_MAR26_fffa5bf5` (cargada 10:55 a 11:01). Historia: 231 sesiones RTH completas (15/12/2025 al 25/11/2026), segundos verificados en las 231. MNQ 03-26 aporta **55 días evaluables, del 16/12/2025 al 13/03/2026**. Salidas: `evidencia\candidatos_resultados.txt` (bloque *Por contrato*) y cálculos sueltos `cuentas_v1.py` / `t70_v1.py` (fuera del repo) sobre los 217 días. NO VALIDADO.

| Setup | MNQ 03-26 solo, 250/350 | Veredicto por la ficha |
|---|---|---|
| `E2S-v1` | 36 operaciones, **−803,50** (con 150/250: −1.024,50). La 50K con solo E2S no se quema: termina el contrato en 49.196,50 | **NO SE CONFIRMA** (el total es menor que 0). Por la ficha no se toca el bot: la decisión es del usuario |
| `H2-v1` | 19 operaciones, **+970** (con 150/250: +486) | **SE CONFIRMA** (total mayor que 0) |

- **Los cuatro contratos juntos (217 días, 16/12/2025 al 25/11/2026), 250/350:** E2S +3.928,50 en 104 operaciones (DEC +2.575 / JUN +932 / **MAR −803,50** / SEP +1.225): gana en 3 de 4. H2 +1.235 en 70 operaciones (DEC 0 / JUN −655 / MAR +970 / SEP +920): gana en 2, empata 1, pierde 1.
- **50K 250/350 con E2S (la configuración del bot):** empezando en cada uno de los 217 días, **pasa 132 / quema 0 / sin terminar 85**. Desde el día 1 pasa el día 180. Peor racha: 4 pérdidas seguidas, −773 (39 % del MLL). Con la protección del bot: pasa 109 / quema 0 / frenada 23. DLL tocada 0 veces.
- **25K 125/175 con E2S: cambió el panorama.** Total **+441** en 104 operaciones (DEC +984,50 / JUN −204 / **MAR −1.015,50** / SEP +676): pierde en 2 de 4. Empezando en cada uno de los 217 días: **pasa 83 / quema 46 / sin terminar 88**; desde el día 1 se quema el día 53 (con los 162 días de antes no se quemaba nunca: 0 de 162). **Con la protección del bot: quema 0, pero 46 quedan «frenada»** (la protección evita la quema, y la cuenta queda parada sin poder abrir). Peor racha 5 pérdidas, −637 (64 % del MLL).
- **Cuenta cerca del límite (50K, saldo 49.971, MLL 48.997), 250/350:** sin protección pasa 87 / **quema 50** / sin terminar 80 (con los 162 días: 75 / 7); **con protección: pasa 69 / quema 0 / frenada 78**. Con 150/250: sin protección pasa 8 / quema 36; con protección pasa 8 / quema 0 / frenada 42.
- **Stop móvil (lectura secundaria, sin cambiar nada), 50K, 217 días:** T50 +3.928,50, quema 0, peor racha −773 (39 %). T60 +4.191,50, **quema 42**. T70 +4.237, **quema 52**, peor racha −1.269,50 (63 %). Stop fijo +6.008,50, **quema 70**, peor racha −2.042 (102 %). En MAR todos pierden (T50 −803,50 / T60 −262 / T70 −439 / fijo −154,50). **Solo el 50 % no quema ninguna ventana**: la conclusión de T70-v1 se mantiene.
- **Noche (ONR-v1), secundario:** MAR +2.976 (pasa el día 52), pero DEC −404 / JUN −2.789,50 / SEP −1.067: sigue sin servir como candidato (regla: ganar en todos los contratos).
- **Regla de CAND-v1 («ganar en TODOS los contratos»):** E2S ya no la cumple en ninguno de los dos planes (MAR negativo). Antes la cumplía en tres de tres; ahora gana en tres de cuatro.

**Consecuencias.**
- **Nada cambia en el bot, las plantillas ni los candados** (lo dice la ficha). Si el usuario quiere apagar E2S o sacarlo de alguna cuenta, es decisión suya.
- **E2S en la 50K sigue sin quemar en ninguno de los 217 inicios**; el motivo para mirarla con cuidado es que ganó en 3 de 4 contratos, con la ventaja propia del setup (R) ya en duda desde 06-26.
- **E2S en la 25K deja de tener evidencia a favor:** +441 en total, negativo en 2 de 4 contratos, quema 46 de 217 inicios si no estuviera la protección. Con la protección no se quema, pero queda frenada en 46: son cuentas que se estancan sin poder abrir.
- **H2 se confirma en este contrato**, pero el bot lo trae en Observar y no abre órdenes con H2.

## Aceptación a mercado — `ACE-v1`: ¿y si H2 entra cuando se confirma la aceptación, sin esperar la vuelta al borde? (ficha fijada el 03/12/2026 20:18 ART, antes de correrla)

**Por qué.** El usuario vio en Playback (01/12) que la orden límite de H2 no se ejecuta y pidió un ajuste: «casi el 60 % de las que se van a favor las estamos perdiendo». En los 162 días H2 tuvo aceptación 149 veces y la orden límite se ejecutó 51; 98 quedaron `sin_retroceso_al_borde`. Que la orden no se ejecute **no** dice que el precio se haya ido a favor: eso es lo que hay que medir.

**Lo que ya se sabía al fijar la ficha (para que quede a la vista):** la cuenta 51 / 98, y dos días que están FUERA de los 162 de la historia: el 01/12 (después de la aceptación el precio bajó hasta 27154,25 y recién después subió a 27592,75) y el 03/12 (mínimo posterior 27542,00, después 27793,00). No se vio ningún resultado de esta regla sobre los 162 días.

**Reglas (sin parámetros nuevos: la aceptación es la de H2-v1; 2U y 60 minutos son los de E2 / E2S).**
- Días: los evaluables de BT-v1 (`backtest_dias.csv`).
- Evento: la **primera aceptación del día** de H2-v1, arriba o abajo (episodio y 7 barras de 5 min seguidas cerrando fuera del área de valor de ayer; la barra termina a las 15:30 ET o antes).
- **`H2M-v1`**: a mercado y a favor, en el primer precio posterior al cierre de esa barra (apertura del primer segundo con operaciones, dentro del minuto siguiente), con 1 tick de deslizamiento. Stop propio = entrada − 2U; objetivo propio = entrada + 2U; 60 minutos (después sale al cierre con deslizamiento). Una por día. En el segundo de la entrada solo se mira el stop.

**Lecturas.**
0. Estudio descriptivo: desde la entrada hasta las 15:55, recorrido máximo a favor y en contra (en U y en puntos) y qué se toca primero, +2U o −2U. Separado según si la orden límite de H2 se ejecutó o no ese día, y por contrato. Distancia de la entrada al borde del valor.
1. Setup en R (stop, objetivo y tiempo propios), por contrato, con el espejo como control.
2. Plantillas, gestión de BT-v1 sin cambios (250/350 y 150/250; la de más contratos cuyo stop cubre 2U; stop móvil al 50 %; salida 15:55).
3. Cuenta 50K desde el primer día y Monte Carlo de PASE-v1: H2M solo y **E2S + H2M** (suma del día; lo peor = suma de lo peor de cada operación; el orden real entre corchetes), al lado de H2 solo y E2S + H2.
4. Por contrato.

**Regla (fijada antes de correr).** H2M pasa al bot en modo Observar, en lugar de la orden límite de H2, si con plantillas 250/350 **gana en los tres contratos** y la 50K con **E2S + H2M no se quema** desde el primer día (regla conservadora). Si cumple, decide un contrato no visto (MNQ 03-26) con esta misma ficha. Con menos de 30 operaciones en algún contrato sigue NO VALIDADO. No se prueban variantes (otra distancia de stop, otra cantidad de barras, filtros): cambiar algo después de ver el resultado es sobreajuste.

Comando: `mnq.ps1 aceptacion` (herramienta `tools\aceptacion.py`; archivos `evidencia\aceptacion_*.txt/csv`).

**RESULTADO (03/12/2026, 20:22 ART; 162 días, 149 aceptaciones, 149 señales): NO CUMPLE. H2M no pasa al bot.**

| | Todos | DEC | JUN | SEP |
|---|---|---|---|---|
| Setup en R (propio) | 149 señales, 46 % ganan, **−0,09 R** (espejo +0,08) | 46, +0,21 R | 54, −0,15 R | 49, −0,31 R |
| Plantillas 250/350 | 144 oper., **−507,50** | 42, +2.761,50 | 53, −616,50 | 49, −2.652,50 |
| Plantillas 150/250 | 146 oper., −683,00 | 44, +2.411,50 | 53, −1.520,50 | 49, −1.574,00 |

- **Regla:** gana solo en DEC (el contrato que el usuario estaba mirando) y pierde en JUN y SEP; la 50K con E2S + H2M se quema el día 59 (E2S solo pasa el día 91). H2M solo se quema el día 52. Sumarlo a E2S baja el total de +4.732 a +4.224,50 y sube la quema a 500 días del 4 % al 44 %.
- **Estudio — lo que tenía de cierto la observación del usuario:** en los 98 días en que la límite de H2 no se ejecutó, el precio recorrió a favor una mediana de **171 pts** hasta las 15:55 (p25 91, p75 291) y en contra una mediana de 62 pts. **Lo que no:** eso no es «seguro». En la carrera de 60 minutos esos mismos días tocaron primero −2U en 51 de 98 (52 %) y +2U en 47 (48 %): el movimiento grande existe, pero antes el precio suele sacudir más que 2U (mediana 29 pts). Y al entrar no se sabe si el día va a ser de los 98 o de los 51 en que el precio vuelve (ahí en contra la mediana es 204 pts).
- **No se prueban variantes** (stop más ancho, menos contratos, filtros por distancia al borde): elegirlas con estos números sería ajuste. Cualquier idea nueva necesita su ficha antes y un contrato no visto. La orden límite de H2 queda como está; E2S sigue siendo el único candidato que ganó en los tres contratos.
- Hecho de paso: `setups.h2_day` y `setups.evaluate` informan la aceptación en una lista opcional (`accepted`), sin cambiar el resultado de H2 (autoprueba de `setups.py` 10 de 10; `aceptacion.py` 17 de 17; control `[3y]` en `probar`).

## El hito: un backtest que se entiende en la gráfica
Objetivo fijado por el usuario el 28/11: ver sobre las velas dónde entra cada regla (compra o venta), dónde quedan el stop y el objetivo, y cómo terminó, para ganar criterio sobre las entradas. Son dos indicadores, sin órdenes ni cuentas.

**`MNQHistoria` — carga la historia sola.** Reemplaza los bloques manuales con Tick Replay.
- **Cómo carga:** le pide a NinjaTrader las operaciones de a un día por vez (`BarsRequest`, serie de 1 tick, sin empalmar contratos) y las pasa por el mismo núcleo que `MNQDataProbe`. En memoria hay un día, no todo el período.
- **Qué escribe:** una captura normal en `evidencia\` con `_minutos.csv`, `_niveles_nt.csv` y, desde la 0.2.0, `_segundos.csv` (barras de 1 segundo, solo RTH). `historia` la verifica como a cualquier otra. Para tener segundos de fechas ya cargadas: una vez con *Volver a cargar todo* = sí.
- **Control:** saltea las fechas que la historia ya tiene completas, pero siempre repite las 3 más recientes. Así `historia` compara esta carga con las capturas anteriores.
- **Uso:**
  1. Conectado a Tradovate (no a Playback), agregarlo a un gráfico de MNQ 12-26.
  2. En sus propiedades, *Iniciar la carga* = sí. Por defecto va desde el inicio del contrato (14/09) hasta hoy.
  3. Esperar a que el panel diga **LISTO** y quitar el indicador. Si se lo deja con *Iniciar la carga* = sí, cada F5 vuelve a empezar la carga; si se lo quita antes de LISTO, el día en curso queda INCOMPLETO.
  4. Ejecutar `mnq.ps1 historia`, `faseb`, `volumen` y `backtest`.
- **Hueco de NinjaTrader (visto el 28/11):** pedidos de a uno, NT solo baja un tramo si el primer día del pedido no tiene ningún archivo en disco. Guarda los ticks en archivos de una hora, nombrados por la hora en que terminan. La última hora del martes queda con fecha del miércoles a las 00, y desde ahí NT da el miércoles por bajado. Resultado: todas las semanas el miércoles llega cortado y el jueves y el viernes vacíos. Lo que llega está bien (las fechas de control coinciden); solo falta. **Solución:** antes de `MNQHistoria`, bajar todo con *Datos históricos → Descargar* (Tick, Last), que pide cada día sin mirar el disco.

**`MNQBacktest` — las operaciones del backtest sobre las velas.** No calcula nada: lee `backtest_grafica.csv`, `backtest_resumen.csv` e `historia_niveles.csv`, y se actualiza solo cuando esos archivos cambian.

| En la gráfica | Significa |
|---|---|
| Flecha azul hacia arriba / naranja hacia abajo | Entrada de compra / de venta |
| Rojo punteado | Stop inicial de la plantilla elegida |
| Verde punteado | Objetivo de la plantilla |
| Línea verde o roja con un cuadrado al final | Recorrido hasta la salida: ganó o perdió |
| Etiqueta | Setup, lado, precio, plantilla, resultado en USD y motivo de la salida |
| Azul punteado y magenta | VAH, VAL y POC del día anterior, sobre cada sesión |
| Panel | Una línea por setup (señales, operadas, ganadoras, total y resultado de la evaluación) y las operaciones del día mostrado |

- **Uso:** gráfico de 1 minuto de MNQ con muchos *Días a cargar* (60 o más). No usa ticks, así que carga rápido. Se elige la cuenta (50K o 25K) y qué setups mostrar.
- **Límite:** muestra el stop inicial de la plantilla; el movimiento del stop a favor se ve solo en el resultado ("stop movido a favor").

## Estudios AMT — `EST-v1` (reglas fijadas el 28/11 antes de mirar resultados)
`tools\estudios.py`, `mnq.ps1 estudios`. Miden qué pasa después de romper niveles clave, con barras de 1 segundo (casi sin casos ambiguos). Se miden en MNQ 12-26 y **se confirman en MNQ 09-26**, el contrato que no se usó para pensarlos. Las divisiones por contexto son exploratorias.

| Estudio | Evento | Carrera (sin ventaja ≈ 50 %) |
|---|---|---|
| E1 Ruptura del rango inicial | Primer segundo desde las 10:30 que supera por 1 tick el máximo o el mínimo RTH de 09:30–10:30 (uno por día) | SIGUE si llega a 1,5 × IB (borde roto + medio IB) antes de volver a la mitad del IB; FALLA al revés; hasta las 15:55 |
| E2 Ruptura del máximo o mínimo de ayer (RTH, mismo contrato) | Primer segundo RTH antes de las 15:30 que lo supera por 1 tick; cada lado por separado; si la RTH abre ya afuera, ese lado no cuenta | SIGUE si avanza 2U más allá del nivel antes de volver 2U adentro; 60 minutos; U = rango mediano de 1 minuto de ayer |

- **Contextos:**
  - Apertura respecto del valor de ayer: a favor, en contra o desde adentro.
  - IB angosto o ancho, contra la mediana de las 10 sesiones anteriores.
  - Para E2: ruptura durante el IB o después.
- **Ambigüedad:** si el segundo de la ruptura también toca la vuelta, el caso es AMBIGUO.
- **Señal:** un resultado se considera distinto del azar solo con 30 casos o más y un IC 95 % que no incluya el 50 %, en los dos contratos.

**Resultado con los dos contratos** (29/11; 110 sesiones con segundos: MNQ 12-26, donde se pensaron, y MNQ 09-26, que no se había mirado):

| | MNQ 12-26 | MNQ 09-26 (fuera de muestra) | Juntos | Estado |
|---|---|---|---|---|
| E1 ruptura del IB → 1,5 × IB | 63 % (26/41) | **46 %** (16/35, IC 30–62 %) | 55 % (42/76) | **NO VALIDADO: no se repitió** |
| E2 máximo/mínimo de ayer → +2U | 59 % (13/22) | **67 %** (16/24, IC 47–82 %) | 63 % (29/46, IC 49–75 %) | NO VALIDADO: se repite, pero hay menos de 30 casos por contrato |

- **E1:** el 63 % de diciembre fue suerte de la muestra; en septiembre quedó por debajo del 50 %.
- **E2:** sigue más de lo que falla en los dos contratos. Es el único estudio que se sostiene, pero todavía con pocos casos.
- Las divisiones por contexto (por ejemplo, E2 con apertura arriba del valor: 13 de 16) quedan en `estudios_resultados.txt`. Con tan pocos casos son solo ideas para mirar.

**En la gráfica (`MNQMapa` 0.2.0, grupo "4. Estudios"):**
- E1: desde las 10:30, la mitad del IB y las extensiones de 1,5 × IB, en turquesa punteado. **Reemplazado en la 0.3.1 por E1-v2** (objetivo y stop A; ver *E1-v2*).
- E2: el máximo de ayer en rojo y el mínimo en verde, punteados.
- Un renglón del panel con el estado de hoy (IB roto o no; máximo o mínimo de ayer roto, intacto o con apertura afuera) y el porcentaje histórico con su estado de validación, leído de `evidencia\estudios_resumen.csv`.
- Es contexto medido, no una señal.

## E1-v2 — ¿qué nivel se toca primero después de la ruptura? (ficha congelada el 29/11/2026)
`tools\e1.py`, `mnq.ps1 e1 [-Periodo DEC|SEP]`. Es un estudio de **niveles tocados**: no simula la ATM. No hay órdenes, ejecuciones, deslizamiento, cantidad, comisión ni stop móvil. "Tocar" un nivel es que haya una operación en ese precio o más allá.

**De dónde salió el 63 % de "diciembre" (E1-v1, `tools\estudios.py`)**:
- **Conjunto:** "diciembre" es el **contrato MNQ 12-26**, no el mes. Son sus 53 sesiones RTH COMPLETAS con barras de 1 segundo, del **14/09 al 25/11/2026**. Quedan afuera el 26/11 y el 27/11 (ESPECIAL).
- **Eventos:** 48 rupturas; 5 días sin ruptura.
- **Resultado:** SIGUE 26, FALLA 15, NINGUNO 7, AMBIGUO 0. **63 % = 26 / (26 + 15)**; NINGUNO no entra en el denominador.
- **Control:** E1-v2 con el stop C reproduce los 48 eventos uno por uno: misma hora de ruptura, mismo resultado y misma hora de cierre.

**Ficha:**

| Ítem | Regla |
|---|---|
| IB | Máximo (IBH) y mínimo (IBL) RTH de 09:30:00 a 10:29:59 ET: las columnas ibh e ibl de la historia, el mismo cálculo de NinjaTrader. R = IBH − IBL, en ticks. |
| Ruptura válida | El **primer** segundo desde las 10:30:00 y antes de las 15:55:00 con máximo ≥ IBH + 1 tick o mínimo ≤ IBL − 1 tick. |
| Ruptura de los dos lados en el mismo segundo | Con operaciones tick por tick, cuenta el lado que rompió primero. Sin ellas, el día queda afuera como `ruptura_ambigua`. |
| Rupturas repetidas | Una por día. Volver adentro y romper otra vez, o romper el otro lado, no es un evento nuevo; queda anotado `rompe_otro_lado`. |
| Desde cuándo se mide | Desde el segundo de la ruptura, incluido. |
| Corte | 15:55:00 ET; el último segundo medido es 15:54:59. |
| Objetivo "1,5 × IB" (borde roto + medio IB) | Arriba: T = IBH + techo(0,5·R). Abajo: T = IBL − techo(0,5·R). |
| Stop (referencia: el borde **roto**, hacia adentro) | **A** 60 % desde el borde roto: S = IBH − techo(0,6·R) / IBL + techo(0,6·R). **B** 60 % desde el borde opuesto (= 40 % desde el roto): S = IBH − techo(0,4·R) / IBL + techo(0,4·R). **C** mitad del IB, como E1-v1: S = IBH − techo(0,5·R) / IBL + techo(0,5·R). techo() redondea hacia arriba al tick entero. |
| Categoría (una por ruptura) | OBJETIVO_PRIMERO, STOP_PRIMERO, NINGUNO (ninguno antes del corte) o AMBIGUO. |
| Orden dentro de un segundo | En el segundo de la ruptura, el objetivo cuenta: está más allá del borde, así que vino después. Si ese segundo toca el stop, o cualquier segundo toca los dos niveles, se usan las operaciones tick por tick ordenadas. Solo existen del 23 al 27/11 (Tick Replay y vivo). Sin ellas, AMBIGUO. |
| Períodos | DEC = sesiones COMPLETAS de MNQ 12-26; SEP = las de MNQ 09-26. El programa comprueba que no compartan sesiones y lista aparte los días hábiles sin sesión válida. |

**Ejemplos reales** (MNQ 12-26):
- **Alcista, 14/09:** IB 29.167,50–29.379,00 (R = 846 ticks).
  - Ruptura a las 11:27:09.
  - Objetivo 29.484,75 (IBH + 423 ticks).
  - Stop A 29.252,00 (−508), B 29.294,25 (−339), C 29.273,25 (−423).
  - Objetivo primero a las 11:40:36 con las tres opciones.
- **Bajista, 15/09:** IB 29.302,25–29.452,75 (R = 602 ticks).
  - Ruptura a las 10:34:18.
  - Objetivo 29.227,00 (IBL − 301).
  - Stop A 29.392,75 (+362), B 29.362,50 (+241), C 29.377,50 (+301).
  - Objetivo primero a las 10:51:58.

**Resultado DEC (MNQ 12-26, 53 sesiones, 48 rupturas: 25 arriba y 23 abajo; 0 ambiguas; 0 resueltas con ticks):**

| Stop | Objetivo primero | Stop primero | Ninguno | Objetivo / resueltas | Sin ventaja (paseo al azar) |
|---|---|---|---|---|---|
| A (60 % desde el roto) | 26 | 12 | 10 | **26/38 = 68 %** (IC 53–81 %) | 0,6 / 1,1 = 55 % |
| B (40 % desde el roto) | 26 | 17 | 5 | **26/43 = 60 %** (IC 46–74 %) | 0,4 / 0,9 = 44 % |
| C (mitad, E1-v1) | 26 | 15 | 7 | **26/41 = 63 %** (IC 48–76 %) | 50 % |

- **"Sin ventaja":** con el stop más lejos que el objetivo, tocar primero el objetivo es más probable aunque el precio se mueva al azar. Por eso cada opción se compara con su propia referencia, no con el 50 %. En DEC, las tres quedan entre 13 y 16 puntos por encima de la suya.
- **Decisión:** el 29/11 (~20:35 ART), después de ver diciembre y antes de correr septiembre, el usuario eligió **A** (60 % desde el borde roto). Quedó registrada en `SEP_STOP` de `tools\e1.py`; cualquier cambio posterior es una versión nueva.
- **Aviso:** MNQ 09-26 ya se había cargado y usado el 29/11 para E1-v1 (46 %, 16/35). La prueba de E1-v2 en septiembre no es ciega del todo: se conocía cómo le fue a la versión anterior.

**Resultado SEP (MNQ 09-26, del 12/06 al 11/09; stop A; 57 sesiones; 0 sesiones compartidas con DEC):**
- **Afuera:** 9 días hábiles. Sin sesión RTH: 16, 17, 18, 24, 25 y 26/06. ESPECIAL: 19/06, 03/07 y 07/09.
- **Rupturas:** 52 (29 arriba, 23 abajo).

| Período | Rupturas | Objetivo primero | Stop primero | Ninguno | Ambiguo | Objetivo / resueltas | Referencia sin ventaja |
|---|---|---|---|---|---|---|---|
| DEC (MNQ 12-26) | 48 | 26 (54 %) | 12 (25 %) | 10 (21 %) | 0 | **26/38 = 68 %** (IC 53–81 %) | 55 % |
| SEP (MNQ 09-26) | 52 | 18 (35 %) | 10 (19 %) | 24 (46 %) | 0 | **18/28 = 64 %** (IC 46–79 %) | 55 % |

- **Lectura principal (todas las rupturas, corte 15:55 ET):** 100 rupturas · objetivo primero 44 · stop A primero 22 · sin resolver 34 · ambiguas 0 · **NO VALIDADO**. Es la que muestra la gráfica.
- **Entre las resueltas:** 44 de 66 rupturas resueltas = 67 %.
- **Sobre la "referencia sin ventaja" de 55 % (corrección del 30/11):** ese cálculo supone esperar hasta que el precio toque una de las dos barreras. El estudio corta a las 15:55, así que no es la referencia correcta y se retiró de la gráfica.
  - No calculé una referencia con el corte.
  - El estado no cambia: SEP tiene 28 resueltas (menos de 30), así que queda NO VALIDADO con cualquier referencia.
  - `e1.py` sigue usando 55 % para la regla de validación congelada.
- **En septiembre, casi la mitad de las rupturas (46 %) no tocó ningún nivel hasta las 15:55.** Sobre el total de rupturas, el objetivo primero bajó del 54 % al 35 %.

**Rupturas sin resolver** (descriptivo; la ficha no cambia; `evidencia\e1v2_<período>_sin_resolver.csv`). Por ruptura:
- hora;
- tiempo hasta las 15:55 **al segundo** (`segundos_hasta_1555`, `tiempo_hasta_1555`);
- máxima excursión a favor y en contra desde el borde roto, en unidades de IB y **en ticks** (`a_favor_ticks`, `en_contra_ticks`), con el objetivo a 0,5 IB y el stop A a 0,6 IB;
- dónde quedó a las 15:54.

| SEP (24) | Rupturas (hora; tiempo hasta el corte) | A favor (IB) | En contra (IB) |
|---|---|---|---|
| Menos de 1 h | 2: 15:00:54 (0:54:06) y 15:50:01 (0:04:59) | 0,20 y 0,11 | 0,30 y 0,10 |
| 1 a 3 h | 2: 13:06:34 (2:48:26) y 14:45:50 (1:09:10) | 0,20 y 0,09 | 0,12 y 0,32 |
| 3 h o más | **20**, rompieron entre 10:30:02 y 12:25:25 (de 3:29:35 a 5:24:58) | mediana 0,30, máx 0,50 | mediana 0,47, máx 0,59 |

- **Correcciones del 30/11:**
  - el 11/08 (12:25:25) tuvo 3 h 29 min 35 s, no "210 min";
  - con al menos 3 h son **20**; con al menos 3 h 30 min, **19**.
- **A favor ≤ 0,30 IB y en contra ≥ 0,47 IB a la vez** (contado con ticks, sin redondeo): **7 de 20**. Son el 30/07, 06/08, 07/08, 12/08, 18/08, 21/08 y 02/09.
  - La tabla anterior sugería 8 porque mostraba las medianas por separado.
  - Quedan afuera el 22/07 (en contra 367/782 = 0,469) y el 25/08 (a favor 0,308).
- **No fueron rupturas tardías:** 20 de las 24 tuvieron 3 horas o más. Las medianas (superiores, valor 11.º de 20) son 0,30 a favor y 0,47 en contra.
- **Las que más se acercaron:**
  - 11/08: a 1 punto del objetivo;
  - 07/08: a 1,75 puntos del stop A;
  - 27/08 y 12/08: a 7,5–8,5 puntos del stop A.
- **DEC, stop A (10 sin resolver):**
  - 8 tuvieron 3 horas o más (a favor: mediana 0,26 IB; en contra: mediana 0,46 IB); 7 de ellas, al menos 3 h 30 min;
  - 2 tuvieron entre 1 y 3 horas;
  - a favor ≤ 0,30 y en contra ≥ 0,47 a la vez: 3 de 8 (06/11, 10/11 y 13/11).

**En la gráfica (`MNQMapa` 0.3.1, 29/11), alineada con E1-v2:**
- **Antes de la ruptura** (con el IB cerrado a las 10:30):
  - los dos objetivos (borde ± techo(0,5 R)) en turquesa;
  - en el panel, el stop A que correspondería a cada lado.
- **Después de la primera ruptura:** el objetivo y el **stop A** del lado roto (naranja), con la hora al segundo y qué se tocó primero; mientras sigue abierta, las excursiones en IB.
- **La mitad del IB ya no se dibuja.** Solo era la vuelta de E1-v1 y no cumple otra función en el mapa.
- **Desde la 0.3.3 (30/11):**
  - las líneas se rotulan **"Objetivo teórico de E1-v2"** y **"Stop A teórico de E1-v2"**: son niveles del estudio, no el stop activo de la ATM;
  - el renglón "Estudios" (panel *Completo*) muestra los conteos de `evidencia\e1v2_resumen.csv`: *"E1-v2 · Corte 15:55 ET · 100 rupturas · Objetivo primero 44 · Stop A primero 22 · Sin resolver 34 · NO VALIDADO"*, sin porcentaje ni referencia de 55 %. Lo comprueba `mnq.ps1 e1` con el resumen real;
  - en *Compacto* queda solo el estado de hoy ("E1 ARRIBA 10:30:14 → …").
- **Contrastes (`tools\E1MapCheck.cs`):**
  - 19 pruebas internas en `probar`;
  - `mnq.ps1 e1` compara los precios de C# con el CSV del laboratorio en las 100 rupturas: coinciden todas. Ejemplo alcista: 14/09, objetivo 29.484,75 y stop A 29.252,00. Ejemplo bajista: 15/09, objetivo 29.227,00 y stop A 29.392,75;
  - con las 7,36 M operaciones reales del Tick Replay del 23 al 25/11, el seguimiento operación por operación de la gráfica da la misma ruptura, lado, hora al segundo, resultado y hora de resolución que el laboratorio en los 3 días.
- **Diferencia esperable:** con operaciones ordenadas, la gráfica resuelve un segundo con los dos niveles. El laboratorio, sin ticks, lo deja AMBIGUO; hasta ahora no hubo ninguno.

## Contexto AMT — `CTX-v1`: ¿qué historia trae el precio a las 09:30 ET? (29/11; separado de E1)
`tools\contexto.py`, `mnq.ps1 contexto`. Es descriptivo: no valida ninguna ventaja. Solo usa información disponible a las 09:30.

**Inventario de MNQMapa (antes de este cambio):**

| Qué | Calcula | Dibuja | Faltaba |
|---|---|---|---|
| Perfil, VAH/VAL/POC y VWAP de ayer y de hoy | Sí (mismo `VolumeProfile` de 1 tick y 70 % que las capturas) | Sí | — |
| HVN/LVN de ayer | Sí (VOL-v1) | Sí | — |
| Máximo y mínimo de la noche | Sí | Sí | Visitas a los niveles de ayer, hora y lado |
| IB, extensiones E1 y máximo/mínimo de ayer (E2) | Sí | Sí | — |
| Ubicación de la apertura respecto de ayer | Sí (texto) | — | Distancias en ticks |
| Anteayer | Tenía el perfil, sin usarlo | — | Desplazamiento del POC y solapamiento del valor |

**Reglas:**
- **Ayer (P) y anteayer (P2):** días hábiles anteriores, sesiones RTH COMPLETAS del mismo contrato.
  - Desplazamiento del POC = POC(P) − POC(P2), en ticks.
  - Solapamiento = ticks de precio comunes a [VAL, VAH] de P y de P2, con bordes, sobre el ancho del valor de P (VAH − VAL + 1). Se redondea al entero.
  - Relación: igual; más arriba o más abajo sin superposición; adentro; envuelve; superpuesto y más arriba o más abajo (según el VAH).
- **Noche (18:00 ET del día anterior a 09:30):**
  - **Visita:** el rango negociado acumulado contiene el nivel. Una operación exacta y un salto por encima cuentan igual.
  - **Primera visita:** el minuto en que eso ocurre.
  - **Lado:** de qué lado del nivel fue la primera operación de la noche.
  - **Noche completa:** primera operación a las 18:05 o antes y última a las 09:25 o después. Si no está completa, un nivel sin visita dice "**sin datos**", no "sin visitar". Antes de las 09:30, en la gráfica dice "todavía sin visitar (noche en curso)".
- **Apertura:** la primera operación RTH.
  - Ubicación: arriba o debajo del rango de ayer; arriba del VAH o debajo del VAL dentro del rango; o dentro del valor (los bordes cuentan adentro).
  - Distancias en ticks a POC, VAH y VAL.
- **Primer estudio, aperturas debajo del VAL de ayer:**
  - **Confirmación:** el primer cierre de 5 minutos dentro de [VAL, VAH], en barras que terminan hasta las 10:25.
  - **Carrera:** desde ese cierre hasta las 10:30:00, en segundos. POC_PRIMERO si toca el POC de ayer; VAL_PRIMERO si vuelve a negociar debajo del VAL (VAL − 1 tick); NINGUNO; o AMBIGUO, con el mismo criterio que E1.
  - **Aparte:** las aperturas que nunca confirmaron el reingreso y los reingresos que ya cerraron en el POC o arriba.
- **Misma base que la gráfica:**
  - POC, VAH y VAL de la historia son los del C# de NinjaTrader: RTH 09:30–16:00, 70 %, 1 tick.
  - Recalculados en Python desde el volumen por precio de los minutos, coinciden en los 104 perfiles usados.
  - Volumen RTH: mínimo 326.776 contratos (12/06, semana de rollover), mediana 1,8 M. Precios con volumen: mínimo 637, mediana 1.551. Hasta 126 ticks sin volumen dentro del rango, en movimientos rápidos.
  - El histograma de la gráfica agrupa precios solo para dibujar; los niveles se calculan tick por tick.

**Resultado (110 fechas; 104 con ayer completo, 98 con anteayer):**

| | MNQ 12-26 | MNQ 09-26 |
|---|---|---|
| Noches completas | 52/52: POC visitado 39, VAH 30, VAL 33 | 52/52: POC 39, VAH 34, VAL 35 |
| Aperturas debajo del VAL de ayer | 19: nunca confirmaron 15, cerraron ya en el POC 1, carreras 3 (POC 1, VAL 1, ninguno 1) | 20: nunca confirmaron 13, en el POC 2, carreras 5 (**VAL primero 5**) |

Con 8 carreras en total, el resultado es solo descriptivo.

**Embudo del reingreso** (aperturas debajo del VAL de ayer, hasta las 10:30; los dos contratos; registro por evento en `evidencia\contexto_reingreso.csv` y en `contexto_resultados.txt`):

| Paso | Cantidad |
|---|---|
| Abrieron debajo del VAL de ayer | **39** |
| Negociaron en el VAL antes de las 10:30 | 13 |
| Confirmaron con un cierre de 5 min adentro (hasta las 10:25) | 11 |
| — ya cerraron en el POC o arriba | 3 (08/07, 26/08, 12/11) |
| — carreras medidas desde la confirmación | 8: **VAL primero 6** (02/07, 22/07, 24/07, 31/08, 09/09, 08/10), **POC primero 1** (20/10), ninguno 1 (23/10), ambiguos 0 |
| Tocaron el POC de ayer antes de las 10:30 (en cualquier momento) | 7 |
| Nunca confirmaron el reingreso | **28** (2 tocaron el VAL sin cerrar adentro) |

- **Lectura descriptiva, sin validar:** abrir debajo del VAL casi nunca llevó a negociar en el valor antes de las 10:30 (13 de 39). Cuando hubo reingreso confirmado, 6 de 7 carreras resueltas volvieron primero debajo del VAL.

**Sesiones reconstruidas paso a paso** (`python -I -X utf8 tools\contexto.py --sesion AAAA-MM-DD --historia evidencia\historia_niveles.csv --dir evidencia` → `evidencia\contexto_sesion_<fecha>.txt`):
- anteayer y ayer con sus números;
- qué cambió, con la cuenta del solapamiento;
- la noche minuto a minuto: qué barra visitó cada nivel y con qué rango acumulado;
- la apertura con sus distancias;
- la lectura exacta de las 09:30;
- aparte, lo que pasó después.

Hechas: 22/07 (MNQ 09-26, un caso típico de VAL primero) y 20/10 (MNQ 12-26, el único de POC primero).
- **Corrección del 30/11:**
  - el 22/07, el máximo nocturno fue 29.337,25 (20:11 ET del 21/07), a **3 ticks** (0,75 pts) del POC de ayer, 29.338,00. En el informe del 29/11 dije "a un tick"; el archivo de reconstrucción no lo decía, pero tampoco daba la distancia;
  - verificado contra el `_minutos.csv` original;
  - la reconstrucción ahora informa, para cada nivel no visitado, el extremo nocturno más cercano con su hora y la distancia en ticks.

**Reingreso en la gráfica (`MNQMapa` 0.3.3, 30/11):** si la RTH abrió debajo del VAL de ayer, el renglón Contexto suma un renglón **"RTH: …"** con el estado y la hora de cada hecho. Es distinto de la visita nocturna, "Noche: VAL visitado 01:30 desde arriba".
- **Estados:**
  - "VAL sin tocar";
  - "VAL tocado 09:37:41 · reingreso sin confirmar";
  - "reingreso confirmado 09:45 · POC o debajo del VAL: en curso hasta 10:30";
  - "debajo del VAL 09:48:40 antes del POC", "POC hh:mm:ss antes de volver debajo del VAL", "ni POC ni debajo del VAL hasta 10:30", "con cierre en el POC o arriba" o "sin reingreso confirmado hasta 10:25".
- **Cálculo:** `ReentryTracker` en `src\MapaCore.cs`, con las mismas reglas que `reentry()` y `first_touches()` de `contexto.py`.
  - El cierre de una barra de 5 min se conoce con la primera operación de una barra posterior, nunca antes.
  - La carrera solo mira lo que pasó desde la confirmación.
- **Cuándo aparece cada hecho:** antes del 30/11, el panel se actualizaba una vez por vela de 1 minuto: no adelantaba nada, pero atrasaba hasta 60 s. Ahora la apertura, la visita nocturna, el toque, la confirmación, la resolución del reingreso y la ruptura y resolución de E1 publican el panel con la misma operación.
- **Contrastes:**
  - `probar` [3r]: 18 pruebas internas y 400 casos al azar, C# contra Python en resultado, toques, confirmación, cierre, fin y texto. Coinciden, con control negativo;
  - `mnq.ps1 contexto`, con las 39 fechas reales: coinciden todas;
  - las 5,1 M operaciones reales del 24 y el 25/11, una por una: igual que el laboratorio (los dos días SIN_REINGRESO);
  - línea de tiempo del panel del 22/07 (`evidencia\contexto_linea_2026-07-22.txt`) y del 20/10 (`contexto_linea_2026-10-20.txt`): cada hecho aparece en su hora y el instante anterior no lo muestra.
  - Es una simulación de laboratorio con el núcleo C# de la gráfica, no una observación en NinjaTrader.

**En la gráfica (`MNQMapa` 0.3.0, grupo "5. Contexto"):** un renglón "Contexto" con el mismo texto que el laboratorio.
- **Contraste:** `probar` compara el texto armado en C# (`AmtContext` en `src\MapaCore.cs`) con el de Python en 400 casos sintéticos, con control negativo. `mnq.ps1 contexto` repite la comparación con las 110 fechas reales: texto idéntico en todas.
- **Ejemplo real** (25/11/2026, MNQ 12-26, 09:30 ET): *"25/11: Abrió debajo del rango de ayer (POC -3561, VAH -3842, VAL -2872 ticks). Noche: POC visitado 18:00 ET desde abajo; VAL visitado 19:15 ET desde arriba; VAH sin visitar. Ayer 24/11 vs anteayer 23/11: POC de ayer 2200 ticks abajo del de anteayer; valor más abajo, sin superposición, 0 % superpuesto."*
- **Uso:** hacen falta 3 días cargados o más.

## Big Trades — `BIG-v0.2` órdenes agrupadas y `BIG-v0.1` ejecuciones individuales (30/11/2026)
`MNQBigTrades` marca en la gráfica dónde actuó una orden grande, de cuántos contratos fue y por dónde pasó. Es de observación, para operativa manual: no envía ni modifica órdenes y no lee cuentas. Tiene dos modos (*Qué marcar*): **órdenes agrupadas** (0.2.0, predeterminado) y **ejecución individual** (la 0.1).

### Órdenes agrupadas — `BIG-v0.2` (0.2.0)
**Por qué.** Con la 0.1 en la gráfica se veían pocos contratos y las burbujas decían poco. Medido en 10 sesiones regulares (12–25/11, `evidencia\bigtrades_rafagas.txt`):
- entre 96,2 % y 97,3 % de los eventos Last de la RTH es de 1 contrato;
- eventos individuales de 100 contratos o más: de 0 a 7 por sesión; el mayor de cada sesión tuvo entre 82 y 351;
- el proveedor informa cada cruce por separado. Una orden agresiva de 400 contratos aparece como 300 eventos de 1 o 2 contratos en pocos milisegundos.

**Regla** (`src\BigTradesCore.cs`; la misma clase dentro de NinjaTrader y en las pruebas):
- **Una marca = eventos Last consecutivos, del mismo lado, cada uno a no más de la pausa del anterior, sumados.** El lado de cada evento es el mismo que tendría como marca individual (ask o arriba, bid o abajo, indeterminado).
- Se marca cuando la suma alcanza el umbral, y la marca sigue sumando hasta que llega un evento del otro lado, uno después de la pausa o un salto en la serie.
- Un evento inválido (volumen cero, precio fuera de la grilla) se ignora: no corta ni suma.
- Hora, tramo, bid/ask y fuente: los del primer evento. Precio de la burbuja: el medio ponderado por contratos, redondeado al tick.
- **Forma**, sin ningún parámetro: *barrida* = dos precios o más · *un precio* = varias ejecuciones sin mover el precio · *bloque* = una sola ejecución.
- Identidad: los índices de su primer y último evento en la serie de 1 tick. Cada índice se procesa una sola vez; dos marcas idénticas legítimas siguen siendo dos.

**Qué dice cada burbuja.**
- Adentro, los contratos sumados. El área es proporcional a los contratos; con umbral 200 el tope se alcanza en 1.670.
- A la derecha, la forma: `▲12` o `▼12` = barrió 12 precios (hacia arriba si fue al ask, hacia abajo si fue al bid) · `×93` = 93 ejecuciones en un único precio · `■` = una sola ejecución.
- Línea vertical: del precio mínimo al máximo de la orden. El trazo fino es donde empezó y el grueso donde terminó.
- Color: azul cian al ask o arriba, rosa rojizo al bid o abajo, blanca sin lado.
- Borde grueso: la orden todavía está sumando (en vivo).
- Al señalarla: contratos, ejecuciones, lado, de qué precio a cuál y en cuántos ms, precio medio, mayor ejecución, bid/ask al empezar, hora UTC y los índices de sus eventos.
- Panel (*Completo*; desde la 0.2.3, en *Compacto* no hay panel salvo avisos): órdenes del día mostrado, cuántas en la apertura, la mayor, y los contratos que sumaron al ask y al bid con el neto.
- Forma de la orden (▲12, ×93, ■): junto a la burbuja en *Completo*; en *Compacto*, en el recuadro del mouse.

**Marcas por hora con cada umbral** (pausa 50 ms; promedio de 10 sesiones regulares, 12–25/11):

| Umbral | Apertura 09:30–10:30 ET | Resto de la RTH 10:30–16:00 ET |
|---|---|---|
| ≥ 50 | 535 / h | 226 / h |
| ≥ 100 | 92 / h | 40 / h |
| ≥ 150 | 30 / h | 11 / h |
| **≥ 200** | **13 / h** | **4,9 / h** |
| ≥ 300 | 4,8 / h | 1,6 / h |

- Por sesión, con 200: de 3 a 20 marcas en la apertura y de 2,7 a 8,2 por hora después. La mayor orden de cada sesión: de 403 a 1.362 contratos.
- **Umbral inicial: 200.** Deja unas 40 marcas por sesión regular. Con 100 serían 3 cada dos velas de 1 minuto en la apertura: no se lee. Con 300 quedan unas 14 por sesión.
- Con 200, 396 de las 397 marcas de esas 10 sesiones fueron barridas de varios precios (la otra, un bloque). Rango mediano por sesión: 29 a 34 ticks (7 a 8,5 puntos). Duración mediana: 16 a 40 ms. Reúnen entre 0,26 % y 0,61 % de los contratos de la RTH.
- Son frecuencias, no una medida de resultado.

**La pausa: 50 ms** (`evidencia\bigtrades_rafagas.txt`, sección 3, y `bigtrades_rafagas_vivo_historico.txt`). No se eligió por resultado:
- En el histórico los sellos de hora vienen redondeados a 4 ms; en vivo vienen al milisegundo y de otro reloj. Los mismos eventos difieren en −4 a +3 ms casi siempre, con colas de más de 100 ms.
- Con pausa 0 a 3 ms, el vivo y el histórico agrupan distinto. Desde 4 ms el histórico une sellos vecinos y la cantidad de marcas sube; desde ~20 ms casi no cambia.
- Marcas ≥ 200 en la RTH con pausa 0 · 4 · 12 · 20 · **50** · 100 · 250 ms. El 23/11: 16 · 21 · 22 · 24 · **25** · 26 · 26. El 24/11: 20 · 33 · 36 · 37 · **39** · 39 · 39. El 25/11: 7 · 15 · 21 · 26 · **28** · 28 · 28. De las de 100 ms, 22 de 26, 37 de 39 y 24 de 28 son idénticas (primer evento y suma) a las de 50 ms.
- Vivo contra histórico, con la misma pausa en los dos, sobre 90.720 eventos que están en la captura en vivo y en el disco (mismo orden, precio, volumen, bid y ask): con 50 ms, 60 de 62 marcas ≥ 50 del histórico salen idénticas en vivo y las 11 de ≥ 100 también; con 0 ms, 3 de 28 y 0 de 5.
- Esa comparación de vivo contra histórico es una sola muestra, de la sesión nocturna. Para medirla en la sesión regular, la 0.2.1 escribe cada marca formada en vivo en `bigtrades_grafica_<instrumento>_g200_p50_vivo.csv`. Ese archivo no se reescribe al recargar (el registro principal sí: al recargar se arma de nuevo con los sellos del histórico). `mnq.ps1 bigtrades` compara cada marca en vivo con las del disco cuando NinjaTrader ya bajó ese tramo como histórico.

**Verificación.**

| Qué | Cómo | Resultado |
|---|---|---|
| Regla | 90 comprobaciones nuevas del núcleo en C# (`tools\BigTradesCheck.cs`): umbral exacto, uno menos, pausa justa, lado, barrida, bloque, cierre, saltos, inválidos, idénticas, paso de histórico a vivo, textos | 147 ok en total con las 57 de la 0.1 |
| Dos implementaciones | Detector del indicador (C#) contra `tools\rafagas.py` (Python) sobre una captura sintética de 30.023 filas, en 4 combinaciones de umbral y pausa | mismas marcas y 31 campos iguales; control negativo (pausa 51 contra 50) detectado |
| Datos reales | Lo mismo con cada tick del 24/11 (3.731.347), umbral 200 y pausa 50 (`bigtrades_rafagas_nucleo_2026-11-24_u200_p50.txt`) | 54 = 54 marcas, 15.618 contratos, todos los campos iguales |
| Lectura del disco | Eventos y contratos de la RTH leídos del disco contra los que registró MNQHistoria | iguales en las 10 sesiones |
| Compilación | Precompilación de todo el código de NinjaTrader con Roslyn (`probar`) | 0 errores |
| Dentro de NinjaTrader, histórico | La 0.2.1 corriendo en la gráfica de MNQ 12-26 (9,9 M de ticks, 24/11 18:00 ET → 30/11 14:05 ET): su registro contra las marcas que salen de los ticks del disco (`bigtrades_contraste_grafica_MNQ_DEC26_g200_p50.txt`) | 110 = 110 marcas, 28.675 contratos, 18 campos iguales, un `#n` por marca |
| Dentro de NinjaTrader, en vivo | Bid/ask asociado contra el flujo de nivel 1 | 51.454 iguales de 51.454 |
| Dentro de NinjaTrader, a la vista | — | **pendiente**: dibujo, recuadro al señalar y legibilidad |

**De una burbuja a sus eventos.**
1. Señalar la burbuja: el recuadro da el `#n`, la hora UTC y los índices de sus eventos.
2. Ese `#n` es la columna `n_dia` de `bigtrades_grafica_<instrumento>_g200_p50.csv`, con `serie_idx`, `serie_idx_fin`, `eventos` y la hora del último evento.
3. `mnq.ps1 bigtrades -Buscar "<hora utc completa>"` lista los eventos de esa orden desde los ticks del disco: archivo, posición, hora, precio, contratos, bid y ask.

### Órdenes en espera en el libro — solo registro (0.2.2)
Las imágenes de otras plataformas con una "Big Order" sobre un fondo azul muestran dos cosas que `MNQBigTrades` no dibuja:
- **Los números de cada vela** (compras × ventas en cada precio, con Σ y Δ): son ejecuciones repartidas por precio. Se pueden armar con los ticks que ya hay, incluido el histórico. No está hecho.
- **El mapa de calor y la "Big Order"**: son órdenes que esperan en el libro y todavía no se ejecutaron. Es otro dato, la profundidad de mercado:
  - solo existe en vivo; NinjaTrader no la guarda como histórico;
  - el proveedor entrega unos pocos niveles a cada lado del precio, no el libro entero;
  - depende de que la conexión la entregue.

La 0.2.2 pide el libro (`OnMarketDepth`) y guarda una foto por segundo: niveles de cada lado, hasta 10 por lado con precio y contratos, y la mayor orden vista en ese segundo. No dibuja nada todavía: primero hay que saber qué llega.

**Medido el 30/11 (16:48–16:53 ART, sesión regular):** 15.617 ejecuciones en vivo y 0 eventos del libro. En las capturas de MNQDataProbe, que cuenta esos eventos:

| Captura | Ejecuciones en vivo | Eventos del libro |
|---|---|---|
| 26/11 20:35 ART | 15.844 | 779.149 |
| 26/11 21:31 ART | 90.721 | 5.681.605 |
| 26/11 22:44 ART | 7.282 | 512.004 |
| 27/11 11:24 ART | 3.586 | 0 |
| 27/11 18:38 ART | 76 | 58 |
| 30/11 16:48 ART (0.2.2) | 15.617 | 0 |

- La noche del 26/11 el libro llegaba; desde el 27/11 no. El tipo de conexión que registró la sonda es el mismo en todas.
- No se sabe qué cambió. Comprobación gratuita: un SuperDOM de MNQ. Si muestra varios niveles con cantidades y el indicador sigue en 0, el problema es del indicador. Si muestra solo el mejor bid y ask, la conexión no entrega profundidad.
- Mientras no llegue, no hay con qué dibujar órdenes en espera. El registro queda activo (*Registrar el libro de órdenes*): cuando llegue, `mnq.ps1 bigtrades` arma `evidencia\bigtrades_libro.txt` con los niveles, los tamaños por nivel y cuánto duran las órdenes grandes (`tools\libro.py`).

### Ejecución individual — `BIG-v0.1` (0.1.x)
En este modo `MNQBigTrades` dibuja una burbuja en la vela y el precio de cada ejecución individual grande, con la cantidad de contratos adentro.

**Regla** (`src\BigTradesCore.cs`, la misma clase dentro de NinjaTrader y en las pruebas):
- **Big Trade = un evento Last individual** informado por el proveedor con volumen ≥ umbral. No se suma nada: con umbral 20, una ejecución de 20 da una marca; veinte de 1 no dan ninguna, aunque coincidan en precio y segundo.
- **Identidad = posición del evento en la serie de 1 tick.** El histórico y el vivo salen de la misma serie y cada índice se procesa una sola vez: recargar o pasar de histórico a vivo no duplica. Dos ejecuciones distintas con la misma hora, precio y volumen tienen índices distintos y dan dos burbujas (una al lado de la otra).
- **Lado**, contra el bid/ask asociado al evento: precio ≥ ask → *ask o arriba* (azul cian); precio ≤ bid → *bid o abajo* (rosa rojizo). Queda **neutra** (blanca) si el bid/ask falta, está fuera de la grilla, está cruzado o bloqueado (bid ≥ ask), el precio cae dentro del spread, la cotización es sintética (firma bid = last y ask = bid + 1 tick en 98 % o más de los últimos 500 eventos) o, en vivo, el lado no coincide con el flujo de nivel 1 observado. La burbuja se conserva siempre: el tamaño sigue siendo válido.
- **Tamaño:** el área es proporcional a los contratos (radio = mínimo × √(volumen / umbral)), con tope. Con los valores por defecto (9 y 26 píxeles) el tope se alcanza en 167 contratos.

**Qué datos hay (medido el 30/11).**
- Conservan cada evento Last con hora, precio y contratos: solo los `*_trades.csv`. El grande es `20261127T003112Z_…855961eb_trades.csv`: 12.715.208 eventos históricos con Tick Replay (22/11 18:00 → 26/11 19:30 ET) y 90.721 en vivo. Los "7,36 M" son los eventos de la RTH del 23, 24 y 25/11: 7.355.460. El resto son tramos en vivo de la noche del 26/11 y un Market Replay del 02/11 (00:00 → 09:30:56 ET). Lista completa en `evidencia\bigtrades_umbrales.txt`.
- No sirven: `*_minutos.csv` y `*_segundos.csv` (MNQHistoria). Guardan el volumen y la cantidad de operaciones de cada barra, no el tamaño de cada ejecución.
- El proveedor informa cada cruce por separado: 97,05 % de los eventos de la RTH son de 1 contrato y solo 0,0094 % llega a 20. Una orden agresiva grande que se reparte contra muchas órdenes chicas no aparece como ejecución individual: para verla están las órdenes agrupadas (arriba).

**Marcas por hora con cada umbral** (promedio de las RTH del 23, 24 y 25/11; entre paréntesis, por vela de 1 minuto):

| Umbral | Apertura 09:30–10:30 ET | Resto de la RTH 10:30–16:00 ET | ETH (referencia) |
|---|---|---|---|
| ≥ 5 | 2.146 / h (35,8) | 998 / h (16,6) | 443 / h |
| ≥ 10 | 449 / h (7,5) | 225 / h (3,7) | 109 / h |
| **≥ 20** | **67 / h (1,1)** | **30 / h (0,5)** | 12 / h |
| ≥ 50 | 8,7 / h (0,14) | 2,2 / h (0,04) | 1,2 / h |

Por día: apertura 57, 78 y 67 marcas con umbral 20; resto de la RTH 171, 131 y 196. Son 3 sesiones: sirve para elegir la legibilidad, no como estadística.

**Umbral inicial: 20.** Deja alrededor de una burbuja por vela de 1 minuto en la apertura y una cada dos velas después. Con 10 serían 7 u 8 por vela en la apertura: no se lee. Con 50 quedan unas 9 por hora en la apertura y 2 después: sirve para ver solo las más grandes o para velas de 5 minutos. Se cambia en *Umbral (contratos por ejecución)*.

**¿Es confiable el bid/ask asociado?** (`evidencia\bigtrades_bidask.txt`)
- Siempre viene: en 12,7 M de eventos históricos y en todos los de vivo no faltó nunca.
- Nunca deja el precio dentro del spread: es la cotización del momento de la operación según el proveedor, no una foto anterior del libro.
- En vivo da el mismo lado que el flujo de nivel 1 observado: 90.720 de 90.721 eventos en la captura más larga (26/11, 19:33 → 20:59 ET) y 519.059 de 519.059 en el Market Replay del 02/11. La única diferencia: el flujo decía "dentro del spread".
- En el histórico es el mismo que NinjaTrader adjuntó en vivo: 40.550 de 40.550 operaciones alineadas (`comparacion_hist_vivo.txt`, 26/11).
- Bloqueado (precio = bid = ask) en 14 de las 1.409 marcas ≥ 20 del histórico: quedan neutras. Cinco son la primera operación de las 18:00 ET; las otras nueve son del 23/11 (08:55–08:56 y 09:30 ET) y del 24/11 (08:08 ET).
- La firma de sustitución aparece en 4,6 % de los eventos históricos y 2,8 % de los de vivo, y en vivo el flujo de nivel 1 también ubica esos eventos en el bid. No hay indicio de cotización sintética.
- **Falta:** toda esa evidencia en vivo es de sesión nocturna. No hay ninguna captura en vivo de la RTH con flujo de nivel 1. El indicador lo mide solo mientras corre: panel *Completo*, renglón "Bid/ask asociado contra el flujo en vivo", y `_estado.txt`.

**Verificación.**

| Qué | Cómo | Resultado |
|---|---|---|
| Casos pedidos | 57 pruebas sintéticas en C# (`tools\BigTradesCheck.cs`) y 26 en Python: umbral exacto, uno apenas por debajo, varias chicas en el mismo segundo, bid/ask ausente, dos idénticas legítimas, recarga, borde histórico→vivo, lado, tamaño | Todas pasan |
| C# contra Python, sintético | Captura sintética de 24.639 filas con todos los casos de borde, umbrales 5, 10, 20 y 50 | Mismas marcas y mismos 20 campos. Control negativo detectado |
| C# contra Python, datos reales | Las 12.805.929 filas de la captura pasan por el detector del indicador; Python filtra por su cuenta | Umbral 20: 1.409 = 1.409 marcas, 42.500 contratos, misma hora, precio, volumen, lado y numeración. Sin diferencias |
| Sesión elegida: 24/11 | Parte del contraste anterior | Apertura 78 = 78, resto de la RTH 131 = 131, ETH 210 = 210 |
| Idénticas legítimas en datos reales | Marcas con la misma hora, precio y volumen | 24 grupos, 61 marcas, las 61 presentes. Un filtro por hora + precio + volumen habría borrado 37 |
| Borde histórico→vivo | Se vuelven a ofrecer los últimos 20.000 índices | 20.000 ignorados, 0 marcas nuevas |
| Otro camino de datos | Cada marca RTH contra la barra de 1 segundo de MNQHistoria (serie de 1 tick) | 709 de 709 admitidas. Control débil: ninguna marca estaba sola en su segundo |
| Precompilación | Roslyn de NinjaTrader con todo `bin\Custom` | 0 errores |
| Lector de ticks del disco | `tools\ncd_ticks.py`: cada tick histórico de la captura contra el de la misma posición en `db\tick` | 12.715.204 de 12.715.208, con la misma hora, precio, volumen, bid, ask y orden. 87 de 90 archivos idénticos |
| Gráfica contra captura (30/11) | CSV que escribió el indicador en NinjaTrader contra la captura, tramo común | 470 = 470 marcas, 13.553 contratos; lado: 0 diferencias |
| Sesión 24/11 desde el disco | Detector del indicador con los 3.731.347 ticks del disco de esa fecha | 419 = 419: apertura 78, resto de la RTH 131, ETH 210; lado: 0 diferencias |

**Validación en la gráfica (30/11, 11:10–12:06 ART).** El usuario cargó la 0.1.0 en MNQ 12-26 con umbral 20 y 5 días (ticks desde el 24/11 18:00 ET).
- **Carga:** 8.325.116 ticks históricos, 0 índices repetidos, 0 saltos en la serie. Paso a vivo con un hueco de 0,318 s en una carga y de 0,005 s en otra.
- **Hora, precio y cantidad** (`bigtrades_contraste_grafica_MNQ_DEC26_u20.txt`): en el tramo común con la captura (24/11 18:00 ET → 26/11 21:00 ET), 470 marcas en la gráfica y 470 en la captura; 463 con el mismo texto de hora y 7 con el sello corrido 1 o 2 ms. Esas 7 son de la parte en vivo de la captura: el mismo evento tiene otro sello en vivo que en el histórico. Contratos: 13.553 = 13.553.
- **Lado, aparte:** 0 diferencias en 470 (254 ask, 213 bid, 3 neutras en los dos lados). Bid y ask asociados, iguales en todas.
- **Por sesión:** 25/11 apertura 67 = 67, resto de la RTH 196 = 196, ETH 116 = 116; 26/11 (cierre especial) 73 = 73.
- **Ejecuciones idénticas:** 5 grupos, 10 marcas en la captura; las 10 están en la gráfica como marcas separadas. Por ejemplo, 25/11 12:33:51.488 ET, 25.567, 30 contratos: `#245` y `#246`.
- **De la burbuja a la fila:** cada marca tiene su propio `#n` del día (470 números para 470 marcas) y corresponde a una única fila de la captura (470 `seq` distintos; están en `bigtrades_contraste_grafica_MNQ_DEC26_u20.csv`).
- **Bid/ask en vivo, primera medición con RTH:** el lado según la cotización asociada fue el mismo que según el flujo de nivel 1 en 230.144 de 230.144 eventos (09:10:54 → 09:43:55 ET) y en 82.432 de 82.432 (09:57:49 → 10:06:05 ET). Ninguna marca quedó neutra por discrepancia.
- **Sesión del 24/11:** la gráfica no la tenía cargada. Se contrastó con los ticks del disco (`bigtrades_contraste_disco_2026-11-24_u20.txt`): 419 = 419 marcas, apertura 78, resto de la RTH 131, ETH 210, 12.408 contratos, lado sin diferencias, 10 grupos de idénticas con sus 26 marcas. Para tener lo mismo desde el CSV de la gráfica hay que cargarla con *Días a cargar* = 7 o más y ejecutar `mnq.ps1 bigtrades`.
- **Defecto (0.1.0):** con más de una instancia del indicador a la vez sobre el mismo instrumento y umbral, todas escribían el mismo CSV. Una marca en vivo (30/11 09:27:40.813 ET) quedó en tres filas y el CSV tuvo 873 filas para 871 marcas. En la pantalla no hubo duplicado y al recargar la gráfica el archivo volvió a quedar bien (889 filas, 0 repetidas). **0.1.1:** un solo escritor por instrumento y umbral (`<registro>.lock`); la otra gráfica dibuja igual, no toca el CSV y lo avisa en el panel. Además `_estado.txt` informaba "1 Marca" como serie principal; ahora informa la de la gráfica.
- **Sin ver todavía:** el recuadro al señalar una burbuja (si aparece corrido, activar *Número y hora junto a cada burbuja*) y la legibilidad junto a MNQMapa. Hace falta mirarlo o una captura de pantalla.

**Ticks individuales desde el disco de NinjaTrader** (`tools\ncd_ticks.py`, solo lectura).
- NinjaTrader guarda los ticks en `Documents\NinjaTrader 8\db\tick\<contrato>\AAAAMMDDHH00.Last.ncd`, un archivo por hora. De ahí arma la serie de 1 tick de las gráficas. Leerlos no le pide nada a la plataforma.
- El formato no está documentado. Se dedujo y se aceptó solo porque reproduce la captura: 12.715.204 de los 12.715.208 ticks históricos, con hora, precio, volumen, bid, ask y orden (`bigtrades_disco_validacion.txt`).
- Las 4 diferencias: 2 ticks del 23/11 16:59:59 ET que la captura tiene y el disco no, 2 del 23/11 08:43:09 ET al revés (revisión del proveedor entre la descarga del 26/11 y la del 28/11), y el minuto donde termina la captura.
- Un código de volumen ("centenas") no aparece en la captura. Se confirmó con las barras de 1 segundo de MNQHistoria en los dos archivos donde se usa: 400 contratos el 09/09 y 1.400 el 08/10. De 7 lecturas posibles, es la única que da el volumen conocido de ese segundo.
- Un archivo con un código no confirmado se rechaza entero.

**De una burbuja al evento exacto.**
1. Señalar la burbuja: el recuadro muestra `#n` del día, hora ET con milisegundos, precio, contratos, lado, bid/ask y un renglón `utc … · precio … · volumen …`.
2. Ese `#n` es la columna `n_dia` de `bigtrades_grafica_*.csv`, que tiene la misma hora con el mismo texto que las capturas.
3. `mnq.ps1 bigtrades -Buscar "<hora utc>"` muestra las filas de las capturas con esa hora (con su `seq`). `bigtrades_contraste_*.csv` trae el `seq_captura` de cada marca.

**Primer estudio AMT — primer toque del VAL de ayer** (`evidencia\bigtrades_estudio_val.txt` y `.csv`; regla fijada antes de mirar los resultados, umbral 20 en los dos grupos):
- **Pregunta:** en sesiones que abrieron debajo del VAL de ayer, el evento del primer toque del VAL entre 09:30 y 10:30 ET, ¿fue un Big Trade? ¿Cambia cuántas veces el siguiente cierre de 5 minutos queda dentro del área de valor previa?
- **Evento del toque:** el primer Last negociado exactamente en el VAL congelado de la rueda anterior, leído de los ticks del disco en el orden del archivo. Solo cuenta si las barras de 1 segundo armadas con esos ticks son las de MNQHistoria.
- **Universo:** 104 sesiones con referencia del día anterior. Abrieron debajo del VAL: 39. Tocaron el VAL en esa hora: 13. Referencia general: 7 cierres dentro del valor de 13.
- **Cobertura recuperada: 13 de 13.** En cada fecha, todos los segundos de la RTH coinciden con MNQHistoria (entre 23.336 y 23.400 segundos por fecha).
- **Evento del toque ≥ 20 contratos: 0 casos.**
- **Evento del toque < 20 contratos: 13 casos; cierre dentro del valor en 7 de 13.** Tamaños: ocho de 1 contrato, tres de 2, uno de 5 y uno de 8; todos al ask.
- **Sin tick verificable: 0 casos.**
- **Orden:** en las 13 hubo otras operaciones con la misma hora (de 3 a 695). En las 13 el grupo no cambia con ningún otro orden: la mayor operación de esa misma hora negociada en el VAL fue de 10 contratos.
- **Lectura:** con el Big Trade definido como un evento individual de 20 o más, el primer toque del VAL nunca fue un Big Trade en esta muestra. El grupo ≥ 20 está vacío, así que la comparación no se puede hacer y el grupo < 20 es la referencia general.
- **Observación para el estudio de ráfagas:** varios toques llegaron dentro de una ráfaga de operaciones chicas con la misma hora (695 el 09/09, 158 el 22/07, 129 el 08/07).
- Dos fechas (09/09 y 08/10) usan el código de volumen en centenas en algún archivo de la RTH; el evento del toque no es ese tick.

## Huella — `FP-v0.1`: ventas x compras por precio en cada vela (30/11/2026)
`MNQFootprint` 0.3.0 dibuja, a la derecha de cada vela, una columna de celdas: una por precio, con `ventas x compras`. Es de observación, para operativa manual: no envía ni modifica órdenes y no lee cuentas.

**Qué se ve.**
- **Celda `140x125`:** en ese precio se negociaron 140 contratos contra el bid (el que vendió fue a buscar el precio) y 125 contra el ask (el que compró fue a buscarlo).
- **Color de la celda:** verde si hubo más compras, rojo si hubo más ventas. Más intenso cuanto mayor es la diferencia, comparada con la mayor de esa vela.
- **Recuadro:** el precio con más volumen de la vela.
- **Borde cian a la derecha / rosa a la izquierda:** desequilibrio comprador / vendedor (ver la regla).
- **Debajo de la vela:** Σ (contratos de la vela) y Δ (compras − ventas).

**Regla** (`src\FootprintCore.cs`; la misma clase dentro de NinjaTrader y en las pruebas):
- Cada evento Last de la serie de 1 tick se suma en la vela que lo contiene y en su precio.
- **Lado**, con la cotización asociada al evento, igual que `MNQBigTrades`: precio ≤ bid → ventas; precio ≥ ask → compras. Queda **sin lado** si el bid/ask falta, está fuera de la grilla, está cruzado o bloqueado, el precio cae dentro del spread o la cotización es sintética. Lo que no tiene lado cuenta en Σ y no en Δ.
- **Vela de cada evento:** la primera vela de la gráfica que cierra después de su hora. Un evento justo en el límite es de la vela siguiente (regla de NinjaTrader).
- Cada índice de la serie se procesa una sola vez: recargar o pasar de histórico a vivo no duplica.
- **Filas:** con *Ticks por fila* = 0 se agrupan solas de a 1, 2, 4, 5, 8, 10… ticks según el zoom, para que siempre entre un renglón de texto. Fila = parte entera de (precio en ticks / N).
- **Desequilibrio**, en diagonal: comprador si las compras de una fila son al menos el mínimo (30) y al menos la razón (3 veces) de las ventas de la fila de abajo; vendedor, al revés con la fila de arriba. Es una marca visual, no una señal ni una medida de resultado. Razón 0 la apaga. Medido en la RTH del 24/11 con velas de 1 minuto: marca alrededor del 2 % de las celdas con filas de 1 tick y del 5 % con filas de 4 (con mínimo 10 serían 10 %).

**Para leer los números hace falta lugar.**
- Entre una vela y otra, unos 60 px (se arrastra el eje de tiempo). Si no alcanza, no dibuja los números; con el panel en *Completo* dice cuántos píxeles faltan (desde la 0.3.1, en *Compacto* no lo dice).
- El eje de precios estirado, o filas más gruesas: con el zoom alejado las filas pasan solas a 4, 8 o 20 ticks. Una vela de 1 minuto de la RTH del 24/11 recorrió 124 precios (mediana): a 1 tick por fila no entra en la pantalla.
- Conviene una gráfica aparte, sin los otros indicadores encima.

**Verificación.**

| Qué | Cómo | Resultado |
|---|---|---|
| Regla | 30 comprobaciones del núcleo en C# (`tools\FootprintCheck.cs`): lado, suma por precio, Σ y Δ, POC y empate, filas agrupadas, desequilibrios, límite entre velas, índices repetidos, inválidos, cotización sintética, 20.000 eventos al azar contra una cuenta aparte | 30 ok |
| Dos implementaciones | Núcleo del indicador (C#) contra `tools\footprint.py` (Python) sobre una captura sintética de 30.000 filas, con velas de 1 y de 5 minutos | 1.135 y 228 velas iguales en todos los campos y celdas; control negativo (un contrato de más en una fila) detectado |
| Datos reales | Lo mismo con cada tick del 24/11 (3.731.347), velas de 1 minuto (`footprint_nucleo_2026-11-24_m1.txt`) | 1.380 = 1.380 velas, 3.969.128 contratos, 22 campos iguales; sin lado 258 contratos (0,01 %) |
| Compilación | Precompilación de todo el código de NinjaTrader con Roslyn (`probar`) y compilación de NinjaTrader | 0 errores; la 0.3.0, compilada el 30/11 a las 20:36:20 |
| Dentro de NinjaTrader | Registro de la gráfica de 1 minuto contra los ticks del disco (`footprint_contraste_grafica_MNQ_DEC26_1_Minuto.txt`), del 24/11 a las 20:00 al 30/11 a las 20:47 | 5.102 velas históricas iguales en los 20 campos comparados y en cada celda; 11.080.978 contratos en los dos lados |
| Otro camino de datos | Σ de la huella contra el volumen de la vela de la gráfica | iguales en 5.100 de 5.102; las otras 2 difieren en 1 contrato. Hasta las 20:39 eran 30 las distintas (29 del 30/11: velas que NinjaTrader había armado en vivo, que se compensaban con la vela vecina); a las 20:47 la gráfica volvió a cargar el histórico y esas velas pasaron a coincidir |
| El dibujo | A la vista, por el usuario | celdas: en la pantalla del usuario desde el 30/11 a las 17:44, todavía sin describir cómo se ven; **zonas: pendiente** (ver abajo) |

Cada vela cerrada queda en `evidencia\footprint_grafica_<instrumento>_<velas>.csv` con Σ, Δ, ventas, compras, POC, el volumen de la vela según la gráfica y una huella digital de todas sus celdas. `mnq.ps1 footprint` la compara con la que sale de los ticks del disco.

**De una vela a sus celdas:** `mnq.ps1 footprint -Buscar "2026-11-24T11:31:00"` (hora de NinjaTrader del cierre de la vela) lista cada precio con sus ventas y compras, desde los ticks del disco. Ejemplo, la primera vela de la RTH del 24/11: Σ 20.550, Δ +1.658, más volumen en 26.400.

### Zonas de volumen grande — `ZV-v0.1` (30/11/2026)
Pedido del usuario: usar la huella para ver dónde entró mucho volumen y dejarlo marcado con un rectángulo, para mirar después si esa zona está en un lugar favorable del mapa.

**Qué se ve.**
- **Rectángulo:** la banda de precios donde, dentro de un minuto, se negociaron 700 contratos o más por punto. Empieza en la vela de ese minuto y sigue hacia la derecha.
- **Cuáles:** desde la 0.3.0, solo las más grandes de cada sesión entre las que el precio todavía no volvió a tocar (hasta 5; ver *Qué zonas quedan a la vista*). Con *Zonas a la vista por sesión* = 0, todas.
- **Relleno:** el precio todavía no volvió a tocarla después de alejarse. Llega hasta el borde derecho y lleva una etiqueta con los contratos (y la diferencia, si un lado predomina).
- **Solo contorno:** el precio ya volvió. El rectángulo termina en la vela en la que volvió; queda 15 minutos y después se va (con todas a la vista, queda siempre).
- **Color:** ámbar si compras y ventas están parejas; verde o rojo si predominan compras o ventas (diferencia de al menos el 10 % de lo que tiene lado).
- Se pueden ver sin las celdas (*Mostrar las celdas* = No), con las velas juntas, en la gráfica de operación al lado de `MNQMapa`.

**Regla** (`ZoneTracker` en `src\FootprintCore.cs`; mismos eventos y mismo lado que la huella):
- **Ventana:** un minuto de reloj. No depende de las velas de la gráfica ni del zoom. Un evento justo en el límite es del minuto siguiente.
- **Fila:** 4 ticks seguidos (1 punto), alineados: fila = parte entera de (precio en ticks / 4).
- **Fila grande:** al cerrar el minuto, total ≥ 700 contratos. Opcional: además |compras − ventas| ≥ un mínimo.
- **Zona:** las filas grandes contiguas de un mismo minuto. Una fila que no llega al mínimo las separa.
- **Vida**, mirando el rango negociado de cada minuto posterior:
  - CERCA desde que nace.
  - ALEJADA con el primer minuto cuyo rango queda entero fuera de la banda. Se anota si el precio quedó arriba o abajo.
  - PROBADA con el primer minuto posterior cuyo rango toca la banda. Es definitivo.
- El minuto en curso no produce zonas registradas hasta cerrar (en pantalla se ven formándose, con "…").

**Por qué 700** (`evidencia\footprint_zonas.txt`: 15 sesiones regulares, del 5/11 al 25/11, desde los ticks del disco). En un minuto, una fila de 1 punto negocia 155 contratos de mediana; 99 de cada 100 tienen menos de 678. 700 es, más o menos, la fila más cargada de cada cien.

| Mínimo | Zonas por sesión regular (mín / mediana / máx) | Por hora en la apertura / el resto | Sin lado que predomine | El precio volvió en ≤ 15 min / en el día | Sin probar a la vez (mediana / p90) |
|---|---|---|---|---|---|
| 500 | 57 / 229 / 376 | 83 / 27 | 67 % | 65 % / 88 % | 32 / 62 |
| 600 | 15 / 125 / 249 | 50 / 13 | 70 % | 64 % / 87 % | 17 / 38 |
| **700** | **3 / 55 / 141** | **26 / 5,7** | **70 %** | **64 % / 87 %** | **7 / 21** |
| 800 | 1 / 24 / 65 | 13 / 2,5 | 71 % | 65 % / 89 % | 2 / 9 |
| 1.000 | 0 / 4 / 15 | 3,3 / 0,4 | 77 % | 70 % / 92 % | 0 / 3 |

Lo que dicen esos números, y lo que no:
- **Un mínimo fijo cambia mucho de un día a otro:** con 700, de 3 zonas (23/11) a 141 (9/11). En días de poco volumen conviene bajarlo; en días cargados, subirlo.
- **Una fila grande casi siempre es pareja.** En 7 de cada 10 zonas ni compras ni ventas llegan al 10 % de diferencia. Marca dónde se negoció mucho, no quién empujó. Para marcar por diferencia está *Mínimo de diferencia*: por sesión regular hay unas 85 filas con 150 o más, 21 con 200 y 6 con 250.
- **El precio vuelve pronto:** mediana 7 minutos; el 87 % de las zonas vuelve a tocarse el mismo día.
- **No está medido qué hace el precio cuando vuelve.** Una zona es un hecho (dónde se negoció mucho en poco tiempo), no una señal de entrada ni una medida de resultado.

**Qué zonas quedan a la vista — `ZS-v0.1` (30/11/2026).** El usuario dijo que las zonas eran muchas y pidió dejar las más relevantes: en la gráfica había 85.

Regla (`ZoneSelect` en `src\FootprintCore.cs`; no cambia las zonas ni su registro):
- **Momento:** el cierre del último minuto cerrado.
- **Candidatas:** las zonas sin probar (CERCA o ALEJADA) y las probadas hace menos de 15 minutos. Las que se están formando en el minuto en curso compiten igual.
- **Por sesión** (de 18:00 a 17:00 de Nueva York; la fecha operativa del minuto en el que se formó la zona): se ordenan por contratos, de mayor a menor; si empatan, primero la más antigua.
- **Mismo lugar:** una zona sin probar cuya banda pisa la de otra sin probar más grande de la misma sesión no cuenta.
- Se eligen **hasta 5 por sesión**. En *2. Zonas de volumen grande*: *Zonas a la vista por sesión* (0 = todas) y *Minutos a la vista después de probada*.

Por qué "sin probar" y no "las más grandes" a secas. En las 3 sesiones cargadas el 30/11, de las 15 zonas más grandes (5 por sesión), 14 nacieron en la primera hora de la sesión regular y a 14 el precio ya había vuelto (el 30/11, a las 5, entre 4 y 12 minutos después). Elegir solo por tamaño dejaba contornos de la apertura y sacaba de la pantalla la zona del 30/11 a las 12:33 (26.909–26.912,75; 3.328 contratos), que es la sexta de su sesión y sigue sin probar.

Cuántos rectángulos quedan (`evidencia\footprint_zonas.txt`: 11 sesiones del 11/11 al 25/11, con una gráfica de 5 sesiones y mínimo 700; se cuenta al cierre de cada minuto de la sesión regular, 4.290 minutos):

| Qué se muestra | Rectángulos a la vez (mediana / p90 / máx) |
|---|---|
| Todas las zonas (0.2.0) | 286 / 383 / 407 |
| Solo las que el precio todavía no volvió a tocar | 14 / 26 / 44 |
| **Con la regla, 5 por sesión** | **10 / 13 / 18** (de la sesión del día: 5 / 5 / 5) |

- Los que no son del día vienen de sesiones anteriores y suelen quedar lejos del precio: están en la cuenta aunque no entren en la pantalla.
- **Son pocas a la vez, no pocas en total.** Cuando el precio vuelve a una zona, su lugar lo toma la siguiente más grande: de las zonas de la sesión regular de un día pasan por la pantalla 30 de 52 (mediana; entre 3 y 54), y el conjunto cambia en 40 de los 390 minutos.
- Entre las que entran puede haber zonas apenas por encima del mínimo. Para que solo queden las muy grandes hay que subir además *Mínimo de contratos por fila*.
- Es un criterio para ordenar la pantalla. **No está medido** que las zonas más grandes o las sin probar se comporten distinto de las demás.

**Verificación.**

| Qué | Cómo | Resultado |
|---|---|---|
| Regla de selección | 7 comprobaciones de `ZoneSelect` en C# y los mismos casos en Python: máximo por sesión, empate, zonas que se pisan, probada reciente (14 minutos sí, 15 no), cambio de sesión a las 18:00 de Nueva York, zonas formándose, y minuto a minuto con el armador | 7 ok en C# (53 en total); 35 ok en Python (huella, zonas y selección) |
| Selección, dos implementaciones | Indicador (C#) contra `tools\footprint.py`, al cerrar cada ventana de la captura sintética, con 4 juegos (3 por sesión y 4 min, 5 y 15, 2 y 0, 4 y 10) | iguales en las 1.134, 1.134, 1.134 y 227 ventanas; control negativo (6 por sesión en vez de 5) detectado |
| Selección, datos reales | Lo mismo con cada tick del 24/11 (`footprint_nucleo_zonas_2026-11-24_u700.txt`) | igual en los 1.379 minutos |
| Selección dentro de NinjaTrader | Las zonas que el indicador anota como "a la vista" en su estado contra la regla aplicada en Python a su propio registro (`footprint_contraste_zonas_MNQ_DEC26_m1_f4_u700.txt`), 30/11 a las 20:53 | 3 de 85, las mismas y en el mismo orden: 26.909–26.912,75 (30/11), 26.250–26.253,75 (27/11) y 25.320 (25/11) |
| Regla | 16 comprobaciones del armador en C# (`tools\FootprintCheck.cs`) y los mismos casos en Python: filas contiguas, fila chica en el medio, vida completa, borde de la banda, rango que cruza, hora que retrocede, mínimo de diferencia, predominio en el 10 % justo, ventanas de 5 minutos, 30.000 eventos al azar contra una cuenta aparte | 16 ok en C# |
| Dos implementaciones | Armador del indicador (C#) contra `tools\footprint.py` sobre la captura sintética de 30.000 filas, con 4 juegos de parámetros | 1.117, 1.009, 1.994 y 427 zonas iguales en los 21 campos; control negativo (mínimo 21 en vez de 20) detectado |
| Datos reales | Lo mismo con cada tick del 24/11 (`footprint_nucleo_zonas_2026-11-24_u700.txt`) | 23 = 23 zonas con mínimo 700 (29.330 contratos); probado también con 400: 327 = 327 |
| Dentro de NinjaTrader | Registro `footprint_zonas_MNQ_DEC26_m1_f4_u700.csv` de la gráfica contra los ticks del disco (`footprint_contraste_zonas_MNQ_DEC26_m1_f4_u700.txt`), 10.373.032 ticks del 24/11 al 30/11 a las 20:47 | 85 = 85 zonas, iguales en los 21 campos, vida incluida: 81 probadas y 4 sin probar (a las 18:33 eran 76 y 9) |
| El dibujo | A la vista, por el usuario | En la captura de la gráfica que mandó el usuario el 01/12 (sesión regular, hasta las 12:55) se ven bandas ámbar finas con su etiqueta contra el borde derecho: 4.644, 1.492 y 1.438 contratos; el panel decía "114 cargadas, 7 sin probar, a la vista 6". El usuario no comentó las zonas: pidió menos texto en general |

Cada zona queda en `evidencia\footprint_zonas_<instrumento>_m<minutos>_f<ticks>_u<contratos>.csv`: hora del minuto, banda, filas, contratos, ventas, compras, predominio, estado, cuándo se alejó, para qué lado quedó el precio, cuándo volvió y cuántos minutos tardó. Se reescribe entero una vez por minuto.

## Delta y delta acumulado — `DELTA-v0.1`, indicador `MNQDelta` 0.1.0 (06/12/2026, ~20:40 ART)

**Pedido del usuario (06/12):** «vamos con el delta, dale, a ver si lo podemos agregar a la gráfica; lo que sí me tenés que explicar cómo funciona». Armado y probado; se instaló a las 20:11 ART, con el visto bueno del usuario (instalar recompila y puede deshabilitar el bot). Es un dato para leer en la gráfica; **no es una señal**.

**Qué es.** El delta de una vela = contratos comprados al ask − vendidos al bid (agresivos). El delta acumulado suma esos eventos, uno por uno, desde el inicio de su tramo. Se dibuja en su propio panel, debajo del precio.
- **Lado de cada evento:** el mismo de la huella (FP-v0.1): precio ≤ bid = venta, ≥ ask = compra, cualquier otro caso (sin cotización, cruzada, adentro del spread, cotización sintética) = sin lado, que no mueve el acumulado.
- **Cuándo vuelve a cero** (hora de Nueva York, fecha operativa CME): propiedad *El acumulado vuelve a cero*. `AperturaYGlobex` (predeterminado): a las 18:00 y a las 09:30; el tramo RTH llega hasta las 17:00. `SoloGlobex`: solo a las 18:00. En la gráfica en hora de Argentina: 20:00 y 11:30 en invierno de Nueva York, una hora antes en verano. El tramo se detecta por el evento; un evento con hora de un tramo anterior se suma en el actual. El primer tramo cargado empieza en cero donde empiezan los datos.
- **Qué muestra:** propiedad *Qué mostrar*. `Acumulado`: línea (apertura / máximo / mínimo / cierre de cada vela se guardan en el registro). `PorVela`: barras con el Δ de cada vela, verdes si compraron más, rojas si vendieron más. Para ver las dos, agregar el indicador dos veces.
- **Texto en la gráfica:** ninguno, salvo un aviso si hay un error o bid/ask sintético (pedido «menos texto», ver *chart-minimal-text*).
- **Fuente:** una serie secundaria de 1 tick propia (la misma regla de ticks que MNQFootprint y MNQBigTrades). **Costo sin medir:** es una serie de ticks más en la gráfica; si la carga se nota, la salida es sacar un indicador o unificarlo con MNQFootprint.
- **Registro:** `evidencia\delta_grafica_<instrumento>_<velas>[_sesion].csv` (+ `_estado.txt`): una fila por vela cerrada con compras, ventas, sin lado, Δ y acumulado de apertura, máximo, mínimo y cierre, y el volumen de la vela de la gráfica como control.

**Verificado fuera de NinjaTrader (`mnq.ps1 probar`, paso nuevo [3ac]; TODO OK, precompilación de 324 archivos con 0 errores):**
- `DeltaCheck` (C#): 26 pruebas con eventos sintéticos hechos a mano: lado, Δ, acumulado evento por evento, apertura / máximo / mínimo / cierre de cada vela, reinicio a las 09:30:00 y a las 18:00:00 de Nueva York, la hora de la pausa y el tramo RTH hasta las 17:00, el modo `SoloGlobex`, verano de Nueva York, hora que retrocede, índices repetidos, inválidos, cotización sintética y la fila del registro. `delta.py` (Python, escrito aparte): 18 pruebas.
- Captura sintética de 51.382 eventos con los límites de las 09:30 y las 18:00 en invierno y en verano, saltos de hora y un bloque de cotización sintética: el núcleo en C# y `delta.py` coinciden en todos los campos de todas las velas con velas de 1 y de 5 minutos y los dos modos (6 y 3 reinicios). Control negativo (C# con un modo contra Python con el otro): detectado.
- **Con cada tick real del 24/11** (3.731.347 eventos, 3.969.128 contratos, 1.380 velas de 1 minuto, ticks del disco de NinjaTrader): C# y Python coinciden en todos los campos con `AperturaYGlobex` (1 reinicio, acumulado final de la última vela +8.282 en el tramo RTH) y con `SoloGlobex` (sin reinicios, acumulado final −3.306). Reportes: `evidencia\delta_nucleo_2026-11-24_m1_modo0.txt` y `_modo1.txt`.

**Verificado dentro de NinjaTrader (06/12, 20:13 a 20:18 ART):** el usuario compiló con F5 y agregó *MNQDelta* a la gráfica de 1 minuto de MNQ DEC26. El registro de la gráfica (`delta_grafica_MNQ_DEC26_1_Minuto.csv`) contra los ticks del disco (`mnq.ps1 delta`, `evidencia\delta_contraste_grafica_MNQ_DEC26_1_Minuto.txt`): **5.519 velas históricas iguales en todos los campos** (compras, ventas, sin lado, Δ, acumulado de apertura, máximo, mínimo y cierre, fecha operativa, tramo y hora), 0 distintas, 0 sin ticks, 0 solo en el disco; sesiones del 01/12 al 04/12, 13.147.438 ticks, sin lado 0,008 %. La suma de contratos de cada vela es igual al volumen de la vela de la gráfica en 5.519 de 5.519. El indicador procesó 13.185.134 eventos, 5.533 velas, sin errores ni bid/ask sintético, y 8 reinicios del acumulado. A las 16:00 de Nueva York del 04/12 el acumulado da −6.990, el mismo número que sale por otro camino (los deltas del registro de la huella).

**No verificado:** el dibujo (cómo se pintan la línea y las barras, el cambio de color por vela, el aviso: lo tiene que mirar el usuario) y el costo de una serie de ticks más (NinjaTrader pasó de unos 840 MB a las 19:49 a 1,2 GB después de agregarlo, pero ese número no se puede atribuir solo al indicador: se reinició la gráfica y se cargaron datos). En vivo todavía no corrió (mercado recién abierto).

**Cómo se instaló:** `mnq.ps1 instalar` copia `DeltaCore.cs` y `MNQDelta.cs` (20:11 ART, con el visto bueno del usuario); en NinjaTrader, compilar y agregar *MNQDelta* a la gráfica de 1 minuto. No instalar con una operación abierta ni con la estrategia habilitada: NinjaTrader recompila y la deshabilita.

**Qué no dice.** El delta acumulado describe quién agredió; no dice qué viene. Que no acompañe a un máximo o mínimo del precio (**divergencia**) se midió aparte (*Divergencia — DIV-v1*, ficha fijada antes de ver resultados): 48 % de reversión con divergencia contra 51 % con confirmación, NO VALIDADO. **Por eso la gráfica no marca divergencias.**

**Versión 0.1.1 (06/12, ~20:45 ART, sin instalar):** al empezar un tramo nuevo el acumulado vuelve a cero y la línea de 0.1.0 unía el cierre del tramo anterior con esa apertura (en la captura del usuario, un salto vertical de −8.100 a cero). Ahora los tramos pares van en un plot y los impares en otro (*Delta acumulado* y *Delta acumulado (tramo siguiente)*, con el mismo aspecto: el segundo copia el color y el ancho del primero al cargar). NinjaTrader no dibuja entre un punto con valor y otro sin valor, así que la línea queda cortada. `DeltaSeries.TryStateAt` devuelve además el tramo de la vela (una vela sin eventos conserva el de la última con datos); una prueba nueva en `DeltaCheck` (27 en total). El escalado del panel sigue incluyendo todo lo que se ve: con el tramo de ayer a la vista, el de hoy se ve aplastado hasta que ese sale de la pantalla.

**Falla de la 0.1.1 y corrección 0.1.2 (06/12, 20:50 a 21:00 ART).** Instalada la 0.1.1 y recargada la gráfica (F5), el panel quedó vacío (captura del usuario: eje de 0 a 0,2). Causa, que dejó el propio indicador en `delta_grafica_MNQ_DEC26_1_Minuto_estado.txt`: `error=.IsValidDataPoint no puede ser usado en una ejecución de series con MaximumBarsLookBack.TwoHundredFiftySix`. Mi código llamaba a `IsValidDataPoint` sobre dos `Series<double>` para saber el tramo de la vela anterior; compila y las pruebas fuera de NinjaTrader no lo pueden ver, pero NinjaTrader lo rechaza al correr. El indicador seguía procesando ticks (13.245.473 eventos, 5.571 velas), solo fallaba al fijar el valor de cada vela, y el aviso de error estaba en el lugar equivocado (al final de la función que fallaba), por eso no se vio nada en pantalla. 0.1.2: la decisión de plot pasa a una clase del núcleo, `SegmentSplitter`, que guarda su propio estado sin series de NinjaTrader (4 pruebas nuevas en `DeltaCheck`, 31 en total); un error sale ahora siempre en pantalla desde el `catch`; y `probar` tiene un control estático nuevo, [1c], que rechaza `.IsValidDataPoint(` en `src\` (con control negativo). **Lección:** todo lo que toca la API de NinjaTrader y no está en el núcleo solo se verifica en NinjaTrader; hay que mirar el `_estado.txt` (`error=`) apenas se recarga una gráfica.

## Volumen AMT — `VOL-v1` (reglas fijadas antes de cargar la historia)
`tools\volumen_amt.py`. **No necesita licencias.** Lo que cobra NinjaTrader es el paquete Order Flow+, que acá no se usa: el volumen de cada precio por minuto lo guarda MNQDataProbe. El volumen histórico coincide 99,8 % con el vivo. Lo que no está validado en histórico es el **delta**, por calidad de datos, no por licencia.

**Escala:** el 23–25/11, MNQ tuvo un rango mediano de 1 minuto de 31 a 42 puntos y un rango RTH de 500 a 1.100 puntos. Por eso los nodos usan medidas relativas, fijadas midiendo solo esa escala.

| Estudio | Regla |
|---|---|
| **Volumen en la sonda** | Primera barra de 5 min del día que sale del VA previo (VAH + 4 ticks / VAL − 4 ticks, como H1), una por lado. |
| | RVOL = su volumen / mediana del mismo tramo de 5 min en las 10 sesiones COMPLETAS anteriores (mínimo 5). **POCO** < 1 ≤ **MUCHO**. |
| | Desenlace como H1: RECHAZO si esa barra o una de las 6 siguientes cierra dentro del VA; ACEPTACIÓN con 7 afuera. |
| | AMT espera más rechazo con POCO. También separa las operaciones H1 por la clase de su sonda; el backtest simula la variante H1-V. |
| **Nodos del perfil previo** | Perfil RTH del día anterior en 100 tramos (rango / 100, mínimo 1 punto), suavizado con 5 tramos. |
| | **HVN**: máximo dentro de ± 10 tramos y ≥ 1,25 × la mediana. **LVN** (zona fina): mínimo dentro de ± 10 tramos y ≤ 0,5 × la mediana. Sin los 10 tramos de cada punta. **NEUTRO** (control): 1 de cada 5 tramos, lejos de nodos. |
| | Primer toque de cada nivel en la RTH siguiente. Carrera de R = 2 × el rango mediano de 1 minuto del día anterior, en 30 minutos. **FRENA** si vuelve R por donde vino antes de cruzar R; **ATRAVIESA** al revés. Si ambas pasan en el mismo minuto, es AMBIGUO y se excluye. |
| | AMT espera: frena más en HVN que en NEUTRO, y menos en LVN. |
| Lectura | Tasas con IC 95 % de Wilson. Con menos de 30 casos por grupo es solo descriptivo. Con esta escala salen 1–2 HVN y 0–1 LVN por perfil, así que los LVN pueden quedar cortos. |

## Lucid — plantillas ATM y guardián (LucidFlex 25K y 50K)
Cuentas del usuario (27/11): 2 de 50K y 1 de 25K, las tres con DLL y consistencia 40 %.

**Reglas usadas** (ayuda oficial de Lucid, artículos de agosto–octubre de 2026, releídos el 27/11; están en `src\LucidCore.cs`):

| Regla | 25K | 50K | Cómo la usa el guardián |
|---|---|---|---|
| MLL (bajo el mayor saldo de **cierre**) | USD 1.000; al cerrar por encima de 26.100 queda fijo en 25.100 | USD 2.000; al cerrar por encima de 52.100 queda fijo en 50.100 | Distancia en vivo y "si saltan los stops" |
| Objetivo de la evaluación | USD 1.250 | USD 3.000 | Avance y consistencia |
| Tamaño en la evaluación | 2 minis / 20 micros | 4 minis / 40 micros | Suma de posiciones (1 mini = 10 micros) |
| Escalado en la fondeada | 10 micros (< 1.000 de ganancia), 20 (desde 1.000) | 20 / 30 / 40 micros (< 1.000 / < 2.000 / desde 2.000) | Según la ganancia al último cierre |
| DLL (opcional; corte blando hasta las 18:00 ET) | USD 600 | USD 1.200 | Pérdida del día contra el saldo de inicio del día |

Los montos del DLL vienen de sitios de terceros: la ayuda de Lucid no los publica. Hay que confirmarlos en el panel de Lucid de cada cuenta.
| Horario | Flat a las **16:45 ET (18:45 ART)**; reabre 18:00 ET. Feriado: antes del cierre del mercado | Aviso a 30 min, alerta a 15 min, y alerta si hay posición fuera de horario |
| Consistencia (evaluación) | Mejor día / ganancia total ≤ 40 % (50 % con agregado). Si se supera, el pase se demora | Mejor día registrado o cargado a mano |
| Automatización | Permitida; el trader responde por los errores. Microscalping (más del 50 % de la ganancia en operaciones de ≤ 5 s) y HFT, prohibidos | El trailing mueve el stop de a 4 ticks para no generar tráfico de órdenes |

**Plantillas ATM** (`mnq.ps1 atm`). Montos brutos y **solo para MNQ**. En las dos cuentas el riesgo es el 12,5 % del MLL.

**Desde el 21/12/2026 las seis plantillas son SIN trailing** (pedido del usuario: «el trailing tiene que estar cuando el bot está activo … si no está activo el bot, no tiene que existir un trailing porque me perjudica en la operación manual»). Stop y objetivo fijos: el stop se mueve solo si el usuario lo mueve a mano. Son las plantillas de la operación MANUAL: el bot no las usa (desde la 0.7.0 pone su propio stop y lo mueve con su regla), así que el trailing del bot sigue igual. Escritas el 21/12 a las 14:59 ART con `mnq.ps1 atm` (`AtmLucid --sin-trailing`; respaldo de las anteriores en `backups\20261221_145930-atm\`); la única diferencia con las anteriores es el bloque `<StopStrategy>` del tramo, que ya no está (el mismo formato que NinjaTrader escribe para un stop fijo, como `LucidATM`). Releídas con las clases de NinjaTrader: COINCIDEN. Una operación que ya estaba abierta sigue con lo que tenía; si NinjaTrader las sigue mostrando con trailing, hay que reiniciarlo. Las mediciones del 16/12 (TRAIL-v1 y otras ocho salidas) no encontraron una salida mejor que el 50 % en las dos cuentas: es una decisión del usuario para su operación manual, no un resultado medido.

| Plantilla | Cuenta | Pierde / gana | Stop | Objetivo | Se mueve a favor |
|---|---|---|---|---|---|
| `Only50K x2` | 50K | 250 / 350 | 250 ticks (62,5 pts) | 350 ticks | no (hasta el 21/12: a +175 ticks) |
| `Only50K x5` | 50K | 250 / 350 | 100 ticks (25 pts) | 140 ticks | no (hasta el 21/12: a +70 ticks) |
| `Only50K x10` | 50K | 250 / 350 | 50 ticks (12,5 pts) | 70 ticks | no (hasta el 21/12: a +35 ticks) |
| `Only25K x1` | **25K** | 125 / 175 | 250 ticks (62,5 pts) | 350 ticks | no (hasta el 21/12: a +175 ticks) |
| `Only25K x2` | **25K** | 125 / 175 | 125 ticks (31,25 pts) | 175 ticks | no (hasta el 21/12: a +87 ticks) |
| `Only25K x5` | **25K** | 125 / 175 | 50 ticks (12,5 pts) | 70 ticks | no (hasta el 21/12: a +35 ticks) |

- **Movimiento a favor (hasta el 21/12; `Get-AtmArgs -ConTrailing` lo sigue generando y `probar` [3f] lo controla):** al ganar el 50 % del objetivo (USD 175 en las 50K, 87,50 en la 25K), el stop pasaba a la entrada + 1 tick y desde ahí seguía al precio a la misma distancia, de a 4 ticks.
- **Cuál usar:** la plantilla cuyo stop quede detrás de la estructura. El monto en USD es el mismo en las tres.
- **En NQ:** la misma plantilla arriesgaría USD 2.500, más que el MLL. El informe lo marca.
- **En la 25K, solo `Only25K`:** con las de 50K, USD 250 sería el 25 % del MLL de 1.000 y cuatro stops seguidos la quemarían. Si el guardián de la 25K tiene *Riesgo por operación* = 125 y se abre una posición con un stop de 250, da alerta: "¿plantilla de otra cuenta?".
- **Consistencia (40 %):** al llegar al objetivo, el mejor día puede ser de hasta USD 500 en la 25K y USD 1.200 en las 50K. Con `Only25K` caben 2 ganadoras por día (350) sin pasarse.
- **Escritura:** los tramos se escriben y se releen con las clases y el serializador de NinjaTrader 8.1.9.1. El resto de la plantilla es copia de `LucidATM`, guardada en `tools\atm_base.xml`. Solo se escriben archivos que empiezan con `Only50K x` u `Only25K x`; las demás plantillas no se tocan ni se borran.

**Guardián `MNQLucidGuard`** (indicador; se agrega a cualquier gráfico de MNQ):
- Lee saldo, P&L, posiciones y stops de la cuenta elegida. Muestra:
  - MLL y distancia;
  - DLL restante;
  - pérdida si saltan los stops;
  - micros contra el máximo;
  - si **cabe otra operación** de USD 250 más USD 20 de margen;
  - minutos hasta el flat;
  - avance del objetivo y consistencia.
- Los avisos ALTO disparan una alerta de NinjaTrader con sonido: sin stop, stop que arriesga más del 110 % del *Riesgo por operación* (plantilla de otra cuenta), tamaño, horario, MLL o DLL alcanzado y "NO ENTRAR".
- **No envía, cancela ni modifica órdenes, ni cambia la cuenta.** `probar` lo controla en cada ejecución.
- **Saldo de inicio del día:** por orden de prioridad, el valor manual, el SOD del proveedor, el último cierre registrado o "saldo − realizado". El panel dice cuál usó.
- **Mayor cierre:** el guardián lo registra solo cuando NinjaTrader está abierto entre las 16:45 y las 18:00 ET. Para lo anterior, cargar a mano "Mayor saldo de cierre" y "Mejor día" desde el panel de Lucid.
- **Varias cuentas:** un guardián por cuenta, en el mismo gráfico. Cada uno con su *Cuenta*, *Plan*, *DLL*, *Nombre corto* (por ejemplo 50K-A, 50K-B, 25K) y una *Posición del panel* distinta. Los paneles, las alertas y el registro de cierres van separados por cuenta.
- Las cuentas reales se muestran enmascaradas: 3 primeros y 2 últimos caracteres, por ejemplo `LFE***42`.

**Guardián 0.3.0 (29/11): ¿qué protección tiene realmente cada posición?** El panel separa tres preguntas:

| Renglón | Pregunta | De dónde sale |
|---|---|---|
| `1) Otra operación:` (SÍ / NO) | ¿La cuenta admite otra operación según sus límites? | MLL, DLL, tamaño y horario, y que lo abierto tenga cobertura COMPLETA. Si es NO, dice por qué. |
| `2) Cobertura:` | ¿Qué cantidad de la posición tiene un stop activo verificable? | Solo las órdenes observables de la cuenta y del contrato de la posición. |
| `3) Riesgo al stop:` | ¿El riesgo observado coincide con lo previsto para la 25K o la 50K? | Estimación: precio promedio contra el stop, sin deslizamiento ni comisión. |

- **Cuándo un stop cubre** (`CoverageCalc` en `src\LucidCore.cs`): StopMarket o StopLimit de la **misma cuenta** y el **mismo contrato**, del **lado de salida** (venta si la posición es larga, compra si es corta), con cantidad pendiente (cantidad − ejecutada) y en un estado activo de NinjaTrader:
  - Accepted, Working, TriggerPending o PartFilled;
  - ChangePending o ChangeSubmitted: sigue cubriendo, con aviso de que el precio puede cambiar.

  **Elegir una plantilla ATM no acredita cobertura:** sin órdenes observables, la cobertura es AUSENTE.
- **Cuatro estados:**

  | Estado | Cuándo |
  |---|---|
  | COMPLETA | Los stops activos cubren toda la posición. |
  | PARCIAL | Cubren una parte, por ejemplo 1 de 2. |
  | AUSENTE | No hay stop activo. Si el último stop fue cancelado o rechazado, lo dice con la hora. |
  | NO VERIFICABLE | Hay stops en alta o cancelación sin confirmar (Initialized, Submitted, AcceptedByRisk, CancelPending, CancelSubmitted, Unknown) y sin ellos no se llega a cubrir; o la cuenta está desconectada. |
- **Avisos aparte:**
  - stops de otra cuenta, que se ignoran;
  - stops en otro contrato, por ejemplo en el rollover;
  - stops del mismo lado que la posición, que no protegen;
  - stop por más cantidad que la posición;
  - stop límite, que puede no ejecutarse;
  - vínculo observable: OCO con un objetivo (bracket de ATM), OCO sin objetivo o stop suelto.
- **Riesgo contra la cuenta:** desde la 0.3.2 (30/11) se compara con lo previsto del **plan elegido**. Antes se comparaba con *Riesgo por operación*: con el plan en 25K y el riesgo en 250, el renglón decía "previsto 25K USD 250: dentro de lo previsto". Si hay cobertura y el riesgo supera el 110 % de lo previsto, se muestran las dos cosas: "COMPLETA" y "EXCEDE".
- **Riesgo previsto de cada plan:** el 12,5 % del MLL, es decir 250 en la 50K y 125 en la 25K.
- **Transición que el guardián no resuelve solo:** si se cambió el *Plan* pero no el *Riesgo por operación* (por ejemplo, 25K con 250), aparece un aviso de configuración.
- **Pruebas:** 30 casos nuevos en `tests\LucidTests.cs` (141 en total), entre ellos:
  - 2 micros con stop para 1;
  - stop cancelado y stop rechazado;
  - orden de otra cuenta en el mismo contrato;
  - la misma posición en la 25K y en la 50K;
  - el cambio de plan sin cambiar el riesgo;
  - las transiciones.
- **Ensayos de Sim101 (manuales, con el mercado abierto; el guardián solo lee).** Lo esperado de cada uno, exactamente como lo arma el panel *Compacto* con una posición abierta (sin posición y sin avisos, desde la 0.3.3 es un solo renglón), está en `evidencia\guardian_sim101_esperado.txt` (`build\LucidTests.exe --sim101`; 9 comprobaciones en `probar`).

  | Ensayo | Cómo hacerlo en Sim101 | Cubierto | Alerta |
  |---|---|---|---|
  | 1 | Comprar 2 MNQ a mercado sin ATM; poner un stop de venta por 1 debajo del precio | 1 de 2 (PARCIAL) | "MNQ largo: stop activo solo para 1 de 2 (1 sin cubrir)" |
  | 2 | Cancelar ese stop | 0 de 2 (AUSENTE), "último stop CANCELADO (hora)" | "MNQ largo SIN stop activo: 2 sin cubrir" |
  | 3 | Poner un stop de venta por 2 **arriba** del precio (Sim101 debería rechazarlo) | 0 de 2 (AUSENTE), "último stop RECHAZADO (hora)" | la misma |
  | 4 | Cerrar; entrar con la ATM Only50K x2; arrastrar el stop o esperar el trailing | 2 de 2 (COMPLETA, OCO con un objetivo); durante el cambio "(ChangeSubmitted) · stop en modificación"; nunca AUSENTE | ninguna |
  | 5 | Con Only50K x5 abierta, pasar el guardián de 50K a 25K (primero sin tocar el riesgo, después con 125) | 5 de 5 (COMPLETA) | "riesgo al stop ≈ USD 250,00 (estimado) excede lo previsto para la 25K (USD 125,00)"; sin tocar el riesgo, además el aviso de configuración |

- **Pendiente:**
  - hacer esos ensayos y anotar, en cada uno, la cantidad cubierta y la alerta que se vio;
  - el renglón "al MLL" de Sim101 depende de su saldo (unos 100.000), no de una 50K.

## Panel de seguimiento — `panel\` (06/12/2026)

Backend (FastAPI) y frontend (web, sin librerías externas) para seguir las cuentas y el bot. **No es un estudio ni cambia ninguna regla**: es una vista de lo que ya se escribe. Se levanta con `mnq.ps1 panel` (abre `http://127.0.0.1:8765/`; `-Puerto N` para otro puerto). Guía de uso corta en `panel\LEEME.md`.

- **De dónde lee (solo lectura):** `evidencia\bot_h2_operaciones_*.csv` y `bot_h2_senales_*.csv` (el bot los reescribe enteros en cada cambio) y los cierres de la guardia (`Documentos\NinjaTrader 8\MNQAMT\lucid_cierres_<código>.csv`). No habla con NinjaTrader, no lee archivos de conexión ni identificadores de cuenta (solo alias) y no envía ni cambia órdenes.
- **Qué escribe:** únicamente `panel\datos\cuentas.json` (las cuentas y los cierres de saldo que cargue el usuario).
- **Origen de cada fila del bot:** *Tiempo real* (orden en una cuenta), *Ensayo* (Sim101/Playback101), *Sombra* (cuenta `OBSERVAR`: el bot solo mira) e *Historia* (días que el gráfico reprocesó: `modo = HISTORICO`). **Solo suman al saldo estimado de una cuenta las operaciones cerradas de tiempo real o ensayo, de esa cuenta, desde la fecha que el usuario elija al cargarla y posteriores a su último cierre.** Una misma señal simulada existe con cada plan (125/175 y 250/350): el gráfico por día muestra un plan a la vez para no duplicarla.
- **Reglas de cuenta (espejo de `LucidRules.Flex` en `src\LucidCore.cs`):** el límite (MLL) sube con el mayor saldo de cierre y se bloquea en inicial + 100; un nivel leído a mano vale hasta que un cierre posterior lo supere; consistencia = mejor día ÷ ganancia total contra el tope de la cuenta; el bot opera solo con margen ≥ 1,2 × el riesgo del plan (300 en 50K, 150 en 25K, como `BotAccounts.EntryLock`). Estado: *quemada* (saldo ≤ límite), *margen muy bajo* (< 25 % del MLL), *a cuidar* (< 50 %) o *en orden*; *objetivo cumplido* solo con consistencia dentro del tope. Esos umbrales de 25 % y 50 % son una elección de presentación, no una regla de Lucid.
- **Lo que no ve:** las operaciones manuales (Chart Trader) no llegan solas; se reflejan al cargar el saldo de cierre del día. El DLL del día solo cuenta lo que hizo el bot. Los cierres automáticos dependen de que la guardia esté en un gráfico de esa cuenta.
- **Seguridad local:** escucha solo en `127.0.0.1`, rechaza cualquier `Host` ajeno y exige el encabezado `X-Panel` en toda escritura (una página web cualquiera no puede modificar las cuentas).
- **Verificado:** `python panel\autoprueba.py` (la corre `mnq.ps1 probar`, paso [3ae]): 151 verificaciones con datos SINTÉTICOS (lectura y duplicados, reglas del límite, consistencia, saldo estimado, validación y seguridad de la API). Probado además en Chrome con clics reales (agregar, editar, cargar y quitar un cierre, filtros, tema claro y oscuro) sobre datos sintéticos, y arrancado contra los datos reales sin escribir nada. **No verificado:** el panel con operaciones reales de una cuenta (todavía no hay ninguna) y otro navegador que no sea Chrome.

## Evidencia y resultados hacia atrás
| Ítem | Resultado |
|---|---|
| Proveedor | Tradovate (`TradovateOptions`). Timestamp del proveedor con resolución de 1 ms; latencia mediana ~170 ms. |
| Compilación en NinjaTrader | v0.1–v0.5.0 PROBADA con F5 (v0.5.0: 27/11 11:22, ya generó `_minutos.csv` y `_niveles_nt.csv`). MNQLucidGuard v0.1.0 PROBADA con F5 (27/11 18:36; el DLL compilado contiene sus tipos). **v0.2.0: pendiente F5** (precompilación externa: 0 errores). |
| H1-v2 y MNQH1 | `H1Core.cs` (C#) y `fase_b.py` coinciden en 1.000 días sintéticos al azar: 181 señales, todos los campos. El control negativo detecta 1 tick de diferencia. MNQH1 precompila sin errores (la precompilación encontró y corrigió un choque de nombres con el `VolumeProfile` de NinjaTrader). **Pendiente:** F5 y verlo en la gráfica; contraste de la gráfica real con el backtest. |
| Backtest en la gráfica | El lector de `MNQBacktest` (C#) lee la muestra que escribe el backtest (Python): 17 comprobaciones. **Pendiente:** ver `MNQBacktest` dibujar en un gráfico de muchos días. |
| MNQHistoria (28/11) | Corrió dentro de NinjaTrader. Primera carga: 36 días, 72,5 M operaciones, 0 errores, con el hueco de caché de NinjaTrader (ver *MNQHistoria*). Después de *Datos históricos → Descargar*, dos cargas más completaron los días que faltaban: 0 vacíos, 0 errores. Minutos y niveles verificados contra Python en las tres. **Control con datos reales:** 8 perfiles repetidos entre capturas distintas (en vivo, Tick Replay, cargas automáticas) coinciden en todos los campos. Una carga cortada a mano dejó el 15/10 a medias y quedó INCOMPLETO, como corresponde. **Historia: 53 sesiones RTH COMPLETO (14/09 → 25/11), 52 días evaluables.** |
| Días de cierre especial | Corregido el 28/11: una captura cortada la noche anterior quedaba ESPECIAL. Ahora un día especial debe llegar a las 13:00 ET (cierre anticipado más temprano de CME); si no, queda INCOMPLETO. C# y Python iguales, con 4 pruebas nuevas. Los cierres reales vistos: 26/11 12:59:59 y 27/11 13:14:59. La captura de 3 minutos `66606fe9` queda excluida porque NT la escribió con la regla vieja (solo difiere el motivo). **Pendiente:** F5. |
| Verificación de capturas v0.5 | El 28/11 apareció un error del script: la opción `--cerrada` llegaba partida en letras, así que la verificación de niveles fallaba y la de minutos salteaba la última barra. Corregido; se rehicieron los 22 informes: las 21 capturas coinciden. |
| Mapa AMT (MNQMapa) | Nodos HVN/LVN: `MapaCore.cs` (C#) y `volumen_amt.py` coinciden en 300 perfiles al azar más los 3 reales (372 HVN, 177 LVN); el control negativo detecta 1 tick de diferencia. 7 pruebas internas de tramos y apertura. Compiló dentro de NinjaTrader (27/11 21:09). **Pendiente:** verlo dibujar; el dibujo (posiciones, colores, rendimiento) no se puede probar fuera de NinjaTrader. |
| Volumen VOL-v1 | 21 pruebas sintéticas: nodos, ancho relativo, carrera, ambiguos, sondas, RVOL e IC de Wilson. Con la historia actual corre, pero hay muestra insuficiente en todo. |
| Backtest BT-v1 | 22 pruebas sintéticas: plantillas iguales a las de NinjaTrader, elección por estructura, trailing, minutos ambiguos, MLL con bloqueo, DLL, consistencia y un caso de punta a punta con archivos. `fase_b.py` reorganizado: sobre la historia real da las mismas operaciones y días. **Con 52 días evaluables (28/11), ver *Primer backtest con el contrato completo*.** |
| Lucid: reglas y plantillas | 111 pruebas sintéticas: MLL y bloqueo (25K y 50K), DLL, horario ET con cambio de hora y feriado, stops, plantilla equivocada, escalado, consistencia y montos. Las 6 plantillas se releyeron con las clases de NinjaTrader: coinciden, y cada juego cumple las reglas de su cuenta. Un prefijo ajeno se rechaza. El usuario vio el guardián en Sim101 con el mercado cerrado. **Pendiente:** operación en Sim101 con el mercado abierto (movimiento del stop) y comparar el guardián con el panel de Lucid. |
| Vivo (L1, Last, L2) | PROBADO. 0 descartes en todas las capturas. |
| Barridos | ~22 % del volumen queda fuera de la cotización y ~98 % de eso son barridos. C# y Python: 0 diferencias. |
| Control vivo vs vivo (dos gráficos a la vez) | 7.266 operaciones: **100 %** en timestamps, cotización, delta estricto y con barridos. |
| Tick Replay 4 días (12,7 M operaciones) vs vivo | Cobertura 99,80 %. Timestamps ±1–3 ms. Bid/Ask no sustituido, pero igual al que NT reescribe en los barridos. Delta: 98,3 % de acuerdo por operación, pero ~20 % de error en el total → **NO VALIDADO**. |
| Calidad RTH | 24 y 25/11 sin huecos ≥ 2 s. 23/11: 25 s sin operaciones a las 09:30 (no explicado). |

**Prueba fuera de muestra con MNQ 09-26** (29/11). `MNQHistoria` cargó el contrato anterior desde un gráfico de MNQ 09-26: 66 días pedidos, 62 con datos, 0 errores, 132 M operaciones, 1,36 M segundos. Del 12/06 al 26/06 el servidor entregó días sueltos (la falla de caché de NinjaTrader cortó los miércoles: 16/06 y 24/06 INCOMPLETO; 17, 18, 25 y 26/06 vacíos). Desde el 29/06 lee del disco. **Historia: 110 sesiones RTH COMPLETO (57 de septiembre y 53 de diciembre), segundos verificados 110 de 110; 104 días evaluables.** El paso de un contrato al otro (11/09 → 14/09) queda excluido.

| Setup | MNQ 12-26 | MNQ 09-26 (fuera de muestra) | Lectura |
|---|---|---|---|
| H1-v2 rechazo | 1 señal | 5 señales; 4 sin plantilla que cubra la estructura | No operable |
| H2-v1 aceptación afuera (setup, R) | 13 oper., +0,37 R | 20 oper., **+0,34 R** (IC −0,27 a +0,94) | **Se repite.** Juntos: +0,35 R, azar ≥ real 3 %. Menos de 30 por contrato: no validado |
| H2 · plantillas 50K (stop al 50 %) | 0,00 (7 de 13) | **+920,00** (14 de 20, 70 %) | Total +920, ninguna ventana quemada |
| H2 · plantillas 25K (stop al 50 %) | +108,50 (8 de 13) | **+753,50** (15 de 20, 75 %) | Total +862, azar ≥ real 5 % |
| H3-v1 rotación (setup, R) | 33 oper., −0,24 R | 34 oper., **−0,40 R** | **Pierde.** Juntos: −0,32 R (IC −0,61 a −0,02); quema la 50K en el día 50. Descartado tal como está |

**Variante T60 en MNQ 09-26** (la prueba que decide, fijada antes de verla), total en USD 50 % → 60 %: H2 50K +920 → **+1.105**; H2 25K +753,50 → **+563**; H3 50K −1.744,50 → −1.511,50; H3 25K −640 → −446,50. **Mixto otra vez:** en H2 mejora la 50K y empeora la 25K. No hay motivo para cambiar las plantillas: siguen al 50 %.

**Volumen (VOL-v1) con los dos contratos:** rechazo con POCO 45 % y con MUCHO 45 %. Frena en HVN 48 %, NEUTRO 39 % y LVN 33 % (muestra chica): va en la dirección que espera AMT, sin llegar a ser distinto del azar.

**Backtest con el contrato completo y barras de 1 segundo** (28/11 16:45; MNQ 12-26 del 15/09 al 25/11, 52 días evaluables; las 37 fechas con señal tienen segundos verificados; comisión supuesta USD 1,00 por MNQ). Descriptivo: ninguna regla se ajustó con estos números.

| Setup | Señales | Media por operación (IC 95 %) | Azar ≥ real | Plantillas 50K | Plantillas 25K |
|---|---|---|---|---|---|
| H1-v2 rechazo | 1 en 52 días | — | — | No operable: stop estructural de 179 pts | ídem |
| H2-v1 aceptación afuera | 13 | +0,37 R (−0,33 a +1,07) | 26 % | 0,00 (7 de 13 ganan) | +108,50 |
| H3-v1 rotación | 33 | −0,24 R (−0,67 a +0,21) | 85 % | +120,50 (15 de 29) | −1,00 |

- **Corrección respecto de la primera lectura con minutos** (misma tarde, ver historia del README): "H3 quemó la 50K" (−1.743,50) y "en H2 la dirección parece importar (azar 3 %)" eran **efectos de medir con minutos**.
  - Con el stop móvil, la regla conservadora "si el minuto movió el stop y también lo tocó, salió ahí" castigaba de más. En H3 50K cambiaron 9 de 29 operaciones, todas a favor.
  - En H2, el espejo de cada operación también salía stop en los minutos ambiguos, y eso inflaba la diferencia con el azar.
  - Los segundos también empeoraron alguna operación: el 18/11, H2 50K pasó de objetivo a stop movido, porque con minutos se miraba el objetivo antes de mover el stop.
- **Lectura actual:** ninguna regla muestra ventaja; todo queda cerca de cero y dentro de lo que da el azar. H3 a nivel setup no cambió con segundos (no tenía minutos ambiguos): media negativa, azar ≥ real en el 85 %.
- **Ambiguos que quedan:** H2 1 de 13 a nivel setup (08/10: entrada, stop y objetivo dentro del mismo segundo de un minuto de 115 pts) y 1 por cuenta con plantillas; H3, ninguno.
- **Volumen (VOL-v1):** rechazo con POCO 38 % y con MUCHO 44 %; frena en HVN 39 %, NEUTRO 41 % y LVN 36 %. Lo que espera AMT no aparece en esta muestra.

**Variante T60 sobre MNQ 12-26** (el mismo contrato donde se vio el 50 %, así que solo orienta). Total en USD, 50 % → 60 %:

| | H2 50K | H2 25K | H3 50K | H3 25K |
|---|---|---|---|---|
| Total | 0,00 → **+250,00** | +108,50 → +119,50 | +120,50 → +55,00 | −1,00 → **−232,50** |

- **Resultado mixto:** mejora H2 y empeora H3.
- Con el 60 % sube la ganancia media, pero también la pérdida media, porque menos operaciones llegan a proteger el stop. El acierto necesario para no perder casi no cambia (50–57 %).
- Ninguna cuenta se quema en ninguna ventana con ninguna de las dos.
- **Pendiente:** el contrato MNQ 09-26, que decide.

**Segundos verificados con datos reales:** 53 de 53 sesiones RTH COMPLETO. Contra la captura de Tick Replay del 23 al 26/11, reconstruida en Python desde sus operaciones: 81.851 segundos idénticos, 0 diferencias (`evidencia\segundos_control_tickreplay.txt`). Entre capturas, 110 perfiles repetidos coinciden salvo el VWAP de la sesión completa del 23/11 (0,0004 pts). Ahí hay 2 contratos en 2 minutos del horario extendido (08:43 y 16:59 ET) que difieren entre dos descargas de NinjaTrader hechas el 26 y el 28/11; probablemente una corrección del proveedor. RTH idéntico.

**Historia consolidada** (`mnq.ps1 historia`, 26/11 23:50; detalle en `historia.txt`):
- En las 7 capturas, los niveles C# coinciden con Python y las barras de minuto C# coinciden con la reconstrucción en Python.
- **Control con datos reales:** los niveles que Python recalcula desde los minutos son idénticos a los que C# calcula operación por operación. Son 12,7 M operaciones, 9 perfiles, en todos los campos.
- Los minutos de esos 4 días ocupan 6,7 MB, contra 3,5 GB de operaciones.

| Fecha operativa | Perfil | Estado | POC | VAH | VAL | VWAP | IB |
|---|---|---|---|---|---|---|---|
| 23/11 | RTH | COMPLETO* | 26850 | 26909.25 | 26724.25 | 26815.72 | 26451–27144 |
| 24/11 | RTH | COMPLETO | 26300 | 26370.25 | 26127.75 | 26241.45 | 26110–26514 |
| 25/11 | RTH | COMPLETO | 25125 | 25760.75 | 25070 | 25519.32 | 25027–25510 |
| 26/11 | RTH | ESPECIAL (Thanksgiving) | 26300 | 26306 | 26261.75 | 26276.28 | 26223–26315.75 |

\* Tiene la anomalía de 25 s a las 09:30; la regla de estado no mira huecos internos.

**Fase B, H1-v1, sobre 23–26/11** (`fase_b_resultados.txt`):
- Hay 2 días evaluables. El 23/11 no tiene referencia y el 26/11 es especial.
- El 24 y el 25 el precio quedó **aceptado debajo del VAL previo**: más de 30 min fuera, sin rechazo. Resultado: **0 operaciones**.
- No hay nada que concluir. Hace falta la historia del paso 2a y, para el flujo, el Market Replay del paso 2b.

## Pasos
**0. Menos texto (instalado y compilado el 01/12 a las 19:51): recargar y mirar.**
1. Sacar una de las dos `MNQBigTrades` de la gráfica: *Indicadores* (Ctrl+I), elegir una de las dos y *Quitar*.
2. Con la gráfica elegida, F5 (recargar NinjaScript), cuando no haya posición abierta: tarda unos 30 segundos y el guardián deja de mirar mientras tanto.
3. Mirar: arriba a la izquierda no tendría que quedar ningún panel; arriba a la derecha, un renglón de H2; abajo a la izquierda, uno del guardián; abajo a la derecha, dos del mapa. Las burbujas, solo con el número.
4. Si algo hace falta de nuevo: *Panel* = Completo en ese indicador.
5. En `MNQFootprint`: *Mostrar las celdas* = No (con las velas juntas no entran; el panel ya no lo avisa).

**0a. MNQFootprint 0.3.0 (instalada y recargada el 30/11 a las 20:36): mirar las zonas que quedaron.**
1. Mirar la gráfica de MNQ 12-26 de 1 minuto. A las 20:53 del 30/11 tenían que quedar 3 rectángulos rellenos, hasta el borde derecho y con etiqueta:
   - 26.909–26.912,75 (30/11 a las 12:33; 3.328 contratos), el único cerca del precio.
   - 26.250–26.253,75 (27/11) y 25.320 (25/11): lejos; hay que alejar el eje de precios para verlos.
   - Durante la sesión van a aparecer más: hasta 5 del día. Cuando el precio vuelve a una, queda 15 minutos como contorno y entra la siguiente.
2. Avisar qué se ve: si aparecen, si son pocos o muchos, si tapan las velas o los niveles de `MNQMapa`, si la etiqueta se lee.
3. Ajustar a gusto en las propiedades, grupo *2. Zonas de volumen grande*: *Zonas a la vista por sesión* (5; 3 = menos; 0 = todas, como antes), *Minutos a la vista después de probada* (15), *Mínimo de contratos por fila* (700; más alto = solo zonas más grandes), *Opacidad del relleno*.
4. Si las celdas de la huella molestan en esta gráfica: *Mostrar las celdas* = No. Las zonas quedan igual.
5. Para leer los números de las celdas: una gráfica aparte, con las velas a unos 60 px y el eje de precios estirado.
6. Después de cambiar algo: `mnq.ps1 footprint` vuelve a comparar el registro de la gráfica con los ticks del disco.

**0b. MNQBigTrades 0.2.2 (instalada el 30/11 a las 16:47): mirarla, medir el vivo y comprobar el libro.**
0. Libro de órdenes: abrir un SuperDOM de MNQ 12-26 y mirar si muestra varios niveles con cantidades. Avisar qué se ve. El panel *Completo* de `MNQBigTrades` dice cuántos eventos del libro llegaron.
1. Mirar la gráfica de MNQ 12-26 de 1 minuto (ya quedó en *Órdenes agrupadas*, umbral 200, pausa 50 ms):
   - que haya pocas burbujas y con números de 200 o más, con su línea vertical y el símbolo a la derecha;
   - pasar el puntero por una: tiene que aparecer el recuadro con `#n`, hora, contratos, ejecuciones y de qué precio a cuál. Si aparece corrido o no aparece, activar *Número y hora junto a cada burbuja* y avisar;
   - legibilidad junto a MNQMapa. Si tapan demasiado: subir el umbral a 300, bajar *Opacidad del relleno*, o quitar *Línea del rango de precios*.
2. Para volver a lo anterior: *Qué marcar* = Ejecución individual.
3. Vivo contra histórico: dejar la gráfica abierta durante la sesión regular. Al día siguiente, con NinjaTrader abierto y la gráfica cargada, `mnq.ps1 bigtrades`: compara las marcas de `…_g200_p50_vivo.csv` con las del disco (`evidencia\bigtrades_contraste_grafica_MNQ_DEC26_g200_p50.txt`, renglón "EN VIVO").
4. Queda pendiente de la 0.1: el contraste de la RTH del 24/11 desde el CSV de la gráfica, en modo *Ejecución individual* con umbral 20 y *Días a cargar* = 7 o más (referencia: 78 en la apertura y 131 en el resto).
5. Si dice "Cobertura: sin ticks antes del …", las velas anteriores no tienen marcas porque NinjaTrader no tiene ticks de esas fechas. Si dice "Registro: lo escribe otra gráfica", hay otra gráfica con el mismo instrumento, umbral y pausa.
6. Después de `mnq.ps1 instalar`, NinjaTrader no siempre compila solo (el 30/11 lo hizo a las 15:42 y no a las 15:58): si `mnq.ps1 estado` dice "FALTA compilar", F5 en el NinjaScript Editor y después F5 en la gráfica.

**1. Lucid: compilar y comprobar** (primero en Sim101):
1. *Nuevo → Editor NinjaScript* → F5 (v0.2.0). Después `mnq.ps1 estado` no debe decir "FALTA compilar".
2. En Chart Trader de un gráfico MNQ:
   - ATM Strategy → `Only50K x5` → *Custom/Edit*;
   - comprobar: 5 contratos, stop 100, objetivo 140 y, en el stop, trailing desde 70 a 69 de a 4;
   - si no aparecen en la lista, reiniciar NinjaTrader.
3. Con el mercado abierto, guardián con *Cuenta* = **Sim101**. Entrar a mano 1 vez en Sim101 con `Only50K x5` y comprobar:
   - que el panel muestre la posición, el stop y "si salta: −USD 250";
   - que el stop se mueva al pasar +70 ticks.
4. Recién después, un guardián por cuenta de Lucid (solo lectura): *Cuenta*, *Plan* (`FlexEvaluacion50K` o `FlexEvaluacion25K`), *Nombre corto*, *Posición del panel* distinta y el DLL real de cada una. En la 25K: *DLL* 600, *Riesgo por operación* 125 y *Objetivo* 175. Cargar también el "Mayor saldo de cierre" de cada una desde el panel de Lucid. Comparar saldo y P&L del día con el panel de Lucid.

**2. Historia y Replay (fin de semana, con el mercado cerrado).**
- La opción "Registrar operaciones históricas" se renombró a **"Registrar CADA operación histórica (GB)"**. Así, el gráfico que la tenía activada vuelve a "no" y no se genera otro archivo de 3,5 GB.

**2a. Más historia para AMT y el backtest.** El camino principal ahora es `MNQHistoria` (ver *El hito*). Lo que sigue es la alternativa manual con Tick Replay, conectado a Tradovate:
0. **Descargar todo de una vez:** *Nuevo → Datos históricos → Descargar*, instrumento **MNQ 12-26**, intervalo **Tick**, tipo **Last**, del **14/09/2026** al **27/11/2026**. Queda guardado en la PC y los bloques de abajo cargan desde ahí, sin pedir datos a internet.
1. Gráfico MNQ 12-26, 1 minuto, con **Tick Replay** marcado en la serie de datos y **rango personalizado**.
2. MNQDataProbe con los valores por defecto.
3. Cargar por bloques que se pisan un día, porque H1 necesita el día anterior y 4 días ya fueron 13 M de operaciones. Al cambiar las fechas el indicador empieza una captura nueva:
   - 13/11 → 27/11;
   - 30/10 → 14/11;
   - 16/10 → 31/10;
   - 02/10 → 17/10;
   - 14/09 → 03/10.
   El 14/09 empieza el contrato 12-26, según la tabla de rollovers que registra el indicador.
4. Al terminar, quitar el indicador (eso cierra los archivos) y ejecutar `mnq.ps1 historia`, `mnq.ps1 faseb`, `mnq.ps1 volumen` y `mnq.ps1 backtest`. `historia` elige la mejor captura de cada fecha.
5. Si salen menos de 30 operaciones, seguir con MNQ 09-26 (12/06 → 14/09) por bloques, si NinjaTrader tiene ticks de esas fechas.

**2b. Market Replay**, para validar el delta en sesiones normales:
1. Revisar que no haya posiciones ni órdenes abiertas en ninguna cuenta (solo mirar; esto no se toca).
2. *Herramientas → Datos históricos → Obtener datos de Market Replay*: MNQ 12-26, fechas **24/11, 25/11, 26/11 y 27/11**.
3. Desconectar Tradovate. Conectar **Playback**: NinjaTrader exige cerrar las otras conexiones. Usar un workspace aparte.
4. Gráfico MNQ 12-26 de 1 minuto **sin** Tick Replay, con MNQDataProbe por defecto ("Clasificar en Market Replay" = sí).
5. En el control de Playback (horas en ART = NY + 2 h), reproducir a la velocidad más alta que NinjaTrader sostenga:
   - **26/11 20:30 → 23:00 ART**: la ventana que capturamos en vivo. Valida el Replay.
   - **24/11 11:25 → 18:05** y **25/11 11:25 → 18:05**: RTH completas.
   - Entre tramos, si el panel no muestra una captura nueva: *Recargar NinjaScript*.
6. Desconectar Playback, reconectar Tradovate y ejecutar `mnq.ps1 comparar` y `mnq.ps1 faseb`.

**Criterio fijado de antemano.** El Replay se acepta como fuente de flujo si contra el vivo cumple todo esto:
- cobertura ≥ 99,5 %;
- acuerdo estricto ≥ 99,5 %;
- acuerdo con barridos ≥ 99,5 %;
- al menos 10.000 operaciones alineadas.

Si se valida, `faseb` mide la confirmación de flujo con los días de Replay. NinjaTrader ofrece unos 90 días de Replay, así que es la vía para medir H1-F sin esperar meses de vivo. `comparar` mide además el error del delta histórico en sesiones normales completas.

## Limitaciones
- Una secuencia sin huecos prueba que el indicador no perdió registros, **no** que el proveedor haya entregado todo.
- **Huella:**
  - El lado sale de la cotización que el proveedor adjunta a cada operación. No identifica al agresor de forma infalible.
  - Está pensada para velas de tiempo (minutos o segundos). En velas de ticks, rango o volumen, un evento puede caer en la vela vecina.
  - En vivo el sello de hora es otro que en el histórico: un evento a milisegundos del límite puede quedar en una vela en vivo y en la vecina después de recargar.
  - Los desequilibrios dependen de cómo se agrupen las filas: al cambiar el zoom con filas automáticas, cambian.
  - Sin lugar entre las velas no hay números. Es una limitación de espacio, no de datos.
  - **Zonas:** el mínimo de contratos es fijo. El volumen cambia mucho de un día a otro, así que la cantidad de zonas también (con 700, de 3 a 141 por sesión regular).
  - **Zonas:** no está medido qué hace el precio cuando vuelve a una zona. No es una señal.
  - **Zonas:** se arman por minuto de reloj y por filas alineadas de 1 punto. Un volumen grande repartido entre dos minutos o entre dos filas puede no llegar al mínimo en ninguno.
  - **Zonas:** "probada" se decide con el rango de cada minuto. Un minuto que cruza la banda de un salto la da por probada aunque no se haya negociado adentro.
  - **Zonas:** en vivo el sello de hora es otro. Un evento a milisegundos del límite del minuto puede cambiar de minuto al recargar, y una zona justa en el mínimo puede aparecer o desaparecer.
  - **Zonas a la vista:** son pocas a la vez, no pocas en total. Cuando el precio vuelve a una, entra la siguiente más grande, que puede estar apenas por encima del mínimo.
  - **Zonas a la vista:** "sin probar" y "más contratos" es un criterio para ordenar la pantalla. No está medido que esas zonas se comporten distinto de las demás.
  - **Zonas a la vista:** al mirar días pasados se ve el estado de ahora, no lo que había en pantalla en ese momento: las zonas ya probadas no están. Para estudiar el pasado, *Zonas a la vista por sesión* = 0.
  - **Zonas a la vista:** una zona de un día anterior sigue en pantalla mientras el precio no vuelva y ese día esté cargado en la gráfica; al acortar *Días a cargar* desaparece.
- **Big Trades:**
  - **Órdenes agrupadas:** la marca reúne ejecuciones seguidas del mismo lado; no prueba que sean de un solo participante. Varias órdenes del mismo lado que llegan a menos de 50 ms una de otra quedan en la misma marca.
  - **Órdenes agrupadas:** en vivo y en histórico los sellos de hora salen de relojes distintos. Al recargar la gráfica, una marca que se vio en vivo puede cambiar de suma, partirse o no estar. Medido una sola vez y de noche; en la sesión regular todavía no (ver paso 0).
  - **Órdenes agrupadas:** NinjaTrader no guarda en el disco los ticks en vivo de la sesión en curso; los baja como histórico cuando vuelve a cargar. Por eso la comparación de vivo contra histórico recién se puede hacer después de la carga siguiente.
  - **Órdenes agrupadas:** en vivo la marca aparece cuando la suma cruza el umbral y sigue creciendo; al registro se escribe recién cuando se cierra. Si se quita el indicador con una marca abierta, esa no queda en el CSV.
  - **Órdenes agrupadas:** el estudio del primer toque del VAL se hizo con el evento individual (0.1). Con órdenes agrupadas no se repitió.
  - **Libro de órdenes:** el 30/11 la conexión no entregó profundidad (0 eventos). Sin eso no se pueden marcar órdenes en espera. Aun con profundidad, solo existe en vivo y llegan pocos niveles por lado.
  - **Ejecución individual:** marca eventos Last individuales, tal como los informa el proveedor. Una orden grande repartida en muchos cruces chicos no se ve.
  - El lado sale de la cotización que el proveedor adjunta a cada operación. No identifica al agresor de forma infalible.
  - La burbuja va en la vela que contiene la hora del evento. En velas que no son de tiempo (ticks, rango, volumen) puede caer en la vela vecina cuando varios eventos comparten la hora del último tick.
  - El mismo evento puede tener la hora corrida unos milisegundos entre el vivo y el histórico, y entre 0,2 % y 0,4 % de los eventos aparece en uno solo de los dos (medido el 26/11: 82 solo en vivo y 165 solo en el histórico, sobre unos 40.700). Después de recargar, una burbuja que se vio en vivo puede moverse esos milisegundos o, rara vez, no estar.
  - Al cargar la gráfica, NinjaTrader deja un hueco entre el último tick histórico y el primero en vivo. El panel lo avisa cuando pasa de 15 s.
  - Guarda hasta 250.000 marcas por carga; con más, hay que subir el umbral.
  - El `#n` de una burbuja se cuenta dentro de su fecha operativa en esa carga. Si el primer día cargado está incompleto, sus números cambian al cargar más días.
  - `tools\ncd_ticks.py` lee un formato de archivo no documentado por NinjaTrader. Está validado contra 12,7 M de ticks de MNQ 12-26 y contra los segundos de MNQHistoria en 13 fechas; otra versión de NinjaTrader podría cambiarlo.
- La regla de barridos depende de un comportamiento observado, no documentado: que la operación llegue antes que la actualización de Bid/Ask, con el mismo milisegundo.
- Los niveles dependen de las plantillas de feriados de NinjaTrader y de los horarios nominales de CME. El umbral de 5 min es una convención.
- Las barras de minuto no permiten saber el orden dentro del minuto. En la Fase B eso se resuelve con supuestos conservadores (stop primero).
- **Escala (23–25/11):** el rango mediano de 1 minuto fue de 31 a 42 puntos. Frente a eso, varias medidas quedan chicas:
  - H1-v1 usa medidas fijas en ticks: sonda de 1 punto y stop a 0,5 punto del extremo.
  - Los stops de `Only50K x10` y `Only25K x5` son de 12,5 puntos.
- El Market Replay de NinjaTrader puede venir de otro feed distinto de Tradovate. Por eso primero se valida contra el vivo.
- **Lucid:**
  - El monto del DLL (25K y 50K) y si mide la pérdida con o sin flotante no están publicados. El guardián usa saldo + flotante, que es lo más conservador.
  - El panel de Lucid es la autoridad; el guardián es un segundo control.
  - Los montos de las plantillas son brutos: comisiones y deslizamiento del stop van aparte (los USD 20 de margen).
  - El trailing cambia el resultado de cada operación. Antes de usarlo como regla, el backtest tiene que simular esta misma gestión.
  - En Sim101 (evaluación), el tamaño máximo y el DLL solo se avisan; no los aplica NinjaTrader.
